#!/usr/bin/env python3
"""Pick ONE Sonar issue for this run - a script, not the model, so the choice can be repeated and explained.

Usage (from the repo root):
  python .claude/skills/vuln-repair/scripts/select_next.py [--findings .vuln-agent/findings.json]
         [--run-id <id>] [--id <key>] [--rule <rule>] [--freshness-days N]

Skips:
  - hotspots (the PoC handles vulnerabilities only),
  - issues with a tag agent-suspected-fp / agent-needs-human / agent-fix-pending,
  - issues that already have a branch fix/sonar-<key> (remote or local),
  - issues already judged in THIS run (runs/<run-id>/triage.json), except the one named with
    --id when its verdict is true_positive (that is how vuln-repair picks it up after triage),
  - issues in files changed in git less than freshness_days ago
    (from .github/tc-agent-project-config/profile.md, default 7) -> reported as "deferred".

Order: status CONFIRMED before OPEN, then SECURITY severity BLOCKER > HIGH > MEDIUM > LOW > INFO,
then file and line.

Rules with auto_fix: false are NOT skipped: they are selected with their policy, so triage and
repair can mark them needs_human in Sonar (otherwise they would wait in the queue for ever).

Output (stdout, JSON):
  {"run_id": "...", "selected": {...finding..., "policy": {...}} | null, "skipped": [{"key", "rule", "reason"}]}
Exit code 0 also when nothing is selected; 2 on a usage / input error.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vuln_common as vc  # noqa: E402


def existing_fix_branches() -> set:
    names = set()
    for line in vc.git("ls-remote", "--heads", "origin", "fix/sonar-*").splitlines():
        names.add(line.split("refs/heads/", 1)[-1])
    for line in vc.git("branch", "--list", "fix/sonar-*", "--format=%(refname:short)").splitlines():
        names.add(line.strip())
    return names


def judged_in_run(run_id: str) -> dict:
    """key -> verdict of every issue judged in this run."""
    path = vc.WORK_DIR / "runs" / run_id / "triage.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {v.get("key"): v.get("verdict") for v in data.get("verdicts", [])}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--findings", default=str(vc.WORK_DIR / "findings.json"))
    ap.add_argument("--run-id", help="continue this run (default: start a new one)")
    ap.add_argument("--id", help="consider only this issue key")
    ap.add_argument("--rule", help="consider only this rule, e.g. java:S2245")
    ap.add_argument("--freshness-days", type=int,
                    help="override freshness_days (only for development on fresh code)")
    args = ap.parse_args()

    path = Path(args.findings)
    if not path.exists():
        print(f"ERROR: {path} not found - run the vuln-fetch skill first", file=sys.stderr)
        return 2
    findings = json.loads(path.read_text(encoding="utf-8")).get("findings", [])

    run_id = args.run_id or vc.new_run_id()
    vc.run_dir(run_id)    # create .vuln-agent/runs/<run-id>/
    fresh_limit = args.freshness_days if args.freshness_days is not None else vc.freshness_days()
    branches = existing_fix_branches()
    judged = judged_in_run(run_id)
    policy = vc.load_policy()

    candidates, skipped = [], []

    def skip(f, reason, **extra):
        skipped.append({"key": f["key"], "rule": f.get("rule"), "file": f.get("file"),
                        "line": f.get("start_line"), "reason": reason, **extra})

    for f in findings:
        if args.id and f["key"] != args.id:
            continue
        if args.rule and f.get("rule") != args.rule:
            continue
        if f.get("kind") != "vulnerability":
            skip(f, "hotspot: review it in Sonar (the PoC fixes vulnerabilities only)")
            continue
        tags = [t for t in f.get("tags", []) if t in vc.AGENT_TAGS]
        if tags:
            skip(f, f"already handled by the agent (tag {tags[0]})")
            continue
        if f"fix/sonar-{f['key']}" in branches:
            skip(f, f"branch fix/sonar-{f['key']} already exists")
            continue
        if f["key"] in judged and not (args.id == f["key"] and judged[f["key"]] == "true_positive"):
            skip(f, "already judged in this run")
            continue
        age = vc.file_age_days(f["file"])
        if age is None:
            skip(f, "file not known to git (not committed)")
            continue
        if age < fresh_limit:
            days_left = max(1, round(fresh_limit - age + 0.5))
            skip(f, f"fresh code: file changed {age:.1f} days ago (limit {fresh_limit}), "
                    f"back in about {days_left} days", deferred=True, days_left=days_left)
            continue
        candidates.append(f)

    for f in candidates:   # older findings.json files have no security_severity
        if not f.get("security_severity"):
            f["security_severity"] = next(
                (i.get("severity") for i in f.get("impacts") or []
                 if i.get("softwareQuality") == "SECURITY"), "INFO")

    def sort_key(f):
        status_rank = 0 if f.get("status") == "CONFIRMED" else 1
        sev = f.get("security_severity") or "INFO"
        sev_rank = -vc.SEVERITY_ORDER.index(sev) if sev in vc.SEVERITY_ORDER else 0
        return (status_rank, sev_rank, f.get("file") or "", f.get("start_line") or 0)

    candidates.sort(key=sort_key)
    selected = None
    if candidates:
        selected = dict(candidates[0])
        selected["status"] = selected.get("status") or "OPEN"
        selected["policy"] = vc.rule_policy(selected.get("rule", ""), policy)
        # other issues on the same lines - a fix may close them too (plan 4.2)
        selected["same_lines"] = [
            {"key": f["key"], "rule": f.get("rule")} for f in findings
            if f["key"] != selected["key"] and f.get("file") == selected.get("file")
            and f.get("start_line") is not None and selected.get("start_line") is not None
            and f["start_line"] <= (selected.get("end_line") or selected["start_line"])
            and (f.get("end_line") or f["start_line"]) >= selected["start_line"]]

    # deferred items go to the run report once
    for s in skipped:
        if s.get("deferred"):
            vc.report_add(run_id, {"outcome": "deferred", "key": s["key"], "rule": s["rule"],
                                   "file": s["file"], "line": s["line"],
                                   "summary": f"fresh code, back in about {s['days_left']} days"})

    print(json.dumps({"run_id": run_id, "freshness_days": fresh_limit,
                      "selected": selected, "skipped": skipped}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
