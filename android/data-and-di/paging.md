# Paging

Room integration examples use the Room 2.x baseline. Room 3 is stable and has separate `androidx.room3` artifacts; use the matching Room 3 paging integration for new projects and confirm `PagingSource` invalidation and `RemoteMediator` transactions during migration. See [Room version guidance](room.md#overview).

## Overview

`Paging 3` is the Jetpack library for loading and displaying massive datasets in small, manageable chunks (pages). 

If you are querying a database with 100,000 rows, or fetching an infinite feed from a network API, you cannot load the entire dataset into memory at once. It will crash the app with an `OutOfMemoryError` (OOM). 

A Staff Engineer must understand how the Paging library coordinates the infinite scroll, prevents duplicate network requests, and integrates a network-backed database cache using `RemoteMediator` for a true Offline-First architecture.

## Why It Matters

Implementing an "Infinite Scroll" manually is notoriously difficult. 
- The user scrolls to the bottom. You trigger a network request for Page 2. 
- While Page 2 is downloading, the user scrolls up and down slightly, hitting the bottom again. You accidentally trigger a second network request for Page 2. 
- When both requests finish, you have duplicate items in your list. 
- The user rotates the phone. The activity restarts, and you lose your place in the list.

`Paging 3` mathematically solves the duplicate request problem, handles configuration changes automatically via Coroutine `Flow`, and tracks the scrolling state seamlessly.

## Historical Context

- **Paging 1 & 2:** Relied heavily on `LiveData` and the `PagedListAdapter`. It was tightly coupled to the UI layer and very difficult to test. Handling network errors (like "No Internet" on Page 4) required messy, manual retry logic.
- **Paging 3:** A complete rewrite in pure Kotlin. It is built entirely on top of Coroutines and `Flow`. It natively supports Error states, Loading states (headers/footers), and `RxJava`/`Guava` interoperability. It decouples the fetching logic from the UI completely.

## First Principles

1.  **`PagingSource`:** The engine. This class defines *how* to load a single chunk of data (e.g., calling `api.getUsers(page = 2)`).
2.  **`Pager`:** The orchestrator. It takes the `PagingSource` and returns a `Flow<PagingData<T>>`.
3.  **`PagingData`:** A container for the paginated data. It is *not* a standard Kotlin `List`. You cannot iterate over it manually. It is designed to be consumed directly by the UI (e.g., `collectAsLazyPagingItems()` in Compose).
4.  **`RemoteMediator`:** The synchronization bridge. It sits between a Network API and a local [Room Database](room.md) to implement offline caching.

## Mental Model

Think of Paging as a **Library Archive and a Dumbwaiter**.
- **The User:** Standing on the top floor, reading books on a table (The Screen).
- **The Dumbwaiter (`Pager`):** A small elevator that can only hold 20 books at a time.
- **The Archivist (`PagingSource`):** Down in the basement. When the user gets near the end of their pile, the Dumbwaiter goes down, asks the Archivist for "Books 21-40," and brings them up automatically.

If the Archivist is the Network, the books disappear when the power goes out. 
If we use a `RemoteMediator`, we add a **Local Bookshelf** (Room Database) next to the user. The Dumbwaiter now brings books from the Archivist, puts them on the local shelf, and the user *only ever reads from the local shelf*.

## Internal Mechanics

### 1. The PagingSource
You must implement `load()` and `getRefreshKey()`. This endpoint numbers pages from 1, calculates the offset as `(page - 1) * limit`, and fills each page until it runs out of users. Keep the request limit fixed so each key always refers to the same slice of the ordered results. Paging's requested `params.loadSize` is a hint. For example, a refresh can request 60 items and an append can request 20, while this source returns one server page per call.

```kotlin
internal const val USERS_PAGE_SIZE = 20

class UserPagingSource(
    private val api: NetworkApi
) : PagingSource<Int, User>() {

    override suspend fun load(params: LoadParams<Int>): LoadResult<Int, User> {
        return try {
            val currentPage = params.key ?: 1
            val response = api.getUsers(page = currentPage, limit = USERS_PAGE_SIZE)

            LoadResult.Page(
                data = response.users,
                prevKey = if (currentPage == 1) null else currentPage - 1,
                nextKey = if (response.users.size < USERS_PAGE_SIZE) null else currentPage + 1
            )
        } catch (e: Exception) {
            LoadResult.Error(e)
        }
    }

    override fun getRefreshKey(state: PagingState<Int, User>): Int? {
        val anchor = state.anchorPosition ?: return null
        val page = state.closestPageToPosition(anchor) ?: return null
        return page.prevKey?.plus(1) ?: page.nextKey?.minus(1)
    }
}
```

A short page ends pagination under this endpoint's contract. A fully filled last page can require one extra request that returns an empty page. Refresh uses the page nearest the last accessed item when a neighboring key is available. A null refresh key falls back to page 1.

### 2. The Pager and Flow
In the ViewModel, we construct the `Pager`.

```kotlin
val usersFlow: Flow<PagingData<User>> = Pager(
    config = PagingConfig(
        pageSize = USERS_PAGE_SIZE,
        prefetchDistance = 5,   // Trigger next page when 5 items from the bottom
        enablePlaceholders = false
    ),
    pagingSourceFactory = { UserPagingSource(api) }
).flow
 .cachedIn(viewModelScope) // CRITICAL: Survives rotation!
```

## Architecture

```mermaid
graph TD
    subgraph "UI Layer"
        UI[LazyColumn]
    end
    
    subgraph "ViewModel"
        Pager[Pager]
    end
    
    subgraph "Data Layer"
        RM[RemoteMediator]
        Net[Network API]
        DB[(Room DB)]
    end
    
    UI -->|Scrolls to bottom| Pager
    Pager -.->|Asks for data| DB
    Pager -.->|Triggers| RM
    
    RM -->|Fetches Page| Net
    Net -->|Returns JSON| RM
    RM -->|Inserts into| DB
    
    Note1["The UI never talks to the Network. <br> It only observes the DB via PagingSource."] -.-> DB
```

## Production Example

**The `RemoteMediator` (Offline-First Paging)**

This is the holy grail of Android data architecture. The Pager reads *only* from the local Room database. The `RemoteMediator` watches the Pager. When the Pager runs out of data in the DB, the Mediator fetches from the network and saves it to the DB.

```kotlin
@OptIn(ExperimentalPagingApi::class)
class UserRemoteMediator(
    private val api: NetworkApi,
    private val db: UserDatabase
) : RemoteMediator<Int, UserEntity>() {

    override suspend fun load(
        loadType: LoadType,
        state: PagingState<Int, UserEntity>
    ): MediatorResult {
        return try {
            val page = when (loadType) {
                LoadType.REFRESH -> 1
                LoadType.PREPEND -> return MediatorResult.Success(endOfPaginationReached = true)
                LoadType.APPEND -> {
                    // Calculate the next page based on the last item in the DB
                    val lastItem = state.lastItemOrNull()
                    if (lastItem == null) 1 else (lastItem.page + 1)
                }
            }

            val response = api.getUsers(page = page)

            db.withTransaction {
                if (loadType == LoadType.REFRESH) {
                    db.userDao().clearAll()
                }
                db.userDao().insertAll(response.users)
            }

            MediatorResult.Success(endOfPaginationReached = response.users.isEmpty())
        } catch (e: IOException) {
            MediatorResult.Error(e) // Network error
        } catch (e: HttpException) {
            MediatorResult.Error(e) // Server error
        }
    }
}
```

*To use this, you pass it to the `Pager` constructor along with a Room-generated `PagingSource`.*

## Tradeoffs

**Paging 3 vs Manual Pagination**

- **Paging 3:**
    - *Pros:* Handles edge cases (rapid scrolling, debouncing) perfectly. Built-in error states. `cachedIn` solves rotation loss instantly. `RemoteMediator` makes offline-first robust.
    - *Cons:* Extremely steep learning curve. `PagingData` is a black box (you cannot easily filter or sort a `PagingData` stream on the fly without using specialized operators like `.map` or `.filter` on the flow, which cannot modify the underlying Room database).
- **Manual Pagination (e.g., maintaining a `List` in a `StateFlow`):**
    - *Pros:* Total control over the data structure. Easy to mutate, sort, and filter locally.
    - *Cons:* You must write the debouncing logic manually. You must track the `nextPageToken` manually. You will likely introduce bugs when dealing with loading states and errors at the bottom of the list.

## Failure Modes

- **Missing `cachedIn(viewModelScope)`:**
  If you return the `Pager().flow` directly to the UI without calling `.cachedIn(viewModelScope)`, every time the user rotates their phone or navigates away and back, the entire flow restarts from Page 1. This destroys API quotas.
- **Modifying Items In-Place:**
  Because `PagingData` is fundamentally immutable and highly optimized, you cannot easily say `pagingList[5].isLiked = true`.
  *(Fix: If using `RemoteMediator`, you update the underlying Room Database (`db.userDao().updateLikeStatus()`). The database `InvalidationTracker` will instantly trigger the `PagingSource` to re-emit the updated page, and the UI will reflect the change automatically).*
- **Jumping/Flickering on Refresh:**
  When using Room and `RemoteMediator`, if you `clearAll()` and then `insertAll()` during a REFRESH, the PagingSource might emit an empty list for 1 frame before emitting the new data, causing the UI to flicker.
  *(Fix: Ensure all DB operations during a refresh happen inside a strict `db.withTransaction { }` block).*

## Staff Engineer Thinking

When reviewing Paging architecture, a Staff engineer focuses on the physical boundaries and data mutation:

1.  **The Source of Truth:** I actively reject PRs where a developer tries to use `PagingSource` directly against a Network API if the app requires offline support. For anything other than a simple search screen, we must use the DB as the single source of truth via `RemoteMediator`, which synchronizes network pagination with the local cache seamlessly.
2.  **Item Mutations:** A common pain point is "Liking" a post in a paginated feed. Junior developers will try to hack the `PagingData` flow to mutate the UI state. I enforce that the UI only ever sends an Intent (`likePost(id)`). The ViewModel updates the Database. The Database pushes the new state through the Pager. Unidirectional Data Flow must be preserved.
3.  **Keys vs Offsets:** Does the API use Page Numbers (1, 2, 3), Offsets (0, 20, 40), or Cursors (`next_token=abc`)? The `PagingSource` must handle the Key Type (`Key` in `<Key, Value>`) correctly. Cursor-based pagination is vastly superior to offset-based pagination to prevent duplicated items if items are added to the top of the feed on the server.

## Common Misconceptions

- **"I can just convert `PagingData` to a `List` to sort it."** You cannot. `PagingData` is an asynchronous stream of updates. If you try to collect it into a static list, you destroy the pagination logic.
- **"Paging 3 requires Room."** False. You can use a network-only `PagingSource` if you do not need offline caching. Room is only required if you use `RemoteMediator`.

## Probing Questions

1.  What is the "Duplicate Request" problem in manual infinite scrolling, and how does the `Pager` naturally prevent it?
2.  Explain the architectural role of the `RemoteMediator` when compared to the `PagingSource`.
3.  Why is it mathematically impossible to extract a complete `List<T>` directly from a `PagingData<T>` object?
4.  Describe the catastrophic network and UX behavior that occurs if you forget to append `.cachedIn(viewModelScope)` to your Paging Flow.
5.  If a user clicks a "Like" button on an item in a `Paging 3` list backed by Room, what is the exact flow of data required to update the heart icon on the screen?
6.  Why is Cursor-based pagination from a backend server preferred over Offset-based (Page 1, Page 2) pagination for highly dynamic social feeds?
7.  In a `RemoteMediator`, why must the `clearAll()` and `insertAll()` operations for a `REFRESH` load type be wrapped inside a `db.withTransaction` block?
8.  How does the `prefetchDistance` configuration parameter improve the user's perception of speed when scrolling?
9.  If the network fails while the user is scrolling down and requesting Page 4, how does `Paging 3` expose that specific error to the UI layer?
10. Describe the architectural tradeoff between using a simple Network-backed `PagingSource` versus implementing a full `RemoteMediator` with a Room database.

## Answer Key

1. **What is the "Duplicate Request" problem in manual infinite scrolling, and how does the `Pager` naturally prevent it?**
   Manual scrolling often triggers duplicate API calls when the user rapidly scrolls up and down near the list's bottom boundary before the first request finishes. `Pager` prevents this by inherently tracking the `LoadState` (Loading, NotLoading, Error) and ignoring duplicate load requests if a fetch for that direction is already actively in flight.
2. **Explain the architectural role of the `RemoteMediator` when compared to the `PagingSource`.**
   `PagingSource` directly fetches data (from network or DB) and hands it to the UI. `RemoteMediator` sits between the `Pager` and a local database, watching the `Pager`'s DB reads; when the DB runs out of data, the Mediator fetches from the network and saves it to the DB, never directly returning data to the UI.
3. **Why is it mathematically impossible to extract a complete `List<T>` directly from a `PagingData<T>` object?**
   Because `PagingData` is not a collection of items; it is a stream (a container for page events) representing asynchronous updates (inserts, drops, refreshes) over time. To get a complete list, you would have to resolve infinite future events into a single synchronous block, which contradicts its infinite, lazy-loading design.
4. **Describe the catastrophic network and UX behavior that occurs if you forget to append `.cachedIn(viewModelScope)` to your Paging Flow.**
   Without `.cachedIn`, every UI recomposition, rotation, or fragment recreation collects a brand new instance of the flow, completely resetting the pagination state to Page 1 and triggering redundant network requests, ruining the user's scroll position and wasting bandwidth.
5. **If a user clicks a "Like" button on an item in a `Paging 3` list backed by Room, what is the exact flow of data required to update the heart icon on the screen?**
   The UI sends an intent to the ViewModel. The ViewModel calls the Repository to execute an `UPDATE` statement in the Room DB for that item. Room's `InvalidationTracker` detects the table change and forces the Room-backed `PagingSource` to invalidate. The `Pager` automatically fetches the updated page from the DB and emits a new `PagingData` with the filled heart icon to the UI.
6. **Why is Cursor-based pagination from a backend server preferred over Offset-based (Page 1, Page 2) pagination for highly dynamic social feeds?**
   In offset pagination, if a new item is inserted at the top of the feed on the server while the user is scrolling, the offsets shift, causing the next page request to return a duplicate of an item the user already saw. Cursors (pointers to a specific item ID) ensure stable continuation regardless of insertions/deletions above the cursor.
7. **In a `RemoteMediator`, why must the `clearAll()` and `insertAll()` operations for a `REFRESH` load type be wrapped inside a `db.withTransaction` block?**
   If not wrapped, the DB temporarily contains zero items between the clear and insert commands. Room's tracker could invalidate the `PagingSource` exactly in that gap, causing the UI to briefly receive and render an empty list (a flicker) before the new data is inserted. `withTransaction` ensures atomicity.
8. **How does the `prefetchDistance` configuration parameter improve the user's perception of speed when scrolling?**
   It tells the `Pager` to eagerly trigger the next page load when the user is within `prefetchDistance` items from the bottom of the currently loaded list. This allows the network request to complete *before* the user actually reaches the end, making the scroll feel perfectly infinite and seamless.
9. **If the network fails while the user is scrolling down and requesting Page 4, how does `Paging 3` expose that specific error to the UI layer?**
   A PagingSource returns LoadResult.Error; a RemoteMediator returns MediatorResult.Error. Inspect the appropriate source or mediator LoadState for refresh, append or prepend. An error is not universally an append failure, so show retry/error UI according to the operation and whether cached data is available.
10. **Describe the architectural tradeoff between using a simple Network-backed `PagingSource` versus implementing a full `RemoteMediator` with a Room database.**
    Network-backed `PagingSource` is vastly easier to implement (less boilerplate, no DB setup) but offers zero offline support, loses state on process death, and requires complex manual item mutation logic. `RemoteMediator` + Room requires significant upfront complexity and DB schema management, but provides perfect offline-first UX, robust item mutations, and process-death resilience.

## Further Reading

- [`room.md`](room.md) — The database that powers the `RemoteMediator`.
- [`flow.md`](../architecture/flow.md) — The reactive stream that delivers `PagingData`.
- [Android Developers: Paging 3](https://developer.android.com/topic/libraries/architecture/paging/v3-overview)

### Official verification references

- [Primary documentation or owning implementation](https://developer.android.com/topic/libraries/architecture/paging/load-state)
