#!/usr/bin/env python3
"""Run the module tests with JaCoCo and decide if the method with the issue already has tests.

Usage (from the repo root of a single-module Maven project):
  python .claude/skills/vuln-repair/scripts/baseline.py --file <path/To.java> --line <n>
         [--min-method-coverage 0.8] [--no-run]

Steps:
  1. find the method that contains --line (an annotation line belongs to the method below it),
  2. mvn test with -Dmaven.test.failure.ignore=true (the JaCoCo agent is added only when the pom
     does not bind prepare-agent; the pom is never changed),
  3. jacoco:report by full coordinates, then read target/site/jacoco/jacoco.xml and
     target/surefire-reports/TEST-*.xml.
--no-run skips 2-3 and reads the reports that are already there.

Output (stdout, JSON):
  target                "Class.method" - the target for tc-agent
  method_lines          [first, last]  - declaration (with annotations) to closing brace
  tests_green           true / false (false also when the build fails)
  failing_tests         [{"test", "status", "message"}]
  build_error           text or null
  sink_line_covered     true / false / null (null: no bytecode on that line, e.g. an annotation)
  method_line_coverage  0.0 .. 1.0
  needs_tests           sink line not covered OR method line coverage < --min-method-coverage
Exit codes: 0 ok (read tests_green), 2 the method or the file cannot be found.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

JACOCO_DEFAULT = "0.8.15"
KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "new", "throw", "else",
            "synchronized", "try", "do", "case"}
DECL = re.compile(
    r"^\s*(?:(?:public|protected|private|static|final|synchronized|abstract|native|default)\s+)*"
    r"(?:<[^>]+>\s+)?(?:[\w.$<>\[\],?]+(?:\s*<[^>]*>)?\s+)?(\w+)\s*\(")


# ---------- method from line ----------
def clean_lines(text: str) -> list:
    """Source lines with comments, strings and char literals removed (braces in them do not count)."""
    out, in_block = [], False
    for line in text.splitlines():
        res, i = "", 0
        while i < len(line):
            if in_block:
                end = line.find("*/", i)
                if end < 0:
                    i = len(line)
                    continue
                in_block, i = False, end + 2
                continue
            ch = line[i]
            if line.startswith("/*", i):
                in_block, i = True, i + 2
            elif line.startswith("//", i):
                break
            elif ch in "\"'":
                j = i + 1
                while j < len(line) and line[j] != ch:
                    j += 2 if line[j] == "\\" else 1
                res += ch + ch
                i = j + 1
            else:
                res += ch
                i += 1
        out.append(res)
    return out


def find_methods(text: str) -> list:
    """[(name, first_line, decl_line, last_line)] for members of the top-level class (1-based)."""
    lines = clean_lines(text)
    raw = text.splitlines()
    methods, depth, pending, i = [], 0, None, 0
    while i < len(lines):
        line = lines[i]
        if depth == 1 and pending is None:
            m = DECL.match(line)
            if m and m.group(1) not in KEYWORDS and "=" not in line.split("(")[0]:
                pending = (m.group(1), i)
        for ch in line:
            if ch == "{":
                depth += 1
                if pending and depth == 2:
                    name, decl = pending
                    first = decl
                    # annotation lines right above the declaration belong to the method
                    while first > 0 and raw[first - 1].strip().startswith("@"):
                        first -= 1
                    pending = (name, decl, first)
            elif ch == "}":
                depth -= 1
                if depth == 1 and pending and len(pending) == 3:
                    name, decl, first = pending
                    methods.append((name, first + 1, decl + 1, i + 1))
                    pending = None
        if pending and len(pending) == 2 and line.rstrip().endswith(";"):
            pending = None        # abstract / interface method, or a field
        i += 1
    return methods


def fqcn_of(path: Path, text: str) -> str:
    pkg = re.search(r"^\s*package\s+([\w.]+)\s*;", text, re.M)
    return (pkg.group(1) + "." if pkg else "") + path.stem


# ---------- maven ----------
def mvn_cmd() -> list:
    if os.name == "nt" and Path("mvnw.cmd").exists():
        return [str(Path("mvnw.cmd").resolve())]
    if os.name != "nt" and Path("mvnw").exists():
        return ["./mvnw"]
    return ["mvn.cmd" if os.name == "nt" else "mvn"]


def jacoco_version(pom: str) -> str:
    m = re.search(r"<jacoco\.version>([^<]+)</jacoco\.version>", pom)
    return m.group(1).strip() if m else JACOCO_DEFAULT


def run_maven(goals: list) -> tuple:
    r = subprocess.run(mvn_cmd() + ["-B"] + goals, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr


def maven_error(output: str) -> str:
    errs = [l for l in output.splitlines() if l.startswith("[ERROR]")]
    return "\n".join(errs[:12]) or output[-1500:]


# ---------- reports ----------
def surefire_results() -> tuple:
    total, failing = 0, []
    for xml in glob.glob("target/surefire-reports/TEST-*.xml"):
        try:
            root = ET.parse(xml).getroot()
        except ET.ParseError:
            continue
        for case in root.iter("testcase"):
            total += 1
            for tag, status in (("failure", "FAILED"), ("error", "ERROR")):
                el = case.find(tag)
                if el is not None:
                    failing.append({"test": f"{case.get('classname')}#{case.get('name')}",
                                    "status": status,
                                    "message": (el.get("message") or el.get("type") or "")[:500]})
    return total, failing


def jacoco_lines(fqcn: str) -> dict | None:
    """{line: covered?} for the source file of the class, from jacoco.xml."""
    path = Path("target/site/jacoco/jacoco.xml")
    if not path.exists():
        return None
    root = ET.parse(path).getroot()
    pkg_name, _, cls = fqcn.rpartition(".")
    for pkg in root.iter("package"):
        if pkg.get("name") != pkg_name.replace(".", "/"):
            continue
        for sf in pkg.findall("sourcefile"):
            if sf.get("name") == cls + ".java":
                return {int(l.get("nr")): int(l.get("ci", 0)) > 0 for l in sf.findall("line")}
    return {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--line", type=int, required=True)
    ap.add_argument("--min-method-coverage", type=float, default=0.8)
    ap.add_argument("--no-run", action="store_true")
    a = ap.parse_args()

    src = Path(a.file)
    if not src.exists():
        print(f"ERROR: {src} not found (run from the repo root)", file=sys.stderr)
        return 2
    text = src.read_text(encoding="utf-8")
    method = next((m for m in find_methods(text) if m[1] <= a.line <= m[3]), None)
    if not method:
        print(f"ERROR: line {a.line} of {src} is not inside a method", file=sys.stderr)
        return 2
    name, first, _decl, last = method
    fqcn = fqcn_of(src, text)

    build_error = None
    if not a.no_run:
        for old in glob.glob("target/surefire-reports/TEST-*.xml"):
            os.remove(old)
        pom = Path("pom.xml").read_text(encoding="utf-8") if Path("pom.xml").exists() else ""
        version = jacoco_version(pom)
        goals = ["test", "-Dmaven.test.failure.ignore=true"]
        if not ("jacoco-maven-plugin" in pom and "prepare-agent" in pom):
            goals = [f"org.jacoco:jacoco-maven-plugin:{version}:prepare-agent"] + goals
        code, out = run_maven(goals)
        if code != 0:
            build_error = maven_error(out)
        else:
            code, out = run_maven([f"org.jacoco:jacoco-maven-plugin:{version}:report"])
            if code != 0:
                build_error = "jacoco report failed:\n" + maven_error(out)

    total, failing = surefire_results()
    cov = jacoco_lines(fqcn) or {}
    method_cov = {n: c for n, c in cov.items() if first <= n <= last}
    ratio = round(sum(method_cov.values()) / len(method_cov), 3) if method_cov else 0.0
    sink = cov.get(a.line) if a.line in cov else None
    result = {
        "target": f"{fqcn.rpartition('.')[2]}.{name}",
        "fqcn": fqcn,
        "method_lines": [first, last],
        "tests_run": total,
        "tests_green": build_error is None and not failing,
        "failing_tests": failing,
        "build_error": build_error,
        "sink_line_covered": sink,
        "method_line_coverage": ratio,
        "needs_tests": sink is False or ratio < a.min_method_coverage,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
