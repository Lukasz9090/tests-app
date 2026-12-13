# Patterns by category

For each category: typical false positives, and the cases that only LOOK like false
positives. A pattern is a hint, not evidence – always confirm it in the code.

## SQL injection (javasecurity:S3649, java:S2077)

Often a false positive:
- the concatenated value is a constant, an enum `name()`, or a number type (`long`, `Long`, `UUID`),
- the value is checked against an allow list before (e.g. a column name for `ORDER BY`).

Looks safe, but is NOT:
- `String` parameter "validated" only with `isBlank()` or a length check,
- escaping by hand (`replace("'", "''")`) – treat it as unsafe,
- the value comes from the database but was first written there by a user (stored injection).

## Log injection (javasecurity:S5145)

Often a false positive:
- the logged value is a number, an enum, a UUID, or an id the system created,
- the logger pattern already encodes CR/LF (check the logging config, e.g. `%replace(%msg){'[\r\n]',''}`
  or a JSON encoder) – only with evidence in the config file.

Looks safe, but is NOT:
- `{}` placeholders in SLF4J do not remove `\r\n`,
- a password, token or personal data in the log is a real problem even without CR/LF
  (the fix is: do not log it).

## Weak hashing (java:S4790)

Often a false positive:
- the hash is a checksum, an ETag, a cache key, or a non-security id.

Looks safe, but is NOT:
- any hash of a password or a secret, a signature, an integrity check against an attacker.
- A real issue here usually needs `needs_human`: a new algorithm needs a migration of the
  stored hashes (see `rules-policy.yaml`).

## Weak random (java:S2245)

Often a false positive:
- shuffling, sampling, retry jitter, test data, UI colors.

Looks safe, but is NOT:
- tokens, passwords, reset codes, session ids, OTP, anything with "token" or "key" in the
  name of the method or of the result.

## Debug features (java:S4507 – printStackTrace, debug output)

Often a false positive:
- code in `src/test`, a small developer CLI tool.

Looks safe, but is NOT:
- a web application: the stack trace goes to stdout/stderr and can leak internal details.
  This is usually `true_positive` with `confidence: low` or `medium` (low impact, easy fix).

## HTTP method not set (java:S3752 – @RequestMapping without method)

Often a false positive:
- the endpoint is safe for every HTTP method and does not change state, AND CSRF protection
  is active – only with evidence.

Looks safe, but is NOT:
- the endpoint changes state, or reads private data; GET and POST both accepted means CSRF
  is possible. Usually `true_positive`, `confidence: low`.
- If a test or a known client uses POST on this endpoint, the fix changes the API contract →
  mention it in the reasoning (vuln-repair will stop on a failing test).

## Hotspots (kind: hotspot)

Hotspots are not vulnerabilities: they ask for a review. `select_next.py` skips them in the PoC.
If the user asks about one, give an opinion, but do not tag it.
