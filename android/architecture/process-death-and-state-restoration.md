# Process Death and State Restoration

## Overview

Process Death (System-Initiated Process Death) is the most defining characteristic of the Android operating system. It is the mechanism by which Android reclaims memory to keep the device functioning smoothly.

When your app is in the background, its process becomes a candidate for reclamation. If the system needs memory (for a heavy 3D game or the camera, for example), it can kill your app's entire Linux process without warning.

When the user navigates back to your app via the Recents menu, they expect to see exactly what they were looking at. **State Restoration** is the work of recreating the UI so that it looks as if the app had been running the whole time.

## Why It Matters

Failure to handle Process Death shows up as lost input and hard-to-reproduce crashes after the user has spent time in another app.

If a user fills out 9 fields of a 10-field checkout form, opens their banking app to check their balance, and then returns to your app, the OS may have killed your app's process. Form state that lived only in memory (for example, in a plain `ViewModel`) is then gone.

If the only copy of the user's auth token was in a Kotlin `object` (Singleton), it is `null` in the new process. Code that assumes it is set, for example with `!!`, crashes; other code may send an unauthenticated request.

## Historical Context

In desktop operating systems (Windows, macOS), there is a swap file. When RAM fills up, idle memory is written to the hard drive (disk swapping). This keeps the app alive, but it is slow and ruins SSD lifespans. 

Mobile devices historically had terrible flash storage and tiny batteries. Disk swapping was impossible. Android's architects decided that instead of swapping, they would kill idle apps. To make this acceptable to users, they invented the `Bundle` and `onSaveInstanceState()`—a way for an app to serialize a few kilobytes of critical state to the OS just before it is sent to the background, so it can be resurrected later.

## First Principles

1.  **Configuration Change != Process Death:** 
    - A Configuration Change (rotating the phone) destroys the Activity, but the *Process* (and all your Singletons/ViewModels) remains perfectly alive in memory. 
    - Process Death destroys *everything*. The JVM is killed. The Singletons are gone. The ViewModels are gone.
2.  **The OS Bundle:** Android gives you a tiny `Bundle` (a key-value map). You have a brief window to shove primitives and strings into it before your app is killed.
3.  **The Illusion:** Your goal is not to keep the app alive. Your goal is to make the user *believe* the app was alive.

## Mental Model

Think of a massive library (Your App's RAM). You are reading 5 different books spread across a table.
- **Backgrounding:** You walk out of the library to get lunch. Before you leave, the Librarian hands you a tiny sticky note (`onSaveInstanceState`). You quickly write down: "Book A, Pg 42. Book B, Pg 10" (The `Bundle`). You leave the library.
- **Process Death:** While you are eating, the library runs out of space. The Librarian throws all your books back on the shelves and clears your table. (Your RAM is gone).
- **State Restoration:** You return from lunch. The table is empty. But you hand the Librarian your sticky note (`savedInstanceState`). The Librarian runs to the shelves, grabs the exact books, opens them to the exact pages, and sets the table up exactly as it was. To you, it feels like nothing happened.

## Internal Mechanics

The process relies heavily on the `ActivityManagerService` (living in the OS core).

### 1. The Save Phase
When the user presses the Home button, the OS calls `onStop()`. Shortly after, it calls `onSaveInstanceState(outState: Bundle)`. 

This `Bundle` is serialized (Parcelled) and handed over IPC (Inter-Process Communication) to the `ActivityManagerService` in the OS. The OS stores this tiny Bundle in its own memory. **Your app is now safe to kill.**

### 2. The Kill Phase
The Low Memory Killer (LMK) sends a `SIGKILL` signal to your app's Linux process. 
- There is no `onDestroy()` call.
- There is no warning.
- The process instantly evaporates.

### 3. The Restore Phase
The user clicks your app icon in the Recents menu. 
1. The OS creates a brand new Linux process for your app (The Zygote forks).
2. The `Application` class is instantiated (this is a "Cold Start").
3. The `Activity` is instantiated.
4. The OS takes the `Bundle` it saved earlier and passes it back to your app via `onCreate(savedInstanceState: Bundle?)`.

### How to Test This

You cannot test this simply by putting your app in the background. You must simulate the LMK.
1. Run your app on an Emulator or Device.
2. Press the Home button (put app in background).
3. In Android Studio Logcat, click the red **"Terminate Application"** button (or use ADB: `adb shell am kill com.your.package`).
4. Re-open the app from the Recents menu.
5. Check what came back. Missing State Restoration can show up as empty fields, a reset screen or a crash.

## Architecture

```mermaid
sequenceDiagram
    participant User
    participant App as Your App (Process 123)
    participant OS as ActivityManagerService
    
    User->>App: Press Home Button
    App->>OS: onSaveInstanceState(Bundle: {id: 42})
    Note over OS: OS holds Bundle in System RAM
    Note over App: App is in Background
    
    OS->>App: Low Memory! SIGKILL (kill -9)
    Note over App: Process 123 is DEAD
    
    User->>OS: Tap App in Recents Menu
    OS->>App: Fork new process (Process 456)
    Note over App: Application onCreate()
    OS->>App: Activity.onCreate(Bundle: {id: 42})
    Note over App: App restores UI from Bundle
```

## Production Example

**SavedStateHandle in ViewModels**

Historically, saving state required overriding `onSaveInstanceState` in the Activity and manually managing keys. Today, Jetpack provides [SavedStateHandle](savedstatehandle.md), which injects the OS Bundle directly into your ViewModel.

**Versions:** Kotlin · `SavedStateHandle.getStateFlow` needs Lifecycle 2.5.0+ · Tested: Kotlin 2.4.21, Lifecycle 2.11.0 (JVM test of the values only; process death itself not simulated)

```kotlin
// The ViewModel survives Configuration Changes, but dies during Process Death.
// Saved SavedStateHandle values survive both, as long as the task survives.
class CheckoutViewModel(
    private val savedStateHandle: SavedStateHandle,
    private val api: PaymentApi
) : ViewModel() {

    // 1. We bind our StateFlow directly to the OS Bundle.
    // After system-initiated process death, this starts with the saved string
    // instead of an empty string.
    val userDraftNotes = savedStateHandle.getStateFlow("draft_notes", "")

    fun updateNotes(notes: String) {
        // 2. Updates memory now; persisted when the Activity next stops.
        savedStateHandle["draft_notes"] = notes
    }
}
```

Saved state is captured when the host Activity stops. A value written while the Activity is already stopped (for example by a background response) is lost on process death unless the Activity starts and stops again first. Saved state is also discarded when the task goes away: the user force-stops the app or removes it from Recents, or the device reboots. Put data that must survive these in durable storage.

## Tradeoffs

**What to Save vs What to Re-fetch**

A saved-state `Bundle` crosses Binder. The currently 1 MB transaction buffer is shared by in-flight transactions in the app process; it is not a system-wide allowance or a safe target size for one Bundle. Large images or JSON payloads can trigger `TransactionTooLargeException`; persist the data and save a small identifier.

**The Tradeoff:**
- **Store in Bundle:** Tiny UI state. Scroll positions, navigation IDs, draft text input, selected filter tabs.
- **Store in Database (Room):** Large business data. Downloaded lists, user profiles.
- **Re-fetch from Network:** Transient or rapidly changing data.

*Rule of Thumb:* Save the IDs required to recreate the screen (e.g., `userId: 42`), not the data itself. When the app restores, read `userId: 42` from the Bundle, show a loading spinner, and query the Database/Network for the full User object.

## Failure Modes

- **The Static Variable Nightmare:**
  ```kotlin
  // DISASTER
  object SessionManager {
      var currentUser: User? = null // Set during LoginActivity
  }
  
  class DashboardActivity : Activity() {
      override fun onCreate(savedInstanceState: Bundle?) {
          // If the app underwent Process Death, currentUser is now NULL.
          // The app instantly crashes.
          textView.text = SessionManager.currentUser!!.name 
      }
  }
  ```
  *(Fix: The `DashboardActivity` must check durable session state after process death, restore a valid session from the app's reviewed token vault when allowed, or route to re-authentication. Do not depend on an in-memory singleton.)*
- **`TransactionTooLargeException`:** Attempting to `parcel` a massive API response into the `SavedStateHandle`. *(Fix: Only save primitive IDs or tiny strings).*

## Staff Engineer Thinking

When reviewing code, a Staff engineer audits for Process Death survival:

1. **Test the actual boundary.** Background the app, kill its background process with `adb shell am kill <package>`, then restore its task from Recents and inspect restored state. “Don't keep activities” tests Activity recreation while the process survives; force-stop changes task/package behavior and is a separate test.
2.  **Are we relying on singletons for transient state?** If a feature relies on data passed between screens via a global `object` variable, it is fundamentally broken. I will demand the data be passed via Jetpack Navigation SafeArgs (which survive Process Death automatically) or written to a database.
3.  **Is the "Cold Start" optimized?** When recovering from Process Death, the user expects to instantly see the screen they were on. If the `Application.onCreate()` is bloated with 30 library initializations, the restoration will take 5 seconds. I will push library initialization to background threads (e.g., using Jetpack App Startup).

## Common Misconceptions

- **"ViewModels protect me from Process Death."** **FALSE.** This is the most dangerous misconception in modern Android. ViewModels ONLY survive Configuration Changes (rotation). If the process dies, the ViewModel disappears along with the rest of the process. You MUST use `SavedStateHandle` to survive Process Death.
- **"I can just save everything to SharedPreferences in `onStop()`."** While you *can* do this, it is disk I/O on the main thread, which can cause Jank. More importantly, transient UI state (like the scroll position of a list or draft text) belongs in memory (the Bundle), not permanently on disk.

## Probing Questions

1.  What is the fundamental difference between an Android Configuration Change and System-Initiated Process Death?
2.  Explain why `TransactionTooLargeException` occurs when trying to save too much data into `onSaveInstanceState`.
3.  How do you simulate Process Death using Android Studio or ADB during development?
4.  Why is it an architectural flaw to store a fetched network response in a `Bundle`? What should you store instead?
5.  What happens to static variables (Kotlin `object` or `companion object`) during Process Death?
6.  Explain how `SavedStateHandle` bridges the gap between the OS `Bundle` and the Jetpack `ViewModel`.
7.  If a user minimizes your app while viewing "Product Details (ID 42)" and the process dies, describe the exact sequence of events required to restore the UI when the user returns.
8.  Why is it critical to handle Process Death gracefully rather than just letting the app crash? (Consider the user experience).
9.  If your `Application` class takes 3 seconds to initialize SDKs in `onCreate()`, how does this negatively impact the State Restoration user experience?
10. Describe a scenario where you would intentionally NOT want to restore the user's state after Process Death. (Hint: Banking apps, security timeouts).

## Answer Key

1. A configuration change recreates UI components while the process and retained ViewModels remain alive. Process death removes the runtime—objects, statics, singletons, and ViewModels—and restoration starts in a new process from saved and durable state.
2. Saved instance state is marshalled through Binder with other state in a shared transaction buffer. Large Bundles can exhaust that buffer and produce `TransactionTooLargeException`, so save IDs and compact inputs rather than graphs or payloads.
3. Background the app, then use Android Studio's process-termination action or `adb shell am kill <package>` so the task remains restorable; reopen it from Recents. `force-stop` changes semantics, and “Don't keep activities” tests Activity recreation rather than process death.
4. A network response is large, can become stale, and is expensive to serialize. Persist/cache it through the data layer and save only the query, record ID, pagination key, or other minimum input needed to reload it.
5. Static and singleton values disappear with the process and return to initializer defaults in the new runtime. Any restored screen that assumes an earlier flow populated them is broken.
6. `SavedStateHandle` exposes the host's saved-state registry to a ViewModel as a key-value and reactive API. The default factory reconstructs it from restored state and navigation arguments when creating the new ViewModel.
7. Restore the navigation entry and product ID `42`, create a new ViewModel with that ID, emit loading state, and reload product data from Room/cache/network. Restore only small UI details, then render the reconstructed result.
8. Android can kill a background process during ordinary multitasking, so treating that as exceptional causes crashes and lost work in normal use. Graceful restoration preserves user trust and continuity.
9. Restoration is a cold process start before the recovered screen can render. Three seconds of synchronous SDK initialization delays first frame; initialize only critical dependencies eagerly and defer the rest.
10. Do not restore a sensitive banking/admin screen after a session timeout, logout, device-lock policy change, or revoked authorization. Route to authentication or a safe landing destination and discard sensitive transient state.

## Further Reading

- [`savedstatehandle.md`](savedstatehandle.md) — The modern API used to interface with the OS Bundle.
- [`viewmodel.md`](viewmodel.md) — Understanding what the ViewModel actually does (and does not) protect you from.
- [Android Developers: Saving UI States](https://developer.android.com/topic/libraries/architecture/saving-states)
- [Android Developers: Saved State module for ViewModel](https://developer.android.com/topic/libraries/architecture/viewmodel/viewmodel-savedstate)

### Official verification references

- [Parcelables and Bundles: transaction buffer limits](https://developer.android.com/guide/components/activities/parcelables-and-bundles)
- [Processes and app lifecycle](https://developer.android.com/guide/components/activities/process-lifecycle)
- [Saved State module for ViewModel: when state is captured](https://developer.android.com/topic/libraries/architecture/viewmodel/viewmodel-savedstate)
- [Saving UI states: what survives each kind of dismissal](https://developer.android.com/topic/libraries/architecture/saving-states)
