#!/usr/bin/env python3
"""Add one entry to the run report (.vuln-agent/runs/<run-id>/report.json + report.md,
copied to .vuln-agent/report.json / report.md). An entry with the same key is replaced.

Usage (from the repo root):
  python .claude/skills/vuln-repair/scripts/report.py --run-id <id>
         --outcome fixed|suspected_fp|needs_human|deferred
         --key <issue-key> --rule <rule> --file <path> --line <n>
         --summary "<one short sentence>" [--url <sonar-url>] [--branch <branch>]
         [--fixes-also <key> ...]
Prints the path of report.md.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vuln_common as vc  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--outcome", required=True, choices=list(vc.LABELS))
    ap.add_argument("--key", required=True)
    ap.add_argument("--rule", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--line", type=int, required=True)
    ap.add_argument("--summary", required=True)
    ap.add_argument("--url")
    ap.add_argument("--branch")
    ap.add_argument("--fixes-also", nargs="*", default=[])
    a = ap.parse_args()
    entry = {"outcome": a.outcome, "key": a.key, "rule": a.rule, "file": a.file,
             "line": a.line, "summary": a.summary, "url": a.url, "branch": a.branch,
             "fixes_also": a.fixes_also}
    print(vc.report_add(a.run_id, {k: v for k, v in entry.items() if v}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
