# Dependency Injection: Hilt vs Koin vs Manual DI

> Every Android app has DI — the question is whether it's intentional. Done well, DI gives you fast tests, swappable implementations, and clean module boundaries. Done badly, it tanks build time, crashes on first launch, or forces every test to construct the entire object graph. **Hilt** is the conventional Android-integrated choice, **Koin** is a serious option for KMP and runtime-configured graphs, and **manual DI** is often the smallest and most transparent choice for libraries and modest graphs. Verify current compiler/plugin capabilities before choosing.

---

> [!NOTE]
> **Kotlin Multiplatform Deep Dive:** For a comprehensive guide on sharing Koin graphs across Android and iOS within a KMP module, resolving cross-platform initializations, and dealing with platform-specific injections, see [`../kotlin-multiplatform/ecosystem/dependency-injection.md`](../kotlin-multiplatform/ecosystem/dependency-injection.md).

---

## Why DI Matters (Briefly)

Without DI, your `CheckoutViewModel` constructs its own `Repository`, which constructs its own `Retrofit`, which constructs its own `OkHttp`. Every test of the ViewModel runs a real network. Every change to `OkHttp`'s init touches `CheckoutViewModel`.

With DI:

- Dependencies are **passed in** (constructor params).
- Tests substitute fakes trivially.
- Lifecycle scopes are explicit.
- Modules are testable in isolation.

The mechanism — Hilt, Koin, manual — affects ergonomics, build time, and crash-class profile. The underlying *principle* is the same.

### DI ≠ Service Locator

A subtle but important distinction:

- **DI** — the container *gives* you your dependencies via constructor parameters. The class is unaware of the container.
- **Service Locator** — the class *asks* the container for its dependencies (`container.get<Repo>()`). The class depends on the container.

Service Locator hides dependencies behind global accessors. DI makes them visible in the constructor signature. **Always prefer DI.** Koin started as a Service Locator and has evolved toward DI semantics; we'll come back to this.

---

## Option 1: Manual DI

Before reaching for a framework, know what it's saving you from.

```kotlin
class NetworkService(client: OkHttpClient)
class UserRepository(private val api: NetworkService)
class CheckoutViewModel(private val repo: UserRepository) : ViewModel()

class AppContainer(applicationContext: Context) {
    val okHttp by lazy { OkHttpClient.Builder().build() }
    val networkService by lazy { NetworkService(okHttp) }
    val userRepository by lazy { UserRepository(networkService) }

    fun checkoutViewModelFactory(): ViewModelProvider.Factory =
        object : ViewModelProvider.Factory {
            override fun <T : ViewModel> create(modelClass: Class<T>): T =
                CheckoutViewModel(userRepository) as T
        }
}

// MainApplication
class MainApplication : Application() {
    lateinit var container: AppContainer
    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}

// Activity
val vm: CheckoutViewModel by viewModels {
    (application as MainApplication).container.checkoutViewModelFactory()
}
```

**Pros:**
- Zero build-time overhead.
- No reflection, no annotation processors, no library upgrade risk.
- 100% explicit — you see every wire.
- Required for SDKs (you can't force consumers to use your DI framework).

**Cons:**
- Massive boilerplate at scale. `AppContainer` grows to thousands of lines.
- Scoping (per-Activity, per-Session) is manual and error-prone.
- ViewModelFactory plumbing for every ViewModel.
- Renaming a constructor parameter is a multi-file change.

**Verdict:** SDKs, libraries, and very small apps (< 5 screens). Anything bigger needs a framework.

---

## Option 2: Hilt (Dagger Wrapped)

Hilt is Google's opinionated Dagger wrapper, generating the factory code at compile time.

```kotlin
@HiltAndroidApp
class MainApplication : Application()

@Singleton
class NetworkService @Inject constructor(private val okHttp: OkHttpClient)

@Singleton
class UserRepository @Inject constructor(private val api: NetworkService)

@HiltViewModel
class CheckoutViewModel @Inject constructor(
    private val repository: UserRepository,
) : ViewModel()

@AndroidEntryPoint
class CheckoutActivity : AppCompatActivity() {
    private val vm: CheckoutViewModel by viewModels()
}
```

For things you don't own (interfaces, Retrofit instances), use modules:

```kotlin
@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {
    @Provides @Singleton
    fun provideOkHttp(): OkHttpClient =
        OkHttpClient.Builder()
            .addInterceptor(HttpLoggingInterceptor())
            .build()

    @Provides @Singleton
    fun provideRetrofit(okHttp: OkHttpClient): Retrofit =
        Retrofit.Builder()
            .baseUrl("https://api.example.com/")
            .client(okHttp)
            .build()
}
```

### Hilt Scope Hierarchy

Hilt's killer feature: predefined scopes that match Android's lifecycle.

| Scope | Lives as long as | Use for |
|---|---|---|
| `@Singleton` | Application | Retrofit, Room DB, analytics, app-wide caches |
| `@ActivityRetainedScoped` | Logical Activity lifetime across recreation | Dependencies shared by ViewModels under the retained Activity; each Hilt ViewModel uses ViewModelComponent |
| `@ActivityScoped` | Activity instance | Activity-specific state (rare) |
| `@ViewModelScoped` | ViewModel | Per-screen repositories, use-cases |
| `@FragmentScoped` | Fragment | Fragment-specific UI helpers |
| `@ViewScoped` | View | Custom view helpers |
| `@ServiceScoped` | Service | Service-local resources |

Each scope corresponds to a `Component` (`SingletonComponent`, `ActivityComponent`, etc.). Dependencies installed in a lower-scope component can access higher-scope dependencies, but not the reverse.

### Hilt Assisted Inject

For dependencies that need *runtime* parameters (a `productId` that comes from a deeplink):

```kotlin
@HiltViewModel(assistedFactory = DetailViewModel.Factory::class)
class DetailViewModel @AssistedInject constructor(
    @Assisted val productId: String,
    private val repo: ProductRepository,
) : ViewModel() {

    @AssistedFactory
    interface Factory {
        fun create(productId: String): DetailViewModel
    }
}

// Composable
val vm: DetailViewModel = hiltViewModel<DetailViewModel, DetailViewModel.Factory>(
    creationCallback = { factory -> factory.create(productId) }
)
```

### Entry Points (For Non-Hilt-Aware Classes)

When you need a Hilt-provided object inside something Hilt doesn't manage (`ContentProvider`, third-party callbacks):

```kotlin
@EntryPoint
@InstallIn(SingletonComponent::class)
interface AnalyticsEntryPoint {
    fun analytics(): Analytics
}

// Then anywhere:
val analytics = EntryPointAccessors
    .fromApplication(context, AnalyticsEntryPoint::class.java)
    .analytics()
```

### Hilt + Compose ViewModel

```kotlin
@Composable
fun CartScreen() {
    val vm: CartViewModel = hiltViewModel()    // resolves via @HiltViewModel
    val state by vm.state.collectAsStateWithLifecycle()
    // ...
}
```

### Hilt + WorkManager

```kotlin
@HiltWorker
class SyncWorker @AssistedInject constructor(
    @Assisted appContext: Context,
    @Assisted params: WorkerParameters,
    private val repo: SyncRepository,
) : CoroutineWorker(appContext, params) {
    override suspend fun doWork(): Result { /* ... */ }
}
```

### The Build-Time Cost

Hilt/Dagger support KSP processing. Dagger 2.48 introduced KSP in alpha; stable support starts with Dagger 2.60 and KSP 2.3.9 or newer. From Dagger 2.59 the Hilt Gradle plugin requires AGP 9. Use mutually compatible current plugin/processor versions and check all processors in the graph. KSP avoids KAPT's Java-stub stage, but speed and incremental behavior depend on the actual build; measure the project rather than promising a fixed multiplier.

```kotlin
plugins {
    id("com.google.dagger.hilt.android")
    id("com.google.devtools.ksp")
}

dependencies {
    implementation("com.google.dagger:hilt-android:2.60.1")
    ksp("com.google.dagger:hilt-compiler:2.60.1")
}
```

Still: Hilt generates a lot of code. On a 100-module project, the Hilt step is often the bottleneck. Run `./gradlew assembleDebug --scan` and inspect "Annotation processing" time. If it's > 30%, the Hilt step is your slowest task.

### Pros / Cons

**Pros:**
- Compile-time safety. Forget a `@Provides` and the build fails.
- Predefined Android scopes match Android's lifecycle exactly.
- Deep Jetpack integration (Compose, ViewModel, WorkManager, Navigation).
- Google-supported.

**Cons:**
- Build time, even on KSP, is significant.
- Cryptic compile errors (`error: [Dagger/MissingBinding]`) require Dagger fluency.
- Tied to Android — does not work for pure-Kotlin / KMP modules.
- Heavyweight if your project is small.

---

## Option 3: Koin (Now With Compiler Plugin)

Koin started as a **Service Locator** — dependencies resolved at runtime via a global registry. Mostly perceived as "lightweight, fast build, but no compile-time safety." That's no longer the full story.

Koin 4.2+ supports the native Kotlin compiler plugin, replacing its earlier KSP annotation processor. It checks the statically visible graph at compile time, including supported DSL definitions; dynamic registration and externally supplied dependencies still need verification. Its guarantees and build-time cost are not identical to Hilt’s.

### Basic Koin (DSL Style)

The original Koin API uses a DSL:

```kotlin
val networkModule = module {
    single { OkHttpClient.Builder().build() }
    single { NetworkService(get()) }
    single { UserRepository(get()) }
    viewModel { CheckoutViewModel(get()) }
}

class MainApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        startKoin {
            androidContext(this@MainApplication)
            modules(networkModule)
        }
    }
}

class CheckoutActivity : AppCompatActivity() {
    private val vm: CheckoutViewModel by viewModel()
}
```

Without the compiler plugin, DSL-style is runtime DI: missing dependencies can crash at first access. The native compiler plugin can also validate supported DSL definitions.

### Koin Annotations (Modern, Compile-Time Safe)

Koin Annotations with the native compiler plugin (`io.insert-koin.compiler.plugin`) require Kotlin 2.3.20 or later and a plugin release compatible with the selected Kotlin version.

```kotlin
import org.koin.core.annotation.*
import org.koin.plugin.module.dsl.startKoin

@Single
class NetworkService(private val okHttp: OkHttpClient)

@Single
class UserRepository(private val api: NetworkService)

@KoinViewModel
class CheckoutViewModel(
    private val repository: UserRepository,
) : ViewModel()

@Module
@ComponentScan("com.example.app")
class AppModule {
    @Single
    fun httpClient(): OkHttpClient = OkHttpClient.Builder().build()
}

@KoinApplication(modules = [AppModule::class])
class AppConfiguration

class MainApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        startKoin<AppConfiguration> {
            androidContext(this@MainApplication)
        }
    }
}
```

The compiler plugin validates the visible graph and supports KMP. The older KSP workflow generated an `AppModule().module` extension; it is not generated by the native compiler plugin. Continue testing dynamically loaded modules and externally provided dependencies.

### Koin Scopes

| Definition | Lives | Equivalent Hilt |
|---|---|---|
| `single { }` / `@Single` | App | `@Singleton` |
| `factory { }` / `@Factory` | New each request | None (Hilt = no annotation) |
| `scoped { }` / `@Scope` | Custom scope (e.g., feature) | Closest to `@ActivityRetainedScoped` |
| `viewModel { }` / `@KoinViewModel` | ViewModel | `@HiltViewModel` |

Koin's scopes are more flexible than Hilt's (you can define your own), but they don't match Android's lifecycle as automatically.

### Pros / Cons

**Pros:**
- Build time can be lower than Hilt's; measure clean and incremental builds rather than assuming a fixed gain.
- KMP-friendly — works for iOS / desktop / web targets.
- DSL is approachable; annotations are familiar.
- With the compiler plugin: compile-time validation for statically visible graphs.

**Cons:**
- Runtime configuration can still fail with `NoDefinitionFoundException` if a dynamically loaded or externally supplied dependency is missing.
- Less rigid scope hierarchy than Hilt — Android lifecycle integration is less automatic.
- Smaller community than Hilt (though active and growing).
- Mixing DSL and annotations in the same codebase is confusing.

---

## Manual DI vs Hilt vs Koin: Side-by-Side

| Property | Manual DI | Hilt | Koin (DSL) | Koin (Annotations) |
|---|---|---|---|---|
| Compile-time safety | Manual | Yes | With compiler plugin for supported static DSL | With compiler plugin for static graph |
| Build time impact | None | High | Low | Low–Medium |
| Boilerplate | High | Low | Low | Low |
| Multi-module wiring | Manual | First-class | Manual | First-class |
| KMP support | Yes | No | Yes | Yes |
| Scope flexibility | Manual | Fixed set | Flexible | Flexible |
| Compose integration | Manual factory | `hiltViewModel()` | `koinViewModel()` | `koinViewModel()` |
| WorkManager | Manual | `@HiltWorker` | Manual `module` | `@KoinWorker` |
| Testing fakes | Direct construction | `@TestInstallIn` | `loadKoinModules` | `loadKoinModules` |

---

## Multi-Module DI

The pattern modern Android codebases use:

```
:feature:cart:api    — interfaces, sealed UI states
:feature:cart:impl   — Hilt modules + ViewModel + Repository
:app                 — wires everything together
```

### Hilt multi-module

Each `:impl` module ships a `@Module @InstallIn(SingletonComponent::class)` that binds its `:api` interfaces. The `:app` module installs the Hilt application. No additional configuration: Hilt walks the classpath and merges all `@Module`s automatically.

### Koin multi-module

Each module exports a `Module` value. The `:app` collects them and passes to `startKoin`:

```kotlin
startKoin {
    androidContext(this@MainApplication)
    modules(
        listOf(
            cartModule,
            paymentsModule,
            analyticsModule,
        )
    )
}
```

Slightly more manual; trivially testable per module.

---

## Testing

### Hilt — `@TestInstallIn`

Use `@TestInstallIn` in the test source set to replace the production `NetworkModule` in its singleton component. This replacement supplies both original bindings so checkout and other consumers can still resolve their dependencies. The fake OkHttp interceptor returns a local response for every request.

```kotlin
@Module
@TestInstallIn(
    components = [SingletonComponent::class],
    replaces = [NetworkModule::class],
)
object FakeNetworkModule {
    @Provides @Singleton
    fun provideOkHttp(): OkHttpClient =
        OkHttpClient.Builder()
            .addInterceptor { chain ->
                Response.Builder()
                    .request(chain.request())
                    .protocol(Protocol.HTTP_1_1)
                    .code(200)
                    .message("OK")
                    .body("checkout succeeded".toResponseBody())
                    .build()
            }
            .build()

    @Provides @Singleton
    fun provideRetrofit(okHttp: OkHttpClient): Retrofit =
        Retrofit.Builder()
            .baseUrl("https://example.test/")
            .client(okHttp)
            .build()
}

@RunWith(RobolectricTestRunner::class)
@Config(application = HiltTestApplication::class, sdk = [35])
@HiltAndroidTest
class CheckoutTest {
    @get:Rule val hiltRule = HiltAndroidRule(this)
    @Inject lateinit var retrofit: Retrofit

    @Test fun checkout_usesFakeNetworkAndActivityViewModel() {
        hiltRule.inject()
        val request = Request.Builder().url("https://example.test/checkout").build()
        retrofit.callFactory().newCall(request).execute().use { response ->
            assertEquals("checkout succeeded", response.body?.string())
        }

        ActivityScenario.launch(CheckoutActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                val vm = ViewModelProvider(activity)[CheckoutViewModel::class.java]
                assertSame(vm, ViewModelProvider(activity)[CheckoutViewModel::class.java])
            }
        }
    }
}
```

This Robolectric test launches the manifest-registered `@AndroidEntryPoint` activity after Hilt sets up the test component. `ViewModelProvider` uses the activity's Hilt factory and `ViewModelStore`. Hilt rejects direct field injection of a `@HiltViewModel` at compile time.

### Koin — `loadKoinModules` + override

```kotlin
@Before
fun setup() {
    startKoin {
        allowOverride(true) // Explicitly permit the test replacement below.
        modules(appModule)
    }
    loadKoinModules(
        module {
            single<Api> { FakeApi() }
        }
    )
}

@After fun teardown() { stopKoin() }
```

---

## Migration Paths

| From | To | Notes |
|---|---|---|
| Manual → Hilt | Add `@HiltAndroidApp`; annotate one module at a time. Hilt happily coexists with manual code for the migration period. |
| Manual → Koin | Add `startKoin` + a single module first, retire `AppContainer` gradually. |
| Dagger → Hilt | Use Hilt's `@HiltAndroidApp` + migrate components one at a time. Dagger and Hilt coexist via `@DefineComponent`. |
| Koin DSL → Koin Annotations | Coexist freely; annotate gradually. |
| Hilt → Koin | Rare. Usually because of KMP needs or build time. Module-by-module migration. |
| Koin → Hilt | Rare. Usually after a runtime crash from a missing definition. Rip-and-replace; both can't coexist easily. |

---

## When Each Wins

| Scenario | Pick |
|---|---|
| Public SDK | **Manual DI** — never force consumers into a framework |
| KMP app | **Koin** — Hilt is Android-only |
| Android-only enterprise app, 50+ modules | **Hilt** — scoping discipline + compile-time safety pay off |
| Android-only app where build time is killing morale | **Evaluate Koin** — benchmark the native compiler plugin on your project |
| New small app (< 10 screens) | **Either**, leaning Koin for simplicity |
| Legacy Dagger codebase | **Migrate to Hilt** — same compile-time safety, much less ceremony |
| Need fastest test cycle | **Koin** — DSL fakes load instantly |

---

## Failure Modes

| Symptom | Cause | Fix |
|---|---|---|
| Build fails: `[Dagger/MissingBinding]` | Hilt can't construct a dep | Add `@Provides` or `@Inject constructor` |
| Build fails: `[Dagger/DuplicateBindings]` | Two `@Provides` for the same type | Use `@Qualifier` or remove one |
| Annotation processing dominates measured builds | Processor work, invalidated inputs or stub generation | Inspect a build trace and evaluate a supported KSP setup; measure clean and incremental builds separately |
| Runtime crash `NoDefinitionFoundException` (Koin) | The requested definition is missing from the active graph | Add or load the required module. Enable the compiler plugin to catch missing dependencies in supported DSL definitions and annotations. Test dynamic wiring. |
| Hilt complains "non-Hilt-managed class" | Activity / Fragment not `@AndroidEntryPoint` | Annotate it |
| ViewModel constructor needs runtime param | Hilt can't inject it directly | Use `@AssistedInject` + `@AssistedFactory` |
| Mock isn't injected in test | Hilt picks production module first | `@TestInstallIn(replaces = [...])` |
| Circular dependency | A → B → A | Refactor (often via interface) or introduce `Provider<T>` for lazy resolution |
| Memory leak — singleton holds Activity | Wrong scope | Use `@ActivityRetainedScoped` / `@ActivityScoped`, never `@Singleton` for Activity-coupled state |
| `EntryPointAccessors` returns wrong scope | Wrong component | Match the component to the lifetime (Application/Activity) |
| ProGuard/R8 strips Hilt classes | Missing keep rules | `consumer-rules.pro` from Hilt is automatic; verify R8 isn't stripping yours |
| Koin `single` recreated every test | `stopKoin()` not called | `@After fun teardown() { stopKoin() }` |
| Hilt + Compose fails with "no ViewModelProvider.Factory" | `LocalContext.current` not Hilt-aware | Use `hiltViewModel()` from `androidx.hilt.lifecycle.viewmodel.compose` (artifact `androidx.hilt:hilt-lifecycle-viewmodel-compose`, since AndroidX Hilt 1.3.0) |

---

## Common Pitfalls

- **Mixing Koin DSL and Annotations carelessly.** Pick one style per module to keep mental model consistent.
- **Wrong Hilt scope.** `@Singleton` for an Activity-tied object = memory leak forever. Pick the smallest scope that fits.
- **Forgetting `@Qualifier`.** Two `OkHttpClient`s (auth vs unauthenticated)? Without qualifiers, Hilt can't disambiguate.
- **Service Locator usage of Koin DSL.** Calling `getKoin().get<Repo>()` throughout your code defeats DI — it's now a runtime locator. Use constructor injection.
- **Heavy work in Application injection.** Dependencies actually requested by injected fields can be constructed on the startup path. A singleton scope caches a binding after request; it does not eagerly construct every possible binding. Consider Provider or Lazy only when deferring that dependency preserves its initialization contract.
- **`@Singleton` for everything.** Then your test container holds half the world. Smaller scopes = faster tests.
- **No `@HiltWorker` for WorkManager.** `WorkManagerInitializer` doesn't see Hilt-managed Workers without the annotation + `androidx.hilt:hilt-work` dep.
- **Manual `ViewModelFactory` with Hilt installed.** Just annotate `@HiltViewModel` and inject via `hiltViewModel()` / `by viewModels()`.

---

## Probing Questions

1. Explain DI vs Service Locator. Why is constructor injection preferred?
2. Walk through Hilt's scope hierarchy. Why does `@Singleton` matter vs `@ActivityRetainedScoped`?
3. KAPT vs KSP — concrete build time difference. How do you migrate Hilt from KAPT to KSP?
4. Your app needs runtime parameters in a ViewModel (a `productId` from a deeplink). How do you wire it with Hilt?
5. Why is Koin's DSL form considered a Service Locator? How do Koin Annotations + compiler plugin change that?
6. You're building a public SDK. Which DI approach do you ship, and why?
7. A KMP project must share business logic between Android and iOS. Pick Hilt or Koin. Justify.
8. Hilt complains `[Dagger/MissingBinding]` for `Foo` requested from `Bar`. Walk through your debugging.
9. Two `OkHttpClient`s in your graph (authenticated vs unauthenticated). How do you wire both?
10. Compare the testing story: how do you swap a real `Api` for a `FakeApi` in Hilt vs Koin?
11. A circular dependency `UserRepo → AuthClient → UserRepo`. How do you fix it (two valid approaches)?
12. Build times jumped 40% after migrating to Hilt. Walk through investigation.

## Answer Key

1. **Explain DI vs Service Locator. Why is constructor injection preferred?**
   DI injects dependencies from the outside via constructors; Service Locator forces the class to actively request dependencies from a global registry. Constructor injection is preferred because it makes dependencies explicitly visible in the API, doesn't couple the class to a framework, and makes testing trivial by just passing fakes.
2. **Walk through Hilt's scope hierarchy. Why does `@Singleton` matter vs `@ActivityRetainedScoped`?**
   `@Singleton` lives for the entire app process, meaning state is shared globally and persists across all screens. `@ActivityRetainedScoped` lives only as long as an Activity logical session (surviving rotation) but is garbage collected when the user fully backs out of the screen, keeping memory lean and resetting state properly between distinct visits.
3. **KAPT vs KSP — concrete build time difference. How do you migrate Hilt from KAPT to KSP?**
   KSP can avoid KAPT's Java-stub generation. Measure the selected processors and build workload; there is no universal twofold gain. Dagger 2.48 was the alpha introduction; stable KSP support starts at Dagger 2.60 with KSP 2.3.9+, so choose a current supported Hilt/KSP combination and migrate processor dependencies together.
4. **Your app needs runtime parameters in a ViewModel (a `productId` from a deeplink). How do you wire it with Hilt?**
   Annotate the constructor with `@AssistedInject`, annotate the runtime parameter with `@Assisted`, define an `@AssistedFactory` interface inside the ViewModel, and construct it in Compose using `hiltViewModel(creationCallback = { factory -> factory.create(productId) })`.
5. **Why is Koin's DSL form considered a Service Locator? How do Koin Annotations + compiler plugin change that?**
   Without compiler checks, Koin's classic DSL resolves dependencies at runtime via `get()`; missing definitions can crash at runtime. The native compiler plugin validates statically visible annotated and supported DSL bindings, while dynamic or external dependencies still need runtime verification.
6. **You're building a public SDK. Which DI approach do you ship, and why?**
   Manual DI. You cannot force consumer apps to adopt a specific DI framework (Hilt/Koin), nor should you pollute their build graph or runtime with your internal framework choices. Manual DI is fully isolated and transparent.
7. **A KMP project must share business logic between Android and iOS. Pick Hilt or Koin. Justify.**
   Koin. Hilt relies entirely on the Android lifecycle, Android components (`Context`), and Java-specific annotations/Dagger. Koin is pure Kotlin and natively supports multiplatform resolution for both Android and iOS targets.
8. **Hilt complains `[Dagger/MissingBinding]` for `Foo` requested from `Bar`. Walk through your debugging.**
   Check if `Foo` has an `@Inject constructor`. If it's an interface or 3rd party class, check if a `@Provides` or `@Binds` exists. Finally, ensure the `@Module` containing the provision is annotated with `@InstallIn` matching a component that `Bar` has access to.
9. **Two `OkHttpClient`s in your graph (authenticated vs unauthenticated). How do you wire both?**
   Define a custom `@Qualifier` annotation for each (e.g., `@AuthClient` and `@PublicClient`). Annotate the respective `@Provides` methods with them, and use the exact same qualifier annotation on the constructor parameter where they are injected.
10. **Compare the testing story: how do you swap a real `Api` for a `FakeApi` in Hilt vs Koin?**
    In Hilt, create a new module with `@TestInstallIn(replaces = [ProdModule::class])` that provides the fake. In Koin, load a new module in the `@Before` setup using `loadKoinModules(module { single<Api> { FakeApi() } })`.
11. **A circular dependency `UserRepo → AuthClient → UserRepo`. How do you fix it (two valid approaches)?**
    1. Architectural fix: Extract the shared logic into a 3rd class (e.g., `SessionStorage`) that both depend on. 2. Framework fix: Inject a `Provider<UserRepo>` (Hilt) or use `inject<UserRepo>()` lazily (Koin) so the dependency is only resolved when accessed, breaking the construction loop.
12. **Build times jumped 40% after migrating to Hilt. Walk through investigation.**
    Run `./gradlew assembleDebug --scan`. Check if KAPT is being used instead of KSP. Ensure configuration caching is not broken by dynamic logic in Gradle. Ensure Hilt modules are scoped narrowly, as massive `@Singleton` graphs increase processing time.

---

## Further Reading

- [`components.md`](components.md) — Hilt component hierarchy deep dive.
- [`scopes.md`](scopes.md) — Hilt scopes vs coroutine scopes compared.
- [`dependency-injection.md`](dependency-injection.md) — DI patterns canonical.
- [`room-vs-datastore.md`](room-vs-datastore.md) — injecting DAOs / DataStore.
- [`../architecture/modularization-strategies.md`](../architecture/modularization-strategies.md) — DI across `:api` / `:impl` modules.
- [`../architecture/viewmodel.md`](../architecture/viewmodel.md) — `@HiltViewModel` and factories.
- [`../../platform-engineering/build-graph-scaling.md`](../../platform-engineering/build-graph-scaling.md) — KAPT → KSP migration impact.
- [`../../kotlin/language-core/delegation.md`](../../kotlin/language-core/delegation.md) — `by viewModels()` / `by hiltViewModel()` mechanics.
- [Hilt documentation](https://developer.android.com/training/dependency-injection/hilt-android) — official.
- [Koin documentation](https://insert-koin.io/) — official.
- [Koin Annotations](https://insert-koin.io/docs/reference/koin-annotations/start) — compiler plugin reference.
- [Manuel Vivo — Dependency injection on Android with Hilt](https://medium.com/androiddevelopers/dependency-injection-on-android-with-hilt-67b6031e62d) — Google DevRel post.

### Official verification references

- [Primary documentation or owning implementation](https://dagger.dev/hilt/components.html)
- [Primary documentation or owning implementation](https://dagger.dev/semantics/advanced.html#scopes)
- [Primary documentation or owning implementation](https://github.com/google/dagger/releases/tag/dagger-2.48)
- [Primary documentation or owning implementation](https://insert-koin.io/docs/reference/koin-core/modules/)
- [Primary documentation or owning implementation](https://insert-koin.io/docs/reference/koin-test/verify/)
- [Primary documentation or owning implementation](https://kotlinlang.org/docs/ksp-overview.html)
- [Dagger KSP guide](https://dagger.dev/dev-guide/ksp.html)
- [Dagger 2.59 release notes](https://github.com/google/dagger/releases/tag/dagger-2.59)
- [Dagger 2.60 release notes](https://github.com/google/dagger/releases/tag/dagger-2.60)
- [Koin migration from KSP to compiler plugin](https://insert-koin.io/docs/migration/from-ksp-to-compiler-plugin/)
- [AndroidX Hilt release notes](https://developer.android.com/jetpack/androidx/releases/hilt)
