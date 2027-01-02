# Feature Flags & Remote Config

> A 45-60 minute mobile system-design walkthrough for the feature-flag + remote-config subsystem of an Android app: kill switches, server-driven config, evaluation rules, fetch lifecycle, fallback for offline. A/B experimentation builds on top (`a-b-testing-infrastructure.md`, a later phase).

---

## 1. Gathering Requirements (~5 min)

> **Interviewer:** "Design a feature-flag and remote-config system for a mobile app."
> **Candidate:** "Three core problems: (1) evaluate consistently when the same user opens the app twice, (2) fetch reliably without blocking startup, (3) survive offline. I'll deep-dive the evaluation + fetch cycle."

### Functional Requirements
- **Boolean flags** (kill switch).
- **String / number config values** (e.g., button text, retry count).
- **Variant flags** (control / B / C) — same primitive used by experimentation.
- **Targeting rules** (by app version, country, locale, device tier).
- **Type-safe access** at call sites.

### Non-Functional Requirements
- **Synchronous reads** — `flag("feature_x").bool` returns from memory.
- **Fetch never blocks UI**.
- **Stable** for the session — flag doesn't flip mid-session unless explicitly opted in.
- **Offline safe** — last good values served from disk.
- **Auditable** — every evaluation can be logged.

### Out of Scope
- Statistical analysis of variants (see `a-b-testing-infrastructure.md`)
- Multi-armed bandit assignment (see `experimentation-platform.md`)
- Server-side flag UI / changeflow (out of mobile scope)
- Encryption at rest of flag values (if sensitive, a direct Android Keystore key + versioned ciphertext; see [Secure Storage on Android](../security/secure-storage-on-android.md))

---

## 2. Clarifying Questions (~3 min)

| Question | Why it matters |
|---|---|
| Who owns flags (eng, PM, both)? | UX of config editing |
| How many flags total? | Payload size, evaluation cost |
| Targeting granularity (country, version)? | Rule engine complexity |
| Need server-side evaluation? | Some flags must not be guessable client-side |
| Refresh cadence? | Periodic vs on-launch |
| Default for unknown flag? | Safe-default policy |
| Need sticky bucketing per user? | User-id hash routing |

> **Candidate:** "Mixed ownership, ~200 flags, targeting by version/country/locale/tier, sticky bucketing by user id, refresh on launch + every 4 hours, default-on or default-off per flag, single-tenant."

---

## 3. High-Level Diagram (~10 min)

```mermaid
flowchart TD
    Start["App startup"] --> Bootstrap["FlagsRepository.bootstrap"]
    Bootstrap --> Disk["Load last valid disk snapshot"]
    Disk --> Memory["Publish immutable in-memory FlagSet"]
    Memory --> Caller["Typed flag evaluation"]
    Bootstrap --> Fetch["Background fetch"]
    Fetch --> Validate["Validate schema, signature, and targeting"]
    Validate --> Accept["Check scope and revision"]
    Accept --> Persist["Atomically persist accepted snapshot"]
    Persist --> Policy{"Activation policy"}
    Policy -->|"live-safe"| Memory
    Policy -->|"session or cold start"| Memory
```

Startup never waits for the network: callers receive a last-known-good immutable snapshot, while a validated background fetch is activated live only when the flag's policy permits it.

**Components:**
- **`FlagsRepository`** — bootstraps, fetches, persists.
- **`Evaluator`** — applies targeting rules; produces a `FlagSet`.
- **`FlagSet`** — immutable snapshot read by the rest of the app.
- **`FlagFetcher`** — REST client for `/v1/flags`.
- **`FlagsStore`** — DataStore-backed persistence (JSON).

---

## 4. API Contract

### Server payload

```json
GET /v1/flags?appVer=4.12.1&os=14&country=IN&locale=en-IN&deviceTier=mid
200 OK
{
  "flags": {
    "new_checkout": { "type": "bool", "value": true },
    "max_retry": { "type": "int", "value": 5 },
    "feed_layout": { "type": "string", "value": "grid", "variant": "B" }
  },
  "scopeKey": "opaque-evaluation-scope",
  "revision": 42,
  "evaluatedAt": 1750000000,
  "stickyBucketSeed": "9f2c…e1"
}
```

`stickyBucketSeed` is a hash of the user id, used for client-side sticky bucketing of new flags; the raw id never leaves the server.

Each response is a complete snapshot for its evaluation scope. The client and server agree on an opaque scope key covering the environment, subject or anonymous assignment identity, and every input that can change targeting, such as app version, locale, and tier. The fetcher validates the returned scope against the captured request context. Keep cache entries partitioned by this key, without storing raw account identifiers in the flag cache.

The server assigns a nonnegative revision that increases with each change in evaluated values for that scope, including removals and rollbacks. Equal revisions must represent equal configuration within a scope. Replicas return the revision of the data they actually evaluated, and revisions remain monotonic across server restarts. `evaluatedAt` is diagnostic metadata. A deliberate rollback deploys the old values under a newer revision.

### Caller API (typed)

```kotlin
object Flags {
    val newCheckout: BooleanFlag = bool("new_checkout", default = false)
    val maxRetry: IntFlag = int("max_retry", default = 3, range = 1..10)
    val feedLayout: VariantFlag = variant("feed_layout", default = "control", values = listOf("control", "A", "B"))
}

// Usage:
if (Flags.newCheckout()) { ... }
val retries = Flags.maxRetry()
```

### Exposure event (analytics piggyback)

```json
{
  "event": "flag_exposed",
  "flag": "new_checkout",
  "value": true,
  "variant": null,
  "evaluatedAt": ...
}
```

> Exposure events are only fired when a flag is actually read (lazy), not on fetch.

---

## 5. Mobile App Architecture

### Module structure

```
:lib:flags
    flags-api          ← public typed Flags object
    flags-core         ← FlagsRepository, evaluator, store
    flags-codegen      ← optional Gradle codegen for typed accessors
```

### Layered diagram

```mermaid
flowchart LR
    App["Application.onCreate"] --> Repo["FlagsRepository"]
    Repo --> Disk["Snapshot store"]
    Disk --> Flow["StateFlow of immutable FlagSet"]
    Flow --> Features["Feature callers"]
    Repo --> Refresh["Background refresher"]
    Refresh --> API["Flags API"]
    API --> Validate["Validator"]
    Validate --> Accept["Scope and revision check"]
    Accept --> Disk
```

One repository owns persistence, refresh, validation, and publication, preventing features from fetching remote configuration or observing partially updated values independently.

### Key class signatures

```kotlin
interface FlagsRepository {
    val flags: StateFlow<FlagSet>                       // immutable snapshot
    suspend fun bootstrap()                              // load disk + start refresh
    suspend fun refresh()                                // explicit refresh
}

class FlagSet internal constructor(private val raw: Map<String, RawFlag>) {
    fun bool(key: String, default: Boolean): Boolean
    fun int(key: String, default: Int): Int
    fun string(key: String, default: String): String
    fun variant(key: String, default: String): String
}
```

---

## 6. Local Storage

Use a DataStore record keyed by scope. This example uses JSON serialization for typed snapshots.

```kotlin
// Snapshot serialized via kotlinx.serialization
@Serializable
data class FlagsSnapshot(
    val revision: Long,
    val flags: Map<String, RawFlag>,
    val evaluatedAt: Long,
) {
    companion object {
        val EMPTY = FlagsSnapshot(revision = -1, flags = emptyMap(), evaluatedAt = 0)
    }
}

@Serializable
data class RawFlag(val type: String, val value: JsonElement, val variant: String?)
```

`FlagsStore.read(key)` reads one entry from DataStore, returning `EMPTY` only when that scope has no entry. `write(key, snapshot)` updates the entry and its revision together with DataStore's `updateData`. A successful return means the write is durable. This example has one repository and one writer in one app process. A pre-revision cache entry can supply matching-scope fallback values with the sentinel revision `-1`; the first validated snapshot establishes the watermark. Discard legacy entries whose scope cannot be established. [DataStore updateData](https://developer.android.com/reference/androidx/datastore/core/DataStore)

---

## 7. Deep Dive: Evaluation + Fetch Cycle (~15 min)

> *I'd pick this as the deep dive because it covers: synchronous read API, async refresh, atomic apply policy, offline fallback, exposure tracking, and the type-safety story — the parts that decide whether the system is usable.*

### Fetch failure boundary

The fetcher turns HTTP errors, transport failures, absent bodies, malformed payloads, and rejected validation into a missing candidate. For Retrofit, wire `requestBody` to the nullable `await()` extension on an endpoint returning `Call<String?>`, and register the scalars converter for the raw string. This overload throws `HttpException` for non-2xx responses and returns `null` when a successful response has no body. Decode the response as `FlagsResponse`, for example with `Json { ignoreUnknownKeys = true; explicitNulls = false }` to allow new metadata and omitted nullable fields such as `variant`. The non-null `scopeKey` has no default, so a missing key fails decoding. Compare the returned key with the captured request scope before passing the snapshot to payload validation. The DataStore record and evaluation code continue to use `FlagsSnapshot`. Cancellation and failed internal checks propagate to the caller.

```kotlin
@Serializable
data class FlagsResponse(
    val scopeKey: String,
    val revision: Long,
    val flags: Map<String, RawFlag>,
    val evaluatedAt: Long,
)

class FlagsFetcher(
    private val requestBody: suspend (EvaluationContext) -> String?, // Retrofit Call<String?>.await()
    private val decode: (String) -> FlagsResponse,                   // kotlinx.serialization
    private val isValid: (FlagsSnapshot, EvaluationContext) -> Boolean,
) {
    suspend fun fetchValidatedOrNull(context: EvaluationContext): FlagsSnapshot? {
        val body = try {
            requestBody(context) ?: return null
        } catch (failure: HttpException) {
            return null // Record the HTTP status for diagnostics.
        } catch (failure: IOException) {
            currentCoroutineContext().ensureActive()
            return null // Record the transport failure.
        }
        val response = try {
            decode(body)
        } catch (failure: IllegalArgumentException) {
            return null // Record the decoding failure.
        }
        if (response.scopeKey != context.scopeKey) return null
        val candidate = FlagsSnapshot(response.revision, response.flags, response.evaluatedAt)
        return candidate.takeIf { isValid(it, context) }
    }
}
```

### Bootstrap and serialized activation

```kotlin
class DefaultFlagsRepository @Inject constructor(
    private val store: FlagsStore,
    private val fetcher: FlagsFetcher,
    private val evaluator: Evaluator,
    private val definitions: FlagDefinitions,       // per-flag apply policy
    private val context: ContextProvider,
    private val scope: CoroutineScope,
) : FlagsRepository {

    private class EvaluationSession(
        val context: EvaluationContext,
        var accepted: FlagsSnapshot,
        var active: Map<String, RawFlag>,
    )

    private val gate = Mutex()
    private val _flags = MutableStateFlow(FlagSet.EMPTY)
    override val flags = _flags.asStateFlow()
    private var session: EvaluationSession? = null
    private val launchValues = mutableMapOf<String, Map<String, RawFlag>>()

    override suspend fun bootstrap() = setEvaluationContext(context.snapshot())

    // The lifecycle owner calls this in order for account and targeting changes.
    suspend fun setEvaluationContext(next: EvaluationContext) {
        gate.withLock {
            if (session?.context?.scopeKey == next.scopeKey) return
            session = null
            _flags.value = FlagSet.EMPTY
            val cached = store.read(next.scopeKey)
            val cold = launchValues.getOrPut(next.scopeKey) {
                cached.flags.filterKeys { definitions.applyPolicy(it) == ApplyPolicy.NEXT_LAUNCH }
            }
            val initial = cached.flags.filterKeys {
                definitions.applyPolicy(it) != ApplyPolicy.NEXT_LAUNCH
            } + cold
            session = EvaluationSession(next, cached, initial)
            _flags.value = evaluator.evaluate(initial, next)
        }
        scope.launch { refresh() }
    }

    override suspend fun refresh() {
        val request = gate.withLock { session } ?: return
        val candidate = fetcher.fetchValidatedOrNull(request.context) ?: return
        gate.withLock {
            if (session !== request || candidate.revision <= request.accepted.revision) return
            currentCoroutineContext().ensureActive()
            val active = project(request, candidate) { it == ApplyPolicy.LIVE }
            val evaluated = evaluator.evaluate(active, request.context)
            withContext(NonCancellable) {
                try {
                    store.write(request.context.scopeKey, candidate)
                } catch (failure: IOException) {
                    // Log the write failure. Keep the last accepted snapshot.
                    return@withContext
                }
                request.accepted = candidate
                request.active = active
                _flags.value = evaluated
            }
        }
    }

    suspend fun onAppForegrounded() = gate.withLock {
        val current = session ?: return@withLock
        val active = project(current, current.accepted) { it != ApplyPolicy.NEXT_LAUNCH }
        val evaluated = evaluator.evaluate(active, current.context)
        current.active = active
        _flags.value = evaluated
    }

    private fun project(
        current: EvaluationSession,
        candidate: FlagsSnapshot,
        applyNow: (ApplyPolicy) -> Boolean,
    ): Map<String, RawFlag> =
        current.active.filterKeys { !applyNow(definitions.applyPolicy(it)) } +
            candidate.flags.filterKeys { applyNow(definitions.applyPolicy(it)) }
}
```

Fetches can overlap. The mutex covers scope changes, revision checks, durable writes, publication, and foreground activation. Each request captures the current session instance, so a response from an earlier activation is discarded even if the user switches away and back to the same scope. Caller cancellation can stop the fetch or waiting for the gate. Once the disk commit starts, the small `NonCancellable` block finishes persistence and publication together from the repository's point of view. A process restart loads the committed record as its starting point. [Coroutine Mutex](https://kotlinlang.org/api/kotlinx.coroutines/kotlinx-coroutines-core/kotlinx.coroutines.sync/-mutex/), [withContext](https://kotlinlang.org/api/kotlinx.coroutines/kotlinx-coroutines-core/kotlinx.coroutines/with-context.html)

A scope change clears the old public values before reading the new scope. If that read fails, defaults remain in use and refresh waits until the lifecycle owner retries the scope load successfully. This preserves the existing durable watermark through a read failure.

### Apply policy

| Policy | When to apply |
|---|---|
| **Next session** (default) | Most flags — stable user experience, no surprise toggling mid-flow |
| **Next launch (cold)** | Big changes — wait for cold start to fully take effect |
| **Live update** | Kill switches only — must propagate immediately |

Encoded in the flag definition itself:

```kotlin
val killUploadDirty = bool("kill_upload_dirty", default = false, applyPolicy = ApplyPolicy.LIVE)
```

An accepted snapshot applies live changes as soon as its write succeeds. At the foreground boundary, the same accepted snapshot supplies both live and next-session values. A response accepted after that boundary stages its next-session values for the following boundary. Projection replaces the applicable subset, including removals, so absent keys return to their typed defaults. Next-launch values stay fixed at the first load for each scope in the current process, even across scope switches. A cold start takes all values from the last accepted snapshot.

### Evaluator

```kotlin
class Evaluator @Inject constructor() {
    fun evaluate(flags: Map<String, RawFlag>, ctx: EvaluationContext): FlagSet {
        // Server is the primary evaluator; the client mostly enforces targeting that came pre-filtered.
        // For client-side sticky bucketing of variants without server round-trip:
        val resolved = flags.mapValues { (key, raw) ->
            if (raw.type == "variant" && raw.variant == null) {
                val bucket = stickyBucket(key, ctx.userId)
                raw.copy(variant = pickVariant(key, bucket))
            } else raw
        }
        return FlagSet(resolved)
    }

    private fun stickyBucket(flagKey: String, userId: String): Int {
        val hash = Hashing.sha256().hashString("$flagKey|$userId", Charsets.UTF_8).asLong()
        return ((hash % 10_000) + 10_000) % 10_000
    }
}
```

> **Sticky bucketing** ensures the same user lands in the same bucket across sessions, even if the server didn't include `variant` (e.g., for backward-compat).

### FlagSet (the read surface)

```kotlin
class FlagSet internal constructor(private val raw: Map<String, RawFlag>) {
    fun bool(key: String, default: Boolean): Boolean {
        val r = raw[key] ?: return default
        if (r.type != "bool") return default
        ExposureSink.lazyLog(key, r.value)
        return r.value.jsonPrimitive.boolean
    }
    // ... int, string, variant
}
```

`ExposureSink.lazyLog` debounces: only logs each `(flagKey, sessionId)` pair once per session.

### Typed accessors (codegen)

A Gradle code-generation task reads a YAML or JSON schema and generates the `Flags` object (KSP fits only if the definitions are annotated Kotlin declarations):

```yaml
# flags.yaml
new_checkout:
  type: bool
  default: false
  applyPolicy: NEXT_SESSION
max_retry:
  type: int
  default: 3
  range: [1, 10]
```

Generates:

```kotlin
object Flags {
    val newCheckout: BooleanFlag = BooleanFlag("new_checkout", default = false)
    val maxRetry: IntFlag = IntFlag("max_retry", default = 3, range = 1..10)
}
```

### Default-safety

```kotlin
fun safeFlag(name: String, default: Boolean, callerContext: String = ""): Boolean {
    return runCatching { flags.value.bool(name, default) }
        .getOrElse {
            Telemetry.captureException(it)
            default
        }
}
```

Defaults are not "what we want" but "what's safest if the network/disk fails." Default-on if the feature is critical; default-off if it's risky.

### Fetch lifecycle

```mermaid
sequenceDiagram
    participant App
    participant Store as Snapshot store
    participant Repo as Flags repository
    participant API as Flags API

    App->>Repo: bootstrap()
    Repo->>Store: load last valid snapshot
    Store-->>Repo: cached FlagSet
    Repo-->>App: ready for synchronous evaluation
    Repo->>API: fetch in background
    API-->>Repo: candidate config
    Repo->>Repo: validate and choose activation policy
    Repo->>Store: persist atomically
    alt live-safe
        Repo-->>App: publish new FlagSet
    else next-session
        Repo-->>App: retain current snapshot
    end
```

The lifecycle separates availability from freshness: cached flags make startup deterministic, and remote data becomes active only after validation and an explicit live-versus-next-session decision.

### Failure modes

| What breaks | Behavior |
|---|---|
| First-ever launch (no disk) | All defaults; fetch races to load before user interacts |
| Network down on launch | Last-good disk values used; refresh deferred |
| Server returns malformed JSON | Drop response, keep current; log |
| Disk file corrupted | Drop, use defaults; let fetch repair |
| Schema mismatch (new field) | Ignore unknown fields, use defaults |
| Two `refresh()` calls race | The locked revision check discards late older or duplicate responses for the current scope |

---

## 8. Trade-offs

### Storage

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **DataStore (Proto/Preferences)** | Coroutine-native, atomic | Slight ceremony | Pick this |
| Keystore-encrypted snapshot | Use only if values are sensitive | Extra code | Niche |
| Room | Overkill for ~200 keys | Slower reads | Skip |
| Plain SharedPrefs | Old | Synchronous main-thread danger | Skip |

### Fetch transport

| Option | Verdict |
|---|---|
| **REST GET** | Pick — cacheable, simple |
| WebSocket subscription | Real-time but heavy; use only for kill switches |
| FCM hint to re-fetch | Pick — sends a best-effort silent tickle to re-fetch without constant polling; because Doze, OEM restrictions, and missed messages can delay or drop it, reconcile on foreground and with periodic work for correctness |

### Variant assignment

| Where? | Verdict |
|---|---|
| Server only | Central control, multi-platform parity; no offline answer |
| Client only (sticky bucketing) | Works offline; logic duplicated per platform |
| **Hybrid (server primary, client sticky-bucketing fallback)** | Pick |

### Apply policy

| Default | Verdict |
|---|---|
| **Next session** | Pick — stable user experience |
| Immediate | Confusing mid-flow; use only for kill switches |
| Next cold start | Safest; conservative |

### Codegen

| Option | Verdict |
|---|---|
| **Generated typed accessors** | Pick — compile-time guarantees |
| Reflective `getFlag(name)` | Stringly-typed, error-prone |
| Hand-written wrappers | Toil; gets stale |

---

## 9. Major Concerns

- **Performance.** Reads are O(1) map lookups from in-memory snapshot. Never block on disk or network at call site.
- **Defaults matter.** Pick a safe default per flag. Imagine the flag service is down forever — does the app still work correctly?
- **Apply policy.** Don't flip flags mid-flow. Use "next session" by default. Live updates only for true kill switches.
- **Privacy.** No PII in the targeting context. Country/locale/version only. User id is hashed for bucketing.
- **Auditability.** Exposure events log which flag the user saw, exactly once per session. Drives A/B analysis later.
- **Sticky bucketing.** Hash by `(flagKey, userId)` so the same user is always in the same bucket, even if the server doesn't pre-assign.
- **Backward compatibility.** Old app versions must safely ignore new flag schemas. Forward compat: server only sends what the app version supports.
- **Killswitch coverage.** Every risky launch should have a corresponding kill switch. Treat them as table stakes for ship-readiness.

---

## 10. Follow-up Questions

> **Q: User opens the app, fetches new flags, presses Back, opens again — what flag values do they see?**
> Old values (the session is still active). Pending snapshot is queued and applied on a true session boundary (e.g., > 30s background). This prevents flickering UX mid-flow.

> **Q: How do you handle a kill switch needing to propagate in seconds?**
> Live-apply policy + an FCM data push that triggers a foreground refresh. Latency from "flip in dashboard" to "live on device" can be < 30s.

> **Q: How is the flag schema versioned?**
> The flag definition lives in a single YAML in the repo, generated into typed accessors. New flags can be added without server change (server returns unknown safely). Removed flags need a deprecation period (the YAML keeps them as "deprecated: true" for one release).

> **Q: How does multi-platform stay in sync?**
> Server is the source of truth for evaluation. iOS, Android, web all hit the same `/v1/flags` with their own context. Variant assignment is server-side so all platforms see the same bucket for the same user.

> **Q: How do you debug a "the flag isn't working" report?**
> Debug overlay (debug build only) showing every flag's current value and source (disk / server / default). Optionally a developer menu to override a flag locally.

> **Q: How is this tested?**
> Inject a fake `FlagsStore` and `FlagsFetcher`. Tests assert read values, apply-policy behavior, exposure logging. UI tests use a `TestFlagsRepository` that returns pre-set values.

---

## 11. Out of Scope (defended)

- **Statistical analysis** — `a-b-testing-infrastructure.md`.
- **Multi-armed bandits** — `experimentation-platform.md`.
- **Server-side flag UI** — admin tool, not mobile.
- **Encryption** — flags aren't sensitive in our model; if they were, a Keystore-encrypted snapshot.
- **Cross-app flag sharing** — separate problem.

---

## 12. Further Reading

- [Retrofit nullable body await](https://raw.githubusercontent.com/square/retrofit/trunk/retrofit/src/main/java/retrofit2/KotlinExtensions.kt) and the [scalars converter](https://raw.githubusercontent.com/square/retrofit/trunk/retrofit-converters/scalars/src/main/java/retrofit2/converter/scalars/ScalarsConverterFactory.java) — raw response strings, HTTP errors, and cancellation.
- [kotlinx.serialization JSON decoding](https://kotlinlang.org/api/kotlinx.serialization/kotlinx-serialization-json/kotlinx.serialization.json/-json/decode-from-string.html) — documented decoding failures. [Required fields](https://kotlinlang.org/api/kotlinx.serialization/kotlinx-serialization-core/kotlinx.serialization/-missing-field-exception/) remain required when [ignoring unknown keys](https://kotlinlang.org/api/kotlinx.serialization/kotlinx-serialization-json/kotlinx.serialization.json/-json-builder/ignore-unknown-keys.html) or [allowing omitted nullable fields](https://kotlinlang.org/api/kotlinx.serialization/kotlinx-serialization-json/kotlinx.serialization.json/-json-builder/explicit-nulls.html).
- [GrowthBook](https://www.growthbook.io/) — open-source flag/experimentation platform with mobile SDK.
- [Firebase Remote Config](https://firebase.google.com/docs/remote-config) — vendor reference.
- [Statsig SDK design](https://docs.statsig.com/) — modern vendor.
- [LaunchDarkly mobile patterns](https://launchdarkly.com/blog/) — apply-policy and offline considerations.
- [Martin Fowler — Feature Toggles](https://martinfowler.com/articles/feature-toggles.html) — taxonomy: release, ops, experiment, permission toggles.

---

> **Closing in the interview:** "I anchored on the evaluation + fetch cycle because the apply-policy decision determines whether the system feels stable or chaotic. Happy to dig into typed-accessor codegen, kill-switch propagation, or the debug overlay next."
