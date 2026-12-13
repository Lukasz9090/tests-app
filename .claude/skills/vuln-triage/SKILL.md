---
name: vuln-triage
description: Decides if ONE SonarQube vulnerability is real and exploitable (true_positive / false_positive / needs_human), from the code, the data flow and the context. Never changes code. Use it before any vulnerability is repaired, and whenever the user asks if a Sonar finding is real, is a false alarm, or makes sense, even if they do not say "triage".
---

# vuln-triage

Goal: do not fix false alarms, and do not touch things that need a human decision.

Your role is the sceptic. You ask "prove that this is dangerous", not "how do I fix it".

## Rules

- **Never change code** and never suggest a fix. Read only.
- `false_positive` only with `confidence: high` AND concrete evidence in the code
  (a line and a mechanism, e.g. "line 38: `@RequestParam Long id` – only numbers can reach the query").
  When in doubt, the verdict is `needs_human`, never `false_positive`.
  Why: a wrong false positive hides a real vulnerability; a wrong `needs_human` only costs
  a person a few minutes.
- Never change the status of an issue in Sonar (no False Positive, no Accept).
  You only add a tag and a comment. The status is a human decision.
- Never question the status `CONFIRMED`: a human already said the issue is real.

## Input

One finding from `.vuln-agent/findings.json`, plus the code of the repository.

If the user did not name an issue, choose it with the script (never choose yourself):

```
python .github/skills/vuln-repair/scripts/select_next.py [--run-id <id>] [--id <key>] [--rule <rule>]
```

It prints JSON with `run_id`, `selected` (or `null`) and `skipped`. Keep the `run_id`:
every file of this run uses it. If `selected` is `null`, show the `skipped` reasons and stop.
If `findings.json` does not exist, run the `vuln-fetch` skill first.

## Steps

1. **Confirmed by a human.** If `status` is `CONFIRMED`: verdict `true_positive`,
   `confidence: high`, reasoning "confirmed by a human in Sonar". Go to step 5.

2. **Read the code.** Read the whole file of the finding, and every file on the `flows`
   path (source → sink). Read the callers of the method when you need to know how data
   reaches it.

3. **Go through the checklist** in `references/checklist.md`:
   source, sanitizing, reachability, context of use, duplicates, risk of the fix.
   Also read `selected.policy`: `auto_fix: false` means a fix needs a human decision
   (the `reason` says why) → `needs_human`, even when the issue is real.

4. **Check the patterns** for the vulnerability category in
   `references/false-positive-patterns.md`.

5. **Write the verdict** to `.vuln-agent/runs/<run-id>/triage.json`. The file holds a
   list, because one run can judge up to 5 candidates. Read the file if it exists, add your
   verdict to `verdicts`, write the whole file again:

   ```json
   {
     "run_id": "20261213-141000",
     "verdicts": [
       {
         "key": "AaJuAkB8WdvghL1MHFmq",
         "rule": "javasecurity:S3649",
         "file": "src/main/java/com/testsapp/service/MyService.java",
         "line": 50,
         "verdict": "true_positive",
         "confidence": "high",
         "reasoning": "2-5 sentences: why",
         "evidence": [{"file": "…/MyController.java", "line": 38, "note": "source: @RequestParam String name"}],
         "related": ["AaJuAkB8WdvghL1MHFmi"],
         "needs_human_reason": null
       }
     ]
   }
   ```

   `verdict`: `true_positive` | `false_positive` | `needs_human`.
   `confidence`: `high` | `medium` | `low`.
   `related`: other issues on the same lines (`selected.same_lines` lists them).
   `needs_human_reason`: one sentence, only for `needs_human`.

6. **Mark it in Sonar** – only for `false_positive` and `needs_human`.
   Write the comment to `.vuln-agent/runs/<run-id>/comment-<key>.md` (template below), then:

   ```
   python .github/skills/vuln-repair/scripts/sonar_mark.py --issue <key> --tag <tag> --comment-file .vuln-agent/runs/<run-id>/comment-<key>.md
   ```

   | Verdict | Tag |
   |---|---|
   | `false_positive` | `agent-suspected-fp` |
   | `needs_human` | `agent-needs-human` |

   If the script fails (for example HTTP 403), report it and continue: the verdict file is
   still valid.

7. **Add it to the run report:**

   ```
   python .github/skills/vuln-repair/scripts/report.py --run-id <id> --outcome <suspected_fp|needs_human> --key <key> --rule <rule> --file <file> --line <line> --summary "<one short sentence>" --url <url>
   ```

   A `true_positive` is not reported here: `vuln-repair` reports the result of the fix.

8. **Answer the user** with the verdict, the confidence, the reasoning and the evidence lines.
   For `true_positive`, say that the next step is the `vuln-repair` skill (same `run_id`).
   For the other verdicts, say that you can judge the next candidate
   (`select_next.py --run-id <id>`); stop after 5 candidates in one run.

## Comment template for Sonar

```markdown
🤖 Agent triage: PROBABLY A FALSE POSITIVE (confidence: high)

Reason: <1-3 sentences>
Evidence: <file:line – what the code does>

Suggested decision: mark the issue as False Positive.
If you do not agree: change the status to Confirmed - the agent will fix it in the next run.
run: <run-id>
```

For `needs_human`, the first line is `🤖 Agent triage: NEEDS A HUMAN DECISION`, the
"Reason" says what the human must decide (for example a data migration or an API change),
and the suggested decision is "fix it by hand or assign it to the owner of the code".
