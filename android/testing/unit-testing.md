# Unit Testing — JUnit, MockK, Turbine, Coroutines Test

> The fastest tests are the ones that run on the JVM, not on an Android device. A staff engineer's job is to keep the test pyramid wide at the bottom: thousands of unit tests on the JVM, hundreds of integration tests on Robolectric, dozens of UI tests on a real device. Staff-level mastery means knowing JUnit 5 idioms, when to mock vs use a real fake, how to test coroutines and Flow deterministically, and how to architect for testability *before* the tests get hard to write.

---

## The Test Pyramid (Android Edition)

For existing Test Lab journeys, see the [device-test migration guidance](../../release-engineering/ci-cd-for-mobile.md#7-ui-tests-on-firebase-test-lab).

```mermaid
flowchart BT
    Unit["Many unit tests<br/>pure JVM, fast, narrow"]
    Integration["Fewer integration and UI tests<br/>Robolectric, Compose, screenshots"]
    Journey["Small set of end-to-end journeys<br/>real devices / Test Lab"]
    Unit --> Integration --> Journey
```

The useful pyramid is an economics model: broad behavior gets cheap deterministic tests, boundary integration gets fewer higher-fidelity tests, and only critical journeys pay the full device cost.

The trade-off: speed vs realism.

| Level | Speed | Realism | Tool |
|---|---|---|---|
| Unit | ~5ms / test | Low (mocked deps) | JUnit 5 + MockK |
| Robolectric | ~100ms / test | Medium (faked Android framework) | Robolectric + JUnit |
| Compose UI | ~1s / test | Medium-high | ComposeTestRule |
| Instrumentation | ~3s / test | High (real device) | Espresso |
| Journey (E2E) | ~30s / test | Highest | Firebase Test Lab, real device |

A 30-second flake on a journey test is acceptable for catching real bugs. A 30-second flake on a unit test is unacceptable.

This file covers **unit testing**. Companion file: [`ui-testing.md`](ui-testing.md).

### Staff-level test portfolio

A large Android org needs a portfolio, not a pile of tests. Each layer should have an owner, a budget, and a reason to exist.

| Layer | Primary purpose | Owner | Merge gate |
|---|---|---|---|
| Pure unit tests | Business rules, reducers, mappers, validation | Feature team | Every PR |
| Contract tests | Client/server schema and error-shape compatibility | Mobile + backend owners | Every API change |
| Integration tests | Repository, Room, fake network, sync engine | Feature/platform team | Every PR for touched module |
| Screenshot tests | Component visual states, themes, localization | Design system + feature team | Every PR touching UI |
| Macrobenchmarks | Startup, scroll, critical performance paths | Platform/performance owner | Nightly + release gate |
| Journey tests | Login, checkout, sync, payment, onboarding | Release owner + feature team | Release candidate |

The Staff review question is: "Which production failure does this test prevent, and is this the cheapest layer that can catch it?" If a journey test can be replaced by five deterministic unit and contract tests, replace it. If only a real device can expose the risk, keep the journey test and invest in flake control.

### Contract tests beat mocked optimism

Mocks prove your assumptions. Contract tests prove your assumptions still match the backend.

For mobile APIs, contract fixtures should include:
- current response shape;
- N-2 or N-3 old-client response shape;
- unknown enum values;
- missing optional fields;
- typed business errors;
- malformed but historically observed payloads.

Run these fixtures against generated clients and parsers in CI. A backend PR that removes a field still used by an old Android app should fail before it reaches production.

---

## What "Unit" Means

A unit test:
- Runs on the JVM (not a device or emulator).
- Tests one class (or a small group of related classes).
- Has no real I/O, no real network, no real database — only fakes.
- Runs in milliseconds.

If a test takes >50ms, it's not really a unit test. Common causes:
- Real Room DB (use `inMemoryDatabaseBuilder` for "fast integration" — still seconds for setup).
- Real network (use OkHttp `MockWebServer`).
- Real coroutine `delay` (use `runTest` with virtual time).

The 80/20: 80% of bugs are caught by 20% of the tests, and that 20% is the fast, focused unit test.

---

## JUnit Jupiter Setup

[JUnit 6](https://junit.org/) is the current generation and requires Java 17 or later at runtime (Kotlin 2.1+ for Kotlin-based tests). Its Platform and Jupiter APIs build on JUnit 5. The catalog below intentionally preserves a JUnit 5.10.2 teaching baseline for older compatible toolchains; use a verified JUnit 6 BOM for new JVM test suites, and do not infer Android instrumentation-test compatibility from JVM support.

```kotlin
// libs.versions.toml
[versions]
junit-jupiter = "5.10.2"
turbine = "1.0.0"
mockk = "1.13.10"

[libraries]
junit-jupiter = { module = "org.junit.jupiter:junit-jupiter", version.ref = "junit-jupiter" }
junit-jupiter-engine = { module = "org.junit.jupiter:junit-jupiter-engine", version.ref = "junit-jupiter" }
turbine = { module = "app.cash.turbine:turbine", version.ref = "turbine" }
mockk = { module = "io.mockk:mockk", version.ref = "mockk" }
```

```kotlin
// :feature:cart:impl/build.gradle.kts
dependencies {
    testImplementation(libs.junit.jupiter)
    testRuntimeOnly(libs.junit.jupiter.engine)
    testImplementation(libs.turbine)
    testImplementation(libs.mockk)
    testImplementation(libs.kotlinx.coroutines.test)
}

tasks.withType<Test>().configureEach {
    useJUnitPlatform()
}
```

Why JUnit 5 over JUnit 4:
- `@DisplayName` for human-readable test names.
- `@Nested` for grouping related tests.
- `@TestFactory` for parameterized tests without `@Parameterized`.
- Lifecycle extensions (richer than `@Rule`).
- Lambda-based assertions.

If your project still uses JUnit 4, migrate JVM tests when the runner, dependencies and extension compatibility justify it.

---

## A Good Unit Test

```kotlin
class CartViewModelTest {

    private val repository: CartRepository = mockk()
    private val dispatcher = StandardTestDispatcher()
    private lateinit var viewModel: CartViewModel

    @BeforeEach
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        viewModel = CartViewModel(repository, dispatcher)
    }

    @AfterEach
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `addItem updates the cart count`() = runTest(dispatcher) {
        coEvery { repository.add(any()) } returns Unit
        coEvery { repository.observeCart() } returns flowOf(listOf(item1))

        viewModel.addItem(item1)
        advanceUntilIdle()

        viewModel.state.test {
            val state = awaitItem()
            assertEquals(1, state.items.size)
        }
    }
}
```

Six things going right:

1. **Mocked dependencies** — `repository` is a MockK mock.
2. **Test dispatcher** — `StandardTestDispatcher` with virtual time.
3. **Main dispatcher swap** — `Dispatchers.setMain(dispatcher)` for `viewModelScope`.
4. **Clean teardown** — `Dispatchers.resetMain()` for test isolation.
5. **Turbine `.test { }`** — deterministic Flow collection.
6. **`advanceUntilIdle()`** — runs all pending coroutines.

---

## Coroutines Testing

### `runTest` and Virtual Time

This fixture fetches immediately on start, then after each 30-second delay. start launches in the supplied scope; it does not fetch eagerly before the scheduler runs.

```kotlin
class Poller(private val api: PollApi, private val scope: CoroutineScope) {
    fun start(): Job = scope.launch {
        while (isActive) {
            api.fetch()
            delay(30.seconds)
        }
    }
}
interface PollApi { suspend fun fetch() }
```

```kotlin
@Test
fun `polling happens every 30 seconds`() = runTest {
    val poller = Poller(api, scope = backgroundScope)
    poller.start()
    runCurrent() // Start work queued by StandardTestDispatcher.
    
    coVerify(exactly = 1) { api.fetch() }
    
    advanceTimeBy(30.seconds)
    runCurrent() // Execute work scheduled exactly at the new deadline.
    coVerify(exactly = 2) { api.fetch() }
    
    advanceTimeBy(60.seconds)
    runCurrent()
    coVerify(exactly = 4) { api.fetch() }
}
```

`runTest` provides:
- A `TestScope` with virtual time.
- `advanceTimeBy(duration)` to skip ahead instantly.
- `advanceUntilIdle()` to run all pending coroutines.
- `backgroundScope` for "fire and forget" work that doesn't block test completion.

Delays are skipped only on dispatchers sharing the test scheduler. Inject a TestDispatcher(testScheduler) into owned work; real IO/Default work does not gain virtual time merely because the caller uses runTest.

### `StandardTestDispatcher` vs `UnconfinedTestDispatcher`

| Dispatcher | Behavior | Use case |
|---|---|---|
| `StandardTestDispatcher` | Coroutines are queued; require `advanceUntilIdle()` or `advanceTimeBy()` to run | Tests that need to verify exact ordering of dispatches |
| `UnconfinedTestDispatcher` | Coroutines run eagerly on the test thread | Most tests where you just want to check the final state |

Choose the dispatcher for the ordering under test. UnconfinedTestDispatcher enters eagerly until suspension; it does not guarantee completion or reproduce production scheduling.

```kotlin
val dispatcher = UnconfinedTestDispatcher(testScheduler) // inside runTest; share its scheduler
// Eager entry runs until the first suspension; await the required outcome explicitly.
```

### Injecting `Dispatcher` for Testability

```kotlin
class CartViewModel @Inject constructor(
    private val repo: CartRepository,
    private val ioDispatcher: CoroutineDispatcher,    // injected
) : ViewModel() {

    fun load() = viewModelScope.launch(ioDispatcher) {
        repo.load()
    }
}
```

In production, Hilt provides `Dispatchers.IO`. In tests, replace with `UnconfinedTestDispatcher`. No `Dispatchers.IO` mocking gymnastics.

---

## Flow Testing with Turbine

[Turbine](https://github.com/cashapp/turbine) makes Flow testing deterministic:

```kotlin
@Test
fun `state emits Loading then Success`() = runTest {
    coEvery { repo.fetch() } returns flowOf(items)
    val viewModel = ItemsViewModel(repo)

    viewModel.state.test {
        assertEquals(ItemsState.Loading, awaitItem())
        assertEquals(ItemsState.Success(items), awaitItem())
        cancelAndIgnoreRemainingEvents()
    }
}
```

Key APIs:

| API | What it does |
|---|---|
| `flow.test { ... }` | Subscribes, runs assertions, then cancels and verifies all events were consumed (including completion/error) |
| `awaitItem()` | Suspends until next emission; returns it |
| `awaitComplete()` | Asserts the Flow finished normally |
| `awaitError()` | Asserts the Flow finished exceptionally |
| `expectNoEvents()` | Asserts no further emissions |
| `cancelAndConsumeRemainingEvents()` | Drain remaining; useful at end |
| `cancelAndIgnoreRemainingEvents()` | Stop without asserting |

Turbine is one option for asserting emissions and managing collection. Finite flows can use terminal operators such as `first()`, `take(n).toList()` or `toList()`; long-lived collectors need an explicit cancellation owner such as `backgroundScope` in `runTest`.

### Pitfall: collecting a never-ending flow without a cancellation plan

```kotlin
// BAD — collect never returns; test hangs
@Test fun hang() = runTest {
    flow.collect { /* never returns */ }
}

// GOOD — this fixture is finite; consume its completion too.
@Test fun ok() = runTest {
    flowOf(item).test {
        assertEquals(item, awaitItem())
        awaitComplete()
    }
}
```

---

## Mocks, Fakes, and Spies

Three different things often conflated:

| Tool | What it is | Use when |
|---|---|---|
| **Mock** | A library-generated double; you specify behavior per call | The dep has many methods; you only care about a few |
| **Fake** | A hand-written real implementation backed by in-memory state | The dep has stateful behavior; you want realistic interactions |
| **Spy** | A mock that wraps a real object; you can verify calls AND let real impl run | Rare; usually a smell |

### MockK (preferred for Kotlin)

```kotlin
class CartRepositoryTest {

    private val api: CartApi = mockk()
    private val dao: CartDao = mockk(relaxUnitFun = true)   // unit-returning calls no-op

    @Test
    fun `add stores via dao and posts to api`() = runTest {
        coEvery { api.add(any()) } returns true
        every { dao.observeAll() } returns flowOf(emptyList())

        val repo = CartRepositoryImpl(api, dao)
        repo.add(item)

        coVerify(exactly = 1) { api.add(item) }
        coVerify(exactly = 1) { dao.insert(item.toEntity()) }
    }
}
```

`coEvery`/`coVerify` work with suspending functions. `relaxUnitFun = true` makes void-returning calls no-op by default.

### Mockito-Kotlin (alternative)

```kotlin
import org.mockito.kotlin.*

private val api: CartApi = mock()

whenever(api.fetch()).thenReturn(items)
verify(api).fetch()
```

Both work; MockK has better Kotlin support (sealed classes, top-level functions, coroutines). Older projects on Mockito don't need to migrate.

### Fakes

Often clearer than mocks:

```kotlin
class FakeCartRepository(
    initialItems: List<CartItem> = emptyList(),
) : CartRepository {
    private val itemsFlow = MutableStateFlow(initialItems)

    override fun observeCart(): Flow<List<CartItem>> = itemsFlow

    override suspend fun add(item: CartItem) {
        itemsFlow.update { it + item }
    }

    override suspend fun remove(itemId: String) {
        itemsFlow.update { items -> items.filter { it.id != itemId } }
    }
}
```

This fake **is** a working CartRepository — same `Flow` semantics, same `add`/`remove`. Tests against it are more realistic than tests against mocks.

When to mock vs fake:

- Mock when the dep has > 5 methods and you only test 1–2.
- Fake when the dep has 2–4 methods and stateful behavior matters.
- Live in `:test:fixtures` so all features share fakes (see [`multi-module.md`](../build-tooling/multi-module.md)).

---

## Assertions — AssertJ / Kotlin-Test / Truth

Plain JUnit assertions are clunky. Three popular libraries:

```kotlin
// kotlin.test (built-in)
import kotlin.test.*
assertEquals(expected, actual)
assertTrue(value > 0)

// Truth (Google)
import com.google.common.truth.Truth.assertThat
assertThat(list).containsExactly("a", "b").inOrder()
assertThat(map).hasSize(3)
assertThat(throwable).hasMessageThat().contains("error")

// AssertK
import assertk.assertThat
import assertk.assertions.*
assertThat(list).containsExactly("a", "b")
assertThat(state).isInstanceOf(CartState.Success::class)
```

Truth and AssertK both produce excellent error messages. Truth is Google's; AssertK is Kotlin-native. Either is a strict improvement over plain JUnit.

For Compose UI testing, `androidx.test.espresso` has its own assertions; see [`ui-testing.md`](ui-testing.md).

---

## Testing ViewModels

The most common unit test target:

```kotlin
class CheckoutViewModelTest {

    private val repository = FakeCheckoutRepository()
    private val analytics = FakeAnalytics()
    private val dispatcher = StandardTestDispatcher()
    private lateinit var viewModel: CheckoutViewModel

    @BeforeEach
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        viewModel = CheckoutViewModel(repository, analytics)
    }

    @AfterEach
    fun tearDown() = Dispatchers.resetMain()

    @Test
    fun `initial state is Idle`() = runTest(dispatcher) {
        assertEquals(CheckoutState.Idle, viewModel.state.value)
    }

    @Test
    fun `submit success exposes the final order`() = runTest(dispatcher) {
        repository.submitResult = CheckoutResult.Success("order123")

        viewModel.submit(items, paymentMethod)
        advanceUntilIdle()
        val final = viewModel.state.value
        assertTrue(final is CheckoutState.Success)
        assertEquals("order123", (final as CheckoutState.Success).orderId)
    }

    @Test
    fun `submit failure transitions to Error with retryable flag`() = runTest(dispatcher) {
        repository.submitResult = CheckoutResult.Error("Network down", retryable = true)

        viewModel.submit(items, paymentMethod)
        advanceUntilIdle()

        val state = viewModel.state.value
        assertTrue(state is CheckoutState.Error)
        assertTrue((state as CheckoutState.Error).retryable)
    }

    @Test
    fun `submit fires analytics event`() = runTest(dispatcher) {
        viewModel.submit(items, paymentMethod)
        advanceUntilIdle()

        assertEquals(1, analytics.events.size)
        assertEquals("checkout_submit", analytics.events[0].name)
    }
}
```

Pattern:
1. Fake all dependencies.
2. Construct ViewModel with TestDispatcher.
3. Trigger action; await state changes via Turbine.
4. Assert state, side effects (analytics), and behavior (repository called correctly).

---

## Testing Repositories

```kotlin
class CartRepositoryTest {

    private val api: CartApi = mockk()
    private val dao = FakeCartDao()
    private lateinit var repo: CartRepositoryImpl

    @BeforeEach
    fun setUp() {
        repo = CartRepositoryImpl(api, dao)
    }

    @Test
    fun `observe emits cart from dao changes`() = runTest {
        repo.observeCart().test {
            assertEquals(emptyList(), awaitItem())
            dao.insert(itemEntity1)
            assertEquals(listOf(item1), awaitItem())
        }
    }

    @Test
    fun `add posts to api and inserts to dao`() = runTest {
        coEvery { api.add(any()) } returns true

        repo.add(item1)

        coVerify(exactly = 1) { api.add(item1.toDto()) }
        assertEquals(1, dao.items.size)
    }

    @Test
    fun `add does not insert to dao when api fails`() = runTest {
        coEvery { api.add(any()) } returns false

        repo.add(item1)

        assertEquals(0, dao.items.size)
    }
}
```

Critical: test the behaviors that constitute the contract. Don't test private helpers.

---

## Parameterized Tests

```kotlin
@TestFactory
fun `cart total calculation`() = listOf(
    listOf(item(100), item(200)) to 300,
    listOf(item(100), item(200), item(50)) to 350,
    emptyList<CartItem>() to 0,
).map { (items, expected) ->
    DynamicTest.dynamicTest("$items sums to $expected") {
        val cart = Cart(items)
        assertEquals(expected, cart.total)
    }
}
```

JUnit 5's `@TestFactory` generates a test per data row. Useful when verifying many input/output pairs cleanly.

---

## Time and Randomness

Inject these dependencies so tests are deterministic:

```kotlin
class TimerViewModel @Inject constructor(
    private val clock: Clock,
    private val random: Random,
) : ViewModel() { /* ... */ }
```

Test setup:

```kotlin
private val clock = Clock.fixed(Instant.parse("2024-01-15T10:00:00Z"), ZoneOffset.UTC)
private val random = Random(seed = 42)
```

Tests now produce identical output regardless of when or where they run.

---

## Coverage — Set a Floor, Not a Ceiling

JaCoCo or Kover for coverage:

```kotlin
plugins {
    id("org.jetbrains.kotlinx.kover")
}

koverReport {
    verify {
        rule {
            bound { minValue = 70; metric = MetricType.LINE; aggregation = AggregationType.COVERED_PERCENTAGE }
        }
    }
}
```

The 70% line-coverage floor catches catastrophic regressions. Don't chase 100% — covering trivial getters wastes time and produces brittle tests.

**Per-class threshold is more meaningful than overall percentage.** Critical paths should be > 90%; trivial UI scaffolding can be lower.

---

## Test Naming and Structure

Adopt a convention. Two popular ones:

### "Should ... when ..."

```kotlin
@Test fun `should emit Loading then Success when submit succeeds`() { /* ... */ }
@Test fun `should emit Error when submit fails`() { /* ... */ }
```

Readable. The backtick syntax is JVM-only.

### "Given ... When ... Then ..."

```kotlin
@Test fun `given empty cart when add called then cart has one item`() { /* ... */ }
```

More verbose; clearer intent for complex tests.

### Structure inside each test

Three-phase pattern:

```kotlin
@Test fun `submit triggers analytics`() = runTest {
    // ARRANGE
    repo.submitResult = CheckoutResult.Success("o1")
    
    // ACT
    viewModel.submit(items, paymentMethod)
    advanceUntilIdle()
    
    // ASSERT
    assertEquals(1, analytics.events.size)
}
```

Comments optional; the blank lines separate the phases.

---

## Common Anti-Patterns

### Anti-pattern: testing internals

```kotlin
// BAD
@Test fun `private helper returns correct value`() {
    val vm = CartViewModel(...)
    val result = vm.calculateTotalInternal(items)   // accessing private method!
    assertEquals(300, result)
}
```

Test the public behavior. If `calculateTotal` matters, test it via the public `submit()` flow.

### Anti-pattern: brittle mock expectations

```kotlin
// BAD — fails if you re-order verifications
coVerify(ordering = Ordering.SEQUENCE) {
    repo.fetch()
    repo.cache(any())
    analytics.track("fetch")
    analytics.track("cache")
}
```

Verify only the orderings that matter for correctness. Over-specifying makes tests brittle.

### Anti-pattern: real time / random in tests

```kotlin
// BAD
val now = System.currentTimeMillis()
```

Inject `Clock` and use `Clock.fixed`.

### Anti-pattern: each test creates ViewModel from scratch

```kotlin
@Test fun a() { val vm = CheckoutViewModel(...); ... }
@Test fun b() { val vm = CheckoutViewModel(...); ... }
@Test fun c() { val vm = CheckoutViewModel(...); ... }
```

Hoist to `@BeforeEach`:

```kotlin
@BeforeEach fun setUp() { viewModel = CheckoutViewModel(...) }
@Test fun a() { viewModel.submit(...); ... }
```

DRY; updates propagate.

### Anti-pattern: long test names

```kotlin
@Test fun `should emit Loading state then transition to Success when user submits valid checkout form with valid credit card`() { ... }
```

Split into multiple tests, each verifying one thing.

---

## Failure Modes

| Symptom | Cause | Fix |
|---|---|---|
| Test hangs forever | Collecting a never-ending flow in a scope the test waits for | Bound collection with a terminal operator, use backgroundScope, or use Turbine and cancel |
| Test fails with `IllegalStateException: Module with the Main dispatcher had failed to initialize` | `Dispatchers.setMain()` not called | Set up before constructing ViewModel |
| Tests flaky on CI but pass locally | Race condition; missing `advanceUntilIdle()` | Add explicit virtual-time advances |
| MockK records but doesn't match | `mockk()` vs `mockk<Type>()` for generic types | Use the typed form |
| Unstubbed Unit-returning suspend call fails | Strict mock has no matching answer | Use coEvery { call() } just Runs, or choose relaxUnitFun deliberately |
| An expected failure is not observed by runTest | User code caught it, or work belongs to an external scope/dispatcher | runTest reports uncaught test/child failures; inspect ownership and assert the application error contract |
| Tests pass but coverage dropped | New code untested | Set coverage floor in `kover` |
| Multiple tests share state | Forgot `@BeforeEach` to reset | Re-initialize per test |
| Nested setup is not invoked | Wrong annotation/engine or Kotlin class nesting | Jupiter runs enclosing BeforeEach for nested tests; use an inner @Nested class and the Jupiter engine. PER_CLASS changes instance lifetime, not setup inheritance |
| Slow test suite | Real DB / network / sleeps | Audit; switch to fakes + virtual time |
| Compose state not updated in test | Tests don't use `ComposeTestRule` | See [`ui-testing.md`](ui-testing.md) |
| `LiveData` value is null in tests | No `InstantTaskExecutorRule` | Use `JUnit 5 LiveData test extension`; or migrate to `StateFlow` |
| An unexpected default/null comes from a mock | Relaxed/default answer or incorrect stub | Default strict MockK mocks fail unstubbed calls; stub the required result and verify the call |
| `kotlin.test.assertEquals` produces unhelpful diff | Plain message | Use Truth or AssertK |
| Test order matters | Static / global state | Eliminate; use proper test isolation |
| `MainCoroutineRule` works but causes warnings | Old-school JUnit 4 rule with JUnit 5 | Use `Dispatchers.setMain` directly |
| Build fails: "No tests found" | JUnit 5 platform not configured | `tasks.withType<Test> { useJUnitPlatform() }` |

---

## Common Pitfalls

- **Over-mocking.** Every dep mocked means every test is brittle. Prefer fakes for stateful deps.
- **Asserting on internal state.** Test behaviors, not field values.
- **Shared setup without an explicit lifecycle contract.** BeforeAll runs once: use a static JVM method under PER_METHOD, or nonstatic BeforeAll with PER_CLASS. BeforeEach still resets per-test mutable state.
- **Skipping coroutine setup.** Tests pass locally because dispatcher coincides with test thread; fail on CI. Always set up `Dispatchers.setMain`.
- **Forgetting `Dispatchers.resetMain()`.** Test leakage across the file.
- **Naming tests after methods.** `submitTest1`, `submitTest2` is worse than meaningless. Describe the behavior.
- **No coverage floor.** Coverage drops slowly over time without a guardrail.
- **Real time in tests.** A `delay(5_000)` test takes 5 real seconds. Use virtual time.
- **Coupling tests to private implementation.** Refactoring breaks tests even when behavior is unchanged.
- **Testing the framework.** Don't test that `Room.upsert` works — test that *your repository* uses it correctly.

---

## Probing Questions

1. Test pyramid for Android — explain each level and the speed/realism tradeoff.
2. `StandardTestDispatcher` vs `UnconfinedTestDispatcher` — when to use each?
3. Walk through testing a coroutine that uses `delay(60_000)`. How do you make it run instantly?
4. Mocks vs fakes — give a concrete example of each being the better choice.
5. Why does `flow.collect { }` in a test hang? What's the Turbine alternative?
6. Inject `Dispatcher` into a class. Walk through how this makes the class testable.
7. JUnit 5 `@TestFactory` — what problem does it solve?
8. Test a ViewModel that fires analytics on submit. What's mocked, what's faked?
9. A class has 80% line coverage. How do you decide if that's good or bad?
10. Property-based tests in Kotlin — when is the investment worth it?
11. `@BeforeEach` vs `@BeforeAll` — when does each apply?
12. A new engineer mocks every dependency. What's the code-review pushback?

---

## Answer Key

1. **Test pyramid for Android — explain each level and the speed/realism tradeoff.**
   Unit (JVM, fastest, mocked dependencies), Integration (Robolectric, medium speed/realism), UI/Journey (Real devices/Espresso, highest realism, slowest). The base is broad for speed, the tip is narrow for confidence.
2. **`StandardTestDispatcher` vs `UnconfinedTestDispatcher` — when to use each?**
   StandardTestDispatcher queues work so tests can drive ordering explicitly. UnconfinedTestDispatcher enters eagerly until suspension, which can simplify a collector; neither guarantees suspended work completes without synchronization.
3. **Walk through testing a coroutine that uses `delay(60_000)`. How do you make it run instantly?**
   Use runTest with a shared TestCoroutineScheduler. Start queued work with runCurrent(), then advanceTimeBy(60.seconds) followed by runCurrent() for work due exactly at that deadline; advanceUntilIdle() suits bounded work. Delays on real IO/Default dispatchers are not skipped.
4. **Mocks vs fakes — give a concrete example of each being the better choice.**
   Mock when an interface has 20 methods but the test only cares about one (e.g., a massive API interface). Fake when the dependency is stateful and reused heavily (e.g., an in-memory `FakeUserRepository` backed by a `StateFlow`).
5. **Why does `flow.collect { }` in a test hang? What's the Turbine alternative?**
   A collection hangs when it waits for a never-ending stream in the test's completion scope. Finite flows can complete normally; use `first()`, `take(n).toList()` or an explicitly cancelled background collector. Turbine is a useful assertion tool that also supports explicit cancellation.
6. **Inject `Dispatcher` into a class. Walk through how this makes the class testable.**
   Inject the CoroutineDispatcher used by owned work. Supply a TestDispatcher(testScheduler) from runTest so virtual time and queued work share one scheduler. Eager entry with UnconfinedTestDispatcher still stops at suspension; await the required outcome.
7. **JUnit 5 `@TestFactory` — what problem does it solve?**
   It allows generating dynamic tests at runtime without the clunky syntax of JUnit 4 `@Parameterized`. Useful for testing dozens of input/output data rows (like calculation pairs) cleanly.
8. **Test a ViewModel that fires analytics on submit. What's mocked, what's faked?**
   Fake the Repository (to provide predictable, stateful success/error states). Fake or Mock the Analytics tracker to easily verify that `track("submit")` was called exactly once after the operation.
9. **A class has 80% line coverage. How do you decide if that's good or bad?**
   Coverage is a floor, not a ceiling. 80% is good if the missing 20% is boilerplate or framework glue. It's bad if the missing 20% contains critical unhandled exception branches or complex business logic.
10. **Property-based tests in Kotlin — when is the investment worth it?**
    Worth it for pure functions, parsers, mathematical calculations, and complex reducers where testing every edge case manually is impossible. Not worth it for standard UI or network glue code.
11. **`@BeforeEach` vs `@BeforeAll` — when does each apply?**
    BeforeEach runs for each test and includes enclosing setup for nested tests. BeforeAll runs once; default PER_METHOD requires a static JVM method, while PER_CLASS permits an instance method. Select lifetime independently of state isolation.
12. **A new engineer mocks every dependency. What's the code-review pushback?**
    Explain that over-mocking couples the tests to the implementation rather than the behavior. Ask them to replace stateful mocks with shared in-memory fakes to make tests resilient to refactors.

## Further Reading

- [`ui-testing.md`](ui-testing.md) — Compose UI tests, Robolectric, Paparazzi.
- [`../architecture/viewmodel.md`](../architecture/viewmodel.md) — ViewModels as test targets.
- [`../architecture/mvvm-vs-mvi.md`](../architecture/mvvm-vs-mvi.md) — testable UI state.
- [`../data-and-di/hilt-vs-koin-vs-manual-di.md`](../data-and-di/hilt-vs-koin-vs-manual-di.md) — `@TestInstallIn` for module-level test fakes.
- [`../build-tooling/multi-module.md`](../build-tooling/multi-module.md) — `:test:fixtures` shared fakes.
- [`../../kotlin/coroutines-and-flow/coroutines.md`](../../kotlin/coroutines-and-flow/coroutines.md) — `runTest`, virtual time.
- [`../../kotlin/language-core/sealed-classes.md`](../../kotlin/language-core/sealed-classes.md) — sealed types make testing simpler.
- [JUnit 5 User Guide](https://junit.org/junit5/docs/current/user-guide/) — official.
- [MockK](https://mockk.io/) — Kotlin mocking library.
- [Turbine](https://github.com/cashapp/turbine) — Flow testing.
- [Kotlinx Coroutines Test](https://kotlinlang.org/api/kotlinx.coroutines/kotlinx-coroutines-test/) — official coroutine test library.
- [Google Truth](https://truth.dev/) — assertions.
- [AssertK](https://github.com/willowtreeapps/assertk) — Kotlin-native assertions.

### Official verification references

- [Primary documentation or owning implementation](https://developer.android.com/kotlin/coroutines/test)
- [Primary documentation or owning implementation](https://developer.android.com/kotlin/flow/test)
- [Primary documentation or owning implementation](https://docs.junit.org/5.11.4/user-guide/index.html#writing-tests-nested)
- [Primary documentation or owning implementation](https://kotlinlang.org/api/kotlinx.coroutines/kotlinx-coroutines-test/kotlinx.coroutines.test/-test-coroutine-scheduler/advance-time-by.html)
