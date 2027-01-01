# WorkManager

## Overview

`WorkManager` is the Google-recommended architectural component for persistent, deferrable background work. 

If your application needs to ensure a task completes even after the app process exits, the app leaves the visible state, or the device reboots, you should use `WorkManager`. It abstracts away the massive fragmentation of Android background execution (JobScheduler, AlarmManager, BroadcastReceivers) into a single, clean API that strictly respects device battery constraints.

A Staff Engineer must understand that `WorkManager` is not just a thread pool; it is a persistent database-backed execution engine.

## Why It Matters

Before `WorkManager`, background execution was a nightmare of OS fragmentation.
- On Android 4.x, developers used `AlarmManager` to wake up the phone, completely destroying battery life.
- On Android 5.0, Google introduced `JobScheduler`, which grouped network requests to save battery, but it wasn't backwards compatible.
- Developers used libraries like Evernote's `Android-Job` or Firebase `JobDispatcher` to bridge the gap.

Today, `WorkManager` is the recommended choice for persistent work. A hand-built queue on a Service and a database has to re-solve scheduling, retries, reboot handling and the platform's background limits.

## Historical Context

When Android 8.0 (Oreo) restricted what background Services may do, teams needed another answer. How do we upload logs? How do we sync the local SQLite database?

`WorkManager` was introduced as the definitive answer. It shifted the mental model of developers from "I need this to run right now" to "I need this to run eventually, when the conditions are perfect." This shift was necessary to preserve smartphone battery life on a global scale.

## First Principles

1.  **Deferrable:** The work doesn't need to happen the exact millisecond the user clicks a button. (Uploading analytics).
2.  **Persistent:** If the app process dies, the OS remembers the work and executes it later.
3.  **Constraints:** The work can declare prerequisites (e.g., "Only run when the phone is charging and connected to Unmetered Wi-Fi").
4.  **Chaining:** Work can be chained hierarchically (e.g., "Download Image" -> "Compress Image" -> "Upload Image").

## Mental Model

Think of `WorkManager` as an **Automated Logistics Warehouse**.
- **The WorkRequest:** A shipping label with instructions ("Fragile," "Deliver when Sunny").
- **The WorkManager:** The Warehouse Manager.
- **The Worker:** The robot that actually does the task.

When you enqueue work, you hand the shipping label to the Warehouse Manager. The Manager stores it in a filing cabinet (Room Database). 
Even if the warehouse loses power (Device Reboot), when the power comes back, the Manager checks the cabinet, sees pending labels, waits for the constraints to be met, and sends out the robots.

## Internal Mechanics

How does `WorkManager` guarantee execution across reboots? It uses an internal SQLite database (via Room).

1.  When you call `WorkManager.enqueue()`, it immediately writes a row to its internal Room database. 
2.  It then looks at the OS version. 
    - Current releases require API 24 or higher (since WorkManager 2.12), so it delegates background scheduling to the OS `JobScheduler`.
    - It passes the `WorkRequest` ID to the OS.
3.  When the OS determines the conditions are right (e.g., Wi-Fi is connected), it wakes up your app process and tells `WorkManager` to execute that specific ID.
4.  `WorkManager` spins up a background thread, instantiates your `Worker` class, and calls `doWork()`.
5.  When `doWork()` finishes, `WorkManager` updates the Room database row to `SUCCEEDED`.

## Architecture

```mermaid
graph TD
    subgraph "Your App"
        UI[ViewModel/UI] -->|enqueue| WM[WorkManager API]
        Worker[CoroutineWorker]
    end
    
    subgraph "WorkManager Internals"
        WM -->|1. Save State| DB[(Internal Room DB)]
        WM -->|2. Delegate| OS[OS JobScheduler]
    end
    
    OS -.->|3. Wake up App & Trigger| Worker
    Worker -->|4. Update Status| DB
```

## Production Example

**The CoroutineWorker**

The most common Worker type in modern Android is the `CoroutineWorker`, which natively supports `suspend` functions and integrates perfectly with [Structured Concurrency](../architecture/structured-concurrency.md).

**Versions:** Kotlin · WorkManager 2.12.0 requires Android API 24+; `@HiltWorker` is from AndroidX Hilt · Tested: Kotlin 2.4.21, WorkManager 2.12.0, AndroidX Hilt 1.4.0, Dagger Hilt 2.60.1. Unit-tested on Android API 35 (Robolectric, not a device). Retrofit's `HttpException` was replaced by a stand-in and is not verified

```kotlin
// 1. Define the Work
@HiltWorker
class DataSyncWorker @AssistedInject constructor(
    @Assisted context: Context,
    @Assisted workerParams: WorkerParameters,
    private val api: Api, // Api and Database must be unscoped or @Singleton bindings
    private val db: Database
) : CoroutineWorker(context, workerParams) {

    // Runs on Dispatchers.Default automatically
    override suspend fun doWork(): Result {
        return try {
            val data = api.fetchData()
            db.save(data)
            Result.success() // Updates DB, tells OS we are done
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (e: HttpException) { // Retrofit's non-2xx response
            // Timeout, rate limit and server errors can pass; other 4xx will not.
            val code = e.code()
            if (code == 408 || code == 429 || code in 500..599) retryOrFail() else Result.failure()
        } catch (e: IOException) {
            retryOrFail() // Offline, dropped connection, socket timeout
        } catch (e: Exception) {
            Result.failure() // Unexpected error, do not retry
        }
    }

    // runAttemptCount is 0 on the first run, so this allows MAX_ATTEMPTS runs in total.
    private fun retryOrFail(): Result =
        if (runAttemptCount < MAX_ATTEMPTS - 1) Result.retry() else Result.failure()

    private companion object {
        const val MAX_ATTEMPTS = 5
    }
}

// 2. Schedule the Work (e.g., in a ViewModel or Application class)
fun scheduleSync(context: Context) {
    // Define constraints
    val constraints = Constraints.Builder()
        .setRequiredNetworkType(NetworkType.UNMETERED) // Wi-Fi only
        .setRequiresBatteryNotLow(true)
        .build()

    // Build the request
    val syncRequest = OneTimeWorkRequestBuilder<DataSyncWorker>()
        .setConstraints(constraints)
        .setBackoffCriteria(
            BackoffPolicy.EXPONENTIAL,
            WorkRequest.MIN_BACKOFF_MILLIS,
            TimeUnit.MILLISECONDS
        )
        .build()

    // Enqueue it uniquely (don't queue 5 syncs if the user clicks 5 times)
    WorkManager.getInstance(context).enqueueUniqueWork(
        "UniqueDataSync",
        ExistingWorkPolicy.KEEP, // Let a pending or running sync finish
        syncRequest
    )
}
```

`KEEP` suits a sync that takes no input and fetches the latest server state: `REPLACE` would cancel a running sync on every call and restart its backoff. Use `REPLACE` when the new request makes the old one obsolete, such as changed input. If a request that arrives during a run must cause another run, consider `APPEND_OR_REPLACE`.

`@HiltWorker` only works when WorkManager is configured with Hilt's factory. Implement `Configuration.Provider` on the `Application`:

**Versions:** Kotlin · The `workManagerConfiguration` property form; introduced version unknown · Tested: Kotlin 2.4.21, WorkManager 2.12.0, AndroidX Hilt 1.4.0, Dagger Hilt 2.60.1. Unit-tested on Android API 35 (Robolectric, not a device)

```kotlin
@HiltAndroidApp
class PlaybookApp : Application(), Configuration.Provider {
    @Inject lateinit var workerFactory: HiltWorkerFactory

    override val workManagerConfiguration: Configuration
        get() = Configuration.Builder()
            .setWorkerFactory(workerFactory)
            .build()
}
```

Also remove the default initializer in `AndroidManifest.xml`, otherwise the custom configuration does not take effect:

**Versions:** Android manifest XML (AndroidX App Startup) · Minimum version unknown · Checked: merged by Android Gradle plugin 9.4.1 with WorkManager 2.12.0

```xml
<!-- Inside <application>; the root <manifest> needs xmlns:tools -->
<provider
    android:name="androidx.startup.InitializationProvider"
    android:authorities="${applicationId}.androidx-startup"
    android:exported="false"
    tools:node="merge">
    <meta-data
        android:name="androidx.work.WorkManagerInitializer"
        android:value="androidx.startup"
        tools:node="remove" />
</provider>
```

## Tradeoffs

**WorkManager vs Foreground Services**

- **WorkManager:** 
    - *Pros:* Survives reboots. Handles constraints perfectly. Built-in retries and exponential backoff.
    - *Cons:* Execution is at the mercy of the OS. Even if constraints are met, the OS might delay execution for 10+ minutes to batch it with other apps to save battery.
- **Foreground Service:**
    - *Pros:* Supports user-visible ongoing work and higher process importance; execution remains subject to start rules, service-type limits and applicable power restrictions.
    - *Cons:* Massive developer overhead. Requires user-visible notification. Starting from the background without a valid exemption can throw on Android 12+ when targeting API 31+.

*Staff Note:* Request expedited work with `setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)` or choose `DROP_WORK_REQUEST` when falling back is inappropriate. Expedited work is quota-limited and not a guarantee of immediate execution. On pre-Android-12 releases WorkManager may use a foreground service for compatibility; supply the required foreground information.

## Failure Modes

- **The Missing Worker Factory:**
  With Hilt, implement `Configuration.Provider` with `HiltWorkerFactory` and remove the default initializer. If the default initializer stays, WorkManager uses its default factory, which looks for a `(Context, WorkerParameters)` constructor by reflection. A Hilt worker with injected dependencies has no such constructor. WorkManager catches the exception, logs "Could not create Worker" and marks the work `FAILED`, along with work chained after it (a periodic request is instead scheduled for its next period). The app does not crash, so this is easy to miss.
  *(Fix: Apply both configuration steps, and observe failures with `Configuration.Builder.setWorkerInitializationExceptionHandler`. Removing the initializer without providing a configuration is a different error: `WorkManager.getInstance(context)` throws `IllegalStateException`.)*
- **The 10-Minute Timeout:**
  Ordinary workers have a roughly ten-minute execution window. A long-running worker can run longer by explicitly supplying foreground information; it remains subject to system limits. On Android 15+ for apps targeting API 35+, each of the `dataSync` and `mediaProcessing` foreground service types has a six-hour cumulative background runtime budget per app in 24 hours; returning the app to the foreground resets the timer. On Android 16+, long-running workers can also consume job runtime quota.
  *(Fix: Checkpoint or break work into smaller chunks. Consider a user-initiated data transfer job for a qualifying user-requested transfer, or a long-running worker with foreground information when appropriate.)*
- **The Force-Stop Misconception:**
  WorkManager is persistent, but it is not a way to override explicit user intent. If the user force-stops the app from system settings, Android places the package into a stopped state and background work will not continue running as if nothing happened.
  *(Fix: Design WorkManager for app exits, process death, constraints, retries, and reboot persistence. Do not promise execution after a user force-stop; reconcile pending server/client state the next time the app is opened).*
- **Testing Nightmare:**
  Testing asynchronous, persistent OS jobs is notoriously difficult. Developers often resort to `Thread.sleep` in tests to wait for WorkManager.
  *(Fix: Use `TestListenableWorkerBuilder` to instantiate the Worker directly in unit tests and call `doWork()` synchronously).*

## Staff Engineer Thinking

1.  **Unique Work Policies:** I constantly check PRs for `ExistingWorkPolicy`. If an app calls `enqueue()` every time the user opens the Main Screen without a Unique ID, the WorkManager database will fill up with 10,000 duplicate Sync tasks, which then all compete for network and battery when it connects to Wi-Fi. It must use `enqueueUniqueWork` with `KEEP` or `REPLACE`.
2.  **Observability:** Because WorkManager runs in the background, failures are silent to the user. I ensure that a `Result.failure()` explicitly logs to our crash monitoring system (Crashlytics/NewRelic) with the specific Worker name and failure reason.
3.  **Data Passing:** You can pass data into a Worker using `Data.Builder`. However, the limit is 10KB. I reject any PR attempting to serialize a massive JSON object into the `Data` bundle. You pass the `ID` (an integer), and the Worker reads the full JSON from the local database.

## Common Misconceptions

- **"WorkManager executes instantly if my constraints are met."** False. It executes *opportunistically*. The OS might decide to wait 5 minutes to see if any other apps also want to use the network, batching the radio wakeups to save battery.
- **"I don't need WorkManager because Coroutines run in the background."** If the user swipes your app away from the Recents screen, your Coroutines die instantly. WorkManager survives.

## Probing Questions

1.  Explain the fundamental difference in use-case between a Coroutine launched in `viewModelScope` and a `CoroutineWorker` scheduled via `WorkManager`.
2.  How does `WorkManager` guarantee that a task will execute even if the device completely loses power and is rebooted?
3.  What is `ExistingWorkPolicy`, and why is it critical when enqueuing work from a high-traffic area of your application (like `MainActivity.onCreate`)?
4.  Describe the execution window of ordinary `WorkManager` workers. What architectural pattern should you use if you need to download a 5GB file?
5. What does an expedited WorkRequest request, and what happens when its quota is unavailable?
6.  Explain how `WorkManager` handles the concept of "Constraints" and how this differs from manually checking the Wi-Fi state before launching a Coroutine.
7.  If a `CoroutineWorker` returns `Result.retry()`, how does `WorkManager` decide when to execute the job again?
8.  Why must you disable the default `WorkManager` initializer in the `AndroidManifest.xml` when using Dependency Injection frameworks like Hilt?
9.  Explain the concept of Work Chaining. How do you pass output data from the first Worker into the second Worker?
10. If an Android device enters "Doze Mode", what happens to all pending `WorkManager` jobs?

## Answer Key

1. **Explain the fundamental difference in use-case between a Coroutine launched in `viewModelScope` and a `CoroutineWorker` scheduled via `WorkManager`.**
   `viewModelScope` is for immediate, non-persistent UI work that dies if the user swipes the app away. `CoroutineWorker` is for persistent, deferrable background work that must complete regardless of app process lifecycle.
2. **How does `WorkManager` guarantee that a task will execute even if the device completely loses power and is rebooted?**
   It immediately writes the task configuration to a persistent internal Room database. On reboot, it re-reads the database and re-schedules pending jobs with the OS `JobScheduler`.
3. **What is `ExistingWorkPolicy`, and why is it critical when enqueuing work from a high-traffic area of your application (like `MainActivity.onCreate`)?**
   It determines how to handle enqueuing a task with an ID that is already pending. It is critical to use `KEEP` or `REPLACE` to prevent spamming the database with thousands of duplicate tasks.
4. **Describe the execution window of ordinary `WorkManager` workers. What architectural pattern should you use if you need to download a 5GB file?**
   Ordinary workers have a roughly ten-minute execution window. For a 5GB file, checkpoint and resume transfers, and consider a user-initiated data transfer job for qualifying user-requested transfers or a long-running foreground worker when appropriate. Foreground execution is not unlimited: service-type timeouts and, on Android 16+, job runtime quotas can apply.
5. **What does an expedited WorkRequest request, and what happens when its quota is unavailable?**
   It requests prompt execution for short, important work within system quota. Use setExpedited with an OutOfQuotaPolicy to choose ordinary-work fallback or dropping the request. It does not guarantee immediate execution or exempt arbitrary background work from platform restrictions.
6. **Explain how `WorkManager` handles the concept of "Constraints" and how this differs from manually checking the Wi-Fi state before launching a Coroutine.**
   `WorkManager` passes the constraints (e.g., "Requires Unmetered Wi-Fi") to the OS, which wakes up the app *only* when met. A Coroutine manually checking state wastes battery waking the app and handling state changes itself.
7. **If a `CoroutineWorker` returns `Result.retry()`, how does `WorkManager` decide when to execute the job again?**
   It relies on the configured `BackoffPolicy` (usually `EXPONENTIAL`) and backoff delay. The OS will automatically reschedule the job further and further into the future to save battery.
8. **Why must you disable the default `WorkManager` initializer in the `AndroidManifest.xml` when using Dependency Injection frameworks like Hilt?**
   The default initializer configures WorkManager at app startup with the default factory, so your `Configuration.Provider` with `HiltWorkerFactory` does not take effect. The default factory reflects on a `(Context, WorkerParameters)` constructor, which a Hilt worker with injected dependencies lacks. Creation fails, WorkManager logs it and marks the work `FAILED`; the app does not crash.
9. **Explain the concept of Work Chaining. How do you pass output data from the first Worker into the second Worker?**
   You can schedule tasks sequentially (e.g., A -> B). Worker A returns output via `Result.success(Data)`, which `WorkManager` stores and automatically passes into Worker B's `inputData`.
10. **If an Android device enters "Doze Mode", what happens to all pending `WorkManager` jobs?**
    Doze does not let `JobScheduler` run, so pending work is deferred. It can run during a periodic maintenance window, or after the device leaves Doze because the user moves it, turns on the screen or connects a charger. The work's own constraints must still be met.

## Further Reading

- [`services.md`](services.md) — The legacy mechanism WorkManager replaces for 90% of tasks.
- [`battery-optimizations.md`](battery-optimizations.md) — How the OS decides when to actually run the enqueued WorkRequests.
- [Android Developers: WorkManager](https://developer.android.com/topic/libraries/architecture/workmanager)

### Official verification references

- [Define work requests: expedited work](https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work#expedited)
- [Kotlin coroutines: cancellation and timeouts](https://kotlinlang.org/docs/cancellation-and-timeouts.html)
- [Hilt with Jetpack libraries: injecting WorkManager workers](https://developer.android.com/training/dependency-injection/hilt-jetpack)
- [Custom WorkManager configuration and initialization](https://developer.android.com/develop/background-work/background-tasks/persistent/configuration/custom-configuration)
- [`WorkerWrapper` source: worker creation failures](https://github.com/androidx/androidx/blob/androidx-main/work/work-runtime/src/main/java/androidx/work/impl/WorkerWrapper.kt)
- [Managing work: unique work and conflict policies](https://developer.android.com/develop/background-work/background-tasks/persistent/how-to/manage-work)
- [Optimize for Doze and App Standby](https://developer.android.com/training/monitoring-device-state/doze-standby)
- [WorkManager release notes](https://developer.android.com/jetpack/androidx/releases/work)
- [Long-running workers](https://developer.android.com/develop/background-work/background-tasks/persistent/how-to/long-running)
- [Foreground service timeouts](https://developer.android.com/develop/background-work/services/fgs/timeout)
- [Android 15 behavior changes](https://developer.android.com/about/versions/15/behavior-changes-15)
