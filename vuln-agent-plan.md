# Vuln-agent — plan PoC

Agent, który automatycznie naprawia podatności zgłaszane przez SonarQube Cloud (później również Fortify).
Dokument zbiera ustalenia architektoniczne oraz specyfikację skilli do zbudowania (np. przez skill-creator).

Stan na: 2026-12-13 (wersja 4: kontrakt się nie zmienia — agent nigdy nie modyfikuje testów, 4.4a)
Projekt testowy: `Lukasz9090_tests-app` (organizacja `lukasz9090`), gałąź `master`

---

## 1. Cel i zakres PoC

**Cel:** jeden przebieg agenta = jedna podatność przeanalizowana i (jeśli ma to sens) naprawiona,
z siatką testów charakteryzacyjnych, weryfikacją i gałęzią z poprawką.

**W zakresie PoC**

- pobieranie podatności z SonarQube Cloud przez Web API,
- triage: czy podatność jest prawdziwa,
- naprawa jednej podatności na przebieg,
- dopisanie testów charakteryzacyjnych przez istniejący `tc-agent`, gdy metoda nie ma testów,
- oznaczanie w Sonarze podatności, które wymagają decyzji człowieka,
- raport z przebiegu.

**Poza zakresem PoC (później)**

- rezerwacja podatności (równoległe przebiegi wielu deweloperów),
- uruchamianie z Jenkinsa i powiadomienia mailowe,
- Fortify (FoD / SSC),
- skill-orkiestrator spinający całość jednym poleceniem.

---

## 2. Ograniczenia i założenia

| Ograniczenie | Konsekwencja |
|---|---|
| Wytyczne organizacji: **bez serwerów MCP** | dane z Sonara wyłącznie przez Web API (`sonar_export.py`); oficjalne pluginy Sonara opierające się na MCP odpadają |
| Platforma: **GitHub Copilot** (custom agents + skills) | skille w `.github/skills/`, `tc-agent` jako subagent |
| Docelowo **bez człowieka w pętli** | testy wyłącznie w trybie `characterization`; wszystkie decyzje deterministyczne (skrypty), model nie wybiera kolejności |
| **Nie betonujemy świeżego kodu** | pliki zmienione < 7 dni temu są pomijane — bez obchodzenia freshness guard w `tc-agent` |
| **Żadnych śmieci w repo projektu** | żadnych commitów/gałęzi „rezerwacyjnych”; do repo trafia tylko gałąź z poprawką; pliki robocze w `.vuln-agent/` (w `.gitignore`) |
| Agent **nigdy sam** nie zamyka podatności w Sonarze | tylko tagi + komentarze; status False Positive / Accepted ustawia człowiek |
| **Zmiana dotyka wyłącznie podatności** | podatność w 1 linii → zmieniona 1 linia (+ ewentualnie import); obowiązkowa samokontrola `git diff` w skillu naprawy (patrz 4.0) |

---

## 3. Architektura

### 3.1 Mapa

```
[1] vuln-fetch ──► .vuln-agent/findings.json
                           │
                    select_next.py  (deterministyczny wybór JEDNEJ podatności)
                           │
                           ▼
                   [2] vuln-triage ───────────────┐
                           │ true_positive         │ false_positive / needs_human
                           ▼                       ▼
                   [3] vuln-repair          sonar_mark.py → tag + komentarz w Sonarze
                           │                       │
              brak testów? ─► subagent tc-agent    │
                           │ (characterization)    │
                           ▼                       │
                 naprawa → build/testy             │
                           │                       │
                           ▼                       ▼
                 gałąź fix/sonar-<key>      .vuln-agent/report.md / report.json
```

### 3.2 Przebieg jednego runu

```
1. fetch            sonar_export.py → findings.json
2. select           select_next.py → 1 kandydat (albo NONE)
3. triage           werdykt + uzasadnienie
      ├─ false_positive → tag agent-suspected-fp + komentarz → wróć do 2 (max 5 kandydatów na przebieg)
      ├─ needs_human    → tag agent-needs-human  + komentarz → wróć do 2
      └─ true_positive  ↓
4. repair
   4.1 gałąź fix/sonar-<key> z aktualnego main/master
   4.2 baseline: testy + JaCoCo   (czerwone → needs_human, koniec)
   4.3 metoda niepokryta? → subagent tc-agent (characterization, --commit)
         DONE/DONE_PARTIAL → dalej;  RED/BLOCKED/ESCALATED → needs_human, koniec
   4.4 poprawka TYLKO w liniach podatności (opis reguły + flows z Sonara, polityka z rules-policy.yaml)
   4.5 kontrola zakresu: git diff -U0, cofnij wszystko poza liniami podatności
   4.6 build + testy
         wszystko zielone (bez zmian w testach)      → 4.7
         padł jakikolwiek test                       → poprawka zmienia kontrakt: max 2 ponowienia,
                                                       potem needs_human (z nazwą testu i różnicą)
   4.7 commit, (push + PR — konfigurowalne), tag agent-fix-pending + komentarz z linkiem
5. report           report.md + report.json
```

### 3.3 Pliki robocze (`.vuln-agent/`, w `.gitignore`)

| Plik | Kto pisze | Zawartość |
|---|---|---|
| `findings.json` | vuln-fetch | aktualny obraz podatności z Sonara (nadpisywany co przebieg) |
| `runs/<run-id>/triage.json` | vuln-triage | werdykt dla ocenianych kandydatów |
| `runs/<run-id>/repair.json` | vuln-repair | wynik naprawy, diff, weryfikacja |
| `report.md`, `report.json` | vuln-repair / koniec przebiegu | podsumowanie przebiegu (później wejście dla Jenkinsa) |

**Stan trwały nie jest trzymany lokalnie.** Źródła prawdy:

- **Sonar** — czy podatność jest otwarta, jej status (`OPEN` / `CONFIRMED` / …) i tagi agenta,
- **git** — wiek pliku, istniejące gałęzie `fix/sonar-*`.

### 3.4 Tagi i statusy w Sonarze

| Tag (agent ustawia) | Znaczenie | Akcja człowieka |
|---|---|---|
| `agent-suspected-fp` | triage uważa, że to fałszywy alarm | zgadza się → status **False Positive**; nie zgadza się → status **Confirmed** |
| `agent-needs-human` | prawdziwa, ale naprawa zbyt ryzykowna / nieudana | naprawia ręcznie albo przypisuje |
| `agent-fix-pending` | agent przygotował poprawkę (gałąź / PR) | review i merge PR |

| Status w Sonarze | Jak traktuje go agent |
|---|---|
| `OPEN` bez tagów `agent-*` | kandydat do przebiegu |
| `CONFIRMED` | prawdziwa z decyzji człowieka → **pomija triage**, idzie od razu do naprawy, priorytet wyżej |
| `FALSE_POSITIVE`, `ACCEPTED` | nie pobierana (`resolved=false`) |

Zasady:

- agent **nigdy** nie wykonuje przejść statusów (`falsepositive`, `accept`) — tylko tagi i komentarze,
- `api/issues/set_tags` **nadpisuje** listę tagów → zawsze: odczytaj obecne, dodaj swój, zapisz całość,
- każdy tag ma towarzyszący komentarz z uzasadnieniem (sam tag nic nie mówi człowiekowi).

---

## 4. Decyzje szczegółowe

### 4.0 Zakres zmiany — NAJWAŻNIEJSZA ZASADA

**Poprawka zmienia wyłącznie to, co jest podatnością. Jeśli podatność to jedna linia — zmieniona jest jedna linia.**

Dozwolony obszar zmian = **linie wskazane przez Sonara** (`textRange` podatności) **+ blok importów**.
Nic więcej, chyba że `rules-policy.yaml` dla danej reguły jawnie przyznaje dodatkowe linie
(`extra_lines`, zawsze w obrębie tej samej metody).

**Zabronione w poprawce**

- refaktoryzacja, zmiana nazw, wydzielanie metod, „przy okazji” poprawianie innych problemów,
- naprawa innych podatności / code smelli w tej samej metodzie (np. niezamknięte zasoby to osobna reguła `S2095` — nie ruszamy),
- formatowanie, zmiana wcięć, kolejności importów, białych znaków,
- edycja lub usuwanie komentarzy,
- zmiana sygnatur metod, kontraktu API, nowe zależności w `pom.xml`.

**Egzekwowanie — samokontrola w skillu `vuln-repair` (bez osobnego skryptu)**

Po każdej próbie poprawki, przed uruchomieniem testów, skill:

1. uruchamia `git diff -U0` i wypisuje wszystkie zmienione linie,
2. dla każdej zmienionej linii sprawdza, czy mieści się w dozwolonym obszarze:
   linie `start_line..end_line` podatności, blok `import`, ewentualnie `extra_lines` z polityki reguły
   (w tej samej metodzie),
3. każdą zmianę poza tym obszarem **cofa** (np. `git checkout -p` / ponowna edycja) i ponawia kontrolę,
4. jeśli poprawka nie da się zmieścić w dozwolonym obszarze → `needs_human`
   („poprawka wymaga szerszej zmiany niż linie podatności”),
5. w opisie commita / PR podaje listę zmienionych linii.

To kontrola wykonywana przez model, nie przez skrypt — dlatego zasada ma być na początku SKILL.md,
a lista zmienionych linii zawsze trafia do PR (recenzent widzi zakres od razu).

**Przykłady (tests-app)**

| Podatność | Linia | Poprawka | Zmienione linie |
|---|---|---|---|
| S2245 `generateToken` | 77 `Random random = new Random();` | `SecureRandom random = new SecureRandom();` | 1 + import |
| S3752 `findUsers` | 37 `@RequestMapping("/users")` | `@GetMapping("/users")` | 1 + import |
| S4507 `hashPassword` | 69 `e.printStackTrace();` | `logger.error("Hashing failed", e);` | 1 |
| S5145 `checkAndSaveNewPass` | 36 `logger.info("pass: {}", pass);` | `logger.info("password change requested");` | 1 |
| S5145 `findUsers` | 39 `logger.info("Searching users: " + name);` | zneutralizowanie `\r\n` w `name` w tej linii | 1 |
| S3649 / S2077 `findUsersByName` | 50 (+49: tworzenie `Statement`) | `PreparedStatement` + `setString` — **bez** try-with-resources | 49–50 + 1 nowa (`extra_lines: 2`) |

### 4.1 Wybór podatności (`select_next.py`)

Wybór robi skrypt, nie model — powtarzalnie i z możliwością wyjaśnienia.

**Odrzuć**

- podatności z tagami `agent-suspected-fp`, `agent-needs-human`, `agent-fix-pending`,
- podatności, dla których istnieje już zdalna gałąź `fix/sonar-<key>`,
- podatności w plikach zmienionych w gicie mniej niż `freshness_days` dni temu
  (wartość czytana z profilu tc-agent `.github/tc-agent-project-config/profile.md`, domyślnie 7),
- reguły z `auto_fix: false` w `rules-policy.yaml` (od razu `needs_human` bez naprawy — patrz 4.4).

**Posortuj**

1. status `CONFIRMED` przed `OPEN`,
2. ważność wpływu na SECURITY: BLOCKER > HIGH > MEDIUM > LOW > INFO,
3. stabilny remis: plik, linia.

**Wynik:** jedna podatność albo `NONE` + lista pominiętych z powodami (do raportu, np. „⏳ kod świeży, wróci za 5 dni”).

### 4.2 Jedna poprawka, kilka podatności

Ta sama linia może mieć kilka reguł (w tests-app: `S3649` + `S2077` w `MyService.java:50`).
Przebieg naprawia najważniejszą; po naprawie skrypt sprawdza pozostałe podatności w zmienionych liniach
i w raporcie oznacza je `fixed_by: <key>` (w Sonarze — komentarz z odwołaniem; znikną po skanie).

### 4.3 Testy (tc-agent)

- Tryb **wyłącznie `characterization`**, bez `--interactive`.
- tc-agent wołany **tylko gdy metoda nie ma testów**: linia ze zgłoszenia niepokryta
  lub pokrycie linii metody < 80% (próg konfigurowalny).
- Świeży kod → tc-agent zwróciłby `BLOCKED (TARGET_TOO_FRESH)`; nie obchodzimy tego — takie podatności
  są odfiltrowane już w `select_next.py`.
- Mapowanie wyników tc-agent:

| Wynik tc-agent | Akcja |
|---|---|
| `DONE`, `DONE_PARTIAL` | kontynuuj naprawę |
| `RED` | `needs_human` („istniejące testy czerwone”) |
| `BLOCKED` | `needs_human` z powodem z raportu tc-agent |
| `ESCALATED` | `needs_human` |

- Gałąź: vuln-repair tworzy `fix/sonar-<key>` **przed** wywołaniem tc-agent → gałąź nie jest chroniona,
  więc `--commit` tc-agent commituje na nią (a nie na `tc-agent/...`).

### 4.4 Jak model naprawia + polityka reguł (`rules-policy.yaml`)

**Model naprawia sam**, na podstawie: opisu reguły z Sonara (`api/rules/show`, z tokenem — razem z sekcją
o naprawie), ścieżki danych `flows` (source → sink), fragmentu kodu i pliku. Nie ma osobnych instrukcji
naprawy dla każdej kategorii.

Przykład: dla `S5145` w `checkAndSaveNewPass` ścieżka pokazuje, że do logu trafia **hasło** z `@RequestParam` —
właściwa poprawka to nie logować hasła, a nie mechaniczne usuwanie `\r\n`. Model to rozstrzyga lepiej niż sztywny szablon.

**Czego model NIE rozstrzyga** — to są decyzje, nie kod, i siedzą w jednym pliku z wyjątkami:

```yaml
# .github/skills/vuln-repair/rules-policy.yaml
defaults:
  auto_fix: true
  extra_lines: 0                   # tylko linie podatności + importy (4.0)

rules:
  java:S4790:
    auto_fix: false
    reason: "zmiana algorytmu haszowania wymaga migracji zapisanych haseł"

  javasecurity:S3649: &sqli
    extra_lines: 2                  # Statement → PreparedStatement + setString
  java:S2077: *sqli
```

| Pole | Znaczenie | Domyślnie |
|---|---|---|
| `auto_fix` | czy agent w ogóle może naprawiać tę regułę | `true` |
| `reason` | uzasadnienie dla `auto_fix: false` (trafia do komentarza w Sonarze) | — |
| `extra_lines` | ile linii poza linią podatności (w tej samej metodzie) może zmienić poprawka | `0` |

**Reguła spoza pliku** dostaje ustawienia domyślne: naprawa dozwolona, ściśle w liniach podatności.
Wpis dla reguły dodaje się dopiero, gdy praktyka pokaże taką potrzebę.

### 4.4a Kontrakt się nie zmienia — testy muszą przechodzić bez zmian

**Poprawka podatności nie może zmieniać kontraktu metody** (zachowania dla poprawnych danych).
Po poprawce **wszystkie testy muszą przechodzić bez żadnej zmiany w testach**.

- Agent **nigdy nie modyfikuje testów** — ani pisanych przez ludzi, ani wygenerowanych przez tc-agent.
- Padł jakikolwiek test → poprawka zmienia kontrakt → odrzucona → ponowna próba (max 2, z treścią błędu)
  → `needs_human` z nazwą testu i różnicą „oczekiwano / otrzymano”.
- Typowe przypadki, które trafią do człowieka, i to celowo:
  - test charakteryzacyjny zamroził zachowanie dla nietypowych danych, np. `findUsersByName("O'Brien") → []`
    (dziś apostrof psuje SQL, wyjątek jest połykany) — człowiek decyduje, czy to kontrakt, czy błąd,
  - `@RequestMapping` → `@GetMapping` (S3752) zmienia kontrakt dla klientów wysyłających POST (405) —
    jeśli jakiś test to sprawdza, decyzja należy do człowieka.
- Ponowna charakteryzacja po poprawce nie jest potrzebna i nie byłaby możliwa (świeży plik → tc-agent `BLOCKED TARGET_TOO_FRESH`).
- Jeśli PoC pokaże, że takie przypadki są częste, można później dodać wyjątek per reguła — na start go nie ma.

### 4.5 Commity i PR

```
[TC-AGENT] Add tests for MyService.findUsersByName      ← tylko gdy brakowało testów
fix(security): parametrized query in findUsersByName (java:S3649)   ← tylko kod produkcyjny
```

- Gałąź: `fix/sonar-<issue-key>`, zawsze od świeżego `main`/`master`.
- Push + PR: w PoC konfigurowalne (domyślnie tylko lokalny commit), docelowo automatycznie.
- Opis PR: podatność (link do Sonara), werdykt triage, co zmieniono (lista linii), wyniki testów (wszystkie bez zmian).
- Dowód naprawy: ponowny skan Sonara na PR + zielone testy charakteryzacyjne.

### 4.6 Raport przebiegu

```markdown
# Przebieg 2026-12-13 14:10
- ✅ Naprawiono: java:S3649 MyService.java:50 → gałąź fix/sonar-AaJuAkB8WdvghL1MHFmq (zamyka też java:S2077)
- 🤔 Podejrzany fałszywy alarm: … → link
- 🙋 Do człowieka: java:S4790 MyService.java:64 — wymaga migracji haseł → link
- ⏳ Odłożone (kod świeży): … — wróci za 5 dni
```

`report.json` — te same dane w formie maszynowej (później: Jenkins wysyła maila na jego podstawie).

---

## 5. Skrypty pomocnicze

| Skrypt | Status | Rola |
|---|---|---|
| `sonar_export.py` | ✅ gotowy | eksport podatności z Sonara do JSON |
| `select_next.py` | do zrobienia | wybór jednej podatności (4.1) |
| `sonar_mark.py` | do zrobienia | tag (bez gubienia istniejących) + komentarz w Sonarze |
| `baseline.py` | do zrobienia | testy + JaCoCo dla `Klasa.metoda`, decyzja „są testy / brak” |

### 5.1 `sonar_export.py` (gotowy)

```
python sonar_export.py [--out findings.json] [--min-severity HIGH] [--min-age-days 7]
                       [--filter impact|type] [--no-hotspots] [--no-enrich]
```

- Token / organizacja / projekt: `DEFAULT_*` w skrypcie (PoC) lub zmienne `SONAR_TOKEN`, `SONAR_ORG`,
  `SONAR_PROJECT`, `SONAR_BRANCH`, `SONAR_PR` (mają pierwszeństwo).
  **Docelowo token tylko w zmiennej / sekrecie CI.**
- Klucz organizacji zawsze małymi literami (z wielką literą API zwraca po cichu 0 wyników).
- Wynik na podatność: `key`, `rule`, `rule_info`, `message`, `severity`, `impacts`, `file`, `start_line`,
  `end_line`, `tags`, `flows` (ścieżka source → sink), `code_snippet`, `created`, `url`.
- Kontrola: porównuje liczbę z metryką `vulnerabilities`; ostrzega przy rozbieżności.

**Do dodania:** pole `status` (`OPEN`/`CONFIRMED`), pole `author` (do powiadomień), pole `method`
(metoda obejmująca linię — potrzebne dla tc-agent).

### 5.2 `select_next.py`

```
python select_next.py [--findings .vuln-agent/findings.json] [--id <key>] [--rule <rule>]
```

- Wejście: `findings.json`, `git ls-remote --heads origin 'fix/sonar-*'`, `git log -1 --format=%ct -- <plik>`,
  lista kategorii z `vuln-repair/references/`.
- Wyjście (stdout, JSON): `{"selected": {...finding...}, "skipped": [{"key":…, "reason":…}]}`
  albo `{"selected": null, "skipped": [...]}`.

### 5.3 `sonar_mark.py`

```
python sonar_mark.py --issue <key> --tag agent-needs-human --comment-file comment.md
```

- Odczytuje obecne tagi (`api/issues/search?issues=<key>`), dodaje nowy, zapisuje całość (`api/issues/set_tags`).
- Dodaje komentarz (`api/issues/add_comment`).
- Nigdy nie wywołuje `api/issues/do_transition`.
- Wymaga tokenu z uprawnieniem do zmiany podatności — **sprawdzić ręcznie przed pierwszym użyciem**.

### 5.4 `baseline.py`

```
python baseline.py --target MyService.findUsersByName --line 50 [--min-method-coverage 0.8]
```

- Uruchamia testy modułu + raport JaCoCo (jak tc-agent: goal po pełnych koordynatach, bez zmian w pom).
- Wyjście JSON: `tests_green`, `failing_tests`, `sink_line_covered`, `method_line_coverage`, `needs_tests`.
- Otwarta kwestia: czy da się użyć skryptów tc-agent (`tc_run_tests.py`, `tc_coverage.py`) — wymagają katalogu przebiegu.

---

## 6. Specyfikacja skilli

Struktura w repozytorium:

```
.github/skills/
├── vuln-fetch/
│   ├── SKILL.md
│   └── scripts/sonar_export.py
├── vuln-triage/
│   ├── SKILL.md
│   └── references/
│       ├── checklist.md
│       └── false-positive-patterns.md
└── vuln-repair/
    ├── SKILL.md
    ├── rules-policy.yaml            (tylko wyjątki dla reguł — 4.4)
    └── scripts/
        ├── select_next.py
        ├── baseline.py
        └── sonar_mark.py
```

---

### 6.1 Skill `vuln-fetch`

**Frontmatter**

```yaml
name: vuln-fetch
description: Pobiera otwarte podatności bezpieczeństwa z SonarQube Cloud przez Web API (bez MCP)
  i zapisuje je do .vuln-agent/findings.json. Użyj, gdy trzeba odświeżyć listę podatności projektu
  przed triage lub naprawą, albo gdy użytkownik pyta, jakie podatności ma projekt.
```

**Cel:** aktualny, kompletny obraz podatności w jednym pliku, w formacie zrozumiałym dla kolejnych skilli.

**Wejście**

- (opcjonalnie) próg ważności, minimalny wiek, gałąź / numer PR,
- konfiguracja Sonara: zmienne środowiskowe lub `DEFAULT_*` w skrypcie.

**Kroki**

1. Uruchom `python scripts/sonar_export.py --out .vuln-agent/findings.json` z parametrami
   (domyślnie `--min-severity HIGH`, chyba że użytkownik poprosi o inne).
2. Sprawdź wyjście diagnostyczne:
   - `Token niepoprawny` / HTTP 401 → przerwij, poproś o poprawny token,
   - ostrzeżenie o rozbieżności z metrykami → zgłoś (zwykle zły klucz org/projektu lub gałąź),
   - błąd SSL → wskaż `REQUESTS_CA_BUNDLE` (proxy firmowe).
3. Podsumuj: liczba podatności wg ważności, liczba hotspotów, ścieżka pliku.

**Wyjście:** `.vuln-agent/findings.json` + krótkie podsumowanie.

**Zasady**

- Nie używaj MCP ani `sonar` CLI — wyłącznie skrypt (wytyczne organizacji).
- Nie edytuj `findings.json` ręcznie; nie interpretuj podatności (to rola triage).
- Nie wypisuj tokenu w odpowiedzi.

**Kryteria akceptacji (tests-app)**

- bez filtrów: 8 podatności, 0 hotspotów; liczba zgodna z metryką,
- `--min-severity HIGH`: 2 (S3649, S4790); `--min-severity BLOCKER`: 1 (S3649),
- każda podatność ma `code_snippet` z zaznaczoną linią (`>`).

**Prompt dla skill-creatora**

> Utwórz skill `vuln-fetch`, który uruchamia dołączony skrypt `scripts/sonar_export.py` (Python, requests),
> aby pobrać otwarte podatności bezpieczeństwa z SonarQube Cloud przez Web API i zapisać je do
> `.vuln-agent/findings.json`. Domyślnie `--min-severity HIGH`. Skill nie korzysta z MCP ani z CLI Sonara.
> Obsłuż błędy: 401 (token), ostrzeżenie o rozbieżności z metrykami, błąd SSL. Na końcu podsumuj liczbę
> podatności wg ważności. Nie interpretuj podatności i nie pokazuj tokenu.

---

### 6.2 Skill `vuln-triage`

**Frontmatter**

```yaml
name: vuln-triage
description: Ocenia, czy pojedyncza podatność z SonarQube jest prawdziwa i wykorzystywalna
  (true_positive / false_positive / needs_human), na podstawie kodu, ścieżki danych i kontekstu.
  Nigdy nie zmienia kodu. Użyj przed naprawą podatności albo gdy użytkownik pyta, czy zgłoszenie
  Sonara ma sens.
```

**Cel:** nie naprawiać fałszywych alarmów i nie dotykać rzeczy, które wymagają decyzji człowieka.
Rola sceptyczna — „udowodnij, że to groźne”, nie „napraw”.

**Wejście:** jedna podatność (obiekt z `findings.json`, wskazany przez `select_next.py` lub użytkownika)
+ dostęp do kodu repozytorium.

**Kroki**

1. Jeśli status w Sonarze to `CONFIRMED` → werdykt `true_positive`, `confidence: high`,
   `reasoning: "potwierdzone przez człowieka w Sonarze"`, koniec.
2. Przeczytaj plik w całości oraz pliki ze ścieżki `flows` (source → sink).
3. Przejdź listę kontrolną `references/checklist.md`:
   - **Źródło:** czy dane naprawdę pochodzą od użytkownika (parametr HTTP, nagłówek, plik, kolejka),
     czy ze stałej / enumeracji / konfiguracji?
   - **Oczyszczanie:** czy po drodze jest walidacja, whitelist, typowanie (np. `@RequestParam Long`),
     escape, którego Sonar nie rozpoznał?
   - **Osiągalność:** czy kod jest wywoływany z publicznego punktu wejścia? Kod testowy, martwy, tylko dev?
   - **Kontekst użycia:** np. MD5 do haseł = problem; MD5 jako suma kontrolna pliku = nie;
     `Random` do tokenu = problem; `Random` do tasowania listy w UI = nie.
   - **Duplikaty:** inna podatność w tej samej linii / tym samym miejscu → `related: [<key>]`.
   - **Ryzyko naprawy:** czy poprawka wymaga migracji danych, zmiany kontraktu API, konfiguracji
     → `needs_human` mimo prawdziwości.
4. Sprawdź `references/false-positive-patterns.md` dla kategorii podatności.
5. Wydaj werdykt i zapisz go do `.vuln-agent/runs/<run-id>/triage.json`.
6. Dla `false_positive` / `needs_human`: przygotuj komentarz (szablon niżej) i wywołaj
   `sonar_mark.py` z odpowiednim tagiem.

**Wyjście (`triage.json`)**

```json
{
  "key": "AaJuAkB8WdvghL1MHFmq",
  "verdict": "true_positive | false_positive | needs_human",
  "confidence": "high | medium | low",
  "reasoning": "2–5 zdań: dlaczego",
  "evidence": [{"file": "…", "line": 38, "note": "źródło: @RequestParam String name"}],
  "related": ["AaJuAkB8WdvghL1MHFmi"],
  "needs_human_reason": "tylko dla needs_human"
}
```

**Szablon komentarza w Sonarze**

```markdown
🤖 Triage agenta: PRAWDOPODOBNIE FAŁSZYWY ALARM (pewność: wysoka)

Powód: …
Dowody: linie …

Sugerowana decyzja: oznacz jako False Positive.
Jeśli się nie zgadzasz: zmień status na Confirmed — agent naprawi przy następnym przebiegu.
run: <run-id>
```

**Zasady**

- **Nigdy nie zmieniaj kodu** i nie proponuj poprawki.
- `false_positive` wyłącznie przy `confidence: high` i konkretnym dowodzie w kodzie (linia, mechanizm).
  W razie wątpliwości → `needs_human`, nigdy `false_positive`.
- Nigdy nie zmieniaj statusu podatności w Sonarze — tylko tag + komentarz.
- Nie podważaj statusu `CONFIRMED`.

**Kryteria akceptacji (tests-app) — oczekiwane werdykty**

| Reguła | Miejsce | Oczekiwany werdykt |
|---|---|---|
| javasecurity:S3649 | MyService:50 | true_positive, high (`name` z `@RequestParam` → konkatenacja SQL) |
| java:S2077 | MyService:50 | true_positive, `related` do S3649 |
| java:S4790 | MyService:64 | needs_human (zmiana algorytmu = migracja haseł) |
| java:S2245 | MyService:77 | true_positive (token bezpieczeństwa) |
| java:S3752 | MyController:37 | true_positive, low |
| javasecurity:S5145 | MyController:39 | true_positive |
| javasecurity:S5145 | MyService:36 | true_positive (dodatkowo: logowane jest hasło) |
| java:S4507 | MyService:69 | true_positive, low |

**Prompt dla skill-creatora**

> Utwórz skill `vuln-triage`, który dla JEDNEJ podatności SonarQube (obiekt JSON z `findings.json`)
> ocenia, czy jest prawdziwa: `true_positive`, `false_positive` albo `needs_human`, z pewnością
> i uzasadnieniem. Skill czyta kod i ścieżkę `flows`, przechodzi listę kontrolną z
> `references/checklist.md` (źródło danych, oczyszczanie, osiągalność, kontekst użycia, duplikaty,
> ryzyko naprawy) oraz wzorce z `references/false-positive-patterns.md`. Status `CONFIRMED` w Sonarze
> oznacza automatycznie `true_positive`. `false_positive` tylko przy wysokiej pewności i konkretnym
> dowodzie, w razie wątpliwości `needs_human`. Wynik zapisuje do `.vuln-agent/runs/<run-id>/triage.json`;
> dla `false_positive`/`needs_human` dodaje w Sonarze tag i komentarz przez `sonar_mark.py`.
> Skill NIGDY nie zmienia kodu ani statusu podatności.

---

### 6.3 Skill `vuln-repair`

**Frontmatter**

```yaml
name: vuln-repair
description: Naprawia JEDNĄ podatność SonarQube z werdyktem true_positive, zmieniając WYŁĄCZNIE linie
  podatności. Tworzy gałąź fix/sonar-<key>, zapewnia siatkę testów charakteryzacyjnych (subagent tc-agent,
  gdy metoda nie ma testów), wprowadza poprawkę na podstawie opisu reguły i ścieżki danych z Sonara
  i weryfikuje ją testami. Użyj po triage, gdy podatność ma być naprawiona.
```

**Cel:** poprawka jednej podatności, ograniczona do jej linii, zweryfikowana testami, gotowa do review.

**ZASADA NADRZĘDNA (pierwsza sekcja SKILL.md):** zmieniasz tylko linie podatności (`start_line..end_line`)
i ewentualnie importy. Podatność w jednej linii = jedna zmieniona linia. Bez refaktoryzacji, formatowania,
zmian komentarzy, naprawiania innych problemów w tej samej metodzie. Szczegóły: 4.0.

**Wejście:** jedna podatność (z `findings.json`) + werdykt `true_positive` (z triage lub status `CONFIRMED`).

**Warunki wstępne (sprawdź, inaczej przerwij)**

- czyste drzewo robocze (`git status` bez zmian),
- plik podatności starszy niż `freshness_days` (zapewnia `select_next.py`),
- reguła nie ma `auto_fix: false` w `rules-policy.yaml` — inaczej `needs_human` (powód z `reason`)
  przez `sonar_mark.py`, koniec.

**Kroki**

1. **Polityka:** odczytaj wpis reguły z `rules-policy.yaml` (albo `defaults`): `auto_fix`, `extra_lines`.
2. **Gałąź:** `git fetch`, `git switch -c fix/sonar-<key> origin/<main|master>`.
3. **Baseline:** `python scripts/baseline.py --target <Klasa.metoda> --line <linia>`.
   - `tests_green: false` → `needs_human` („testy czerwone przed naprawą”), usuń gałąź, koniec.
4. **Siatka testów:** jeśli `needs_tests: true` → skill SAM pełni rolę orkiestratora tc-agent
   (bez zagnieżdżania subagentów — patrz sekcja 7):
   - `python $P/scripts/tc_orchestrate.py start <Klasa.metoda> --repo . --mode characterization --commit`,
   - pętla `state` → `next_action`: PLAN / GENERATE / REVIEW → subagent `tc-planner` / `tc-generator` / `tc-reviewer`
     (przekazujesz TYLKO target i obiekt `dispatch`), WAIT → odczekaj, FINISH → `finish`,
   - wynik `DONE` / `DONE_PARTIAL` → dalej; `RED` / `BLOCKED` / `ESCALATED` → `needs_human` z powodem z raportu, koniec.
5. **Zrozumienie:** przeczytaj opis reguły (`rule_info` z `findings.json`; gdy pusty — link `rules.sonarsource.com`),
   ścieżkę `flows` (źródło → miejsce użycia) i plik. Ustal, co dokładnie w linii podatności jest problemem.
6. **Poprawka:** zmień tylko linie podatności (+ importy, + najwyżej `extra_lines` w tej samej metodzie).
   - bez nowych zależności, bez zmian sygnatur publicznych i kontraktu API,
   - zachowaj format wyniku metody (np. prefiks i zakres tokenu).
7. **Kontrola zakresu (obowiązkowa):** `git diff -U0` → każda zmieniona linia poza dozwolonym obszarem
   jest cofana; jeśli bez niej poprawka nie działa → `needs_human` („wymaga szerszej zmiany”), usuń gałąź.
8. **Weryfikacja:** build + wszystkie testy modułu, **bez żadnych zmian w testach**.
   - zielone → krok 9,
   - padł jakikolwiek test → poprawka zmienia kontrakt (4.4a): popraw (max 2 ponowienia, z treścią błędu;
     każda próba znów przez krok 7) → potem `needs_human` z nazwą testu i różnicą „oczekiwano / otrzymano”, usuń gałąź.
9. **Commit:** `fix(security): <co> (<reguła>)` — tylko kod produkcyjny; w treści: link do podatności,
   zmienione linie, podatności zamknięte przy okazji (`fixed_by`).
10. **Kontrola końcowa:** `git diff origin/<main|master>...HEAD --stat` — poza commitami `[TC-AGENT]`
    z kroku 4 zmieniony jest wyłącznie plik podatności.
11. **Publikacja (konfigurowalne):** push + PR (podatność, werdykt, zmienione linie, wyniki testów).
12. **Sonar:** `sonar_mark.py --tag agent-fix-pending` + komentarz z gałęzią / linkiem PR.
13. **Raport:** wpis do `report.md` / `report.json`.

**Zasady**

- Jedna podatność na przebieg; tylko linie podatności.
- Nigdy nie merguj, nigdy nie pushuj na `main`/`master`.
- Nigdy nie zmieniaj testów — ani pisanych przez ludzi, ani wygenerowanych przez tc-agent. Padający test = poprawka zmienia kontrakt.
- Nie obchodź freshness guard tc-agent (brak `--interactive`, brak zmian w profilu).
- Przy każdym `needs_human` usuń utworzoną gałąź lokalną i dodaj tag + komentarz z powodem.

**Kryteria akceptacji (tests-app)**

| Podatność | Oczekiwana poprawka | Zmienione linie |
|---|---|---|
| S2245 `generateToken` (77) | `new Random()` → `new SecureRandom()` | 1 + import |
| S3752 `findUsers` (37) | `@RequestMapping("/users")` → `@GetMapping("/users")`; jeśli jakiś test woła POST → `needs_human` | 1 + import |
| S4507 `hashPassword` (69) | `e.printStackTrace()` → `logger.error(…, e)` | 1 |
| S5145 `checkAndSaveNewPass` (36) | hasło nie trafia do logu | 1 |
| S5145 `findUsers` (39) | neutralizacja `\r\n` w tej linii | 1 |
| S3649 `findUsersByName` (50) | `PreparedStatement` + `setString`, **bez** try-with-resources; S2077 → `fixed_by` | 49–50 + 1 |
| S4790 `hashPassword` (64) | brak zmian; `agent-needs-human` + komentarz o migracji haseł | 0 |

W każdym przypadku: testy zielone, `git diff` nie zawiera nic poza wymienionymi liniami.

**Prompt dla skill-creatora**

> Utwórz skill `vuln-repair`, który naprawia JEDNĄ podatność SonarQube z werdyktem true_positive.
> ZASADA NADRZĘDNA na początku SKILL.md: zmieniaj wyłącznie linie podatności (start_line..end_line)
> i importy, ewentualnie `extra_lines` z `rules-policy.yaml` w tej samej metodzie — podatność w jednej
> linii = jedna zmieniona linia; zero refaktoryzacji, formatowania, zmian komentarzy i poprawiania innych problemów.
> Kroki: (1) odczytaj politykę reguły z `rules-policy.yaml` (auto_fix: false → needs_human);
> (2) gałąź `fix/sonar-<key>` od świeżego main/master; (3) `scripts/baseline.py` — czerwone testy → needs_human;
> (4) gdy `needs_tests` → skill sam prowadzi protokół tc-agent: `tc_orchestrate.py start <Klasa.metoda> --mode characterization --commit`,
> potem pętla `state` i subagenty tc-planner / tc-generator / tc-reviewer (tylko target + `dispatch`), na końcu `finish`;
> RED/BLOCKED/ESCALATED → needs_human;
> (5) zrozum problem z opisu reguły Sonara, ścieżki `flows` i pliku; (6) poprawka tylko w dozwolonych liniach,
> bez nowych zależności i zmian sygnatur; (7) obowiązkowo `git diff -U0` i cofnięcie każdej zmiany poza
> dozwolonymi liniami, a jeśli się nie da → needs_human; (8) build + testy BEZ żadnych zmian w testach —
> padający test oznacza zmianę kontraktu: max 2 ponowienia poprawki, potem needs_human z nazwą testu
> i różnicą; agent NIGDY nie modyfikuje testów; (9) commit `fix(security): …` tylko z kodem produkcyjnym
> i listą zmienionych linii, opcjonalnie push + PR; (10) tag `agent-fix-pending` + komentarz przez
> `scripts/sonar_mark.py`; (11) wpis do `.vuln-agent/report.md`. Nigdy nie merguj, nie pushuj na main.

---

### 6.4 (Później) Skill `vuln-remediation` — orkiestrator

Cienki skill uruchamiający cały przebieg jednym poleceniem: fetch → `select_next.py` → triage
(do 5 kandydatów) → repair → raport. Potrzebny dopiero przy uruchamianiu z Jenkinsa;
w PoC skille wywoływane ręcznie po kolei.

---

## 7. Integracja z tc-agent

**Założenie: zagnieżdżone subagenty nie działają** (subagent nie może uruchamiać własnych subagentów).
tc-orchestrator sam uruchamia subagenty, więc NIE jest wywoływany jako subagent.

**Rozwiązanie:** skill `vuln-repair`, działający w głównym agencie, sam pełni rolę orkiestratora tc-agent.
Wszystkie subagenty są uruchamiane z jednego poziomu:

```
główny agent Copilota (skille vuln-*)
 ├─ python tc_orchestrate.py start <Klasa.metoda> --mode characterization --commit
 ├─ python tc_orchestrate.py state … → next_action
 │    ├─ PLAN      → subagent tc-planner
 │    ├─ GENERATE  → subagent tc-generator
 │    ├─ REVIEW    → subagent tc-reviewer
 │    └─ WAIT      → odczekaj, state ponownie
 └─ python tc_orchestrate.py finish … → outcome
```

**Dlaczego to działa bez zmian w tc-agent**

- `tc-planner`, `tc-generator`, `tc-reviewer` mają `user-invocable: false` i NIE mają `disable-model-invocation`
  → mogą być wywołane jako subagenty przez główny agent,
- blokada `disable-model-invocation: true` dotyczy tylko `tc-orchestrator`, którego nie wywołujemy,
- nie jest potrzebny osobny plik `vuln-agent.agent.md` ani zmiana flag w tc-agent.

**Zasady protokołu (bez kopiowania go do skilla)**

- `vuln-repair` w kroku 4 każe przeczytać `$P/tc-orchestrator.agent.md` (sekcje „Per target” i „Never”)
  i wykonać je samodzielnie — protokół żyje w jednym miejscu, zmiany w tc-agent nie rozjeżdżają się ze skillem,
- parametry ustala skill: zawsze `--mode characterization --commit`, nigdy `--interactive`, nigdy `--max-rounds`,
- subagent dostaje WYŁĄCZNIE target i obiekt `dispatch` ze `state` — żadnego kontekstu o podatności
  (testy charakteryzacyjne mają opisać obecne zachowanie, nie „wiedzieć”, co zaraz zostanie zmienione),
- decyzje o kolejnym kroku podejmuje wyłącznie `next_action` ze skryptu, nie model,
- `$P` = `.github/agents/tc-agent` w repo, a gdy go brak — `~/.copilot/agents/tc-agent` (instalacja globalna).

**Konsekwencja:** przebieg naprawy musi działać w głównym agencie (rozmowa w Copilot Chat lub `copilot` CLI),
nie jako subagent czegoś innego. Przyszły orkiestrator `vuln-remediation` też musi być skillem, nie subagentem.

Instalacja tc-agent: globalnie (`~/.copilot/agents/tc-agent`), bo gałąź `model-b4` nie zawiera klas z podatnościami
(`MyService`, `MyController` są na `master`).

---

## 8. Etapy i kryteria ukończenia

| # | Etap | Gotowe, gdy |
|---|---|---|
| 0 | Eksport z Sonara | ✅ `sonar_export.py` działa (8 podatności z tests-app) |
| 1 | Protokół tc-agent z głównego agenta | główny agent prowadzi `start`/`state`/`finish` i woła tc-planner/generator/reviewer; przebieg kończy się `DONE` na jednej metodzie tests-app |
| 2 | `vuln-fetch` | skill tworzy `findings.json`; kryteria z 6.1 spełnione |
| 3 | `sonar_mark.py` | tag dodany bez utraty istniejących + komentarz na 1 podatności tests-app |
| 4 | `vuln-triage` | 8/8 werdyktów zgodnych z tabelą w 6.2 |
| 5 | `select_next.py` | poprawna kolejność, pomija świeże pliki / tagi / istniejące gałęzie |
| 6 | `baseline.py` | poprawnie rozpoznaje „są testy / brak testów” dla 2 metod tests-app |
| 7 | `vuln-repair` (S2245, S3752) | naprawione, testy zielone, `git diff` = 1 linia + import |
| 8 | `vuln-repair` (pozostałe reguły) | S3649 (+S2077 fixed_by), S5145 ×2, S4507 naprawione; S4790 → needs_human |
| 9 | Ponowny skan PR | po merge podatności znikają z Sonara |
| 10 | Później | rezerwacja (komentarz `agent-claim`), Jenkins + `emailext`, Fortify przez fcli, orkiestrator |

---

## 9. Później — zaprojektowane, poza PoC

### 9.1 Rezerwacja podatności (wiele stacji)

Przebieg ma krok `claim()` (w PoC zawsze `true`). Docelowo:

1. komentarz `agent-claim run=<uuid> host=<stacja>` na podatności,
2. odczekaj 2 s, pobierz komentarze,
3. najstarszy aktywny komentarz `agent-claim` (< 2 h) jest Twój → podatność Twoja;
   inaczej usuń swój komentarz i wybierz następną,
4. `release()` na końcu usuwa komentarz rezerwacji.

Bez commitów i gałęzi rezerwacyjnych w repozytorium projektu.

### 9.2 Powiadomienia (Jenkins)

- jeden mail zbiorczy na przebieg, tylko gdy są pozycje dla człowieka,
- `emailext` w `post { always { … } }`, treść z `report.md`, decyzja z `report.json`,
- adresaci: pole `author` podatności (git blame), fallback — adres zespołu,
- opcjonalnie `api/issues/assign` → podatność widoczna w „moich” w Sonarze.

### 9.3 Fortify

- pobieranie przez skille `fortify-fod` / `fortify-ssc` z repozytorium `fortify/skills` (MIT, wymaga `fcli`, bez MCP),
- adapter do wspólnego formatu `findings.json` (pole `source: fortify`, kategoria z `category`/`issueName`),
- struktura `vuln-repair` wzorowana na `fortify-remediate` (etapy z bramkami, plan → implementacja → weryfikacja),
- **do potwierdzenia w organizacji: czy `fcli` jest dozwolone.**

---

## 10. Otwarte kwestie i ryzyka

| Kwestia | Status |
|---|---|
| tc-agent bez zagnieżdżania (vuln-repair jako orkiestrator) | do sprawdzenia w praktyce: czy główny agent poprawnie prowadzi pętlę i wywołuje 3 role |
| Token Sonara z prawem do tagów i komentarzy | do sprawdzenia ręcznie (`api/issues/set_tags`, `api/issues/add_comment`) |
| Linia → nazwa metody (`Klasa.metoda` dla tc-agent) | do zrobienia; sprawdzić, czy da się użyć parsera z tc-agent |
| Reużycie skryptów tc-agent w `baseline.py` | do sprawdzenia (wymagają katalogu przebiegu) |
| Czas trwania przebiegu (JaCoCo + PIT w tc-agent) | kilka minut na podatność — uwzględnić w limitach Jenkinsa |
| Token w skrypcie (`DEFAULT_TOKEN`) | tylko PoC; docelowo zmienna / sekret CI, token do unieważnienia |
| Testy PoC na świeżym kodzie | wszystkie pliki tests-app są z 2026-12-13 → do 2026-12-20 filtr świeżości pominie wszystko; na czas rozwoju tymczasowo mniejszy limit tylko w `select_next.py` |
| Fortify — dopuszczalność `fcli` | do potwierdzenia w organizacji |
