# Battery Optimizations: Doze and App Standby

## Overview

A Staff Android Engineer must architect applications under the assumption that the Operating System is actively hostile towards background execution. 

Google's primary goal is to preserve the user's battery life. To achieve this, the Android OS utilizes two aggressive power-saving systems: **Doze Mode** and **App Standby Buckets**. These systems will arbitrarily delay your alarms, drop your network requests, and kill your processes if you do not understand the rules of engagement.

## Why It Matters

Developers test their apps while the phone is plugged into their computer, with the screen on, actively tapping buttons. In this scenario, all alarms fire instantly and network requests are instantaneous.

The moment the user unplugs the phone, turns off the screen, and puts it in their pocket, the OS changes the rules. If you do not architect your app around Doze mode, push notifications will arrive 2 hours late, location tracking will silently fail, and `WorkManager` jobs will back up until the device melts down.

## Historical Context

In the early days of Android (Android 4.x), battery life was notoriously terrible. Any app could declare an `AlarmManager` to wake up the CPU every 30 seconds to check for new messages. If you had 50 apps installed, the CPU would wake up 50 times a minute. The battery would drain from 100% to 0% while the phone was sitting unused on a desk.

- **Android 6.0 (Marshmallow):** Introduced **Doze Mode** (system-wide sleep) and **App Standby** (per-app sleep).
- **Android 9.0 (Pie):** Introduced **App Standby Buckets** (Prioritizing apps based on how often the user opens them).
- **Android 12/13/14:** Introduced aggressive "Phantom Process Killers" and restricted `startForegroundService` to prevent apps from escaping these buckets.

## First Principles

1.  **Doze Mode (System-Wide):** Applies to the *entire device*. If the screen is off, the device is unplugged, and the device is completely stationary, the entire OS goes to sleep.
2.  **App Standby Buckets (Per-App):** Applies to *individual apps*. If a user hasn't opened your specific app in a week, the OS throws your app into a "Rare" bucket and severely limits its background network and execution quotas, even if the user is actively using the phone for other things.
3.  **Maintenance Windows:** During Doze, the OS occasionally wakes up for a brief "Maintenance Window." It lets all apps run their deferred jobs, syncs, and alarms at the exact same time, then immediately goes back to sleep.

## Mental Model

Think of Doze Mode as a **Long-Haul Flight**.
- **Active:** Passengers are boarding, walking around, using the Wi-Fi. (Screen is on).
- **Light Doze:** The seatbelt sign is on, lights are dimmed. You can read, but you can't walk around much. (Screen is off, but in pocket).
- **Deep Doze:** It's 2 AM over the Atlantic. Everyone is asleep. The flight attendants (the OS) refuse to serve food or Wi-Fi.
- **Maintenance Window:** The flight attendants briefly wake everyone up to serve breakfast. Everyone eats at exactly the same time (Batched Execution). Then everyone goes back to sleep until landing.

## Internal Mechanics

### 1. Doze Mode Restrictions
When the device enters Deep Doze:
- Network access is completely suspended.
- The system ignores `PowerManager.WakeLock`.
- Standard `AlarmManager` alarms (including `setExact`) are deferred until the next maintenance window.
- Wi-Fi scans do not run.
- Sync adapters and `JobScheduler` (`WorkManager`) jobs are deferred.

### 2. App Standby Buckets
Android assigns an app to a standby bucket based on usage and other signals. The following ordinary JobScheduler runtime quotas illustrate the current documented limits on Android 16+, not fixed delays or guarantees. Device/app state (such as charging or visible activity) can supersede them; expedited jobs and alarms have separate limits.
1.  **Active:** Recently used; up to 20 minutes of regular jobs per rolling hour (Android 16+; previously unlimited by bucket).
2.  **Working Set:** Often used; up to 10 minutes of regular jobs per rolling four hours.
3.  **Frequent:** Regularly used; up to 10 minutes of regular jobs per rolling 12 hours.
4.  **Rare:** Rarely used; up to 10 minutes of regular jobs per rolling 24 hours and background network access disabled under bucket restrictions.
5. **Restricted:** Typically one regular job session per day of up to 10 minutes; alarms and network access also tightly limited under documented conditions and exemptions.

## Architecture

```mermaid
graph TD
    subgraph "Device State"
        Screen[Screen Off] --> Unplugged[Unplugged]
        Unplugged --> Stationary[Stationary]
        Stationary -->|Timer expires| Doze[Deep Doze Mode]
    end
    
    subgraph "Restrictions"
        Doze -->|Network Drops| NoNet[0 bytes transferred]
        Doze -->|Alarms Deferred| NoWake[WakeLocks Ignored]
        Doze -->|WorkManager Paused| NoJob[Jobs Queued]
    end
    
    subgraph "Maintenance Window"
        Doze -.->|Brief Wakeup| Maint[All Apps Execute Simultaneously]
        Maint -.->|Timer expires| Doze
    end
```

## Production Example

**FCM High Priority Messages (Escaping Doze)**

If you are building a chat application, you cannot wait for a 2-hour maintenance window to deliver a "Hello" message. You must wake the app up using Firebase Cloud Messaging (FCM).

The only way to pierce through Doze Mode is to send an FCM message from your backend with `priority = "high"`.

```json
// FCM Payload from your Backend
{
  "message": {
    "fid": "<registered-fid>",
    "data": {
      "chat_id": "12345"
    },
    "android": {
      "priority": "high"
    }
  }
}
```

This example uses the current registered Firebase Installation ID target. Older app versions can still use legacy registration tokens during migration; see [FCM installation registration](../../mobile-system-design/push-notifications.md#fcm-installation-registration).

When the Android OS receives a High Priority FCM message during Doze:
1. It temporarily grants your app network access.
2. It grants your app a partial wakelock.
3. Firebase describes several seconds for message processing, not a guaranteed 10–30-second window. Render the notification promptly; enqueue appropriate WorkManager work when more processing is required.
4. *Critical Staff Knowledge:* If you send High Priority messages but do *not* display a user-visible Notification, Google will detect this via heuristics and automatically "de-prioritize" your future messages to "Normal" priority, plunging your app back into Doze mode.

## Tradeoffs

**`setExactAndAllowWhileIdle` vs Standard Alarms**

If you are building an Alarm Clock or a Calendar reminder app, you need an alarm to fire at exactly 8:00 AM, even in Deep Doze.

- **Standard (`setExact`):** Will be deferred until 9:30 AM when the maintenance window opens.
- **While Idle (`setExactAndAllowWhileIdle`):** Will pierce Doze mode and wake the device at exactly 8:00 AM. 

**Tradeoff:** Exact alarms consume scarce power and scheduling resources. `SCHEDULE_EXACT_ALARM` was introduced in Android 12. On Android 14, it is denied by default for most newly installed apps targeting Android 13 or higher. Check capability before scheduling and handle denial. Do not confuse this user-granted special access with `USE_EXACT_ALARM`, whose Play eligibility is restricted to qualifying alarm/calendar use cases.

## Failure Modes

- **The Wakelock Leak:**
  ```kotlin
  val wakeLock = powerManager.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "MyApp::MyWakelockTag")
  wakeLock.acquire(10 * 60 * 1000L /* safety timeout, not a work budget */)
  try {
      doWork()
  } finally {
      wakeLock.release()
  }
  ```
  *(Fix: Always use a `finally` block to release wakelocks, or vastly prefer `WorkManager` which handles wakelocks automatically).*
- **Testing in a Vacuum:**
  A developer writes a daily sync job using `WorkManager`. They test it. It works. They ship it. In production, the sync never happens. Why? Because on the developer's phone, the app was in the "Active" bucket. In production, users haven't opened the app in a week, so it's in the "Rare" bucket, and the OS can sharply limit job runtime and background network access.
  *(Fix: Test App Standby Buckets using ADB commands: `adb shell am set-standby-bucket <package> rare`).*

## Staff Engineer Thinking

1.  **Embrace Deferral:** I actively look for code that tries to fight the OS. If a developer uses `AlarmManager` to sync analytics data, I reject the PR. I enforce the rule: "If it's not a chat message or a literal alarm clock, it goes into `WorkManager`."
2.  **Quota Management:** I check if the team understands FCM limits. Avoid using high-priority FCM simply to trigger silent background sync. Since Android 13, the standby bucket no longer sets high-priority FCM quotas. FCM can downgrade high-priority messages when they consistently do not produce user-visible notifications. High priority is for urgent, user-visible alerts; not silent syncing.
3.  **Observability under Doze:** When debugging why a push notification "arrived late," I immediately check the `adb shell dumpsys deviceidle` logs. 99% of the time, the network request wasn't slow; the OS intentionally held the message hostage because the device was Dozing.

## Common Misconceptions

- **"If I use a Foreground Service, Doze Mode does not apply."** A foreground service raises process importance but does not guarantee survival or an unconditional Doze network exemption. Check applicable exemptions and device power restrictions separately.
- **"I can request the `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` permission to bypass all this."** You can, and it will work. However, if you upload an app to the Google Play Store with this permission, and you are not an MDM (Mobile Device Management) app or an automation tool like Tasker, Google will instantly suspend your app for policy violation.

## Probing Questions

1.  What is the core difference in scope between "Doze Mode" and "App Standby Buckets"?
2.  Explain what a "Maintenance Window" is and why it is critical for battery conservation.
3.  If your app is in the "Rare" App Standby Bucket, how does that affect the execution frequency of your `WorkManager` jobs?
4.  Why did Google restrict the use of the `SCHEDULE_EXACT_ALARM` permission in Android 14?
5.  If you send a High-Priority FCM message to wake up a Dozing device, what specific action must your app take to prevent being penalized by the OS?
6.  Explain the danger of a "Stuck Wakelock" and how it affects the user's device.
7.  Why is `WorkManager` the recommended solution for background work considering the existence of Doze Mode?
8.  How can you test how your app behaves in Deep Doze mode using the ADB command line?
9.  If your Foreground Service is running and the user leaves their phone unplugged and stationary on a desk overnight, what will happen to the Service's network access?
10. Describe the architectural tradeoff between using standard FCM "Normal" priority versus "High" priority for a background data sync.

## Answer Key

1. **What is the core difference in scope between "Doze Mode" and "App Standby Buckets"?**
   Doze Mode is a system-wide sleep state when the device is idle, unplugged, and stationary. App Standby Buckets restrict individual apps based on their usage frequency, even if the device is actively in use.
2. **Explain what a "Maintenance Window" is and why it is critical for battery conservation.**
   It's a brief period during Doze Mode where the OS wakes up to allow all deferred jobs, syncs, and alarms from all apps to run simultaneously in a batched manner, maximizing battery efficiency.
3. **If your app is in the "Rare" App Standby Bucket, how does that affect the execution frequency of your `WorkManager` jobs?**
   Under bucket limits, background network access is disabled and ordinary jobs may have only 10 minutes of runtime in a rolling 24-hour period; actual scheduling depends on app/device state and constraints.
4. **Why did Google restrict the use of the `SCHEDULE_EXACT_ALARM` permission in Android 14?**
   Exact alarms are intended for user-facing actions needing precise timing. Android 14 changes default granting for SCHEDULE_EXACT_ALARM on most new installs targeting Android 13+. The separate USE_EXACT_ALARM permission has restricted qualifying use cases. Request only the permission appropriate to the product and handle unavailable exact-alarm capability.
5. **If you send a High-Priority FCM message to wake up a Dozing device, what specific action must your app take to prevent being penalized by the OS?**
   The app must display a user-visible Notification within seconds. Failing to do so causes Google to silently de-prioritize future messages.
6. **Explain the danger of a "Stuck Wakelock" and how it affects the user's device.**
   A Stuck Wakelock forces the CPU to remain active indefinitely, rapidly draining the battery to 0% while the phone is idle, causing Google Play to penalize the app's store ranking.
7. **Why is `WorkManager` the recommended solution for background work considering the existence of Doze Mode?**
   `WorkManager` natively respects Doze Mode and App Standby, automatically pausing, queuing, and resuming jobs during Maintenance Windows without requiring you to write manual battery logic.
8. **How can you test how your app behaves in Deep Doze mode using the ADB command line?**
   By using `adb shell dumpsys deviceidle force-idle` to force the device into Deep Doze, or changing standby buckets with `adb shell am set-standby-bucket`.
9. **If your Foreground Service is running and the user leaves their phone unplugged and stationary on a desk overnight, what will happen to the Service's network access?**
   The foreground service does not guarantee process survival. For non-exempt work, Doze restricts network access and other resources; check the documented exemption and actual device state rather than assuming the notification keeps networking available.
10. **Describe the architectural tradeoff between using standard FCM "Normal" priority versus "High" priority for a background data sync.**
    High priority can wake a sleeping device but should be reserved for urgent, user-visible notifications; FCM can downgrade abusive usage. Normal priority may be deferred during Doze and is appropriate for silent refresh signals.

## Further Reading

- [`workmanager.md`](workmanager.md) — The system designed to play nicely with Doze.
- [`services.md`](services.md) — How Foreground Services interact with battery limits.
- [Android Developers: Optimize for Doze and App Standby](https://developer.android.com/training/monitoring-device-state/doze-standby)

### Official verification references

- [Primary documentation or owning implementation](https://developer.android.com/about/versions/14/changes/schedule-exact-alarms)
- [Primary documentation or owning implementation](https://developer.android.com/guide/components/activities/process-lifecycle)
- [Primary documentation or owning implementation](https://developer.android.com/reference/android/os/PowerManager.WakeLock)
- [Primary documentation or owning implementation](https://developer.android.com/topic/performance/appstandby#restricted-bucket)
- [Primary documentation or owning implementation](https://firebase.google.com/docs/cloud-messaging/android-message-priority#message-processing)
- [Primary documentation or owning implementation](https://kotlinlang.org/docs/exceptions.html#the-finally-block)
- [Power management resource limits](https://developer.android.com/topic/performance/power/power-details)
- [FCM Android message priority](https://firebase.google.com/docs/cloud-messaging/android/message-priority)
