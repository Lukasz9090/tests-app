---
name: vuln-repair
description: Fixes ONE SonarQube vulnerability with the verdict true_positive (or status CONFIRMED) and changes ONLY the lines of the issue. Creates the branch fix/sonar-<key>, adds characterization tests through the tc-agent protocol when the method has no tests, makes the fix from the Sonar rule description and data flow, and checks it with the unchanged tests. Use it after vuln-triage, whenever a Sonar vulnerability should be fixed, patched or remediated, even if the user only says "fix this Sonar issue".
---

# vuln-repair

## THE MAIN RULE – read this first

**The fix changes only the vulnerability. If the issue is on one line, one line changes.**

Allowed area = the issue lines (`start_line`..`end_line`) **+ the import block**.
Nothing else, unless `rules-policy.yaml` gives the rule `extra_lines` (always inside the
same method).

Not allowed in the fix:

- refactoring, renaming, extracting methods, fixing other things "while you are there",
- fixing other issues or code smells in the same method (e.g. unclosed resources are rule
  `S2095` – do not touch them, no try-with-resources),
- formatting, indentation, import order, whitespace,
- editing or removing comments,
- changing method signatures, the API contract, or adding dependencies to `pom.xml`,
- **changing any test** – tests written by people or by tc-agent. A failing test means the
  fix changes the contract.

Why so strict: a reviewer must see at a glance that the change does exactly one thing.
A small diff is easy to trust and easy to revert; a "nice" bigger diff is neither.

Examples (tests-app):

| Issue | Line | Fix | Changed lines |
|---|---|---|---|
| S2245 `generateToken` | 77 `Random random = new Random();` | `Random random = new SecureRandom();` | 1 + import |
| S3752 `findUsers` | 37 `@RequestMapping("/users")` | `@GetMapping("/users")` | 1 (+ import if missing) |
| S4507 `hashPassword` | 69 `e.printStackTrace();` | `logger.error("Hashing failed", e);` | 1 |
| S5145 `checkAndSaveNewPass` | 36 `logger.info("pass: {}", pass);` | `logger.info("password change requested");` | 1 |
| S5145 `findUsers` | 39 `logger.info("Searching users: " + name);` | remove `\r` and `\n` from `name` in this line | 1 |
| S3649 / S2077 `findUsersByName` | 50 (+49 creates the `Statement`) | `PreparedStatement` + `setString`, **no** try-with-resources | 49–50 + 1 new (`extra_lines: 2`) |

## Other rules

- One vulnerability per run.
- Never merge. Never push to `main` / `master`.
- Do not get around the freshness guard of tc-agent: no `--interactive`, no `--max-rounds`,
  no change in the tc-agent profile.
- Every `needs_human` ends with the cleanup in "Stop as needs_human" below.

Scripts are in `.claude/skills/vuln-repair/scripts/` (below: `$S`). Run everything from the
repository root.

## Input

- `run_id` and the issue `key` – usually from `vuln-triage`.
- The verdict: `true_positive` for this key in `.vuln-agent/runs/<run-id>/triage.json`,
  or `status: CONFIRMED` in the finding. Without one of them, stop and run `vuln-triage` first.

Get the finding (it also checks freshness, tags and existing branches, and adds the policy):

```
python $S/select_next.py --run-id <run-id> --id <key>
```

If `selected` is `null`, show the `skipped` reason and stop.

## Preconditions (otherwise stop)

- No changes in tracked files: `git status --porcelain --untracked-files=no` prints nothing.
  Otherwise stop and tell the user – never stash or discard their work.
- No untracked files under `src/`: `git status --porcelain -- src/` prints no `??` lines.
  Untracked files stay in the working tree when you switch branches and Maven compiles them,
  so they can break the build on the base branch (e.g. tests for a method the base branch
  does not have). Untracked files elsewhere are fine. Otherwise stop and tell the user which
  files – never move, stash or delete them.
- The base branch (step 2) has the tooling: each of these prints nothing
  (`git cat-file -e origin/<base>:<path>`):
  `.claude/skills/vuln-repair/scripts/baseline.py`,
  `.github/agents/tc-agent/tc-orchestrator.agent.md`,
  `.github/tc-agent-project-config/profile.md`.
  After the switch, `$S`, `$P` and the tc-agent profile are read from the base branch, so a
  missing file there makes the run fail half-way. Otherwise stop and tell the user to merge
  the skills, tc-agent and its project config into `<base>` (or to name another base branch).
- `selected.policy.auto_fix` is `true`. If it is `false`: stop as `needs_human` with
  `policy.reason` (no branch was created, so there is nothing to clean up).

## Steps

Remember the current branch (`git branch --show-current`) – you return to it on a stop.

**1. Policy.** Read `selected.policy`: `auto_fix` and `extra_lines`.

**2. Branch.** The base branch is the one the user named; otherwise `main` or `master`,
the one that exists on `origin`. Then:

```
git fetch origin
git switch -c fix/sonar-<key> origin/<base>
```

Check that the issue lines in the file still look like `code_snippet` (lines marked `>`).
If the code is different, stop as `needs_human`: "the code changed after the Sonar scan".

**3. Baseline.**

```
python $S/baseline.py --file <file> --line <start_line>
```

It prints `target` (`Class.method`), `method_lines`, `tests_green`, `needs_tests`.
`tests_green: false` → stop as `needs_human`: "tests are red before the fix" (with
`failing_tests` / `build_error`).

**4. Test safety net** – only when `needs_tests: true`.

You run the tc-agent protocol yourself, in this conversation. Do not start `tc-orchestrator`
as a subagent: subagents cannot start their own subagents, so it would not work.

- `$P` = `.github/agents/tc-agent` if it exists, else `~/.claude/agents/tc-agent`, else
  `~/.copilot/agents/tc-agent`.
- Read `$P/tc-orchestrator.agent.md`, the sections "Per target" and "Never", and follow them
  for one target. The protocol lives there; do not use an older copy from memory.
- Your fixed options: `--mode characterization --commit`. Never `--interactive`, never `--max-rounds`.

  ```
  python $P/scripts/tc_orchestrate.py start <target> --repo . --mode characterization --commit
  ```

- Then loop on `state` and do exactly its `next_action`
  (PLAN / GENERATE / REVIEW → run the `tc-planner` / `tc-generator` / `tc-reviewer` role
  as a subagent; WAIT → wait and ask `state` again; FINISH → run `finish`).
  The script decides the next step, not you.
- In Claude Code the tc roles are not registered agent types (they are Copilot agent files).
  Start each role with the Agent tool, `subagent_type: general-purpose`, and a prompt of
  exactly three parts: "Your instructions are in `$P/<role>.agent.md`: read that file first
  and follow it as your system prompt.", the target, and the `dispatch` object as printed.
  Ignore the `model:` line of the agent file.
- Give a subagent ONLY the target and the `dispatch` object from `state`. Say nothing about
  the vulnerability: characterization tests must describe what the code does today, not
  what you are going to change.
- The branch `fix/sonar-<key>` is not protected, so `finish` commits the tests on it
  (commit `[TC-AGENT] …`).
- Outcome: `DONE` or `DONE_PARTIAL` → continue. `RED`, `BLOCKED`, `ESCALATED` → stop as
  `needs_human` with the reason from the tc-agent report.

**5. Understand the problem.** Read `rule_info` (if `description_html` is empty, open
`rule_info.url`), the `flows` path (source → sink) and the file. Decide what exactly on the
issue line is the problem. Example: for S5145 in `checkAndSaveNewPass` the flow shows that a
**password** from `@RequestParam` goes to the log – the right fix is to not log the
password, not to remove `\r\n`.

**6. Fix.** Change only the allowed area: the issue lines, imports, and at most
`extra_lines` more lines in the same method (`method_lines` from step 3).
No new dependencies, no signature changes. Keep the result format of the method
(e.g. the prefix and the range of a token).

**7. Scope check (always, after every attempt, before the tests).**

```
git diff -U0
```

- Only the vulnerable file may be in the diff (`git diff --name-only`).
- List every changed line. For each one check: is it in `start_line..end_line`, in the
  import block, or (with `extra_lines`) inside the same method and within the limit?
- Undo every change outside the area (edit the line back to the exact original) and run the
  check again.
- If the fix cannot work inside the area → stop as `needs_human`: "the fix needs a wider
  change than the issue lines" (say which lines it would need).

**8. Verify** – build and all module tests, **without any change in the tests**:

```
python $S/baseline.py --file <file> --line <the changed issue line>
```

- `tests_green: true` → step 9.
- Any failing test → the fix changes the contract. Try another fix (max 2 more attempts,
  use the error text; every attempt goes again through step 7). After that, stop as
  `needs_human` with the test name and "expected / got" from `failing_tests`.
  Typical cases that go to a human, and that is correct: a characterization test froze the
  behavior for strange input (e.g. `findUsersByName("O'Brien") → []`), or a test calls an
  endpoint with POST after you changed `@RequestMapping` to `@GetMapping`.

**9. Commit** – production code only:

```
git add <file>
git commit -m "fix(security): <what, short> (<rule>)" -m "<body>"
```

Body: the Sonar link (`url`), the changed lines (e.g. `MyService.java: 49-50, +1 line; import`),
and the issues closed by the same change: keys from `selected.same_lines` whose lines are in
the changed area (e.g. `java:S2077 AaJu…Fmi`).

**10. Final check.** `git diff origin/<base>...HEAD --stat`: apart from the `[TC-AGENT]`
commits from step 4, only the vulnerable file is changed.

**11. Publish – only when the user asked for it** (default: local commit only).
`git push -u origin fix/sonar-<key>`, then a PR with: the issue (Sonar link), the triage
verdict, the changed lines, the test results (all green, tests unchanged).

**12. Sonar.** Comment: "🤖 Agent fix ready on branch fix/sonar-<key> (<PR link or 'local
commit'>). Changed lines: … . Tests: all green, no test changed. run: <run-id>". Then:

```
python $S/sonar_mark.py --issue <key> --tag agent-fix-pending --comment-file .vuln-agent/runs/<run-id>/comment-<key>.md
```

**13. Report.**

```
python $S/report.py --run-id <run-id> --outcome fixed --key <key> --rule <rule> --file <file> --line <start_line> --summary "<what changed>" --url <url> --branch fix/sonar-<key> --fixes-also <keys from step 9>
```

Then show the user `.vuln-agent/report.md`, the commit and the diff.

## Stop as needs_human

1. Undo your uncommitted changes in the vulnerable file: `git restore <file>`.
2. Go back: `git switch <the branch you started on>`.
3. Delete the branch you created: `git branch -D fix/sonar-<key>` (this also drops the
   `[TC-AGENT]` test commits – that is on purpose, nothing stays in the repo).
4. Write the comment (`🤖 Agent repair: NEEDS A HUMAN DECISION`, the reason, the failing
   test and "expected / got" if any, `run: <run-id>`) to
   `.vuln-agent/runs/<run-id>/comment-<key>.md` and run
   `python $S/sonar_mark.py --issue <key> --tag agent-needs-human --comment-file …`.
5. `python $S/report.py … --outcome needs_human --summary "<reason>"`.
6. Tell the user the reason in one or two sentences.
