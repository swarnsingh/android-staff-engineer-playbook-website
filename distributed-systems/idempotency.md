# Idempotency

## Overview

An operation is **idempotent** if applying it once produces the same result as applying it more than once. `f(x)` is idempotent if `f(f(x)) = f(x)` — and by extension, `f(f(f(x))) = f(x)`, and so on. In distributed systems, idempotency is the property that makes *safe retry* possible. Almost every reliable system you can name — payment processors, message brokers, file uploaders, schedulers — is built on the assumption that the same operation can be replayed without harm. When that assumption holds, networks can fail and processes can die and the system stays correct. When it doesn't hold, retries become bug factories.

---

## Why It Exists

Distributed systems lose messages. Networks partition. Processes die mid-operation. The receiving end might have processed your request; it might not have; you may never know. The only safe response to "I didn't hear back" is to try again. But retrying a non-idempotent operation — *charge this card*, *send this email*, *write this row* — can cause real-world damage: double charges, duplicate notifications, corrupt state.

What was broken before idempotency was treated as a first-class property: every "reliable" system smuggled in ad-hoc deduplication, often badly. Email systems sent the same message twice. Payment systems charged twice for the same purchase. Inventory systems decremented stock twice. Each of these was a custom workaround for the same underlying problem — and each workaround had its own bugs.

Idempotency, treated explicitly, turns retry from a dangerous workaround into a routine operation. It is the property that distinguishes "at-least-once delivery with retries" (cheap, useful, common) from "exactly-once delivery" (expensive, often impossible, usually unnecessary).

---

## Historical Context

The concept comes from mathematics — an idempotent function or operation satisfies `f(f(x)) = f(x)`. The word *idempotent* dates to 1870 (Benjamin Peirce, on matrix algebra).

In computing, idempotency surfaced in three waves:

1. **HTTP (1990s).** RFC 2068 (January 1997), section 9.1.2, defined idempotent methods for HTTP/1.1: `GET`, `HEAD`, `PUT` and `DELETE`; `POST` is not among them. RFC 2616 (1999) revised it, and RFC 9110 (2022) is the current definition, based on the intended effect on the server. The specification says what a method means; the server implementation still has to honour it.

2. **Message brokers (2000s).** AMQP brokers such as RabbitMQ made delivery guarantees a visible choice: with acknowledgements a message is delivered at least once and may arrive again; without them it can be lost (at most once). Consumers therefore have to deduplicate or handle messages idempotently, or a redelivery becomes a bug.

3. **Cloud APIs (2010s).** Stripe popularized the `Idempotency-Key` request header in 2014. AWS APIs adopted similar patterns (`ClientToken` in EC2 RunInstances, etc.). The pattern: the *client* generates a unique key per logical operation, sends it on every retry, and the *server* deduplicates. Stripe's blog post on idempotency keys is the most-cited reference in modern API design.

The arc: implicit and accidental → method-level convention → application-level discipline → first-class API contract.

---

## First Principles

Idempotency is a property of an *operation*, not a system. An "idempotent system" is one whose operations are individually idempotent.

The minimum requirements:

**1. Identity.** Each logical operation must be uniquely identifiable. Two retries of the same logical operation must carry the same identifier; two distinct operations must carry distinct identifiers. This is usually a UUID generated client-side and carried in a request header (`Idempotency-Key: <uuid>`).

**2. Deduplication store.** The server must remember which identifiers it has seen, for at least long enough that no legitimate retry will arrive after the memory expires. The store can be a database table, a Redis key, or an in-memory cache — but it must persist across server restarts if the server's failure modes include restart.

**3. Outcome capture.** A naive deduplication just remembers "have we seen this key?" — but a retry usually wants the same response, not just a generic "already processed" message. The deduplication store must remember the *result* of the original operation, not just its existence. Otherwise the retry path looks identical to the original path from the caller's perspective, but downstream effects (a returned payment intent ID, a generated resource URL) are lost.

**4. Atomic capture.** The operation's effect and the deduplication-store update must commit atomically. If the effect runs and the key isn't stored, a retry will run the effect again. If the key is stored and the effect doesn't run, a retry will assume it was already done. Either way, you lose idempotency. Atomicity here usually means a transaction that wraps both, or a write-ahead log that records intent before doing the work.

That's the entire model. Most "idempotency bugs" trace back to violating one of these four — usually #4.

### Idempotent by construction vs. idempotent by deduplication

Two flavors. Both work; they pay different costs.

- **Idempotent by construction.** The operation itself, when re-executed, produces the same result. `SET x = 5` is idempotent by construction — running it twice leaves `x = 5`. So is `PUT /users/alice {email: "..."}` if the server's semantics are "replace the entire user record." This requires zero deduplication infrastructure.
- **Idempotent by deduplication.** The operation has side effects (charge a card, send an email) that *cannot* be made idempotent by construction. Idempotency comes from a deduplication layer that intercepts retries before the side effect runs. Stripe charges are the canonical example.

Prefer naturally idempotent operations when their semantics fit. A repeated PUT can still overwrite an intervening edit; idempotency is not commutativity or concurrency control. Use preconditions when replacement must not overwrite a newer value.

### Idempotency vs. exactly-once delivery

Exactly-once claims need a boundary. Kafka transactions cover Kafka output records and input offsets, not arbitrary external effects. Pub/Sub offers a documented regional pull-delivery guarantee. An API can promise one logical effect within a scoped key-retention contract even though requests are retried. None of these is a magical property of an unreliable network alone.

Ask whether the requirement concerns delivery, local processing, or an external business effect. Idempotent handling, atomic capture and reconciliation are often the right tools, but broker transactions and API contracts solve different scopes.

---

## Mental Model

Imagine an elevator button.

You press it. The light turns on. The elevator is summoned.

You press it again. The light is already on. Nothing new happens. The elevator is still being summoned exactly once.

You press it ten more times in frustration. The system's state is identical to having pressed it once. The elevator arrives once, not eleven times.

That's idempotency. The first press is the operation; subsequent presses are retries. The system's response — *summon the elevator* — happens once regardless of how many times the operation is requested.

The light on the button is the deduplication signal. If you couldn't see whether the button was already pressed, you'd press it again to be sure — and the system would have to handle that gracefully without summoning a second elevator.

This is why idempotency and observability are linked: the elevator button visibly *shows you* that it has accepted your request. An invisible idempotent operation is harder to use safely.

---

## Internal Mechanics

The full mechanics of an idempotent server-side operation. The flow:

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    participant DB as Database<br/>(deduplication store)

    C->>S: POST /local-ledger-entry with Idempotency-Key: K
    S->>DB: BEGIN
    S->>DB: INSERT idempotency(key=K) ON CONFLICT DO NOTHING
    alt row inserted (this request owns K)
        S->>DB: Apply local business mutation
        S->>DB: Save response in the row for K
        S->>DB: COMMIT
        S-->>C: 200 OK + response
    else K already committed
        S->>DB: SELECT stored response for K
        S->>DB: COMMIT
        S-->>C: 200 OK + stored response
    end
```

The claim, the business mutation and the saved response commit together, so other requests never see a half-done row. A concurrent request with the same key blocks on its `INSERT` until the first transaction ends. This example assumes PostgreSQL at its default Read Committed level.

Three failure modes need explicit handling:

**1. Crash before commit.** The transaction rolls back, taking the key row and the mutation with it. On retry the insert succeeds and the operation runs normally. Safe.

**2. External side effect.** An external charge cannot roll back with this transaction: it needs a downstream idempotency contract, durable recovery state (an in-progress record committed before the call) and reconciliation. Never infer external exactly-once effects from a local transaction.

**3. Concurrent retries.** Two requests with the same key arrive at the same instant. The unique constraint on the key lets one insert it; the other waits. If the winner commits, the loser inserts nothing and returns the stored response; if the winner rolls back, the loser's insert succeeds and it runs the operation. To bound the wait, set `lock_timeout` and return `409 Conflict` when it expires, after rolling back.

### TTL on the deduplication store

The deduplication store cannot grow forever. Some retention policy is required.

Typical retention: hours to days. Long enough to cover any retry the client might reasonably send (network outages, mobile clients coming back from offline). Short enough that the store doesn't accumulate forever.

A TTL of 24 hours is a common default for HTTP APIs. Mobile-oriented systems (where offline-then-retry can span much longer) often extend this to 7+ days.

### Key generation

Client-generated, not server-generated. The whole point is that the *client* knows which operation it's retrying. If the server generates the key, the client can't carry it across retries.

Use a random operation identifier, persist it before sending, and reuse it only for that logical action. Hashing user/type/time-bucket can collapse two legitimate actions in the same bucket. Scope keys by authenticated owner and operation; bind them to canonical parameters and reject reuse with different parameters.

---

## Architecture

```mermaid
flowchart LR
    Client["Client<br/>(generates key)"] -->|Op + Idempotency-Key| API
    
    subgraph DBTx["Database Transaction (Atomic)"]
        Claim{Insert key}
        Effect[Execute business operation]
        Store[Store response with key]
    end
    
    API --> Claim
    Claim -->|Inserted| Effect
    Effect --> Store
    Store --> Return[Commit and return response]
    Claim -->|Already committed| Replay[Return stored response]
    Claim -.->|Held by an open transaction| Wait[Wait, or 409 on timeout]
    Wait -.-> Claim
    Return --> Client2[Client]
    Replay --> Client2
```

A request claims the key by inserting it inside the same transaction as the operation; a concurrent duplicate waits on that insert, then replays the stored response or, after a rollback, claims the key itself.

The deduplication store is a separate concern from the application's primary database, though they're often the same physical store for transactional safety. The key constraint: the deduplication update and the operation's side effect must commit atomically.

---

## Production Example

**Stripe API v1 payments.** For `/v1/payment_intents`, results are retained once endpoint execution starts, including error results. Keys may be removed after they are at least 24 hours old; a pruned key can execute a new request. Parameters are compared on reuse. API v2 has a different idempotency contract. A mobile retry policy must respect the endpoint-specific retention horizon and reconcile older uncertain operations instead of blindly resubmitting.

**AWS EC2 `RunInstances`.** A `ClientToken` parameter on the request. AWS uses it to deduplicate launch requests so that a retry under network failure doesn't launch two instances.

**Square, Adyen, PayPal.** All payment processors expose an idempotency key on their charge APIs. The pattern is so universal that it's effectively a standard in the payments industry.

**Kafka exactly-once semantics.** Kafka's "exactly-once" feature, since 0.11, is implemented as at-least-once delivery + idempotent producers + transactional commits. The idempotency comes from producer-generated sequence numbers; the transaction ensures atomic commit of message + offset.

**S3 PUTs.** S3's `PUT Object` is idempotent by construction — the object is fully replaced. A retried PUT cannot create two copies. This is one of the cleanest idempotent-by-construction APIs in production.

The shared thread: in every case, the user of the system gets to retry freely without fearing duplication, because the system has made the property explicit.

---

## Android Example

Most Android API libraries don't implement idempotency by default — that's the application's responsibility. The pattern looks like:

```kotlin
class ChargeRequest(val amountCents: Int, val cardId: String) {
    val idempotencyKey: String = UUID.randomUUID().toString()
}

suspend fun charge(request: ChargeRequest): ChargeResponse {
    return api.charge(
        body = request,
        idempotencyKey = request.idempotencyKey  // sent on retries too
    )
}
```

The idempotency key is generated *once* per logical operation and reused across retries. The retry loop (whether OkHttp's `retryOnConnectionFailure`, application-level retry policy, or post-process-death recovery) must propagate the original key. A common bug: regenerating the key on each retry attempt, which defeats the entire mechanism.

For operations that persist their state (background uploads, scheduled tasks), the idempotency key must persist with the operation. Otherwise, after a process death the key is lost and the retry is treated as a brand-new operation.

---

## Tradeoffs

**Advantages**

- Safe retry. The single biggest win — every other reliability strategy depends on this.
- Clear API contract. "This endpoint accepts an `Idempotency-Key` header" is a precise statement clients can build on.
- Recovery is mechanical, not heroic. Persistence + idempotency = recovery, with no human in the loop.
- Decouples the network's reliability from the system's correctness. The network can be lossy; the system can still be correct.

**Disadvantages**

- Storage cost. The deduplication store costs memory or disk proportional to the rate of unique operations × retention period.
- Latency cost. Every operation pays a deduplication lookup on the hot path.
- API complexity. Clients must generate, persist, and propagate keys. Many client bugs trace to mishandling keys.
- Schema invasion. The deduplication concern bleeds into the application's data model. You can hide it behind a middleware layer, but the layer still has to exist.

**Hidden costs**

- Race conditions during concurrent retries. The atomic-capture requirement is subtle and easy to miss in code review. Tests must exercise this case explicitly.
- Cross-layer key propagation. An idempotent API that internally calls another API must propagate the same key downward, or the second call won't be deduplicated. Easy to forget.
- Migrations. Changing the operation's behavior while old idempotent responses are still cached means new requests can get old responses. Retain the historical outcome of the original action; a new business action receives a new operation identity. Never invalidate a committed charge result merely because prices or rules changed.

**When not to use**

- Reads. Idempotency is implicit for reads; you don't need a deduplication store for `GET`.
- Operations that are idempotent by construction (`PUT`, `SET`). The deduplication store would be redundant.
- Fresh logical operations such as increments or log appends must each take effect. Distinguish those new operations from retries: a stable event ID can deduplicate one increment without collapsing separate increments.

---

## Failure Modes

**Key reuse across logical operations.** Client reuses the same key for what it thinks is a fresh operation. Server returns the stored response from the previous operation; client gets confused. Mitigation: generate keys per logical operation, never per network attempt. Document this loudly.

**Key non-propagation.** Client retries with a different key. Server treats the retry as a new request and executes the side effect again. The most common cause: a retry loop wrapped around the request-building code instead of around the request itself. Mitigation: generate the key outside the retry loop; pass it in.

**Insufficient retention.** Client's network outage outlives the server's deduplication TTL. When the client finally retries, the key has been evicted; the server runs the operation again. Mitigation: set retention to the maximum plausible client outage. For mobile, this can mean days.

**Non-atomic capture.** Side effect ran, deduplication key wasn't stored — or vice versa. This is the canonical idempotency bug. Mitigation: hold the key insert and the side effect inside one transaction. If the side effect is external (e.g., calling another service), the external service must itself be idempotent on the same key.

**Historical result mistaken for current state.** A replay returns the original operation outcome, not a fresh quote. Keep completed deduplication records for the promised retry horizon; fetch current state separately. Changing a key or deleting a result to force re-execution can duplicate the original effect.

**Concurrent retries with different keys.** Client doesn't realize its retry-on-timeout path generated a new key when the original was still in flight. Both arrive at the server; both execute. Mitigation: keys must be tied to logical operations, generated up front and persisted with the operation's state.

---

## Performance Considerations

- **CPU:** negligible. A lookup and a write per operation.
- **Memory:** the deduplication store. Sized as `op_rate × retention × avg_response_size`. For high-throughput systems, this can be substantial — Redis or a sharded SQL store, not in-process memory.
- **Disk:** if the store is persisted (it usually must be), each operation incurs a durable write.
- **Network:** the idempotency-key header adds a small overhead per request.
- **Latency:** one lookup + one write on the hot path. The lookup can be in-memory if the store is co-located; the write is more expensive.

For most systems, idempotency overhead is in the noise. Where it isn't, it usually means the deduplication store is mis-placed (e.g., a remote Redis that adds round-trip latency to every request).

---

## Reliability Considerations

Idempotency is a *prerequisite* for most other reliability strategies, not a strategy in itself.

- **Retries** ([`../patterns/retry.md`](../patterns/retry.md)) — only safe over idempotent operations. Without idempotency, retries are bug factories.
- **Circuit breakers** ([`../patterns/circuit-breaker.md`](../patterns/circuit-breaker.md)) — typically used to gate retry behavior, which assumes idempotency.
- **State machines** ([`../engineering-fundamentals/state-machines.md`](../engineering-fundamentals/state-machines.md)) — persisted state machines depend on idempotent effects for safe recovery.
- **Sagas** ([`../patterns/saga.md`](../patterns/saga.md)) — compensating actions in a saga must themselves be idempotent.

The mental model: idempotency is the substrate. Everything else sits on top.

---

## Security Considerations

- **Key as an opaque token.** Idempotency keys should be opaque from the server's perspective — never assume structure. A client that includes user IDs in keys leaks information.
- **Replay attacks.** A captured idempotency key is *not* a credential — it doesn't authorize the operation, only deduplicates it. But a key combined with a credential lets an attacker replay an exact previous operation. Mitigation: keys should be short-lived, and authorization must be checked on every request, not just the first.
- **Tenant isolation.** Keys must be scoped per tenant (or per user). Otherwise a malicious tenant could observe another tenant's responses by guessing keys. Mitigation: the deduplication store key is `(tenant_id, idempotency_key)`, not just `idempotency_key`.
- **Storage.** The deduplication store holds the responses of past operations — including PII in many cases. It must be subject to the same data-protection rules as the primary store.

---

## Observability

Idempotency is inherently observable — every deduplicated retry is a data point.

- **Logs.** Log every operation with `{idempotency_key, status, was_replay}`. `was_replay=true` means the deduplication store returned a stored response. The ratio of replays to fresh operations tells you how often retries are happening.
- **Metrics.**
  - `idempotency.replay_count` — counter of deduplicated retries.
  - `idempotency.replay_ratio` — replays / total operations.
  - `idempotency.in_flight_collision_count` — counter for the "concurrent retries" case.
  - `idempotency.store_size` — gauge for the deduplication store's current size.
- **Traces.** Tag the operation's trace span with `was_replay`. A trace with `was_replay=true` should be near-instant; if it isn't, the deduplication path itself is slow.
- **Dashboards.** A panel showing replay ratio over time. A sudden spike means clients are retrying more — usually a sign of upstream trouble.
- **Alerts.** Replay ratio above a baseline by 3σ — clients are retrying excessively, often because the system is degrading. Replay ratio of zero — either no clients are retrying (good) or the deduplication store is silently broken (bad). Both deserve attention.

Canonical observability concepts: [`../observability/metrics.md`](../observability/metrics.md), [`../observability/structured-logging.md`](../observability/structured-logging.md).

---

## Staff Engineer Thinking

**Treat idempotency as a contract, not an implementation detail.** An API endpoint either accepts an idempotency key or it doesn't. The presence of the key in the spec changes how clients use it, how SDKs are written, and how the operational story works. Decide explicitly, document explicitly. Do not bolt on idempotency later — at that point you have to invalidate caches, retrain client teams, and rewrite every retry path.

**Cascade idempotency downward.** A single idempotent API is useful. A *chain* of idempotent APIs is transformative. When your endpoint internally calls three other services, propagate the same key. The result: the whole chain has end-to-end at-least-once-with-deduplication semantics, and any node can crash and retry without breaking correctness.

**Make idempotency-by-construction the default when possible.** Designing `PUT /resource/{id}` (replace whole resource) over `POST /resource` (create new) for mutation APIs eliminates a whole class of idempotency-store complexity. Many teams default to POST because it's familiar; the choice to default to PUT instead is a small architectural decision with large reliability payoff.

**Push for an idempotency policy at the org level.** Without a policy, each team picks defaults independently — some use keys, some don't, some scope them differently. A platform-level policy ("all mutation endpoints accept `Idempotency-Key`; here's the shared library that implements it") amortizes the cost across teams and makes integration predictable.

**Define "exactly-once" scope.** Ask which deliveries, state changes or external effects must occur once, under which retry and retention conditions. A broker transaction can atomically commit its own records and offsets; an external effect needs a cooperating idempotency/transaction contract or reconciliation. Choose mechanisms after defining that boundary and its failure model, rather than rejecting the term or assuming deduplication solves every scope.

---

## Common Misconceptions

**"Idempotency means it only runs once."** No — it means it produces the same *result* whether it runs once or many times. The side effect may run zero or one time depending on the deduplication mechanism. The guarantee is about outcomes, not execution count.

**"HTTP idempotent methods are automatically idempotent."** RFC 9110 defines what those methods are meant to do; it cannot enforce it. A `PUT` endpoint that increments a counter is not idempotent, regardless of what the spec says about PUT. The method is a hint to caches and proxies; correctness depends on the implementation.

**"Idempotency gives you exactly-once."** It gives you "effectively exactly-once" *with retries* — which is what most callers want. True exactly-once at the transport layer is a different and much harder property.

**"GET is idempotent so I don't need to worry."** GETs have no side effects in their pure form. But many "GETs" in real systems aren't pure — they update last-access timestamps, log analytics events, etc. Those side effects, if they exist, must be idempotent or the GET isn't either.

**"My retry library handles idempotency."** Retry libraries handle *retrying*. They don't make the underlying operation idempotent. The library can safely retry an idempotent operation; it cannot make a non-idempotent operation safe.

---

## Probing Questions

Questions a Staff engineer should be able to answer cold:

1. What is the difference between idempotent-by-construction and idempotent-by-deduplication? Give an example of each.
2. Why is the atomic-capture requirement (side effect + deduplication-key write commit together) load-bearing? What breaks if it doesn't hold?
3. A client generates a fresh UUID for each retry attempt instead of reusing the same key. Why is this wrong, and what bug does it cause?
4. How would you design the deduplication store's TTL for an API used by mobile clients that may be offline for days?
5. Two retries with the same idempotency key arrive at the server at the same millisecond. What should happen?
6. Why is idempotency a prerequisite for state-machine-based recovery, rather than an orthogonal property?
7. Explain the relationship between idempotency and "exactly-once delivery." Why do most systems use the former instead of pursuing the latter?
8. When would you NOT want an operation to be idempotent? Give a concrete example.
9. An idempotent API internally calls three other services. What property must those three services have for end-to-end safety on retries?
10. The deduplication store and the primary database are separate physical stores. How do you maintain atomic capture?

## Answer Key

1. **What is the difference between idempotent-by-construction and idempotent-by-deduplication? Give an example of each.**
   Idempotent-by-construction: the operation inherently produces the same result (e.g., `PUT /user` replacing a record entirely). Idempotent-by-deduplication: the operation has side effects (e.g., charging a card) and relies on a deduplication store to intercept retries.
2. **Why is the atomic-capture requirement (side effect + deduplication-key write commit together) load-bearing? What breaks if it doesn't hold?**
   If the side effect runs but the record isn't saved, a retry will duplicate the effect. If the record is saved but the side effect fails, a retry will return a success response without the effect ever occurring.
3. **A client generates a fresh UUID for each retry attempt instead of reusing the same key. Why is this wrong, and what bug does it cause?**
   The server sees the retry as a brand-new operation because the key is different. It will execute the side effect again, defeating the idempotency guarantee and causing duplicates (e.g., double charges).
4. **How would you design the deduplication store's TTL for an API used by mobile clients that may be offline for days?**
   The TTL must be longer than the maximum plausible offline duration for the client before a retry, which could be days (e.g., 7-14 days).
5. **Two retries with the same idempotency key arrive at the server at the same millisecond. What should happen?**
   The unique constraint lets only one request insert the key. With the claim and the work in one transaction, the second insert blocks: after a commit it returns the stored response, after a rollback it runs the operation itself. A bounded wait can return `409 Conflict` instead. A "processing" record is visible to others only if it is committed before the work, which then needs a way to recover abandoned records.
6. **Why is idempotency a prerequisite for state-machine-based recovery, rather than an orthogonal property?**
   State machines rely on exactly-once progression. Because state changes often involve external systems over unreliable networks, the transitions must be idempotent so they can be safely retried until successful.
7. **Explain the relationship between idempotency and "exactly-once delivery." Why do most systems use the former instead of pursuing the latter?**
   "Exactly-once delivery" is generally impossible at the transport layer over unreliable networks. Systems achieve "effectively exactly-once" processing by combining at-least-once delivery with idempotent application handlers, which is much cheaper and more scalable.
8. **When would you NOT want an operation to be idempotent? Give a concrete example.**
   When each invocation is a new intent that must take effect: two real page views must count twice, and two separate audit events must both be appended. A retry of one of those events should still be deduplicated, by a stable event ID. Give new intents new identities rather than dropping idempotency for retries.
9. **An idempotent API internally calls three other services. What property must those three services have for end-to-end safety on retries?**
   All three downstream services must also be idempotent, and the original idempotency key (or derived deterministic keys) must be propagated down to them.
10. **The deduplication store and the primary database are separate physical stores. How do you maintain atomic capture?**
    By using a distributed transaction (2PC) or an outbox pattern. However, they are commonly physically the same store specifically so a local database transaction can atomically commit both.

---

## Further Reading

- [Stripe API idempotency contracts](https://docs.stripe.com/api/idempotent_requests).
- [HTTP method idempotency and conditional requests](https://www.rfc-editor.org/rfc/rfc9110.html#section-9.2.2).
- [RFC 2068, section 9.1.2](https://www.rfc-editor.org/rfc/rfc2068.html#section-9.1.2), the 1997 HTTP/1.1 definition of idempotent methods.
- [PostgreSQL index uniqueness checks](https://www.postgresql.org/docs/current/index-unique-checks.html) and [Read Committed behaviour](https://www.postgresql.org/docs/current/transaction-iso.html#XACT-READ-COMMITTED): a conflicting insert waits for the other transaction.
- [RabbitMQ Reliability Guide](https://www.rabbitmq.com/docs/reliability), on acknowledgements, redelivery and idempotent consumers.


In this repository:

- [`delivery-semantics.md`](delivery-semantics.md) — at-least-once vs exactly-once vs at-most-once, and how idempotency relates.
- [`../patterns/retry.md`](../patterns/retry.md) — retries depend on idempotency.
- [`../patterns/saga.md`](../patterns/saga.md) — compensating actions are idempotent.
- [`../engineering-fundamentals/state-machines.md`](../engineering-fundamentals/state-machines.md) — persisted state machines rely on idempotent effects for recovery.
- [`../principles/determinism.md`](../principles/determinism.md) — determinism is the heuristic; idempotency is one of its mechanical consequences.
- [`../mobile-system-design/offline-sync.md`](../mobile-system-design/offline-sync.md) — sync depends on idempotent operations on both sides.
- [`../mobile-system-design/payment-flow.md`](../mobile-system-design/payment-flow.md) — payments are the canonical idempotent-API example.

External:

- Stripe's 2017 blog post *Designing robust and predictable APIs with idempotency*. The reference for the `Idempotency-Key` pattern.
- RFC 9110 §9.2.2 — the modern HTTP spec on idempotent methods. Cleaner than RFC 2616.
- Pat Helland, *Idempotence is Not a Medical Condition*. ACM Queue, 2012. A first-principles walk through the concept.
