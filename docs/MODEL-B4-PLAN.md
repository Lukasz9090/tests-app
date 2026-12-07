# tc-agent — model B4

> **Gałąź:** `model-b4`, od tagu `model-b2-final`. **Powód (2026-11-02/03):** na prawdziwych celach użytkownika
> B2 dał wyraźnie lepszy wynik niż B3 (mniej zaślepek, lepiej prowadzona pętla). B3 zostaje na `model-b3`.

## Zasada

Bazą jest B2. Z B3 wchodzą tylko zmiany, które nie zmieniają zachowania modeli ani pętli. Każda zmiana
promptu, schematu, pakietu kontekstu albo pętli wraca dopiero wtedy, gdy przebieg na tym samym celu
pokaże, że nie pogarsza wyniku (tyle samo lub mniej zaślepek, nie więcej rund).

## Przeniesione z B3

| commit | co |
|---|---|
| `c3e5425` | nazwy: `slug` → `target` (`target_name` w JSON), `test-data.md` → `test-data-examples.md`, jeden katalog projektu `.github/agents/tc-agent-project/`; ostrzeżenie `start` o plikach projektu, których agent nie czyta |
| `a6d745a` | poprawki skryptów (B3 E2): flaky vs failed, lambdy w zakresie metody, statusy PIT, brakujące zależności przed PIT, `@DisabledOn…`, wersje `${property}`, porządki |
| `0cc616d` | commit tylko plików spod `src/test`; odmowy `start`: `SPEC_REQUIRED`, `FILE_NOT_FOUND`, `INVALID_PROFILE` |
| `5097543` | dokumentacja (README z opisem plików, tabela kluczy, diagram), `protected_branches` domyślnie `master` + `main` |

Prompty ról, `references/` i schematy różnią się od B2 tylko nazwami oraz dwoma zdaniami orkiestratora
(ostrzeżenia `start`, `SPEC_REQUIRED`).

## Zmiany własne B4

- 2026-11-04 (decyzja użytkownika): metadane testu w dwóch liniach, bez pustej linii — proza + `tc-agent-mode`.
  `tc-agent-characterizes` i `tc-agent-spec` znikają (starsze testy: linie ignorowane, bez defektu). Moment
  zamrożenia = najnowszy commit własnych linii metody testowej (`git blame`); stale = target zmieniony w gicie
  po tym commicie (albo brudny), tylko dla klasy testowej celu. Stale i zielony: nic (krok RESEAL usunięty);
  stale i czerwony: `recharacterize` jak dotąd. Wymaganie spec-driven zostaje w planie (`requirement`).

- 2026-11-04 (decyzja użytkownika, pod instalację agenta submodułem): konfiguracja projektu przeniesiona z
  `.github/agents/tc-agent-project/` do opcjonalnego `.github/tc-agent-project-config/` — poza folderem agenta,
  więc aktualizacja agenta jej nie dotyka; przykłady plików w `docs/configuration.md`, bez szablonu do kopiowania.

- 2026-11-09 (zgłoszenie użytkownika: mała klasa, pack ~150k): BUILDER/FIXTURE w packu tylko z drzewa testów i
  tylko gdy używa celu albo jego TYPU DANYCH z poziomu 1 — nazwy kolaboratorów (`…Service`, `…Repository`,
  `…Client`, …) nie wciągają już każdej fabryki, która wstrzykuje np. serwis słownikowy; najwyżej 8 builderów,
  najtrafniejsze pierwsze, reszta odnotowana w NOTES.

- 2026-11-10 (decyzja użytkownika): Javadoc testu = jedna linia `AI-generated test|placeholder. Mode: <tryb>,
  interactive: <bool>` + opcjonalne `Note: …` (zamrożony błąd, odpowiedź człowieka). Znikają `tc-agent-mode`,
  `tc-agent-deferred`, `tc-agent-note`; powód zaślepki tylko w `@Disabled("AI deferred: …")`, rozbieżność ze spec
  tylko w `@Disabled("AI spec-mismatch: …")`. Stary format nie jest czytany (decyzja: starymi testami się nie przejmujemy).

- 2026-12-07 (zgłoszenie użytkownika: klasa testowa 900 linii przy małym celu, JUnit 4): rozmiar wyłącznie regułami
  w promptach, bez nowego skryptu. Scenariusz = zachowanie, nie wejście: przypadki o tym samym przebiegu to wiersze
  `data.cases` jednego scenariusza (§A7, planer faza 4 i plan naprawczy). JUnit 5: `@ParameterizedTest`; JUnit 4:
  jedna metoda z tabelą przypadków i jedną asercją na wszystkie wyniki (wcześniej: zakaz, metoda na scenariusz).
  §B8: helpery/`@BeforeEach`, `verify` tylko interakcji, o którą chodzi w scenariuszu, bez `verifyZeroInteractions`
  z rozpędu; generator przegląda swoje metody przed końcem; recenzent zgłasza powtórzenia jako `minor` (bez naprawy).
  §A1 + generator: starszych formatów metadanych z istniejących testów / instrukcji repo się nie kopiuje
  (zgłoszenie: druga linia `tc-agent-mode`). Do potwierdzenia porównaniem na tym samym celu.

- 2026-12-07 (optymalizacja, decyzja użytkownika: punkty 1-3):
  1. Recenzent czyta cel, pliki testów i pakiet tylko do nagłówka `## TARGET` (framework, dane, konwencje, spec);
     generator w rundzie naprawczej: recenzja, plik testów, wskazane linie, pakiet do `## TARGET`.
  2. PIT: `-Dthreads` (klucz profilu `pit_threads`, domyślnie połowa rdzeni, max 4) i historia mutacji
     w katalogu przebiegu (`checks/pit-history.bin`) - rundy 2-3 liczą tylko zmienione mutanty.
  3. Hybryda pakietu: kolaboratorzy poziomu 1 (`SERVICE_LIKE`) jako sygnatury, poziom 2 liczony tylko od typów
     danych, testy innych klas używające celu tylko jako lista ścieżek. Planer bez limitu 5 plików: celowane
     odczyty plików wskazanych przez pakiet (bez eksploracyjnego grep), każdy jako `read: <ścieżka> — <po co>`
     w `context.notes`; generator czyta te same pliki.
  Do potwierdzenia porównaniem na tym samym celu (rozmiar pakietu, liczba odczytów planera, czas PIT, wynik).

- 2026-12-07 (decyzja użytkownika: jeden agent dla wielu projektów, IntelliJ + Copilot CLI): instalacja globalna
  w `~/.copilot/agents/tc-agent` (folder agentów użytkownika w IntelliJ i Copilot CLI) albo kopia w repo, która
  wygrywa. Orkiestrator: `$P` = repo, jeśli ma pakiet, inaczej `$HOME/.copilot/agents/tc-agent`; `state` dokłada do
  `dispatch` ścieżki `scripts` / `schemas` (bezwzględne przy instalacji globalnej), role nie znają lokalizacji.
  Podagenci: narzędzie hosta (`run_subagent` w IDE, agent/task w CLI). Konfiguracja projektu bez zmian.

## Nie przeniesione (kandydaci, każdy osobno i tylko po porównaniu)

- plan naprawczy tylko ze zmianami, generator bez recenzji przy nowym planie, `gate_checks` (B3 E0, D98);
- `COMPLETE` tylko w pierwszej wersji planu; ESCALATED przy zmianie dowolnego pliku poza `src/test`;
  wczesne BLOCKED dla brudnego / niezacommitowanego celu (B3 E1);
- pakiet: rezerwa na target i spec, weryfikacja każdego refu w kształcie ścieżki, cytowanie spec (B3 E3);
- odchudzone schematy (B3 E3b);
- spec-driven: tylko testy w derive-state, PIT zawsze przy zielonych testach;
- zmiany z 2026-11-02: §A4 (walidator w repo, jeden przykład → pole walidowane), §B5 (mock walidatorów),
  klasy bazowe w pakiecie, escape hatch bez `BLOCKED`, wspólne pytanie CONFIRM, `state` budujący brakujący pakiet.
