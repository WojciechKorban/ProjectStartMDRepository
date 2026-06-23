# PMS Phase 10 — Independent Architecture Review

**Document version:** 1.0
**Date:** 2026-03-17
**Reviewer role:** Senior Java/Spring Boot Architect (independent, no stake in prior decisions)
**Scope:** Complete review of Phase 1 through Phase 9 outputs
**Runtime under review:** Java 21 + Spring Boot 3.3+ + PostgreSQL 16 + AWS ECS Fargate

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Strong Points](#2-strong-points)
3. [Weak Points — Genuine Problems](#3-weak-points--genuine-problems)
4. [Overengineering Risks for MVP](#4-overengineering-risks-for-mvp)
5. [Underengineering Risks](#5-underengineering-risks)
6. [Data Consistency Risks](#6-data-consistency-risks)
7. [Security Gaps](#7-security-gaps)
8. [Suggested Simplifications for MVP](#8-suggested-simplifications-for-mvp)
9. [Suggested Improvements Before Sprint 1](#9-suggested-improvements-before-sprint-1)
10. [Final Verdict](#10-final-verdict)

---

## 1. Executive Summary

This architecture represents a serious, well-researched attempt at building a financial property management system. The domain model (Phase 2) is the strongest artifact in the entire set — the MeterChain aggregate boundary, immutable MeterReading entities, GIST exclusion constraints on tariff periods, and the transactional outbox pattern are all correct choices that would be painful to retrofit later. The financial calculation model (Phase 7) is thorough and demonstrates genuine understanding of `BigDecimal` precision requirements. The security model (Phase 5) correctly implements refresh token family rotation, constant-time password comparison, and the critical 404-not-403 IDOR prevention pattern.

The architecture is NOT ready to start Sprint 1 without resolving several P1 issues identified in this review. The most critical blockers are: the `@Transactional` annotation on `OutboxWorker.processOutbox()` creates a long-running transaction that holds row locks on the entire batch of outbox entries for the full processing duration; the `SELECT FOR UPDATE SKIP LOCKED` in the `OutboxEntryRepository` is implemented as a native query but the `OutboxWorker` wraps it in `@Transactional` at the wrong boundary, meaning the SKIP LOCKED semantics are applied inside a transaction that was already opened by the outer `@Transactional`; and there is no `@Version` field on any aggregate that receives concurrent writes, which will cause silent last-write-wins data loss under concurrent load.

The single highest-risk decision that could derail the project is the `@Transactional` wrapping of the entire outbox batch processing loop (Phase 6, Section 4.3). This means every single event in the batch — potentially 100 events — shares one database transaction. A single consumer failure causes the entire batch to roll back. The PROCESSING status transition for all 100 entries is also held inside this transaction, which means every event row is locked for the full batch duration. Under load with a slow consumer, this will cause lock contention visible as latency spikes on meter reading submissions that are also trying to acquire connections from the same pool.

The single most overengineered component for MVP is the full event-driven snapshot invalidation pipeline. In V1, profitability is explicitly stated as on-demand calculation (Phase 6, Section 3.6 footnote: "In V1, profitability is calculated on-demand"). The `profitability_snapshots` table, the `ProfitabilityEventConsumer`, the ShedLock per-property dynamic key, and the `invalidated_at` column management add approximately 3-4 weeks of development to V1 for zero user benefit since every query recalculates anyway.

The single most dangerous underengineering is the complete absence of `@Version` (optimistic locking) on all aggregates. Phase 1 explicitly listed "Concurrency control — if two sessions submit a meter reading for the same meter simultaneously, which wins?" as Missing Requirement 13. Phase 2 explicitly deferred optimistic locking to "post-MVP" in Section 14. The current `SELECT FOR UPDATE` on `MeterChain` in the reading flow is the right instinct, but without a `@Version` field on `MeterChainJpaEntity`, Hibernate will not detect the stale-entity scenario where an aggregate is loaded, modified, and saved after another transaction has already committed a change to the same row — a scenario that will occur in production under any moderate load.

---

## 2. Strong Points

**SP-01: GIST exclusion constraints for tariff and fixed cost overlap prevention**
- What: Phase 4 Sections 2.3 and 2.4 define `excl_utility_tariffs_no_overlap` and `excl_fixed_cost_periods_no_overlap` using PostgreSQL GIST constraints with `daterange` and `&&` operators.
- Why it matters: Without these constraints, two concurrent tariff creation requests could both pass the application-layer "no open tariff" check and insert overlapping periods. The GIST constraint is the last line of defense at the DB level. These are correctly noted as Flyway-only and cannot be generated by Hibernate, which demonstrates correct understanding of ORM limitations.
- Evidence: Phase 4 Section 2.3: `EXCLUDE USING gist (property_id WITH =, utility_type WITH =, daterange(valid_from, COALESCE(valid_to, '9999-12-31'::date), '[)') WITH &&)`.

**SP-02: Transactional outbox with `@TransactionalEventListener(phase = BEFORE_COMMIT)`**
- What: Phase 6 Section 3.1 correctly uses `BEFORE_COMMIT` phase for the outbox listener, ensuring the outbox entry is written in the same ACID transaction as the domain state change.
- Why it matters: `AFTER_COMMIT` would write the outbox entry in a separate transaction after the business commit. If the application crashes between commit and outbox write, the event is permanently lost. `BEFORE_COMMIT` is the correct phase for guaranteed-at-least-once event delivery from a single PostgreSQL instance.
- Evidence: Phase 6 Section 3.1 design principle: "Domain event listeners annotated with `@TransactionalEventListener(phase = BEFORE_COMMIT)` write an `OutboxEntry` into `shared.outbox_events` in the same ACID transaction."

**SP-03: Refresh token family invalidation on reuse detection**
- What: Phase 5 Section 1.4 implements full token family revocation when a used or revoked refresh token is presented.
- Why it matters: Simple refresh token rotation without family revocation allows an attacker who steals a token to keep refreshing indefinitely — the victim's attempt to use the rotated token goes undetected because both the attacker and victim are using different valid tokens in the same family chain. Family revocation forces re-authentication for all parties when reuse is detected.
- Evidence: Phase 5 Section 1.4 Step 5: "Revoke entire token family: `UPDATE identity.refresh_tokens SET revoked_at = now() WHERE family_id = :familyId AND revoked_at IS NULL`."

**SP-04: 404 instead of 403 for unauthorized resource access**
- What: Phase 3 Section 3.3 specifies `ResourceNotFoundException` (404) for foreign resource access by a USER.
- Why it matters: Returning 403 on a valid UUID that belongs to another user confirms the resource exists, enabling IDOR enumeration attacks. An attacker who receives 403 knows the property ID is valid and can proceed to attempt other attacks. 404 leaks no information about resource existence.
- Evidence: Phase 3 Section 3.3: "`PropertyAuthorizationService.verifyAccess()` throws `ResourceNotFoundException` (404) for foreign resources — never 403."

**SP-05: Immutable MeterReading entities with corrections as new rows**
- What: Phase 4 Section 2.3 marks `meter_readings` as "NEVER updated or deleted after creation" and uses `@Immutable` in JPA entity comments.
- Why it matters: Mutable readings would allow retroactive data manipulation that destroys the audit trail for a financial system. The correction model (new rows) preserves the complete history of all readings including incorrect ones.
- Evidence: Phase 4 Section 2.3: "Records are NEVER updated or deleted after creation. Corrections are new records (application policy enforced by @Immutable in JPA)."

**SP-06: All monetary amounts as `NUMERIC`, explicit `CalculationScale` constants**
- What: Phase 7 Section 1.6 defines `CalculationScale` with named constants (`READING = 6`, `INTERMEDIATE = 6`, `DAY_FRACTION = 10`, `STORAGE = 2`). Phase 7 Section 1.2 explicitly forbids `divide()` without scale.
- Why it matters: A single `BigDecimal.divide(divisor)` call without scale on a non-terminating decimal (e.g., 1/3 of a month's fixed cost) throws `ArithmeticException` at runtime. Centralizing scale constants prevents the inconsistency that accumulates when different developers use ad-hoc scale values.
- Evidence: Phase 7 Section 1.2: "FORBIDDEN — throws `ArithmeticException` on 1/3, 1/7, etc.: `BigDecimal fraction = numerator.divide(denominator);`"

**SP-07: No cross-module database foreign keys**
- What: Phase 4 Section 1 establishes the rule that all cross-schema references are plain UUID columns with no `REFERENCES` constraint.
- Why it matters: Cross-schema FK constraints create coupling that prevents future microservice extraction without schema surgery. UUID-only references are the correct pattern for a modular monolith designed for future service extraction.
- Evidence: Phase 4 Section 1: "No FOREIGN KEY constraints cross schema boundaries."

**SP-08: `SELECT FOR UPDATE` on MeterChain for concurrent write protection**
- What: Phase 6 Section 3.1 Step 6 specifies `MeterChainRepository.findByIdForUpdate(meterChainId)` before any state-changing operation on the meter chain.
- Why it matters: Without a row-level lock on the MeterChain, two concurrent reading submissions for the same meter chain could both pass the monotonicity check with the same `previousReadingValue`, resulting in two readings with inconsistent ordering.
- Evidence: Phase 6 Section 3.1 Step 6: "`MeterChainRepository.findByIdForUpdate(meterChainId)` — `SELECT FOR UPDATE` on `metering.meter_chains` row."

**SP-09: Argon2id for password hashing with explicit cost parameters**
- What: Phase 3 Section 1 specifies `Argon2PasswordEncoder` with configurable memory cost, time cost, and parallelism.
- Why it matters: Argon2id is memory-hard, defeating GPU-based brute force attacks that can crack bcrypt hashes in milliseconds on modern hardware. The cost parameters are configurable, allowing future increases as hardware improves.
- Evidence: Phase 3 Section 1: "Argon2id is the winner of the Password Hashing Competition and is resistant to GPU and side-channel attacks."

**SP-10: Covering indexes for hot calculation paths**
- What: Phase 4 Section 4 defines `ix_meter_readings_chain_date_covering` with `INCLUDE (reading_value)` and `ix_fixed_cost_periods_profitability` with `INCLUDE (amount_per_month, currency_code)`.
- Why it matters: The profitability calculation hot path reads `reading_date` and `reading_value` for all readings in a period. Without the `INCLUDE` clause, PostgreSQL must fetch the heap page for every row in the index scan, turning a sequential index scan into random I/O. These covering indexes allow index-only scans that satisfy NFR-001.
- Evidence: Phase 4 Section 4 comments: "covering index for profitability calculation — avoids heap fetch."

**SP-11: `open-in-view: false` explicitly configured**
- What: Phase 8 Section 1.2 sets `spring.jpa.open-in-view: false` in `application.yml`.
- Why it matters: Spring Boot's default `open-in-view=true` keeps a Hibernate session (and a database connection) open for the entire HTTP request lifecycle including view rendering. With `open-in-view=true`, lazy-loaded associations in response DTOs silently trigger additional SQL queries in the controller layer, outside `@Transactional` boundaries, making transaction scope unpredictable. Disabling it enforces explicit fetch strategies.
- Evidence: Phase 8 Section 1.2: `jpa.open-in-view: false  # Prevents N+1 lazy-load issues across HTTP threads`.

**SP-12: Virtual threads enabled without reactive programming**
- What: Phase 3 Section 1 enables `spring.threads.virtual.enabled=true` for Tomcat's request handling thread pool.
- Why it matters: The domain logic is sequential and I/O-bound (PostgreSQL queries, S3 calls). Virtual threads give Loom-based concurrency (millions of lightweight threads) without the callback complexity of WebFlux or the learning curve of reactive streams. This is architecturally correct for this use case.
- Evidence: Phase 3 Section 1: "Virtual threads allow the Tomcat thread pool to scale to tens of thousands of concurrent requests without the complexity of reactive programming."

---

## 3. Weak Points — Genuine Problems

**WP-01: `@Transactional` on `OutboxWorker.processOutbox()` creates a long-running batch transaction**
- Severity: CRITICAL
- Phase: Phase 6, Section 4.3
- Problem: `OutboxWorker.processOutbox()` is annotated `@Transactional` (Phase 6 line 1048). The method fetches up to 100 events, then iterates processing each one. The `@Transactional` annotation wraps the entire loop. This means:
  1. The `FOR UPDATE SKIP LOCKED` query acquires row locks on up to 100 `outbox_events` rows at the start of the transaction.
  2. Those locks are held for the entire duration of processing all 100 events.
  3. Each `dispatcher.dispatch(entry)` call (which calls `ProfitabilityEventConsumer`, which opens its own `@Transactional` method) creates a nested transaction (REQUIRED propagation joins the outer transaction by default). The consumer's idempotency `INSERT` and snapshot `UPDATE` all happen inside the outer transaction.
  4. If any consumer throws an exception, the entire outer transaction rolls back — all 100 events revert to PENDING and none of `markSent()` or `scheduleNextRetry()` persists.
  5. A single failing event at position 1 causes 99 already-successfully-dispatched events to be reprocessed.
- Risk: In production, a slow consumer (e.g., a profitability calculation that takes 500ms) processing 100 events holds 100 row locks for 50 seconds. Any new meter reading submission that tries to fetch the same connection from HikariCP during that window will timeout waiting for the pool.
- Fix: Remove `@Transactional` from `processOutbox()`. Each event must be processed in its own transaction. The correct pattern uses a helper bean with `@Transactional(propagation = REQUIRES_NEW)`:

```java
// DO NOT annotate processOutbox with @Transactional
@Scheduled(fixedDelay = 1000)
@SchedulerLock(name = "outbox-worker", lockAtMostFor = "PT30S", lockAtLeastFor = "PT1S")
public void processOutbox() {
    List<OutboxEntry> entries = outboxEventTransactionalHelper.fetchDispatchable(Instant.now());
    for (OutboxEntry entry : entries) {
        outboxEventTransactionalHelper.processOneEvent(entry.getId());
    }
}

@Service
public class OutboxEventTransactionalHelper {

    @Transactional(readOnly = true)
    public List<UUID> fetchDispatchable(Instant now) {
        // Returns only IDs to minimize lock scope
        return repository.findDispatchableIds(now);
    }

    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void processOneEvent(UUID entryId) {
        OutboxEntry entry = repository.findByIdForUpdate(entryId)
            .orElseThrow(); // Re-fetch with FOR UPDATE in its own transaction
        try {
            dispatcher.dispatch(entry);
            entry.markSent();
        } catch (Exception ex) {
            entry.scheduleNextRetry(ex.getMessage());
        }
        repository.save(entry);
    }
}
```

---

**WP-02: `SELECT FOR UPDATE SKIP LOCKED` semantics are broken inside the outer `@Transactional`**
- Severity: CRITICAL
- Phase: Phase 6, Section 4.2 (OutboxEntryRepository)
- Problem: The native query uses `FOR UPDATE SKIP LOCKED`. This is correct for multi-instance concurrent processing. However, because `processOutbox()` is `@Transactional`, the `SKIP LOCKED` query runs inside an already-open transaction. In V1 with ShedLock preventing concurrent workers, this is merely wasteful. But Phase 6 explicitly states "In V2 it publishes them to RabbitMQ exchanges" and the repository comment says "FOR UPDATE SKIP LOCKED ensures multiple worker instances (V2) do not double-process." If ShedLock ever fails or a second ECS task starts processing before the lock is acquired, both workers execute the same `FOR UPDATE SKIP LOCKED` query within the same outer transaction isolation — this does not provide the skip semantics correctly because the lock acquisition happens at the wrong transaction boundary.
- Risk: In V2 with multiple ECS tasks, the outbox worker will not prevent double-processing even with `SKIP LOCKED` because the outer transaction boundary wraps the entire batch. The `SKIP LOCKED` needs to operate per-event at the inner transaction boundary to be effective.
- Fix: With the per-event transaction pattern from WP-01, the `findByIdForUpdate()` call within each `REQUIRES_NEW` transaction correctly acquires and releases the row lock per event. The batch fetch can use a non-locking query to get IDs only.

---

**WP-03: No `@Version` field on any aggregate root**
- Severity: CRITICAL
- Phase: Phase 2 Section 14 (explicitly deferred), Phase 4 (absent from all JPA entity descriptions)
- Problem: No JPA entity in the design includes `@Version`. Without it:
  1. Hibernate uses no optimistic locking. Two threads can load the same `MeterChainJpaEntity`, both modify it, and both save it — the second save silently overwrites the first.
  2. The `SELECT FOR UPDATE` in the meter reading flow acquires a pessimistic lock only for the duration of that transaction. If a non-reading-submission path (e.g., a hypothetical admin correction) loads the entity without `FOR UPDATE`, it bypasses the lock entirely.
  3. There is no mechanism to detect stale entity states that would indicate a developer missed a locking call.
- Risk: Under concurrent load (even just 2 simultaneous requests from the same user's browser), meter readings can be silently lost, meter replacement state can be corrupted, and tariff period closure can overwrite a concurrent tariff change. Phase 1 explicitly listed this as Missing Requirement 13 — it was not resolved in any subsequent phase.
- Fix: Add `@Version` to all aggregate root JPA entities:

```java
// In MeterChainJpaEntity, UtilityTariffJpaEntity, FixedCostItemJpaEntity,
// ContractJpaEntity, PropertyJpaEntity, TenantJpaEntity

@Version
@Column(name = "version", nullable = false)
private Long version = 0L;
```

Add the corresponding column to all Flyway migration files:
```sql
-- Add to each aggregate root table
ALTER TABLE metering.meter_chains ADD COLUMN version BIGINT NOT NULL DEFAULT 0;
ALTER TABLE metering.utility_tariffs ADD COLUMN version BIGINT NOT NULL DEFAULT 0;
ALTER TABLE fixed_cost.fixed_cost_items ADD COLUMN version BIGINT NOT NULL DEFAULT 0;
ALTER TABLE contract.contracts ADD COLUMN version BIGINT NOT NULL DEFAULT 0;
ALTER TABLE property.properties ADD COLUMN version BIGINT NOT NULL DEFAULT 0;
ALTER TABLE occupancy.tenants ADD COLUMN version BIGINT NOT NULL DEFAULT 0;
```

---

**WP-04: `OutboxEntry` status transitions conflict with `@Immutable` intent**
- Severity: HIGH
- Phase: Phase 4 Section 2.8, Phase 6 Section 4.1
- Problem: Phase 4 Section 2.8 notes that `OutboxEntry` transitions through states `PENDING → PROCESSING → SENT` and `PENDING → FAILED`. The entity is clearly mutable. However, the Phase 4 notes on `meter_readings` reference `@Immutable` for enforcement of immutability at the JPA level. There is a conceptual risk that a developer annotates `OutboxEntry` with Hibernate's `@Immutable` by analogy with other entities in the design. If `@Immutable` is applied to `OutboxEntry`, Hibernate will silently discard all `UPDATE` operations — `markSent()`, `scheduleNextRetry()`, and all status transitions will appear to succeed in Java but will not persist to the database. The entity will remain PENDING forever.
- Risk: Silent failure of all outbox event processing. All events accumulate in PENDING state. No error is thrown. The system appears functional but no cross-module events are ever dispatched.
- Fix: Explicitly document and enforce that `OutboxEntry` must NOT be annotated with `@Immutable`. Add a comment to the entity class:

```java
// NOTE: OutboxEntry is explicitly NOT @Immutable.
// It transitions through PENDING -> PROCESSING -> SENT | FAILED.
// Applying @Immutable would silently discard all status updates.
// Compare with MeterReadingJpaEntity which IS @Immutable.
@Entity
@Table(name = "outbox_events", schema = "shared")
public class OutboxEntry {
```

---

**WP-05: `@OneToMany` cascade semantics on `MeterChain` → `MeterReading` risk**
- Severity: HIGH
- Phase: Phase 4 Section 2.3 (JPA entity mapping), Phase 2 Section 4.1
- Problem: `MeterReading` is explicitly immutable. If the JPA mapping of `MeterChain` to its `MeterReading` collection uses `cascade = ALL` with `orphanRemoval = true`, Hibernate will attempt to delete readings that are removed from the in-memory collection. This is the default "convenient" cascade when developers write `@OneToMany` without thinking. The Phase 3/4 documents describe the aggregate but do not specify the exact cascade configuration. Given that `MeterReading` should never be deleted, `orphanRemoval = true` is a correctness trap.
- Risk: A developer loading a `MeterChain`, calling `chain.getReadings().remove(index)` for any reason (e.g., to filter for display), and then saving the aggregate would permanently delete an immutable financial record from the database.
- Fix: The `MeterReading` collection must use cascade that does NOT include `REMOVE` and must explicitly disable `orphanRemoval`:

```java
// In MeterChainJpaEntity
@OneToMany(mappedBy = "meterChain",
           cascade = {CascadeType.PERSIST, CascadeType.MERGE},
           orphanRemoval = false,   // NEVER true for immutable financial records
           fetch = FetchType.LAZY)
private List<MeterReadingJpaEntity> readings = new ArrayList<>();
```

Additionally, `MeterReadingJpaEntity` should use Hibernate's `@Immutable` to make the protection explicit:

```java
@Entity
@Immutable  // Hibernate will throw if any UPDATE is attempted
@Table(name = "meter_readings", schema = "metering")
public class MeterReadingJpaEntity {
```

---

**WP-06: `BigDecimal.divide()` scale not verified in `Money.multiply()` intermediate accumulation**
- Severity: HIGH
- Phase: Phase 7 Section 1.5
- Problem: `Money.multiply(BigDecimal factor)` in Phase 7 Section 1.5 does:
```java
BigDecimal product = this.amount.multiply(factor)
                                .setScale(2, RoundingMode.HALF_UP);
return new Money(product, this.currencyCode);
```
The `this.amount` in `Money` is always at scale 2 (enforced by the constructor). The `factor` is intended to be a day-count fraction at scale 10. The intermediate `multiply()` is correct. But the immediate `setScale(2, ...)` on the result means intermediate monetary calculations that should stay at 6dp precision are immediately rounded to 2dp after every multiplication. For example: `Money(2500.00 PLN).multiply(0.0666666667)` = `166.666667 PLN` rounded to `166.67 PLN`. If this intermediate result is then multiplied again (e.g., for a multi-month prorating), the accumulated rounding error from premature 2dp rounding will be incorrect.
- Risk: Pro-rated income calculations where multiply is called multiple times in sequence will accumulate rounding error. For a property with 5 partial months at non-integer daily rates, the total error can reach several PLN, which is unacceptable for a financial system.
- Fix: `Money` needs a parallel `PreciseMoney` for intermediate calculations (Phase 3 already defined `PreciseAmount` but it is disconnected from `Money`). The `multiply()` on `Money` should return a `PreciseMoney` or use a separate method for intermediate calculations:

```java
/**
 * Multiply this Money by a factor, keeping intermediate precision at 6dp.
 * Use this for intermediate calculations. Call .toStorageMoney() at final output boundary.
 */
public PreciseAmount multiplyPrecise(BigDecimal factor) {
    BigDecimal product = this.amount.multiply(factor)
                                    .setScale(CalculationScale.INTERMEDIATE,
                                              CalculationScale.ROUNDING);
    return new PreciseAmount(product, this.currencyCode);
}
```

---

**WP-07: JWT filter does not validate `iss` and `aud` claims**
- Severity: HIGH
- Phase: Phase 5 Section 2, Phase 5 Section 3
- Problem: The JWT design in Phase 5 Section 2 includes `iss: "pms-api"` and `aud: "pms-client"` claims. The `SecurityConfig` in Phase 5 Section 3 installs a `JwtAuthenticationFilter` that validates signature and expiry. However, the filter specification does not mention validating `iss` or `aud`. Without validating `iss`, a token signed by a different service using the same public key (or a future microservice using a shared key pair in V2) could be accepted as valid by the PMS API. Without validating `aud`, a token issued for a different audience (e.g., an internal admin tool in V2) is accepted by the user-facing API.
- Risk: In V2 with multiple services sharing the RS256 public key, tokens issued for the admin service can be replayed against the user API. This is a privilege escalation vector.
- Fix: Add explicit claim validation in `JwtVerifier`:

```java
JWTClaimsSet claims = signedJWT.getJWTClaimsSet();

// Validate issuer
if (!"pms-api".equals(claims.getIssuer())) {
    throw new JwtValidationException("Invalid issuer: " + claims.getIssuer());
}

// Validate audience
if (!claims.getAudience().contains("pms-client")) {
    throw new JwtValidationException("Invalid audience: " + claims.getAudience());
}

// Validate algorithm — explicitly reject 'none' and 'HS256'
JWSHeader header = signedJWT.getHeader();
if (!(header.getAlgorithm().equals(JWSAlgorithm.RS256))) {
    throw new JwtValidationException("Unsupported algorithm: " + header.getAlgorithm());
}
```

---

**WP-08: HikariCP not configured for RDS Multi-AZ failover window**
- Severity: HIGH
- Phase: Phase 8 Sections 1.2 (staging/prod YAML), Phase 9 Risk RR-03
- Problem: The `application-staging.yml` configures `connection-timeout: 5000` (5 seconds). The `application-prod.yml` also has `connection-timeout: 5000`. Phase 9 RR-03 acknowledges that RDS Multi-AZ failover takes 30–90 seconds and lists `connection-timeout=30000` as a mitigation. However, the actual YAML files in Phase 8 use `connection-timeout: 5000`, not `30000`. There is also no `keepalive-time` configured in the staging YAML (present in the Phase 9 description but missing from Phase 8 YAML). The `initialization-fail-timeout=-1` mentioned in RR-03 is also absent.
- Risk: During RDS failover, HikariCP's 5-second connection timeout means all pool acquisition attempts fail within 5 seconds. Each failed ECS task health check during the 30–90 second failover window could cause ECS to terminate healthy tasks and restart them, amplifying the outage duration.
- Fix: Update `application-prod.yml`:

```yaml
spring:
  datasource:
    hikari:
      connection-timeout: 30000         # 30s — covers RDS failover window
      keepalive-time: 60000             # Prevent stale connections during idle periods
      max-lifetime: 600000              # 10 minutes — rotate connections before RDS recycles
      idle-timeout: 300000              # 5 minutes
      initialization-fail-timeout: -1  # Don't fail startup if DB is briefly unavailable
      connection-test-query: SELECT 1   # Validate connection before handing to application
      validation-timeout: 5000          # 5s to validate — faster than full connection-timeout
```

---

**WP-09: Flyway schema history table location is ambiguous with 8 schemas**
- Severity: HIGH
- Phase: Phase 8 Section 6.3
- Problem: Phase 8 Section 6.3 shows the Flyway configuration with `schemas: identity,property,metering,fixed_cost,occupancy,contract,profitability,shared`. Flyway's default schema history table `flyway_schema_history` is placed in the first schema listed in the `schemas` property — in this case `identity`. This means the migration history for all 8 bounded contexts' schemas lives in `identity.flyway_schema_history`. When IdentityModule is extracted to a separate microservice in V2 with its own `identity` schema in a separate database, the flyway history for `metering`, `fixed_cost`, etc. is stranded in the `identity` schema of the old monolith database.
- Risk: V2 migration becomes a schema archaeology project. The history is not in a neutral location (`shared` or `public`) but in a bounded context schema that will be physically separated.
- Fix: Explicitly configure the schema history table to live in `shared`:

```yaml
spring:
  flyway:
    schemas: identity,property,metering,fixed_cost,occupancy,contract,profitability,shared
    default-schema: shared
    table: flyway_schema_history
    # This places flyway_schema_history in shared.flyway_schema_history
    # which is the correct neutral location for a modular monolith
```

---

**WP-10: `getReadings()` endpoint in `MeteringService` returns `List` with no pagination**
- Severity: HIGH
- Phase: Phase 3 Section 3.4
- Problem: Phase 3 Section 3.4 defines:
```java
@Transactional(readOnly = true)
public List<MeterReadingResponse> getReadings(UUID meterChainId, UUID requestingUserId,
                                               LocalDate from, LocalDate to) { ... }
```
The return type is `List<MeterReadingResponse>` with no `Pageable` parameter. A meter that has been recording daily readings for 5 years has 1,825 readings. Loading all of them into memory as JPA entities, mapping them to response DTOs, and serializing them as a JSON array in a single HTTP response will OOM the JVM on moderate usage. Phase 1 NFR-002 says "List endpoints must respond in < 500ms at p95 for datasets up to 10,000 records" — but 10,000 reading DTOs in a single response is an anti-pattern regardless of p95 latency.
- Risk: A user with 5 years of daily readings on 5 meters requests "all readings" (a common request for data export). The server loads 9,125 entities, maps them to DTOs, and creates a ~2MB JSON response. Under concurrent load, HikariCP connections are held for multiple seconds per request.
- Fix:

```java
@Transactional(readOnly = true)
public Page<MeterReadingResponse> getReadings(UUID meterChainId, UUID requestingUserId,
                                               LocalDate from, LocalDate to,
                                               Pageable pageable) {
    // pageable: default PageRequest.of(0, 50, Sort.by("readingDate").descending())
    return meterReadingRepository.findByMeterChainAndDateRange(
        meterChainId, from, to, pageable).map(mapper::toResponse);
}
```

Also apply pagination to: `listEquipment()` in `PropertyService`, `listTenants()` in `OccupancyService`, `listContracts()` in `ContractService`, and `listPeriods()` in `FixedCostService`.

---

**WP-11: Password encoder inconsistency between Phase 3 (Argon2) and Phase 5 (BCrypt)**
- Severity: HIGH
- Phase: Phase 3 Section 1, Phase 5 Section 1.1, Phase 5 Section 3
- Problem: Phase 3 Section 1 specifies: "Password hashing: Argon2 — `Argon2PasswordEncoder` from Spring Security." Phase 5 Section 1.1 Step 6 states: "Hash password: `BCryptPasswordEncoder(strength=12).encode(password)` [BCrypt is the constraint per technology specification; Argon2 would be preferred but Phase 3 specifies BCrypt(12)]." Phase 5 Section 3 defines `@Bean public BCryptPasswordEncoder passwordEncoder()`. These three documents contradict each other. Phase 3 says Argon2. Phase 5 says BCrypt citing Phase 3. The actual `SecurityConfig` bean returns BCrypt. Whatever is implemented, the inconsistency will cause confusion, and developers will implement whichever they read first.
- Risk: If both encoders are instantiated as beans (one for registration, another for login), password verification will always fail for all users because the hash format differs. If only BCrypt is used, the stated Argon2 security advantage is lost.
- Fix: Resolve the contradiction before Sprint 1. Recommended: use Argon2id as stated in Phase 3. Update Phase 5 SecurityConfig to:

```java
@Bean
public PasswordEncoder passwordEncoder() {
    // Argon2id — confirmed choice from Phase 3.
    // Parameters: memory=65536 KB, iterations=3, parallelism=1
    return new Argon2PasswordEncoder(65536, 3, 1, 32, 64);
}
```

---

**WP-12: `TariffPeriodClosureService` atomicity is not guaranteed by current design**
- Severity: HIGH
- Phase: Phase 6 Section 3.3, Phase 3 Section 3.4
- Problem: Phase 6 Section 3.3 Step 7 shows:
```
TariffPeriodClosureService.closeCurrentTariff(existingTariff, newValidFrom):
  UPDATE metering.utility_tariffs SET valid_to = :newValidFrom - 1 day
  WHERE id = :existingTariffId
```
And Step 8:
```
New UtilityTariff aggregate created and saved:
  INSERT INTO metering.utility_tariffs (id, ...)
```
These are two separate operations. If they are in the same `@Transactional` method (which is implied but not guaranteed), they are atomic. However, if two concurrent tariff creation requests for the same `(propertyId, utilityType)` both execute Step 5 (`SELECT * ... WHERE valid_to IS NULL FOR UPDATE`) simultaneously, the `FOR UPDATE` on the open tariff row correctly serializes them. But the design does not specify what happens when there is NO existing open tariff (first tariff creation) — in that case there is no row to lock, and two concurrent `INSERT` operations for the same `(propertyId, utilityType)` with the same `validFrom` will race to the GIST constraint. The GIST constraint will reject the second one with a constraint violation, but the error message will be a raw database constraint error, not a meaningful domain error.
- Risk: First tariff creation for a property produces a raw PostgreSQL constraint violation error exposed to the API caller instead of a 409 Conflict with a meaningful error code.
- Fix: Add an explicit advisory lock or use `INSERT ... ON CONFLICT DO NOTHING` with a subsequent check for the first-tariff case. Ensure `TariffPeriodClosureService.createTariff()` is a single `@Transactional` method with both the close and insert operations:

```java
@Transactional
public UtilityTariff createTariff(UUID propertyId, UtilityType type,
                                   BigDecimal pricePerUnit, String currency,
                                   LocalDate validFrom) {
    // Lock the table-level advisory lock for (propertyId, utilityType) to prevent
    // concurrent first-tariff insertions racing to the GIST constraint
    jdbcTemplate.queryForObject(
        "SELECT pg_advisory_xact_lock(hashtext(?::text || ?::text))",
        Long.class, propertyId.toString(), type.name());

    Optional<UtilityTariff> existing = tariffRepo.findOpenTariff(propertyId, type);
    existing.ifPresent(t -> {
        t.closePeriod(validFrom.minusDays(1));
        tariffRepo.save(t);
    });

    UtilityTariff newTariff = UtilityTariff.create(propertyId, type, pricePerUnit,
                                                    currency, validFrom);
    return tariffRepo.save(newTariff);
}
```

---

**WP-13: `@EnableScheduling` and `@EnableSchedulerLock` placement not specified**
- Severity: MEDIUM
- Phase: Phase 6 Sections 4.3 and 8
- Problem: Phase 6 uses `@Scheduled` on `OutboxWorker` and `@SchedulerLock` for ShedLock. Both require configuration annotations: `@EnableScheduling` must be on a `@Configuration` class, and ShedLock requires `@EnableSchedulerLock(defaultLockAtMostFor = "PT30S")`. The design does not specify where these annotations live. In a modular monolith with 9 modules, there are two wrong choices: placing them on `PmsApplication.java` (the main class) couples the shared infrastructure concern to the entry point class, and placing them on module-specific configs creates confusion about which module "owns" the scheduler. Additionally, if `@EnableScheduling` is placed on the wrong configuration class (e.g., one inside a module's `infrastructure` package that is excluded from component scanning), the scheduler simply will not start — silently.
- Risk: `OutboxWorker` never fires in production because `@EnableScheduling` was placed on a configuration class not loaded by the Spring context. All outbox events accumulate permanently as PENDING. No error is thrown.
- Fix: Create a dedicated `OutboxSchedulingConfiguration` in `com.pms.shared.outbox`:

```java
package com.pms.shared.outbox;

import net.javacrumbs.shedlock.spring.annotation.EnableSchedulerLock;
import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;

@Configuration
@EnableScheduling
@EnableSchedulerLock(defaultLockAtMostFor = "PT30S")
public class OutboxSchedulingConfiguration {
    // Intentionally empty — annotations are the entire purpose of this class.
    // Placed in com.pms.shared.outbox so ownership is unambiguous.
}
```

---

**WP-14: `Money` value object `@Embeddable` mapping not specified**
- Severity: MEDIUM
- Phase: Phase 7 Section 1.5, Phase 4 (all entity definitions)
- Problem: `Money(BigDecimal amount, String currencyCode)` appears in virtually every domain aggregate (contracts, tariffs, fixed costs, equipment). Phase 7 defines `Money` as a Java record. Phase 4 defines the database columns as `monthly_income_amount NUMERIC(20,2)` and `currency_code CHAR(3)` as separate columns. There is no specification for how the `Money` value object maps to JPA — whether as `@Embeddable`, or whether each entity maps the two fields manually. If each entity maps them manually, every entity needs its own `MonetaryAmount` → `Money` conversion logic. If `@Embeddable` is used, the column name override conventions must be specified (Hibernate defaults to `amount` and `currencyCode` which will collide if multiple `Money` fields exist in one entity).
- Risk: Developers will independently choose different mapping strategies. Some entities will use `@Embeddable Money`, others will use flat columns. The mapper layer will be inconsistent, and refactoring will be needed before V2.
- Fix: Specify `Money` as `@Embeddable` with explicit `@AttributeOverride` conventions:

```java
@Embeddable
public class MoneyEmbeddable {
    @Column(nullable = false, precision = 20, scale = 2)
    private BigDecimal amount;

    @Column(nullable = false, length = 3)
    private String currencyCode;
}

// In ContractJpaEntity:
@Embedded
@AttributeOverrides({
    @AttributeOverride(name = "amount",
                       column = @Column(name = "monthly_income_amount")),
    @AttributeOverride(name = "currencyCode",
                       column = @Column(name = "currency_code"))
})
private MoneyEmbeddable monthlyIncome;
```

---

**WP-15: CORS configuration allows staging origins in production profile**
- Severity: MEDIUM
- Phase: Phase 5 Section 3 (SecurityConfig), Phase 5 Section 10
- Problem: `SecurityConfig.corsConfigurationSource()` uses `securityProperties.getAllowedOrigins()` loaded from configuration. Phase 5 Section 10 states "explicit allowed origins from configuration — never wildcard in production." However, the `application-prod.yml` in Phase 8 Section 1.2 does not contain a `security.allowed-origins` key. This means the CORS allowed origins for production are either not configured (defaulting to no allowed origins, breaking the frontend) or are inherited from a base configuration that may include development or staging origins. There is no specification of what `SecurityProperties.getAllowedOrigins()` returns when the property is absent.
- Risk: Either the production API rejects all cross-origin requests (the frontend stops working), or development/staging origins are included in the production CORS whitelist (a deployed attacker from the staging domain can make authenticated requests to production).
- Fix: Add explicit allowed origins to `application-prod.yml`:

```yaml
security:
  allowed-origins:
    - "https://app.yourdomain.com"    # Production frontend only
    # Never include staging or localhost origins in production profile
```

And fail fast if the property is empty in production:
```java
@Bean
public CorsConfigurationSource corsConfigurationSource() {
    List<String> origins = securityProperties.getAllowedOrigins();
    if (origins == null || origins.isEmpty()) {
        throw new IllegalStateException(
            "security.allowed-origins must be configured — cannot start with empty CORS whitelist");
    }
    // ...
}
```

---

**WP-16: `RefreshToken.expires_at` set to 30 days in Phase 5 vs 7 days in Phase 1/Phase 3**
- Severity: MEDIUM
- Phase: Phase 1 FR-004, Phase 3 Section 3.2, Phase 5 Section 1.3
- Problem: Phase 1 FR-004 specifies "refresh token (7-day TTL)." Phase 3 Section 3.2 states "Refresh token: 7-day expiry." Phase 5 Section 1.3 Step 11 inserts: `now() + interval '30 days'`. Phase 5 Section 1.4 Step 10 also inserts: `now() + interval '30 days'`. The memory file (MEMORY.md) says "refresh token 7 days." Three documents say 7 days; two documents say 30 days. The actual SQL that will be implemented is in Phase 5 where the code is written.
- Risk: A user who loses their device has a 30-day window where a stolen refresh token remains valid instead of 7 days. This increases the blast radius of a token theft significantly. Alternatively, if someone implements 7 days based on Phase 1 intent, the inconsistency causes test failures and user-reported session expirations.
- Fix: Resolve the contradiction in a single authoritative constant before Sprint 1:

```java
// In application.yml — single source of truth:
security:
  refresh-token:
    ttl-days: 7    # Authoritative value; Phase 5 SQL must use this property

// In AuthService:
Duration ttl = Duration.ofDays(securityProperties.getRefreshToken().getTtlDays());
Instant expiresAt = Instant.now().plus(ttl);
```

---

**WP-17: `getListEquipment()` returns `List`, not `Page` — missing pagination pattern**
- Severity: MEDIUM
- Phase: Phase 3 Section 3.3
- Problem: Phase 3 Section 3.3 defines `public List<EquipmentResponse> listEquipment(UUID propertyId, UUID requestingUserId)` with no pagination. This is the same pattern as WP-10 for readings, applied to equipment. While a single property is unlikely to have thousands of equipment items, the inconsistency in pagination strategy will confuse API consumers who expect all list endpoints to be paginated per Phase 1 NFR-002.
- Risk: API contract inconsistency. Some endpoints return `Page<T>` with metadata (total, page, size), others return raw `List<T>`. Frontend clients must handle both formats differently. Future pagination cannot be added to a `List<T>` endpoint without breaking the API contract.
- Fix: All list endpoints must return `Page<T>` with `Pageable` input, even if the practical page size is large. Use a consistent pattern across all modules.

---

**WP-18: Refresh token is not invalidated on `SELECT FOR UPDATE` — race condition window**
- Severity: MEDIUM
- Phase: Phase 5 Section 1.4
- Problem: Phase 5 Section 1.4 Step 3 acquires `SELECT ... FOR UPDATE` on the refresh token row. Step 8 marks the token used. Step 10 inserts the new token. This is largely correct. However, Step 7 loads the user account (`SELECT id, email, role, status FROM identity.user_accounts WHERE id = :userId`) without a `FOR UPDATE`. If a concurrent logout or password reset sets `revoked_at` on all tokens between Step 3 and Step 8, the old token row is locked but the revocation may race. More critically, the `family_id` column referenced throughout Phase 5 Section 1.4 is described as requiring "a Flyway migration V1.1" to add — but Phase 4 does not include this column in the `identity.refresh_tokens` table definition. The `family_id` column is missing from Phase 4 but required by Phase 5.
- Risk: Refresh token family revocation (the theft detection mechanism) cannot work without `family_id` in the schema. Phase 5's theft detection code references a column that does not exist in Phase 4's DDL.
- Fix: Add `family_id` to Phase 4's `identity.refresh_tokens` DDL and ensure it is part of `V1__create_identity_schema.sql`, not a separate migration added as an afterthought:

```sql
CREATE TABLE identity.refresh_tokens (
    id           UUID         NOT NULL DEFAULT gen_random_uuid(),
    user_id      UUID         NOT NULL,
    token_hash   VARCHAR(255) NOT NULL,
    family_id    UUID         NOT NULL,   -- MISSING from Phase 4; required by Phase 5
    expires_at   TIMESTAMPTZ  NOT NULL,
    revoked_at   TIMESTAMPTZ  NULL,
    used_at      TIMESTAMPTZ  NULL,       -- ALSO MISSING from Phase 4; required by Phase 5
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    ...
);
```

---

## 4. Overengineering Risks for MVP

**OE-01: Full profitability snapshot invalidation pipeline**
- What was designed: Phase 6 Section 3.6 describes a `ProfitabilityEventConsumer` that listens for 6 event types, marks `profitability_snapshots.invalidated_at`, triggers `ProfitabilityRecalcWorker`, acquires per-property ShedLock with dynamic key names, and upserts snapshot records. Phase 7 Section 10 defines the `profitability_snapshots` table with 15+ columns including `calculation_inputs` JSONB.
- Why it's premature: Phase 6 Section 3.6 explicitly states "In V1, profitability is calculated on-demand." The snapshot table "exists but is not actively refreshed by a background job until V2." So the entire `ProfitabilityEventConsumer` snapshot invalidation flow, the dynamic ShedLock per propertyId, and the `profitability_snapshots` table structure are V2 features being built as V1 infrastructure. At 50 users, on-demand calculation of one property over 12 months takes under 500ms — there is no performance problem to solve.
- Simpler MVP alternative: Remove `ProfitabilityEventConsumer` entirely. Keep only the on-demand `ProfitabilityCalculationService`. Create the `profitability_snapshots` table as an empty placeholder (V1 never writes to it). Add a `calculated_at` and `data_quality` field to the profitability API response so the client knows the result was just computed.
- When to re-introduce: When P95 latency of `GET /profitability` exceeds 1 second in production, or when user count exceeds 200 and the calculation load is measurable in CloudWatch.

---

**OE-02: Full Spring Modulith + ArchUnit dual enforcement**
- What was designed: Phase 3 Section 2 specifies both ArchUnit `ModuleBoundaryTest.java` (with custom `@ArchTest` rules for cross-module access) AND `spring-modulith-core` with `@ApplicationModule` annotations on `package-info.java`. These two mechanisms enforce the same boundaries — ArchUnit at test time, Spring Modulith at test time and runtime.
- Why it's premature: For a 2-developer team building V1, the overhead of maintaining both Spring Modulith module descriptors and ArchUnit rules doubles the boundary enforcement maintenance cost. When a new cross-module service interface is legitimately added, both systems must be updated. ArchUnit alone is sufficient for MVP because it runs in CI, provides readable failure messages, and requires no additional framework integration.
- Simpler MVP alternative: Use ArchUnit only for Phase 1. Add Spring Modulith when a third module is extracted and automated documentation generation becomes valuable.
- Trade-off: Spring Modulith's `ApplicationModule` generates living architecture documentation from annotations. This is valuable but not essential for 2 developers who know the codebase.
- When to re-introduce: When the team exceeds 4 developers and documentation of module boundaries becomes a communication tool rather than an enforcement mechanism.

---

**OE-03: 5-level exponential backoff retry with dead-letter tracking**
- What was designed: Phase 6 Section 4.1 implements 5 retry attempts with exponential backoff (1s, 2s, 4s, 8s, 16s), `FAILED` status after retry exhaustion, a `checkDeadLetterThreshold()` that alerts at 10 failed events, and persistent tracking of `last_error`, `failed_at`, and `next_retry_at`.
- Why it's premature: For MVP with 50 users, the event consumers call in-process services (profitability invalidation, audit writes) — these fail only on transient DB errors. A 3-retry strategy with a fixed 5-second delay is sufficient for MVP. The exponential backoff infrastructure (the `Math.pow(2, retryCount)` calculation, the `next_retry_at` column, and the dead-letter threshold counter) add code complexity without solving a real problem at 50 users.
- Simpler MVP alternative: 3 retries with 5-second fixed delay. If all 3 fail, log an ERROR with the full payload and alert via CloudWatch. An admin can manually re-trigger via a simple endpoint.
- Trade-off: Losing sophisticated backoff means more alert noise during transient DB outages. Acceptable for MVP.
- When to re-introduce: When the first external consumer (email service, webhook) is added and network retries with true exponential backoff become necessary.

---

**OE-04: 9-section post-mortem process for a 2-developer team**
- What was designed: Phase 9 Section 9 describes a full incident response and post-mortem process with 5 severity levels, PagerDuty escalation chains, acknowledgement SLAs by severity, and a 9-section post-mortem template.
- Why it's premature: A 2-developer team does not need a 9-section blameless post-mortem template with action item owners. The overhead of the process exceeds the benefit for a team where both developers were involved in every incident.
- Simpler MVP alternative: A 5-question post-mortem format: What happened? Why? Who was affected? What are we doing to prevent recurrence? When will those actions be done?
- When to re-introduce: When the first on-call rotation includes people who were not part of the incident investigation, requiring documented handoffs.

---

**OE-05: Cross-Region S3 Replication and S3 lifecycle rules**
- What was designed: Phase 8 Section 4.6 specifies S3 versioning, lifecycle rules transitioning to Standard-IA after 30 days and Glacier after 90 days, and notes for cross-region replication. Phase 7 discusses orphan cleanup with S3 lifecycle rules as backup.
- Why it's premature: At MVP with 50 users, S3 storage costs are effectively zero. Adding S3 lifecycle rules, versioning, and cross-region replication adds approximately 2 days of AWS configuration and increases operational complexity. S3 already provides 99.999999999% durability in a single region with no versioning.
- Simpler MVP alternative: Single S3 bucket, no lifecycle rules, no versioning, no replication. Add lifecycle rules when S3 costs appear in AWS billing reports.
- When to re-introduce: When monthly S3 storage cost exceeds $20, or when regulatory requirements mandate geo-redundant storage.

---

**OE-06: Full 5-row CloudWatch dashboard with 20+ alarm definitions**
- What was designed: Phase 9 Section 4 defines 23 CloudWatch alarms, a 5-row dashboard with 20 panels, and a Lambda-based alert router that enriches alerts with runbook links.
- Why it's premature: For MVP with 50 users, 23 CloudWatch alarms means roughly 23 potential false-positive pages during the inevitable MVP reliability issues. A Lambda alert router is infrastructure that itself can fail. Many of the alarms reference metrics that will not be instrumented yet (e.g., `pms.profitability.stale.ratio` requires the snapshot infrastructure).
- Simpler MVP alternative: 5 critical alarms only: (1) ECS task count < 1, (2) RDS connections = 0, (3) HTTP 5xx > 5% for 5 minutes, (4) JVM heap > 90%, (5) outbox pending > 500. Simple SNS → email delivery. Add alarms incrementally as their corresponding metrics are actually instrumented.
- When to re-introduce: When the team has validated all metrics are actually being emitted correctly in production, reducing false-positive alarm noise.

---

**OE-07: `EventVersion` field and event versioning strategy**
- What was designed: Phase 6 Section 6 describes an event versioning strategy with `eventVersion` integer field on all integration event payloads, planned upcasting strategy for breaking changes.
- Why it's premature: In V1 with one codebase and no external consumers, event schema versioning has zero value. The producer and consumer are the same deployment unit. Schema changes are coordinated by updating both sides in the same commit. Event versioning is only meaningful when there are independent deployment units consuming events asynchronously.
- Simpler MVP alternative: Include `eventVersion: 1` as a placeholder field but document explicitly that it is not validated or acted upon until V2. Add a TODO comment in `OutboxDispatcher`.
- When to re-introduce: When the first external consumer (separate deployment unit) appears, at which point the versioning strategy becomes a binding contract.

---

## 5. Underengineering Risks

**UE-01: No optimistic locking on MeterChain and other aggregates**
- What was underspecified: Phase 2 Section 14 explicitly listed "Optimistic locking strategy not defined" as an open question and deferred it to post-MVP. No `@Version` field appears in any entity definition across Phase 3 or Phase 4.
- Pain scenario: User A submits a meter reading at 14:00:00.001. User B submits a different reading for the same meter at 14:00:00.002. Both requests load the `MeterChainJpaEntity` (with the same previous reading value), both pass the monotonicity check, and both proceed to insert. The `SELECT FOR UPDATE` handles this correctly only if User B's transaction arrives AFTER User A's transaction commits. Under connection pool queuing and virtual thread scheduling, the arrival order of two simultaneous HTTP requests is non-deterministic. Without `@Version`, even a minor refactoring that accidentally removes the `FOR UPDATE` hint in a future code change will silently break correctness.
- Required addition before Sprint 1: `@Version Long version` field on all aggregate root JPA entities as specified in WP-03. Add `@ControllerAdvice` handling for `ObjectOptimisticLockingFailureException` → HTTP 409 with a `Retry-After: 1` header.

---

**UE-02: No `server.shutdown=graceful` configuration**
- What was underspecified: Neither `application.yml`, `application-staging.yml`, nor `application-prod.yml` in Phase 8 Section 1.2 includes `server.shutdown=graceful` or `spring.lifecycle.timeout-per-shutdown-phase`.
- Pain scenario: ECS initiates task replacement (rolling deploy or scale-in). ECS sends `SIGTERM` to the container. Spring Boot without graceful shutdown immediately closes the HTTP connector. In-progress profitability calculations that are 400ms into a 500ms computation are killed mid-execution. The incomplete response causes the ALB to log a 502 Bad Gateway. The client receives an error for a request that was almost complete.
- Required addition before Sprint 1:

```yaml
# In application.yml (base profile, applies to all environments)
server:
  shutdown: graceful

spring:
  lifecycle:
    timeout-per-shutdown-phase: 30s
    # 30s allows in-progress profitability calculations (< 2s per NFR-001) to complete,
    # plus connection drain from the ALB (typically 10-15s with deregistration_delay.timeout_seconds=10)
```

---

**UE-03: Testcontainers without `@DynamicPropertySource`**
- What was underspecified: Phase 3 Section 1 mentions Testcontainers for integration tests but Phase 8 Section 3.2 uses static environment variable injection (`SPRING_DATASOURCE_URL: jdbc:postgresql://localhost:5432/pms_test`) rather than Testcontainers-managed dynamic ports.
- Pain scenario: The integration test step in `ci.yml` (Phase 8 Section 3.2) runs PostgreSQL as a GitHub Actions service container on port 5432. The tests connect via hardcoded `localhost:5432`. In local development, if a developer has a local PostgreSQL already running on port 5432, the Testcontainers container either fails to start or binds to an ephemeral port while the test still connects to the local PostgreSQL. The test "passes" against the wrong database, creating ghost test passes.
- Required addition before Sprint 1: Use Testcontainers with `@DynamicPropertySource` for all integration tests:

```java
@SpringBootTest
@Testcontainers
class MeteringServiceIntegrationTest {

    @Container
    static PostgreSQLContainer<?> postgres =
        new PostgreSQLContainer<>("postgres:16-alpine")
            .withDatabaseName("pms_test")
            .withUsername("pms_test")
            .withPassword("pms_test");

    @DynamicPropertySource
    static void configureProperties(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", postgres::getJdbcUrl);
        registry.add("spring.datasource.username", postgres::getUsername);
        registry.add("spring.datasource.password", postgres::getPassword);
    }
}
```

---

**UE-04: `@SpringBootTest` scope for all integration tests will cause 10-minute CI runs**
- What was underspecified: Phase 3 Section 1 mentions Testcontainers but does not specify test slice strategy. Phase 8 Section 3.2 runs all integration tests with `@SpringBootTest`.
- Pain scenario: With 9 modules each having multiple integration test classes, and each `@SpringBootTest` loading the full Spring application context (all 9 modules, Flyway running all migrations, Hibernate validating all 8 schemas), context loading alone takes 15–20 seconds per test class. At 30 integration test classes, CI spends 7.5 minutes on context loading before any test logic runs. Phase 8 targets "under 20 minutes" for PR feedback — this is broken from day one.
- Required addition before Sprint 1: Use test slices for single-module tests:

```java
// For repository tests: only loads JPA infrastructure, not full context
@DataJpaTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Testcontainers
class MeterChainRepositoryTest {
    // Context loads in ~3s instead of ~20s
}

// For web layer tests: only loads Spring MVC, not JPA
@WebMvcTest(MeteringController.class)
class MeteringControllerTest {
    @MockBean MeteringService meteringService;
}

// Full context only for true end-to-end integration tests (1 per module)
@SpringBootTest
@Testcontainers
class MeteringModuleIntegrationTest {
    // One full context per module, not per test class
}
```

---

**UE-05: No transaction timeout on profitability calculation**
- What was underspecified: Phase 7 Section 6.3 defines `ProfitabilityCalculationService` with a `@Transactional(readOnly = true)` annotation but no timeout. Phase 9 SLO-03 targets < 2s for profitability calculations (NFR-001).
- Pain scenario: A user with 10 years of daily readings on 8 meters with 20 tariff changes requests a profitability report. The calculation loads 29,200 readings, processes 8 meter chains, and splits consumption across 20 tariff boundaries per meter. Under degraded DB performance (high latency during RDS failover), this query runs for 120 seconds, holding a read transaction and a HikariCP connection for the full duration. With 20 connections in the pool, 20 such requests in flight exhaust the pool.
- Required addition before Sprint 1:

```java
@Transactional(readOnly = true, timeout = 30) // 30 seconds maximum
public ProfitabilityReport calculate(UUID propertyId, LocalDate from, LocalDate to) {
    // Throws TransactionTimedOutException after 30s, releases connection
    // Maps to HTTP 503 Service Unavailable with Retry-After header
}
```

Add a `@ControllerAdvice` handler for `TransactionTimedOutException` → HTTP 503.

---

**UE-06: No explicit `@Validated` on `@Service` classes**
- What was underspecified: Phase 3 Section 3 specifies `@Valid` on controller method parameters. Phase 5 Section 1.1 describes `@Valid` in the controller layer. No phase document specifies `@Validated` on service classes.
- Pain scenario: An internal cross-module call (e.g., `ContractService.createContract()` called from a future batch import endpoint) bypasses the controller layer entirely and passes a `null` property ID. The service proceeds to call `PropertyAuthorizationService.verifyOwnership(null, userId)`, which queries the database with `WHERE property_id = null`, returns empty, throws a `ResourceNotFoundException`, and logs a confusing "property not found" error instead of the real issue (null input).
- Required addition before Sprint 1:

```java
@Service
@Validated  // Enables Bean Validation on method parameters and return values
public class ContractService {

    public ContractResponse createContract(
            @NotNull UUID propertyId,
            @NotNull UUID requestingUserId,
            @Valid CreateContractRequest req) {
        // Throws ConstraintViolationException on null before any business logic runs
    }
}
```

---

## 6. Data Consistency Risks

**DCR-01: MeterReading insertion race condition**
- Scenario: Two concurrent `POST /api/v1/meter-chains/{meterChainId}/readings` requests arrive within milliseconds of each other from the same user's browser (double-tap, network retry, or concurrent browser tabs).
- Trigger: Request A and Request B both call `MeteringService.recordReading()`. The `SELECT FOR UPDATE` on `meter_chains` (Step 6 of the flow) correctly serializes them at the `meter_chains` row level. Request B blocks until Request A commits. After Request A commits, Request B re-acquires the lock and re-validates. At this point, `activeMeter.lastReadingValue` correctly reflects Request A's inserted reading, and Request B's reading will correctly fail monotonicity if its value is lower, or be correctly accepted if it is higher.
- Current mitigation: The `SELECT FOR UPDATE` on `meter_chains` plus the `UNIQUE (meter_id, reading_date)` constraint provide correct serialization.
- Gap: The design correctly handles this case — the `SELECT FOR UPDATE` is the mechanism. However, the `findByIdForUpdate()` method must be implemented as a native query since Spring Data JPA's `@Lock(LockModeType.PESSIMISTIC_WRITE)` does not support `SKIP LOCKED` semantics and the standard `@Lock` annotation acquires a lock that may block (not skip). The Phase 6 design correctly uses native SQL, but the specific `findByIdForUpdate()` method for `MeterChain` is not shown — only the concept is described.
- Required fix: Ensure `MeterChainRepository.findByIdForUpdate()` is implemented as:

```java
@Query(value = "SELECT * FROM metering.meter_chains WHERE id = :id FOR UPDATE",
       nativeQuery = true)
Optional<MeterChainJpaEntity> findByIdForUpdate(@Param("id") UUID id);
```
This is NOT the same as `@Lock(LockModeType.PESSIMISTIC_WRITE)` on a JPQL query, which generates `SELECT ... FOR UPDATE` but without the ability to add hints and does not support all PostgreSQL lock syntax.

---

**DCR-02: TariffPeriodClosure atomicity under concurrent tariff creation**
- Scenario: Two users (unlikely but possible — same user, two browser tabs, both creating a tariff at the same moment) both submit `POST /api/v1/properties/{propertyId}/tariffs` with different `validFrom` dates.
- Trigger:
  1. Transaction A calls `findOpenTariff(propertyId, type) ... FOR UPDATE` and acquires a lock on the current open tariff row.
  2. Transaction B calls `findOpenTariff(propertyId, type) ... FOR UPDATE` and blocks waiting for Transaction A's lock.
  3. Transaction A closes the existing tariff (valid_to = newValidFrom_A - 1) and inserts Tariff A.
  4. Transaction A commits and releases the lock.
  5. Transaction B acquires the lock. But now the "open tariff" that Transaction B locked no longer has `valid_to IS NULL` — Transaction A set `valid_to`. The `findOpenTariff` query (`WHERE valid_to IS NULL FOR UPDATE`) returns nothing because the previously open tariff is now closed.
  6. Transaction B now inserts Tariff B with NO predecessor to close, creating a potential gap between Tariff A's end date and Tariff B's start date.
- Current mitigation: The GIST exclusion constraint will detect overlapping periods and reject one of the inserts. But the rejection happens as a raw constraint violation, not as a meaningful domain error.
- Gap: The error handling for the GIST constraint violation is not specified. A raw `PSQLException` with error code `23P01` (exclusion violation) will propagate to the `@RestController`, where the global `@ControllerAdvice` must map it to a 409 Conflict with a meaningful error code.
- Required fix: Add explicit handling in the global exception handler:

```java
@ExceptionHandler(DataIntegrityViolationException.class)
public ResponseEntity<ProblemDetail> handleDataIntegrityViolation(
        DataIntegrityViolationException ex) {
    Throwable cause = ex.getCause();
    if (cause instanceof PSQLException psql) {
        if ("23P01".equals(psql.getSQLState())) { // exclusion_violation
            ProblemDetail pd = ProblemDetail.forStatusAndDetail(
                HttpStatus.CONFLICT,
                "The specified period overlaps with an existing tariff or cost period.");
            pd.setProperty("errorCode", "PERIOD_OVERLAP");
            return ResponseEntity.status(409).body(pd);
        }
    }
    // ... other cases
}
```

---

**DCR-03: OutboxEntry status transition crash recovery**
- Scenario: `OutboxWorker` marks an event `PROCESSING`, calls `dispatcher.dispatch(entry)`, and the JVM crashes (OOM, ECS task termination) between the dispatch completion and the `repository.save(entry)` call that would set status to `SENT`.
- Trigger: An event is processing successfully. ECS receives a scale-in signal or OOM. The JVM terminates. The event row remains in `PROCESSING` status permanently.
- Current mitigation: Phase 6 Section 4.3 uses `@Transactional` on `processOutbox()` — but this is actually the wrong mitigation. If the transaction never commits (JVM crash), the row reverts to whatever state it was in before the transaction started (PENDING). This is correct for the crash recovery case if the transaction model is correct. However, if the crash happens AFTER the transaction commits the `PROCESSING` status update but before the consumer's own inner transaction commits, the event is stuck in `PROCESSING`.
- Gap: With the fix from WP-01 (per-event transactions using `REQUIRES_NEW`), each event's status transition is in its own transaction. If the JVM crashes between the status-set-to-PROCESSING transaction commit and the status-set-to-SENT transaction, the event stays PROCESSING. A recovery query that resets PROCESSING events older than `lockAtMostFor` (30 seconds) to PENDING must be included:

```java
// Add to OutboxWorker, scheduled separately at @Scheduled(fixedDelay = 60000)
@Transactional
public void recoverStuckEvents() {
    Instant stuckThreshold = Instant.now().minus(Duration.ofSeconds(35));
    repository.resetStuckProcessingEvents(stuckThreshold);
}
```

```java
// In OutboxEntryRepository:
@Modifying
@Query(value = """
    UPDATE shared.outbox_events
    SET status = 'PENDING', retry_count = retry_count + 1
    WHERE status = 'PROCESSING'
      AND created_at < :stuckThreshold
    """, nativeQuery = true)
int resetStuckProcessingEvents(@Param("stuckThreshold") Instant stuckThreshold);
```

---

**DCR-04: Profitability snapshot concurrent invalidation from multiple events**
- Scenario: A user submits a meter reading and creates a new tariff simultaneously (two separate HTTP requests). Both trigger outbox events: `metering.meter-reading.recorded` and `metering.tariff.created`. Both events are processed concurrently by the `ProfitabilityEventConsumer`.
- Trigger: Consumer A (handling meter reading event) and Consumer B (handling tariff event) both execute `UPDATE profitability.profitability_snapshots SET invalidated_at = NOW() WHERE property_id = :propertyId AND invalidated_at IS NULL`.
- Current mitigation: Both UPDATE statements are idempotent for the initial invalidation — if `invalidated_at IS NULL`, set it. If both run simultaneously, they race to set the same column. The second update has no effect because `invalidated_at IS NULL` is no longer true after the first update commits. This is safe.
- Gap: The profitability snapshot `is_stale` mechanism in Phase 7 uses `invalidated_at IS NOT NULL` to detect stale snapshots. But the V1 on-demand calculation does not read or write `profitability_snapshots`. The concurrent invalidation logic is running code that has no consumer in V1. This is wasted complexity confirmed by the OE-01 assessment.
- Required fix: The concurrent invalidation code can be removed entirely in V1. The on-demand calculation always computes fresh. Address this as part of OE-01 simplification.

---

**DCR-05: Refresh token rotation race condition**
- Scenario: Client sends two concurrent `POST /api/v1/auth/refresh` requests with the same refresh token (network retry, connection timeout causing the client to retry, or a mobile app's background refresh happening simultaneously in two tabs).
- Trigger:
  1. Request A and Request B both execute `SELECT ... FROM identity.refresh_tokens WHERE token_hash = :hash FOR UPDATE`.
  2. One of them acquires the lock first (say Request A). Request B blocks.
  3. Request A: validates token, marks it `used_at = now()`, inserts new token (Token B), returns Token B to client.
  4. Request A commits and releases lock.
  5. Request B acquires lock. Reads the row. Finds `used_at IS NOT NULL`.
  6. Phase 5 Section 1.4 Step 5: "THEFT DETECTION — If token.revoked_at IS NOT NULL OR token.used_at IS NOT NULL → Revoke entire token family."
  7. Request B revokes ALL tokens in the family — including Token B just issued to Request A. The user is logged out.
- Current mitigation: The `SELECT FOR UPDATE` serializes access. But the theft detection logic cannot distinguish between a legitimate retry and an actual theft.
- Gap: A client that legitimately retries a refresh (common in mobile apps with unreliable connections) will have their entire session revoked on the second retry attempt. This is a UX regression masquerading as a security feature.
- Required fix: Implement a short-window idempotency for refresh: if the token is `used_at` within the last 5 seconds, return the already-issued replacement token instead of triggering theft detection:

```java
// In AuthService.refresh():
if (token.getUsedAt() != null) {
    Duration timeSinceUse = Duration.between(token.getUsedAt(), Instant.now());
    if (timeSinceUse.toSeconds() <= 5) {
        // Likely a network retry — find and return the replacement token
        Optional<RefreshToken> replacement = refreshTokenRepo
            .findReplacementForFamily(token.getFamilyId(), token.getId());
        if (replacement.isPresent() && replacement.get().isActive()) {
            return issueNewAccessTokenForExistingRefreshToken(replacement.get());
        }
    }
    // Used more than 5 seconds ago — genuine theft
    revokeEntireFamily(token.getFamilyId());
    throw new TokenTheftDetectedException(token.getFamilyId());
}
```

---

## 7. Security Gaps

**SG-01: JWT algorithm confusion attack — `alg: none` not explicitly rejected**
- Severity: CRITICAL
- Gap: Phase 5 Section 2 specifies RS256 signing. Phase 5 Section 3 shows the `SecurityConfig` using a `JwtAuthenticationFilter`. The nimbus-jose-jwt library (referenced in Phase 3 Section 1) correctly rejects `alg: none` by default IF the verifier is configured with explicit allowed algorithms. However, the `JwtAuthenticationFilter` implementation is not shown in detail — if it uses `JWSVerifier` without specifying allowed algorithms, an attacker can submit a token with `alg: none`, no signature, and arbitrary claims (including `role: ADMIN`) and it will be accepted.
- Attack vector: Attacker crafts `{"alg":"none","typ":"JWT"}` header + `{"sub":"uuid","role":"ADMIN","exp":9999999999}` payload + empty signature. If the filter does not explicitly check `header.getAlgorithm().equals(JWSAlgorithm.RS256)`, the token passes validation.
- Fix:

```java
// In JwtVerifier.verify(String token):
SignedJWT signedJWT = SignedJWT.parse(token);

// Explicit algorithm validation BEFORE signature verification
JWSAlgorithm algorithm = signedJWT.getHeader().getAlgorithm();
if (!JWSAlgorithm.RS256.equals(algorithm)) {
    throw new JwtValidationException(
        "Rejected token with unsupported algorithm: " + algorithm.getName());
}

// Only then verify signature
RSASSAVerifier verifier = new RSASSAVerifier(rsaPublicKey);
if (!signedJWT.verify(verifier)) {
    throw new JwtValidationException("Invalid JWT signature");
}
```

---

**SG-02: Rate limiting failure mode not specified for Redis unavailability**
- Severity: HIGH
- Phase: Phase 5 Section 6, Phase 9 Risk RR-11
- Gap: Phase 5 Section 6 specifies Bucket4j with Redis for rate limiting on auth endpoints. Phase 9 RR-11 notes: "rate limiting degrades gracefully (log but allow)" when Redis is unavailable. However, this graceful degradation is stated in the risk register but not implemented in the Bucket4j configuration. Bucket4j with a Redis-backed `ProxyManager` will throw a `BucketException` when Redis is unavailable. Without explicit fallback configuration, the exception propagates to the rate limiting filter, which has two bad behaviors: (a) it lets all requests through without rate limiting (if the filter catches and ignores the exception), or (b) it returns 503 to all users (if the exception is uncaught).
- Attack vector: An attacker who can cause Redis unavailability (e.g., by flooding the Redis connection pool) disables all rate limiting on auth endpoints, enabling unlimited brute-force login attempts during the outage window.
- Fix: Implement explicit fail-open with monitoring:

```java
// In RateLimitingFilter:
try {
    BucketProxy bucket = proxyManager.builder().build(bucketKey, configuration);
    ConsumptionProbe probe = bucket.tryConsumeAndReturnRemaining(1);
    if (!probe.isConsumed()) {
        // Rate limit exceeded — normal 429 path
        response.setStatus(429);
        return;
    }
} catch (Exception redisUnavailable) {
    // Redis is down — fail open with monitoring
    log.warn("Rate limiting unavailable — failing open. Incident: {}",
             redisUnavailable.getMessage());
    meterRegistry.counter("ratelimit.redis.failures").increment();
    // Allow the request through but alert via CloudWatch alarm on this counter
}
chain.doFilter(request, response);
```

---

**SG-03: Pre-signed URL confirmation does not validate key ownership**
- Severity: HIGH
- Phase: Phase 5 Section 7 (mentioned), Phase 3 Section 5
- Gap: The file upload flow issues a pre-signed PUT URL, the client uploads, then calls a confirm endpoint with the S3 key. Phase 3 Section 5 describes this flow but the confirmation step does not specify validation of whether the S3 key belongs to the confirming user. An attacker who knows the key pattern (e.g., `{userId}/{uuid}`) can guess or enumerate keys belonging to other users' uploads and confirm them as their own.
- Attack vector: Attacker registers an account, initiates an upload (gets a pre-signed URL revealing the key format), then submits a confirmation with a crafted key for another user's pending upload. The system marks the file as owned by the attacker.
- Fix: Enforce key ownership at confirmation:

```java
// In FileStorageService.confirmUpload(UUID fileId, UUID confirmingUserId):
StoredFile file = fileRepo.findById(fileId)
    .orElseThrow(() -> new ResourceNotFoundException("File not found"));

// Verify ownership before confirming
if (!file.getOwnerUserId().equals(confirmingUserId)) {
    throw new ResourceNotFoundException("File not found"); // 404, not 403 — no enumeration
}

// Verify the file actually exists in S3 at the expected key
boolean existsInS3 = s3Client.headObject(
    HeadObjectRequest.builder()
        .bucket(bucketName)
        .key(file.getStorageKey())
        .build()) != null;

if (!existsInS3) {
    throw new DomainException("FILE_NOT_UPLOADED", "File has not been uploaded to storage");
}
```

---

**SG-04: Spring Security `SessionCreationPolicy.STATELESS` not enforced for all filter paths**
- Severity: MEDIUM
- Phase: Phase 5 Section 3
- Gap: Phase 5 Section 3 correctly sets `SessionCreationPolicy.STATELESS`. However, Spring Security's STATELESS policy prevents Spring Security itself from creating sessions but does NOT prevent other filters or the Servlet container (Tomcat) from creating sessions if `request.getSession()` is called anywhere in the filter chain. If any filter, interceptor, or handler inadvertently calls `request.getSession(true)` (e.g., a misconfigured Spring MVC interceptor or a third-party library), a session will be created, the `JSESSIONID` cookie will be sent to the client, and the application is now vulnerable to session fixation.
- Attack vector: An attacker who can observe HTTP response headers notices a `JSESSIONID` cookie, crafts a session fixation attack by setting a predetermined session ID in the request, and waits for an authenticated user to make a request that gets associated with that session.
- Fix: Verify `SessionCreationPolicy.STATELESS` and add an explicit `HttpSessionEventPublisher` that fails if any session is created:

```java
// Add to SecurityConfig:
.sessionManagement(session -> session
    .sessionCreationPolicy(SessionCreationPolicy.STATELESS)
    .sessionFixation().none()  // Explicit: no session to fixate
)

// Add a session creation assertion for non-production environments
@Bean
@Profile("!prod")
public HttpSessionListener sessionAssertionListener() {
    return new HttpSessionListener() {
        @Override
        public void sessionCreated(HttpSessionEvent se) {
            throw new IllegalStateException(
                "Session was created in a stateless application — check filter chain for session creation");
        }
    };
}
```

---

**SG-05: Missing Content-Security-Policy header for API error responses**
- Severity: MEDIUM
- Phase: Phase 5 Section 10
- Gap: Phase 5 Section 10 mentions security headers. The `SecurityConfig` in Phase 5 Section 3 configures HSTS, X-Frame-Options, and X-Content-Type-Options but does not include a `Content-Security-Policy` header. For a pure JSON API, this is typically argued as unnecessary. However, if any endpoint ever returns HTML (e.g., error pages from Tomcat, Whitelabel Error Page, or a future admin UI), the absence of CSP allows stored XSS payloads to execute. Spring Boot 3 enables a Whitelabel error page by default that returns HTML.
- Attack vector: A stored XSS in a property description or tenant name field (if the frontend doesn't properly escape) can be exfiltrated via JavaScript if the API ever returns that field in an HTML error context without a CSP.
- Fix: Disable the Whitelabel error page and add a minimal CSP header:

```yaml
# In application.yml:
server:
  error:
    whitelabel:
      enabled: false  # Never return HTML error pages from a JSON API
```

```java
// In SecurityConfig:
.headers(headers -> headers
    .addHeaderWriter(new StaticHeadersWriter(
        "Content-Security-Policy",
        "default-src 'none'; frame-ancestors 'none'"
        // 'none' is correct for a JSON API with no HTML responses
    ))
)
```

---

**SG-06: No input validation ranges on financial fields beyond `>= 0`**
- Severity: MEDIUM
- Phase: Phase 4 (check constraints), Phase 3 (request DTOs)
- Gap: Phase 4 defines `ck_utility_tariffs_price CHECK (price_per_unit >= 0)` and `ck_contracts_income CHECK (monthly_income_amount >= 0)`. These prevent negative values but allow unrealistic values such as `price_per_unit = 99999999999999.999999` (max of NUMERIC(20,6)) or `reading_value = 99999999999999.999999`. These values will not cause calculation errors (BigDecimal handles them), but they indicate data entry errors and should be caught early.
- Attack vector: A test user submits a meter reading value of `9999999999999999.999999`. The profitability calculation returns a net loss of `-9,999,999,999,999,999.99 PLN`. If the system ever sends financial reports by email or displays them in a dashboard, the absurd value creates confusion and potentially invalidates SLO-03 compliance checks.
- Fix: Add application-layer range validation on incoming financial data:

```java
public record CreateMeterReadingRequest(
    @NotNull LocalDate readingDate,
    @NotNull @DecimalMin("0") @DecimalMax("9999999.999999")
    // Max realistic utility meter value — 6 decimal places, 7 integer digits
    BigDecimal readingValue,
    String notes
) {}

public record CreateTariffRequest(
    @NotNull UtilityType utilityType,
    @NotNull @DecimalMin("0") @DecimalMax("99999.999999")
    BigDecimal pricePerUnit,
    @NotBlank @Size(min=3, max=3) String currencyCode,
    @NotNull LocalDate validFrom
) {}
```

---

**SG-07: Actuator `prometheus` endpoint exposed without authentication**
- Severity: MEDIUM
- Phase: Phase 8 Section 1.2, Phase 5 Section 3
- Gap: `application.yml` exposes `metrics,prometheus` via actuator. Phase 5 Section 3 `SecurityConfig` permits only `health` and `info` without authentication and requires `ADMIN` role for `actuator/**`. However, `prometheus` is listed in `include: health,info,metrics,prometheus` in the base `application.yml`. The `SecurityConfig` pattern `.requestMatchers("/actuator/**").hasRole("ADMIN")` covers `prometheus`. But the base YAML includes `prometheus` in the exposure list, and if the `SecurityConfig` doesn't correctly distinguish between `health` (permitted) and `prometheus` (protected), the Prometheus scraper endpoint leaks metric names that reveal internal implementation details (table names, module structure, HikariCP pool sizes).
- Attack vector: An external attacker reaching the actuator port (possible through a misconfigured security group) obtains `jvm.memory.used`, `hikaricp.connections.max`, and `http.server.requests` metrics revealing database pool sizing, response time distribution for specific endpoints, and heap size — useful reconnaissance for timing attacks.
- Fix: Separate the Prometheus scrape port from the main application port using management port:

```yaml
management:
  server:
    port: 9090  # Separate port for internal monitoring only
    # Restrict at security group level: only allow port 9090 from VPC CIDR,
    # not from ALB or internet
  endpoints:
    web:
      exposure:
        include: health,metrics,prometheus
```

---

**SG-08: Raw token in `PasswordResetRequestedEvent` outbox payload**
- Severity: MEDIUM
- Phase: Phase 5 Section 1.6, Phase 6 Section 1.1
- Gap: Phase 5 Section 1.6 Step 4e specifies: "Publish `PasswordResetRequestedEvent` to outbox. Payload includes: `userId`, `rawToken`, `expiresAt`." The `rawToken` (the actual plaintext token sent in the password reset email link) is stored in the `shared.outbox_events` table in plaintext in the `payload` JSONB column.
- Attack vector: An attacker who gains read access to the `shared.outbox_events` table (via a SQL injection vulnerability, a compromised database replica, or a misconfigured admin endpoint that dumps outbox entries for debugging) can extract active password reset tokens and reset any user's password.
- Fix: Never store raw tokens in the outbox. Store only what the notification service needs to construct the email:

```java
// In PasswordResetRequestedEvent payload:
// Store: userId, tokenHash (for reference), expiresAt
// The notification service should NOT re-send the token — it should use a callback
// OR: store the tokenHash and have the notification service generate the reset URL
// from the tokenHash (which the user cannot reverse to get the raw token)

// Better: use a separate secure handoff mechanism for sensitive token delivery
// rather than routing plaintext tokens through the outbox
```

If the outbox must carry email content, encrypt the sensitive fields using the application's private key before storing:
```java
payload.put("encryptedResetToken", encryptionService.encrypt(rawToken));
```

---

## 8. Suggested Simplifications for MVP

**SS-01: Remove `ProfitabilityEventConsumer` and profitability snapshot write path**
- Current design: Events from 6 sources trigger `ProfitabilityEventConsumer` → snapshot invalidation → `ProfitabilityRecalcWorker` → ShedLock per property → upsert to `profitability_snapshots`.
- Simpler MVP version: `ProfitabilityCalculationService` is called on-demand for each `GET /profitability` request. No consumers, no snapshot writes in V1. Create the `profitability_snapshots` table as a placeholder (required for `ddl-auto: validate`) but never write to it.
- Trade-off: Every profitability request recalculates from scratch. At 50 users with 1-2 requests per day per property, the load is negligible.
- Re-introduce trigger: When P95 latency of profitability endpoint exceeds 1 second in production metrics.

---

**SS-02: Synchronous profitability calculation with no background recalculation**
- Current design: Outbox events invalidate snapshots. Background worker (V2) recalculates them. The design builds all the infrastructure now.
- Simpler MVP version: Remove the recalculation worker entirely. The profitability endpoint is synchronous: receive request → calculate → return result. Add `dataFreshness: "REALTIME"` to the response and remove all `is_stale` tracking.
- Trade-off: No pre-computed snapshots means slightly higher latency per request. At MVP scale with 50 users, this is undetectable.
- Re-introduce trigger: When user feedback reports that profitability page load time exceeds 1 second.

---

**SS-03: Replace Redis ShedLock with JDBC ShedLock for MVP**
- Current design: ShedLock uses Redis for distributed lock management in production (Phase 8 Section 1.2: `shedlock.provider: jdbc` only in dev).
- Simpler MVP version: Use `JdbcLockProvider` in all environments. The `shedlock` table can live in the `shared` schema. At MVP with 2 ECS tasks, JDBC-based locking is perfectly adequate and eliminates the Redis dependency from the critical outbox path.
- Trade-off: JDBC locks are slower than Redis locks (a few milliseconds vs microseconds). Irrelevant at 50 users.
- Re-introduce trigger: When the scheduler lock acquisition appears in profiling as a latency contributor above 5ms.

---

**SS-04: Replace the Lambda alert router with simple SNS → email**
- Current design: Phase 9 Section 4.1 describes a Lambda function that enriches CloudWatch alarms with runbook links and recent log excerpts before forwarding to PagerDuty.
- Simpler MVP version: CloudWatch Alarm → SNS → email to both developers. No Lambda, no PagerDuty, no runbook links. The developers know the runbooks because they wrote the code.
- Trade-off: No automatic runbook link enrichment. No severity-based routing. Both developers get paged for all alerts.
- Re-introduce trigger: When the team grows to 4+ people and alert routing between teams becomes necessary.

---

**SS-05: Single-schema migration strategy instead of 8-schema Flyway configuration**
- Current design: Phase 8 Section 6.3 configures Flyway with 8 separate schemas, each managed independently.
- Simpler MVP version: Keep all 8 schemas but use a single Flyway configuration with a single migration sequence. All migration files are in `db/migration/` with sequential numbering. The V2 schema split can happen when actual service extraction occurs.
- Trade-off: Migration files are not semantically grouped by module. When there are 100 migration files, locating the metering migrations requires reading the comments rather than navigating to a subdirectory.
- Re-introduce trigger: When the migration count per module exceeds 10 and navigating the flat migration directory becomes slow.

---

**SS-06: Remove AWS Secrets Manager Spring Cloud integration for staging**
- Current design: Phase 8 Section 5.2 integrates `spring-cloud-aws-secretsmanager-config` to automatically inject secrets from AWS Secrets Manager at startup and reload them periodically.
- Simpler MVP version: Inject secrets as ECS task definition environment variables sourced from Secrets Manager. Spring Boot reads them as `${DB_URL}` environment variables. No Spring Cloud AWS dependency needed, no reload mechanism needed.
- Trade-off: Secret rotation requires ECS task restart (not a hot reload). At MVP with no automated secret rotation, this is a non-issue.
- Re-introduce trigger: When automated secret rotation is implemented and zero-downtime rotation is required.

---

**SS-07: Defer ArchUnit cross-module boundary tests to Sprint 2**
- Current design: Phase 3 Section 2 specifies `ModuleBoundaryTest.java` with comprehensive ArchUnit rules as a Sprint 1 deliverable.
- Simpler MVP version: Write the package-private visibility boundaries (the Java language enforcement) in Sprint 1. Write the ArchUnit tests in Sprint 2 after the module structure stabilizes. Package-private already prevents accidental cross-module access at compile time; ArchUnit adds a test-based enforcement layer.
- Trade-off: Without ArchUnit, a `public` class in the wrong package would not be caught by tests until Sprint 2. The Java compiler still catches `package-private` violations.
- Re-introduce trigger: Before the end of Sprint 2, unconditionally.

---

## 9. Suggested Improvements Before Sprint 1

**SI-01: `@Version` field on all aggregate root JPA entities**
- Priority: P1 — must have before Sprint 1
- What to add: See WP-03 for complete implementation. `@Version Long version` on `MeterChainJpaEntity`, `UtilityTariffJpaEntity`, `FixedCostItemJpaEntity`, `ContractJpaEntity`, `PropertyJpaEntity`, `TenantJpaEntity`.
- Why it can't wait: Without optimistic locking, concurrent writes to the same aggregate silently overwrite each other. This is a data integrity bug that will occur in normal usage (browser refresh + background sync).
- Example:
```java
@Version
@Column(name = "version", nullable = false)
private Long version = 0L;
```
Flyway migrations must add the column to all 6 aggregate tables.

---

**SI-02: `server.shutdown=graceful` in base `application.yml`**
- Priority: P1
- What to add:
```yaml
server:
  shutdown: graceful

spring:
  lifecycle:
    timeout-per-shutdown-phase: 30s
```
- Why it can't wait: ECS rolling deploys send `SIGTERM` to old tasks while new tasks start. Without graceful shutdown, in-progress requests are aborted mid-execution. Users submitting meter readings during a deploy get HTTP 502 errors.

---

**SI-03: `spring.jpa.open-in-view=false` in base `application.yml` (confirm it's present)**
- Priority: P1
- Phase 8 Section 1.2 shows this in the base YAML. Confirm it is in `application.yml` (not just `application-dev.yml`). The Phase 8 YAML snippet shows it correctly. This is an audit item: verify the final YAML is correct.

---

**SI-04: `@DynamicPropertySource` in all Testcontainers integration tests**
- Priority: P1
- What to add: See UE-03. Replace all static `SPRING_DATASOURCE_URL` environment variable overrides with `@DynamicPropertySource` in test classes.
- Why it can't wait: Integration tests that connect to a static port fail in CI if another service already uses that port (common in shared GitHub Actions runners).

---

**SI-05: Explicit `ObjectMapper` bean with `JavaTimeModule` and plain decimal serialization**
- Priority: P1
- What to add:
```java
@Bean
@Primary
public ObjectMapper objectMapper() {
    return JsonMapper.builder()
        .addModule(new JavaTimeModule())
        .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS)
        .disable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES)
        // Prevent scientific notation for BigDecimal: 1.5E+7 -> 15000000.00
        .enable(JsonGenerator.Feature.WRITE_BIGDECIMAL_AS_PLAIN)
        .build();
}
```
- Why it can't wait: Without `WRITE_BIGDECIMAL_AS_PLAIN`, Jackson serializes `BigDecimal(15000000.00)` as `"1.5E+7"`. A frontend that receives `"1.5E+7"` as a rent amount and naively parses it will display `"1.5E+7 PLN"` to users. This is a correctness and UX bug.

---

**SI-06: Resolve `family_id` and `used_at` column gap in Phase 4 schema**
- Priority: P1
- What to add: Phase 5 references `family_id` and `used_at` columns on `identity.refresh_tokens` that do not exist in Phase 4's DDL. See WP-18. Add both columns to `V1__create_identity_schema.sql` before any code is written.
- Why it can't wait: Refresh token theft detection (the entire token family revocation mechanism from Phase 5 Section 1.4) cannot function without `family_id`. The security model is broken without this column.

---

**SI-07: Resolve password encoder contradiction (Argon2 vs BCrypt)**
- Priority: P1
- What to add: Pick one encoder, update all three conflicting documents, and create a single `@Bean PasswordEncoder` that matches. Recommendation: Argon2id as stated in Phase 3. See WP-11.
- Why it can't wait: If two developers read different phase documents and implement different encoders, every login attempt will fail in production because hashes from one encoder cannot be verified by the other.

---

**SI-08: `@Validated` on all `@Service` classes accepting external input**
- Priority: P2 — must have before first production deploy
- What to add: See UE-06. Add `@Validated` to `MeteringService`, `TariffService`, `ContractService`, `PropertyService`, `OccupancyService`, `FixedCostService`, and `AuthService`. Add `@NotNull`, `@Valid` annotations on all `UUID` and request DTO parameters.
- Why it can't wait: Cross-module calls bypass the controller validation layer. Null UUIDs passed between modules produce cryptic database errors instead of meaningful validation failures.

---

**SI-09: `@Transactional(timeout = 30)` on profitability calculation**
- Priority: P2
- What to add: See UE-05. Add `timeout = 30` to `ProfitabilityCalculationService.calculate()`.
- Why it can't wait: A runaway profitability query during RDS degradation will exhaust the HikariCP pool for all other users.

---

**SI-10: `spring.mvc.problemdetails.enabled=true` for RFC 7807 error responses**
- Priority: P2
- What to add:
```yaml
spring:
  mvc:
    problemdetails:
      enabled: true
```
And update the global `@ControllerAdvice` to return `ProblemDetail` objects instead of custom error DTOs:
```java
@ExceptionHandler(DomainException.class)
public ResponseEntity<ProblemDetail> handleDomainException(DomainException ex) {
    ProblemDetail pd = ProblemDetail.forStatusAndDetail(
        HttpStatus.UNPROCESSABLE_ENTITY, ex.getMessage());
    pd.setProperty("errorCode", ex.getErrorCode());
    return ResponseEntity.unprocessableEntity().body(pd);
}
```
- Why it can't wait: A custom error DTO format created in Sprint 1 becomes a breaking API contract that frontend clients depend on. RFC 7807 is a standard that clients and tooling understand. Migrating to ProblemDetail after Sprint 1 is a breaking change.

---

**SI-11: Explicit HikariCP configuration for RDS Multi-AZ failover**
- Priority: P2
- What to add: Update `application-prod.yml` as specified in WP-08. Add `connection-timeout: 30000`, `keepalive-time: 60000`, `initialization-fail-timeout: -1`.
- Why it can't wait: The first RDS failover in production will cause ECS tasks to become unhealthy and be replaced, extending the outage from 30 seconds to 2-3 minutes if HikariCP gives up within 5 seconds.

---

**SI-12: `@ControllerAdvice` for `OptimisticLockingFailureException` → HTTP 409**
- Priority: P2
- What to add:
```java
@ExceptionHandler({OptimisticLockingFailureException.class,
                   ObjectOptimisticLockingFailureException.class})
public ResponseEntity<ProblemDetail> handleOptimisticLocking(Exception ex) {
    ProblemDetail pd = ProblemDetail.forStatusAndDetail(
        HttpStatus.CONFLICT,
        "The resource was modified by another request. Please retry.");
    pd.setProperty("errorCode", "CONCURRENT_MODIFICATION");
    pd.setProperty("retryAfterSeconds", 1);
    return ResponseEntity.status(409)
        .header("Retry-After", "1")
        .body(pd);
}
```
- Why it can't wait: Without this handler, optimistic lock failures propagate as HTTP 500 Internal Server Error. The client has no way to know it should retry. Users see an error page instead of a transparent retry.

---

**SI-13: Add `graceful shutdown` to ECS health check configuration**
- Priority: P2
- What to add: In the ECS task definition, add a deregistration delay to allow in-flight requests to complete before the ALB stops sending traffic:
```json
{
  "loadBalancers": [{
    "targetGroupArn": "...",
    "containerName": "pms-backend",
    "containerPort": 8080
  }],
  "deregistrationDelay": {
    "timeoutSeconds": 20
  }
}
```
This works together with `server.shutdown=graceful` (SI-02) to ensure: (1) ALB stops routing to the task, (2) in-flight requests complete, (3) Spring Boot shuts down cleanly.

---

**SI-14: Integration test slice strategy**
- Priority: P3 — should have before 100 users (before CI time exceeds 20 minutes)
- What to add: See UE-04. Define a `@DataJpaTest` base class for repository tests, a `@WebMvcTest` approach for controller tests, and one full `@SpringBootTest` per module for end-to-end flows.
- Why it matters: At 100+ integration test classes with full `@SpringBootTest`, CI will take 30+ minutes, breaking the "under 20 minutes" target from Phase 8 Section 3.1.

---

**SI-15: Flyway schema history table in `shared` schema**
- Priority: P1
- What to add: See WP-09. Configure `spring.flyway.default-schema=shared` and `spring.flyway.table=flyway_schema_history`.
- Why it can't wait: Once the first deployment runs, `flyway_schema_history` is created in the first schema in the list. Moving it later requires a Flyway baseline migration that can only be performed with downtime.

---

## 10. Final Verdict

### Architecture Readiness Score by Dimension

| Dimension | Score (1–10) | Justification |
|---|---|---|
| Domain model correctness | 9 | Excellent aggregate design; MeterChain boundary is correct; immutable readings; GIST constraints for period overlap prevention. Deducted 1 for the missing `@Version` field. |
| API design | 6 | REST conventions followed; ProblemDetail not yet adopted; several list endpoints unpaginated; refresh token TTL inconsistency (7 vs 30 days). |
| Data model | 8 | Covering indexes are thoughtful; cross-schema FK rules are correct; exclusion constraints are sophisticated. Deducted 2 for missing `family_id`/`used_at` columns in Phase 4 and Flyway history location issue. |
| Security | 6 | Refresh token family rotation is excellent; constant-time comparison is correct; 404-not-403 IDOR prevention is correct. Deducted 4 for: missing `iss`/`aud`/`alg` validation, rawToken in outbox, BCrypt/Argon2 contradiction, CORS misconfiguration. |
| Event-driven design | 5 | Outbox pattern fundamentally correct; `BEFORE_COMMIT` phase correct; SKIP LOCKED present. Deducted 5 for the critical `@Transactional` wrapping the entire batch — the most dangerous concrete bug in the design. |
| Financial calculation precision | 9 | `CalculationScale` constants, explicit division scales, `HALF_UP` throughout, no `double` anywhere. Deducted 1 for `Money.multiply()` premature 2dp rounding in intermediate calculations. |
| Observability | 8 | Structured logging with MDC propagation; correlation IDs; Micrometer metrics; CloudWatch alarms. Deducted 2 for the overengineered 23-alarm catalog that will generate noise before it generates signal. |
| Deployment readiness | 7 | Good Docker multi-stage build; ECS Fargate configuration; CI/CD pipeline. Deducted 3 for missing graceful shutdown configuration and HikariCP failover configuration that will cause production incidents. |
| Test strategy | 5 | Testcontainers identified; ArchUnit boundary tests planned. Deducted 5 for missing `@DynamicPropertySource`, full `@SpringBootTest` everywhere, no test slice strategy — will produce a 30-minute CI run by Sprint 3. |
| Overall MVP readiness | 6 | The architecture has the correct bones but has 7 P1 issues that must be resolved before Sprint 1 begins. |

---

### Sprint 1 Start Conditions

**MUST FIX before Sprint 1 begins (P1 blockers):**

- [ ] WP-01 / WP-02: Remove `@Transactional` from `OutboxWorker.processOutbox()`. Implement per-event `REQUIRES_NEW` transaction pattern.
- [ ] WP-03 / SI-01: Add `@Version` field to all 6 aggregate root JPA entities + Flyway migrations.
- [ ] WP-11 / SI-07: Resolve BCrypt vs Argon2 contradiction. Pick one encoder. Update all 3 conflicting documents.
- [ ] WP-18 / SI-06: Add `family_id` and `used_at` columns to `identity.refresh_tokens` DDL in Phase 4.
- [ ] SI-02: Add `server.shutdown=graceful` and `spring.lifecycle.timeout-per-shutdown-phase=30s` to `application.yml`.
- [ ] SI-04: Implement `@DynamicPropertySource` in all integration tests.
- [ ] SI-05: Create explicit `ObjectMapper` bean with `WRITE_BIGDECIMAL_AS_PLAIN` and `JavaTimeModule`.
- [ ] SI-15: Configure Flyway to store schema history in `shared` schema.

**SHOULD FIX before first production deploy (P2):**

- [ ] WP-04: Document explicitly that `OutboxEntry` must NOT be `@Immutable`. Add comment to class.
- [ ] WP-05: Set `cascade = {PERSIST, MERGE}`, `orphanRemoval = false` on `MeterChain` → `MeterReading` collection. Add `@Immutable` to `MeterReadingJpaEntity`.
- [ ] WP-06: Fix `Money.multiply()` to use 6dp intermediate precision. Connect `PreciseAmount` to `Money`.
- [ ] WP-07: Add `iss`, `aud`, and `alg` claim validation to `JwtVerifier`.
- [ ] WP-08 / SI-11: Update HikariCP configuration for RDS failover (`connection-timeout: 30000`, `keepalive-time: 60000`).
- [ ] WP-09 / SI-15: Fix Flyway schema history table location.
- [ ] WP-15: Add explicit CORS allowed origins to `application-prod.yml`.
- [ ] WP-16: Resolve refresh token TTL contradiction (7 days vs 30 days) with a single authoritative YAML property.
- [ ] SG-01: Add explicit algorithm validation (`alg: RS256` only) before signature verification in `JwtVerifier`.
- [ ] SG-08: Remove raw token from `PasswordResetRequestedEvent` outbox payload.
- [ ] SI-08: Add `@Validated` to all `@Service` classes.
- [ ] SI-09: Add `@Transactional(timeout = 30)` to `ProfitabilityCalculationService.calculate()`.
- [ ] SI-10: Enable `spring.mvc.problemdetails.enabled=true` and update `@ControllerAdvice`.
- [ ] SI-12: Add `@ControllerAdvice` handler for `OptimisticLockingFailureException` → HTTP 409.
- [ ] WP-10: Add pagination (`Pageable`) to all list endpoints that return `List<T>`.
- [ ] WP-13: Create `OutboxSchedulingConfiguration` with explicit `@EnableScheduling` and `@EnableSchedulerLock`.
- [ ] DCR-02: Add database-level error handling for GIST constraint violations → 409 Conflict.
- [ ] DCR-03: Add stuck `PROCESSING` event recovery query to `OutboxWorker`.
- [ ] DCR-05: Add idempotency window (5-second grace period) to refresh token reuse detection.

**Acceptable to defer to V2:**

- OE-01: Full profitability snapshot invalidation pipeline
- OE-02: Spring Modulith integration (ArchUnit is sufficient for V1)
- OE-03: 5-level exponential backoff (3 retries with fixed delay is sufficient)
- OE-05: Cross-region S3 replication and lifecycle rules
- OE-06: 23-alarm CloudWatch catalog (5 critical alarms are sufficient for MVP)
- OE-07: Event versioning strategy (no external consumers in V1)
- WP-14: `Money` `@Embeddable` standardization (flat columns work, standardization improves consistency)
- SI-07: Spring Modulith (ArchUnit provides the same enforcement with less overhead)
- Report export (PDF/CSV) — Phase 1 post-MVP list
- Multi-currency mixing within one property — Phase 1 open question A-11

---

### One-Sentence Verdict

The architecture has a correct and well-designed core domain model and financial calculation engine, but contains a critical transaction boundary error in the outbox worker that will cause production lock contention under any real load, combined with the complete absence of optimistic locking across all aggregates and a BCrypt-vs-Argon2 contradiction that will prevent all user logins if both developers read different phase documents — these three P1 defects must be resolved before a single Sprint 1 story is written.
