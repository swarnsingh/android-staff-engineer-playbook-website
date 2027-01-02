# File Downloader Library

> A 45-60 minute mobile system-design walkthrough for a robust file-downloader library. Think podcasts, offline video, attachments: chunked, resumable, parallel, lifecycle-aware.

---

## 1. Gathering Requirements (~5 min)

> **Interviewer:** "Design a file-downloader library."
> **Candidate:** "The classic problems are resumability across flaky networks, parallel chunks for speed, and surviving process death. I'll deep-dive the chunked download + resume path."

### Functional Requirements
- **Queue arbitrary downloads** identified by URL + destination.
- **Resumable** after pause / network loss / process death, when the server offers `Range` and a strong `ETag`.
- **Progress updates** to the UI.
- **Concurrency control** — N parallel downloads, M parallel chunks per download.
- **Priority levels** (foreground user-initiated vs background prefetch).

### Non-Functional Requirements
- **Survives process death** (durable queue, partial files preserved).
- **Battery-conscious** (no Wi-Fi-blocking unless requested).
- **Resilient to network drops** (auto-retry with backoff).
- **Composable observation** (Flow-based progress).
- **Storage-aware** (low-storage handling).

### Out of Scope
- DRM / encrypted streams (delegate to ExoPlayer's DRM session)
- Peer-to-peer downloads
- Cross-process queue sharing
- Background upload (separate concern — see media upload patterns)
- HTTPS pinning details (caller wires OkHttp)

---

## 2. Clarifying Questions (~3 min)

| Question | Why it matters |
|---|---|
| Largest file size? | Chunking strategy, disk pre-allocation |
| Server supports HTTP `Range` requests and strong ETags? | Resumable + parallel chunks |
| Wi-Fi-only requirement? | WorkManager constraint vs user-initiated data transfer job or foreground service |
| Foreground-only downloads or also background? | Notification + service decision |
| Android API floor? | User-initiated data transfer jobs (14+), `setExpedited`, FGS rules |
| Need cellular data warnings? | `ConnectivityManager.isActiveNetworkMetered` |
| Acceptable resume granularity? | Block size for the partial file ledger |

> **Candidate:** "Files 1 MB-500 MB, server supports `Range`, mostly Wi-Fi but cellular allowed with consent, foreground + background, Android 9+, resume at chunk boundaries."

---

## 3. High-Level Diagram (~10 min)

```mermaid
flowchart TD
    App["App caller"] --> Manager["DownloadManager API"]
    Manager --> Queue["Durable Room queue"]
    Queue --> Work["WorkManager DownloadWorker"]
    Work --> Fetch["Bounded parallel range fetchers"]
    Fetch --> Partial["Partial files + verified chunk ledger"]
    Partial --> Assemble["Private assembly and verification"]
    Assemble -->|Atomic move| Final["Final file"]
```

Queue and chunk progress are durable, so process death resumes verified work instead of restarting blindly or exposing a partial file as complete.

**Components:**
- **`DownloadManager`** — public API; enqueue, observe, pause, cancel.
- **`Queue (Room)`** — durable queue + chunk ledger.
- **`DownloadWorker`** — `@HiltWorker` per download; orchestrates chunks.
- **`ChunkFetcher`** — single chunk request via OkHttp `Range`.
- **`Assembler`** — assembles and verifies a private staging file before publication.

---

## 4. API Contract

```kotlin
interface DownloadManager {
    suspend fun enqueue(req: DownloadRequest): DownloadId
    suspend fun pause(id: DownloadId)
    suspend fun resume(id: DownloadId)
    suspend fun cancel(id: DownloadId)
    fun observe(id: DownloadId): Flow<DownloadState>
    fun observeAll(): Flow<List<DownloadState>>
}

data class DownloadRequest(
    val url: String,
    val destFile: File,
    val constraints: Constraints = Constraints(),
    val priority: Priority = Priority.NORMAL,
    val headers: Map<String, String> = emptyMap(),
    val expectedSize: Long? = null,
    val checksum: Checksum? = null,
)

sealed class DownloadState {
    object Queued : DownloadState()
    data class Running(val downloadedBytes: Long, val totalBytes: Long?, val bytesPerSecond: Long) : DownloadState()
    object Paused : DownloadState()
    data class Failed(val reason: Throwable, val canResume: Boolean) : DownloadState()
    data class Completed(val file: File) : DownloadState()
}
```

---

## 5. Mobile App Architecture

### Module structure

```
:lib:download
    download-api          ← public interface, models
    download-core         ← queue, worker, scheduler
    download-okhttp       ← OkHttp adapter
    download-ktor         ← optional Ktor adapter
```

### Layered diagram

```mermaid
flowchart LR
    Caller --> Manager["DownloadManager"] --> Queue["Room queue"]
    Queue --> Scheduler["WorkManager"] --> Worker["DownloadWorker"]
    Worker --> C0["Chunk 0"]
    Worker --> C1["Chunk 1"]
    Worker --> C2["Chunk 2"]
    C0 --> Assemble["Assembler"]
    C1 --> Assemble
    C2 --> Assemble
    Assemble -->|Atomic move| Final["Final file"]
```

One worker owns download state while fetch concurrency remains bounded; assembly begins only after every required chunk passes validation.

---

## 6. Local Storage (Room as ledger)

```kotlin
@Entity(tableName = "downloads", indices = [Index(value = ["ownedDestPath"], unique = true)])
data class DownloadEntity(
    @PrimaryKey val id: String,
    val url: String, val destPath: String,
    val ownedDestPath: String?,                 // canonical destination while reserved
    val verifiedSha256: String?,               // recorded on entry to PUBLISHING
    val state: DownloadStateCode,
    val totalBytes: Long?, val downloadedBytes: Long,
    val priority: Int, val constraintsJson: String,
    val createdAt: Long, val updatedAt: Long,
    val checksumExpected: String?, val checksumAlgo: String?,
    val etag: String?,                          // strong validator pinned when chunks are planned
    val forceSingleChunk: Boolean               // the server broke its range contract; stop splitting
)

@Entity(tableName = "chunks",
    primaryKeys = ["downloadId", "index"],
    foreignKeys = [ForeignKey(DownloadEntity::class, ["id"], ["downloadId"], onDelete = CASCADE)])
data class ChunkEntity(
    val downloadId: String, val index: Int,
    val startByte: Long, val endByte: Long,    // inclusive
    val state: ChunkState                       // PENDING, IN_PROGRESS, DONE
)
```

> **Probing Q:** "Why a chunk ledger separate from the file?" Because the partial file might be truncated by the OS or contain incomplete chunks. The ledger is the truth — on resume we re-issue any chunk not marked `DONE`.

---

## 7. Deep Dive: Chunked Resumable Download (~15 min)

> *I'd pick this as the deep dive because it covers HTTP `Range`, parallelism, partial-file management, and resume-after-crash — the whole reason this library exists.*

### Enqueue

This example uses a downloader-controlled, case-sensitive directory inside `context.filesDir`. Validate and canonicalize the target under that root, reserve the `.download-` filename prefix for internal artifacts, accept only regular file targets, and disallow symlinks and hard-link aliases in the managed tree. All writers to these paths go through the download manager, and only one worker at a time runs for each ID. MediaStore and document-provider outputs require their own publication protocol. [Android app-specific storage](https://developer.android.com/training/data-storage/app-specific)

Acquire the destination reservation in the enqueue transaction. Insert with conflict policy `ABORT` and surface a destination-busy error on a reservation conflict. A paused transfer keeps its reservation. A terminal transition clears the reservation in the same transaction that records the new state. The unique SQLite index allows multiple terminal rows with a null reservation. [Room indexes](https://developer.android.com/training/data-storage/room/defining-data#column-indexing), [SQLite unique indexes](https://www.sqlite.org/lang_createindex.html)

```kotlin
suspend fun enqueue(req: DownloadRequest): DownloadId {
    val id = UUID.randomUUID().toString()
    val target = checkedCanonicalDestination(req.destFile)
    db.withTransaction {
        downloadDao.insert(DownloadEntity(
            id = id, url = req.url, destPath = target.path,
            ownedDestPath = target.path, verifiedSha256 = null, ...
        ))
        // chunk planning happens after HEAD request inside the worker
    }
    workManager.enqueueUniqueWork(
        "download-$id",
        ExistingWorkPolicy.KEEP,
        OneTimeWorkRequestBuilder<DownloadWorker>()
            .setConstraints(req.constraints.toAndroidx())
            .setInputData(workDataOf("id" to id))
            .build()
    )
    return DownloadId(id)
}
```

Use the ledger to reschedule reserved, runnable rows after a crash between the insert and WorkManager enqueue. `KEEP` deduplicates requests for the same transfer ID. The Room reservation arbitrates requests with different IDs for the same destination. [WorkManager conflict policy](https://developer.android.com/reference/androidx/work/ExistingWorkPolicy)

### Worker

```kotlin
@HiltWorker
class DownloadWorker @AssistedInject constructor(
    @Assisted ctx: Context, @Assisted params: WorkerParameters,
    private val client: OkHttpClient,
    private val db: AppDatabase,
    private val dao: DownloadDao,
    private val chunkDao: ChunkDao,
) : CoroutineWorker(ctx, params) {

    override suspend fun doWork(): Result {
        val id = inputData.getString("id") ?: return Result.failure()
        val entity = dao.get(id) ?: return Result.failure()
        if (entity.state == DownloadStateCode.COMPLETED) {
            cleanupPrivateFiles(entity)
            return Result.success()
        }
        if (entity.ownedDestPath == null || entity.state == DownloadStateCode.PAUSED) {
            return Result.failure()
        }
        if (entity.state == DownloadStateCode.PUBLISHING) return finishPublication(entity)

        // 1) HEAD with Accept-Encoding: identity. OkHttp otherwise asks for gzip on a request
        //    without Range, and the length and ETag could then describe the compressed form.
        val head = client.headOrNull(entity.url) ?: return Result.retry()
        val totalBytes = head.contentLengthOrNull()
        val validator = head.strongEtagOrNull()      // null when missing or weak (W/"...")

        // 2) Chunks from an earlier run belong to one version of the file
        if (chunkDao.countFor(id) > 0 && (validator != entity.etag || totalBytes != entity.totalBytes)) {
            discardPartsAndReplan(id)
        }

        // 3) Plan chunks and pin the validator together (one-time, idempotent).
        //    Bytes from separate requests can only be combined under a strong validator.
        if (chunkDao.countFor(id) == 0) {
            val splittable = validator != null && totalBytes != null &&
                head.acceptsRanges() && !entity.forceSingleChunk
            db.withTransaction {
                dao.updateMeta(id, totalBytes, validator)
                planChunks(id, totalBytes, splittable)
            }
        }

        // 4) Run parallel chunks with the row that holds the pinned validator
        return runChunks(id, dao.get(id) ?: return Result.failure())
    }
}
```

### Chunk planning

```kotlin
private suspend fun planChunks(id: String, total: Long?, splittable: Boolean) {
    if (total == null || !splittable) {
        chunkDao.insert(ChunkEntity(id, 0, 0, Long.MAX_VALUE, ChunkState.PENDING))   // one-shot: no resume
        return
    }
    val chunkSize = pickChunkSize(total)        // 1-8 MB based on file size
    val chunks = (0 until ceil(total / chunkSize.toDouble()).toInt()).map { i ->
        val start = i * chunkSize.toLong()
        val end = minOf(start + chunkSize - 1, total - 1)
        ChunkEntity(id, i, start, end, ChunkState.PENDING)
    }
    chunkDao.insertAll(chunks)
}
```

### Chunk runner (parallel)

```kotlin
private suspend fun runChunks(id: String, entity: DownloadEntity): Result = coroutineScope {
    val maxParallel = 3
    val sem = Semaphore(maxParallel)
    val pending = chunkDao.notDoneFor(id)
    val jobs = pending.map { chunk ->
        async {
            sem.withPermit { fetchChunk(id, chunk, entity) }
        }
    }
    val results = jobs.awaitAll()
    when {
        results.any { it is FetchResult.DiskFull } -> failAndRelease(entity, "disk full")
        results.all { it is FetchResult.Ok } -> {
            if (!partsMatchLedger(id)) {        // a part was truncated after its chunk was marked DONE
                discardPartsAndReplan(id)
                return@coroutineScope Result.retry()
            }
            preparePublication(entity)
        }
        results.any { it is FetchResult.RangeIgnored } -> {
            discardPartsAndReplan(id, forceSingleChunk = true)   // HEAD would keep offering ranges
            Result.retry()
        }
        results.any { it is FetchResult.FileChanged || it is FetchResult.RangeInvalid } -> {
            discardPartsAndReplan(id)   // the next run plans against the new validator and size
            Result.retry()
        }
        results.any { it is FetchResult.NetworkError || it is FetchResult.Incomplete } -> Result.retry()
        else -> failAndRelease(entity, "chunk fetch failed")
    }
}
```

### Single chunk fetch

```kotlin
private suspend fun fetchChunk(id: String, chunk: ChunkEntity, entity: DownloadEntity): FetchResult {
    val partFile = partFile(File(entity.destPath), id, chunk.index)
    val isWholeFileChunk = chunk.endByte == Long.MAX_VALUE
    val alreadyWritten = if (!isWholeFileChunk && partFile.exists()) partFile.length() else 0L
    val effectiveStart = chunk.startByte + alreadyWritten
    if (!isWholeFileChunk) {
        if (effectiveStart > chunk.endByte + 1) return FetchResult.RangeInvalid   // longer than the chunk
        if (effectiveStart == chunk.endByte + 1) {
            chunkDao.update(chunk.copy(state = ChunkState.DONE))
            return FetchResult.Ok
        }
    }
    val request = Request.Builder()
        .url(entity.url)
        .apply {
            if (!isWholeFileChunk) {                       // ranged chunks always have a strong validator
                header("Range", "bytes=$effectiveStart-${chunk.endByte}")
                header("If-Range", entity.etag!!)          // file changed? server sends a full 200
            }
        }
        .build()
    return try {
        client.newCall(request).execute().use { resp ->
            val responseEtag = resp.strongEtagOrNull()
            val target = when {
                isWholeFileChunk && resp.code == 200 -> partFile.sink()    // truncates: restart from zero
                isWholeFileChunk -> return FetchResult.HttpError(resp.code)
                resp.code == 206 -> {
                    // The status alone doesn't say which bytes these are. contentRangeOrNull() is
                    // null for a missing, invalid, multipart or non-bytes Content-Range.
                    val range = resp.contentRangeOrNull() ?: return FetchResult.RangeIgnored
                    if (range.first != effectiveStart || range.last > chunk.endByte) {
                        return FetchResult.RangeIgnored
                    }
                    if (range.completeLength.let { it != null && it != entity.totalBytes } ||
                        responseEtag.let { it != null && it != entity.etag }) {
                        return FetchResult.FileChanged
                    }
                    if (resp.body.contentLength().let { it != -1L && it != range.last - range.first + 1 }) {
                        return FetchResult.RangeIgnored
                    }
                    partFile.appendingSink()
                }
                resp.code == 200 ->                                        // full body from byte 0
                    return if (responseEtag != null && responseEtag != entity.etag) FetchResult.FileChanged
                    else FetchResult.RangeIgnored
                resp.code == 416 -> return FetchResult.RangeInvalid
                else -> return FetchResult.HttpError(resp.code)
            }
            target.buffer().use { sink ->
                resp.body.source().use { src ->
                    while (true) {
                        val read = src.read(sink.buffer, BUFFER)
                        if (read == -1L) break
                        sink.emitCompleteSegments()
                        progressBus.publish(id, read)
                    }
                }
            }
            // A server may send less than requested; DONE needs every byte of the chunk.
            if (!isWholeFileChunk && chunk.startByte + partFile.length() - 1 != chunk.endByte) {
                return FetchResult.Incomplete           // the next run requests the remainder
            }
            chunkDao.update(chunk.copy(state = ChunkState.DONE))
            FetchResult.Ok
        }
    } catch (e: IOException) {                 // CancellationException must keep propagating
        if (diskIsFull(partFile)) FetchResult.DiskFull else FetchResult.NetworkError(e)
    }
}
```

### Verify and publish

Every path used for part writes, validation, progress, and cleanup derives from the same transfer ID. A re-plan deletes only that transfer's files. Assemble into a sibling of the target so publishing can use a same-directory atomic move.

```kotlin
private fun partFile(target: File, id: String, index: Int): File =
    File(target.parentFile, ".download-$id.part.$index")

private fun stagingFile(target: File, id: String): File =
    File(target.parentFile, ".download-$id.stage")

private fun assembleStage(target: File, id: String, indices: List<Int>): File {
    val stage = stagingFile(target, id)
    stage.outputStream().use { out ->
        for (index in indices.sorted()) {
            partFile(target, id, index).inputStream().use { it.copyTo(out) }
        }
    }
    return stage
}

// digestOrMissing streams SHA-256 and returns null only for NoSuchFileException.
private fun publishVerifiedStage(
    stage: File,
    target: File,
    verifiedSha256: String,
    digestOrMissing: (File) -> String?,
    atomicMove: (File, File) -> Unit = { from, to ->
        Files.move(from.toPath(), to.toPath(), StandardCopyOption.ATOMIC_MOVE)
    }
): Boolean {
    val stagedDigest = digestOrMissing(stage)
    if (stagedDigest == null) return digestOrMissing(target) == verifiedSha256
    if (stagedDigest != verifiedSha256) return false
    atomicMove(stage, target)
    return true
}
```

```kotlin
private suspend fun preparePublication(entity: DownloadEntity): Result {
    val target = File(entity.destPath)
    val indices = chunkDao.allFor(entity.id).map { it.index }
    val stage = assembleStage(target, entity.id, indices)
    if (!matchesExpectedSizeAndChecksum(stage, entity)) {
        return failAndRelease(entity, "assembled file failed verification")
    }
    val digest = sha256OrMissing(stage) ?: return Result.retry()
    // Conditional update: the transfer still owns the path and is still running.
    if (!dao.beginPublishing(entity.id, digest)) return Result.failure()
    return finishPublication(entity.copy(
        state = DownloadStateCode.PUBLISHING, verifiedSha256 = digest
    ))
}

private suspend fun finishPublication(entity: DownloadEntity): Result {
    val target = File(entity.destPath)
    val stage = stagingFile(target, entity.id)
    val digest = requireNotNull(entity.verifiedSha256)
    val published = try {
        publishVerifiedStage(stage, target, digest, ::sha256OrMissing)
    } catch (e: AtomicMoveNotSupportedException) {
        return failAndRelease(entity, "atomic publication unavailable")
    } catch (e: IOException) {
        return retryPublicationOrFail(entity, e)
    }
    if (!published) return failAndRelease(entity, "verified bytes missing or changed")
    dao.completeAndRelease(entity.id)
    cleanupPrivateFiles(entity)
    return Result.success()
}
```

The worker checks the expected size when known and the caller's checksum when supplied against the closed staging file. It records a SHA-256 digest even without a caller checksum so recovery can identify the bytes it accepted. The worker owns the staged bytes until publication. Handle I/O during assembly and digest computation through the worker's retry or failure policy.

Commit `PUBLISHING` and the digest together **before** the move. Retry this state before any HEAD, re-plan, or part cleanup. With the reservation held, an intact stage can still be moved. If the stage is missing and the final file matches the recorded digest, the requested bytes are already installed. A missing or different final file in that branch is a failure. For retryable I/O errors, keep the reservation and the publishing record for reconciliation. If retry is exhausted, inspect the stage and final digest before releasing the reservation. If the stage is absent and the final digest matches, record completion. If the outcome cannot be read, retain the publishing record for reconciliation. A pause or cancel before the conditional update can prevent publication. After that update, reconcile publication before honoring any request to release ownership. Before cancel cleanup or resuming a paused transfer, wait until the prior worker and its chunk writers have stopped.

Mark `COMPLETED` and clear the reservation together after publication. Failure also records its terminal state and releases the reservation together. Both paths can then remove the stage, part files, and chunk rows for their own ID. Cleanup is idempotent, and a sweep of terminal rows catches a crash before cleanup.

`Files.move` and `ATOMIC_MOVE` are available from API 26, within the Android 9+ floor here. With `ATOMIC_MOVE`, the provider decides whether an existing target is atomically replaced or the move fails. Other options are ignored. If the provider cannot perform the atomic move or refuses replacement, surface the failure and leave the old file in place. There is no delete-first, copy, or non-atomic fallback. This covers atomic visibility and recovery after **process death**. Power-loss durability requires file and directory sync guarantees for the target filesystem and coordination with the database. [Android Files.move reference](https://developer.android.com/reference/java/nio/file/Files#move(java.nio.file.Path,%20java.nio.file.Path,%20java.nio.file.CopyOption...))

### Progress aggregation

```kotlin
object progressBus {
    private val flow = MutableSharedFlow<Pair<String, Long>>(extraBufferCapacity = 256)
    fun publish(id: String, bytes: Long) { flow.tryEmit(id to bytes) }
    fun observe(id: String, startAt: Long): Flow<Long> = flow
        .filter { it.first == id }
        .map { it.second }
        .scan(startAt) { acc, v -> acc + v }
        .sample(250.milliseconds)        // UI updates 4x/sec, not 60x
}
```

`startAt` is the sum of the part-file lengths, so a resumed run doesn't restart at zero. A re-plan starts a new observation, so discarded bytes aren't counted twice.

### Failure modes

| What breaks | Behavior |
|---|---|
| Network drop mid-chunk | Worker returns `Result.retry()`; partial file kept; resume from byte offset (a one-shot chunk restarts from zero) |
| Server returns 200 not 206 | The body starts at byte 0, so never append it. Same or no ETag: the server ignored Range, so discard partial data and restart as one chunk |
| Server returns 416 | Range invalid; re-plan (file size may have changed) |
| Server returns 206 for other bytes | `Content-Range` missing, invalid or not starting at the requested byte: write nothing; discard partial data and restart as one chunk |
| Server returns 206 with less than requested | Keep what arrived; the chunk stays not `DONE`, and the next run requests the remainder |
| File changed on the server | `If-Range` fails, so the server sends a full 200 with a new ETag (or HEAD reports a new ETag or length); discard partial data and re-plan, rather than splicing two versions. Cap repeated re-plans, then fail and surface it |
| No strong validator (ETag missing or weak) | Bytes from separate requests can't be safely combined, so use one chunk with a plain `GET`. An interruption restarts from zero |
| Part file shorter than a `DONE` chunk | Found before assembly; discard partial data and re-plan |
| Process killed | Resume chunks from the ledger or reconcile a pending publication before fetching |
| Disk full | Worker fails permanently; surface to user |
| Checksum mismatch | Mark failed and clean up that transfer’s private artifacts. Keep any existing final file |
| Atomic move unsupported or existing target cannot be replaced | Surface publication failure and preserve the existing destination |

---

## 8. Trade-offs

### Background scheduler

| Option | Use |
|---|---|
| **WorkManager** | Pick — survives reboot, constraints, retry, backoff |
| User-initiated data transfer job (Android 14+) | Prefer for a long user-started download; requires a notification and must be scheduled while the app is visible |
| Foreground service | On older versions, when the user expects continuous progress with a notification; `dataSync` is limited to 6 hours in 24 on Android 15+ |
| AlarmManager | Lower-level; no constraints |
| `JobScheduler` (raw) | `WorkManager` wraps this; no benefit to use directly |

### Concurrency

| Choice | Pick |
|---|---|
| Parallel chunks per download | **3 (network dispatcher capped)** |
| Parallel downloads | **2 default, tunable** |
| Total HTTP connections | OkHttp `connectionPool` defaults are fine |

### Resume granularity

| Option | Verdict |
|---|---|
| **Chunk-level (file-per-chunk)** | Pick — easy ledger, easy resume |
| Byte-level append to one file | Possible but fragile if assembly truncates |
| Restart from zero | Awful UX for big files; the only safe option without a strong validator |

### HTTP client

| Option | Verdict |
|---|---|
| **OkHttp** | Pick — `Range`, connection pool, interceptors |
| Ktor 3 | Acceptable, KMP-friendly |
| Cronet | Faster on bad networks (Google's QUIC); heavier integration |
| `HttpURLConnection` | Don't |

### Storage

| Option | Use |
|---|---|
| App-private (`context.filesDir`) | Cache / non-user-visible |
| Scoped storage (Downloads collection) | User-visible files (`MediaStore`) |
| `StorageManager.allocateBytes()` | Reserve space for a large file before starting; `setLength()` only changes the file's length |

---

## 9. Major Concerns

- **Process death.** Room records the chunk progress and pending publication. A new worker checks the ledger and filesystem before resuming work.
- **Disk space.** Check `StorageManager.getAllocatableBytes()` before starting, and reserve with `allocateBytes()`; fail fast if not enough.
- **Battery.** Use WorkManager constraints (`NetworkType.UNMETERED` for Wi-Fi-only). Use a user-initiated job or foreground service only when the user expects active progress.
- **Throttling.** Cellular: throttle to N MB/s if needed; surface a "downloading on cellular" banner.
- **OEM kill.** WorkManager reschedules after process death and reboot, though aggressive OEM policies can delay it. Expedited work suits short tasks that finish within a few minutes, so use `setExpedited` only for small user-initiated downloads. For a long one, use a user-initiated data transfer job on Android 14+, or a long-running worker with `setForeground` below that. For prefetch use defaults.
- **Network changes.** A connection lost to a network change fails the in-flight chunk with an `IOException`; the worker retries and resumes from the part file's length. (OkHttp's `ConnectionSpec` only configures TLS versions and cipher suites.)
- **Checksum.** Verify a supplied checksum on the staging file before exposing it at the final path. A mismatch fails the transfer.
- **Privacy.** Don't log URLs with auth tokens; redact in error reports.
- **Observability.** Total bytes, throughput, retry count surfaced via the same `EventListener` pattern.

---

## 10. Follow-up Questions

> **Q: How do you know the server supports Range?**
> HEAD request; check `Accept-Ranges: bytes` and a strong `ETag`. If either is absent, fall back to single-chunk download. (A server may support ranges without advertising them, so this is the cautious choice. Advertising isn't proof either, so every 206 is checked against its `Content-Range`.)

> **Q: What if the user starts a 1 GB download and switches to cellular mid-stream?**
> Honour constraints: if `NetworkType.UNMETERED` was set, WorkManager stops the worker when the constraint is lost and retries the work when it is met again; the ledger lets that run resume. Without constraint, continue but emit a warning event.

> **Q: How would you support a "pause" button?**
> `pause(id)` writes a flag in `DownloadEntity` + cancels the work. The worker checks the flag on each chunk boundary. The destination stays reserved. Resume enqueues the same ID and fetches unfinished chunks from their byte offsets. If publishing has begun, reconcile that state first.

> **Q: What about HTTPS without pinning?**
> Caller configures the OkHttp client. The library accepts a `Client` adapter; pinning, interceptors, timeouts are caller's concern.

> **Q: Memory footprint during download?**
> Streaming via Okio's `BufferedSource` / `BufferedSink`. No full-file in memory. Each chunk is a sequential write to its part file.

> **Q: How do you test this without a server?**
> `MockWebServer` from OkHttp; scripted responses (200, 206, 416, 5xx), plus a 206 with the wrong or a missing `Content-Range`, a short 206, a weak or missing ETag, and a file that changes between chunks. Property-based test: any sequence of (network drop, resume, file change) eventually produces a file matching one version's source bytes, never a mix.

---

## 11. Out of Scope (defended)

- **DRM** — Widevine integration is its own world; ExoPlayer handles for streaming.
- **P2P** — different protocol stack entirely.
- **Cross-process queue** — the example assumes one process controls the download queue and managed files.
- **Background upload** — symmetric but different concerns (chunked PUT, multipart).
- **Real-time mirroring** (a-la `rsync`) — out of mobile scope.

---

## 12. Further Reading

- [weeeBox/mobile-system-design — file-downloader-library](https://github.com/weeeBox/mobile-system-design/blob/master/exercises/file-downloader-library.md) — reference format.
- [Android Developers — WorkManager](https://developer.android.com/topic/libraries/architecture/workmanager) — official guide, expedited + constraints.
- [OkHttp recipes](https://github.com/square/okhttp/tree/master/samples/guide/src/main/java/okhttp3/recipes) — request examples, including headers and streaming.
- [Cronet / QUIC for Android](https://developer.android.com/develop/connectivity/cronet) — for next-gen transport.
- [Android Developers — Foreground services](https://developer.android.com/develop/background-work/services/foreground-services) — when to escalate from worker.

---

> **Closing in the interview:** "I anchored on the chunked resumable path because it's where every bug lives. Happy to dig into the pause/resume race, the checksum verification flow, or how priority preemption would work next."
