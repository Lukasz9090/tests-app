#!/usr/bin/env python3
"""
Eksport podatnosci (Vulnerabilities) i Security Hotspots z SonarQube Cloud (sonarcloud.io)
do pliku JSON gotowego do wykorzystania przez agenta naprawiajacego kod.

Wymagania:  pip install requests
Uzycie:
    python sonar_export.py --out findings.json

Token, organizacja i projekt sa wpisane ponizej (DEFAULT_*). Zmienne srodowiskowe
SONAR_TOKEN / SONAR_ORG / SONAR_PROJECT / SONAR_BRANCH / SONAR_PR maja pierwszenstwo.
"""
import argparse
import html
import json
import re
import os
import sys

import requests

# --- domyslne ustawienia (projekt testowy) ---
# UWAGA: token wpisany na sztywno - nie commituj tego pliku do publicznego repo.
DEFAULT_TOKEN = "sqco_XCfXOpmLFg8clUfY8WHA01R3C2aycoA5Hs4FjaSnIqb18R5vBnDwa0NShLA"
DEFAULT_ORG = "lukasz9090"
DEFAULT_PROJECT = "Lukasz9090_tests-app"

BASE_URL = os.environ.get("SONAR_URL", "https://sonarcloud.io")
PAGE_SIZE = 500          # maksimum dla api/issues/search i api/hotspots/search
MAX_RESULTS = 10_000     # twardy limit API: p * ps <= 10000
CONTEXT_LINES = 5        # ile linii kodu dookola problemu dolaczyc


def session_from_env() -> requests.Session:
    token = os.environ.get("SONAR_TOKEN") or DEFAULT_TOKEN
    if not token:
        sys.exit("Brak tokenu (SONAR_TOKEN lub DEFAULT_TOKEN)")
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {token}"
    return s


def get(s, path, **params):
    params = {k: v for k, v in params.items() if v is not None}
    r = s.get(f"{BASE_URL}{path}", params=params, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"{path} -> HTTP {r.status_code}: {r.text[:300]}")
    return r.json()


def paginate(s, path, list_key, **params):
    page = 1
    while True:
        data = get(s, path, p=page, ps=PAGE_SIZE, **params)
        items = data.get(list_key, [])
        yield from items
        total = data.get("paging", {}).get("total", data.get("total", 0))
        if page * PAGE_SIZE >= min(total, MAX_RESULTS) or not items:
            if total > MAX_RESULTS:
                print(f"UWAGA: {path} zwraca {total} wynikow, API pozwala pobrac max "
                      f"{MAX_RESULTS}. Zawez filtry (np. severity, katalog).", file=sys.stderr)
            break
        page += 1


# ---------- wzbogacanie: kod zrodlowy i opis reguly ----------
_rule_cache: dict = {}


def _strip_html(code: str) -> str:
    # api/sources/lines zwraca kod z podswietlaniem skladni w znacznikach <span>
    return html.unescape(re.sub(r"<[^>]+>", "", code or ""))


def snippet(s, component, start, end, branch, pr):
    """Fragment kodu wokol problemu. Uzywa api/sources/lines, ktore dziala
    takze tam, gdzie api/sources/raw zwraca 404 (np. brak uprawnien do pobrania pliku)."""
    if not start:
        return None
    end = end or start
    try:
        data = get(s, "/api/sources/lines", key=component,
                   **{"from": max(1, start - CONTEXT_LINES), "to": end + CONTEXT_LINES},
                   branch=branch, pullRequest=pr)
    except RuntimeError:
        return None
    return "\n".join(
        f"{l['line']:>5} {'>' if start <= l['line'] <= end else ' '} {_strip_html(l.get('code'))}"
        for l in data.get("sources", []))


def rule_info(s, rule_key, org):
    if rule_key not in _rule_cache:
        try:
            r = get(s, "/api/rules/show", key=rule_key, organization=org)["rule"]
            desc = r.get("htmlDesc") or "\n".join(
                sec.get("content", "") for sec in r.get("descriptionSections", []))
            num = rule_key.split(":S")[-1]
            _rule_cache[rule_key] = {
                "name": r.get("name"),
                # opis bywa pusty (np. bez zalogowania) - wtedy agent ma link do opisu reguly
                "description_html": desc or None,
                "url": f"https://rules.sonarsource.com/{r.get('lang', 'java')}/RSPEC-{num}/",
            }
        except RuntimeError:
            _rule_cache[rule_key] = {"name": None, "description_html": None, "url": None}
    return _rule_cache[rule_key]


def file_path(component: str, project: str) -> str:
    # component ma postac "<projectKey>:sciezka/do/pliku.java"
    return component.split(":", 1)[1] if component.startswith(project + ":") else component


# ---------- glowna logika ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="findings.json")
    ap.add_argument("--filter", choices=["impact", "type"], default="impact",
                    help="impact = impactSoftwareQualities=SECURITY (nowa taksonomia), "
                         "type = types=VULNERABILITY (starsza, wycofywana)")
    ap.add_argument("--no-hotspots", action="store_true")
    ap.add_argument("--no-enrich", action="store_true", help="bez pobierania kodu i opisow regul")
    args = ap.parse_args()

    # klucz organizacji w SonarCloud jest zawsze malymi literami (np. "lukasz9090");
    # z wielka litera api/issues/search zwraca po cichu 0 wynikow
    org = (os.environ.get("SONAR_ORG") or DEFAULT_ORG).lower()
    project = os.environ.get("SONAR_PROJECT") or DEFAULT_PROJECT
    branch = os.environ.get("SONAR_BRANCH")
    pr = os.environ.get("SONAR_PR")
    s = session_from_env()

    # 1) test tokenu
    if not get(s, "/api/authentication/validate").get("valid"):
        sys.exit("Token niepoprawny lub wygasl")

    # 1b) kontrola: liczba podatnosci z metryk - jesli wyszukiwanie zwroci mniej, cos jest nie tak
    try:
        m = get(s, "/api/measures/component", component=project,
                metricKeys="vulnerabilities,security_hotspots", branch=branch, pullRequest=pr)
        expected = {x["metric"]: int(x["value"]) for x in m["component"]["measures"]}
        print(f"Wg metryk: {expected}", file=sys.stderr)
    except (RuntimeError, KeyError, ValueError):
        expected = {}

    # 2) podatnosci
    sec_filter = ({"impactSoftwareQualities": "SECURITY"} if args.filter == "impact"
                  else {"types": "VULNERABILITY"})
    issues = list(paginate(s, "/api/issues/search", "issues",
                           organization=org, componentKeys=project,
                           branch=branch, pullRequest=pr,
                           resolved="false", additionalFields="_all", **sec_filter))
    print(f"Podatnosci: {len(issues)}", file=sys.stderr)
    if expected.get("vulnerabilities", 0) > len(issues):
        print("UWAGA: metryki pokazuja wiecej podatnosci niz zwrocilo wyszukiwanie. "
              "Sprawdz klucz organizacji/projektu, galaz albo sprobuj --filter type.", file=sys.stderr)

    # 3) security hotspots (osobny endpoint)
    hotspots = [] if args.no_hotspots else list(paginate(
        s, "/api/hotspots/search", "hotspots",
        projectKey=project, branch=branch, pullRequest=pr, status="TO_REVIEW"))
    print(f"Hotspoty do przegladu: {len(hotspots)}", file=sys.stderr)

    # 4) normalizacja do formatu dla agenta
    findings = []
    for it in issues:
        tr = it.get("textRange") or {}
        f = {
            "kind": "vulnerability",
            "key": it["key"],
            "rule": it["rule"],
            "message": it.get("message"),
            "severity": it.get("severity"),
            "impacts": it.get("impacts"),
            "file": file_path(it["component"], project),
            "start_line": tr.get("startLine", it.get("line")),
            "end_line": tr.get("endLine", it.get("line")),
            "tags": it.get("tags", []),
            "flows": it.get("flows", []),   # sciezka danych source -> sink (taint analysis)
            "url": f"{BASE_URL}/project/issues?id={project}&open={it['key']}",
        }
        findings.append((f, it["component"]))

    for h in hotspots:
        tr = h.get("textRange") or {}
        f = {
            "kind": "hotspot",
            "key": h["key"],
            "rule": h.get("ruleKey"),
            "message": h.get("message"),
            "severity": h.get("vulnerabilityProbability"),
            "security_category": h.get("securityCategory"),
            "file": file_path(h["component"], project),
            "start_line": tr.get("startLine", h.get("line")),
            "end_line": tr.get("endLine", h.get("line")),
            "url": f"{BASE_URL}/project/security_hotspots?id={project}&hotspots={h['key']}",
        }
        findings.append((f, h["component"]))

    out = []
    for f, component in findings:
        if not args.no_enrich:
            f["code_snippet"] = snippet(s, component, f["start_line"], f["end_line"], branch, pr)
            if f["rule"]:
                f["rule_info"] = rule_info(s, f["rule"], org)
        out.append(f)

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump({"project": project, "organization": org, "branch": branch,
                   "pull_request": pr, "count": len(out), "findings": out},
                  fh, ensure_ascii=False, indent=2)
    print(f"Zapisano {len(out)} pozycji do {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
