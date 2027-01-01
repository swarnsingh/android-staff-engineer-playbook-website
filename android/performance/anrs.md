# Application Not Responding (ANR)

## Overview

An Application Not Responding (ANR) error means the system gave a monitored app operation a deadline and the app missed it. A blocked or overloaded main thread is the usual thing to investigate, but the monitored operation is not always input: [Android lists](https://developer.android.com/topic/performance/vitals/anr) input dispatch, service execution, the `startForeground()` call after `startForegroundService()`, broadcast receivers and `JobService` callbacks. A broadcast that uses `goAsync()`, for example, can time out because `finish()` is never called even though the main thread is idle.

ANR handling depends on the monitored operation, visibility and system policy. It may produce a dialog or background diagnostic; detection does not universally freeze or kill the process.

A Staff Engineer treats an ANR as evidence about a specific deadline rather than only "slow code": common causes include main-thread I/O or computation, lock contention and deadlock, slow binder calls and unfinished component work. ANRs also matter for distribution. User-perceived ANR rate is a [core vital](https://developer.android.com/topic/performance/vitals), and exceeding its bad-behavior thresholds (0.47% of daily active users overall, or 8% on a single device model, when checked in January 2027) can reduce an app's visibility on Google Play.

## Why It Matters

If an app crashes with a `NullPointerException`, the app dies instantly. The user can reopen it. 
An input ANR can coincide with an unresponsive UI; a component ANR can occur without visible UI. Inspect the reason, traces and user-perceived metric instead of assuming identical UI/process handling.

ANRs can be hard to reproduce when development devices are faster than the devices in the field. Storage speed, memory pressure, CPU contention and power saving can all stretch an operation that looks instant on a development phone, so test on representative low-end hardware and read field data by device.

## Historical Context

These are the default deadlines to know today. They depend on the component, app state and Android release, and device makers can differ:
- **Input Dispatching Timeout:** 5 seconds. If the user touches the screen and the Main Thread cannot process the event within 5 seconds, ANR.
- **Broadcast receiver timeout:** Depends on intent priority and Android release. Before Android 14, foreground-priority broadcasts use 10 seconds and background-priority broadcasts 60 seconds. Android 14+ permits 10–20 and 60–120 seconds respectively depending on CPU starvation. `goAsync()` still requires `finish()` within the same timeout.
- **Execute-service timeout:** Default 20 seconds for foreground service execution and 200 seconds for background service execution, including cold startup and the relevant lifecycle callback. This is distinct from the foreground-service promotion timeout and service-type running-duration limits.
- **Foreground-service promotion:** after `startForegroundService()`, the service must call `startForeground()` within 5 seconds.
- **JobService callbacks:** `onStartJob()` and `onStopJob()` must return within a few seconds; see [JobScheduler callback timeouts](#jobscheduler-callback-timeouts).

DataStore is recommended for many small-data use cases because it offers asynchronous, transactional APIs. SharedPreferences is not formally deprecated or universally forbidden; inspect its blocking and lifecycle-write behavior.

## First Principles

1.  **The Main Thread Rule:** The Main Thread (UI Thread) must *only* be used for UI updates and responding to user input.
2.  **Keep I/O off the main thread:** Network calls, database queries and file reads or writes have unpredictable latency.
3.  **The ANR Traces File:** Older Android versions used `/data/anr/traces.txt`; newer releases use `/data/anr/anr_*` files. Access depends on build/device privileges. Use bug reports and Play diagnostics, or `ApplicationExitInfo` on API 30+ when an ANR trace is available, rather than assuming every production app can read `/data/anr`.

## Mental Model

Think of the Main Thread as the **Cashier at a busy Supermarket**.
- The Cashier's only job is to scan items and take money (Process UI Events).
- If the Cashier decides to personally run to the warehouse in the back to fetch a new box of cereal (Disk I/O), the line stops.
- Customers (Touch Events) start piling up. They tap their watches.
- If a monitored operation misses its applicable deadline, the manager reports a responsiveness failure. A dialog or process termination is not inevitable for every ANR.

The Cashier should have radioed a warehouse worker (Background Thread) to get the cereal.

## Internal Mechanics

### How the OS Detects an ANR

```mermaid
sequenceDiagram
    participant User
    participant System as Android system
    participant Main as App main thread
    participant Trace as ANR diagnostics
    User->>System: input or component operation
    System->>Main: dispatch work
    Main->>Main: blocked, overloaded, or deadlocked
    System->>System: responsiveness deadline exceeded
    System->>Trace: capture process and thread evidence
    System-->>User: ANR handling
```

An ANR is observed by the system when a monitored operation exceeds its context-specific responsiveness deadline; the main-thread trace explains the block, while surrounding evidence identifies why it occurred.

For input dispatch, InputReader and InputDispatcher in system_server deliver events through the app window's input channel. InputDispatcher tracks whether dispatched input is acknowledged within the applicable deadline; it does not insert a message directly into the app's MessageQueue.
1.  The user taps the screen. The hardware sends an interrupt to the OS kernel.
2. InputReader interprets kernel input and InputDispatcher selects the target window.
3. Input is delivered through the window's input channel and integrated with the app Looper.
4.  The `InputDispatcher` starts a 5-second timer.
5.  If your Main Thread `Looper` processes the event and replies before the timer hits 0, the timer is cancelled.
6. Main can miss the deadline through a CPU loop, blocking I/O or a contended JVM monitor/Lock. kotlinx.coroutines Mutex suspends a waiter without blocking its thread; a separate dependency can still prevent UI progress.

### JobScheduler callback timeouts

For apps targeting Android 14 (API 34) or higher, taking too long to return from `JobService.onStartJob()` or `onStopJob()` can trigger an explicit ANR; earlier behavior could silently stop the job. These callbacks run on the main thread, so start/cancel the bounded background operation promptly rather than performing synchronous database, network or binder waits there. Check the ANR cluster and callback stack, not just Activity/input traces. See [Android 14 behavior changes](https://developer.android.com/about/versions/14/behavior-changes-14).

### Forensic Traces

If you look at an ANR trace on Google Play Console, you will see something like this:

```text
"main" prio=5 tid=1 Blocked
  | group="main" sCount=1 dsCount=0 flags=1 obj=0x74b38d48 self=0x7ab8c14c00
  | sysTid=10245 nice=-10 cgrp=default sched=0/0 handle=0x7ab9f1b548
  | state=S schedstat=( 12048406 2056094 13 ) utm=1 stm=0 core=2 HZ=100
  | stack=0x7fc95da000-0x7fc95dc000 stackSize=8192MB
  at com.example.app.Database.saveDataSynchronously(Database.java:45)
  - waiting to lock <0x01a8c4f6> (a java.lang.Object) held by thread 12
  at com.example.app.MainActivity.onSaveClick(MainActivity.java:102)
```

This trace tells you the exact story:
1. Thread State is `Blocked`.
2. The Main thread called `onSaveClick`, which called `saveDataSynchronously`.
3. It is waiting to acquire a lock (`0x01a8c4f6`).
4. That lock is currently held by Thread 12. 
*(To fix this, you must look down the trace file, find Thread 12, and figure out why it hasn't released the lock).*

## Production Example

**The Hidden `SharedPreferences.apply()` ANR**

`SharedPreferences.apply()` looks asynchronous, but pending writes can still block the main thread. The [API documentation](https://developer.android.com/reference/android/content/SharedPreferences.Editor#apply()) calls this a common source of ANRs. [DataStore](https://developer.android.com/topic/libraries/architecture/datastore) is the asynchronous, transactional alternative.

```kotlin
// In the ViewModel or Activity
fun saveDraft() {
    // apply() is asynchronous, right? WRONG.
    sharedPreferences.edit().putString("draft", largeText).apply() 
}
```

**The Trap:**
`apply()` updates the in-memory preferences immediately and starts an asynchronous disk write.
The framework waits for in-flight writes to finish when Activities or Services change state. In AOSP's `ActivityThread`, that wait is `QueuedWork.waitToFinish()`, called for example while an Activity is stopping and after service start and stop handling.
The wait is on the main thread, so a large or slow pending write can delay the lifecycle transition long enough to contribute to an ANR.

*(Fix: Migrate to `DataStore`, or use `commit()` on a strictly defined `Dispatchers.IO` coroutine).*

## Tradeoffs

**Third-Party SDKs vs Stability**

A massive source of ANRs comes from code you didn't write. Ad Networks, Analytics trackers, and crash reporters often execute synchronous initialization logic on the Main Thread during `Application.onCreate()`.

- **Tradeoff:** Do you initialize the Ads SDK on the Main Thread to ensure ads are ready immediately (revenue), or do you initialize it on a background thread (stability)?
- **SDK policy:** Inspect required initialization and threading contracts, trace the blocked dependency, and defer optional work where supported. Escalate an SDK that violates responsiveness budgets; commercial impact requires product evidence.

## Failure Modes

- **The Coroutine Main Dispatcher Trap:**
  ```kotlin
  viewModelScope.launch(Dispatchers.Main) {
      // This runs on the Main Thread!
      val bitmap = BitmapFactory.decodeFile(largeFile) // Disk I/O!
      imageView.setImageBitmap(bitmap)
  }
  ```
  *(Fix: Coroutines do not magically make code safe. You must explicitly shift context to `Dispatchers.IO` before performing the decode).*
- **Deadlock with Synchronized:**
  Thread A (Main) holds Lock 1 and waits for Lock 2.
  Thread B (Background) holds Lock 2 and waits for Lock 1.
  Both threads wait indefinitely. Main can miss a monitored operation's responsiveness deadline; ANR detection is not instantaneous.
  *(Fix: Avoid nested locks. Always acquire locks in the exact same mathematical order across all threads).*
- **Main Thread Initialization (`Application.onCreate`):**
  If you do 3 seconds of heavy setup in your `Application` class, the app will take 3 seconds to show the first frame. If the user starts tapping the blank screen out of frustration, the 5-second timer starts.

## Staff Engineer Thinking

When attacking an ANR spike in production, a Staff engineer does not guess.

1.  **Google Play Console / Crashlytics:** I look at the aggregated ANR traces. Are they concentrated on specific Android versions (e.g., Android 8)? Are they concentrated on low-RAM devices?
2.  **Thread State Analysis:** I read the trace. Is the Main Thread `Runnable` (doing a massive mathematical loop)? Is it `Sleeping` (`Thread.sleep()`)? Or is it `Blocked` (waiting on a lock)? The state dictates the fix.
3. **StrictMode:** Configure detectDiskReads/detectDiskWrites/detectNetwork and choose penaltyLog or penaltyDeath deliberately in debug. Detection and penalties are policy-specific; this is not a measured 90% ANR detector.

### Release-gating ANRs

ANRs deserve different handling from crashes because many ANR signals arrive late through Play Vitals. Use both fast in-house telemetry and slower Play data.

| Signal | Decision |
|---|---|
| User-perceived ANR spike in current rollout | Halt rollout immediately |
| Background ANR increase only | Hold rollout if trend persists; investigate receiver/service work |
| ANRs isolated to low-RAM devices | Gate feature by device tier or reduce startup/background work |
| Main thread blocked in third-party SDK init | Disable/defer SDK; escalate vendor removal if repeated |
| Trace points to app lock contention | Treat as architectural bug; add regression test or StrictMode policy |

Do not page every ANR threshold crossing. Page when the app is currently unusable for a meaningful cohort and the on-call engineer can mitigate by halting rollout, flipping a flag, or disabling a backend-driven entry point.

## Common Misconceptions

- **"If my app is in the background, it cannot ANR."** False. A broadcast or service can exceed its applicable timeout without visible UI. Broadcast priority flags and OS version determine the broadcast deadline; `goAsync()` does not remove it.
- **"I can increase the timeout from my app."** Apps do not have a supported setting to extend the system input-dispatch ANR deadline. This mechanism belongs to Android framework/system services, not an application-controlled timer; do not describe ActivityManager as the kernel.

## Probing Questions

1.  What is the fundamental difference in user experience and OS handling between a standard Crash (Exception) and an Application Not Responding (ANR) error?
2.  Explain the role of the Android OS `InputDispatcher` and the 5-second timer in triggering an ANR.
3.  Why does `SharedPreferences.apply()`, which claims to be asynchronous, frequently cause ANRs during Activity lifecycle transitions?
4.  If an ANR trace shows the Main Thread in a `Blocked` state waiting on a lock, what are your next steps to debug the issue?
5.  How does Android's `StrictMode` API help teams prevent ANRs before they reach production?
6.  Describe a scenario where a `BroadcastReceiver` running in an application with no visible UI can still trigger an ANR.
7.  Why is initializing complex Third-Party SDKs inside `Application.onCreate()` a massive risk for generating ANRs?
8.  Explain how a classic "Deadlock" between the Main Thread and an IO Thread will trigger an ANR.
9.  If you decode a massive 4K JPEG image from the local disk inside a `viewModelScope.launch { }` block without changing the dispatcher, what happens to the Main Thread?
10. Describe the business impact (Google Play Vitals) of having a high ANR rate, even if those ANRs occur silently in the background.

## Answer Key

1. **What is the fundamental difference in user experience and OS handling between a standard Crash (Exception) and an Application Not Responding (ANR) error?**
   An uncaught exception normally terminates the process. An ANR reports a monitored responsiveness failure; UI impact, dialog display and process handling depend on the operation and system policy.
2. **Explain the role of the Android OS `InputDispatcher` and the 5-second timer in triggering an ANR.**
   InputReader/InputDispatcher in system_server deliver events to the target window over an input channel and track acknowledgement. The default input-dispatch deadline is commonly five seconds; inspect the actual reason and system configuration.
3. **Why does `SharedPreferences.apply()`, which claims to be asynchronous, frequently cause ANRs during Activity lifecycle transitions?**
   `apply()` updates memory and writes to disk asynchronously, but the framework waits for in-flight writes during Activity and Service state changes. A slow or large write therefore blocks the main thread in a lifecycle transition and can contribute to an ANR.
4. **If an ANR trace shows the Main Thread in a `Blocked` state waiting on a lock, what are your next steps to debug the issue?**
   Find the lock's memory address in the trace, identify which background thread currently holds it, and investigate why that background thread hasn't released the lock (e.g., deadlock or massive I/O).
5. **How does Android's `StrictMode` API help teams prevent ANRs before they reach production?**
   StrictMode detects configured violations and applies the selected penalties. penaltyLog logs; penaltyDeath terminates for configured violations. It does not detect all ANRs.
6. **Describe a scenario where a `BroadcastReceiver` running in an application with no visible UI can still trigger an ANR.**
   An app without visible UI can exceed a broadcast-processing deadline. Use intent priority and OS version to determine the timeout; asynchronous work obtained with goAsync must still call finish in time. UI visibility alone does not select a ten-second deadline.
7. **Why is initializing complex Third-Party SDKs inside `Application.onCreate()` a massive risk for generating ANRs?**
   `Application.onCreate()` runs synchronously on the Main Thread before any UI appears. Heavy third-party SDKs doing disk/network I/O here can easily freeze the app long enough to trigger an ANR.
8. **Explain how a classic "Deadlock" between the Main Thread and an IO Thread will trigger an ANR.**
   The cycle prevents both threads from progressing. If Main cannot satisfy a monitored operation before its applicable deadline, Android reports an ANR; inspect the actual reason rather than a universal five-second timer.
9. **If you decode a massive 4K JPEG image from the local disk inside a `viewModelScope.launch { }` block without changing the dispatcher, what happens to the Main Thread?**
   The scope alone does not move blocking reads or CPU decode off Main. It can stall frames and may cause an ANR when a monitored deadline is exceeded. Use an owned main-safe I/O/compute boundary.
10. **Describe the business impact (Google Play Vitals) of having a high ANR rate, even if those ANRs occur silently in the background.**
    Distinguish user-perceived ANR rate from overall/background diagnostics. Play's published bad-behavior thresholds and cohort rules apply to specific metrics and can change; use the current Vitals definition rather than applying one number to every ANR.

## Further Reading

- [`jank.md`](jank.md) — Frame deadlines versus context-specific responsiveness deadlines.
- [`threads-and-looper.md`](../concurrency/threads-and-looper.md) — App Looper integration and blocking work.
- [`datastore.md`](../data-and-di/datastore.md) — Asynchronous small-data storage and its tradeoffs.

### Official verification references

- [`SharedPreferences.Editor.apply()`: pending writes and lifecycle transitions](https://developer.android.com/reference/android/content/SharedPreferences.Editor#apply())
- [AOSP `ActivityThread`: where pending writes are awaited](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/java/android/app/ActivityThread.java)
- [`StrictMode.ThreadPolicy.Builder`](https://developer.android.com/reference/android/os/StrictMode.ThreadPolicy.Builder)
- [Diagnose and fix ANRs](https://developer.android.com/topic/performance/anrs/diagnose-and-fix-anrs)
- [`kotlinx.coroutines` `Mutex.lock`](https://kotlinlang.org/api/kotlinx.coroutines/kotlinx-coroutines-core/kotlinx.coroutines.sync/-mutex/lock.html)
- [AOSP input architecture](https://source.android.com/docs/core/interaction/input)
- [Play Console: Android vitals](https://support.google.com/googleplay/android-developer/answer/9844486)
- [ANR triggers, diagnosis and trace collection](https://developer.android.com/topic/performance/vitals/anr)
- [Android vitals: core vitals and bad-behavior thresholds](https://developer.android.com/topic/performance/vitals)
