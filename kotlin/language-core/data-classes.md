# Data Classes

> Data classes are the workhorse of every modern Android UI. Every `UiState`, every Room entity, every API DTO. Used well, they give you mathematical equality, immutable state, and Compose perf for free. Used badly, they tank Compose recompositions, break `HashSet` invariants, and ship 35-property "god states" that nobody can maintain. Staff-level usage is about knowing precisely when to reach for them — and when **not** to.

---

## Overview

A `data class` is a Kotlin class whose primary purpose is carrying state. The compiler auto-generates the methods that Java forced you to write by hand:

| Generated method | What it does |
|---|---|
| `equals(other)` | Value equality — compares each primary-constructor property |
| `hashCode()` | Value hash — consistent with `equals` |
| `toString()` | `User(id=1, name=Alice)` — pretty printing |
| `copy(...)` | Creates a new instance with selectively overridden properties |
| `componentN()` | One per property — enables destructuring |

```kotlin
data class User(val id: String, val name: String)

val a = User("1", "Alice")
val b = User("1", "Alice")
a == b          // true (value equality)
a.toString()    // User(id=1, name=Alice)
val older = a.copy(name = "Alex")   // structural update
val (id, name) = a                  // destructuring
```

---

## Why It Matters (Android Context)

The Java equivalent was 50 lines of boilerplate. Worse, if you forgot to override `equals`/`hashCode`, putting two "equal" `User` objects in a `HashSet` would store both — silent bug.

Modern Android relies on `equals` everywhere:

- **Jetpack Compose** can skip a composable whose parameters are unchanged: stable parameters are compared with `equals`, unstable ones by instance.
- **`StateFlow.value = newState`** emits only if `newState != oldState`.
- **DiffUtil** (RecyclerView) decides which rows changed through `ItemCallback.areContentsTheSame`, which is commonly implemented with data-class `==`.
- **`HashMap` / `Set` / Room entity caching** all rely on a correct `equals`/`hashCode` pair.

A wrong (or missing) `equals` silently destroys UI performance and correctness.

---

## First Principles

1. **State, not behavior.** A data class holding 30 lines of business logic is a smell. Move logic out.
2. **Immutability by default.** Use `val`, not `var`. Updates happen via `copy(...)`.
3. **Primary constructor is the contract.** Only properties in the primary constructor participate in `equals`, `hashCode`, `toString`, `copy`, and `componentN`.

---

## How the Compiler Generates Each Method

### `equals` + `hashCode`

```kotlin
data class Point(val x: Int, val y: Int)
```

Roughly equivalent to:

```kotlin
override fun equals(other: Any?): Boolean {
    if (this === other) return true
    if (other !is Point) return false
    if (x != other.x) return false
    if (y != other.y) return false
    return true
}

override fun hashCode(): Int {
    var result = x.hashCode()
    result = 31 * result + y.hashCode()
    return result
}
```

The two methods are generated **together** and stay in sync. Critical contract:
- `a == b` ⇒ `a.hashCode() == b.hashCode()`.
- If you override one manually, provide a compatible implementation of the other; the compiler can still generate the other method.

### `copy`

```kotlin
fun copy(x: Int = this.x, y: Int = this.y): Point = Point(x, y)
```

It's a shallow copy. Nested mutable objects are *shared*, not duplicated (this is a common bug — see Pitfalls).

### `componentN` and destructuring

```kotlin
operator fun component1(): Int = x
operator fun component2(): Int = y

val (a, b) = Point(3, 4)
// → val a = point.component1(); val b = point.component2()
```

The traditional `val (a, b)` syntax remains position-based by default. Since [Kotlin 2.5](../version-updates/kotlin-2-5-update.md), stable name-based destructuring in `only-syntax` mode also supports `(val y, val x) = Point(3, 4)`, binding to properties by name rather than `componentN()` order. It does not retroactively fix old positional call sites.

### `toString`

```kotlin
override fun toString(): String = "Point(x=$x, y=$y)"
```

Cleaner Logcat output for free.

---

## When `data class` Is the Right Choice

| Use case | Right tool | Why |
|---|---|---|
| UI state (`HomeUiState`) | `data class` | Compose recomposition relies on `equals` |
| API/DTO objects | `data class` | Easy to deserialize + compare |
| Room `@Entity` | `data class` | Equality semantics + Kotlin idioms |
| Value objects (`Money`, `Email`) | `data class` or `value class` | Value semantics |
| MVI state nodes | `data class` (often nested under a sealed parent) | Exhaustive `when` + immutable updates |
| Compose params bundle | `data class` (with `@Stable`/`@Immutable` if needed) | Stability for skipping |

## When `data class` Is the **Wrong** Choice

| Use case | Better tool | Why data class fails |
|---|---|---|
| Database identity (`UserEntity`) | Regular class with explicit `equals` on `id` | Value equality on all fields collapses two distinct rows with same fields |
| Public SDK API surface | Regular class | Adding/removing a property is a binary-compatibility break |
| Classes with significant logic | Regular class | Mixing data + behavior violates SRP |
| Singletons / service objects | `object` | No state to carry; data class generates wasted methods |
| Inheritance hierarchy root | `sealed class` / regular `open class` | Data classes can't be `open` or extended |
| Anything with `ByteArray` / `Array<T>` | Regular class with manual `equals` | Default `equals` on Array uses reference, breaks contract |

---

## The Six Most Common Pitfalls

### 1. Body properties are ignored

```kotlin
data class User(val id: String) {
    var name: String = ""    // NOT in primary constructor
}

val a = User("1").apply { name = "Alice" }
val b = User("1").apply { name = "Bob" }

a == b   // TRUE — name is ignored!
```

**Fix:** put every property that defines identity/value in the primary constructor.

### 2. `var` in a data class

```kotlin
data class CartItem(val id: String, var qty: Int)

val set = hashSetOf<CartItem>()
val item = CartItem("a", 1)
set.add(item)
item.qty = 2          // mutated AFTER insertion
set.contains(item)    // false! HashSet looked up by old hashCode
```

The object is now "lost" in the set. Same trap with HashMap keys. **Fix:** always use `val`. Update by `set.remove(item); set.add(item.copy(qty = 2))`.

### 3. Shallow `copy()` with mutable collections

```kotlin
data class Cart(val items: MutableList<String>)

val original = Cart(mutableListOf("a", "b"))
val updated = original.copy()
updated.items.add("c")

original.items   // [a, b, c] — also changed!
```

`copy()` is a shallow copy — both objects share the same `MutableList`. **Fix:**

```kotlin
data class Cart(val items: List<String>)   // read-only interface; keep elements immutable

val original = Cart(listOf("a", "b"))
val updated = original.copy(items = original.items + "c")
```

### 4. Arrays don't equal by content

```kotlin
data class Payload(val bytes: ByteArray)

Payload(byteArrayOf(1, 2)) == Payload(byteArrayOf(1, 2))   // false!
```

`Array.equals` compares references. The generated `equals` uses `Array.equals`. **Fix:** either use `List<Byte>` (slower but correct) or override `equals`/`hashCode` manually with `contentEquals()`/`contentHashCode()`.

### 5. Destructuring with same-typed properties

```kotlin
data class LatLng(val lat: Double, val lng: Double)

val (lng, lat) = getLocation()   // ← named lng first by mistake
// component1() = lat, but we assigned it to a variable named `lng`
```

In Kotlin 2.5's default `only-syntax` mode, the short form `val (lng, lat)` binds by position. Same-typed fields can swap values without a type error. Use explicit name-based destructuring `(val lng, val lat) = getLocation()` in Kotlin 2.5, or access the properties directly.

### 6. Massive `copy()` in a hot path

```kotlin
data class HomeUiState(
    val user: User,
    val cart: Cart,
    val recommendations: List<Product>,
    val banners: List<Banner>,
    // ... 30 more fields
)

// Every frame:
_state.value = _state.value.copy(scrollPos = newPos)
```

A 30-property `copy()` is fine occasionally, but 60×/sec on the main thread allocates 60 throwaway objects/sec. GC pressure + jank.

**Fix:** split god states into composed sub-states:

```kotlin
data class HomeUiState(
    val content: ContentState,
    val transient: TransientState,    // scroll position, focus, etc.
)
// then update only the slice that changed
```

---

## Inheritance Restrictions

| Allowed | Not allowed |
|---|---|
| Implement interfaces; extend an `open`, `abstract` or `sealed` class | Extend another data class (data classes are final) |
| Be inside a sealed hierarchy | Be `open`, `abstract`, `sealed`, or `inner` |
| Have a companion object | Be extended by another class |

```kotlin
// ✅ data class inside a sealed hierarchy
sealed interface UiState
data class Success(val data: List<Item>) : UiState
data class Error(val message: String) : UiState
data object Loading : UiState

// ❌ won't compile
open data class Base(val x: Int)
data class Sub(val x: Int, val y: Int) : Base(x)
```

A data class is final, so the shown `open data class Base` is illegal. A data class may extend an eligible ordinary or sealed class; inherited final members and incompatible component methods can restrict generation.

---

## Equals/HashCode Contract

A correct `equals` must be:

| Property | Means | Why it matters |
|---|---|---|
| **Reflexive** | `a == a` | Trivial, but breaks if you return `false` on identity |
| **Symmetric** | `a == b` ⇒ `b == a` | HashMap / HashSet contracts rely on this |
| **Transitive** | `a == b` and `b == c` ⇒ `a == c` | Breaks lookups otherwise |
| **Consistent** | Repeated calls give same result if neither changes | Mutation invalidates HashMap |
| **Non-null** | `a != null` always for non-null `a` | Standard Kotlin guarantee |

`hashCode` must obey: **if `a == b`, then `a.hashCode() == b.hashCode()`.**

The reverse is **not** required — two unequal objects can share a hashCode (collision).

Data classes get all of this for free as long as you use `val` and primary-constructor properties.

---

## Compose Stability and Data Classes

Compose decides whether to skip recomposition by checking whether function parameters are **stable**. A parameter is stable if:

1. Its type is a primitive (`Int`, `String`, `Boolean`, etc.), OR
2. Its class is annotated `@Stable` / `@Immutable`, OR
3. It's a `data class` with all-`val` properties of stable types.

```kotlin
@Immutable
data class User(val id: String, val name: String)   // stable
// Compose will skip recomposition when the same User is passed
```

### Things that make a data class **unstable**

```kotlin
data class User(val id: String, var name: String)
// var → unstable → Compose can't trust value equality
```

```kotlin
data class User(val id: String, val tags: List<String>)
// kotlin.collections.List is not @Stable in Compose (mutable contract)
// → unstable in Compose's eyes
```

Two fixes for the second case:

1. Annotate the class explicitly:
   ```kotlin
   @Immutable
   data class User(val id: String, val tags: List<String>)
   ```
   You promise Compose this is immutable. If you lie, you get stale UI.

2. Use a guaranteed-immutable collection:
   ```kotlin
   import kotlinx.collections.immutable.ImmutableList
   data class User(val id: String, val tags: ImmutableList<String>)
   ```
   See [`../android/compose/stability.md`](../../android/compose/stability.md) for the `@Stable` / `@Immutable` deep dive.

### Why this matters in production

With strong skipping (default since Kotlin 2.0.20), restartable composables with unstable parameters can still skip when those instances are unchanged. Stable parameters use equality. Diagnose actual recomposition cost before changing state shape or adding stability promises.

---

## Data Classes in Common Android Patterns

### MVI / UDF — sealed parent + data class children

```kotlin
sealed interface CartUiState {
    data object Loading : CartUiState
    data class Success(val items: List<CartItem>, val total: Money) : CartUiState
    data class Error(val message: String, val retryable: Boolean) : CartUiState
}

class CartViewModel : ViewModel() {
    private val _state = MutableStateFlow<CartUiState>(CartUiState.Loading)
    val state: StateFlow<CartUiState> = _state.asStateFlow()

    fun retry() {
        viewModelScope.launch {
            _state.value = CartUiState.Loading
            try {
                val items = repo.getCart()
                _state.value = CartUiState.Success(items, computeTotal(items))
            } catch (e: IOException) {
                _state.value = CartUiState.Error(e.message.orEmpty(), retryable = true)
            }
        }
    }
}
```

Exhaustive `when` on the Composable side. See [`sealed-classes.md`](sealed-classes.md).

### Room entity

```kotlin
@Entity(tableName = "users")
data class UserEntity(
    @PrimaryKey val id: String,
    val name: String,
    val email: String,
    @ColumnInfo(name = "created_at") val createdAt: Long,
)

@Dao
interface UserDao {
    @Query("SELECT * FROM users WHERE id = :id")
    suspend fun findById(id: String): UserEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(user: UserEntity)
}
```

Note: for entities representing **rows in a database**, the value-equality semantics of a data class can be misleading — two rows with the same fields are still different rows. Choose intentionally; if identity matters, override `equals` to compare on `id` only or use a regular class.

### Network DTO with Moshi

```kotlin
@JsonClass(generateAdapter = true)
data class UserDto(
    @Json(name = "user_id") val id: String,
    val name: String,
    val email: String?,
)
```

Moshi (preferred over Gson — see [`null-safety.md`](null-safety.md)) honors Kotlin nullability and uses the constructor, so non-null fields stay non-null.

### Compose parameters

```kotlin
@Composable
fun ProductRow(product: Product, onAdd: (Product) -> Unit) { /* ... */ }

@Stable
data class Product(val id: String, val name: String, val priceCents: Int)
```

If `ProductRow` is in a `LazyColumn`, stable params + stable lambda `onAdd` let Compose skip recomposition for rows whose product didn't change.

---

## Failure Modes

| Symptom | Cause | Fix |
|---|---|---|
| `HashSet.contains(x)` returns false after mutation | `var` in data class, hashCode changed | All-`val`; update via `copy` + re-insert |
| Two equal-looking objects compare false | `ByteArray` / `Array<T>` field | Use `List<Byte>` or override `equals`/`hashCode` |
| Unexpected recomposition work | State invalidation or changed parameters; inspect compiler/runtime evidence | Verify skipping mode and immutable contracts before adding annotations |
| `LazyColumn` doesn't animate item moves | Items don't have stable identity for `key` | Provide `key = { it.id }` |
| Memory leak: items pile up in cart list across copies | Shared `MutableList` inside data class | Switch to `List<T>`; use `+ element` |
| Two same-typed fields silently swapped after refactor | Positional destructuring binds by component order | Use explicit name-based destructuring in Kotlin 2.5 or access properties directly |
| `User(id=1) != User(id=1)` after JSON parse | Body property holding extra state | All identity props in primary constructor |
| `NoSuchMethodError` after library upgrade | A constructor/copy signature changed | Preserve existing binary signatures; defaults alone do not preserve `copy` ABI |
| Logs spam `User(id=…, name=…, email=…, …)` with PII | `toString` includes sensitive fields | Override `toString` manually to redact sensitive fields; no standard annotation changes the generated `toString` |
| `60 fps drop to 30 fps` after adding state field | God-state `copy()` allocates large object each frame | Split into composed sub-states |

---

## Staff Engineer Lens

When reviewing a data class PR, I check for:

1. **`ByteArray` / `Array<T>` fields** — auto-reject. The default `equals` is broken for arrays. Force `List` or manual override.
2. **`var` properties** — auto-reject unless there's a specific justification. Mutation breaks `HashMap`/`HashSet` and Compose skipping.
3. **Body properties** — push everything that defines identity to the primary constructor.
4. **God states** (>10 properties) — push to split.
5. **Public-API data classes in SDKs** — flag binary-compat risk. Adding a property is a breaking change for Java consumers who positional-construct. Force builders or `@JvmOverloads` if needed.
6. **Destructuring on same-typed fields** — warn; require named access.
7. **`Sensitive PII in `toString`** — call out for redaction.
8. **Stability assumptions** — inspect inferred stability and skipping before adding `@Immutable`/`@Stable`; annotations promise behavior and are often unnecessary.

---

## Common Misconceptions

- **"Every class should be a data class."** No. Data classes are for *carrying state*. Services and singletons aren't.
- **"Data classes are just POJOs."** They generate equality and other data-oriented methods, but do not enforce immutability: constructor properties may be `var`, and `val` properties can reference mutable objects.
- **"`copy()` is a deep copy."** It's shallow. Nested mutable state is shared. Switch to immutable types or `copy()` recursively.
- **"`var` is fine if I'm careful."** Mutating equality/hash properties while an object is a hash key breaks lookup assumptions. Mutable data classes are legal, but shared or UI state needs deliberate observation and mutation rules.
- **"Data classes can't have business logic."** They can have functions; they shouldn't be the *primary location* of business logic. A short `fun totalCents(): Int` is fine; a 40-line validation method isn't.
- **"Two equal data classes have the same hashCode (always)."** True if you used the generated `hashCode`. If you overrode `equals` without overriding `hashCode`, you've broken the contract.

---

## Probing Questions

1. List the 5 methods the compiler generates for a `data class`. What does each enable?
2. A `HashSet<User>` contains `User("1", "Alice")`. The application mutates `user.name = "Alex"`. Does `contains` still find it? Why or why not?
3. Why does putting a `ByteArray` in a data class break structural equality?
4. Walk through the silent bug when destructuring `data class LatLng(val lat: Double, val lng: Double)` as `val (lng, lat) = location`.
5. What happens to Compose recomposition if your `UiState` data class contains a `List<Item>` and you don't annotate it `@Immutable`?
6. Why is using `var` inside a data class an architectural smell that breaks `HashMap`?
7. `data class Cart(val items: List<String>)` — calling `.copy()` produces an independent list, true or false? Walk through.
8. Compare a `data class` Room entity with one written as a normal class. When does identity-equality matter more than value-equality?
9. Your SDK publishes `data class Config(val timeout: Int)`. The next minor version adds `val retries: Int`. What breaks for Java consumers?
10. Why are data classes forbidden from being `open`, and when may they extend another class?
11. Compare `data class` vs `value class` (inline class). When is each the right choice?
12. A team's `data class HomeUiState` has 35 properties. What questions do you ask before they go further?

## Answer Key

1. **List the 5 methods the compiler generates for a `data class`. What does each enable?**
   1) `equals(other)`: Enables structural (value) equality based on primary constructor properties. 2) `hashCode()`: Enables correct usage as keys in hash-based collections (`HashMap`, `HashSet`). 3) `toString()`: Enables readable string representations. 4) `copy(...)`: Enables creating a mutated clone while leaving the original immutable. 5) `componentN()`: Enables positional destructuring declarations (e.g., `val (id, name) = user`).
2. **A `HashSet<User>` contains `User("1", "Alice")`. The application mutates `user.name = "Alex"`. Does `contains` still find it? Why or why not?**
   It no longer finds it. Mutating the `name` property changes the object's `hashCode()`. The `HashSet` originally placed the object in a bucket based on the hash of "Alice". When `contains` is called, it searches the bucket for the hash of "Alex", which doesn't match, resulting in a false negative. This is why data classes should only use `val`.
3. **Why does putting a `ByteArray` in a data class break structural equality?**
   The generated `equals` method simply calls `.equals()` on every property. For arrays on the JVM, `.equals()` compares memory references, not contents. Thus, two `Payload` instances with identical `ByteArray` contents will have different references and evaluate to `false` when compared.
4. **Walk through the silent bug when destructuring `data class LatLng(val lat: Double, val lng: Double)` as `val (lng, lat) = location`.**
   This traditional destructuring declaration is positional, bound to `component1()` and `component2()`, including in Kotlin 2.5 default mode. The compiler assigns `lat` (component 1) to the first variable declared (named `lng`), and `lng` (component 2) to the second variable (named `lat`). Because both are `Double`, it compiles, but the values are silently swapped, causing logic errors. In Kotlin 2.5, `(val lng, val lat) = location` explicitly selects properties by name instead.
5. **What happens to Compose recomposition if your `UiState` data class contains a `List<Item>` and you don't annotate it `@Immutable`?**
   Kotlin `List` is generally inferred unstable because the interface does not guarantee immutability. Strong skipping can still skip restartable composables when the unstable instance is unchanged; without strong skipping, unstable parameters restrict skipping. `@Immutable` is a contract, not a universal fix.
6. **Why is using `var` inside a data class an architectural smell that breaks `HashMap`?**
   `var` allows the properties that define the object's identity to change after instantiation. If the object is used as a key in a `HashMap` or element in a `HashSet`, mutating a `var` alters the `hashCode()`. The object becomes "lost" in the collection because its new hash maps to the wrong internal bucket. Data classes imply value semantics, and values should be immutable.
7. **`data class Cart(val items: List<String>)` — calling `.copy()` produces an independent list, true or false? Walk through.**
   False. `.copy()` performs a shallow copy. It creates a new `Cart` instance but simply passes the memory reference of the existing `items` list into the new constructor. Both the original and copied `Cart` point to the exact same list instance in memory.
8. **Compare a `data class` Room entity with one written as a normal class. When does identity-equality matter more than value-equality?**
   A normal class with a custom `equals` can define equality solely based on its primary key (e.g., `id`). A `data class` compares every field. If you fetch a user row, update their name, and compare it to the old row, a `data class` says they are different, while an identity-based class says they are the same entity. Identity-equality matters when tracking object persistence or updates; value-equality matters when rendering immutable snapshots (like `UiState`).
9. **Your SDK publishes `data class Config(val timeout: Int)`. The next minor version adds `val retries: Int`. What breaks for Java consumers?**
   Adding a new property to the primary constructor modifies the constructor signature. Java consumers using positional arguments (`new Config(5000)`) will experience a binary compatibility break (a `NoSuchMethodError`) because the single-argument constructor no longer exists. Preserve the existing constructor explicitly or through suitable defaulted overloads. Kotlin callers using generated `copy`/default helpers need their existing signatures preserved too; adding a Builder alone does not restore removed methods.
10. **Why are data classes forbidden from being `open`, and when may they extend another class?**
    Data classes are final, which prevents subclasses from changing their generated value semantics. They may extend eligible ordinary or sealed classes, provided inherited final methods or incompatible `componentN` methods do not conflict with generation.
11. **Compare `data class` vs `value class` (inline class). When is each the right choice?**
    `data class` is for grouping multiple properties together with generated equality and copying semantics. `value class` (inline class) is for wrapping a single primitive or type (e.g., `value class Password(val s: String)`) to provide type safety without the runtime overhead of allocating a wrapper object, as it is erased to the underlying type at compile time.
12. **A team's `data class HomeUiState` has 35 properties. What questions do you ask before they go further?**
    I ask: "How often is this state updated?", "Are we allocating a new 35-property object 60 times a second on scroll?", and "Can we logically group these properties into smaller composed sub-states?" Massive data classes cause excessive GC pressure on `copy()` and trigger wider-than-necessary Compose recompositions.

---

## Further Reading

- [`null-safety.md`](null-safety.md) — nullable properties inside data classes.
- [`sealed-classes.md`](sealed-classes.md) — sealed parents + data class children pattern.
- [`delegation.md`](delegation.md) — `by lazy` for expensive derived properties on a data class.
- [`variance.md`](../type-system/variance.md) — generic data classes (`Result<out T>`, `Either<L, R>`).
- [`../android/compose/stability.md`](../../android/compose/stability.md) — `@Stable` / `@Immutable` deep dive.
- [`../android/compose/recomposition-and-state.md`](../../android/compose/recomposition-and-state.md) — how Compose uses `equals` to skip work.
- [`../android/data-and-di/room.md`](../../android/data-and-di/room.md) — data class as `@Entity`.
- [`../principles/make-invalid-states-impossible.md`](../../principles/make-invalid-states-impossible.md) — immutable value types as the foundation.
- [Kotlin Docs — Data classes](https://kotlinlang.org/docs/data-classes.html) — official reference.
- [JEP 395: Records](https://openjdk.org/jeps/395) — Java's equivalent feature; useful for comparison.
- [Jake Wharton — "Public API challenges in Kotlin"](https://jakewharton.com/public-api-challenges-in-kotlin/) — binary compatibility of data classes.

### Official verification references

- [Primary documentation or owning implementation](https://developer.android.com/develop/ui/compose/performance/stability/strongskipping)
- [Primary documentation or owning implementation](https://kotlinlang.org/docs/api-guidelines-backward-compatibility.html)
- [Primary documentation or owning implementation](https://kotlinlang.org/docs/collections-overview.html)
- [Primary documentation or owning implementation](https://kotlinlang.org/docs/destructuring-declarations.html)
