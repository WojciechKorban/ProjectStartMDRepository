# PMS Phase 9 — Reliability and Observability Strategy

**Document version:** 1.0
**Date:** 2026-03-17
**Based on:** Phase 1–8 outputs (Problem Analyst, DDD, Backend Architecture, Database Schema, Security Model, Event-Driven, Financial Calculation, DevOps)
**Author role:** Site Reliability Engineer
**Runtime:** Java 21 + Spring Boot 3.3+ on AWS ECS Fargate

---

## Table of Contents

1. [Reliability Risk Register](#1-reliability-risk-register)
2. [Critical Path vs Non-Critical Path](#2-critical-path-vs-non-critical-path)
3. [SLO Definitions](#3-slo-definitions)
4. [Monitoring Strategy](#4-monitoring-strategy)
5. [Structured Logging](#5-structured-logging)
6. [Distributed Tracing](#6-distributed-tracing)
7. [Custom Health Indicators](#7-custom-health-indicators)
8. [Capacity Planning](#8-capacity-planning)
9. [Incident Response](#9-incident-response)
10. [Error Budget Policy](#10-error-budget-policy)

---

## 1. Reliability Risk Register

### Impact Scale Definition (financial system context)

| Impact Level | Score | Definition |
|---|---|---|
| Catastrophic | 5 | Financial data loss or corruption — wrong invoices issued, decisions made on wrong data, regulatory exposure, trust destroyed permanently |
| Critical | 4 | Core feature unavailable for all users — no workaround, direct revenue/trust impact |
| High | 3 | Core feature degraded or unavailable for subset of users — workaround exists but painful |
| Medium | 2 | Non-core feature unavailable — users inconvenienced but primary workflow continues |
| Low | 1 | Cosmetic or logging gap — no user-visible impact |

### Probability Scale

| Probability Level | Score | Definition |
|---|---|---|
| Almost Certain | 5 | Expected to occur multiple times per month without mitigation |
| Likely | 4 | Expected to occur at least once per quarter |
| Possible | 3 | Could occur once every 6–12 months |
| Unlikely | 2 | Could occur once in 1–3 years |
| Rare | 1 | Theoretical; would require multiple simultaneous failures |

### Risk Register

| Risk ID | Description | Impact | Probability | Score | Detection | Mitigation | SLO Owner |
|---|---|---|---|---|---|---|---|
| RR-01 | Financial calculation error — incorrect profitability result due to `BigDecimal` precision bug, missing reading interpolation, or tariff gap producing wrong net profit | 5 | 2 | **10** | `pms.profitability.errors.total` counter; `DataQuality != COMPLETE` ratio alert; manual audit of known-good property | Immutable `CalculationScale` constants; mandatory `HALF_UP` rounding; `DataQuality` enum surfaced in API; unit tests with all precision edge cases; no `double` anywhere in financial code | SLO-03 |
| RR-02 | Meter reading loss — reading acknowledged by API (HTTP 201 returned) but not permanently persisted due to transaction failure or crash between commit and acknowledgement | 5 | 1 | **5** | Counter discrepancy: `pms.meter.readings.submitted.total` vs `pms.meter.readings.persisted.total`; both incremented inside same `@Transactional` method | Transactional outbox pattern: reading INSERT and outbox INSERT in same ACID transaction; `@Transactional` on `MeteringService.recordReading()`; DB commit before HTTP 201 | SLO-04 |
| RR-03 | RDS Multi-AZ failover disruption — automatic failover causes 30–90 second connection loss; HikariCP connection pool exhausts retries and ECS tasks become unhealthy | 4 | 2 | **8** | ECS task health check failures; CloudWatch `DatabaseConnections` drop to zero then spike; ALB 5xx spike during failover window | HikariCP `connection-timeout=30000`, `initialization-fail-timeout=-1`, `keepalive-time=60000`; ECS health check `start-period=60s`; RDS event subscription for failover notification; RB-06 runbook | SLO-01 |
| RR-04 | Outbox backlog — integration events accumulating faster than `OutboxWorker` processes them; profitability module receives stale signals; snapshot invalidation delayed | 3 | 3 | **9** | `pms.outbox.pending` gauge alert at >100 (SEV2) and >500 (SEV1); `OutboxHealthIndicator` at `/actuator/health/readiness` | ShedLock prevents concurrent workers; SKIP LOCKED query prevents contention; exponential backoff retry up to 5 attempts; dead-letter at retry 5; RB-02 runbook | SLO-03 |
| RR-05 | Token theft undetected — attacker reuses a stolen refresh token without triggering refresh token family revocation; valid session hijacked | 4 | 1 | **4** | `identity.token-theft.detected` outbox event; `pms.auth.token.theft.total` counter; audit log entry; PagerDuty SEV1 alert on any occurrence | Refresh token family rotation (Phase 5): reuse of any token in a family revokes entire family; token stored as Argon2 hash; `revoked_at` checked before use | SLO-01 |
| RR-06 | Tariff gap in calculation — missing tariff period (open question A-03) causes silent zero cost for the gap period, producing artificially high profit | 5 | 2 | **10** | `DataQuality.TARIFF_GAP_DETECTED` in profitability response; `pms.profitability.tariff.gaps.total` counter; Slack SEV3 alert if >0 in any hour | `TariffPeriodClosureService` detects gaps before calculation; API always returns `dataQuality` field; `INCOMPLETE_DATA` blocks snapshot from being marked authoritative; never return silent zero | SLO-03 |
| RR-07 | Stale profitability snapshot — user queries profitability and receives cached snapshot not reflecting a reading submitted more than 60 seconds ago | 3 | 3 | **9** | `pms.profitability.stale.ratio` metric; `invalidated_at IS NOT NULL` on snapshot queried | Outbox consumer marks snapshots stale within 60s of reading event; V1 on-demand recalculation; `is_stale` flag surfaced in API response; SLO-03 breach alert | SLO-03 |
| RR-08 | File upload orphan — client receives pre-signed PUT URL, uploads file to S3, but StoredFile never transitions from PENDING to CONFIRMED (client crash, network drop) | 2 | 3 | **6** | `pms.files.upload.expired.total` counter; orphan cleanup `@Scheduled` job runs every 15 minutes; S3 lifecycle rule deletes unconfirmed objects after 24 hours | `StoredFile` state machine: PENDING → CONFIRMED → DELETED; cleanup job transitions PENDING → EXPIRED after 15 min; `pms.files.upload.expired.total` > 5% of initiated triggers SEV3 Slack alert | SLO-05 |
| RR-09 | Concurrent meter replacement — two simultaneous API calls attempt to replace the same active meter; both pass domain validation independently; meter chain ends up with two active meters | 4 | 2 | **8** | `SELECT FOR UPDATE` on `meter_chains` row; unique constraint `uq_meters_chain_active` on active meter per chain; ArchUnit test for service-layer locking | `MeterChainRepository.findByIdForUpdate()` acquires row lock; unique partial index `ix_meters_chain_active WHERE status = 'ACTIVE'`; second transaction gets lock-wait timeout and returns 409 | SLO-04 |
| RR-10 | ECS task OOM — Java heap exhaustion under load causes `OutOfMemoryError`; task exits (due to `-XX:+ExitOnOutOfMemoryError`); ECS restarts it; rolling restarts reduce available capacity | 4 | 2 | **8** | CloudWatch `jvm.memory.used{area=heap}` > 85% for 5 min (SEV2); ECS task stopped reason "OutOfMemoryError"; `pms.jvm.gc.pause.max` spike | `-XX:MaxRAMPercentage=75.0` reserves headroom; `-XX:+ExitOnOutOfMemoryError` crashes fast for immediate ECS restart; HikariCP pool limited to 20 connections per task; heap dump on OOM via `-XX:+HeapDumpOnOutOfMemoryError` | SLO-01 |
| RR-11 | Redis unavailability — ElastiCache node failure causes both ShedLock and Bucket4j (rate limiting) to fail; `OutboxWorker` may run concurrently on multiple ECS tasks; rate limiting disabled | 3 | 2 | **6** | `spring.redis.connected` health indicator DOWN; CloudWatch ElastiCache `EngineCPUUtilization` and `ReplicationLag`; readiness probe fails → ALB removes task | ShedLock falls back to JDBC lock provider in dev; in prod, Redis replica provides HA; if Redis is fully down: `OutboxWorker` uses JDBC ShedLock fallback (V2); rate limiting degrades gracefully (log but allow) | SLO-01 |
| RR-12 | Flyway migration failure on deploy — bad migration script blocks all new ECS task startups; rolling deploy stalls; old tasks remain on old version indefinitely | 4 | 2 | **8** | ECS rolling deploy shows 0 healthy new tasks; CloudWatch task health drop; GitHub Actions deploy job waits for stable service count and times out | Rolling deploy protection: old tasks stay up while new tasks fail health check; never modify existing migration files (V{n} only, new fixes in V{n+1}); staging migration test mandatory before prod; RB-07 runbook | SLO-01 |
| RR-13 | Clock skew between ECS tasks — system clocks drift across tasks causing JWT expiry validation inconsistency (token rejected by one task, accepted by another) and ShedLock distributed lock timing errors | 2 | 2 | **4** | NTP sync via AWS Time Sync Service (169.254.169.123) built into Fargate; JWT `nbf` + `exp` claims validated with 30-second clock skew tolerance in `JwtVerifier` | Fargate tasks use AWS Time Sync Service automatically; nimbus-jose-jwt accepts 60-second clock skew margin; ShedLock uses DB clock (`NOW()`) not application clock for lock expiry | SLO-01 |
| RR-14 | S3 pre-signed URL expiry — client receives 15-minute pre-signed PUT URL but uploads after expiry window (mobile client background, slow network); upload returns 403; user sees silent failure | 2 | 3 | **6** | `pms.files.upload.expired.total` counter; S3 4xx errors in access logs; client-side error reporting (V2) | URL TTL configurable via SSM parameter `file-upload-presigned-url-ttl-minutes` (default 15); API response includes `expiresAt` timestamp; client can request new URL by re-calling pre-sign endpoint; orphan cleanup catches PENDING files | SLO-05 |
| RR-15 | Audit log gap — financial mutation (meter reading, tariff change, contract creation) not captured in `shared.audit_log` due to `@TransactionalEventListener` failure or missed publish | 5 | 1 | **5** | `pms.audit.events.missed.total` counter (incremented when event listener throws); periodic reconciliation job comparing `meter_readings` count vs `audit_log` count for financial events | `@TransactionalEventListener(phase = BEFORE_COMMIT)` writes audit entry in same ACID transaction as business write; if audit listener throws, transaction rolls back — business write also rolls back; no silent gap possible | SLO-04 |

---

## 2. Critical Path vs Non-Critical Path

### 2.1 Critical Path Operations

These operations are the core user value chain. Failure in any of them is immediately user-visible and constitutes a service outage for the affected user.

| Operation | Endpoint | Why Critical | Failure Impact |
|---|---|---|---|
| Login | `POST /api/v1/auth/login` | Blocks all other operations — no token, no access | 100% of users locked out |
| Token refresh | `POST /api/v1/auth/refresh` | Access tokens expire every 15 min; stale refresh = forced re-login | Session interruption for all active users |
| Property list | `GET /api/v1/properties` | Primary landing page after login | Users cannot navigate to any property |
| Property detail | `GET /api/v1/properties/{id}` | Entry point to all property sub-resources | Users cannot access meters, readings, contracts |
| Meter reading submission | `POST /api/v1/meter-chains/{id}/readings` | Core data ingestion — all calculation depends on this | Data gap; profitability cannot be calculated for the period |
| Profitability calculation | `GET /api/v1/properties/{id}/profitability` | Core product value — reason users pay for the system | Users cannot see property financial performance |
| Pre-signed URL generation | `POST /api/v1/files/presign` | Required for meter reading photos and contract documents | Readings must be submitted without photo (degraded but functional) |

### 2.2 Non-Critical Path Operations

These operations are important but can fail gracefully without blocking the core workflow.

| Operation | Failure Mode | Acceptable Degradation |
|---|---|---|
| Email verification send | Async via outbox; email not delivered | User re-requests verification email; system retries up to 5× |
| Email notifications (password reset, token theft) | Outbox retry handles eventual delivery | Slight delay; user still functional if already authenticated |
| Audit log writes | Same-transaction BEFORE_COMMIT listener; business write rolls back on audit failure (by design — not silent degradation) | No degradation — this is a correctness requirement |
| Profitability snapshot caching | V2 concern only; V1 is on-demand calculation | On-demand recalculation continues; no cache means every request recalculates |
| Admin endpoints (`/api/v1/admin/**`) | ADMIN role only; low traffic | ADMIN users affected, not USER population |
| Equipment CRUD | Low frequency, no financial calculation dependency | Property owners cannot add equipment; all other operations continue |
| File orphan cleanup job | `@Scheduled` job; not request path | PENDING files accumulate; S3 lifecycle rule reclaims storage after 24h |

### 2.3 Circuit Breaker Design (V2 Microservice Split)

In V1 monolith all calls are in-process — no network boundary, no circuit breakers needed. The interfaces are designed now so that circuit breakers can be inserted without refactoring when modules are extracted.

**Design rule:** every cross-module call uses a Java interface in `com.pms.{module}.application.port.in`. In V2, the Resilience4j `@CircuitBreaker` annotation is added to the infrastructure adapter that implements the interface. The call site (application service) does not change.

```java
// V1: in-process implementation in ProfitabilityModule
public interface ProfitabilityQueryPort {
    ProfitabilityResult calculate(UUID propertyId, LocalDate from, LocalDate to);
}

// V2: adapter with circuit breaker — call site is unchanged
@CircuitBreaker(name = "profitability", fallbackMethod = "staleFallback")
public ProfitabilityResult calculate(UUID propertyId, LocalDate from, LocalDate to) {
    return profitabilityClient.calculate(propertyId, from, to);
}
```

Non-critical path calls that will need circuit breakers in V2:
- `NotificationPort` — email dispatch to NotificationService
- `AuditQueryPort` — audit log query from AdminModule
- `EquipmentQueryPort` — equipment list from PropertyModule

Critical path calls that require circuit breakers **with no fallback** in V2 (fail open is not acceptable):
- `MeterChainRepository` — no fallback for reading submission
- `ProfitabilityCalculationService` — no stale fallback for financial data (return error, not wrong data)

---

## 3. SLO Definitions

### SLO-01: API Availability

**User-facing promise:** The PMS API is available 99.5% of the time over any rolling 30-day window.

**Error budget:** 0.5% × 30 days × 24 hours × 60 minutes = **216 minutes per month**

| Field | Value |
|---|---|
| SLI formula | `(requests returning HTTP status < 500 within 3s) / (total valid requests)` |
| Excludes from numerator | 4xx responses (client errors — not a service failure) |
| Excludes from denominator | Health check requests from ALB (`/actuator/health/*`) |
| Includes as failures | 5xx responses, connection timeouts, responses > 3s treated as errors |
| Measurement — app layer | Micrometer `http.server.requests` timer, tag `outcome != CLIENT_ERROR` and `outcome != REDIRECTION` |
| Measurement — infra layer | ALB metric `HTTPCode_Target_5XX_Count` / (`HTTPCode_Target_2XX_Count` + `HTTPCode_Target_3XX_Count` + `HTTPCode_Target_4XX_Count` + `HTTPCode_Target_5XX_Count`) |
| CloudWatch custom metric | `PMSAPISuccessRate` (computed via CloudWatch Metric Math) |
| Reporting window | Rolling 30 days |

**Burn rate alerts:**

| Alert | Burn Rate | Budget Consumed | Window | Severity | Channel |
|---|---|---|---|---|---|
| Fast burn | > 14.4× | 2% of monthly budget (4.3 min) | 1 hour | SEV1 | PagerDuty immediate |
| Slow burn | > 6× | 5% of monthly budget (10.8 min) | 6 hours | SEV2 | PagerDuty |

**Burn rate derivation:** monthly budget = 216 min. Fast burn = consuming 2% (4.32 min) in 1 hour means the budget burns at 4.32/(216×(1/720)) = 14.4× normal rate.

**SLO breach consequences:**
- Error budget < 50% remaining → freeze non-reliability feature work
- SLO breach (0% budget) → SEV2 incident, reliability sprint mandatory next sprint

---

### SLO-02: API Latency P95

**User-facing promise:** 95% of PMS API requests complete within 500 milliseconds.

**Error budget:** 1.5% of requests may exceed 500ms over any rolling 7-day window (i.e., 5% of requests - acceptable tail - minus 3.5% buffer = 1.5% budget).

| Field | Value |
|---|---|
| SLI formula | `P95(http.server.requests.duration) < 500ms` measured over rolling 7 days |
| Measurement | Micrometer `http.server.requests` timer with `publishPercentiles(0.95, 0.99)` and `publishPercentileHistogram(true)` |
| CloudWatch metric | `PMSLatencyP95` pushed via `micrometer-registry-cloudwatch2` |
| Exclusions | `GET /api/v1/properties/{id}/profitability` — has own SLO-03 latency target |
| Exclusions | `POST /api/v1/files/presign` — S3 pre-signing latency is not under app control |
| P99 target | < 2000ms (informational, not SLO) |

**Alerts:**

| Condition | Duration | Severity | Channel |
|---|---|---|---|
| P95 > 500ms | 5 consecutive minutes | SEV2 | PagerDuty |
| P99 > 2000ms | 10 consecutive minutes | SEV3 | Slack |
| P95 > 1000ms | 2 consecutive minutes | SEV1 | PagerDuty |

**SLO breach consequences:**
- P95 consistently > 500ms → identify slow queries via tracing; add DB index or optimize JPA fetch strategy

---

### SLO-03: Profitability Calculation Freshness

**User-facing promise:** 99% of profitability calculations reflect all meter readings submitted more than 60 seconds prior to the calculation request.

**Error budget:** 1% of calculation requests may return stale data over any rolling 30-day window.

| Field | Value |
|---|---|
| SLI formula | `(profitability requests where no relevant reading is older than 60s AND snapshot not stale) / total profitability requests` |
| Stale definition | A profitability snapshot where `invalidated_at IS NOT NULL` and no fresh recalculation has completed, OR where the most recent relevant reading's `created_at` is more than 60s before the request timestamp and the calculation has not incorporated it |
| Measurement | Custom metric `pms.profitability.stale.ratio` — gauge updated on each profitability request |
| Supporting metric | `pms.outbox.event.processing.latency` — P95 of time from `outbox_events.created_at` to `processed_at` for profit-related event types |
| CloudWatch metric | `PMSStaleProfitabilityRatio` |

**Alerts:**

| Condition | Duration | Severity | Channel |
|---|---|---|---|
| Stale ratio > 1% | 5 minutes | SEV2 | PagerDuty |
| Outbox processing latency P95 > 60s | 5 minutes | SEV2 | PagerDuty |
| `INCOMPLETE_DATA` ratio > 10% of calculations | 15 minutes | SEV3 | Slack |
| `TARIFF_GAP_DETECTED` count > 0 | 1 minute | SEV3 | Slack |

**SLO breach consequences:**
- Stale ratio > 1% → investigate outbox worker health; check `OutboxHealthIndicator`
- Persistent INCOMPLETE_DATA → alert users with affected properties (product owner decision)

---

### SLO-04: Meter Reading Durability

**User-facing promise:** 99.99% of meter readings successfully submitted via the API are permanently persisted and remain queryable.

**Error budget:** 0.01% of readings — for 2,000 readings/month at MVP = 0.2 readings/month. Any single reading loss constitutes a budget breach.

| Field | Value |
|---|---|
| SLI formula | `readings_queryable_after_1min / readings_acknowledged_by_api` |
| Measurement — submitted | Micrometer counter `pms.meter.readings.submitted.total` — incremented inside `@Transactional` before commit, after INSERT succeeds |
| Measurement — persisted | Micrometer counter `pms.meter.readings.persisted.total` — incremented in `@TransactionalEventListener(phase = AFTER_COMMIT)` after DB commit confirmed |
| Discrepancy detection | CloudWatch Metric Math: `submitted - persisted`. Any value > 0 for > 1 minute = SEV1 |
| CloudWatch metric | `PMSMeterReadingDurabilityGap` |

**Alerts:**

| Condition | Duration | Severity | Channel |
|---|---|---|---|
| `submitted - persisted` > 0 | 1 minute | SEV1 | PagerDuty immediate call |
| Any 5xx on `POST /api/v1/meter-chains/{id}/readings` | 1 occurrence | SEV2 | PagerDuty |

**SLO breach consequences:**
- Any reading loss → immediate SEV1; all feature work stops; RB-03 runbook; mandatory post-mortem within 48 hours
- This SLO is the highest-priority reliability guarantee in the system — a lost meter reading cannot be recovered without contacting the user

---

### SLO-05: File Upload Success Rate

**User-facing promise:** 99% of file uploads initiated via pre-signed URL complete successfully within 15 minutes.

**Error budget:** 1% of uploads may expire or fail over any rolling 30-day window.

| Field | Value |
|---|---|
| SLI formula | `confirmed_uploads / initiated_uploads` within any 1-hour window |
| Initiated | `pms.files.upload.initiated.total` — incremented on pre-signed URL generation |
| Confirmed | `pms.files.upload.confirmed.total` — incremented on client confirmation call |
| Expired | `pms.files.upload.expired.total` — incremented by orphan cleanup job |
| Window | Rolling 1 hour for operational alerting; rolling 30 days for SLO reporting |
| CloudWatch metric | `PMSFileUploadSuccessRate` |

**Alerts:**

| Condition | Duration | Severity | Channel |
|---|---|---|---|
| Expired rate > 5% of initiated in any 1-hour window | 1 hour | SEV3 | Slack (likely client-side issue) |
| S3 PUT errors > 1% of initiated | 5 minutes | SEV2 | PagerDuty (S3 service issue) |
| Confirmed rate < 95% sustained | 30 minutes | SEV3 | Slack |

---

## 4. Monitoring Strategy

### 4.1 Alert Routing

| Severity | Condition | Channel | Acknowledgement SLA | Resolution Target | Example |
|---|---|---|---|---|---|
| SEV1 | Data loss, financial corruption, all users locked out | PagerDuty — immediate phone call, any time | 15 minutes | 4 hours | Meter reading loss, profitability calculates wrong result, 5xx > 50% for 5 min |
| SEV2 | SLO breach or imminent breach, >10% users affected | PagerDuty — business hours immediate, off-hours 30 min | 30 minutes | 8 hours | P95 > 500ms sustained, outbox backlog > 100, stale profitability ratio > 1% |
| SEV3 | Performance degraded, single non-critical component failure | Slack `#pms-alerts` | 4 hours | Next business day | Redis latency elevated, 1 ECS task unhealthy, file upload expired rate elevated |
| SEV4 | Informational trend, approaching threshold | Slack `#pms-monitoring` | Next business day | Within 1 week | S3 storage > 80% planned capacity, slow DB queries trend upward |

**Alert routing implementation:** CloudWatch Alarm → SNS Topic → Lambda function (`pms-alert-router`) → PagerDuty API (SEV1/SEV2) or Slack Webhook (SEV3/SEV4). The Lambda function enriches alerts with runbook links and recent relevant log excerpts.

### 4.2 CloudWatch Alarm Catalog

| Alarm Name | Metric | Threshold | Period | Datapoints to Alarm | Action | Severity | Risk |
|---|---|---|---|---|---|---|---|
| `PMS-SEV1-MeterReadingDurabilityGap` | `PMSMeterReadingDurabilityGap` (submitted − persisted) | > 0 | 1 min | 1 of 1 | PagerDuty SEV1 | SEV1 | RR-02 |
| `PMS-SEV1-FinancialCalcError` | `pms.profitability.errors.total` (rate) | > 0 new errors | 1 min | 1 of 1 | PagerDuty SEV1 | SEV1 | RR-01 |
| `PMS-SEV1-TokenTheftDetected` | `pms.auth.token.theft.total` (rate) | > 0 | 1 min | 1 of 1 | PagerDuty SEV1 | SEV1 | RR-05 |
| `PMS-SEV1-HighErrorRate` | ALB `HTTPCode_Target_5XX_Count` rate | > 5% of total requests | 5 min | 3 of 5 | PagerDuty SEV1 | SEV1 | RR-03 |
| `PMS-SEV1-OutboxDeadLetterSpike` | `pms.outbox.events.failed.total` (rate) | > 10 new failures in window | 5 min | 1 of 1 | PagerDuty SEV1 | SEV1 | RR-04 |
| `PMS-SEV1-AllTasksUnhealthy` | ECS `RunningTaskCount` | < 1 | 2 min | 2 of 2 | PagerDuty SEV1 | SEV1 | RR-10 |
| `PMS-SEV2-LatencyP95` | `PMSLatencyP95` | > 500ms | 5 min | 3 of 5 | PagerDuty SEV2 | SEV2 | — |
| `PMS-SEV2-OutboxBacklog` | `pms.outbox.pending` | > 100 | 1 min | 3 of 5 | PagerDuty SEV2 | SEV2 | RR-04 |
| `PMS-SEV2-StaleProfitability` | `PMSStaleProfitabilityRatio` | > 0.01 | 5 min | 2 of 5 | PagerDuty SEV2 | SEV2 | RR-07 |
| `PMS-SEV2-DBConnectionsHigh` | RDS `DatabaseConnections` | > 80% of `max_connections` | 5 min | 3 of 5 | PagerDuty SEV2 | SEV2 | RR-03 |
| `PMS-SEV2-FlywayMigrationFailed` | `pms.flyway.migration.failed.total` | > 0 | 1 min | 1 of 1 | PagerDuty SEV2 | SEV2 | RR-12 |
| `PMS-SEV2-HeapCritical` | `jvm.memory.used{area=heap}` as % of max | > 90% | 3 min | 2 of 3 | PagerDuty SEV2 | SEV2 | RR-10 |
| `PMS-SEV2-ECSMeterReadings5xx` | `http.server.requests{uri=/api/v1/meter-chains/*/readings,outcome=SERVER_ERROR}` rate | > 0 | 2 min | 1 of 2 | PagerDuty SEV2 | SEV2 | RR-02 |
| `PMS-SEV3-RedisDown` | ElastiCache `EngineCPUUtilization` unavailable OR `pms.redis.connected` = 0 | connection failures | 2 min | 2 of 2 | Slack | SEV3 | RR-11 |
| `PMS-SEV3-ECSTaskUnhealthy` | ECS `RunningTaskCount` | < desired count | 10 min | 2 of 3 | Slack | SEV3 | RR-10 |
| `PMS-SEV3-RDSStorageLow` | RDS `FreeStorageSpace` | < 20% of allocated | 15 min | 2 of 3 | Slack | SEV3 | — |
| `PMS-SEV3-FileUploadExpiredHigh` | `pms.files.upload.expired.total` rate vs initiated | > 5% | 60 min | 1 of 1 | Slack | SEV3 | RR-08 RR-14 |
| `PMS-SEV3-TariffGapDetected` | `pms.profitability.tariff.gaps.total` rate | > 0 | 5 min | 1 of 5 | Slack | SEV3 | RR-06 |
| `PMS-SEV3-HeapWarning` | `jvm.memory.used{area=heap}` as % of max | > 80% | 5 min | 3 of 5 | Slack | SEV3 | RR-10 |
| `PMS-SEV3-ConcurrentMeterReplacement` | `pms.meter.replacement.concurrent.conflicts.total` | > 0 | 5 min | 1 of 5 | Slack | SEV3 | RR-09 |
| `PMS-SEV4-S3StorageGrowth` | S3 `BucketSizeBytes` | > 80% of 100 GB planned cap | 1 day | 1 of 1 | Slack | SEV4 | — |
| `PMS-SEV4-AuditLogGap` | `pms.audit.events.missed.total` | > 0 | 5 min | 1 of 5 | Slack | SEV4 | RR-15 |
| `PMS-SEV4-SlowDBQueries` | RDS `ReadLatency` or `WriteLatency` | > 100ms P95 | 15 min | 3 of 5 | Slack | SEV4 | — |

### 4.3 CloudWatch Dashboard Layout

Dashboard name: `PMS-Production`

**Row 1 — Service Health (real-time, 1-hour window)**

| Panel | Type | Metric | Purpose |
|---|---|---|---|
| API 5xx Error Rate | Line chart | ALB `HTTPCode_Target_5XX_Count` / total requests | SLO-01 real-time status |
| API P95 Latency | Line chart | `PMSLatencyP95` with 500ms threshold line | SLO-02 real-time status |
| ECS Running Tasks | Number + alarm indicator | ECS `RunningTaskCount` | Capacity health |
| RDS Connections | Number + max line | RDS `DatabaseConnections` with `max_connections` line | Connection pool health |

**Row 2 — Business Metrics (1-hour window)**

| Panel | Type | Metric | Purpose |
|---|---|---|---|
| Meter Readings / Minute | Line chart | `pms.meter.readings.submitted.total` rate | Core data ingestion rate |
| Profitability Calculations / Minute | Line chart | `pms.profitability.calculations.total` rate | Core feature usage |
| Outbox Pending Events | Gauge (0 → 500 red zone) | `pms.outbox.pending` | Event processing health |
| Outbox Failed Events | Bar chart | `pms.outbox.events.failed.total` rate | Dead-letter accumulation |

**Row 3 — Data Quality (1-hour window)**

| Panel | Type | Metric | Purpose |
|---|---|---|---|
| Stale Profitability Ratio | Line chart with 1% SLO line | `PMSStaleProfitabilityRatio` | SLO-03 health |
| INCOMPLETE_DATA Ratio | Line chart | `pms.profitability.incomplete.ratio` | Data coverage quality |
| Tariff Gap Warnings / Hour | Bar chart | `pms.profitability.tariff.gaps.total` rate | Open question A-03 indicator |
| File Upload Expired / Hour | Bar chart | `pms.files.upload.expired.total` rate | SLO-05 health |

**Row 4 — Infrastructure (3-hour window)**

| Panel | Type | Metric | Purpose |
|---|---|---|---|
| ECS CPU Utilization | Line chart per task | ECS `CPUUtilization` | Scale-out trigger visibility |
| JVM Heap Usage | Line chart | `jvm.memory.used{area=heap}` + `jvm.memory.max{area=heap}` | OOM risk |
| RDS Free Storage | Line chart | RDS `FreeStorageSpace` | Disk growth trend |
| ElastiCache Memory | Line chart | ElastiCache `DatabaseMemoryUsagePercentage` | Redis capacity |

**Row 5 — Security Events (24-hour window)**

| Panel | Type | Metric | Purpose |
|---|---|---|---|
| Token Theft Detections | Number (red if > 0) | `pms.auth.token.theft.total` | Security incident indicator |
| Login Failure Rate | Line chart | `pms.auth.login.failed.total` rate | Brute force indicator |
| Rate Limit Hits | Bar chart | `pms.ratelimit.blocked.total` rate | Abuse indicator |
| Audit Log Events / Hour | Bar chart | `pms.audit.events.written.total` rate | Audit coverage |

---

## 5. Structured Logging

### 5.1 Required MDC Fields

| Field | Type | Set By | Present On |
|---|---|---|---|
| `correlationId` | UUID string | `CorrelationIdFilter` (first filter in chain, `@Order(HIGHEST_PRECEDENCE)`) | All requests |
| `userId` | UUID string or absent | `JwtAuthenticationFilter` after token validation | Authenticated requests only |
| `userRole` | `USER` or `ADMIN` or absent | `JwtAuthenticationFilter` | Authenticated requests only |
| `propertyId` | UUID string or absent | `PropertyAuthorizationService.verifyOwnership()` | Property-scoped requests |
| `requestMethod` | HTTP verb string | `CorrelationIdFilter` | All requests |
| `requestPath` | URI string (no query string) | `CorrelationIdFilter` | All requests |
| `eventId` | UUID string | `OutboxWorker` before dispatching | Outbox event processing |
| `eventType` | dot-separated string | `OutboxWorker` | Outbox event processing |
| `traceId` | 32-char hex | Micrometer Tracing auto-instrumentation via Brave | All requests when tracing enabled |
| `spanId` | 16-char hex | Micrometer Tracing auto-instrumentation via Brave | All requests when tracing enabled |

**MDC propagation to virtual threads:** Spring Boot 3.2+ with virtual threads (`spring.threads.virtual.enabled=true`) requires explicit MDC copy when spawning new virtual threads. The `OutboxWorker` uses `ContextSnapshot.captureAll()` from Micrometer's context propagation to transfer MDC across thread boundaries. Any `@Async` method must use `TaskDecorator` to copy MDC:

```java
@Bean
public TaskExecutor asyncTaskExecutor() {
    ThreadPoolTaskExecutor executor = new ThreadPoolTaskExecutor();
    executor.setTaskDecorator(runnable -> {
        Map<String, String> contextMap = MDC.getCopyOfContextMap();
        return () -> {
            if (contextMap != null) MDC.setContextMap(contextMap);
            try { runnable.run(); } finally { MDC.clear(); }
        };
    });
    return executor;
}
```

### 5.2 CorrelationIdFilter Implementation

```java
package com.pms.shared.web.filter;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.MDC;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.Optional;
import java.util.UUID;

/**
 * Extracts or generates a correlation ID for every HTTP request.
 * Placed first in the filter chain so that all subsequent filters and handlers
 * have the correlationId available in MDC for structured logging.
 *
 * Security note: incoming X-Correlation-ID headers are validated as UUID format
 * to prevent log injection attacks via crafted header values.
 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
public class CorrelationIdFilter extends OncePerRequestFilter {

    public static final String CORRELATION_ID_HEADER = "X-Correlation-ID";
    private static final String CORRELATION_ID_MDC_KEY = "correlationId";
    private static final String UUID_PATTERN =
        "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$";

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain chain) throws ServletException, IOException {
        String correlationId = Optional.ofNullable(request.getHeader(CORRELATION_ID_HEADER))
            .filter(id -> id.matches(UUID_PATTERN))   // reject non-UUID values to prevent log injection
            .orElseGet(() -> UUID.randomUUID().toString());

        MDC.put(CORRELATION_ID_MDC_KEY, correlationId);
        MDC.put("requestMethod", request.getMethod());
        // getRequestURI() returns path only — no query string, no PII leakage
        MDC.put("requestPath", request.getRequestURI());

        // Echo the correlation ID back so clients can correlate their logs with server logs
        response.setHeader(CORRELATION_ID_HEADER, correlationId);

        try {
            chain.doFilter(request, response);
        } finally {
            // CRITICAL: MDC is thread-local. Virtual thread pools reuse threads.
            // Failure to clear MDC causes correlationId bleed between unrelated requests.
            MDC.clear();
        }
    }
}
```

### 5.3 Logback Configuration (logback-spring.xml)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<configuration>

    <!-- Import Spring Boot defaults for console appender in dev -->
    <include resource="org/springframework/boot/logging/logback/defaults.xml"/>

    <!-- ================================================================
         JSON appender — used in staging and production
         logstash-logback-encoder produces one JSON object per log line,
         compatible with CloudWatch Logs Insights query syntax.
    ================================================================ -->
    <appender name="JSON" class="ch.qos.logback.core.ConsoleAppender">
        <encoder class="net.logstash.logback.encoder.LogstashEncoder">
            <!-- Static fields present on every log line -->
            <customFields>{"service":"pms-backend"}</customFields>

            <!-- Rename default fields to match CloudWatch Logs Insights expectations -->
            <fieldNames>
                <timestamp>@timestamp</timestamp>
                <message>message</message>
                <logger>logger</logger>
                <thread>thread</thread>
                <levelValue>[ignore]</levelValue>
            </fieldNames>

            <!-- Include all MDC fields (correlationId, userId, traceId, etc.) -->
            <includeMdcKeyName>correlationId</includeMdcKeyName>
            <includeMdcKeyName>userId</includeMdcKeyName>
            <includeMdcKeyName>userRole</includeMdcKeyName>
            <includeMdcKeyName>propertyId</includeMdcKeyName>
            <includeMdcKeyName>requestMethod</includeMdcKeyName>
            <includeMdcKeyName>requestPath</includeMdcKeyName>
            <includeMdcKeyName>eventId</includeMdcKeyName>
            <includeMdcKeyName>eventType</includeMdcKeyName>
            <includeMdcKeyName>traceId</includeMdcKeyName>
            <includeMdcKeyName>spanId</includeMdcKeyName>

            <!-- Include stack trace for errors as a single JSON field (not multi-line) -->
            <throwableConverter class="net.logstash.logback.stacktrace.ShortenedThrowableConverter">
                <maxDepthPerThrowable>20</maxDepthPerThrowable>
                <maxLength>4096</maxLength>
                <rootCauseFirst>true</rootCauseFirst>
            </throwableConverter>
        </encoder>
    </appender>

    <!-- Plain text appender — used in local development only -->
    <appender name="CONSOLE" class="ch.qos.logback.core.ConsoleAppender">
        <encoder>
            <pattern>%d{HH:mm:ss.SSS} %highlight(%-5level) [%X{correlationId:-no-corr}] %cyan(%logger{36}) - %msg%n%ex</pattern>
        </encoder>
    </appender>

    <!-- Production: JSON to stdout — CloudWatch agent picks up container stdout -->
    <springProfile name="prod,staging">
        <root level="WARN">
            <appender-ref ref="JSON"/>
        </root>
        <logger name="com.pms" level="INFO" additivity="false">
            <appender-ref ref="JSON"/>
        </logger>
        <!-- Reduce framework noise; errors still captured by root -->
        <logger name="org.springframework" level="WARN"/>
        <logger name="org.hibernate.SQL" level="WARN"/>
        <logger name="net.javacrumbs.shedlock" level="INFO"/>
    </springProfile>

    <!-- Development: plain text to console -->
    <springProfile name="dev,test">
        <root level="INFO">
            <appender-ref ref="CONSOLE"/>
        </root>
        <logger name="com.pms" level="DEBUG" additivity="false">
            <appender-ref ref="CONSOLE"/>
        </logger>
        <logger name="org.hibernate.SQL" level="DEBUG"/>
        <logger name="org.hibernate.type.descriptor.sql" level="TRACE"/>
        <logger name="net.javacrumbs.shedlock" level="DEBUG"/>
    </springProfile>

</configuration>
```

### 5.4 Sample Structured Log Output

**Scenario 1: Successful meter reading submission**

```json
{
  "@timestamp": "2026-03-16T14:23:45.123Z",
  "level": "INFO",
  "logger": "com.pms.metering.application.MeteringService",
  "message": "Meter reading recorded successfully",
  "service": "pms-backend",
  "correlationId": "550e8400-e29b-41d4-a716-446655440000",
  "traceId": "4bf92f3577b34da6a3ce929d0e0e4736",
  "spanId": "00f067aa0ba902b7",
  "userId": "e5f6a7b8-0005-0005-0005-000000000005",
  "userRole": "USER",
  "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
  "requestMethod": "POST",
  "requestPath": "/api/v1/meter-chains/a1b2c3d4-0001-0001-0001-000000000001/readings",
  "readingId": "b2c3d4e5-0002-0002-0002-000000000002",
  "meterId": "c3d4e5f6-0003-0003-0003-000000000003",
  "meterChainId": "a1b2c3d4-0001-0001-0001-000000000001",
  "readingDate": "2026-03-16",
  "utilityType": "ELECTRICITY",
  "hasPhoto": true,
  "outboxEventId": "660e9400-e29b-41d4-a716-446655440001",
  "durationMs": 45
}
```

**Scenario 2: Failed profitability calculation — INCOMPLETE_DATA**

```json
{
  "@timestamp": "2026-03-16T14:30:12.456Z",
  "level": "WARN",
  "logger": "com.pms.profitability.application.ProfitabilityCalculationService",
  "message": "Profitability calculation completed with data quality issues",
  "service": "pms-backend",
  "correlationId": "661f9500-e29b-41d4-a716-446655440001",
  "traceId": "5cf03f4688c45eb7b4df030e1f1f5847",
  "spanId": "11a178bb1cb013c8",
  "userId": "e5f6a7b8-0005-0005-0005-000000000005",
  "userRole": "USER",
  "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
  "requestMethod": "GET",
  "requestPath": "/api/v1/properties/d4e5f6a7-0004-0004-0004-000000000004/profitability",
  "periodStart": "2026-01-01",
  "periodEnd": "2026-01-31",
  "dataQuality": "INCOMPLETE_DATA",
  "dataQualityReasons": ["NO_READING_AT_PERIOD_START", "METER_CHAIN_id=a1b2c3d4"],
  "meterChainsWithGaps": 1,
  "meterChainsTotal": 3,
  "durationMs": 112
}
```

**Scenario 3: Token theft detected**

```json
{
  "@timestamp": "2026-03-16T02:15:33.789Z",
  "level": "ERROR",
  "logger": "com.pms.identity.application.AuthService",
  "message": "SECURITY: Refresh token reuse detected — token family revoked",
  "service": "pms-backend",
  "correlationId": "772a0600-e29b-41d4-a716-446655440002",
  "traceId": "6da14a5799d56fc8c5ef141f2a2a6958",
  "spanId": "22b289cc2dc124d9",
  "requestMethod": "POST",
  "requestPath": "/api/v1/auth/refresh",
  "userId": "e5f6a7b8-0005-0005-0005-000000000005",
  "tokenFamilyId": "fam-uuid-0001-0001-0001-000000000001",
  "ipAddress": "203.0.113.42",
  "userAgent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)",
  "revokedTokenCount": 3,
  "action": "ALL_FAMILY_TOKENS_REVOKED",
  "outboxEventType": "identity.token-theft.detected"
}
```

**Scenario 4: Outbox event processing failure — retry scheduled**

```json
{
  "@timestamp": "2026-03-16T14:35:00.001Z",
  "level": "WARN",
  "logger": "com.pms.shared.outbox.OutboxWorker",
  "message": "Outbox event processing failed — retry scheduled",
  "service": "pms-backend",
  "eventId": "550e8400-e29b-41d4-a716-446655440000",
  "eventType": "metering.meter-reading.recorded",
  "aggregateId": "a1b2c3d4-0001-0001-0001-000000000001",
  "aggregateType": "MeterChain",
  "retryCount": 2,
  "maxRetries": 5,
  "nextRetryAt": "2026-03-16T14:35:04.000Z",
  "errorClass": "org.springframework.dao.TransientDataAccessException",
  "errorMessage": "could not execute statement; SQL [n/a]; constraint [uq_processed_events_event_consumer]",
  "processingDurationMs": 23
}
```

**Scenario 5: Database connection error**

```json
{
  "@timestamp": "2026-03-16T15:01:22.333Z",
  "level": "ERROR",
  "logger": "com.pms.metering.infrastructure.persistence.MeterChainJpaRepository",
  "message": "Database connection failed — HikariCP pool exhausted",
  "service": "pms-backend",
  "correlationId": "883b1700-e29b-41d4-a716-446655440003",
  "traceId": "7eb25b68aae67ad9d6f0252a3b3b7069",
  "spanId": "33c39add3ed235ea",
  "userId": "e5f6a7b8-0005-0005-0005-000000000005",
  "requestMethod": "POST",
  "requestPath": "/api/v1/meter-chains/a1b2c3d4-0001-0001-0001-000000000001/readings",
  "hikariPoolActive": 20,
  "hikariPoolMax": 20,
  "hikariPoolPending": 7,
  "errorClass": "com.zaxxer.hikari.pool.HikariPool$PoolInitializationException",
  "errorMessage": "Connection is not available, request timed out after 5000ms",
  "stack_trace": "com.zaxxer.hikari.pool.HikariPool$PoolInitializationException: Connection is not available..."
}
```

### 5.5 Log Volume Estimation and Retention

| Scenario | Users | Requests/Day | Avg Log Size | Raw Volume/Day | Raw Volume/Month |
|---|---|---|---|---|---|
| MVP baseline | 50 | 5,000 | 500 bytes | 2.5 MB | 75 MB |
| 6-month growth | 200 | 20,000 | 500 bytes | 10 MB | 300 MB |
| 12-month projection | 500 | 50,000 | 500 bytes | 25 MB | 750 MB |

**CloudWatch Logs retention policy:**

| Log Group | Environment | Hot Retention | Archive |
|---|---|---|---|
| `/pms/prod/application` | Production | 30 days | 1 year (S3 via CWL export) |
| `/pms/prod/alb-access` | Production | 90 days | 7 years (regulatory — financial system) |
| `/pms/staging/application` | Staging | 7 days | None |
| `/pms/prod/audit` (structured audit events) | Production | 90 days | 7 years |

**CloudWatch Logs cost estimate (12-month scale, 750 MB/month ingestion):**
- Ingestion: 750 MB × $0.50/GB = $0.375/month
- Storage (30-day hot): 750 MB × $0.03/GB = $0.023/month
- Total CloudWatch Logs: approximately **$0.40/month** at 12-month scale — negligible.

**Never log:**
- Passwords or password hashes
- Raw refresh tokens or access tokens (log token IDs only)
- Full meter reading values in bulk export contexts (privacy)
- S3 pre-signed URLs (contain auth credentials)
- PII in query strings (use request path without query string in MDC)

---

## 6. Distributed Tracing

### 6.1 Maven Dependencies

```xml
<!-- pom.xml — tracing dependencies (Spring Boot 3.x auto-configures when present) -->

<!-- Micrometer Tracing API + Brave bridge -->
<dependency>
    <groupId>io.micrometer</groupId>
    <artifactId>micrometer-tracing-bridge-brave</artifactId>
    <!-- version managed by Spring Boot BOM -->
</dependency>

<!-- Zipkin reporter — sends spans to Zipkin or AWS X-Ray via OTLP -->
<dependency>
    <groupId>io.zipkin.reporter2</groupId>
    <artifactId>zipkin-reporter-brave</artifactId>
</dependency>

<!-- Brave Spring MVC instrumentation — auto-instruments all HTTP handlers -->
<dependency>
    <groupId>io.zipkin.brave</groupId>
    <artifactId>brave-instrumentation-spring-webmvc</artifactId>
</dependency>

<!-- For AWS X-Ray integration in production (alternative to Zipkin) -->
<!-- Uncomment when X-Ray daemon is available in ECS task -->
<!--
<dependency>
    <groupId>io.micrometer</groupId>
    <artifactId>micrometer-tracing-bridge-otel</artifactId>
</dependency>
<dependency>
    <groupId>io.opentelemetry</groupId>
    <artifactId>opentelemetry-exporter-otlp</artifactId>
</dependency>
-->
```

### 6.2 Tracing Configuration (application.yml)

```yaml
management:
  tracing:
    sampling:
      probability: 0.1        # 10% of requests in production — cost control
    propagation:
      type: b3                # B3 headers — compatible with Zipkin and AWS X-Ray
  zipkin:
    tracing:
      endpoint: ${ZIPKIN_ENDPOINT:http://localhost:9411/api/v2/spans}
      connect-timeout: 1s
      read-timeout: 10s

# Tracing auto-configuration in Spring Boot 3 injects traceId and spanId
# into MDC automatically when micrometer-tracing-bridge-brave is on classpath.
# No additional MDC configuration required — traceId/spanId appear in all log lines.
```

**Environment-specific overrides:**

```yaml
# application-prod.yml addition
management:
  tracing:
    sampling:
      probability: 0.05       # Reduce to 5% in prod to control X-Ray costs
```

### 6.3 Custom Sampler — Always Sample Errors and Slow Requests

```java
package com.pms.shared.tracing;

import brave.SamplerFunction;
import brave.http.HttpRequest;
import brave.http.HttpRequestSampling;
import brave.http.HttpSampler;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * Custom HTTP sampler that overrides the probability-based default:
 * - Always samples authentication endpoints (security audit value)
 * - Probability-based sampling (10%) for all other endpoints
 *
 * Note: errors and slow requests cannot be detected at request START time.
 * They are handled by the response filter which sets a custom trace tag
 * "force.export=true" on the span — Brave then forces export regardless of
 * sampling decision. This is configured via the SpanCustomizer in the
 * GlobalExceptionHandler.
 */
@Configuration
public class TracingConfiguration {

    private static final float SAMPLE_PROBABILITY = 0.10f;

    @Bean
    public HttpSampler httpSampler() {
        return new HttpSampler() {
            @Override
            public <Req> Boolean trySample(HttpRequestSampling<Req> request) {
                String path = request.path();
                // Always sample auth endpoints — every login/logout is a security event
                if (path != null && path.startsWith("/api/v1/auth/")) {
                    return true;
                }
                // Always sample financial calculation endpoints
                if (path != null && path.contains("/profitability")) {
                    return true;
                }
                // Always sample meter reading submissions — durability-critical
                if (path != null && path.contains("/readings") &&
                    request.method().equals("POST")) {
                    return true;
                }
                // Probability sampling for everything else
                return Math.random() < SAMPLE_PROBABILITY ? true : null;
            }
        };
    }
}
```

**Force-export for errors and slow requests** (in `GlobalExceptionHandler` and response filter):

```java
// In GlobalExceptionHandler — force trace export on any 5xx
@ExceptionHandler(Exception.class)
public ResponseEntity<ErrorResponse> handleUnexpected(Exception ex,
                                                       HttpServletRequest request) {
    // Tag the current span to force export regardless of sampling decision
    Span currentSpan = tracer.currentSpan();
    if (currentSpan != null) {
        currentSpan.tag("error", "true")
                   .tag("error.class", ex.getClass().getSimpleName())
                   .error(ex);
        // Brave: setting error on a span forces export
    }
    // ... rest of error handling
}
```

### 6.4 Trace Context Propagation Through Outbox

When a `MeterReadingRecorded` event is written to the outbox, the current trace context must be stored so the `OutboxWorker` can continue the trace when processing the event asynchronously.

**Outbox schema addition (Flyway migration `V12__add_trace_context_to_outbox.sql`):**

```sql
-- Add trace context storage to outbox for async trace propagation
ALTER TABLE shared.outbox_events
    ADD COLUMN trace_context JSONB NULL;

COMMENT ON COLUMN shared.outbox_events.trace_context IS
    'B3 trace context (traceId, spanId, sampled) for distributed trace propagation
     through async outbox processing. Null = tracing not active when event was written.';
```

**Storing trace context in `OutboxEntry`:**

```java
package com.pms.shared.outbox;

import brave.Tracing;
import brave.propagation.TraceContext;
import brave.propagation.B3Propagation;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Component;

import java.util.HashMap;
import java.util.Map;

@Component
public class TraceContextCapture {

    private final Tracing tracing;
    private final ObjectMapper objectMapper;

    public TraceContextCapture(Tracing tracing, ObjectMapper objectMapper) {
        this.tracing = tracing;
        this.objectMapper = objectMapper;
    }

    /**
     * Captures current Brave trace context as a JSON map for storage in outbox_events.trace_context.
     * Returns null if no active trace (tracing disabled or not sampled).
     */
    public String captureCurrentContext() {
        TraceContext context = tracing.currentTraceContext().get();
        if (context == null) return null;
        try {
            Map<String, String> ctx = new HashMap<>();
            ctx.put("traceId", context.traceIdString());
            ctx.put("spanId", context.spanIdString());
            ctx.put("sampled", context.sampled() == null ? "null" : context.sampled().toString());
            return objectMapper.writeValueAsString(ctx);
        } catch (Exception e) {
            return null;  // tracing must never break business logic
        }
    }
}
```

**Restoring trace context in `OutboxWorker`:**

```java
// In OutboxWorker.processEntry(OutboxEntry entry):
private void processWithTraceContext(OutboxEntry entry) {
    if (entry.getTraceContext() != null) {
        // Restore B3 context so this processing span is a child of the original request span
        Map<String, String> ctx = parseTraceContext(entry.getTraceContext());
        TraceContext restoredContext = buildTraceContext(ctx);
        try (Tracer.SpanInScope scope = tracer.startScopedSpanWithParent(
                "pms.outbox.process", restoredContext)) {
            dispatchEntry(entry);
        }
    } else {
        // No parent context — start a new root span
        Span span = tracer.nextSpan().name("pms.outbox.process").start();
        try (Tracer.SpanInScope scope = tracer.withSpanInScope(span)) {
            dispatchEntry(entry);
        } finally {
            span.finish();
        }
    }
}
```

### 6.5 Key Spans to Instrument

| Operation | Span Name | Required Tags | Auto or Manual |
|---|---|---|---|
| HTTP request handling | `http.server.requests` | `method`, `uri`, `status` (HTTP status code), `outcome` | Auto — Spring MVC + Brave |
| Profitability calculation | `pms.profitability.calculate` | `propertyId`, `periodStart`, `periodEnd`, `dataQuality` | Manual — `@NewSpan` on `ProfitabilityCalculationService.calculate()` |
| Meter reading submission | `pms.meter.reading.record` | `meterId`, `meterChainId`, `utilityType` | Manual — `@NewSpan` on `MeteringService.recordReading()` |
| Outbox event processing | `pms.outbox.process` | `eventType`, `eventId`, `retryCount`, `consumer` | Manual — in `OutboxWorker.processEntry()` |
| JPA/Hibernate queries | `jpa.query` | entity, operation (SELECT/INSERT/UPDATE) | Auto — Hibernate + Brave JDBC instrumentation |
| S3 operations | `aws.s3.{operation}` | `bucket`, `key` (sanitized — no PII), `operation` | Auto — AWS SDK v2 OpenTelemetry instrumentation |
| Redis commands (ShedLock / Bucket4j) | `redis.command` | `command`, `key` (sanitized) | Auto — Brave Redis instrumentation (Lettuce) |
| Financial precision calculation | `pms.financial.precision.calculate` | `step` (consumption/tariff/fixedcost/income/total), `currency` | Manual — in `ProfitabilityCalculationService` sub-steps |
| Token validation | `pms.auth.token.validate` | `tokenType` (access/refresh), `outcome` (valid/expired/revoked) | Manual — in `JwtVerifier` |

### 6.6 Sampling Strategy Summary

| Request Category | Sample Rate | Rationale |
|---|---|---|
| Auth endpoints (`/api/v1/auth/**`) | 100% | Security audit — every auth event is forensically relevant |
| Meter reading submission (`POST */readings`) | 100% | Durability-critical — must be able to trace any lost reading |
| Profitability calculation | 100% | Financial correctness — every wrong result must be traceable |
| All other endpoints (normal traffic) | 10% | Cost control — $0 at MVP scale; adjust at 500 users |
| 5xx error responses | 100% | Always export error traces regardless of initial sampling |
| Slow responses (> 1s) | 100% | Performance outliers must be traceable |
| Health check endpoints (`/actuator/**`) | 0% | Noise — no diagnostic value |


---

## 7. Custom Health Indicators

### 7.1 Actuator Health Group Configuration

```yaml
# application.yml — health endpoint grouping for ECS liveness/readiness probes
management:
  endpoint:
    health:
      show-details: when-authorized   # Production: never; staging: when-authorized
      probes:
        enabled: true
  health:
    livenessstate:
      enabled: true
    readinessstate:
      enabled: true
    group:
      liveness:
        # Liveness: is the JVM alive? Only local checks — no external dependencies.
        # External dependency failure must NOT restart the pod (that makes things worse).
        include: livenessState, diskSpace
        show-details: always
      readiness:
        # Readiness: is the app ready to accept traffic? Check all dependencies.
        # If readiness fails, ALB stops sending requests. Pod is NOT restarted.
        include: readinessState, db, redis, outbox, s3
        show-details: when-authorized
```

**Liveness vs readiness distinction — why it matters:**

A liveness probe failure causes ECS/Kubernetes to **kill and restart** the container. Checking database connectivity in the liveness probe means one Redis or RDS blip kills all pods simultaneously — turning a 30-second degradation into a full outage requiring cold restart. The liveness probe checks only that the JVM is alive and not deadlocked. The readiness probe checks external dependencies and removes the task from ALB load balancing until dependencies recover.

### 7.2 OutboxHealthIndicator

```java
package com.pms.shared.outbox.health;

import com.pms.shared.outbox.OutboxRepository;
import com.pms.shared.outbox.OutboxStatus;
import org.springframework.boot.actuate.health.Health;
import org.springframework.boot.actuate.health.HealthIndicator;
import org.springframework.stereotype.Component;

/**
 * Reports outbox worker health based on pending and failed event counts.
 *
 * Statuses:
 *   UP      — no failed events, pending count below warning threshold
 *   WARNING — pending count elevated (backlog building) but no failures
 *   DOWN    — any failed (dead-lettered) events, OR pending count above critical threshold
 *
 * Included in the READINESS health group. A DOWN outbox does not make the
 * service unable to accept requests — meter readings can still be submitted.
 * However it signals that profitability data may become stale.
 */
@Component("outbox")
public class OutboxHealthIndicator implements HealthIndicator {

    private static final long BACKLOG_WARNING_THRESHOLD = 50L;
    private static final long BACKLOG_DOWN_THRESHOLD = 500L;

    private final OutboxRepository outboxRepository;

    public OutboxHealthIndicator(OutboxRepository outboxRepository) {
        this.outboxRepository = outboxRepository;
    }

    @Override
    public Health health() {
        long pendingCount = outboxRepository.countByStatus(OutboxStatus.PENDING);
        long processingCount = outboxRepository.countByStatus(OutboxStatus.PROCESSING);
        long failedCount = outboxRepository.countByStatus(OutboxStatus.FAILED);

        if (failedCount > 0) {
            // Dead-lettered events require manual intervention (RB-02 runbook)
            return Health.down()
                .withDetail("status", "FAILED_EVENTS_PRESENT")
                .withDetail("failedEvents", failedCount)
                .withDetail("pendingEvents", pendingCount)
                .withDetail("processingEvents", processingCount)
                .withDetail("action", "Review failed events via GET /admin/outbox/failed")
                .withDetail("runbook", "RB-02")
                .build();
        }

        if (pendingCount > BACKLOG_DOWN_THRESHOLD) {
            return Health.down()
                .withDetail("status", "BACKLOG_CRITICAL")
                .withDetail("pendingEvents", pendingCount)
                .withDetail("criticalThreshold", BACKLOG_DOWN_THRESHOLD)
                .withDetail("runbook", "RB-02")
                .build();
        }

        if (pendingCount > BACKLOG_WARNING_THRESHOLD) {
            // Custom WARNING status — between UP and DOWN
            return Health.status("WARNING")
                .withDetail("status", "BACKLOG_ELEVATED")
                .withDetail("pendingEvents", pendingCount)
                .withDetail("warningThreshold", BACKLOG_WARNING_THRESHOLD)
                .build();
        }

        return Health.up()
            .withDetail("pendingEvents", pendingCount)
            .withDetail("processingEvents", processingCount)
            .withDetail("failedEvents", 0)
            .build();
    }
}
```

### 7.3 S3HealthIndicator

```java
package com.pms.filestorage.health;

import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.actuate.health.Health;
import org.springframework.boot.actuate.health.HealthIndicator;
import org.springframework.stereotype.Component;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.HeadBucketRequest;
import software.amazon.awssdk.core.exception.SdkException;

import java.time.Duration;
import java.time.Instant;

/**
 * Checks S3 bucket accessibility via a lightweight HeadBucket call.
 *
 * HeadBucket is chosen over ListObjects because:
 * - It returns immediately once the bucket is confirmed to exist and be accessible
 * - It does not enumerate any objects (no data transfer, minimal IAM permissions)
 * - It is the standard AWS health check pattern for S3 connectivity
 *
 * A 3-second timeout is enforced. S3 latency > 3 seconds indicates a networking
 * issue in the ECS task's VPC endpoint configuration.
 */
@Component("s3")
public class S3HealthIndicator implements HealthIndicator {

    private final S3Client s3Client;
    private final String bucketName;
    private final Timer s3HealthCheckTimer;

    public S3HealthIndicator(S3Client s3Client,
                              @Value("${pms.storage.bucket-name}") String bucketName,
                              MeterRegistry meterRegistry) {
        this.s3Client = s3Client;
        this.bucketName = bucketName;
        this.s3HealthCheckTimer = Timer.builder("pms.s3.health.check.duration")
            .description("Duration of S3 health check HeadBucket call")
            .register(meterRegistry);
    }

    @Override
    public Health health() {
        Instant start = Instant.now();
        try {
            s3Client.headBucket(HeadBucketRequest.builder()
                .bucket(bucketName)
                .build());

            long latencyMs = Duration.between(start, Instant.now()).toMillis();
            s3HealthCheckTimer.record(Duration.ofMillis(latencyMs));

            return Health.up()
                .withDetail("bucket", bucketName)
                .withDetail("latencyMs", latencyMs)
                .build();

        } catch (SdkException e) {
            long latencyMs = Duration.between(start, Instant.now()).toMillis();
            return Health.down()
                .withDetail("bucket", bucketName)
                .withDetail("latencyMs", latencyMs)
                .withDetail("errorType", e.getClass().getSimpleName())
                .withDetail("errorMessage", e.getMessage())
                .withException(e)
                .build();
        }
    }
}
```

### 7.4 DatabaseHealthIndicator (Extended)

Spring Boot auto-configures a basic `DataSourceHealthIndicator` that runs `SELECT 1`. The extended version adds Flyway migration status and HikariCP pool metrics:

```java
package com.pms.shared.health;

import com.zaxxer.hikari.HikariDataSource;
import com.zaxxer.hikari.HikariPoolMXBean;
import org.flywaydb.core.Flyway;
import org.flywaydb.core.api.MigrationInfo;
import org.springframework.boot.actuate.health.Health;
import org.springframework.boot.actuate.health.HealthIndicator;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import javax.sql.DataSource;

/**
 * Extended database health indicator that validates:
 * 1. Basic connectivity — each module schema is accessible
 * 2. Flyway migration status — applied version matches expected
 * 3. HikariCP pool metrics — active/idle/pending connection counts
 *
 * Registered as "db" to replace Spring Boot's default DataSourceHealthIndicator.
 * Included in the READINESS group — pool exhaustion or migration mismatch
 * should remove the task from rotation, not kill it.
 */
@Component("db")
public class DatabaseHealthIndicator implements HealthIndicator {

    private final JdbcTemplate jdbcTemplate;
    private final HikariDataSource hikariDataSource;
    private final Flyway flyway;

    public DatabaseHealthIndicator(DataSource dataSource,
                                    HikariDataSource hikariDataSource,
                                    Flyway flyway) {
        this.jdbcTemplate = new JdbcTemplate(dataSource);
        this.hikariDataSource = hikariDataSource;
        this.flyway = flyway;
    }

    @Override
    public Health health() {
        try {
            // 1. Basic connectivity — check each module schema is accessible
            jdbcTemplate.queryForObject(
                "SELECT count(*) FROM identity.user_accounts LIMIT 0", Integer.class);
            jdbcTemplate.queryForObject(
                "SELECT count(*) FROM metering.meter_chains LIMIT 0", Integer.class);
            jdbcTemplate.queryForObject(
                "SELECT count(*) FROM shared.outbox_events LIMIT 0", Integer.class);

            // 2. Flyway migration status
            MigrationInfo current = flyway.info().current();
            String appliedVersion = current != null ? current.getVersion().getVersion() : "unknown";

            // 3. HikariCP pool metrics
            HikariPoolMXBean pool = hikariDataSource.getHikariPoolMXBean();
            int active = pool.getActiveConnections();
            int idle = pool.getIdleConnections();
            int waiting = pool.getThreadsAwaitingConnection();
            int total = pool.getTotalConnections();
            int max = hikariDataSource.getMaximumPoolSize();

            Health.Builder builder = active < max * 0.9 ? Health.up() : Health.status("WARNING");

            return builder
                .withDetail("flywayVersion", appliedVersion)
                .withDetail("pool.active", active)
                .withDetail("pool.idle", idle)
                .withDetail("pool.waiting", waiting)
                .withDetail("pool.total", total)
                .withDetail("pool.max", max)
                .withDetail("pool.utilizationPct",
                    total > 0 ? String.format("%.1f%%", (active * 100.0 / max)) : "0%")
                .build();

        } catch (Exception e) {
            return Health.down()
                .withDetail("errorType", e.getClass().getSimpleName())
                .withDetail("errorMessage", e.getMessage())
                .withException(e)
                .build();
        }
    }
}
```

### 7.5 Micrometer Metrics Registration

All custom Micrometer metrics used by SLOs and alerts must be registered at application startup, not lazily on first use. Lazy registration causes gaps in CloudWatch when a metric has never been emitted (alarm treats missing metric as breach):

```java
package com.pms.shared.metrics;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.Gauge;
import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import org.springframework.stereotype.Component;
import jakarta.annotation.PostConstruct;

import java.util.concurrent.atomic.AtomicLong;

/**
 * Registers all PMS custom metrics eagerly at startup.
 * Eager registration prevents CloudWatch from treating "metric not yet emitted"
 * as a zero value, which would falsely trigger absence-based alarms.
 */
@Component
public class PmsMetricsRegistrar {

    private final MeterRegistry registry;

    // Gauge backing values — must be held as fields (GC-safe)
    public final AtomicLong outboxPendingCount = new AtomicLong(0);
    public final AtomicLong outboxFailedCount = new AtomicLong(0);
    public final AtomicLong meterReadingDurabilityGap = new AtomicLong(0);

    public PmsMetricsRegistrar(MeterRegistry registry) {
        this.registry = registry;
    }

    @PostConstruct
    public void registerAll() {
        // SLO-04 — durability gap (submitted vs persisted)
        Counter.builder("pms.meter.readings.submitted.total")
            .description("Meter readings submitted via API (incremented on successful INSERT, before commit)")
            .register(registry);
        Counter.builder("pms.meter.readings.persisted.total")
            .description("Meter readings confirmed persisted (incremented in AFTER_COMMIT listener)")
            .register(registry);

        // SLO-03 — outbox health
        Gauge.builder("pms.outbox.pending", outboxPendingCount, AtomicLong::get)
            .description("Current count of PENDING outbox events awaiting processing")
            .register(registry);
        Gauge.builder("pms.outbox.failed.count", outboxFailedCount, AtomicLong::get)
            .description("Current count of FAILED (dead-lettered) outbox events")
            .register(registry);
        Counter.builder("pms.outbox.events.sent.total")
            .description("Total outbox events successfully dispatched")
            .register(registry);
        Counter.builder("pms.outbox.events.failed.total")
            .description("Total outbox events dead-lettered after max retries")
            .register(registry);

        // SLO-05 — file upload tracking
        Counter.builder("pms.files.upload.initiated.total")
            .description("Pre-signed URLs generated (upload sessions initiated)")
            .register(registry);
        Counter.builder("pms.files.upload.confirmed.total")
            .description("File uploads confirmed by client callback")
            .register(registry);
        Counter.builder("pms.files.upload.expired.total")
            .description("File uploads expired without confirmation (cleaned up by orphan job)")
            .register(registry);

        // SLO-01/RR-01 — financial calculation health
        Counter.builder("pms.profitability.calculations.total")
            .description("Total profitability calculations executed")
            .tag("dataQuality", "COMPLETE")
            .register(registry);
        Counter.builder("pms.profitability.errors.total")
            .description("Profitability calculations that threw an unhandled exception")
            .register(registry);
        Counter.builder("pms.profitability.tariff.gaps.total")
            .description("Tariff gap detections during calculation (open question A-03)")
            .register(registry);

        // Security metrics
        Counter.builder("pms.auth.token.theft.total")
            .description("Token family revocations triggered by refresh token reuse")
            .register(registry);
        Counter.builder("pms.auth.login.failed.total")
            .description("Failed login attempts (wrong password or non-existent user)")
            .register(registry);

        // Concurrent replacement conflict counter
        Counter.builder("pms.meter.replacement.concurrent.conflicts.total")
            .description("Meter replacement attempts rejected due to concurrent lock")
            .register(registry);

        // Audit gap counter
        Counter.builder("pms.audit.events.missed.total")
            .description("Audit log writes that failed (should always be zero)")
            .register(registry);
    }
}
```

---

## 8. Capacity Planning

### 8.1 MVP Baseline (Months 1–3, ~50 Users)

| Resource | Metric | Value |
|---|---|---|
| Concurrent users (peak) | Simultaneous active sessions | 5–10 |
| Requests per day | All API calls | ~5,000 |
| Requests per second (peak) | Burst during business hours | ~2 req/s |
| Meter readings per day | New readings ingested | ~500 |
| Profitability calculations per day | User-initiated calculations | ~200 |
| Outbox events per day | Integration events processed | ~600 |
| S3 uploads per day | Photos + contract documents | ~100 |
| DB write IOPS | Writes (readings + outbox + audit) | ~50 IOPS sustained |
| DB read IOPS | Reads (queries, calculations) | ~200 IOPS sustained |
| DB storage growth | New data per month | ~50 MB/month |

**Infrastructure configuration for MVP:**

| Component | Config | Monthly Cost (est.) |
|---|---|---|
| ECS Fargate | 2 tasks × 1 vCPU / 2 GB RAM | ~$60/month |
| RDS PostgreSQL 16 | db.t3.medium (2 vCPU / 4 GB), Multi-AZ | ~$120/month |
| ElastiCache Redis | cache.t3.micro (0.5 GB), single-AZ | ~$15/month |
| S3 | Standard storage, ~5 GB/month | ~$0.12/month |
| CloudWatch | Logs + metrics + alarms | ~$10/month |
| ALB | Application load balancer | ~$20/month |
| **Total MVP** | | **~$225/month** |

### 8.2 Growth Projection (Month 12, ~500 Users)

| Resource | MVP (month 1) | Month 6 | Month 12 |
|---|---|---|---|
| Concurrent users (peak) | 10 | 50 | 100 |
| Requests per day | 5,000 | 25,000 | 50,000 |
| Meter readings per day | 500 | 2,500 | 5,000 |
| Profitability calculations per day | 200 | 1,000 | 2,000 |
| Outbox events per day | 600 | 3,000 | 6,000 |
| DB storage total | 50 MB | 300 MB | 1.5 GB |
| ECS tasks (sustained) | 2 | 3–4 | 4–6 |
| RDS instance | db.t3.medium | db.t3.medium | db.r6g.large |

**Upgrade triggers:**

| Component | Trigger | Action | Lead Time |
|---|---|---|---|
| RDS instance | CPU > 70% sustained for 1 week | Upgrade to db.r6g.large ($300/month vs $120/month) | 1 week (plan and schedule maintenance window) |
| ElastiCache | Memory > 70% sustained for 3 days | Upgrade to cache.r6g.large | 1 day |
| ECS task memory | `jvm.memory.used{area=heap}` > 80% at baseline (not burst) | Increase task definition memory from 2 GB to 4 GB | 1 hour (ECS rolling deploy) |
| RDS connections | Active connections > 120 (60% of 200 max) | Enable RDS Proxy | 1 week (test in staging) |
| S3 | Monthly cost > $50 | Review retention; enable Intelligent-Tiering | 1 day |

### 8.3 ECS Auto-Scaling Policy

```json
{
  "ScalableTarget": {
    "ServiceNamespace": "ecs",
    "ResourceId": "service/pms-cluster/pms-backend",
    "ScalableDimension": "ecs:service:DesiredCount",
    "MinCapacity": 2,
    "MaxCapacity": 10
  },
  "ScalingPolicies": [
    {
      "PolicyName": "pms-cpu-scaling",
      "PolicyType": "TargetTrackingScaling",
      "TargetTrackingScalingPolicyConfiguration": {
        "TargetValue": 60.0,
        "PredefinedMetricSpecification": {
          "PredefinedMetricType": "ECSServiceAverageCPUUtilization"
        },
        "ScaleOutCooldown": 120,
        "ScaleInCooldown": 300
      }
    },
    {
      "PolicyName": "pms-memory-scaling",
      "PolicyType": "TargetTrackingScaling",
      "TargetTrackingScalingPolicyConfiguration": {
        "TargetValue": 75.0,
        "PredefinedMetricSpecification": {
          "PredefinedMetricType": "ECSServiceAverageMemoryUtilization"
        },
        "ScaleOutCooldown": 120,
        "ScaleInCooldown": 300
      }
    },
    {
      "PolicyName": "pms-request-count-scaling",
      "PolicyType": "TargetTrackingScaling",
      "TargetTrackingScalingPolicyConfiguration": {
        "TargetValue": 100.0,
        "PredefinedMetricSpecification": {
          "PredefinedMetricType": "ALBRequestCountPerTarget",
          "ResourceLabel": "app/pms-alb/xxx/targetgroup/pms-tg/yyy"
        },
        "ScaleOutCooldown": 60,
        "ScaleInCooldown": 300
      }
    }
  ]
}
```

**Scale-out vs scale-in asymmetry:** Scale-out cooldown is 60–120 seconds (respond to load quickly). Scale-in cooldown is 300 seconds (do not remove capacity during transient dips — costs more to spin up a new task than to idle an existing one for 5 minutes).

### 8.4 Database Connection Pool Sizing Analysis

**The connection ceiling problem:**

| ECS Tasks | HikariCP per Task | Total DB Connections | RDS `max_connections` (db.t3.medium) | Headroom |
|---|---|---|---|---|
| 2 (MVP) | 20 | 40 | 170 | 130 connections free |
| 5 | 20 | 100 | 170 | 70 connections free |
| 8 | 20 | 160 | 170 | 10 connections — critical |
| 10 | 20 | 200 | 170 | **EXCEEDED — connection errors** |

**Resolution:** Enable RDS Proxy at 6+ tasks. RDS Proxy multiplexes application connections:

```
ECS tasks → RDS Proxy (manages up to 200 upstream connections) → RDS PostgreSQL
           100 app connections from 5 tasks              → 20 actual DB connections
```

RDS Proxy adds ~1ms latency per query but eliminates connection exhaustion. Cost: ~$30/month. Implement before reaching 6 tasks.

**Alternative (no RDS Proxy):** Reduce HikariCP `maximum-pool-size` to 15 per task, accepting 150 connections at 10 tasks. Trade-off: higher connection wait time under load. Acceptable only if `connection-timeout` is raised to 10 seconds.

### 8.5 Bottleneck Identification — Order of Impact

**Bottleneck 1: RDS connections (hits at ~8 ECS tasks with current HikariCP config)**
- Detection: `hikaricp.connections.pending > 0` sustained + `DatabaseConnections` approaching 170
- Resolution: RDS Proxy (preferred) or reduce `maximum-pool-size` to 15
- Timeline: implement before 6th ECS task is added

**Bottleneck 2: Single-threaded OutboxWorker (hits at ~5,000 events/day)**
- Detection: `pms.outbox.pending` growing faster than processing rate
- At MVP 600 events/day with 1-second poll interval: 0% backlog risk
- At 6,000 events/day: worker must process ~7 events/second — single-threaded with 1s interval = 100 events/batch, well within capacity
- Resolution (if needed): increase batch size from 100 to 500; add second worker on separate ShedLock key

**Bottleneck 3: Profitability calculation CPU (hits at ~2,000 calculations/day with complex meter chains)**
- Detection: `pms.profitability.calculate` timer P95 > 2 seconds; ECS CPU spike on calculation requests
- At MVP 200 calculations/day: negligible CPU impact
- At 2,000 calculations/day with 10 meters/property: profiling required
- Resolution (V2): extract ProfitabilityModule to dedicated ECS service with separate auto-scaling

**Bottleneck 4: RDS IOPS (hits at ~10,000 readings/day)**
- Detection: RDS `WriteLatency` > 50ms sustained; `ReadLatency` > 10ms for calculation queries
- Resolution: upgrade from gp2 to gp3 storage with explicit IOPS provisioning (3,000 → 6,000 IOPS at same cost)

**Bottleneck 5: S3 pre-signed URL generation (not expected at MVP scale)**
- S3Presigner is local (no S3 API call on presign) — not a bottleneck
- Only bottleneck if AWS SDK v2 `S3Presigner` initialization is called per-request (must be a singleton bean — verified in Phase 3 architecture)


---

## 9. Incident Response

### 9.1 Severity Levels

| Level | Definition | Criteria | Initial Response | Resolution Target | Post-Mortem |
|---|---|---|---|---|---|
| SEV1 | Data loss or financial data corruption in production | Meter reading not persisted; profitability calculates wrong result; all users locked out; security breach (token theft confirmed) | PagerDuty phone call, any time of day/night. Acknowledge within **15 minutes** | **4 hours** | Mandatory within **48 hours** |
| SEV2 | SLO breach or service degradation affecting >10% of users | API error rate > 1% sustained; outbox backlog > 100; P95 > 500ms sustained; single ECS task down | PagerDuty. Acknowledge within **30 minutes** (business hours) / **1 hour** (off-hours) | **8 hours** | Mandatory within **5 business days** |
| SEV3 | Performance degradation, single non-critical component failure | Redis latency elevated; 1 of N ECS tasks unhealthy; file upload expired rate elevated; S3 slow | Slack `#pms-alerts`. Acknowledge within **4 hours** | **Next business day** | Optional, encouraged |
| SEV4 | Informational, trend concern | Storage growing unexpectedly; elevated 4xx rate; dependency version approaching EOL | Slack `#pms-monitoring`. Acknowledge within **next business day** | **Within 1 week** | Not required |

### 9.2 Incident Response Process

```
1. Alert fires → CloudWatch Alarm → SNS → Lambda → PagerDuty (SEV1/SEV2) or Slack (SEV3/SEV4)

2. On-call engineer acknowledges within SLA:
   - Open incident Slack channel: #incident-{YYYY-MM-DD}-{short-description}
     Example: #incident-2026-03-16-meter-reading-loss

3. Assess severity (confirm or downgrade based on actual impact):
   - Is data lost? → SEV1
   - Is financial data wrong? → SEV1
   - Are all users affected? → SEV1
   - Are >10% of users affected? → SEV2
   - Is it a single component / no data impact? → SEV3

4. Assign roles:
   - Incident Commander (IC): leads investigation, makes go/no-go decisions
   - Communications Lead: posts status updates; never the same person as IC
   - Subject Matter Expert (SME): domain expert if available

5. Investigate using the relevant runbook (links below):
   - RB-01: High API error rate → check logs, ECS, RDS, recent deploys
   - RB-02: Outbox worker backlog → check pending/failed counts, consumer errors
   - RB-03: Financial calculation error → identify scope, mark stale, recalculate
   - RB-04: Database connection exhaustion → reduce tasks, kill blocking transactions
   - RB-05: ECS task OOM → increase memory, identify heap leak
   - RB-06: RDS failover → wait for HikariCP reconnect, verify recovery
   - RB-07: Flyway migration failure → stop deploy, fix in new migration file

6. Communicate status to stakeholders:
   - SEV1: every 30 minutes in #incident channel
   - SEV2: every 2 hours in #incident channel
   - Template: "Status update {HH:MM}: We are investigating {issue}. Current impact: {description}.
     Next update in {N} minutes."

7. Resolve and close:
   - Verify fix with smoke test on the affected endpoint
   - Confirm metric returns to normal (CloudWatch alarm returns to OK state)
   - Close incident channel with summary message

8. Post-mortem (SEV1/SEV2 mandatory):
   - Use template in Section 9.4
   - Blameless — focus on system/process failure, not individual failure
   - Published within 5 business days (SEV2) or 48 hours (SEV1)
   - Action items must have owners and due dates
```

### 9.3 On-Call Rotation

**Minimum viable rotation:**
- 2 engineers minimum before production launch
- Weekly rotation: Primary on-call + Secondary (backup if primary unreachable after 10 minutes)
- Handoff: Every Monday 09:00 CET with written summary of:
  - Any incidents from the previous week
  - Known fragile areas / pending fixes
  - Upcoming deploys or maintenance windows

**PagerDuty escalation policy:**
```
Level 1 (0 min): Primary on-call — phone call + SMS + push notification
Level 2 (10 min): Secondary on-call — phone call (if primary not acknowledged)
Level 3 (20 min): Engineering lead — phone call (if neither acknowledged)
Level 4 (30 min): Product owner notified via email (SEV1 only)
```

**Off-hours SEV3 policy:** SEV3 alerts go to Slack only. On-call engineer is not woken for SEV3. They are addressed the next business day. If a SEV3 escalates (component failure spreads), on-call engineer reassesses and may escalate to SEV2.

### 9.4 Runbooks

---

#### RB-01: High API Error Rate (5xx)

**Trigger:** `PMS-SEV1-HighErrorRate` or `PMS-SEV2-LatencyP95` alarm

**Estimated resolution time:** 15–60 minutes

1. Open CloudWatch Logs Insights for `/pms/prod/application`. Run:
   ```
   fields @timestamp, level, message, logger, correlationId, userId, requestPath, errorClass
   | filter level = "ERROR"
   | sort @timestamp desc
   | limit 50
   ```
   Identify the error class and affected endpoint.

2. Check ECS console: are all desired tasks running? Count running tasks vs desired count.
   - If tasks < desired: one or more tasks have crashed → go to step 5.
   - If all tasks running: go to step 3.

3. Check RDS metrics in CloudWatch:
   - `DatabaseConnections` — approaching `max_connections` (170 for db.t3.medium)?
   - `WriteLatency` / `ReadLatency` — spikes?
   - If yes: go to RB-04 (connection exhaustion).

4. Check deployment history: was a new version deployed in the last 30 minutes?
   - Check GitHub Actions deploy workflow for recent runs.
   - If yes and errors started with deploy: initiate rollback.
   - Rollback procedure: in GitHub Actions, re-run the `deploy-production` job with the previous image tag.
   - Previous image tag is visible in ECS task definition history.

5. If tasks are crashing:
   - Check ECS task stopped reason: ECS console → Tasks → Stopped → "Stop reason" column.
   - "OutOfMemory": go to RB-05.
   - "Essential container exited": check task logs for `FATAL` or JVM crash.
   - Force new deployment: `aws ecs update-service --cluster pms-cluster --service pms-backend --force-new-deployment`

6. Check slow query log:
   - RDS Performance Insights → Top SQL → queries with highest `db_load`.
   - Identify N+1 patterns (many identical queries with different IDs).
   - Kill blocking long-running transactions: `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state != 'idle' AND now() - query_start > interval '30 seconds'`

7. Verify resolution:
   - CloudWatch `HTTPCode_Target_5XX_Count` drops to zero.
   - `PMS-SEV1-HighErrorRate` alarm returns to OK state.
   - Run smoke test: `curl -f https://api.pms.example.com/actuator/health/readiness`

---

#### RB-02: Outbox Worker Backlog

**Trigger:** `PMS-SEV2-OutboxBacklog` alarm (pending > 100) or `PMS-SEV1-OutboxDeadLetterSpike`

**Estimated resolution time:** 10–30 minutes (backlog drains), up to 4 hours (if bug requires fix)

1. Check current outbox state:
   ```sql
   SELECT status, count(*), max(retry_count), max(created_at)
   FROM shared.outbox_events
   GROUP BY status
   ORDER BY status;
   ```

2. Check failed event details:
   ```sql
   SELECT id, event_type, retry_count, last_error, failed_at
   FROM shared.outbox_events
   WHERE status = 'FAILED'
   ORDER BY failed_at DESC
   LIMIT 20;
   ```

3. Check `/actuator/health` → `outbox` component for structured details.

4. If events are failing (not just slow):
   - Identify the failing `event_type` from step 2.
   - Check application logs filtered by `eventType`:
     ```
     fields @timestamp, message, eventId, eventType, retryCount, errorClass
     | filter eventType = "metering.meter-reading.recorded" and level = "ERROR"
     | sort @timestamp desc
     ```
   - Is it a parsing error (bad payload schema)? → Check for recent schema changes.
   - Is it a consumer logic error? → Fix the bug, deploy, events auto-retry up to max retries.

5. If max retries are exceeded (status = FAILED):
   - Use admin replay endpoint after fix is deployed:
     `POST /api/v1/admin/outbox/{eventId}/replay` (ADMIN role required)
   - Or bulk replay by type:
     `POST /api/v1/admin/outbox/replay?eventType=metering.meter-reading.recorded`

6. If backlog is building but no failures (just slow processing):
   - Verify ShedLock is not stuck: check Redis for `SHEDLOCK:outbox-worker` key.
   - If ShedLock key exists and is unexpired but no processing is occurring, force release:
     `DEL SHEDLOCK:outbox-worker` in Redis (use with caution — only if no processing thread is actually running).
   - Restart ECS tasks to release stuck ShedLock: `aws ecs update-service --force-new-deployment`

7. Monitor `pms.outbox.pending` gauge until it returns to < 10. Processing rate should be visible in CloudWatch.

---

#### RB-03: Financial Calculation Error

**Trigger:** `PMS-SEV1-FinancialCalcError` alarm or user report of wrong profitability result

**Estimated resolution time:** 1–4 hours (diagnosis), days (if data correction required)

**This is a SEV1. Immediately notify:**
- Engineering on-call lead (escalate from Primary on-call)
- Product owner (SEV1 mandatory notification per policy)

1. Identify affected properties:
   ```
   fields @timestamp, message, propertyId, periodStart, periodEnd, dataQuality, errorClass
   | filter logger like /ProfitabilityCalculationService/ and level = "ERROR"
   | stats count() by propertyId
   | sort count desc
   ```

2. For each affected `propertyId`, retrieve the stored snapshot:
   ```sql
   SELECT property_id, period_start, period_end, net_profit, data_quality,
          calculated_at, invalidated_at, calculation_inputs
   FROM profitability.profitability_snapshots
   WHERE property_id = :propertyId
   ORDER BY calculated_at DESC
   LIMIT 5;
   ```

3. Identify root cause category:
   - **Precision bug** (`ArithmeticException`, wrong `BigDecimal` scale): check `calculation_inputs` JSONB for intermediate values. Compare against manual calculation with known inputs.
   - **Missing reading** (DataQuality = INCOMPLETE_DATA but not surfaced): check `meter_readings` for gaps.
   - **Tariff gap** (zero utility cost for a period): check `utility_tariffs` for gaps in `valid_from`/`valid_to`.
   - **Wrong interpolation**: check readings bracketing the period boundary.
   - **Currency mismatch** (`CurrencyMismatchException`): check if multiple currencies in `fixed_cost_periods` or `contracts`.

4. Assess data corruption scope:
   ```sql
   -- How many snapshots are potentially affected?
   SELECT count(*) FROM profitability.profitability_snapshots
   WHERE calculated_at >= :incidentStartTime
     AND invalidated_at IS NULL;
   ```

5. Immediately mark all potentially affected snapshots as stale:
   ```sql
   UPDATE profitability.profitability_snapshots
   SET invalidated_at = NOW()
   WHERE calculated_at >= :incidentStartTime
     AND invalidated_at IS NULL;
   ```
   Users will see recalculation is in progress; no wrong data is served.

6. Fix the root cause in code. Deploy to staging, run integration tests with the exact inputs that triggered the error.

7. After fix is deployed to production: trigger recalculation for affected properties:
   `POST /api/v1/admin/properties/{propertyId}/profitability/recalculate` for each.

8. Verify: compare recalculated results with expected values derived from raw readings and tariffs.

9. Notify affected users if wrong data was served (product owner decision). Mandatory post-mortem within 48 hours.

---

#### RB-04: Database Connection Exhaustion

**Trigger:** `PMS-SEV2-DBConnectionsHigh` alarm or `HikariCP pool exhausted` errors in logs

**Estimated resolution time:** 10–30 minutes (immediate relief), 1 week (long-term fix)

1. Confirm connection exhaustion:
   - CloudWatch: RDS `DatabaseConnections` metric — how close to `max_connections` (170)?
   - Application logs: `hikariPoolActive`, `hikariPoolPending` fields in ERROR log entries.

2. Immediate relief — reduce ECS task count to reduce connections:
   ```bash
   aws ecs update-service \
     --cluster pms-cluster \
     --service pms-backend \
     --desired-count 3   # Reduce from current count
   ```
   This immediately frees connections. Accept reduced capacity while investigating.

3. Identify connection leak candidates:
   ```sql
   -- Long-running transactions holding connections
   SELECT pid, usename, application_name, state, query_start,
          now() - query_start AS duration, left(query, 100) AS query_snippet
   FROM pg_stat_activity
   WHERE state != 'idle'
     AND now() - query_start > interval '10 seconds'
   ORDER BY query_start;
   ```

4. Kill blocking long-running transactions (after confirming they are safe to terminate):
   ```sql
   SELECT pg_terminate_backend(:pid);
   ```

5. Check application code for `@Transactional` methods that may be holding connections longer than expected:
   - Profitability calculations that do multiple queries in one transaction
   - Any `@Transactional(readOnly = true)` with long `SELECT` chains
   - `SELECT FOR UPDATE` waits that never timeout

6. Long-term: enable RDS Proxy via AWS console or Terraform. Test in staging for 1 week before production.

7. Interim mitigation: reduce `maximum-pool-size` in HikariCP from 20 to 15 per task in `application-prod.yml`. Deploy via standard pipeline.

---

#### RB-05: ECS Task OOM / Restart Loop

**Trigger:** ECS task stop events with reason "OutOfMemory", or `PMS-SEV2-HeapCritical` alarm

**Estimated resolution time:** 15 minutes (restart/resize), days (if heap leak)

1. Confirm OOM:
   - ECS console → Clusters → pms-cluster → Tasks → Stopped → "Stop reason": "OutOfMemoryError"
   - CloudWatch metric `jvm.memory.used{area=heap}` for the affected task — was it at 100% before crash?

2. Immediate relief: increase ECS task memory limit.
   - Edit ECS task definition: increase `memoryReservation` from 2048 MB to 4096 MB.
   - ECS rolling deploy: `aws ecs update-service --cluster pms-cluster --service pms-backend --force-new-deployment`
   - This gives more heap without a code change. Buys time for root cause investigation.

3. Enable heap dump on OOM for next occurrence:
   - Add to `JAVA_OPTS` in task definition: `-XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/tmp/heapdump.hprof`
   - Heap dump is written to task ephemeral storage. Mount an EFS volume or S3 sync to preserve it.

4. Identify heap leak suspects:
   - `@Scheduled` tasks that accumulate results in a list without clearing
   - `static` caches growing without eviction (e.g., static `Map` used as application-level cache)
   - Large profitability calculation results held in memory after return
   - Hibernate session cache holding thousands of entities during batch operations

5. Profile locally: run load test with realistic data (use production data volume from RDS snapshot). Use VisualVM or async-profiler with heap dump analysis.

6. Check for large outbox event payloads: if `calculation_inputs` JSONB grows unboundedly in `profitability_snapshots`, the profitability service may be materializing large object graphs.

---

#### RB-06: RDS Failover

**Trigger:** RDS event notification "Multi-AZ instance failover initiated" or sudden DB connection errors across all ECS tasks

**Estimated resolution time:** 30–90 seconds (automatic), no manual intervention if HikariCP is configured correctly

1. Confirm this is a Multi-AZ failover (not a persistent failure):
   - RDS console → Events → Look for "Multi-AZ instance failover" event.
   - CloudWatch `DatabaseConnections` drops to zero then recovers.

2. Expected behavior during failover (30–90 second window):
   - HikariCP detects broken connections and marks them invalid.
   - New connection attempts retry with `connection-timeout: 5000ms`.
   - ECS task health check may fail once; `start-period: 60s` prevents ECS from terminating tasks.
   - ALB health checks may temporarily remove tasks from rotation.

3. Verify HikariCP is configured for reconnection (check `application-prod.yml`):
   ```yaml
   hikari:
     connection-timeout: 5000          # Wait up to 5s for a connection from pool
     initialization-fail-timeout: -1   # Do NOT fail startup if DB unavailable
     keepalive-time: 60000             # Send keepalive every 60s to detect stale connections
     max-lifetime: 600000              # Refresh connections every 10 minutes
   ```

4. If tasks remain unhealthy after 3 minutes: the failover is not recovering automatically.
   - Force new deployment to restart ECS tasks (they will reconnect to new primary on startup):
     `aws ecs update-service --cluster pms-cluster --service pms-backend --force-new-deployment`

5. After recovery: verify RDS event log shows "Multi-AZ instance failover completed".

6. Run smoke test:
   ```bash
   curl -f https://api.pms.example.com/actuator/health/readiness
   # Expect: {"status":"UP","components":{"db":{"status":"UP"},...}}
   ```

7. Check for any outbox events that may have been missed during the failover window. The `SELECT FOR UPDATE SKIP LOCKED` outbox query ensures events are not lost — they remain PENDING until the worker restarts.

---

#### RB-07: Flyway Migration Failure on Deploy

**Trigger:** `PMS-SEV2-FlywayMigrationFailed` alarm or ECS rolling deploy stalls with 0 healthy new tasks

**Estimated resolution time:** 30 minutes – 2 hours

1. Confirm Flyway failure:
   - Check new ECS task logs (tasks that failed to start):
     ```
     fields @timestamp, level, message
     | filter message like /Flyway/ and level = "ERROR"
     | sort @timestamp desc
     ```
   - Common error messages:
     - `"Validate failed: Migrations have failed validation"` — checksum mismatch (migration file was modified after being applied)
     - `"Found non-empty schema(s)"` — baseline not set correctly
     - `"Migration V{n} failed"` — SQL error in migration script

2. Verify service continuity:
   - Old ECS tasks remain running (rolling deploy protection).
   - Service is available on the old version.
   - Confirm: `aws ecs describe-services --cluster pms-cluster --services pms-backend | jq '.services[0].runningCount'`

3. Stop the failing deploy:
   - Update ECS service back to previous task definition revision:
     `aws ecs update-service --cluster pms-cluster --service pms-backend --task-definition pms-backend:{previous_revision}`

4. Fix the migration:
   - **NEVER modify an existing migration file** (V1, V2, etc.) that has been applied to any environment. The checksum check will permanently fail.
   - Create a new migration file `V{n+1}__fix_for_Vn.sql` that corrects the issue.
   - If the failed migration partially applied data: write a compensating migration in `V{n+1}`.

5. Test the fix in staging:
   - Deploy to staging first.
   - Verify `flyway.info()` shows all migrations applied with status SUCCESSFUL.
   - Run integration test suite.

6. Re-deploy to production after staging passes.

7. If `Flyway.repair()` is needed (checksum mismatch on staging only):
   - Requires DBA approval and change management ticket.
   - NEVER run repair on production without a maintenance window.
   - Repair rewrites checksums in `flyway_schema_history` — this is irreversible.

---

### 9.4 Post-Mortem Template

```markdown
## Post-Mortem: {Concise title describing what failed}

**Date:** {YYYY-MM-DD}
**Severity:** SEV{1|2}
**Incident Commander:** {name}
**Duration:** {HH:MM start} to {HH:MM end} UTC ({total minutes} minutes)
**Impact:** {Number of users affected}. {What they could not do during the incident.}
**Detection:** {Was this caught by monitoring before users reported it? If no, what monitor should we add?}

---

### Timeline (all times UTC)

| Time | Event |
|---|---|
| {HH:MM} | Alert fired: {alarm name} |
| {HH:MM} | On-call acknowledged |
| {HH:MM} | Severity confirmed: SEV{1\|2} |
| {HH:MM} | Root cause hypothesis: {hypothesis} |
| {HH:MM} | Fix deployed to production |
| {HH:MM} | Service confirmed restored (CloudWatch alarm returned to OK) |
| {HH:MM} | Incident closed |

---

### Root Cause

{One paragraph technical explanation. What failed, why it failed, what sequence of events
led to user impact. Do not assign blame to individuals. Describe the system behavior.}

---

### Contributing Factors

- {Factor 1: e.g., "HikariCP connection timeout was set to 30s, meaning failed requests
  queued for 30s rather than failing fast, amplifying the impact."}
- {Factor 2: e.g., "No alert existed for the early warning sign (elevated P99 latency
  30 minutes before the SLO breach)."}

---

### What Went Well

- {e.g., "Rolling deploy meant old version remained available throughout."}
- {e.g., "Runbook RB-01 led to root cause identification in under 10 minutes."}
- {e.g., "Outbox guarantee meant no meter readings were lost during the DB connection failure."}

---

### What Went Poorly

- {e.g., "Alert threshold was too high — we were already in an outage when the alarm fired."}
- {e.g., "No runbook existed for this failure mode."}

---

### Action Items

| Action | Owner | Due Date | Priority | Linked Risk |
|---|---|---|---|---|
| {Preventive measure — specific and actionable} | {team/name} | {YYYY-MM-DD} | P1/P2/P3 | {RR-XX} |
| Add lower burn rate alert for early warning | SRE | {date} | P1 | SLO-01 |
| Write runbook for {failure mode} | {owner} | {date} | P2 | {RR-XX} |

---

### Detection Gap

{Was this alert detected by monitoring before users reported it?}
{If no: describe the new alert/monitor that would have caught it earlier.}
```

---

## 10. Error Budget Policy

### 10.1 Error Budget Definitions

Each SLO has a fixed error budget for any rolling 30-day window. When budget is consumed faster than it regenerates, feature work must pause to restore reliability.

| SLO | Target | Monthly Error Budget |
|---|---|---|
| SLO-01 (API Availability 99.5%) | 99.5% | 216 minutes of downtime |
| SLO-02 (API Latency P95 < 500ms) | 98.5% of requests within 500ms | 1.5% of requests may exceed 500ms |
| SLO-03 (Profitability Freshness 99%) | 99% | 1% of calculations may be stale |
| SLO-04 (Meter Reading Durability 99.99%) | 99.99% | 0.01% of readings (≈ 0.2 readings/month at MVP) |
| SLO-05 (File Upload Success 99%) | 99% | 1% of uploads may expire or fail |

### 10.2 Budget Consumption Rules

**Green (> 50% budget remaining):** Normal operations. Feature work proceeds without restriction. Observe trends.

**Yellow (25%–50% budget remaining):** Caution. New feature deploys require reliability review. Any deploy that could affect the SLO requires a rollback plan and on-call standby.

**Red (< 25% budget remaining):** Feature freeze. No new feature deployments. Engineering sprint focused exclusively on reliability improvements for the affected SLO(s).

**Black (0% budget / SLO breached):**
- SEV2 incident opened immediately.
- Reliability sprint is mandatory in the next sprint.
- All feature PRs are blocked until budget recovers to > 25%.
- Special case: SLO-04 (durability) breach → SEV1 regardless of budget percentage. Any reading loss is an immediate SEV1.

### 10.3 Error Budget Calculation Examples

**Example month — two incidents:**

```
SLO-01 (API Availability 99.5%):
  Budget: 216 minutes/month
  Incident 1 (2026-03-05): RDS failover, 45 minutes of elevated 5xx
  Incident 2 (2026-03-14): Flyway migration failure, 12 minutes (old tasks stayed up)
  Consumed: 57 minutes
  Remaining: 159 minutes (73.6% remaining)
  Status: GREEN

SLO-02 (API Latency P95 < 500ms):
  Budget: 1.5% of requests
  Total requests this month: 150,000
  Requests exceeding 500ms: 1,800 (1.2% of total)
  Consumed: 80% of budget
  Remaining: 0.3% of requests (20% budget remaining)
  Status: RED — trigger reliability sprint, no new deploys

SLO-03 (Profitability Freshness 99%):
  Budget: 1% of calculation requests
  Total calculation requests: 6,000
  Stale results returned: 42 (0.7% of requests — outbox backlog incident on 2026-03-08)
  Consumed: 70% of budget
  Remaining: 30% (18 requests) — effectively 0 margin
  Status: YELLOW — caution, investigate outbox performance

SLO-04 (Meter Reading Durability 99.99%):
  Budget: 0.01% of readings
  Total readings this month: 15,000
  Readings lost: 0
  Consumed: 0%
  Status: GREEN

SLO-05 (File Upload Success 99%):
  Budget: 1% of initiated uploads
  Initiated: 3,000
  Expired/failed: 18 (0.6%)
  Consumed: 60% of budget
  Status: YELLOW — investigate upload expiry pattern
```

### 10.4 Combined Budget Assessment

When multiple SLOs are in RED or YELLOW, the combined assessment governs:

| SLOs in RED | Combined Status | Action |
|---|---|---|
| 0 | Green | Feature work proceeds normally |
| 1 | Yellow | Feature freeze for the affected SLO's component |
| 2+ | Red | Full feature freeze across all components |
| SLO-04 breached | Black regardless of other SLOs | SEV1 + full reliability sprint |

### 10.5 Budget Recovery

Error budgets are rolling 30-day windows. When an incident falls outside the 30-day window, its budget consumption drops off automatically. The budget does not "reset" at month end — it is continuously recalculated.

**Recovery visibility:** A dedicated CloudWatch dashboard panel shows each SLO's current 30-day budget consumption as a percentage. The panel uses a color-coded gauge: green < 50%, yellow 50–75%, red > 75%.

### 10.6 SLO Review Cadence

- **Weekly:** On-call engineer reviews all SLO dashboards during Monday handoff. Any SLO in Yellow triggers a discussion item.
- **Monthly:** Engineering team reviews SLO trends over the past 90 days. Are targets achievable? Are they too loose (budget never consumed) or too tight (frequent breaches)?
- **Quarterly:** SLO targets reviewed against actual usage patterns. As the system matures and the team gains operational experience, targets may be tightened. A target that is never at risk of breach is not providing value.

**SLO target revision rule:** Targets may only be relaxed with product owner approval and documented justification. Targets should only be tightened when the 90-day average shows consistent performance well above the current target.

---

## Appendix A: Micrometer Metrics Catalogue

Complete list of all custom `pms.*` metrics, their type, tags, and the SLO/risk they support:

| Metric Name | Type | Tags | SLO/Risk | Description |
|---|---|---|---|---|
| `pms.meter.readings.submitted.total` | Counter | none | SLO-04 / RR-02 | Readings submitted (before commit) |
| `pms.meter.readings.persisted.total` | Counter | none | SLO-04 / RR-02 | Readings confirmed persisted (after commit) |
| `pms.outbox.pending` | Gauge | none | SLO-03 / RR-04 | Current PENDING outbox event count |
| `pms.outbox.failed.count` | Gauge | none | RR-04 | Current FAILED outbox event count |
| `pms.outbox.events.sent.total` | Counter | `eventType` | SLO-03 | Successfully dispatched events |
| `pms.outbox.events.failed.total` | Counter | `eventType` | SLO-03 / RR-04 | Dead-lettered events |
| `pms.outbox.event.processing.latency` | Timer | `eventType` | SLO-03 | Time from outbox created_at to processed_at |
| `pms.files.upload.initiated.total` | Counter | none | SLO-05 / RR-08 | Pre-signed URLs generated |
| `pms.files.upload.confirmed.total` | Counter | none | SLO-05 | Confirmed uploads |
| `pms.files.upload.expired.total` | Counter | none | SLO-05 / RR-14 | Expired uploads cleaned by job |
| `pms.profitability.calculations.total` | Counter | `dataQuality` | SLO-03 / RR-01 | Calculations by data quality outcome |
| `pms.profitability.errors.total` | Counter | none | RR-01 | Calculation exceptions |
| `pms.profitability.stale.ratio` | Gauge | none | SLO-03 / RR-07 | Ratio of stale results returned |
| `pms.profitability.tariff.gaps.total` | Counter | none | RR-06 | Tariff gap detections |
| `pms.profitability.incomplete.ratio` | Gauge | none | SLO-03 | INCOMPLETE_DATA ratio |
| `pms.auth.token.theft.total` | Counter | none | RR-05 | Token family revocations |
| `pms.auth.login.failed.total` | Counter | `reason` | RR-05 | Failed logins |
| `pms.ratelimit.blocked.total` | Counter | `endpoint` | — | Rate-limited requests |
| `pms.meter.replacement.concurrent.conflicts.total` | Counter | none | RR-09 | Rejected concurrent replacements |
| `pms.audit.events.missed.total` | Counter | none | RR-15 | Missed audit writes |
| `pms.audit.events.written.total` | Counter | `eventType` | RR-15 | Successful audit writes |
| `pms.s3.health.check.duration` | Timer | none | RR-08 | S3 HeadBucket latency |

All `http.server.requests`, `jvm.*`, `hikaricp.*`, `jdbc.*` metrics are auto-registered by Spring Boot Actuator + Micrometer. No manual registration required for those.

---

## Appendix B: Pre-Launch Reliability Checklist

All items must be completed before the first production user is onboarded.

**SLO and Alerting:**
- [ ] All 5 SLOs defined with SLI formulas and documented targets
- [ ] All CloudWatch alarms from Section 4.2 created and tested
- [ ] PagerDuty integration tested: SEV1 alarm → phone call verified
- [ ] Slack integration tested: SEV3 alarm → `#pms-alerts` message verified
- [ ] All 5 SLO CloudWatch dashboard panels active and showing data
- [ ] Error budget burn rate alerts configured for SLO-01 and SLO-02

**Logging:**
- [ ] `logback-spring.xml` with `LogstashEncoder` deployed and producing JSON in CloudWatch
- [ ] `CorrelationIdFilter` verified: `X-Correlation-ID` header echoed on all responses
- [ ] `correlationId` present in all structured log lines
- [ ] `traceId` and `spanId` present in all structured log lines (tracing enabled)
- [ ] CloudWatch Logs Insights query for `level = "ERROR"` returns useful results

**Health Checks:**
- [ ] `/actuator/health/liveness` returns 200 with `{"status":"UP"}` within 5 seconds
- [ ] `/actuator/health/readiness` returns 200 with all components UP before ECS task receives traffic
- [ ] `OutboxHealthIndicator` returns DOWN when `failed_count > 0` (tested in staging)
- [ ] `S3HealthIndicator` returns DOWN when S3 bucket is inaccessible (tested in staging)
- [ ] `DatabaseHealthIndicator` returns DOWN when DB is unavailable (tested in staging)

**Runbooks:**
- [ ] RB-01 through RB-07 written and reviewed by at least 2 engineers
- [ ] Each runbook has been dry-run against staging environment
- [ ] Runbook links are embedded in PagerDuty alert messages

**On-Call:**
- [ ] Minimum 2 engineers trained on all 7 runbooks
- [ ] PagerDuty escalation policy configured with 4 levels
- [ ] On-call rotation documented and communicated to both engineers
- [ ] Monday handoff template used for first handoff

**Capacity:**
- [ ] ECS auto-scaling policies active and tested (scale out triggered at 60% CPU)
- [ ] RDS Multi-AZ confirmed active
- [ ] ElastiCache Redis replication lag monitored
- [ ] HikariCP pool size verified: 20 × 2 tasks = 40 connections, well below RDS `max_connections`

**Data Durability:**
- [ ] SLO-04 counter discrepancy alarm tested: simulate `submitted > persisted` → SEV1 fires
- [ ] Outbox transactional guarantee tested: kill ECS task mid-transaction → reading not lost
- [ ] RDS automated daily backup confirmed active with 7-day retention

