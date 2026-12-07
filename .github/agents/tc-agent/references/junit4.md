# JUnit 4 module

The pack's TEST FRAMEWORK line says JUnit 4. Surefire does not fail a test of the
wrong version — it silently does not run it — so these replace the JUnit 5 parts
of `conventions.md`:

| conventions | on JUnit 4 |
|---|---|
| A2 placeholder | `@Ignore("AI deferred: …")` instead of `@Disabled`; no `@DisplayName` |
| A7 cases | no `@RunWith(Parameterized)` (it takes over the whole class): the cases of one scenario are ONE plain method — `// given` the inputs as a list, `// when` every input through the call, `// then` one assertion on all results (`containsExactly`), so a failure shows the broken case. Cases needing different mock setup stay separate methods sharing a helper |
| B2 `@DisplayName` | does not exist; the method name carries the description |
| B3 / B4 exceptions | AssertJ `catchThrowable` works as on JUnit 5. Without AssertJ (`org.junit.Assert`, no `assertThrows`): in `// when` catch it into a variable (`ApiException thrown = null; try { service.create(request); } catch (ApiException e) { thrown = e; }`), in `// then` assert it is not null and check its property. Never `@Test(expected = ...)`: it leaves no `// then` |
| B5 Mockito wiring | `@RunWith(MockitoJUnitRunner.class)` |

`import org.junit.Test` (not `org.junit.jupiter.api.Test`), public test methods
and a public test class.

A reviewer on JUnit 4 does not report a missing `@DisplayName`.
