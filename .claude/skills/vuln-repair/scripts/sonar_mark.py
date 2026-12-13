#!/usr/bin/env python3
"""Add an agent tag and a comment to ONE SonarQube Cloud issue. Never changes the issue status.

Usage (from the repo root):
  python .claude/skills/vuln-repair/scripts/sonar_mark.py --issue <key>
         --tag agent-suspected-fp|agent-needs-human|agent-fix-pending
         (--comment-file comment.md | --comment "text" | --remove) [--dry-run]

- api/issues/set_tags REPLACES the tag list, so the script reads the current tags first,
  adds the new one and writes the whole list.
- api/issues/add_comment adds the comment (a tag alone tells a human nothing).
- api/issues/do_transition is never called: False Positive / Accepted is a human decision.
- --dry-run, or VULN_AGENT_DRY_RUN=1 in the environment, prints what would be sent and sends nothing.

Configuration (environment, or KEY=value lines in .vuln-agent/sonar.env): SONAR_TOKEN (required: a PERSONAL access token of a user with Browse
permission; a Scoped Organization Token sqco_... cannot change issues),
SONAR_ORG (required), SONAR_URL (default https://sonarcloud.io).
Output (stdout, JSON): {"issue", "tags_before", "tags_after", "comment_added", "dry_run"}
Exit codes: 0 ok, 1 API error, 2 usage error.
"""
import argparse
import json
import os
import sys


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
TAGS = ("agent-suspected-fp", "agent-needs-human", "agent-fix-pending")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue", required=True)
    ap.add_argument("--tag", required=True, choices=TAGS)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--comment-file")
    g.add_argument("--comment")
    g.add_argument("--remove", action="store_true",
                   help="remove the tag instead (manual cleanup after tests; no comment)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    text = a.comment
    if a.comment_file:
        with open(a.comment_file, encoding="utf-8") as fh:
            text = fh.read()
    if not a.remove and (not text or not text.strip()):
        print("ERROR: the comment is empty - every tag needs a comment with the reason", file=sys.stderr)
        return 2
    dry = a.dry_run or os.environ.get("VULN_AGENT_DRY_RUN") == "1"

    if dry:
        print(json.dumps({"issue": a.issue, "tags_before": None, "tags_after": f"<current> + {a.tag}",
                          "comment": text, "comment_added": False, "dry_run": True}, indent=2))
        return 0

    import requests
    token = os.environ.get("SONAR_TOKEN")
    if not token:
        print("ERROR: SONAR_TOKEN is not set", file=sys.stderr)
        return 2
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {token}"
    org = (os.environ.get("SONAR_ORG") or "").strip().lower()
    if not org:
        print("ERROR: SONAR_ORG is not set", file=sys.stderr)
        return 2

    def call(method, path, **data):
        r = s.request(method, f"{BASE_URL}{path}", timeout=60,
                      **({"params": data} if method == "GET" else {"data": data}))
        if r.status_code == 401 and method == "POST":
            raise RuntimeError(f"{path} -> HTTP 401: this token can read but cannot change issues. "
                               "A Scoped Organization Token (sqco_...) is read-only for issues: "
                               "use a personal access token (My Account > Security) of a user "
                               "with Browse permission on the project.")
        if r.status_code not in (200, 204):
            raise RuntimeError(f"{path} -> HTTP {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else {}

    try:
        found = call("GET", "/api/issues/search", issues=a.issue, organization=org).get("issues", [])
        if not found:
            print(f"ERROR: issue {a.issue} not found", file=sys.stderr)
            return 1
        before = found[0].get("tags", [])
        if a.remove:
            after = [t for t in before if t != a.tag]
        else:
            after = before if a.tag in before else before + [a.tag]
        if after != before:
            call("POST", "/api/issues/set_tags", issue=a.issue, tags=",".join(after))
        if not a.remove:
            call("POST", "/api/issues/add_comment", issue=a.issue, text=text)
    except (RuntimeError, requests.RequestException) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    print(json.dumps({"issue": a.issue, "tags_before": before, "tags_after": after,
                      "comment_added": not a.remove, "dry_run": False}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
