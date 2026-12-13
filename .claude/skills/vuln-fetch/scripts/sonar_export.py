#!/usr/bin/env python3
"""
Export open security issues (vulnerabilities) and security hotspots from
SonarQube Cloud (sonarcloud.io) to a JSON file for the vuln-* skills.

Needs:  pip install requests
Usage:
    python sonar_export.py --out .vuln-agent/findings.json [--min-severity HIGH --fallback-severity MEDIUM]
                           [--min-age-days 7] [--filter impact|type]
                           [--no-hotspots] [--no-enrich]

Configuration (environment variables, or KEY=value lines in .vuln-agent/sonar.env):
    SONAR_TOKEN    required - never put the token in this file
    SONAR_ORG      required - organization key (always used in lower case)
    SONAR_PROJECT  required - project key
    SONAR_BRANCH   optional branch name
    SONAR_PR       optional pull request number
    SONAR_URL      default: https://sonarcloud.io

Diagnostic lines go to stderr and start with ERROR: / WARNING: / INFO:.
Exit codes: 0 ok, 1 error (message on stderr).
"""
import argparse
import html
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import requests

def load_local_env(path=".vuln-agent/sonar.env"):
    """KEY=value lines from a local, git-ignored file; real environment variables win."""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                key, sep, value = line.strip().partition("=")
                if sep and key and not key.startswith("#"):
                    os.environ.setdefault(key.strip(), value.strip())


load_local_env()

BASE_URL = os.environ.get("SONAR_URL", "https://sonarcloud.io")
PAGE_SIZE = 500          # maximum for api/issues/search and api/hotspots/search
MAX_RESULTS = 10_000     # hard API limit: p * ps <= 10000
CONTEXT_LINES = 5        # lines of code around the issue in code_snippet

SEVERITY_ORDER = ["INFO", "LOW", "MEDIUM", "HIGH", "BLOCKER"]
# tags that vuln-triage / vuln-repair put on issues they already handled
AGENT_TAGS = ("agent-suspected-fp", "agent-needs-human", "agent-fix-pending")
# old severities (and hotspot probability) mapped to the impact scale
LEGACY_SEVERITY = {"INFO": "INFO", "MINOR": "LOW", "MAJOR": "MEDIUM",
                   "CRITICAL": "HIGH", "BLOCKER": "BLOCKER",
                   "LOW": "LOW", "MEDIUM": "MEDIUM", "HIGH": "HIGH"}


def fail(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def session_from_env() -> requests.Session:
    token = os.environ.get("SONAR_TOKEN")
    if not token:
        fail("SONAR_TOKEN is not set")
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {token}"
    return s


def get(s, path, **params):
    params = {k: v for k, v in params.items() if v is not None}
    try:
        r = s.get(f"{BASE_URL}{path}", params=params, timeout=60)
    except requests.exceptions.SSLError as e:
        fail(f"SSL error: {str(e)[-160:]}. Behind a company proxy set "
             "REQUESTS_CA_BUNDLE to the company CA certificate file.")
    if r.status_code == 401:
        fail("HTTP 401: the token is not valid or has expired")
    if r.status_code != 200:
        raise RuntimeError(f"{path} -> HTTP {r.status_code}: {r.text[:300]}")
    return r.json()


def paginate(s, path, list_key, **params):
    page = 1
    while True:
        data = get(s, path, p=page, ps=PAGE_SIZE, **params)
        items = data.get(list_key, [])
        yield from items
        total = data.get("paging", {}).get("total", data.get("total", 0))
        if page * PAGE_SIZE >= min(total, MAX_RESULTS) or not items:
            if total > MAX_RESULTS:
                print(f"WARNING: {path} has {total} results, the API returns at most "
                      f"{MAX_RESULTS}. Use narrower filters.", file=sys.stderr)
            break
        page += 1


# ---------- enrichment: code and rule description ----------
_rule_cache: dict = {}


def _strip_html(code: str) -> str:
    # api/sources/lines returns code with syntax highlighting in <span> tags
    return html.unescape(re.sub(r"<[^>]+>", "", code or ""))


def snippet(s, component, start, end, branch, pr):
    """Code around the issue; the issue lines are marked with '>'.
    api/sources/lines works also where api/sources/raw returns 404."""
    if not start:
        return None
    end = end or start
    try:
        data = get(s, "/api/sources/lines", key=component,
                   **{"from": max(1, start - CONTEXT_LINES), "to": end + CONTEXT_LINES},
                   branch=branch, pullRequest=pr)
    except RuntimeError:
        return None
    return "\n".join(
        f"{l['line']:>5} {'>' if start <= l['line'] <= end else ' '} {_strip_html(l.get('code'))}"
        for l in data.get("sources", []))


def local_snippet(path, start, end):
    """Fallback when the API gives no source (e.g. an organization token gets
    'Project doesn't exist' from api/sources/*): read the file from the local checkout."""
    if not start or not os.path.isfile(path):
        return None
    end = end or start
    with open(path, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    lo, hi = max(1, start - CONTEXT_LINES), min(len(lines), end + CONTEXT_LINES)
    return "\n".join(f"{n:>5} {'>' if start <= n <= end else ' '} {lines[n - 1]}"
                     for n in range(lo, hi + 1))


def rule_info(s, rule_key, org):
    if rule_key not in _rule_cache:
        try:
            r = get(s, "/api/rules/show", key=rule_key, organization=org)["rule"]
            desc = r.get("htmlDesc") or "\n".join(
                sec.get("content", "") for sec in r.get("descriptionSections", []))
            num = rule_key.split(":S")[-1]
            _rule_cache[rule_key] = {
                "name": r.get("name"),
                # can be empty - then the agent uses the url
                "description_html": desc or None,
                "url": f"https://rules.sonarsource.com/{r.get('lang', 'java')}/RSPEC-{num}/",
            }
        except RuntimeError:
            _rule_cache[rule_key] = {"name": None, "description_html": None, "url": None}
    return _rule_cache[rule_key]


def file_path(component: str, project: str) -> str:
    # component looks like "<projectKey>:path/to/File.java"
    return component.split(":", 1)[1] if component.startswith(project + ":") else component


def security_severity(issue) -> str:
    """Severity of the SECURITY impact (new taxonomy); falls back to the old severity."""
    for imp in issue.get("impacts") or []:
        if imp.get("softwareQuality") == "SECURITY":
            return imp.get("severity", "INFO")
    return LEGACY_SEVERITY.get(issue.get("severity") or "", "INFO")


def issue_status(issue) -> str:
    """OPEN or CONFIRMED (resolved issues are not fetched). REOPENED counts as OPEN."""
    st = issue.get("issueStatus") or issue.get("status") or "OPEN"
    return "OPEN" if st == "REOPENED" else st


def parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return None


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=".vuln-agent/findings.json")
    ap.add_argument("--min-severity", choices=SEVERITY_ORDER,
                    help="keep only items with SECURITY severity >= this value")
    ap.add_argument("--fallback-severity", choices=SEVERITY_ORDER,
                    help="when --min-severity keeps nothing, use this lower value instead")
    ap.add_argument("--min-age-days", type=int, default=0,
                    help="keep only issues created at least N days ago")
    ap.add_argument("--filter", choices=["impact", "type"], default="impact",
                    help="impact = impactSoftwareQualities=SECURITY (new taxonomy), "
                         "type = types=VULNERABILITY (old taxonomy)")
    ap.add_argument("--no-hotspots", action="store_true")
    ap.add_argument("--no-enrich", action="store_true", help="skip code snippets and rule descriptions")
    args = ap.parse_args()

    # the organization key in SonarQube Cloud is always lower case;
    # with an upper-case letter api/issues/search silently returns 0 results
    org = (os.environ.get("SONAR_ORG") or "").strip().lower()
    project = (os.environ.get("SONAR_PROJECT") or "").strip()
    if not org:
        fail("SONAR_ORG is not set")
    if not project:
        fail("SONAR_PROJECT is not set")
    branch = os.environ.get("SONAR_BRANCH")
    pr = os.environ.get("SONAR_PR")
    s = session_from_env()

    # 1) token check
    if not get(s, "/api/authentication/validate").get("valid"):
        fail("the token is not valid or has expired")

    # 1b) control value: number of vulnerabilities from the project metrics
    try:
        m = get(s, "/api/measures/component", component=project,
                metricKeys="vulnerabilities,security_hotspots", branch=branch, pullRequest=pr)
        expected = {x["metric"]: int(x["value"]) for x in m["component"]["measures"]}
        print(f"INFO: metrics say {expected}", file=sys.stderr)
    except (RuntimeError, KeyError, ValueError):
        expected = {}

    # 2) vulnerabilities
    sec_filter = ({"impactSoftwareQualities": "SECURITY"} if args.filter == "impact"
                  else {"types": "VULNERABILITY"})
    issues = list(paginate(s, "/api/issues/search", "issues",
                           organization=org, componentKeys=project,
                           branch=branch, pullRequest=pr,
                           resolved="false", additionalFields="_all", **sec_filter))
    print(f"INFO: issues found: {len(issues)}", file=sys.stderr)
    if expected.get("vulnerabilities", 0) > len(issues):
        print("WARNING: the metrics show more vulnerabilities than the search returned. "
              "Check the organization / project key and the branch, or try --filter type.",
              file=sys.stderr)

    # 3) security hotspots (separate endpoint)
    hotspots = [] if args.no_hotspots else list(paginate(
        s, "/api/hotspots/search", "hotspots",
        projectKey=project, branch=branch, pullRequest=pr, status="TO_REVIEW"))
    print(f"INFO: hotspots to review: {len(hotspots)}", file=sys.stderr)

    # 4) normalize
    findings = []
    for it in issues:
        tr = it.get("textRange") or {}
        f = {
            "kind": "vulnerability",
            "key": it["key"],
            "rule": it["rule"],
            "message": it.get("message"),
            "status": issue_status(it),
            "severity": it.get("severity"),
            "security_severity": security_severity(it),
            "impacts": it.get("impacts"),
            "file": file_path(it["component"], project),
            "start_line": tr.get("startLine", it.get("line")),
            "end_line": tr.get("endLine", it.get("line")),
            "tags": it.get("tags", []),
            "flows": it.get("flows", []),   # data path source -> sink (taint analysis)
            "created": it.get("creationDate"),
            "url": f"{BASE_URL}/project/issues?id={project}&open={it['key']}",
        }
        findings.append((f, it["component"]))

    for h in hotspots:
        tr = h.get("textRange") or {}
        f = {
            "kind": "hotspot",
            "key": h["key"],
            "rule": h.get("ruleKey"),
            "message": h.get("message"),
            "status": "TO_REVIEW",
            "severity": h.get("vulnerabilityProbability"),
            "security_severity": LEGACY_SEVERITY.get(h.get("vulnerabilityProbability") or "", "INFO"),
            "security_category": h.get("securityCategory"),
            "file": file_path(h["component"], project),
            "start_line": tr.get("startLine", h.get("line")),
            "end_line": tr.get("endLine", h.get("line")),
            "created": h.get("creationDate"),
            "url": f"{BASE_URL}/project/security_hotspots?id={project}&hotspots={h['key']}",
        }
        findings.append((f, h["component"]))

    # 5) filters
    if args.min_age_days:
        limit = datetime.now(timezone.utc) - timedelta(days=args.min_age_days)
        findings = [(f, c) for f, c in findings
                    if (parse_date(f["created"]) or limit) <= limit]

    def at_least(items, level):
        floor = SEVERITY_ORDER.index(level)
        return [(f, c) for f, c in items if SEVERITY_ORDER.index(f["security_severity"]) >= floor]

    def open_for_agent(items):
        # issues the agent already handled (agent-* tag) do not count as work to do
        return [x for x in items if not set(x[0].get("tags") or []) & set(AGENT_TAGS)]

    used_severity = args.min_severity
    if args.min_severity:
        kept = at_least(findings, args.min_severity)
        if not open_for_agent(kept) and args.fallback_severity:
            used_severity = args.fallback_severity
            handled = len(kept)
            kept = at_least(findings, args.fallback_severity)
            print(f"WARNING: nothing to do with severity {args.min_severity} or higher "
                  f"({handled} already handled by the agent); "
                  f"used the fallback {args.fallback_severity} or higher "
                  f"({len(kept)} items)", file=sys.stderr)
        findings = kept

    out = []
    for f, component in findings:
        if not args.no_enrich:
            f["code_snippet"] = snippet(s, component, f["start_line"], f["end_line"], branch, pr)
            f["code_snippet_source"] = "sonar"
            if f["code_snippet"] is None:
                f["code_snippet"] = local_snippet(f["file"], f["start_line"], f["end_line"])
                f["code_snippet_source"] = "local" if f["code_snippet"] else None
            if f["rule"]:
                f["rule_info"] = rule_info(s, f["rule"], org)
        out.append(f)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump({"project": project, "organization": org, "branch": branch,
                   "pull_request": pr,
                   "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "filters": {"min_severity": used_severity,
                               "requested_min_severity": args.min_severity,
                               "min_age_days": args.min_age_days},
                   "count": len(out), "findings": out},
                  fh, ensure_ascii=False, indent=2)

    by_sev = {}
    for f in out:
        by_sev[f["security_severity"]] = by_sev.get(f["security_severity"], 0) + 1
    print(f"INFO: saved {len(out)} items to {args.out}; by security severity: "
          + ", ".join(f"{k}={by_sev[k]}" for k in reversed(SEVERITY_ORDER) if k in by_sev),
          file=sys.stderr)


if __name__ == "__main__":
    main()
