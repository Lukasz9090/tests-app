#!/usr/bin/env python3
"""Run PIT on the target class only and report the surviving mutants.

Invokes the mutationCoverage goal directly: nothing is compiled here, PIT reuses
the classes built by tc_run_tests.py and drives the tests itself. The tests are
the same discovered set tc_run_tests.py ran (human and AI alike).

Usage:
  python tc_mutation.py <target> --repo . --run <id|latest> [--label entry]
                     [--module M] [--gate 0.7] [--tests A,B]
Output:
  <run>/checks/mutation-<label>.md
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import tc_common as c

GATE_KEY = "mutation_score_target_scope"
# PIT's own DetectionStatus: these count as detected in PIT's mutation score.
DETECTED = {"KILLED", "TIMED_OUT", "NON_VIABLE", "MEMORY_ERROR", "RUN_ERROR", "EQUIVALENT"}
# Matched against the EXTRACTED error only, never the whole log: PIT prints its
# plugin inventory on every run ("Detect missing JUnit5 plugin", "Adding
# org.pitest:pitest-junit5-plugin to SUT classpath"), so scanning the full output
# diagnoses a missing junit5 plugin on runs that have one.
UNAVAILABLE_MARKERS = (
    "no test framework",
    "unknown test framework",
    "unable to determine test framework",
    "missing junit5 plugin",
    "found 0 tests",
    "no tests found",
)


def text(node, tag: str) -> str:
    child = node.find(tag)
    return (child.text or "").strip() if child is not None else ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    c.add_common_args(parser)
    parser.add_argument("--gate", type=float, default=None)
    parser.add_argument("--pit-version", default=None)
    parser.add_argument("--tests", default=None, help="explicit comma-separated test classes")
    args = parser.parse_args()

    name = f"mutation-{args.label}.md"
    directory = None

    try:
        repo, directory, target = c.open_run(args)
        fqcn, module, method = target.fqcn, target.module, target.method
        gate = c.gate_value(repo, GATE_KEY, args.gate)
        pit = c.tool_version(repo, "pit", args.pit_version, module)

        tests = (
            [t.strip() for t in args.tests.split(",") if t.strip()]
            if args.tests
            else [fq for fq, _ in c.discover_test_classes(repo, target)[0]]
        )
        if not tests:
            raise c.CheckError(f"no test class exercises {target.cls} - nothing to mutate against")

        # PIT runs on this module alone: the -am the tests check needed is gone here.
        install = (f"the module's dependencies are not installed in the local repository - run "
                   f"`mvn -DskipTests install -pl {module} -am` once, then re-run")
        tests_report = c.checks_dir(directory) / f"tests-{args.label}.md"
        if tests_report.exists() and c.payload(tests_report).get("dependencies_missing"):
            raise c.CheckError(f"{install} (the tests check had to build them with -am)")

        command = (
            c.mvn_base(repo)
            + c.module_args(module)
            + [
                f"org.pitest:pitest-maven:{pit}:mutationCoverage",
                # both spellings: bare properties work when the pom leaves targetClasses
                # unset, the pit.* ones when the pom uses ${pit.targetClasses} indirection.
                # A literal value inside <configuration> always wins over -D, so a pom that
                # hardcodes a package makes narrow scoping impossible - reported below.
                f"-DtargetClasses={fqcn}",
                f"-DtargetTests={','.join(tests)}",
                f"-Dpit.targetClasses={fqcn}",
                f"-Dpit.targetTests={','.join(tests)}",
                "-DoutputFormats=XML",
                "-DtimestampedReports=false",
                f"-Dthreads={c.pit_threads(repo)}",
                # No -DhistoryInputFile/-DhistoryOutputFile: since PIT 1.23.0 history
                # (incremental analysis) needs an external plugin, and without one PIT
                # fails with "History has been enabled but no history plugin has been
                # installed/activated". Every round runs all mutants of the target.
            ]
        )

        started = time.time() - 2
        clock = time.time()
        code, output = c.run(command, repo, timeout=c.maven_timeout(repo),
                                 log_path=c.checks_dir(directory) / f"maven-mutation-{args.label}.log")
        maven_seconds = time.time() - clock
        log = c.checks_dir(directory) / f"maven-mutation-{args.label}.log"   # written live by c.run
        found = c.recent_files(c.module_dir(repo, module), "**/mutations.xml", started,
                               prefer=("target/pit-reports/mutations.xml",))
        xml_path = found[-1] if found else c.module_dir(repo, module) / "target" / "pit-reports" / "mutations.xml"

        if not found:
            failure = c.maven_error(output)
            lowered = failure.lower()
            # Only blame <outputFormats> when Maven itself succeeded: a failed build can
            # leave an old pit-reports folder behind and hide the real error.
            if code == 0 and xml_path.parent.exists():
                reason = (
                    f"pit-reports exists but mutations.xml does not - add XML to <outputFormats> "
                    f"in the pom (a literal value there overrides -DoutputFormats); full log: {log}"
                )
                c.finish(directory, name, "Check: mutation",
                         [reason[:300]], {"status": "SKIPPED_UNAVAILABLE", "reason": reason}, 2)
                return c.fail(reason)
            if c.needs_also_make(output):
                reason = f"{install}; full log: {log}"
            elif any(marker in lowered for marker in UNAVAILABLE_MARKERS):
                reason = (
                    "PIT could not run the tests - with JUnit 5 add org.pitest:pitest-junit5-plugin "
                    "to the pom (a test-scoped dependency is enough); "
                    f"full log: {log}"
                )
            else:
                reason = "mutations.xml not produced (maven exit %s, full log: %s):\n%s" % (
                    code, log, failure)
            c.finish(directory, name, "Check: mutation",
                     [reason[:300]], {"status": "SKIPPED_UNAVAILABLE", "reason": reason}, 2)
            return c.fail(reason)

        root = c.parse_xml(xml_path)
        killed = 0
        survivors = []
        total = 0
        for mutation in root.iter("mutation"):
            mutated_class = text(mutation, "mutatedClass")
            mutated_method = text(mutation, "mutatedMethod")
            if not (mutated_class == fqcn or mutated_class.startswith(fqcn + "$")):
                continue
            if method and mutated_method != method and not mutated_method.startswith(f"lambda${method}$"):
                continue
            total += 1
            status = (mutation.get("status") or "").upper()
            if status in DETECTED:
                killed += 1
            else:
                survivors.append(
                    {
                        "line": int(text(mutation, "lineNumber") or 0),
                        "method": mutated_method,
                        "mutator": text(mutation, "mutator").split(".")[-1],
                        "status": status,
                    }
                )

        scope = f"{fqcn}.{method}" if method else fqcn
        score = round(killed / total, 4) if total else 1.0
        passed = score >= gate
        data = {
            "status": "PASSED" if passed else "FAILED",
            "scope": scope,
            "score": score,
            "gate": gate,
            "killed": killed,
            "survived": sum(1 for s in survivors if s["status"] == "SURVIVED"),
            "no_coverage": sum(1 for s in survivors if s["status"] == "NO_COVERAGE"),
            "survivors": sorted(survivors, key=lambda s: s["line"])[:60],
            "maven_seconds": round(maven_seconds, 1),
        }
        if not total:
            data["reason"] = "no mutants generated for this scope"
        summary = [
            f"{scope}: score {score:.0%} of {total} mutants (gate {gate:.0%})",
            "survivors: "
            + (", ".join(f"{s['line']}/{s['mutator']}" for s in data["survivors"][:12]) or "none"),
            f"maven took {round(maven_seconds)}s for {total} mutants "
            f"(PIT re-runs the tests once per mutant)",
        ]
        if passed:
            c.trim_log(log)   # a green check keeps only the tail of its maven log
        return c.finish(directory, name, "Check: mutation", summary, data, 0 if passed else 1)

    except c.CheckError as exc:
        if directory is not None:
            c.finish(directory, name, "Check: mutation",
                     [str(exc)[:300]], {"status": "SKIPPED_UNAVAILABLE", "reason": str(exc)}, 2)
        return c.fail(str(exc))


if __name__ == "__main__":
    sys.exit(main())