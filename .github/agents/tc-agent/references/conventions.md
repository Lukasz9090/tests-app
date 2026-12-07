# Test conventions (tc-agent)

Repo-agnostic conventions for every test this pipeline writes or reviews. They
travel with the agent, so a repository needs no file of its own for the agent to
work correctly.

    §A pipeline integrity  >  repo instructions (REPO CONVENTIONS in the pack)  >  §B defaults

A repo instruction may replace any §B rule; it can never relax an §A rule.

## §A — Pipeline integrity (not overridable)

**A0. The test framework is the repo's.** The pack's TEST FRAMEWORK line (from
`derive-state.md` `repo.junit`, read from the module's existing tests first,
the poms only as a fallback) decides the annotations you write. Never add a
dependency to get another framework. `junit_mixed: true` means the module holds
both: match the class you extend. Unknown framework: follow the existing test
class; with none, write JUnit 5 and say so in your artifact's `notes`. The rules
below are written for JUnit 5; on JUnit 4 `junit4.md` replaces the
framework-specific parts.

**A1. Metadata.** Every test method you write carries a Javadoc of ONE line, exactly
in this form (plain text, never Javadoc `@tags`), on METHODS only, never on the class:

```java
/**
 * AI-generated test. Mode: characterization, interactive: false
 */
```

`Mode:` is the run's mode, `interactive:` its flag from `run.json` (written also
when false). A placeholder (A2) says `AI-generated placeholder.` instead of
`AI-generated test.`. Optionally, one `Note: <text>` line per fact about THIS test
may follow — only a frozen known bug (`Note: reported as defect: <what>`) or a
human's answer (`Note: human-confirmed: <what>`). Any other line is a defect.
Never add these lines to a method you did not write, never remove them from one
you repair, and when you rewrite a method (`replaces`) replace its whole Javadoc.
Older metadata formats seen in existing tests or repo instructions are never
copied — the line above is the whole Javadoc.

**A2. Placeholders.** A scenario that is deferred, or cannot be implemented
soundly, becomes an empty, disabled method:

```java
/**
 * AI-generated placeholder. Mode: characterization, interactive: false
 */
@Test
@Disabled("AI deferred: business-hours guard reads LocalDateTime.now(); needs an injected java.time.Clock")
@DisplayName("appointment outside business hours is rejected")
void shouldRejectAppointmentWhenOutsideBusinessHours() {
}
```

- the body is empty; the `@Disabled` text is `AI deferred: <reason>` — the reason a
  human can act on; for a compile error, the compiler message;
- a placeholder is ONLY for behavior that cannot be tested: no code seam (A5), a
  value whose meaning nothing backs (A4), a compile error that could not be fixed.
  Never for a name clash, a relational value or object shape (A4), a value the
  code under test defines itself (A4), or a type missing from the pack
  (`contracts.md` §5).

**A3. Mode semantics** — what a test asserts (current behavior or the spec) is
defined by the run's mode file.

**A4. Data.** An LLM is never the source of truth about business data: every
value whose MEANING matters comes from evidence.

**Values the code under test defines** — a threshold or boundary it compares to
(`fee == 0`, `amount > limit`), a constant, a status or enum value it switches
on — are evidenced by that line (`implementation`). In characterization mode
the line is enough: use the value itself and the values on both sides of the
boundary (0, 1, -1 for `> 0`). Never defer such a scenario for lack of a second
source. In spec-driven mode the spec decides which of them are valid.

**Identity-like values** — an id, an account number, a product code, a name, a
document number — need a source for their SHAPE. A literal in the production
code shows what a guard compares, not what a real one looks like. Look for it
in this order and take the first that answers:

1. TEST DATA in the pack — files a human named for this repository or run;
2. `known_test_data` — what a human answered earlier in this run;
3. DATA EXAMPLES and the existing tests in the pack — a value a test anywhere in
   the repository already uses shows the shape; cite that line (`existing_test`);
4. builders, fixtures, seeders, enums and validation constraints (`@Pattern`,
   `@Size`) in the pack;
5. a human — only in an `interactive` run (`modes/interactive.md`);
6. nothing found: the scenario is deferred with a question.

A value from these sources comes with a SHAPE (`customer id:
9 digits, e.g. 123456789`): use the shape, not one literal — every field of that
kind and every distinct entity gets its OWN value of that shape, never one id
for two parties; the same value only when it means the same entity.
Identifiers with a checksum (PESEL, NIP, REGON, IBAN, account numbers) are
copied from an example, never derived from the shape.

Two things are NOT business data and never make a scenario a placeholder:
- **Relational values** — a value whose only role is to equal (or not equal)
  another value the test also controls: a key compared with the key of an entry
  a mock returns, an id passed in and echoed back; the comparison line is the
  evidence. When sources 1–4 show the shape of that field, use the shape — a
  relational customer id still looks like a customer id. Only a field with no
  known shape gets a neutral literal named so nobody reads it as real data
  (`"KEY-1"` / `"OTHER-KEY"`).
- **Object shapes** — a DTO or domain object built with its own constructor,
  builder or setters; the class declaration is the evidence. Fill only the
  fields the code under test reads.

**A5. Determinism.** No test may depend on the wall clock, the date, random
values, execution order or sleeps. When production code reads the clock
directly, build times RELATIVE to now and satisfy every guard that precedes the
one under test. When a branch cannot be made deterministic without a code seam,
write a placeholder (A2) and a suggestion ("inject java.time.Clock and use
LocalDateTime.now(clock)"). A flaky test is the worst possible output.

**A6. Boundaries.** Never modify production code. Never mock the class under
test. Never delete a test — recommend it instead.

**A7. One scenario, one method.** A scenario is a behavior, not an input: cases
that run the same flow and differ only in input and expected value are rows of
ONE scenario's `data.cases` and become ONE test — JUnit 5 `@ParameterizedTest`
(`@CsvSource` for plain values, `@MethodSource` for objects); JUnit 4: `junit4.md`.

## §B — Defaults (a repo instruction may replace any of these)

**B1. Method names:** lowerCamelCase `should<Outcome>When<Condition>`, no
underscores, no `test` prefix; `should<Outcome>` when there is no meaningful
condition. The outcome names the operation, so tests of sibling methods never
share a name: `shouldReportEvenWhenNumberIsEven` (isEven) vs
`shouldReportOddWhenNumberIsOdd` (isOdd). Applies to new methods also in a class
whose human methods use another style — only an explicit repo instruction
changes the rule.

**B2. `@DisplayName`:** the scenario description, in plain English.

**B3. Structure:** EVERY test has all three sections, each opened by its own
comment line — `// given`, `// when`, `// then` — and separated by a blank line.
No section is ever left out or merged:
- inputs go into named local variables in `// given`, so the call in `// when`
  reads by name, not by literal; with truly nothing to arrange, `// given` is
  followed by `// nothing to arrange`;
- `// when` holds only the call under test, its result in a variable;
- an exception is CAUGHT in `// when` and asserted in `// then`.

```java
// given
CreateAppointmentRequest request = validRequest();

// when
Throwable thrown = catchThrowable(() -> service.create(request));

// then
assertThat(thrown)
    .isInstanceOf(ApiException.class)
    .extracting("status").isEqualTo(HttpStatus.NOT_FOUND);
```

Without AssertJ (JUnit 5): `ApiException thrown = assertThrows(ApiException.class, () -> service.create(request));`
in `// when`, the property assertions in `// then`. Placeholders have no sections.

**B4. Assertions:** AssertJ when it is on the classpath, otherwise the JUnit
assertions. An exception assertion checks the type AND the property that tells
it apart (status, code, message) — never a bare "throws". Not `assertNotNull`
alone, not `verify` alone.

**B5. Collaborators:** mock the classes that stand for a database or network
boundary (repositories, gateways, clients) with Mockito
(`@ExtendWith(MockitoExtension.class)`); build real domain objects, DTOs and
value types.

**B6. Setup:** the class under test, when every test builds it the same way, is a
field (`private final Calculator calculator = new Calculator();`, or `@InjectMocks`
with `@Mock` collaborators). Extract a private helper for construction repeated
across tests (`validRequest()`, `activeOffer()`).

**B7. Test class:** `<Target>Test` in the target's package under the test root,
unless a test class for the target already exists — then add to that one.

**B8. Size.** Write the shortest class that proves the plan; a human reviews it
in one sitting. A test body is typically under 15 lines, and a test class many
times longer than its target means repetition, not thoroughness:
- arrange shared by tests is a field, `@BeforeEach` or a helper (B6) taking only
  the values a test changes;
- `verify` only the interaction the scenario is about — no
  `verifyNoMoreInteractions` / `verifyZeroInteractions` unless the scenario is
  "X is not called";
- one assertion chain on the result, not one statement per field;
- no comments besides the three section lines.
