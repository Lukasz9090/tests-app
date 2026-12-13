"""Shared helpers for the vuln-* scripts: paths, rule policy, freshness, run report."""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent          # .claude/skills/vuln-repair
WORK_DIR = Path(".vuln-agent")                               # relative to the repo root (cwd)
POLICY_FILE = SKILL_DIR / "rules-policy.yaml"
PROFILE_FILE = Path(".github/tc-agent-project-config/profile.md")
AGENT_TAGS = ("agent-suspected-fp", "agent-needs-human", "agent-fix-pending")
SEVERITY_ORDER = ["INFO", "LOW", "MEDIUM", "HIGH", "BLOCKER"]


def new_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def run_dir(run_id: str) -> Path:
    d = WORK_DIR / "runs" / run_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def git(*args: str) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8")
    return r.stdout.strip() if r.returncode == 0 else ""


# ---------- rules-policy.yaml (small YAML subset: two levels of "key: value", comments) ----------
def _scalar(v: str):
    v = v.split(" #", 1)[0].strip()
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def load_policy(path: Path = POLICY_FILE) -> dict:
    """Returns {"defaults": {...}, "rules": {rule: {...}}}. Uses PyYAML when installed."""
    if not path.exists():
        return {"defaults": {"auto_fix": True, "extra_lines": 0}, "rules": {}}
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        data = yaml.safe_load(text) or {}
    except ImportError:
        data, section, rule = {}, None, None
        for raw in text.splitlines():
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            indent = len(raw) - len(raw.lstrip())
            # a rule key contains ':' (java:S4790) but is always a header line ending with ':'
            line = raw.split(" #", 1)[0].strip()
            if line.endswith(":"):
                key, value = line[:-1].strip().strip("\"'"), ""
            else:
                key, value = line.split(": ", 1) if ": " in line else (line, "")
                key = key.strip().strip("\"'")
            if indent == 0:
                section, rule = key, None
                data[section] = {}
            elif indent <= 2 and section == "rules" and value == "":
                rule = key
                data["rules"][rule] = {}
            elif section == "rules" and rule:
                data["rules"][rule][key] = _scalar(value)
            elif section:
                data[section][key] = _scalar(value)
    data.setdefault("defaults", {})
    data.setdefault("rules", {})
    return data


def rule_policy(rule: str, policy: dict | None = None) -> dict:
    policy = policy or load_policy()
    out = {"auto_fix": True, "extra_lines": 0}
    out.update(policy.get("defaults") or {})
    out.update((policy.get("rules") or {}).get(rule) or {})
    return out


# ---------- freshness ----------
def freshness_days(default: int = 7) -> int:
    """freshness_days from the tc-agent project profile (```json fence), else default."""
    if not PROFILE_FILE.exists():
        return default
    m = re.search(r"```json\s*(\{.*?\})\s*```", PROFILE_FILE.read_text(encoding="utf-8"), re.S)
    try:
        return int(json.loads(m.group(1)).get("freshness_days", default)) if m else default
    except (ValueError, json.JSONDecodeError):
        return default


def file_age_days(path: str) -> float | None:
    """Days since the last commit that touched the file; None when git does not know it."""
    ts = git("log", "-1", "--format=%ct", "--", path)
    if not ts:
        return None
    return (datetime.now(timezone.utc).timestamp() - int(ts)) / 86400


# ---------- run report ----------
ICONS = {"fixed": "✅", "suspected_fp": "🤔", "needs_human": "🙋", "deferred": "⏳"}
LABELS = {"fixed": "Fixed", "suspected_fp": "Suspected false positive",
          "needs_human": "Needs a human", "deferred": "Deferred"}


def report_add(run_id: str, entry: dict) -> Path:
    """Adds or replaces (by key) one entry in runs/<run-id>/report.json and renders report.md."""
    d = run_dir(run_id)
    path = d / "report.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else \
        {"run_id": run_id, "started": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
         "entries": []}
    data["entries"] = [e for e in data["entries"] if e.get("key") != entry.get("key")] + [entry]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    md = render(data)
    (d / "report.md").write_text(md, encoding="utf-8")
    # latest run also at the top level (later: input for Jenkins)
    (WORK_DIR / "report.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (WORK_DIR / "report.md").write_text(md, encoding="utf-8")
    return d / "report.md"


def render(data: dict) -> str:
    lines = [f"# Run {data['run_id']} ({data.get('started', '')})", ""]
    order = ["fixed", "suspected_fp", "needs_human", "deferred"]
    for e in sorted(data["entries"], key=lambda e: order.index(e["outcome"]) if e["outcome"] in order else 9):
        where = f"{e.get('rule', '')} {Path(e.get('file') or '').name}:{e.get('line', '')}".strip()
        text = f"- {ICONS.get(e['outcome'], '-')} {LABELS.get(e['outcome'], e['outcome'])}: {where}"
        if e.get("summary"):
            text += f" — {e['summary']}"
        if e.get("branch"):
            text += f" → branch {e['branch']}"
        if e.get("fixes_also"):
            text += f" (also closes {', '.join(e['fixes_also'])})"
        if e.get("url"):
            text += f" → {e['url']}"
        lines.append(text)
    return "\n".join(lines) + "\n"
