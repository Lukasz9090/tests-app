---
name: vuln-fetch
description: Downloads the open security vulnerabilities of this project from SonarQube Cloud through the Web API (no MCP) and saves them to .vuln-agent/findings.json. Use it when the list of vulnerabilities must be refreshed before triage or repair, and whenever the user asks which vulnerabilities, security issues or Sonar findings the project has, even if they do not say "fetch".
---

# vuln-fetch

Goal: one file, `.vuln-agent/findings.json`, with the current and complete list of
security vulnerabilities from SonarQube Cloud, in the format that `vuln-triage` and
`vuln-repair` read.

This skill only downloads. It does not judge or fix anything: that is the job of the
next skills.

## Rules

- Use only the bundled script. Do not use MCP servers or the `sonar` CLI: the company
  rules do not allow them.
- Never show the token. Do not print `SONAR_TOKEN`, do not write it into a file,
  do not put it in a command line that you show to the user.
- Do not edit `findings.json` by hand and do not interpret the findings.

## Configuration

The script reads environment variables, or `KEY=value` lines from the local file
`.vuln-agent/sonar.env` (git-ignored; a real environment variable wins):

| Variable | Meaning |
|---|---|
| `SONAR_TOKEN` | required; a personal access token (My Account > Security). A Scoped Organization Token (`sqco_…`) can read, but `sonar_mark.py` cannot tag or comment with it |
| `SONAR_ORG`, `SONAR_PROJECT` | required; the organization key and the project key in SonarQube Cloud |
| `SONAR_BRANCH` or `SONAR_PR` | optional, to read a branch or a pull request |
| `REQUESTS_CA_BUNDLE` | optional, CA file when an antivirus or a proxy inspects HTTPS |

If `SONAR_TOKEN`, `SONAR_ORG` or `SONAR_PROJECT` is not set, stop and ask the user to set
it in their shell or in `.vuln-agent/sonar.env` (never ask them to paste the token into the
chat).

When Sonar does not return the source code (some tokens cannot read `api/sources/*`),
`code_snippet` is read from the local file and `code_snippet_source` is `local`.

## Steps

1. Run from the repository root:

   ```
   python .claude/skills/vuln-fetch/scripts/sonar_export.py --out .vuln-agent/findings.json --min-severity HIGH --fallback-severity MEDIUM
   ```

   The default for this skill is HIGH and higher (HIGH + BLOCKER). When there is
   nothing to do at that level (no issues, or all of them already have an agent tag:
   `agent-needs-human`, `agent-suspected-fp`, `agent-fix-pending`), the script takes
   MEDIUM and higher instead and prints a `WARNING:` about it. Change the values only when the user asks: "all" means no
   `--min-severity` and no `--fallback-severity`; a level the user names (for example
   "only blockers") means `--min-severity <LEVEL>` without `--fallback-severity`.
   Levels: `BLOCKER`, `HIGH`, `MEDIUM`, `LOW`, `INFO`.
   Other options: `--min-age-days N`, `--no-hotspots`, `--filter type` (old Sonar taxonomy).

2. Read the lines on stderr. They start with `ERROR:`, `WARNING:` or `INFO:`.

   | Message | What to do |
   |---|---|
   | `ERROR: HTTP 401` or `token is not valid` | stop; ask the user for a valid token |
   | `ERROR: SONAR_TOKEN / SONAR_ORG / SONAR_PROJECT is not set` | stop; ask the user to set the variable |
   | `ERROR: SSL error` | stop; tell the user to set `REQUESTS_CA_BUNDLE` to the company CA file (company proxy) |
   | `WARNING: nothing to do with severity … used the fallback …` | continue; tell the user that there was nothing to do at HIGH or higher (none, or all already handled by the agent), so the list has MEDIUM and higher |
   | `WARNING: the metrics show more vulnerabilities…` | continue, but tell the user: usually a wrong organization / project key or branch |

3. Give a short summary: the number of vulnerabilities by security severity
   (the last `INFO:` line), the number of hotspots, the filters used and the file path.

## Output

`.vuln-agent/findings.json`, overwritten on every run. One item per vulnerability:
`key`, `rule`, `message`, `status` (`OPEN` / `CONFIRMED`), `severity`, `security_severity`,
`impacts`, `file`, `start_line`, `end_line`, `tags`, `flows` (data path source → sink),
`created`, `url`, `code_snippet` (issue lines marked with `>`), `rule_info`.

`.vuln-agent/` is a work folder and is in `.gitignore`. Nothing from it goes to git.
