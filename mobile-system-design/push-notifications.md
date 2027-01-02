# Push Notifications (FCM Client-Side)

> A 45-60 minute mobile system-design walkthrough for the Android *client* side of push: FCM installation registration lifecycle, data vs notification messages, MessagingStyle, channels, deep linking, and OEM kill resilience. The server-side delivery fan-out is covered in Phase 3 (`notification-system.md`).

---

## 1. Gathering Requirements (~5 min)

> **Interviewer:** "Design how the app receives and displays push notifications."
> **Candidate:** "The client-side problems are: installation registration with backend, data vs notification choice, lifecycle (foreground vs background vs killed), MessagingStyle, deep links, and the OEM-kill problem. I'll deep-dive the receive pipeline."

### Functional Requirements
- **Register a Firebase Installation ID (FID)** with the backend on registration or when the ID changes.
- **Receive data messages** when the app is foreground, background, killed.
- **Display rich notifications** (`MessagingStyle`, large image, actions).
- **Tap to deep-link** to the right screen with the right state.
- **Channels + groups** so users can mute categories.

### Non-Functional Requirements
- **Best-effort delivery when backgrounded or swiped away**: no app process needs to be running; reconcile with the server on the next open.
- **Battery**: no polling, no background socket for the sake of notifications.
- **Privacy**: notification content respects lock-screen visibility settings.
- **OEM resilience**: best-effort delivery on aggressive vendors (Xiaomi, OPPO, Vivo).
- **Compliance**: notification permission flow (Android 13+).

### Out of Scope
- Server-side delivery infrastructure (see `notification-system.md`)
- Web push / desktop
- iOS APNs (separate stack entirely)
- In-app messages (Braze-style overlays)
- Notification analytics dashboards

---

## 2. Clarifying Questions (~3 min)

| Question | Why it matters |
|---|---|
| FCM only or also vendor pushes (HMS for Huawei)? | Messaging target model, sender abstraction |
| Notification content sensitivity? | Lock-screen visibility per channel |
| Are notifications also visible in an in-app inbox? | Need a Room mirror |
| Localization done server-side or client-side? | Payload size, dynamic strings |
| Need direct reply (chat)? | `RemoteInput` integration |
| Android API floor (esp. 13+ for `POST_NOTIFICATIONS`)? | Permission rationale UX |
| OEM markets of concern? | Vendor-specific guides to whitelist |

> **Candidate:** "FCM only for now; client-side localization; in-app inbox mirror; Android 9-14; direct reply for chat; emerging markets including India + LatAm."

---

## 3. High-Level Diagram (~10 min)

```mermaid
flowchart TD
    Server["Application server"] --> FCM["Firebase Cloud Messaging"]
    FCM --> Device["Android device"] --> Service["FirebaseMessagingService"]
    Service --> State{"Current app/message policy?"}
    State -->|"foreground"| Banner["Update app state or show in-app UI"]
    State -->|"durable work needed"| Worker["Enqueue WorkManager"]
    State -->|"user-visible notification"| Notify["NotificationManagerCompat"]
    Worker --> Store["Refresh canonical local data"]
    Notify --> Tap["User taps notification"] --> Link["Validated deep-link route"]
```

FCM is a delivery hint, not the source of truth: route foreground behavior explicitly, hand durable work to WorkManager, and make notification taps enter through the same validated link path as any external URL.

**Components:**
- **`FcmRegistrationRegistrar`** — records current FCM-registered FID in the backend and associates it with the current signed-in account.
- **`AppFcmMessagingService`** — extends `FirebaseMessagingService`; receives data messages.
- **`PushDispatcher`** — decides foreground vs background; chooses worker or direct notify.
- **`NotificationFactory`** — builds `Notification` with style, actions, deep-link `PendingIntent`.
- **`InboxRepository`** — mirrors notifications to Room for in-app inbox.

---

## 4. API Contract

### FCM installation registration

```http
POST /v1/devices
Authorization: Bearer …
{ "targetType": "fid", "target": "<registered-fid>", "platform": "android", "appVersion": "4.12.1",
  "locale": "en-IN", "tz": "Asia/Kolkata" }

200 OK
{ "deviceId": "d_42" }
```

As of December 2026, FCM recommends registered Firebase Installation IDs rather than separate registration tokens. Use `firebase-messaging` 25.1.0 or later (25.1.2+ recommended by Firebase) and enable `firebase_messaging_installation_id_enabled` in the Android manifest; with auto-initialization enabled registration happens automatically. When manual registration is needed, call `FirebaseMessaging.getInstance().register()`; it initiates registration, not a synchronous FID fetch. `FirebaseMessagingService.onRegistered(fid)` supplies the registered ID. Persist/reconcile the association at sign-in and refresh it idempotently on registration callbacks. One installation registers with one Firebase project; additional sender projects use project IAM authorization.

During fleet migration, keep a target-type field and accept both deprecated tokens from older clients and FIDs from updated clients. The documented compatibility path accepts FIDs in the legacy `token` field temporarily, but new send code should use `fid` for FIDs and `token` for legacy tokens. Migrate registration and sending together, monitor both cohorts, then retire token paths.

Once an app instance registers its FID with FCM, sends to that instance's previous legacy tokens fail with `UNREGISTERED` (HTTP `404`). When the instance reports its registered FID, delete any legacy tokens you can associate with that instance. Remove other invalid targets when sends return `UNREGISTERED`.

### Data message (server → FCM HTTP v1 → app)

```json
POST https://fcm.googleapis.com/v1/projects/<project-id>/messages:send
{
  "message": {
    "fid": "<registered-fid>",
    "android": { "priority": "high" },
    "data": {
      "type": "chat.message",
      "recipientId": "u_42",
      "convId": "c_42",
      "serverId": "m_991",
      "sender": "Sam",
      "previewBody": "yo",
      "deepLink": "myapp://chat/c_42?message=m_991"
    }
  }
}
```

> **We send `data` messages, not `notification` messages.** The client decides whether and how to show a notification (mute settings, in-app banner, etc.).

For account-scoped pushes, the backend sets `recipientId` to the intended account. The service drops a missing or mismatched recipient before dispatching, including while signed out. See the sign-out flow in [Chat Messaging: Local Storage](chat-messaging.md#6-local-storage-room-as-single-source-of-truth) for account cleanup.

### Categories → channels

| Category | Channel ID | Default importance |
|---|---|---|
| Chat — DM | `chat_dm` | HIGH (sound + heads-up) |
| Chat — group | `chat_group` | DEFAULT |
| Promotion | `promo` | LOW (silent) |
| Account / security | `account_security` | HIGH (users can still lower or block it; also show critical events in-app and by email) |
| Order update | `order_update` | DEFAULT |

---

## 5. Mobile App Architecture

### Module structure

```
:app                         ← registers FCM service in manifest
:core:notifications          ← service, dispatcher, factory, channels
:core:network                ← device registration API
:core:work                   ← workers for decrypt/fetch flows
:feature:inbox               ← in-app notification list
:data:notifications          ← Room mirror
```

### Layered diagram

```mermaid
flowchart TD
    FCM["FCM message"] --> Service["AppFcmMessagingService"]
    Service --> Recipient{"Recipient matches active account?"}
    Recipient -->|yes| Dispatcher["PushDispatcher"]
    Recipient -->|no| Drop["Drop message"]
    Dispatcher --> Policy{"Delivery policy"}
    Policy -->|"foreground presentation"| InApp["In-app UI event"]
    Policy -->|"refresh required"| Work["WorkManager request"]
    Policy -->|"notify now"| Factory["NotificationFactory"] --> Manager["NotificationManagerCompat"]
    Work --> Repo["Inbox repository / Room"]
    InApp --> Repo
```

The service checks the recipient before forwarding the message. The dispatcher converts the payload into an application policy decision. Repositories hold durable state, while presentation paths remain replaceable and testable.

Validated against: [Receive messages in an Android app](https://firebase.google.com/docs/cloud-messaging/android/receive) and [WorkManager](https://developer.android.com/topic/libraries/architecture/workmanager).

### Key class signatures

```kotlin
@AndroidEntryPoint
class AppFcmMessagingService : FirebaseMessagingService() {
    @Inject lateinit var dispatcher: PushDispatcher
    @Inject lateinit var accountSession: AccountSession

    override fun onMessageReceived(message: RemoteMessage) {
        val session = accountSession.current() ?: return
        if (message.data["recipientId"] != session.accountId) return
        accountSession.dispatchIfCurrent(session) {
            dispatcher.handle(session, message.data)
        }
    }

    override fun onRegistered(installationId: String) {
        FcmRegistrationRegistrar.uploadAsync(installationId)
    }
}

interface PushDispatcher {
    fun handle(session: SignedInSession, data: Map<String, String>)
}
```

---

## 6. Local Storage (Inbox mirror)

```kotlin
@Entity(tableName = "inbox_items")
data class InboxItem(
    @PrimaryKey val id: String,        // server message id
    val type: String, val title: String, val body: String,
    val deepLink: String?, val imageUrl: String?,
    val receivedAt: Long, val readAt: Long?,
    val payloadJson: String
)
```

The inbox is for an in-app "Notifications" screen. The OS notification shade is the OS's view; the inbox is *our* view, and they're synced via this Room mirror.

---

## 7. Deep Dive: Receive Pipeline (~15 min)

> *I'd pick this as the deep dive because it covers: data-vs-notification choice, foreground vs background routing, lifecycle constraints on `FirebaseMessagingService`, WorkManager handoff for non-trivial work, MessagingStyle assembly, and deep-link integrity.*

### `FirebaseMessagingService` lifecycle

- Called on a background thread.
- Has ~10 seconds before Android can kill it.
- Cannot do long work (decrypt + network fetch + image download in 10s on a cold start? Risky).
- **Pattern:** offload to `WorkManager` immediately; service returns fast.

The application's `AccountSession` exposes no active session once sign-out begins. Its `dispatchIfCurrent` guard serializes the short dispatch operation with account transitions and discards it if the captured `SignedInSession` has ended.

### Dispatcher

```kotlin
class DefaultPushDispatcher @Inject constructor(
    private val workManager: WorkManager,
    private val notifier: SimpleNotifier,
    private val foreground: ForegroundObserver,
) : PushDispatcher {

    override fun handle(session: SignedInSession, data: Map<String, String>) {
        val type = data["type"] ?: return
        val needsWork = type in setOf("chat.message", "order.update")    // needs fetch/decrypt
        if (foreground.isAppInForeground() && type == "chat.message") {
            inAppBus.publish(session, data) // consumer checks the session again before display
            return
        }
        if (needsWork) {
            workManager.enqueue(
                OneTimeWorkRequestBuilder<DecryptAndNotifyWorker>()
                    .setInputData(workDataOf("data" to data.toJson()))
                    .setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
                    .build()
            )
        } else {
            notifier.notifySimple(data)
        }
    }
}
```

### Worker (heavy lifting)

Recheck the recipient in deferred work. Capture the active session before fetching or decrypting, and use that session's credentials and storage. The application's `runIfCurrent` operation checks that the captured session is still current, including its sign-in instance, and serializes the local writes and notification with account transitions. Keep remote I/O outside that operation.

```kotlin
@HiltWorker
class DecryptAndNotifyWorker @AssistedInject constructor(
    @Assisted ctx: Context, @Assisted params: WorkerParameters,
    private val chatRepo: ChatRepository,
    private val factory: NotificationFactory,
    private val inboxRepo: InboxRepository,
    private val accountSession: AccountSession,
) : CoroutineWorker(ctx, params) {

    // Required for setExpedited() below Android 12, where expedited work runs as a foreground service.
    override suspend fun getForegroundInfo(): ForegroundInfo =
        ForegroundInfo(SYNC_NOTIF_ID, factory.buildSyncing())

    override suspend fun doWork(): Result {
        val data = inputData.getString("data")?.fromJson<Map<String, String>>()
            ?: return Result.failure()
        val session = accountSession.current() ?: return Result.success()
        if (data["recipientId"] != session.accountId) return Result.success()
        val decrypted = chatRepo.decryptIncoming(session, data)
        accountSession.runIfCurrent(session) {
            chatRepo.persist(session, decrypted)  // Room write → UI updates if foreground
            inboxRepo.insert(session, decrypted.toInbox())
            val notification = factory.buildChat(decrypted)
            NotificationManagerCompat.from(applicationContext)
                .notify(decrypted.notificationTag(), CHAT_NOTIF_ID, notification)
        }
        return Result.success()
    }
}
```

### MessagingStyle for chat

```kotlin
fun NotificationFactory.buildChat(msg: ChatMessage): Notification {
    val me = Person.Builder().setName(applicationContext.getString(R.string.you)).build()
    val sender = Person.Builder().setName(msg.senderName).setKey(msg.senderId).build()
    // The constructor takes the device owner (shown on inline replies); each message names its sender.
    val style = NotificationCompat.MessagingStyle(me)
        .addMessage(msg.text, msg.timestamp, sender)

    val replyIntent = ReplyReceiver.intentFor(applicationContext, msg.convId)
    val reply = NotificationCompat.Action.Builder(
        R.drawable.ic_send, "Reply",
        PendingIntent.getBroadcast(applicationContext, msg.convId.hashCode(), replyIntent,
            PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    )
        .addRemoteInput(RemoteInput.Builder(KEY_REPLY).setLabel("Message").build())
        .setAllowGeneratedReplies(true)
        .setSemanticAction(NotificationCompat.Action.SEMANTIC_ACTION_REPLY)
        .setShowsUserInterface(false)
        .build()

    return NotificationCompat.Builder(applicationContext, Channels.CHAT_DM)
        .setSmallIcon(R.drawable.ic_chat)
        .setStyle(style)
        .setContentIntent(deepLinkPendingIntent(msg))
        .addAction(reply)
        .setAutoCancel(true)
        .build()
}
```

### Deep-link `PendingIntent`

```kotlin
fun deepLinkPendingIntent(msg: ChatMessage): PendingIntent {
    val intent = Intent(Intent.ACTION_VIEW, Uri.parse(msg.deepLink)).apply {
        setPackage(applicationContext.packageName)   // custom schemes can be claimed by other apps
        flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
    }
    return PendingIntent.getActivity(
        applicationContext, msg.id.hashCode(),
        intent,
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
    )
}
```

> For apps targeting Android 12+, specify either `FLAG_IMMUTABLE` or `FLAG_MUTABLE` on each `PendingIntent`. Use immutable for this navigation intent; the direct-reply action above needs mutable so the system can attach the reply. Make mutable intents explicit to the intended component, and keep every notification intent explicit or scoped to your package, mutable or not ([PendingIntent risks](https://developer.android.com/privacy-and-security/risks/pending-intent)).

See [Android's pending-intent mutability guidance](https://developer.android.com/guide/components/intents-filters#DeclareMutabilityPendingIntent).

### Channel registration (one-time, idempotent)

```kotlin
class NotificationChannels @Inject constructor(@ApplicationContext ctx: Context) {
    init {
        val mgr = ctx.getSystemService(NotificationManager::class.java)
        listOf(
            channel(CHAT_DM, "Direct messages", IMPORTANCE_HIGH),
            channel(CHAT_GROUP, "Group messages", IMPORTANCE_DEFAULT),
            channel(ACCOUNT_SECURITY, "Account and security", IMPORTANCE_HIGH),
            channel(ORDER_UPDATE, "Order updates", IMPORTANCE_DEFAULT),
            channel(PROMO, "Promotions", IMPORTANCE_LOW),
        ).forEach(mgr::createNotificationChannel)
    }
}
```

### Permission flow (Android 13+)

```kotlin
// Compose: rememberLauncherForActivityResult, not registerForActivityResult
val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
    analytics.log("notif_permission_${if (granted) "granted" else "denied"}")
}

// Called from a meaningful user action (e.g., subscribing to a chat), after any rationale UI.
fun requestNotificationPermission() {
    if (Build.VERSION.SDK_INT >= 33 &&
        ContextCompat.checkSelfPermission(ctx, POST_NOTIFICATIONS) != PERMISSION_GRANTED) {
        launcher.launch(POST_NOTIFICATIONS)
    }
}
```

### Failure modes

| What breaks | Behavior |
|---|---|
| App killed by OEM | FCM still delivers (mostly); WorkManager picks up |
| Installation registered / ID changes | `onRegistered` reconciles the server association |
| Notification disabled by user | App still receives data; in-app inbox stays in sync |
| User taps notification while app is killed | Cold-start with deep-link Intent; nav graph resolves |
| Direct reply over flaky network | `Reply` worker queues; outbox covers send |
| Notification arrives but image download fails | Notification shown without large image; retry on next fetch |

---

## 8. Trade-offs

### Data vs notification message

| Type | When server controls display | When client controls display | Verdict |
|---|---|---|---|
| `notification` | Yes (auto-shown when backgrounded) | No (no `onMessageReceived` when backgrounded) | Skip for any rich logic |
| **`data`** | No | Yes (reaches `onMessageReceived` when delivered; high priority can be deprioritized if it rarely leads to a visible notification) | Pick — total control |

### Service work pattern

| Option | Verdict |
|---|---|
| All work in `onMessageReceived` | Risky — 10s limit |
| **Handoff to `WorkManager`** | Pick — survives, can be expedited |
| Foreground service for heavy decrypt | Overkill; risks `ForegroundServiceStartNotAllowedException` |

### Backend transport

| Choice | Pick | Reason |
|---|---|---|
| **FCM HTTP v1** | Yes | Modern, scoped tokens |
| Legacy FCM | No | Shut down (from July 2024) |
| Self-hosted MQTT | Skip | Loses background delivery |
| HMS (Huawei) | Add if you ship to Huawei devices |

### Channel granularity

| Strategy | Verdict |
|---|---|
| **One channel per user-meaningful category** | Pick — clean settings UI |
| One channel total | User can't mute categories |
| One channel per conversation | OS limit + user overload |

### Notification UX

| Element | Pick |
|---|---|
| Style for chat | `MessagingStyle` |
| Style for media | `BigPictureStyle` |
| Style for text | `BigTextStyle` |
| Action button | `Reply` (RemoteInput), `Snooze`, `Mark Read` |

---

## 9. Major Concerns

- **OEM kill.** Aggressive battery savers on Xiaomi/OPPO/Vivo kill the app and may not wake on FCM. Document; provide in-app "trust this app" guide; consider HMS push on Huawei.
- **Installation registration changes.** Reconcile `onRegistered` callbacks and track multiple installation targets per user (one per app installation, not a permanent device identifier). Reject stale account bindings and remove invalid targets.
- **Privacy.** `setVisibility(VISIBILITY_PRIVATE)` for sensitive content; provide a per-channel visibility override.
- **Permission UX.** Don't request on first launch. Request when user has done something meaningful (subscribed, opted into chat).
- **Channels are forever.** Once created, the user controls them. Don't proliferate channels you can't justify.
- **Deep link integrity.** Validate the deep link target before nav. Don't trust the FCM payload blindly (server signed payloads if security matters).
- **Battery.** No background polling, no socket. FCM is the entire transport.
- **Inbox sync.** Notification dismissals don't sync to the inbox; users may see dupes. Provide explicit "mark read" actions.

---

## 10. Follow-up Questions

> **Q: User signs out — what happens to the FCM installation registration?**
> Mark the session as signing out, then request removal of its server-side account-to-installation binding. If removal fails, such as when offline, persist and retry it independently of the next account's credentials. Scope the removal to the original binding so a late retry cannot remove a newer one. When a new account registers the same FID with the backend, atomically replace the old binding. The recipient check covers pushes already in flight or sent before the backend reconciles the binding.
>
> If all pushes must stop, call `FirebaseMessaging.unregister()`. The FID is retained and auto-initialization re-registers it at the next launch unless disabled. Register again when push reception should resume.

> **Q: Notification delivered while app is foreground — do we show a heads-up?**
> No. Suppress system notification, render in-app banner instead. Avoids redundant noise.

> **Q: What if the user enables battery optimisation for our app?**
> FCM high-priority data messages bypass Doze (with quota). Document the limitation. Build a settings nudge for users in critical flows.

> **Q: How does this interact with Android Auto / wearables?**
> Android Auto reads `MessagingStyle` notifications that carry a reply action (`SEMANTIC_ACTION_REPLY`, `setShowsUserInterface(false)`, one `RemoteInput`) and a mark-as-read action (`SEMANTIC_ACTION_MARK_AS_READ`), declared with `<uses name="notification" />` in `automotive_app_desc.xml`. `NotificationCompat.WearableExtender` for Wear. Reuse the same channel. Reply actions surface as voice on Wear.

> **Q: How do you test push end-to-end?**
> Send an HTTP v1 test message with the current account's `recipientId` to a registered test FID (legacy-token cohorts still use the token path). In an integration test, pass the message through the service and assert that the matching recipient receives a notification. Repeat with a missing recipient, while signed out, and after switching accounts. Assert that none of those messages reach dispatch or post a notification.

> **Q: User uninstalls — what about the messaging target?**
> FCM eventually returns `UNREGISTERED` to the server, which then prunes the row. We don't get a callback.

---

## 11. Out of Scope (defended)

- **Server delivery fan-out** — see `notification-system.md`.
- **iOS / web push** — different transports.
- **In-app messages** — Braze/Iterable-style overlays, separate SDK pattern.
- **Notification analytics dashboards** — observability concern.
- **HMS / vendor pushes** — slot-in via a `PushTransport` interface; not architectural.

---

## 12. Further Reading

- [FCM migration from tokens to FIDs](https://firebase.google.com/docs/cloud-messaging/migrate/tokens-to-fids) — client opt-in, registration callbacks, dual-target transition and server sends.

- [Android Developers — Notifications overview](https://developer.android.com/develop/ui/views/notifications) — official guide.
- [Firebase Cloud Messaging — Android setup](https://firebase.google.com/docs/cloud-messaging/android/client) — service registration and FID lifecycle.
- [Android Developers — MessagingStyle + RemoteInput](https://developer.android.com/develop/ui/views/notifications/build-notification) — direct reply patterns.
- [Don't kill my app](https://dontkillmyapp.com/) — OEM behavior catalog.
- [Android Developers — POST_NOTIFICATIONS permission](https://developer.android.com/develop/ui/views/notifications/notification-permission) — Android 13+ runtime permission.

---

> **Closing in the interview:** "Receive pipeline was my deep dive because the service-lifecycle constraint and the WorkManager handoff are where novice implementations fail. Happy to dig into the inbox/notification reconciliation, OEM workarounds, or direct-reply send flow next."
