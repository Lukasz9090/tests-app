# Triage checklist

Answer each question with a line from the code. "I think" is not evidence.

## 1. Source – where does the data come from?

- From the user? HTTP parameter (`@RequestParam`, `@PathVariable`, `@RequestBody`),
  header, cookie, uploaded file, message queue, data from another system → **untrusted**.
- From a constant, an enum, a config file the users cannot change, a value the code
  computes itself → **trusted**. A taint finding with a trusted source is a candidate
  for `false_positive`.
- Follow `flows` in the finding: every step is `file` + `textRange`. If `flows` is empty,
  find the callers yourself (search for the method name).

## 2. Sanitizing – is the data cleaned on the way?

- Strong typing: `@RequestParam Long id`, `UUID`, `enum` – only safe values pass.
- Validation with an allow list (`if (!ALLOWED.contains(x)) throw …`),
  a strict regex (`^[a-z0-9]{1,20}$`), Bean Validation (`@Pattern`) that is really active.
- Escaping or encoding that is right for the sink (SQL parameter, HTML encoding,
  removing `\r` and `\n` before logging).
- Sonar does not know every custom helper. If a helper sanitizes the data, read its
  code: it must really do it, for this sink.

## 3. Reachability – can an attacker reach this code?

- Called from a public entry point (controller, listener, scheduled job with outside data)?
- Code that is only in tests, dead code, code for local development only
  (`@Profile("dev")`) → lower risk. Dead code is still not a `false_positive` by itself:
  say it in the reasoning and use `needs_human` if you are not sure.

## 4. Context of use – is the weak thing used for something that matters?

| Code | Dangerous | Not dangerous |
|---|---|---|
| MD5 / SHA-1 | password hash, signature | checksum of a file, cache key |
| `java.util.Random` | token, password, session id, OTP | shuffle a list in the UI, test data, jitter |
| logging user data | password, token, personal data, raw input with `\r\n` | a fixed text, an id the system made |
| `printStackTrace()` | web app: stack trace in logs/console, information leak | small CLI tool for developers |

## 5. Duplicates – is it the same problem as another issue?

- Another issue on the same lines (`selected.same_lines`), e.g. `javasecurity:S3649` and
  `java:S2077` on one SQL line → put its key in `related`. The verdict is the same for both;
  one fix closes both.

## 6. Risk of the fix – can a fix break something?

Even a real issue gets `needs_human` when the fix needs:

- a data migration (e.g. a new password hash algorithm: stored hashes no longer match),
- a change of the public API contract (HTTP method, response format, method signature),
- new configuration, a new dependency or a decision about business behavior,
- `selected.policy.auto_fix` is `false` (the `reason` says why).

## Result

- Untrusted source + no real sanitizing + reachable + dangerous context → `true_positive`.
- Clear evidence that one link of the chain is missing → `false_positive`, but only with
  `confidence: high`.
- Real, but the fix is risky (point 6) → `needs_human` with the reason.
- Anything unclear → `needs_human`.

Confidence: `high` = every point backed by a line of code; `medium` = one point is an
assumption; `low` = more than one assumption.
