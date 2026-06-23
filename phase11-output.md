# PMS Final Architecture — Definitive Specification

**Version:** 1.0
**Date:** 2026-03-17
**Status:** Authoritative — supersedes all previous phase documents where any conflict exists
**Authors:** Architecture Consolidator (synthesising Phase 1–10 outputs)

---

## Table of Contents

1. [Final Architecture Decision](#section-1-final-architecture-decision)
   - 1.1 Complete Technology Stack
   - 1.2 Code Reviewer Corrections Incorporated
   - 1.3 Resolved Open Questions
2. [Why Modular Monolith First](#section-2-why-modular-monolith-first)
3. [V1 Module Structure](#section-3-v1-module-structure)
   - 3.1 Final Authoritative 9-Module List
   - 3.2 Shared Kernel
   - 3.3 Module Dependency Graph
4. [Future Microservices Extraction Plan](#section-4-future-microservices-extraction-plan)
5. [Complete API Overview](#section-5-complete-api-overview)
6. [Database Recommendation](#section-6-database-recommendation)
7. [Security Recommendation](#section-7-security-recommendation)
8. [Event-Driven Recommendation](#section-8-event-driven-recommendation)
9. [Top 5 Technical Risks](#section-9-top-5-technical-risks)
10. [Top 5 Business Risks](#section-10-top-5-business-risks)
11. [Sprint-by-Sprint MVP Roadmap](#section-11-sprint-by-sprint-mvp-roadmap)
12. [Post-MVP Roadmap](#section-12-post-mvp-roadmap)
13. [All Mermaid Diagrams](#section-13-all-mermaid-diagrams)

---

## Section 1: Final Architecture Decision

### 1.1 Complete Technology Stack

| Layer | Technology | Version | Justification |
|---|---|---|---|
| Language | Java | 21 (LTS) | Records for value objects, sealed classes for domain events, virtual threads (Project Loom) for I/O-bound workloads without reactive complexity |
| Framework | Spring Boot | 3.3.x | Native Java 21 support, Spring Modulith for boundary enforcement, mature ecosystem, `@Transactional` correctness story well-understood by team |
| Web | Spring Web MVC | 6.1.x (bundled) | Synchronous request/response matches sequential domain logic; virtual threads remove the throughput argument for WebFlux |
| Security | Spring Security | 6.3.x (bundled) | Lambda-style SecurityFilterChain, `@EnableMethodSecurity`, `PasswordEncoder` abstraction |
| Persistence | Spring Data JPA + Hibernate | 6.x (bundled) | ORM for persistence mapping only; domain objects remain plain Java classes; ports-and-adapters boundary at the repository interface |
| Database | PostgreSQL | 16 | ACID transactions, `NUMERIC` type for monetary values, `JSONB` for audit payloads, GIST exclusion constraints for period overlap prevention, `SELECT FOR UPDATE SKIP LOCKED` for outbox pattern |
| Migrations | Flyway | 10.x (bundled) | SQL-first, deterministic, schema-per-module support; Flyway history table in `shared` schema (WP-09 fix) |
| Cache / Locks | Redis | 7 | ShedLock distributed scheduling lock, Bucket4j rate limiting; ElastiCache in AWS |
| Object Storage | AWS S3 + AWS SDK v2 | 2.x | Pre-signed PUT/GET URLs; MinIO S3-compatible API for local development; same SDK code in all environments |
| JWT | Nimbus JOSE JWT | 9.x | Direct library gives full control over RS256 signing, claim validation, and JWKS endpoint; avoids Spring OAuth2 server over-abstraction |
| Password Hashing | Argon2PasswordEncoder (Spring Security) | strength: memory=65536, iterations=3, parallelism=1 | Argon2id is the final, definitive choice (resolves WP-11 contradiction — see Section 1.2). Memory-hard, GPU-resistant, PHC winner. BCrypt references in Phase 5 are superseded by this decision. |
| Scheduling | ShedLock | 5.x | Distributed lock for `OutboxWorker`; JDBC provider in dev, Redis provider in staging/prod |
| Rate Limiting | Bucket4j | 8.x | Redis-backed token-bucket rate limiter on auth endpoints |
| Module Boundary Testing | ArchUnit | 1.x | Compile-time and CI-time enforcement of cross-module dependency rules; replaces Spring Modulith for MVP (OE-02 simplification) |
| Integration Testing | Testcontainers | 1.19.x | PostgreSQL 16 + MinIO containers with `@DynamicPropertySource`; `@DataJpaTest` slices for repository tests, `@WebMvcTest` for controller tests |
| Build | Maven | 3.9.x | Deterministic, universally understood; Spring Initializr default |
| Containerisation | Docker (Eclipse Temurin 21) | 21-jdk-alpine base | Multi-stage build: compile stage + runtime stage; `eclipse-temurin:21-jre-alpine` for minimal image |
| CI/CD | GitHub Actions | current | PR checks + deploy workflows; secrets via GitHub Secrets referencing AWS Secrets Manager |
| Compute | AWS ECS Fargate | current | Serverless containers; 2–10 tasks auto-scaling; no EC2 instance management |
| Database Hosting | AWS RDS PostgreSQL 16 | Multi-AZ | Automatic failover; db.r6g.large in prod; HikariCP `connection-timeout=30000` to cover 30–90s failover window |
| Cache Hosting | AWS ElastiCache Redis 7 | cluster with 1 replica | HA Redis; `cache.r6g.large` in prod |
| Secrets | AWS Secrets Manager | current | JWT RSA key pair, DB credentials, Redis auth token; loaded at ECS task startup |
| Feature Flags | AWS SSM Parameter Store | current | `tariff-gap-handling`, `file-upload-presigned-url-ttl-minutes`, `admin-write-enabled`; live reload every 30s |
| Observability | Spring Boot Actuator + Micrometer | bundled | Structured JSON logs via Logback + logstash-logback-encoder; CloudWatch metrics via `micrometer-registry-cloudwatch2` |
| Email | AWS SES (prod) / SMTP (dev) | current | Transactional email for verification and password reset; dispatched via transactional outbox |
| Graceful Shutdown | Spring Boot lifecycle | bundled | `server.shutdown=graceful`, `spring.lifecycle.timeout-per-shutdown-phase=30s` (UE-02 fix) |

### 1.2 Code Reviewer Corrections Incorporated

Every CRITICAL and HIGH finding from Phase 10 is resolved as follows. No finding is deferred. Findings at MEDIUM severity are noted; most are incorporated into the sprint plan.

| Finding | Severity | Original Design | Final Corrected Design |
|---|---|---|---|
| WP-01: `@Transactional` on `OutboxWorker.processOutbox()` holds batch locks | CRITICAL | `processOutbox()` was `@Transactional`; entire 100-event batch in one transaction; single consumer failure rolled back all 100 | `processOutbox()` is NOT `@Transactional`. Delegates to `OutboxEventProcessor.processOne()` which is `@Transactional(propagation = REQUIRES_NEW)`. Each event in its own transaction. See Section 8.1. |
| WP-02: `SELECT FOR UPDATE SKIP LOCKED` broken at wrong transaction boundary | CRITICAL | `SKIP LOCKED` ran inside already-open outer transaction; multi-instance semantics broken in V2 | With per-event `REQUIRES_NEW`, each `findByIdForUpdate()` in `OutboxEventProcessor.processOne()` acquires the row lock at the correct per-event transaction boundary. |
| WP-03: No `@Version` on any aggregate root | CRITICAL | No optimistic locking anywhere; concurrent writes silently overwrote each other | `@Version Long version` added to `MeterChainJpaEntity`, `UtilityTariffJpaEntity`, `FixedCostItemJpaEntity`, `ContractJpaEntity`, `PropertyJpaEntity`, `TenantJpaEntity`. V13 Flyway migration adds `version BIGINT NOT NULL DEFAULT 0` to all six tables. `ObjectOptimisticLockingFailureException` mapped to HTTP 409. |
| WP-04: `OutboxEntry` risk of accidental `@Immutable` annotation | HIGH | No explicit guard; developer analogy risk | `OutboxEntry` JPA entity has explicit comment: "NOT @Immutable — transitions PENDING → SENT/FAILED". Separate `@Immutable` annotation on `MeterReadingJpaEntity` is explicitly documented as intentional. |
| WP-05: `@OneToMany` cascade risk on MeterChain → MeterReading | HIGH | Cascade not specified; risk of `orphanRemoval=true` deleting immutable financial records | `cascade = {CascadeType.PERSIST, CascadeType.MERGE}`, `orphanRemoval = false` explicitly set on all `@OneToMany` collections of immutable entities. `MeterReadingJpaEntity` annotated `@Immutable`. |
| WP-06: `Money.multiply()` rounds to 2dp immediately; intermediate precision lost | HIGH | `multiply()` returned `Money` at scale 2; chained multiplications accumulated rounding error | `Money.multiply()` now returns `PreciseAmount` at scale 6 (intermediate). `PreciseAmount.toStorageMoney()` rounds to scale 2 only at the final output boundary. The `PreciseAmount` class from Phase 3 is now formally connected to `Money`. |
| WP-07: JWT filter does not validate `iss` and `aud` claims | HIGH | Filter validated signature and expiry only; `alg=none` and wrong-audience tokens accepted | `JwtVerifier.verify()` explicitly checks: `alg == RS256` (reject `none` and `HS256`), `iss == "pms-api"`, `aud contains "pms-client"`, `exp`, `sub` is non-null UUID. See Section 7.1. |
| WP-08: HikariCP `connection-timeout=5000` does not cover RDS failover | HIGH | `connection-timeout: 5000` in prod YAML; 5s timeout causes task restarts during 30–90s failover | `application-prod.yml`: `connection-timeout: 30000`, `keepalive-time: 60000`, `initialization-fail-timeout: -1`. |
| WP-09: Flyway schema history in `identity` schema breaks V2 extraction | HIGH | Default Flyway history location in first schema (`identity`); stranded on V2 extraction | `spring.flyway.default-schema: shared` and `spring.flyway.table: flyway_schema_history`; history lives in `shared.flyway_schema_history`. |
| WP-10: `getReadings()` returns `List` with no pagination | HIGH | `List<MeterReadingResponse>` with no `Pageable`; memory risk at 5+ years of daily readings | All list endpoints return `Page<T>` with `Pageable` input. Default page size 50, max 100. Applied to: readings, equipment, tenants, contracts, fixed cost periods, tariffs. |
| WP-11: BCrypt vs Argon2 contradiction between Phase 3 and Phase 5 | HIGH | Phase 3 specified Argon2; Phase 5 SecurityConfig bean returned `BCryptPasswordEncoder`; contradictory | **Final decision: Argon2id.** `Argon2PasswordEncoder(65536, 3, 1, 32, 64)` is the single `@Bean`. All Phase 5 BCrypt references are superseded. Rationale: Argon2id is memory-hard, defeats GPU brute-force, is the PHC winner, and was the original Phase 3 stated intent. BCrypt(12) is acceptable but Argon2id is superior. |
| WP-12: `TariffPeriodClosureService` first-tariff creation race exposes raw DB constraint error | HIGH | No advisory lock for first tariff; concurrent inserts race to GIST constraint with raw DB error | `createTariff()` acquires `pg_advisory_xact_lock(hashtext(propertyId + utilityType))` before the SELECT + INSERT. Raw constraint violations caught and translated to `DomainException("TARIFF_PERIOD_OVERLAP", ...)`. |
| WP-13: `@EnableScheduling` / `@EnableSchedulerLock` placement unspecified | MEDIUM | No specification; risk of scheduler silently not starting | `OutboxSchedulingConfiguration` in `com.pms.shared.outbox` holds both annotations. Placement documented explicitly. |
| WP-14: `Money` `@Embeddable` mapping not specified | MEDIUM | No JPA mapping spec; developers would use inconsistent strategies | `MoneyEmbeddable` is `@Embeddable` with `@AttributeOverrides` pattern specified for each entity. `Money` domain record and `MoneyEmbeddable` JPA class are separate types with an explicit mapper. |
| WP-15: CORS allows undefined origins in production | MEDIUM | `application-prod.yml` had no `security.allowed-origins` key | `application-prod.yml` includes explicit `security.allowed-origins` list. `corsConfigurationSource()` throws `IllegalStateException` on startup if list is empty. |
| WP-16: Refresh token TTL contradiction (7 days vs 30 days) | MEDIUM | Phase 1/Phase 3 said 7 days; Phase 5 SQL inserted 30 days | **Final decision: 7 days.** `security.refresh-token.ttl-days: 7` in `application.yml` is the single source of truth. `AuthService` reads this property. |
| WP-18: `family_id` and `used_at` missing from Phase 4 `refresh_tokens` DDL | MEDIUM | Phase 4 DDL lacked `family_id` and `used_at`; Phase 5 theft detection code referenced non-existent columns | `V1__create_identity_schema.sql` includes `family_id UUID NOT NULL` and `used_at TIMESTAMPTZ NULL` on `identity.refresh_tokens` from the start. |
| UE-02: No graceful shutdown configuration | MEDIUM | No `server.shutdown=graceful`; SIGTERM killed in-flight requests immediately | `server.shutdown: graceful` and `spring.lifecycle.timeout-per-shutdown-phase: 30s` in base `application.yml`. |
| UE-03: Testcontainers without `@DynamicPropertySource` | MEDIUM | Hardcoded `localhost:5432` in CI; risk of tests running against wrong database | All integration tests use `@DynamicPropertySource` with Testcontainers-managed dynamic ports. `@DataJpaTest` slices for repository tests. |

### 1.3 Resolved Open Questions

All open questions from Phase 1 are resolved definitively here. No question remains as TBD.

| Question | Resolution | Rationale |
|---|---|---|
| A-01: Property deletion hard vs soft | **Soft delete only.** `deleted_at TIMESTAMPTZ` column; data retained minimum 2 years (NFR-009). | Financial history must be preserved for audit. Hard delete destroys billing history. |
| A-02: Pro-ration formula for contract income | **Actual calendar days.** `dailyRate = monthlyAmount / daysInMonth(month)`. Summed per calendar month intersecting the reporting period. | Implemented in Phase 7 Section 5. Most accurate; matches how landlords reason about partial months. |
| A-03: Tariff gap handling | **WARN, not error.** Calculation proceeds; affected segments show `DataQuality.TARIFF_GAP_DETECTED`; utility cost for gap period is zero with explicit warning in API response. Configurable via SSM `tariff-gap-handling` feature flag (future). | Blocking report generation is worse UX than surfacing a warning. Silent zero is not acceptable. |
| A-04: Retroactive meter reading insertion | **Not allowed in V1.** System rejects readings with a date earlier than the last recorded reading for the same meter. Deferred to V2 with explicit validation rules. | Simplifies calculation; avoids recalculation cascades for MVP. |
| A-05: Tenant uniqueness scope | **Scoped to owning USER.** A `Tenant` entity is created and owned by a USER. Different users can create tenants with identical names — they are separate records. | Simpler than global tenant registry; no privacy cross-contamination between users. |
| A-06: Multiple simultaneous contracts on same property | **Allowed.** Multiple active contracts on the same property are valid. Income is summed additively for profitability calculation. | Phase 1 Edge Case 10 establishes this as intended. Covers multi-tenant commercial scenarios. |
| A-07: Contract income periodicity | **Monthly only in V1.** `monthly_income_amount` is the field name. Weekly and annual periods deferred to V2. | Covers 95% of residential landlord use cases. |
| A-08: Meter serial number uniqueness scope | **Unique within a USER's properties.** Not globally unique; not per-property. | Prevents a USER from confusing their own meters across properties; does not impose global uniqueness constraints across unrelated users. |
| A-09: Property deletion with active tenants/meters | **BLOCK with 409 Conflict.** `PropertyService.softDeleteProperty()` checks for active meters and active occupancies. If any exist, returns `409 PROPERTY_HAS_ACTIVE_DEPENDENCIES`. User must close occupancies and retire meters first. | Prevents accidental deletion of properties with live tenants. Explicit user action required. |
| A-10: ADMIN write scope | **READ-ONLY in V1.** ADMIN role has full read access across all properties. Write access (modify/delete any property) is deferred to V2 pending explicit business requirement confirmation. | Reduces V1 security surface. ADMIN write access requires audit and role management not in MVP scope. |
| A-11: Multi-currency within one property | **BLOCKED in V1.** All contracts and tariffs on one property must use the same currency. Violation throws `CurrencyMismatchException` at calculation time with HTTP 422. Enforced in `ProfitabilityCalculationService` currency union check. | Mixing PLN and EUR silently would corrupt profitability totals. Explicit exception is the correct guard. |
| A-12: Linear interpolation for consumption | **Confirmed acceptable.** Linear interpolation between adjacent readings is the standard approach (BR-014). Implemented in Phase 7 `ConsumptionCalculationService.linearInterpolate()`. | Matches industry practice. Users who need exact readings at tariff boundaries can enter a reading on the tariff change date. |
| A-13: Equipment role in profitability | **Not connected in V1.** Equipment is tracked for inventory only. Depreciation as a profitability input is deferred to V2. | Scope control. Depreciation requires additional domain concepts (useful life, depreciation method) not needed for core profitability. |
| A-14: Notification scope | **Verification email + password reset email only in V1.** Contract expiry reminders and meter reading due dates deferred to V2. | Minimal viable notification scope. Both V1 notifications are security-critical; reminder emails are quality-of-life. |
| A-15: File deletion policy for contract documents | **Files are NOT deleted when contract is updated.** `StoredFile` has `CONFIRMED` status permanently. Files can be manually deleted by the owning USER via `DELETE /api/v1/files/{fileId}`. No automatic cascade. | Simplest policy. Preserves document history. Explicit user deletion is intentional. |

---

## Section 2: Why Modular Monolith First

Five concrete arguments specific to this Java/Spring Boot codebase:

**1. Spring `@Transactional` handles the meter replacement saga atomically.**
The meter replacement operation retires the old meter, installs the new meter, writes both the final reading of the old meter and the initial reading of the new meter, and publishes two domain events — all in one `@Transactional` method in `MeteringApplicationService`. In a microservice split, this becomes a distributed saga with compensating transactions, a saga orchestrator, and two-phase commit semantics. A single `@Transactional` boundary in the monolith guarantees this complex operation either fully succeeds or fully rolls back with zero infrastructure overhead.

**2. `ProfitabilityCalculationService` reads from 4 modules in one consistent snapshot.**
The profitability calculation reads meter readings, tariffs, fixed costs, and contract income in one `@Transactional(readOnly=true)` method using PostgreSQL's `READ COMMITTED` isolation. All four reads see the same committed state. As microservices, this becomes four HTTP calls with no consistency guarantee — a tariff change committed between the readings call and the tariff call produces a calculation that mixes two different states of the world. The financial correctness guarantee that Phase 7 establishes depends on single-transaction read consistency.

**3. Module boundaries are enforced by ArchUnit at CI time, not by network topology.**
`ModuleBoundaryTest` in `com.pms.architecture` uses ArchUnit rules asserting no class in `..metering..` imports from `..profitability..`, no class accesses another module's `domain` package, and all cross-module calls go through the `application` facade. These rules run in every PR check in under 5 seconds. Microservice boundary enforcement requires explicit API contracts, versioning, and integration tests that take minutes to run against containers.

**4. One Spring Boot application means one Flyway migration run and one ECS task definition.**
The current V1 schema has 8 PostgreSQL schemas with 14 planned Flyway migrations. A single `./mvnw flyway:migrate` applies all migrations atomically. A 6-microservice split requires 6 independently managed migration histories, 6 ECS task definitions, 6 ECR repositories, 6 CloudWatch log groups, and coordinated deploy ordering to avoid schema version mismatches between services.

**5. A 2-developer team cannot operate 6 microservices.**
Operating 6 independent services means 6 on-call rotations, 6 deployment pipelines, 6 health-check endpoints, 6 sets of CloudWatch alarms, and 6 independent scaling policies. When a bug spans two services, the debugging involves distributed traces, network latency attribution, and coordinated deploys. At 2 developers building V1 for the first 50 users, this operational overhead consumes all engineering time before any feature work begins.

**Spring Modulith enforcement skeleton (for future adoption after MVP):**

```java
// In com/pms/metering/package-info.java
@ApplicationModule(
    allowedDependencies = {"property", "shared", "filestorage"}
)
package com.pms.metering;

import org.springframework.modulith.ApplicationModule;
```

```java
// ApplicationModuleTest for CI verification
@ApplicationModuleTest
class MeteringModuleTest {
    // Spring Modulith verifies module boundaries at test time
    // and can generate architecture documentation
}
```

Spring Modulith is listed as a recommended addition in Sprint 12 when the team needs living documentation. It is not required for MVP boundary enforcement because ArchUnit covers that role.

---

## Section 3: V1 Module Structure

### 3.1 Final Authoritative 9-Module List

This is the canonical module list. All sprint planning, API organisation, and package structure references this list exactly.

**Module 1: IdentityModule**
- Java package: `com.pms.identity`
- Sub-packages: `domain/`, `application/`, `infrastructure/`, `api/`
- Responsibility: Manages user account lifecycle, credential verification, JWT issuance, refresh token rotation, and family-based theft detection.
- Public interface: `IdentityQueryService` (methods: `findById(UUID)`, `existsById(UUID)`)
- Public DTOs: `UserSummary`, `UserRole`, `AccountStatus`
- Events published: `UserRegistered`, `EmailVerified`, `LoginSucceeded`, `LoginFailed`, `PasswordResetRequested`, `PasswordChanged`, `TokenTheftDetected`
- Events consumed: none

**Module 2: PropertyModule**
- Java package: `com.pms.property`
- Sub-packages: `domain/`, `application/`, `infrastructure/`, `api/`
- Responsibility: Manages property records, soft-delete lifecycle, equipment inventory, and per-property ownership authorisation.
- Public interface: `PropertyQueryService` (methods: `findById(UUID)`, `existsAndOwnedBy(UUID, UUID)`)
- Public DTOs: `PropertySummary`, `PropertyStatus`
- Events published: `PropertyCreated`, `PropertyUpdated`, `PropertySoftDeleted`
- Events consumed: none

**Module 3: MeteringModule**
- Java package: `com.pms.metering`
- Sub-packages: `domain/`, `application/`, `infrastructure/`, `api/`
- Responsibility: Manages meter chains, physical meter lifecycle, immutable meter readings, utility tariffs, meter replacement sagas, and consumption calculation.
- Public interface: `MeteringQueryService` (methods: `getConsumptionForPeriod(...)`, `getUtilityCostForPeriod(...)`, `getActiveMeters(UUID)`)
- Public DTOs: `ConsumptionResult`, `UtilityCostResult`, `ActiveMeterSummary`, `UtilityType`
- Events published: `MeterChainCreated`, `MeterInstalled`, `MeterReadingRecorded`, `MeterReplaced`, `UtilityTariffCreated`, `UtilityTariffSuperseded`
- Events consumed: `PropertySoftDeleted` (to block deletion if active meters exist)

**Module 4: FixedCostModule**
- Java package: `com.pms.fixedcost`
- Sub-packages: `domain/`, `application/`, `infrastructure/`, `api/`
- Responsibility: Manages fixed cost items and their versioned periods with non-overlapping date ranges enforced by GIST constraints.
- Public interface: `FixedCostQueryService` (method: `getFixedCostsForPeriod(UUID, LocalDate, LocalDate)`)
- Public DTOs: `FixedCostForPeriod`
- Events published: `FixedCostItemCreated`, `FixedCostPeriodStarted`, `FixedCostPeriodClosed`
- Events consumed: none

**Module 5: OccupancyModule**
- Java package: `com.pms.occupancy`
- Sub-packages: `domain/`, `application/`, `infrastructure/`, `api/`
- Responsibility: Manages tenant entities and occupancy periods; enforces no overlapping occupancies for the same tenant; prevents a tenant from occupying two properties simultaneously.
- Public interface: `OccupancyQueryService` (methods: `getOccupanciesForPeriod(UUID, LocalDate, LocalDate)`, `getCurrentOccupancy(UUID)`, `existsActiveTenancyForProperty(UUID)`)
- Public DTOs: `OccupancyForPeriod`, `ActiveOccupancy`
- Events published: `TenantCreated`, `TenantOccupancyStarted`, `TenantOccupancyEnded`
- Events consumed: `PropertySoftDeleted` (to block deletion if active occupancy exists)

**Module 6: ContractModule**
- Java package: `com.pms.contract`
- Sub-packages: `domain/`, `application/`, `infrastructure/`, `api/`
- Responsibility: Manages rental contracts with their tenant associations, document references, date ranges, and monthly income amounts.
- Public interface: `ContractQueryService` (method: `getContractsForPeriod(UUID, LocalDate, LocalDate)`)
- Public DTOs: `ContractForPeriod`
- Events published: `ContractCreated`, `ContractTerminated`
- Events consumed: none

**Module 7: ProfitabilityModule**
- Java package: `com.pms.profitability`
- Sub-packages: `application/`, `infrastructure/`, `api/`
- Responsibility: Orchestrates on-demand profitability calculation by calling MeteringQueryService, FixedCostQueryService, and ContractQueryService; persists result snapshots with data quality annotations.
- Public interface: none (calculation is API-triggered only)
- Events published: none
- Events consumed: `MeterReadingRecorded`, `MeterReplaced`, `UtilityTariffCreated`, `FixedCostPeriodStarted`, `FixedCostPeriodClosed`, `ContractCreated`, `ContractTerminated` — all mark relevant snapshots as `is_stale = true`

**Module 8: FileStorageModule**
- Java package: `com.pms.filestorage`
- Sub-packages: `domain/`, `application/`, `infrastructure/`, `api/`
- Responsibility: Manages the StoredFile lifecycle (PENDING → CONFIRMED → DELETED), generates S3 pre-signed PUT and GET URLs, and runs orphan cleanup for PENDING files not confirmed within 15 minutes.
- Public interface: `FileStorageQueryService` (method: `getConfirmedFileUrl(UUID, UUID)`)
- Public DTOs: `StoredFileSummary`
- Events published: `FileUploaded`, `FileOrphaned`
- Events consumed: none

**Module 9: AuditModule**
- Java package: `com.pms.audit`
- Sub-packages: `application/`, `infrastructure/`, `api/`
- Responsibility: Receives audit events from all other modules via the outbox and appends them to the append-only `shared.audit_log` table; provides read access to audit history for ADMIN users.
- Public interface: `AuditService` (method: `append(AuditEntry)`) — called by `OutboxEventProcessor`
- Events published: none
- Events consumed: all financial mutation events (`MeterReadingRecorded`, `TariffCreated`, `FixedCostPeriodStarted`, `ContractCreated`, `PropertyCreated`, `UserRegistered`, `PasswordChanged`, `TokenTheftDetected`)

### 3.2 Shared Kernel

Package: `com.pms.shared`

The shared kernel contains base classes and utilities used by all modules. It has zero dependencies on any module. No business logic lives here.

| Class | Type | Purpose |
|---|---|---|
| `AggregateRoot` | Abstract class | Holds `List<DomainEvent> domainEvents`; `pullDomainEvents()` returns and clears the list |
| `DomainEvent` | Sealed interface | `permits UserRegistered, PropertyCreated, MeterReadingRecorded, ...` — exhaustive at compile time |
| `DomainException` | Abstract class extends RuntimeException | Carries `String errorCode`; base for all domain rule violations |
| `Money` | Record | `BigDecimal amount` (scale 2), `String currencyCode` (ISO 4217 3-char); `add()`, `subtract()`, `multiplyPrecise()` returning `PreciseAmount` |
| `PreciseAmount` | Record | `BigDecimal amount` (scale 6), `String currencyCode`; `toStorageMoney()` rounds to scale 2 |
| `CalculationScale` | Final class | Constants: `READING=6`, `INTERMEDIATE=6`, `DAY_FRACTION=10`, `STORAGE=2`, `MARGIN=4`, `ROUNDING=HALF_UP` |
| `DateRange` | Record | `LocalDate start`, `LocalDate end`; `overlaps(DateRange)`, `contains(LocalDate)`, `daysInRange()` |
| `OutboxEntry` | JPA entity | `shared.outbox_events`; NOT `@Immutable`; status PENDING/SENT/FAILED |
| `ProcessedEvent` | JPA entity | `shared.processed_events`; idempotency table |
| `CurrencyMismatchException` | Class extends DomainException | Thrown when adding Money values with different currencies |

Rule: no class in `com.pms.shared` may import from any module package. Enforced by ArchUnit rule: `noClasses().that().resideInPackage("..shared..").should().dependOnClassesThat().resideInAnyPackage("..identity..", "..property..", "..metering..", "..fixedcost..", "..occupancy..", "..contract..", "..profitability..", "..filestorage..", "..audit..")`.

### 3.3 Module Dependency Graph (text)

Arrow means "depends on (calls the public interface of)":

```
identity      -> (none — leaf module; no dependencies)
property      -> identity (ownerUserId existence check via IdentityQueryService)
metering      -> property (propertyId ownership check via PropertyQueryService)
fixedcost     -> property (propertyId ownership check via PropertyQueryService)
occupancy     -> property (propertyId ownership check via PropertyQueryService)
               -> identity (ownerUserId reference)
contract      -> property (propertyId ownership check via PropertyQueryService)
               -> occupancy (tenantId existence check via OccupancyQueryService)
profitability -> metering  (ConsumptionResult, UtilityCostResult via MeteringQueryService)
               -> fixedcost (FixedCostForPeriod via FixedCostQueryService)
               -> contract  (ContractForPeriod via ContractQueryService)
               -> property  (PropertySummary via PropertyQueryService)
filestorage   -> identity (ownerUserId reference)
audit         -> (none — leaf module; appends events, never queries modules)
```

Cross-module calls are ALWAYS through the public `application` service interface. No module ever accesses another module's JPA entities, repository interfaces, or `domain` package classes. ArchUnit enforces this at CI time.

---

## Section 4: Future Microservices Extraction Plan

### 4.1 Extraction Phases

| Phase | Service Extracted | Trigger (metric or event) | Spring Cloud Component Introduced |
|---|---|---|---|
| Phase 1 (12–18 months) | IdentityService | Auth P95 latency > 200ms sustained, OR security audit requires credential store isolation in separate database | Spring Cloud Gateway replaces ALB routing; Spring Security Resource Server JWT validation in remaining monolith modules |
| Phase 2 (18–24 months) | FileStorageService | S3 throughput bottleneck affecting API latency, OR separate scaling needed for upload-heavy workloads | Spring Cloud Stream introduced; first RabbitMQ exchange: `filestorage.events` |
| Phase 3 (24–36 months) | ProfitabilityService | Calculation CPU spikes observable in CloudWatch CPU metrics affecting `GET /profitability` P95 > 2s | Spring Cloud Stream: `metering.events` and `contract.events` exchanges; ProfitabilityService consumes asynchronously |
| Phase 4 (36+ months) | Remaining services (Metering, FixedCost, Occupancy, Contract) | Team grows beyond 8 developers with clear domain ownership per team; 100k+ properties in production | Full RabbitMQ topology with dead-letter queues per consumer; Spring Cloud Config Server |

### 4.2 Phase 1 Identity Extraction — Concrete Technical Changes

The IIdentityService interface already exists in the monolith as `IdentityQueryService`. Extraction involves these specific changes:

1. `IdentityQueryService` implementation in remaining modules changes from direct Spring bean injection to a Feign client:

```java
// V1: direct bean injection (in-process)
@Service class PropertyApplicationService {
    @Autowired IdentityQueryService identityQueryService; // direct bean
}

// V2 (after extraction): Feign client adapter
@FeignClient(name = "identity-service", url = "${services.identity.url}")
public interface IdentityServiceClient extends IdentityQueryService {}
```

2. JWT public key moves from environment variable to JWKS endpoint. `JwtVerifier` in remaining modules changes from loading the public key from `JWT_PUBLIC_KEY` env var to fetching from `https://identity.internal/api/.well-known/jwks.json` at startup with a 1-hour cache.

3. The `identity` PostgreSQL schema moves to a separate RDS instance. The connection string in the remaining monolith drops `identity` from its Flyway `schemas` list. The `owner_user_id` columns in all other schemas remain UUID references — no structural change required.

4. `ApplicationEventPublisher` events that previously went to IdentityModule (e.g., `PropertySoftDeleted` being received by OccupancyModule) were already in-process events. The remaining monolith modules continue using `ApplicationEventPublisher` for intra-monolith communication — only the Identity boundary changes.

---

## Section 5: Complete API Overview

All endpoints use base path `/api/v1`. JWT in `Authorization: Bearer <token>` header for authenticated endpoints. Page parameters: `page` (0-indexed), `size` (default 20, max 100), `sort`.

### Identity and Auth (10 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 1 | POST | /auth/register | PUBLIC | Identity | `{email, password, firstName, lastName}` | 201 `{message}` | Rate limit: 3/IP/hour |
| 2 | POST | /auth/verify-email | PUBLIC | Identity | `{token}` | 200 `{message}` | Rate limit: 10/IP/hour |
| 3 | POST | /auth/login | PUBLIC | Identity | `{email, password}` | 200 `{accessToken, tokenType, expiresIn, refreshToken}` | Rate limit: 10/IP/15min + 5/email/15min |
| 4 | POST | /auth/refresh | PUBLIC | Identity | `{refreshToken}` | 200 `{accessToken, tokenType, expiresIn, refreshToken}` | Family theft detection |
| 5 | POST | /auth/logout | USER | Identity | `{refreshToken}` | 204 | Revokes single session |
| 6 | POST | /auth/logout-all | USER | Identity | (none) | 204 | Revokes all sessions |
| 7 | POST | /auth/forgot-password | PUBLIC | Identity | `{email}` | 200 `{message}` | Always 200; no email enumeration |
| 8 | POST | /auth/reset-password | PUBLIC | Identity | `{token, newPassword}` | 200 `{message}` | Invalidates all sessions |
| 9 | GET | /auth/me | USER | Identity | (none) | 200 `UserSummary` | Returns current user details |
| 10 | GET | /admin/users | ADMIN | Identity | (query params: page, size) | 200 `Page<UserSummary>` | FR-007; ADMIN read-only |

### Properties (5 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 11 | POST | /properties | USER | Property | `{name, street, city, postalCode, country, description?}` | 201 `PropertyResponse` | |
| 12 | GET | /properties | USER | Property | (query: page, size, includeDeleted?) | 200 `Page<PropertyResponse>` | Default excludes soft-deleted |
| 13 | GET | /properties/{propertyId} | USER | Property | (none) | 200 `PropertyResponse` | 404 if foreign or deleted |
| 14 | PUT | /properties/{propertyId} | USER | Property | `{name?, street?, city?, postalCode?, country?, description?}` | 200 `PropertyResponse` | |
| 15 | DELETE | /properties/{propertyId} | USER | Property | (none) | 204 | 409 if active tenants or meters |

### Equipment (4 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 16 | POST | /properties/{propertyId}/equipment | USER | Property | `{name, category?, purchaseDate?, purchasePrice?, currency?, serialNumber?, notes?}` | 201 `EquipmentResponse` | |
| 17 | GET | /properties/{propertyId}/equipment | USER | Property | (query: page, size) | 200 `Page<EquipmentResponse>` | |
| 18 | PUT | /properties/{propertyId}/equipment/{equipmentId} | USER | Property | `{name?, category?, purchaseDate?, purchasePrice?, currency?, serialNumber?, notes?}` | 200 `EquipmentResponse` | |
| 19 | DELETE | /properties/{propertyId}/equipment/{equipmentId} | USER | Property | (none) | 204 | Soft delete |

### Meter Chains (4 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 20 | POST | /properties/{propertyId}/meter-chains | USER | Metering | `{utilityType, unitOfMeasure, serialNumber, installationDate, initialReadingValue, initialReadingDate}` | 201 `MeterChainResponse` | Creates chain + first meter + initial reading atomically |
| 21 | GET | /properties/{propertyId}/meter-chains | USER | Metering | (query: page, size, includeDeleted?) | 200 `Page<MeterChainResponse>` | |
| 22 | GET | /meter-chains/{meterChainId} | USER | Metering | (none) | 200 `MeterChainResponse` | |
| 23 | DELETE | /meter-chains/{meterChainId} | USER | Metering | (none) | 204 | Soft delete; blocked if active readings |

### Meters (3 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 24 | GET | /meter-chains/{meterChainId}/meters | USER | Metering | (query: page, size) | 200 `Page<MeterResponse>` | Includes active and retired |
| 25 | POST | /meter-chains/{meterChainId}/replace | USER | Metering | `{replacementDate, oldMeterFinalReadingValue, newMeterSerialNumber, newMeterInitialReadingValue, newMeterInstallationDate, notes?}` | 201 `MeterReplacementResponse` | Atomic saga; SELECT FOR UPDATE on chain |
| 26 | GET | /meter-chains/{meterChainId}/replacements | USER | Metering | (none) | 200 `List<MeterReplacementResponse>` | Replacement history |

### Meter Readings (4 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 27 | POST | /meter-chains/{meterChainId}/readings | USER | Metering | `{readingDate, readingValue, photoFileId?, notes?}` | 201 `MeterReadingResponse` | 422 if value < previous; publishes outbox event |
| 28 | GET | /meter-chains/{meterChainId}/readings | USER | Metering | (query: from?, to?, page, size) | 200 `Page<MeterReadingResponse>` | Default sort: readingDate DESC |
| 29 | GET | /meter-chains/{meterChainId}/consumption | USER | Metering | (query: from, to) | 200 `ConsumptionResult` | Calculated on demand |
| 30 | POST | /meter-chains/{meterChainId}/readings/{readingId}/correct | USER | Metering | `{correctedValue, correctionReason}` | 201 `MeterReadingResponse` | Inserts new row with `correction_of`; marks original `is_superseded=true` |

### Utility Tariffs (4 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 31 | POST | /properties/{propertyId}/tariffs | USER | Metering | `{utilityType, pricePerUnit, currency, validFrom}` | 201 `TariffResponse` | Closes predecessor atomically; advisory lock; GIST constraint guard |
| 32 | GET | /properties/{propertyId}/tariffs | USER | Metering | (query: utilityType?, page, size) | 200 `Page<TariffResponse>` | Full history |
| 33 | GET | /properties/{propertyId}/tariffs/current | USER | Metering | (query: utilityType) | 200 `TariffResponse` | Currently active tariff |
| 34 | GET | /meter-chains/{meterChainId}/cost | USER | Metering | (query: from, to) | 200 `UtilityCostResult` | Tariff-weighted cost for period |

### Fixed Costs (6 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 35 | POST | /properties/{propertyId}/fixed-cost-items | USER | FixedCost | `{name, category?, amountPerMonth, currency, validFrom}` | 201 `FixedCostItemResponse` | Creates item + first period |
| 36 | GET | /properties/{propertyId}/fixed-cost-items | USER | FixedCost | (query: page, size, includeDeleted?) | 200 `Page<FixedCostItemResponse>` | |
| 37 | GET | /fixed-cost-items/{itemId}/periods | USER | FixedCost | (query: page, size) | 200 `Page<FixedCostPeriodResponse>` | Full period history |
| 38 | POST | /fixed-cost-items/{itemId}/periods | USER | FixedCost | `{amountPerMonth, currency, validFrom}` | 201 `FixedCostPeriodResponse` | Closes current period; creates new |
| 39 | POST | /fixed-cost-items/{itemId}/close | USER | FixedCost | `{validTo}` | 200 `FixedCostPeriodResponse` | Deactivates cost with end date |
| 40 | DELETE | /fixed-cost-items/{itemId} | USER | FixedCost | (none) | 204 | Soft delete item |

### Tenants (4 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 41 | POST | /tenants | USER | Occupancy | `{firstName, lastName, email?, phone?}` | 201 `TenantResponse` | Scoped to creating USER |
| 42 | GET | /tenants | USER | Occupancy | (query: page, size) | 200 `Page<TenantResponse>` | Only USER's own tenants |
| 43 | PUT | /tenants/{tenantId} | USER | Occupancy | `{firstName?, lastName?, email?, phone?}` | 200 `TenantResponse` | |
| 44 | GET | /tenants/{tenantId} | USER | Occupancy | (none) | 200 `TenantResponse` | |

### Occupancies (4 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 45 | POST | /properties/{propertyId}/occupancies | USER | Occupancy | `{tenantId, startDate}` | 201 `OccupancyResponse` | 409 if tenant has active occupancy elsewhere |
| 46 | GET | /properties/{propertyId}/occupancies | USER | Occupancy | (query: page, size, active?) | 200 `Page<OccupancyResponse>` | |
| 47 | POST | /properties/{propertyId}/occupancies/{occupancyId}/close | USER | Occupancy | `{endDate}` | 200 `OccupancyResponse` | Records departure |
| 48 | GET | /properties/{propertyId}/occupancies/current | USER | Occupancy | (none) | 200 `OccupancyResponse` or 204 | |

### Contracts (5 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 49 | POST | /properties/{propertyId}/contracts | USER | Contract | `{tenantIds[], monthlyIncomeAmount, currency, startDate, endDate?, documentFileId?}` | 201 `ContractResponse` | Currency must match property currency |
| 50 | GET | /properties/{propertyId}/contracts | USER | Contract | (query: page, size, active?) | 200 `Page<ContractResponse>` | |
| 51 | GET | /contracts/{contractId} | USER | Contract | (none) | 200 `ContractResponse` | |
| 52 | POST | /contracts/{contractId}/terminate | USER | Contract | `{terminationDate}` | 200 `ContractResponse` | Sets end date; publishes ContractTerminated |
| 53 | GET | /contracts/{contractId}/document | USER | Contract | (none) | 200 `{presignedGetUrl, expiresAt}` | S3 pre-signed GET URL for document |

### Profitability (3 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 54 | GET | /properties/{propertyId}/profitability | USER | Profitability | (query: from, to) | 200 `ProfitabilityResult` | On-demand calculation; snapshot stored if complete |
| 55 | GET | /properties/{propertyId}/profitability/snapshots | USER | Profitability | (query: page, size) | 200 `Page<ProfitabilitySnapshotSummary>` | History of calculations |
| 56 | DELETE | /properties/{propertyId}/profitability/snapshots/{snapshotId} | USER | Profitability | (none) | 204 | Force recalculation on next request |

### File Storage (3 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 57 | POST | /files/presign | USER | FileStorage | `{purpose, mimeType, sizeBytes}` | 201 `{fileId, presignedPutUrl, expiresAt}` | Client uploads directly to S3 |
| 58 | POST | /files/{fileId}/confirm | USER | FileStorage | (none) | 200 `StoredFileSummary` | Transitions PENDING → CONFIRMED |
| 59 | DELETE | /files/{fileId} | USER | FileStorage | (none) | 204 | Soft delete; not removed from S3 immediately |

### Audit (2 endpoints — ADMIN only)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 60 | GET | /admin/audit | ADMIN | Audit | (query: entityType?, entityId?, actorUserId?, from?, to?, page, size) | 200 `Page<AuditEntryResponse>` | |
| 61 | GET | /admin/audit/{auditId} | ADMIN | Audit | (none) | 200 `AuditEntryResponse` | Full before/after values |

### Admin and Ops (3 endpoints)

| # | Method | Path | Auth | Module | Request Body | Response | Notes |
|---|---|---|---|---|---|---|---|
| 62 | POST | /admin/outbox/replay/{eventId} | ADMIN | Shared | (none) | 200 `{status}` | Resets failed event to PENDING |
| 63 | GET | /actuator/health | VPC only | Actuator | (none) | 200 health JSON | ALB health probe target |
| 64 | GET | /actuator/metrics | VPC only | Actuator | (none) | 200 metrics | CloudWatch scrape target |

---

## Section 6: Database Recommendation

### 6.1 Final Schema Summary

| PostgreSQL Schema | Owning Module | Tables | Estimated rows at 12 months (50 users, avg 3 properties each) |
|---|---|---|---|
| `identity` | IdentityModule | `user_accounts`, `refresh_tokens`, `email_verification_tokens`, `password_reset_tokens` | 50 users, 150 tokens active |
| `property` | PropertyModule | `properties`, `equipment` | 150 properties, 450 equipment items |
| `metering` | MeteringModule | `meter_chains`, `meters`, `meter_replacements`, `meter_readings`, `utility_tariffs` | 600 chains, 650 meters, 200k readings, 1,200 tariffs |
| `fixed_cost` | FixedCostModule | `fixed_cost_items`, `fixed_cost_periods` | 600 items, 800 periods |
| `occupancy` | OccupancyModule | `tenants`, `tenant_occupancy_periods` | 450 tenants, 600 periods |
| `contract` | ContractModule | `contracts`, `contract_tenants`, `contract_documents` | 450 contracts, 500 tenant links, 450 documents |
| `profitability` | ProfitabilityModule | `profitability_snapshots` | 2,700 snapshots (one per property per month × 12 months) |
| `shared` | Infrastructure | `outbox_events`, `processed_events`, `audit_log`, `flyway_schema_history` | 500k audit entries, 100k outbox events (mostly SENT) |

### 6.2 Critical Constraints

The following constraints are non-negotiable correctness requirements. All were present in Phase 4; corrections from the Code Reviewer are incorporated:

1. **No cross-schema foreign keys.** All cross-module references store UUID only. Referential integrity is the application layer's responsibility via ownership checks. This is the foundational rule enabling future service extraction.

2. **GIST exclusion constraints for non-overlapping periods.** Three tables use `EXCLUDE USING gist` to prevent period overlap at the database level, which is the last line of defense against concurrent application-layer race conditions:
   - `metering.utility_tariffs`: prevents overlapping tariff periods for same `(property_id, utility_type)`
   - `fixed_cost.fixed_cost_periods`: prevents overlapping cost periods for same `item_id`
   - `occupancy.tenant_occupancy_periods`: prevents overlapping occupancy for same `tenant_id`

3. **`version BIGINT NOT NULL DEFAULT 0` on all aggregate roots with concurrent write risk.** Tables: `metering.meter_chains`, `metering.utility_tariffs`, `fixed_cost.fixed_cost_items`, `contract.contracts`, `property.properties`, `occupancy.tenants`. Added by V13 migration. Mapped to `@Version Long version` in JPA entities. `ObjectOptimisticLockingFailureException` is mapped to HTTP 409 with `Retry-After: 1` header.

4. **`correction_of UUID` and `is_superseded BOOLEAN NOT NULL DEFAULT false` on `metering.meter_readings`.** A correction creates a new reading row with `correction_of = <original_reading_id>`. The original row has `is_superseded = true`. Calculation services use only non-superseded readings. Added by V14 migration.

5. **`family_id UUID NOT NULL` and `used_at TIMESTAMPTZ` on `identity.refresh_tokens`.** Required for token theft detection (included in V1 DDL from the start — WP-18 fix). Index on `family_id` for batch revocation: `CREATE INDEX ix_refresh_tokens_family ON identity.refresh_tokens (family_id) WHERE revoked_at IS NULL`.

6. **`trace_context JSONB` on `shared.outbox_events`.** Added by V12 migration. Carries W3C `traceparent` and `tracestate` headers propagated from the originating HTTP request, enabling distributed trace correlation across the async outbox processing boundary.

7. **`@Immutable` on `MeterReadingJpaEntity`.** Hibernate throws `HibernateException` if any `UPDATE` is attempted on a meter reading row. Corrections are new rows only.

8. **Flyway schema history in `shared.flyway_schema_history`** via `spring.flyway.default-schema: shared`. Neutral location; survives V2 module extraction without stranding migration history in a bounded-context schema.

### 6.3 Final Flyway Migration Sequence

| Migration | File | Description |
|---|---|---|
| V0 | `V0__bootstrap.sql` | `CREATE EXTENSION btree_gist`; `shared.set_updated_at()` trigger function |
| V1 | `V1__create_identity_schema.sql` | `identity`: user_accounts, refresh_tokens (with family_id, used_at), email_verification_tokens, password_reset_tokens; all indexes |
| V2 | `V2__create_property_schema.sql` | `property`: properties, equipment; FK within schema; partial indexes |
| V3 | `V3__create_metering_schema.sql` | `metering`: meter_chains, meters, meter_replacements, meter_readings, utility_tariffs; GIST exclusion constraint on tariffs; covering indexes |
| V4 | `V4__create_fixed_cost_schema.sql` | `fixed_cost`: fixed_cost_items, fixed_cost_periods; GIST exclusion constraint on periods |
| V5 | `V5__create_occupancy_schema.sql` | `occupancy`: tenants, tenant_occupancy_periods; GIST exclusion constraint on occupancy |
| V6 | `V6__create_contract_schema.sql` | `contract`: contracts, contract_tenants, contract_documents |
| V7 | `V7__create_filestorage_schema.sql` | `filestorage`: stored_files; status check constraint; indexes |
| V8 | `V8__create_profitability_schema.sql` | `profitability`: profitability_snapshots with data_quality, is_stale, calculation_inputs JSONB |
| V9 | `V9__create_shared_schema.sql` | `shared`: outbox_events, processed_events, audit_log; SKIP LOCKED-compatible indexes |
| V10 | `V10__outbox_retry_columns.sql` | Add `next_retry_at TIMESTAMPTZ`, `event_version INT NOT NULL DEFAULT 1`, `status VARCHAR(20) NOT NULL DEFAULT 'PENDING'` to `shared.outbox_events` |
| V11 | `V11__profitability_snapshot_enhancements.sql` | Add `is_stale BOOLEAN NOT NULL DEFAULT false`, `has_warnings BOOLEAN NOT NULL DEFAULT false`, `calculation_inputs JSONB`, `calculation_duration_ms INT` to `profitability.profitability_snapshots` |
| V12 | `V12__outbox_trace_context.sql` | Add `trace_context JSONB NULL` to `shared.outbox_events` |
| V13 | `V13__aggregate_version_columns.sql` | `ALTER TABLE metering.meter_chains ADD COLUMN version BIGINT NOT NULL DEFAULT 0`; same for utility_tariffs, fixed_cost_items, contracts, properties, tenants |
| V14 | `V14__meter_reading_correction.sql` | Add `correction_of UUID NULL`, `is_superseded BOOLEAN NOT NULL DEFAULT false` to `metering.meter_readings`; index on `correction_of` |

---

## Section 7: Security Recommendation

### 7.1 Final Spring Security Configuration Summary

**Password hashing: Argon2id — definitive final choice.**

Rationale for choosing Argon2id over BCrypt: BCrypt has a 72-byte input limit that silently truncates longer passwords. BCrypt is parallelisable on GPU hardware, making it increasingly vulnerable to offline brute-force attacks as GPU costs decrease. Argon2id is memory-hard (configurable memory cost), GPU-resistant, side-channel-resistant (the `id` variant), and is the PHC winner since 2015. Spring Security 6 provides `Argon2PasswordEncoder` as a first-class supported encoder. The parameters `memory=65536 KB, iterations=3, parallelism=1` are the Phase 7 PHC recommended minimum and produce a ~100ms hash time on a 2-core server — acceptable for an auth endpoint with rate limiting.

```java
@Bean
public PasswordEncoder passwordEncoder() {
    // Argon2id — final, authoritative choice.
    // memory=65536 KB, iterations=3, parallelism=1, saltLength=32, hashLength=64
    return new Argon2PasswordEncoder(65536, 3, 1, 32, 64);
}
```

**JWT: RS256 via Nimbus JOSE JWT.**

- Access token TTL: 15 minutes
- Refresh token TTL: 7 days (authoritative; configured via `security.refresh-token.ttl-days: 7`)
- Claims: `iss=pms-api`, `sub=<userId UUID>`, `aud=pms-client`, `iat`, `exp`, `jti`, `email`, `role`, `ver=1`
- Refresh token: opaque `SecureRandom` 256-bit value, Base64URL-encoded; stored as SHA-256 hex in DB
- Family-based theft detection: reuse of any used/revoked token in a family triggers revocation of all tokens in the family

**JWT validation — all five checks required (WP-07 fix):**

```java
// In JwtVerifier.verify(String tokenString)
SignedJWT signedJWT = SignedJWT.parse(tokenString);
JWSHeader header = signedJWT.getHeader();

// 1. Algorithm check — explicitly reject 'none' and 'HS256'
if (!JWSAlgorithm.RS256.equals(header.getAlgorithm())) {
    throw new JwtValidationException("Unsupported algorithm: " + header.getAlgorithm());
}

// 2. Signature verification
RSASSAVerifier verifier = new RSASSAVerifier(rsaPublicKey);
if (!signedJWT.verify(verifier)) {
    throw new JwtValidationException("Invalid signature");
}

JWTClaimsSet claims = signedJWT.getJWTClaimsSet();

// 3. Issuer check
if (!"pms-api".equals(claims.getIssuer())) {
    throw new JwtValidationException("Invalid issuer");
}

// 4. Audience check
if (!claims.getAudience().contains("pms-client")) {
    throw new JwtValidationException("Invalid audience");
}

// 5. Expiry check (with 30-second clock skew tolerance for distributed deployments)
Date expiryWithSkew = new Date(claims.getExpirationTime().getTime() + 30_000);
if (new Date().after(expiryWithSkew)) {
    throw new JwtValidationException("Token expired");
}

// 6. Subject is valid UUID
UUID.fromString(claims.getSubject()); // throws IllegalArgumentException if invalid
```

### 7.2 Spring Security Filter Chain (Final)

Filter execution order (outermost to innermost):

1. `CorrelationIdFilter` — generates `X-Request-Id` UUID if absent; populates MDC `requestId` for log correlation
2. `JwtAuthenticationFilter` — extracts Bearer token; calls `JwtVerifier.verify()`; populates `SecurityContextHolder` with `UsernamePasswordAuthenticationToken`
3. Spring Security filter chain (`SecurityFilterChain` bean):
   - `SessionCreationPolicy.STATELESS` — no `HttpSession` ever created
   - CSRF disabled — stateless JWT API; no cookie session to protect
   - CORS — explicit allowed origins from `security.allowed-origins` configuration; fails fast at startup if empty in non-dev environments
   - `authorizeHttpRequests`: public paths (`/auth/**`, `/actuator/health/**`); all other paths require authentication
   - `exceptionHandling`: `authEntryPoint` returns 401 JSON; `accessDeniedHandler` returns 403 JSON
4. Bucket4j rate limiting filter — keyed on endpoint + IP/email composite; returns 429 with `Retry-After` header
5. Method-level `@PreAuthorize("hasRole('ADMIN')")` on admin endpoints

Actuator endpoints accessible only from VPC CIDR range via `application-prod.yml`:
```yaml
management:
  endpoints:
    web:
      exposure:
        include: health,metrics,prometheus
```
Enforced via AWS Security Group: inbound on port 8080 from VPC CIDR only; no public internet access to actuator.

### 7.3 Object-Level Authorisation Rule

This rule applies to every service method that takes a `propertyId` parameter:

```java
// PropertyAuthorizationService — called at the start of every property-scoped service method
public void verifyOwnership(UUID propertyId, UUID requestingUserId) {
    if (!propertyQueryService.existsAndOwnedBy(propertyId, requestingUserId)) {
        // Returns 404, never 403 — prevents IDOR enumeration
        // An attacker guessing UUIDs receives the same response whether:
        // (a) the property does not exist, or
        // (b) the property exists but belongs to another user
        throw new ResourceNotFoundException("Property", propertyId);
    }
}
```

ADMIN bypasses this check. The `@PreAuthorize("hasRole('ADMIN') or @propertyAuth.verifyOwnership(...)")` pattern is used at the service method level, not the controller level, to ensure domain-layer authorisation cannot be bypassed by adding a new controller endpoint.

---

## Section 8: Event-Driven Recommendation

### 8.1 Final Outbox Implementation (All Code Reviewer Corrections Applied)

The corrected outbox processing pattern resolves WP-01 and WP-02:

```java
package com.pms.shared.outbox;

import net.javacrumbs.shedlock.spring.annotation.SchedulerLock;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

/**
 * Outbox worker: polls for pending events every 1 second.
 * NOT @Transactional — fetches event IDs only, then delegates each
 * to OutboxEventProcessor which processes in its own REQUIRES_NEW transaction.
 *
 * @SchedulerLock prevents concurrent workers across ECS tasks.
 * Each ECS task has this bean; ShedLock ensures only one runs at a time.
 */
@Component
public class OutboxWorker {

    private final OutboxRepository outboxRepository;
    private final OutboxEventProcessor outboxEventProcessor;

    public OutboxWorker(OutboxRepository outboxRepository,
                        OutboxEventProcessor outboxEventProcessor) {
        this.outboxRepository = outboxRepository;
        this.outboxEventProcessor = outboxEventProcessor;
    }

    @Scheduled(fixedDelay = 1000)
    @SchedulerLock(name = "outbox-worker", lockAtMostFor = "PT30S", lockAtLeastFor = "PT1S")
    public void processOutbox() {
        // NOT @Transactional here.
        // Fetches only IDs (short read transaction inside findDispatchableIds).
        // Row locks are acquired per-event inside processOne's REQUIRES_NEW transaction.
        List<UUID> dispatchableIds = outboxRepository.findDispatchableIds(Instant.now(), 100);
        for (UUID id : dispatchableIds) {
            outboxEventProcessor.processOne(id);
        }
    }
}
```

```java
package com.pms.shared.outbox;

import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import java.util.UUID;

/**
 * Processes one outbox event in its own REQUIRES_NEW transaction.
 * Each event: idempotency check → dispatch → mark SENT.
 * On any exception: schedule retry; exception does not propagate to caller.
 */
@Component
public class OutboxEventProcessor {

    private final OutboxRepository outboxRepository;
    private final ProcessedEventRepository processedEventRepository;
    private final OutboxDispatcher dispatcher;

    // constructor injection omitted for brevity

    @Transactional(propagation = Propagation.REQUIRES_NEW, timeout = 30)
    public void processOne(UUID entryId) {
        // Re-fetch with FOR UPDATE in this transaction's scope (REQUIRES_NEW)
        OutboxEntry entry = outboxRepository.findByIdForUpdate(entryId)
                .orElse(null);
        if (entry == null) {
            return; // already processed by another instance (race after ShedLock failover)
        }

        // Idempotency: INSERT ... ON CONFLICT DO NOTHING
        // If 0 rows inserted, this event was already processed — skip.
        boolean inserted = processedEventRepository.insertIfAbsent(
                entry.getId(), entry.getEventType(), "outbox-worker");
        if (!inserted) {
            entry.markSent();
            outboxRepository.save(entry);
            return;
        }

        try {
            dispatcher.dispatch(entry);
            entry.markSent();
        } catch (Exception ex) {
            entry.scheduleNextRetry(ex.getMessage()); // max 3 retries with 5s fixed delay (MVP)
        }
        outboxRepository.save(entry);
    }
}
```

```java
// OutboxRepository — native query for SKIP LOCKED
// The SELECT runs in a short read-only transaction inside findDispatchableIds()
// OR as the first operation inside the REQUIRES_NEW transaction in processOne()

@Repository
public interface OutboxRepository extends JpaRepository<OutboxEntry, UUID> {

    // Called by OutboxWorker to get IDs only (no row locks at this point)
    @Query(value = """
        SELECT id FROM shared.outbox_events
        WHERE status = 'PENDING'
          AND (next_retry_at IS NULL OR next_retry_at <= :now)
        ORDER BY created_at ASC
        LIMIT :batchSize
        FOR UPDATE SKIP LOCKED
        """, nativeQuery = true)
    List<UUID> findDispatchableIds(@Param("now") Instant now,
                                   @Param("batchSize") int batchSize);

    // Called inside REQUIRES_NEW transaction to re-acquire the row lock
    @Query(value = """
        SELECT * FROM shared.outbox_events
        WHERE id = :id
        FOR UPDATE
        """, nativeQuery = true)
    Optional<OutboxEntry> findByIdForUpdate(@Param("id") UUID id);
}
```

The `OutboxSchedulingConfiguration` that enables scheduling lives in `com.pms.shared.outbox`:

```java
@Configuration
@EnableScheduling
@EnableSchedulerLock(defaultLockAtMostFor = "PT30S")
public class OutboxSchedulingConfiguration {
    // Intentionally empty. Placement in com.pms.shared.outbox makes ownership unambiguous.
    // Both annotations required: @EnableScheduling activates @Scheduled;
    // @EnableSchedulerLock activates @SchedulerLock.
}
```

### 8.2 RabbitMQ Evolution Path

When ProfitabilityModule is extracted (Phase 3, 24–36 months), `OutboxEventProcessor.processOne()` changes from in-process dispatch to Spring Cloud Stream `StreamBridge`. The change is 5 lines in `OutboxDispatcher`:

```java
// V1 (in-process):
dispatcher.dispatch(entry);
// → routes to ProfitabilityEventConsumer.handleEvent(entry) via switch on event_type

// V2 (RabbitMQ via Spring Cloud Stream):
streamBridge.send(
    routingKey(entry.getEventType()),  // e.g., "metering.events"
    MessageBuilder
        .withPayload(entry.getPayload())
        .setHeader("eventType", entry.getEventType())
        .setHeader("traceContext", entry.getTraceContext())
        .build()
);
// OutboxEntry is marked SENT immediately after send() returns.
// RabbitMQ delivery guarantee is AT_LEAST_ONCE; consumers are idempotent via ProcessedEvent.
```

The `ProcessedEvent` idempotency table and the consumer-side check (`insertIfAbsent`) do not change. Only the transport changes.

### 8.3 Transactional Outbox Write Pattern (Correct)

Domain event → outbox entry write happens in `@TransactionalEventListener(phase = BEFORE_COMMIT)`:

```java
@Component
public class OutboxEventListener {

    private final OutboxRepository outboxRepository;

    // Runs BEFORE_COMMIT: same ACID transaction as the business write.
    // If the business transaction rolls back, this outbox entry is never committed.
    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onDomainEvent(DomainEvent event) {
        OutboxEntry entry = OutboxEntry.from(event); // serialize to JSON payload
        outboxRepository.save(entry);
    }
}
```

This is the guarantee: no event is written to the outbox unless the domain state change committed successfully. Zero events are lost on crash.

---

## Section 9: Top 5 Technical Risks

**Risk 1: Financial calculation precision error**
- Description: A `BigDecimal` scale error, missing interpolation edge case, or tariff gap producing an incorrect profitability figure that a user acts upon financially.
- Probability x Impact: Low probability (code reviewer found and fixed the `Money.multiply()` issue) x Catastrophic impact (user makes financial decisions on wrong data; trust destroyed).
- Mitigation: `CalculationScale` constants enforced everywhere; no `double` or `float` in financial code; `Money.multiplyPrecise()` returns `PreciseAmount` at scale 6; `PreciseAmount.toStorageMoney()` rounds at output boundary only; `DataQuality` enum surfaced in every API response so users know when data is interpolated or incomplete; unit tests for all worked examples from Phase 7.
- Early warning: `pms.profitability.errors.total` counter spike; `DataQuality != COMPLETE` ratio in CloudWatch exceeding 5% of calculations; SEV1 alarm `PMS-SEV1-FinancialCalcError`.

**Risk 2: Concurrent aggregate write without optimistic lock (Stale Entity)**
- Description: Two simultaneous requests load the same `MeterChainJpaEntity`, both pass the monotonicity check on the same previous reading value, and both insert conflicting readings. The `SELECT FOR UPDATE` in the reading flow is the primary guard, but it only works if all code paths use it — a future refactoring that adds a new code path without `FOR UPDATE` would silently break correctness.
- Probability x Impact: Medium probability (virtual threads make concurrent requests more common) x High impact (readings can be silently lost or duplicated; financial history corrupted).
- Mitigation: `@Version Long version` on all aggregate JPA entities (WP-03 fix); `ObjectOptimisticLockingFailureException` mapped to HTTP 409 with `Retry-After: 1`; ArchUnit test asserting no `MeteringService` method writes to `meter_readings` without first calling `findByIdForUpdate`; GIST exclusion constraint on tariffs and fixed cost periods as DB-level backstop.
- Early warning: `ObjectOptimisticLockingFailureException` stack traces in CloudWatch Logs; elevated 409 rate on `POST /meter-chains/{id}/readings`; SEV2 alert.

**Risk 3: Outbox worker stall — events stuck in PENDING indefinitely**
- Description: `OutboxWorker` stops processing (ShedLock not released after ECS task crash; Redis node failure with no failover; all 3 retries exhausted on a transient DB error) and events accumulate as PENDING. Profitability snapshots are never marked stale. Users get stale results without warning.
- Probability x Impact: Medium probability (Redis or DB transient failures are expected) x High impact (silent data staleness; SLO-03 breach).
- Mitigation: ShedLock `lockAtMostFor = "PT30S"` auto-releases lock after 30 seconds even if ECS task crashes; `OutboxHealthIndicator` at `/actuator/health/readiness` marks service not ready if pending count > 500 for > 60 seconds; SEV2 alarm `PMS-SEV2-OutboxBacklog` at pending > 100; admin `/admin/outbox/replay/{eventId}` endpoint for manual recovery; runbook RB-02.
- Early warning: `pms.outbox.pending` gauge rising in CloudWatch; `pms.outbox.events.failed.total` counter increasing; SEV1 `PMS-SEV1-OutboxDeadLetterSpike` at > 10 failures.

**Risk 4: RDS connection exhaustion under auto-scale**
- Description: ECS auto-scales from 2 to 10 tasks. Each task has HikariCP `maximum-pool-size: 20`. At 10 tasks this is 200 connections. RDS `db.r6g.large` supports approximately 800 `max_connections` — headroom exists, but a connection leak (holding connections beyond `max-lifetime`) or `connection-timeout` misconfiguration causes pool exhaustion under load spikes.
- Probability x Impact: Medium probability (HikariCP `leak-detection-threshold` catches leaks, but misconfigured code can create leaks that evade detection) x High impact (new requests queue for connections; P95 latency spikes; SLO-01 and SLO-02 breach).
- Mitigation: `maximum-pool-size: 20` per task (200 at 10 tasks, leaving 600 for RDS headroom); `connection-timeout: 30000`; `max-lifetime: 600000` (10 minutes; rotate before RDS recycles at 8 hours); `leak-detection-threshold: 60000`; `open-in-view: false` prevents connection holding during response serialization; RDS Proxy in post-MVP roadmap.
- Early warning: `hikari.connections.active` / `hikari.connections.max` > 80%; `RDS DatabaseConnections` CloudWatch metric > 80% of `max_connections`; SEV2 alarm `PMS-SEV2-DBConnectionsHigh`.

**Risk 5: Flyway migration failure on rolling deploy**
- Description: A backward-incompatible migration (e.g., `ALTER TABLE ... DROP COLUMN` where the old code still references the column) or a syntax error in a migration file blocks all new ECS task startups during a rolling deploy. Old tasks continue serving traffic on the old schema version; new tasks fail health checks and never replace old tasks.
- Probability x Impact: Low probability (migration policy enforced in staging first; never modify existing V{n} files) x High impact (deploy is blocked; rollback requires running a compensating migration or manually reverting the Flyway checksum table).
- Mitigation: All migrations tested in staging before production deploy; three-phase migration strategy for schema changes (Phase 1: add new column nullable; Phase 2: populate; Phase 3: add NOT NULL constraint); never drop columns in the same deploy that removes the code referencing them; `spring.flyway.validate-on-migrate: true` catches checksum mismatches immediately; SEV2 alarm `PMS-SEV2-FlywayMigrationFailed`.
- Early warning: ECS rolling deploy shows 0 healthy new tasks after `start-period=60s`; CloudWatch ECS `HealthyHostCount` drops below min desired count.

---

## Section 10: Top 5 Business Risks

**Risk 1: User distrust from incorrect profitability figures**
- Description: A user relies on the profitability calculation to make a financial decision (setting rent, selling the property, filing taxes) and discovers the figure was wrong due to a tariff gap, missing reading, or calculation bug. Even one confirmed incorrect calculation destroys trust permanently.
- Severity: Critical
- Mitigation: `DataQuality` enum in every profitability API response explicitly marks results as `COMPLETE`, `INTERPOLATED`, or `INCOMPLETE`; `has_warnings` flag surfaces tariff gaps; frontend must display data quality prominently, not hide it; calculation inputs stored in `calculation_inputs` JSONB for full auditability; ability to reproduce any historical calculation from stored inputs; unit tests for all worked examples from Phase 7 section 6.2.

**Risk 2: Data loss during MVP period before backup verification process is established**
- Description: RDS automated backups run nightly. Without a tested restore procedure, the backup is theoretical. If data loss occurs (accidental bulk delete, migration error, ransomware), recovery time is unknown until the runbook is executed under pressure.
- Severity: High
- Mitigation: Monthly restore test procedure (Phase 8 Section 7.3): restore latest RDS snapshot to a temporary instance, run Flyway validation, execute a test query, document restore time; S3 versioning for uploaded files; runbook RB-05 written and reviewed before production launch (Sprint 12 deliverable).

**Risk 3: Premature optimisation blocking MVP delivery**
- Description: The architecture as designed (before Code Reviewer simplifications) included full snapshot invalidation pipeline, 5-level exponential backoff, 23 CloudWatch alarms, and Spring Modulith + ArchUnit dual enforcement. Building all of it before the first user exists burns development capacity on infrastructure that provides zero user value at 50 users.
- Severity: High
- Mitigation: Code Reviewer simplifications are incorporated: snapshot invalidation deferred (OE-01); ArchUnit only, not Spring Modulith (OE-02); 3-retry fixed delay, not 5-level exponential backoff (OE-03); 5 critical alarms only at launch, not 23 (OE-06); post-MVP roadmap is explicitly trigger-based, not time-based.

**Risk 4: Single developer dependency if architecture is not documented**
- Description: At 2 developers, one developer holds all architectural knowledge. If they leave, the remaining developer cannot safely modify the meter replacement saga, the outbox transaction boundaries, or the financial calculation precision rules without detailed documentation.
- Severity: High
- Mitigation: This document (Phase 11) is the architectural knowledge base; it must be stored in the repository root; key decisions (BigDecimal scale rules, outbox transaction boundaries, 404-not-403 rule, GIST constraint rationale) are documented in code comments at the relevant class, not only in this document; ADR (Architectural Decision Record) files for the 5 most controversial decisions.

**Risk 5: Open question A-02 (pro-ration formula) resolved incorrectly producing legally disputable income figures**
- Description: The pro-ration formula for contract income affects how much income a landlord reports for partial months. Different formulas (calendar days vs 30-day month vs actual days in month) produce different figures that could affect tax declarations.
- Severity: Medium
- Mitigation: A-02 is resolved: actual calendar days per month (`daysInMonth(month)` per calendar month). This is the standard approach in residential tenancy law in most European jurisdictions. The formula is documented in Section 1.3 and implemented verbatim in `ContractIncomeCalculationService`. The full worked example from Phase 7 Section 5 is a required unit test (`ContractIncomeCalculationServiceTest.testPartialMonthProration()`).

---

## Section 11: Sprint-by-Sprint MVP Roadmap

12 sprints of 2 weeks each. Total: 24 weeks (6 months). Team: 2 senior developers.

### Sprint 1 — Foundation (weeks 1–2)

Goals:
- Spring Boot project skeleton with all dependencies declared
- Local Docker Compose environment for all developers
- CI/CD pipeline running on every PR
- First Flyway migration applying successfully

Spring Boot deliverables:
- `pom.xml` with all dependencies from Section 1.1 technology stack
- `PmsApplication.java` with `@SpringBootApplication`
- `application.yml` base config (virtual threads, Flyway schemas, graceful shutdown)
- `application-dev.yml`, `application-staging.yml`, `application-prod.yml`
- `docker-compose.yml`: PostgreSQL 16, Redis 7, MinIO (S3-compatible)
- `V0__bootstrap.sql` (btree_gist extension, set_updated_at trigger)
- `ModuleBoundaryTest.java` skeleton with first ArchUnit rule
- GitHub Actions `ci.yml` workflow: compile, unit test, ArchUnit
- `logback-spring.xml` with Logstash JSON encoder
- `OutboxSchedulingConfiguration` in `com.pms.shared.outbox`

Done criteria:
- `./mvnw test` passes with zero failures
- `docker-compose up` starts all three services (PostgreSQL, Redis, MinIO)
- `./mvnw flyway:migrate` applies V0 successfully
- GitHub Actions CI workflow passes on a sample PR
- `ModuleBoundaryTest` fails with a meaningful message if a module imports another module's domain class

### Sprint 2 — Identity Module (weeks 3–4)

Goals:
- Full user registration and email verification flow
- Login with JWT issuance
- Argon2id password hashing confirmed working
- Identity schema complete

Spring Boot deliverables:
- `V1__create_identity_schema.sql` complete (with `family_id`, `used_at` on refresh_tokens — WP-18 fix)
- `UserAccountJpaEntity` with `@Version Long version`
- `IdentityApplicationService`: `register()`, `verifyEmail()`, `login()`
- `JwtService`: RS256 token issuance with Nimbus JOSE JWT; claims: iss, sub, aud, iat, exp, jti, email, role, ver
- `AuthController`: POST /auth/register, POST /auth/verify-email, POST /auth/login
- `PasswordEncoder` bean: `Argon2PasswordEncoder(65536, 3, 1, 32, 64)`
- `OutboxEventListener` with `@TransactionalEventListener(phase = BEFORE_COMMIT)` for `UserRegistered` event
- Email `NotificationService` stub (logs to console in dev, sends SES in prod)
- `IdentityQueryService` public interface implemented

Done criteria:
- POST /auth/register → 201; verification email logged in dev console
- POST /auth/verify-email with valid token → 200; account status = ACTIVE
- POST /auth/login → 200 with `accessToken` (RS256 JWT) and `refreshToken`
- POST /auth/login with unverified account → 403 EMAIL_NOT_VERIFIED
- `Argon2PasswordEncoder` in use confirmed by debug log showing `$argon2id$` prefix in stored hash
- Unit tests cover: duplicate email → 409; wrong password → 401; constant-time dummy hash on missing user

### Sprint 3 — Refresh Token + Security Hardening (weeks 5–6)

Goals:
- Refresh token rotation with family-based theft detection
- Rate limiting on auth endpoints
- Complete Spring Security filter chain
- Correlation ID logging

Spring Boot deliverables:
- `RefreshTokenService`: `refresh()` with SELECT FOR UPDATE, family revocation on token reuse
- `AuthController`: POST /auth/refresh, POST /auth/logout, POST /auth/logout-all
- `JwtAuthenticationFilter`: validates alg=RS256, iss=pms-api, aud=pms-client, exp, sub UUID (WP-07 fix)
- `SecurityConfig` complete: STATELESS, CSRF disabled, explicit CORS origins (WP-15 fix), Bucket4j filter
- `CorrelationIdFilter` adding `X-Request-Id` to MDC
- `application-prod.yml`: HikariCP `connection-timeout: 30000`, `keepalive-time: 60000`, `initialization-fail-timeout: -1` (WP-08 fix)
- Rate limiting: 10 login attempts per IP per 15 minutes via Bucket4j + Redis
- `@ControllerAdvice` for `ObjectOptimisticLockingFailureException` → 409 with `Retry-After: 1`

Done criteria:
- Refresh token rotation works: old token rejected after use; new token returned
- Theft detection: presenting a used refresh token revokes entire family; subsequent refresh returns 401 SESSION_INVALIDATED
- Concurrent refresh test: two simultaneous refresh requests with the same token result in one success and one 401
- Rate limit test: 11th login attempt from same IP returns 429 within 15-minute window
- JWT with `alg=none` returns 401

### Sprint 4 — Property Module (weeks 7–8)

Goals:
- Property CRUD with ownership authorisation
- Equipment CRUD
- Soft-delete with active-dependency check

Spring Boot deliverables:
- `V2__create_property_schema.sql` with `version BIGINT NOT NULL DEFAULT 0` on properties table
- `PropertyJpaEntity` with `@Version Long version`
- `PropertyApplicationService`: `createProperty()`, `listProperties()`, `getProperty()`, `updateProperty()`, `softDeleteProperty()`
- `PropertyAuthorizationService.verifyOwnership()` throwing `ResourceNotFoundException` (404, never 403)
- `PropertyController`: all 5 property endpoints + 4 equipment endpoints
- `PropertyQueryService` implementation
- `V2` equipment table with `purchase_price NUMERIC(20,2)`, `currency_code CHAR(3)`, currency-price paired check constraint

Done criteria:
- USER creates property → 201; property owned by authenticated user
- USER accesses another user's property ID → 404 (not 403)
- USER soft-deletes property with no active meters/tenants → 204
- ArchUnit `ModuleBoundaryTest` passes: property module does not depend on metering, fixedcost, etc.
- `Page<PropertyResponse>` returned from GET /properties with correct pagination metadata

### Sprint 5 — Metering Module: Meter Chains and Replacements (weeks 9–10)

Goals:
- MeterChain aggregate with concurrent write protection
- Meter installation and retirement
- Meter replacement saga (atomic)

Spring Boot deliverables:
- `V3__create_metering_schema.sql` with `version BIGINT NOT NULL DEFAULT 0` on meter_chains; GIST exclusion on utility_tariffs; covering indexes
- `MeterChainJpaEntity` with `@Version Long version`
- `MeteringApplicationService`: `createMeterChain()`, `replaceMeter()`
- `OutboxRepository.findByIdForUpdate()` native query with FOR UPDATE (WP-02 fix)
- Meter replacement: SELECT FOR UPDATE on MeterChain row; atomic single `@Transactional`: retire old meter, install new meter, write both readings, publish `MeterReplaced` outbox event
- `MeterReadingJpaEntity` with `@Immutable`, `cascade = {PERSIST, MERGE}`, `orphanRemoval = false` (WP-05 fix)

Done criteria:
- Create meter chain → 201; first meter in ACTIVE state; initial reading recorded
- Replace meter → 201; old meter in RETIRED state; new meter in ACTIVE state; replacement record created; both readings in same transaction
- Concurrent replacement test: two simultaneous POST /meter-chains/{id}/replace for the same chain → one 201, one 409
- Unit test: meter chain invariant — at most one ACTIVE meter at any time

### Sprint 6 — Metering Module: Readings and Tariffs (weeks 11–12)

Goals:
- Meter reading submission with monotonicity validation
- Consumption calculation service
- Utility tariff management with period enforcement
- Outbox events for readings and tariffs

Spring Boot deliverables:
- `MeteringApplicationService.recordReading()`: SELECT FOR UPDATE on MeterChain; validate value >= previous; INSERT reading + outbox event in single `@Transactional`
- `ConsumptionCalculationService.linearInterpolate()`: implementation from Phase 7 Section 2.2
- `TariffService.createTariff()` with `pg_advisory_xact_lock()` for first-tariff race (WP-12 fix)
- `UtilityTariffJpaEntity` with `@Version Long version`
- GET /meter-chains/{id}/readings returns `Page<MeterReadingResponse>` with Pageable (WP-10 fix)
- GET /meter-chains/{id}/consumption returns `ConsumptionResult` with `DataQuality` field
- All meter reading list endpoints paginated

Done criteria:
- Reading value < previous → 422 with specific message including minimum acceptable value
- Two readings on same date for same meter → 409 (unique constraint)
- Consumption calculation matches Phase 7 Section 2.2 worked example to 6 decimal places
- Tariff period non-overlap enforced: duplicate tariff for same (property, utility_type, date range) → 409 domain error (not raw DB constraint error)
- Outbox event `metering.meter-reading.recorded` written to `shared.outbox_events` in same transaction as reading insert

### Sprint 7 — Fixed Costs and Occupancy (weeks 13–14)

Goals:
- Fixed cost items and periods with pro-ration calculation
- Tenant CRUD
- Occupancy management with overlap prevention

Spring Boot deliverables:
- `V4__create_fixed_cost_schema.sql` with GIST exclusion on fixed_cost_periods; `version` column on items
- `V5__create_occupancy_schema.sql` with GIST exclusion on occupancy periods; `version` column on tenants
- `FixedCostApplicationService`: full CRUD; `startNewPeriod()` closes predecessor atomically
- `FixedCostCalculationService.proRateForPeriod()`: actual calendar days formula from Phase 7 Section 4
- `OccupancyApplicationService`: `createTenant()`, `assignTenant()`, `recordDeparture()`; `existsActiveTenancyForProperty()` for property deletion guard
- `TenantJpaEntity` with `@Version Long version`

Done criteria:
- Fixed cost pro-ration matches Phase 7 Section 4.1 worked example (350 PLN/month × 15 days in Feb = 187.50 PLN)
- Assigning tenant already occupying another property → 409
- Two overlapping occupancy periods for same tenant → 409 (GIST constraint)
- Soft-delete property with active occupancy → 409 PROPERTY_HAS_ACTIVE_DEPENDENCIES

### Sprint 8 — Contract Module and File Storage (weeks 15–16)

Goals:
- Contract CRUD with income pro-ration
- Contract document upload via S3 pre-signed URLs
- Meter reading photo upload
- Orphan cleanup for PENDING files

Spring Boot deliverables:
- `V6__create_contract_schema.sql`; `V7__create_filestorage_schema.sql`
- `ContractApplicationService`: `createContract()`, `terminateContract()`; currency validation (CurrencyMismatchException on mixed currencies)
- `ContractIncomeCalculationService.proRateForPeriod()`: multi-month spanning from Phase 7 Section 5
- `ContractJpaEntity` with `@Version Long version`
- `FileStorageService`: pre-signed PUT URL generation; confirm flow (PENDING → CONFIRMED); orphan cleanup `@Scheduled` every 15 minutes
- `StoredFile` state machine: PENDING → CONFIRMED → DELETED; MIME type validation (content-type header not trusted; magic bytes check)
- `ContractQueryService` public interface

Done criteria:
- Contract income pro-ration matches Phase 7 Section 5.2 worked example
- Currency mismatch between contracts on same property calculation → 422 CURRENCY_MISMATCH
- Pre-signed PUT URL generated; file uploaded to MinIO; POST /files/{id}/confirm → 200 CONFIRMED
- PENDING files older than 15 minutes cleaned up to EXPIRED by scheduled job
- Contract document attached; GET /contracts/{id}/document → pre-signed GET URL

### Sprint 9 — Profitability Calculation (weeks 17–18)

Goals:
- End-to-end profitability calculation
- DataQuality detection (COMPLETE, INTERPOLATED, INCOMPLETE, TARIFF_GAP_DETECTED)
- Profitability snapshot persistence
- Complete worked example validation

Spring Boot deliverables:
- `V8__create_profitability_schema.sql`; `V11__profitability_snapshot_enhancements.sql`
- `ProfitabilityCalculationService`: orchestrates MeteringQueryService, FixedCostQueryService, ContractQueryService; single `@Transactional(readOnly=true)` for consistent snapshot read
- `DataQuality` enum: `COMPLETE`, `INTERPOLATED`, `INCOMPLETE`, `TARIFF_GAP_DETECTED`
- `ProfitabilitySnapshot` entity stored with `calculation_inputs` JSONB (all source IDs)
- GET /properties/{id}/profitability: on-demand calculation; snapshot stored if DataQuality = COMPLETE
- `CurrencyMismatchException` at calculation time → 422

Done criteria:
- Phase 7 Section 6.2 full worked example produces correct result to 2dp
- Missing readings for a meter → `data_quality: INCOMPLETE`, `has_warnings: true` in response
- Tariff gap → `data_quality: TARIFF_GAP_DETECTED`; utility cost for gap period = zero with explicit warning field
- `calculation_inputs` JSONB contains all reading IDs, tariff IDs, fixed cost period IDs, contract IDs used
- Performance test: 12-month calculation with 10 meters × 365 readings each completes in < 2 seconds (NFR-001)

### Sprint 10 — Transactional Outbox and Event Processing (weeks 19–20)

Goals:
- Full outbox worker operational
- Idempotency table operational
- Profitability snapshot marked stale on relevant events
- Audit logging for all financial mutations
- Outbox stress test

Spring Boot deliverables:
- `V9__outbox_retry_columns.sql`; `V10__processed_events.sql`; `V12__outbox_trace_context.sql`; `V13__aggregate_version_columns.sql`; `V14__meter_reading_correction.sql`
- `OutboxWorker` final implementation (NOT `@Transactional`; delegates to `OutboxEventProcessor`)
- `OutboxEventProcessor.processOne()` with `REQUIRES_NEW`, idempotency check, 3-retry fixed 5-second delay
- `OutboxRepository.findDispatchableIds()` native query with SKIP LOCKED
- `ProfitabilityEventConsumer` marking `profitability_snapshots.is_stale = true` on relevant events
- `AuditService.append()` writing to `shared.audit_log`
- `OutboxHealthIndicator` for readiness probe

Done criteria:
- Meter reading submission triggers outbox event; outbox worker processes within 2 seconds; profitability snapshot marked stale within 5 seconds
- Duplicate event processing (same `event_id` submitted twice) is idempotent: second process is no-op
- Outbox stress test: 1000 events processed by worker in < 60 seconds without deadlock
- All financial mutations (reading, tariff, contract, fixed cost) appear in `shared.audit_log`
- Dead event (after 3 retries) logged at ERROR level with full payload; `pms.outbox.events.failed.total` counter incremented

### Sprint 11 — Observability and Production Hardening (weeks 21–22)

Goals:
- All Micrometer metrics emitting
- Spring Boot Actuator health indicators operational
- CloudWatch alarms configured
- Graceful shutdown validated

Spring Boot deliverables:
- `OutboxHealthIndicator`, `S3HealthIndicator`, `DatabaseHealthIndicator`
- Micrometer custom metrics: `pms.meter.readings.submitted.total`, `pms.outbox.pending` gauge, `pms.profitability.errors.total`, `pms.auth.token.theft.total`, `pms.files.upload.confirmed.total`
- `micrometer-registry-cloudwatch2` configured in `application-prod.yml`
- 5 critical CloudWatch alarms: ECS task count < 1, RDS connections = 0, HTTP 5xx > 5%, JVM heap > 90%, outbox pending > 500
- Graceful shutdown confirmed: `server.shutdown: graceful`, `spring.lifecycle.timeout-per-shutdown-phase: 30s`
- Load test: k6 script simulating 50 concurrent users over 10 minutes; all SLOs maintained

Done criteria:
- GET /actuator/health returns all components UP; readiness probe fails when outbox pending > 500
- Graceful shutdown: send SIGTERM; in-progress 400ms profitability calculation completes; no 502s logged
- All 5 critical CloudWatch alarms trigger test notifications correctly
- k6 load test: P95 < 500ms, P99 < 2000ms, zero 5xx responses under 50 concurrent users

### Sprint 12 — Staging Deploy and Pre-Launch Hardening (weeks 23–24)

Goals:
- Full staging environment on AWS matching production topology
- Security pre-launch checklist completed
- All runbooks written and tested in staging
- ArchUnit boundary tests complete

Spring Boot deliverables:
- ECS Fargate task definition with all environment variables from Secrets Manager
- RDS PostgreSQL 16 Multi-AZ instance provisioned; Flyway migration runs on first deploy
- ElastiCache Redis cluster provisioned
- GitHub Actions `deploy.yml` workflow: build → push ECR → ECS rolling update → health check gate
- All 7 runbooks (RB-01 through RB-07) tested in staging: DB failover, outbox replay, reading loss investigation, token theft response, property data restore, RDS failover procedure, Flyway rollback
- ArchUnit `ModuleBoundaryTest` complete: all cross-module dependency rules asserted for all 9 modules

Done criteria:
- Staging deploy via GitHub Actions completes with rolling update (zero downtime); health checks pass
- All 5 SLOs measurable from CloudWatch dashboards
- Manual restore test executed: restore staging RDS from yesterday's snapshot; validate data; document recovery time
- Pre-launch security checklist verified: HTTPS only, HSTS header, rate limiting on all auth endpoints, no secrets in logs, Argon2id in use, refresh token family IDs in place
- ArchUnit tests pass in CI with all module boundary rules enforced

---

## Section 12: Post-MVP Roadmap

Entries are trigger-based. Nothing in this list is time-boxed — each item ships when the trigger condition is met.

| Priority | Feature | Trigger Condition | Estimated Effort |
|---|---|---|---|
| P1 | Contract close/update endpoint (FR-033) | First user requests contract amendment | 1 sprint |
| P1 | Password change endpoint (authenticated) | Security review requires self-service password change | 0.5 sprint |
| P1 | Pagination on any remaining non-paginated endpoint | Any endpoint returns > 100 rows in production | 0.5 sprint |
| P1 | ADMIN write access (A-10 resolution) | Business requirement confirmed with product owner | 1 sprint |
| P2 | Profitability auto-recalculation on stale snapshot | P95 calculation request latency > 1s; users complain about manual refresh | 2 sprints |
| P2 | RDS Proxy | ECS task count reaches 5; HikariCP `active_connections / max_connections` > 70% sustained | 0.5 sprint |
| P2 | Redis `jti` blacklist for immediate access token revocation | Security audit requires sub-15-minute revocation window | 1 sprint |
| P2 | Multi-currency support within one property (A-11 resolution) | First user with multi-currency property requests it | 2 sprints |
| P2 | Profitability snapshot caching (Redis) | 200+ active users; `GET /profitability` P95 > 1.5s | 3 sprints |
| P3 | PDF/CSV profitability report export | User research confirms demand; 3+ user requests in feedback | 2 sprints |
| P3 | RabbitMQ introduction | Outbox backlog consistently > 100 events; first external consumer needed | 2 sprints |
| P3 | IdentityService microservice extraction | Auth P95 > 200ms sustained, OR security audit requires credential store isolation | 3 sprints |
| P3 | ProfitabilityService extraction | Calculation CPU measurable in CloudWatch affecting API P95; team > 4 developers | 3 sprints |
| P3 | Retroactive meter reading insertion (A-04 resolution) | Significant user demand for data correction; recalculation cascade design completed | 2 sprints |
| P4 | Contract expiry and reading reminder email notifications | 100+ active users; user feedback requests reminders | 1 sprint |
| P4 | Bulk meter reading import (CSV) | Enterprise user with 50+ meters requests it | 2 sprints |
| P4 | GDPR data export and deletion workflow | Before EU public launch | 2 sprints |
| P4 | Mobile app API alignment | 200+ active users; mobile client development starts | Separate track |
| P4 | Equipment depreciation in profitability (A-13 resolution) | User research confirms demand from accountant users | 3 sprints |
| P4 | Timezone-aware reporting | Users in multiple timezones submit feature requests | 1 sprint |

---

## Section 13: All Mermaid Diagrams

### Diagram 1: High-Level AWS Architecture

```mermaid
graph TB
    Client["Browser or Mobile Client"]
    ALB["AWS Application Load Balancer\nHTTPS termination"]
    ECS["ECS Fargate\nSpring Boot 3 App\n2 to 10 tasks\n1 vCPU / 2 GB each"]
    RDS[("AWS RDS PostgreSQL 16\nMulti-AZ\n8 schemas\ndb.r6g.large")]
    Redis[("AWS ElastiCache Redis 7\nCluster with 1 replica\ncache.r6g.large")]
    S3["AWS S3\npms-uploads-prod\nMeter Photos and Contracts"]
    SES["AWS SES\nVerification and Password Reset Email"]
    SM["AWS Secrets Manager\nJWT RSA Keys\nDB Credentials\nRedis Auth Token"]
    SSM["AWS SSM Parameter Store\nFeature Flags\nApp Config"]
    CW["AWS CloudWatch\nLogs, Metrics, Alarms"]
    PD["PagerDuty\nSEV1 and SEV2 Alerts"]

    Client -->|HTTPS| ALB
    ALB -->|HTTP 8080| ECS
    ECS -->|JDBC HikariCP| RDS
    ECS -->|Redis Protocol TLS| Redis
    ECS -->|AWS SDK v2 pre-signed URLs| S3
    Client -->|Pre-signed PUT direct upload| S3
    ECS -->|SMTP or SES API| SES
    ECS <-->|Secrets at startup| SM
    ECS <-->|Feature flags live reload| SSM
    ECS -->|Structured JSON logs| CW
    ECS -->|Micrometer metrics| CW
    CW -->|SNS then Lambda then PagerDuty API| PD
```

### Diagram 2: Modular Monolith Internal Structure

```mermaid
graph TB
    subgraph API["API Layer"]
        direction LR
        AUTH_API["AuthController\n/auth"]
        PROP_API["PropertyController\n/properties"]
        METER_API["MeteringController\n/meter-chains"]
        FC_API["FixedCostController\n/fixed-cost-items"]
        OCC_API["OccupancyController\n/tenants and /occupancies"]
        CON_API["ContractController\n/contracts"]
        PROF_API["ProfitabilityController\n/profitability"]
        FILE_API["FileStorageController\n/files"]
        AUDIT_API["AuditController\n/admin/audit"]
    end

    subgraph Modules["Application Modules"]
        IAM["com.pms.identity\nUserAccount aggregate\nJWT issuance\nArgon2id hashing"]
        PROP["com.pms.property\nProperty aggregate\nEquipment\nOwnership auth"]
        METER["com.pms.metering\nMeterChain aggregate\nUtilityTariff aggregate\nConsumption calc"]
        FC["com.pms.fixedcost\nFixedCostItem aggregate\nPro-ration calc"]
        OCC["com.pms.occupancy\nTenant aggregate\nOccupancy periods"]
        CON["com.pms.contract\nContract aggregate\nIncome calc"]
        PROF["com.pms.profitability\nProfitabilityCalculationService\nDataQuality detection"]
        FILE["com.pms.filestorage\nStoredFile entity\nS3 pre-signed URLs"]
        AUDIT["com.pms.audit\nAuditEntry append-only"]
    end

    subgraph Shared["Shared Infrastructure"]
        OUTBOX["OutboxWorker\n@Scheduled every 1s\nShedLock NOT @Transactional"]
        PROC["OutboxEventProcessor\n@Transactional REQUIRES_NEW\nper event"]
    end

    AUTH_API --> IAM
    PROP_API --> PROP
    METER_API --> METER
    FC_API --> FC
    OCC_API --> OCC
    CON_API --> CON
    PROF_API --> PROF
    FILE_API --> FILE
    AUDIT_API --> AUDIT

    PROP --> IAM
    METER --> PROP
    FC --> PROP
    OCC --> PROP
    OCC --> IAM
    CON --> PROP
    CON --> OCC
    PROF --> METER
    PROF --> FC
    PROF --> CON
    PROF --> PROP
    FILE --> IAM

    OUTBOX --> PROC
    PROC --> AUDIT
    PROC --> PROF

    Modules --> DB[("PostgreSQL 16\n8 schemas")]
    OUTBOX --> REDIS[("Redis 7\nShedLock")]
```

### Diagram 3: Target Microservices Architecture (Future State)

```mermaid
graph TB
    Client["Client"]
    GW["Spring Cloud Gateway\nJWT validation via JWKS\nRouting"]

    subgraph IS["Identity Service - Phase 1"]
        ISApp["Spring Boot\nJWKS endpoint\n/.well-known/jwks.json"]
        IS_DB[("identity schema\nRDS dedicated")]
    end

    subgraph PS["Core Service - Phase 3 and 4"]
        PSApp["Spring Boot\nProperty, Metering\nFixedCost modules"]
        PS_DB[("property metering\nfixedcost schemas\nRDS")]
    end

    subgraph CS["Contract Service - Phase 4"]
        CSApp["Spring Boot\nOccupancy, Contract modules"]
        CS_DB[("occupancy contract\nschemas RDS")]
    end

    subgraph PFS["Profitability Service - Phase 3"]
        PFSApp["Spring Boot\nasync calculation\nSpring Cloud Stream consumer"]
        PFS_DB[("profitability schema\nRDS")]
    end

    subgraph SS["Storage Service - Phase 2"]
        SSApp["Spring Boot\nFileStorage module\nSpring Cloud Stream"]
        SS_DB[("filestorage schema\nRDS")]
    end

    MQ["RabbitMQ\nSpring Cloud Stream\nExchanges per domain"]

    Client --> GW
    GW --> ISApp
    GW --> PSApp
    GW --> CSApp
    GW --> PFSApp
    GW --> SSApp
    ISApp --> IS_DB
    PSApp --> PS_DB
    CSApp --> CS_DB
    PFSApp --> PFS_DB
    SSApp --> SS_DB

    PSApp -->|metering.events\nfixedcost.events| MQ
    CSApp -->|contract.events| MQ
    MQ -->|profitability.inputs| PFSApp
    MQ -->|audit.all| AuditSvc["Audit Service"]
```

### Diagram 4: Meter Reading Event Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant MC as MeteringController
    participant MS as MeteringApplicationService
    participant PG as PostgreSQL
    participant OW as OutboxWorker
    participant OEP as OutboxEventProcessor
    participant PE as processed_events
    participant PROF as ProfitabilityModule

    C->>MC: POST /meter-chains/{id}/readings
    MC->>MS: recordReading(meterChainId, userId, cmd)

    rect rgb(200, 220, 255)
        Note over MS,PG: Single @Transactional REQUIRED
        MS->>PG: SELECT meter_chains FOR UPDATE native query
        MS->>MS: chain.recordReading validate monotonicity
        MS->>PG: INSERT metering.meter_readings
        MS->>PG: INSERT shared.outbox_events status=PENDING via BEFORE_COMMIT listener
    end

    MS-->>MC: ReadingId
    MC-->>C: 201 Created

    loop Every 1 second
        OW->>PG: findDispatchableIds SKIP LOCKED batch 100 IDs only
        OW->>OEP: processOne(entryId)

        rect rgb(220, 255, 200)
            Note over OEP,PE: @Transactional REQUIRES_NEW per event
            OEP->>PG: findByIdForUpdate FOR UPDATE on this event row
            OEP->>PE: INSERT processed_events ON CONFLICT DO NOTHING
            Note over OEP: 0 rows inserted means already processed skip
            OEP->>PROF: markSnapshotStale(propertyId)
            OEP->>PG: UPDATE outbox_events SET status=SENT
        end
    end
```

### Diagram 5: JWT Authentication and Theft Detection Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant AC as AuthController
    participant IS as IdentityApplicationService
    participant PG as PostgreSQL
    participant JF as JwtAuthenticationFilter
    participant SC as SecurityContext

    Note over C,PG: Registration and Email Verification
    C->>AC: POST /auth/register email password
    AC->>IS: register(email, password)
    IS->>PG: INSERT user_accounts Argon2id hash status=PENDING
    IS->>PG: INSERT email_verification_tokens SHA-256 hash
    IS->>PG: INSERT outbox_events USER_REGISTERED via BEFORE_COMMIT
    AC-->>C: 201 Created no token yet

    C->>AC: POST /auth/verify-email token
    IS->>PG: UPDATE user_accounts SET status=ACTIVE
    AC-->>C: 200 OK

    Note over C,PG: Login
    C->>AC: POST /auth/login email password
    IS->>PG: SELECT user Argon2id verify
    IS->>PG: INSERT refresh_tokens SHA-256 hash family_id=new UUID
    AC-->>C: 200 accessToken RS256 15min plus refreshToken opaque 7d

    Note over C,JF: Authenticated Request
    C->>JF: GET /properties Bearer accessToken
    JF->>JF: verify alg=RS256 iss=pms-api aud=pms-client exp sub UUID
    JF->>SC: Set UsernamePasswordAuthenticationToken
    Note over SC: Request proceeds to controller

    Note over C,PG: Token Refresh with Theft Detection
    C->>AC: POST /auth/refresh refreshToken
    IS->>PG: SELECT FOR UPDATE by SHA-256 hash

    alt Token already used or revoked THEFT DETECTED
        IS->>PG: UPDATE all family tokens SET revoked_at=NOW
        IS->>PG: INSERT audit_log TOKEN_THEFT_DETECTED
        AC-->>C: 401 SESSION_INVALIDATED
    else Token valid
        IS->>PG: UPDATE old token SET revoked_at=NOW used_at=NOW
        IS->>PG: INSERT new refresh_token same family_id
        AC-->>C: 200 new accessToken new refreshToken
    end
```

### Diagram 6: Profitability Calculation Flow

```mermaid
flowchart TD
    START([GET /profitability?from=and to=]) --> AUTH{Ownership\nverified?}
    AUTH -->|No| E404[404 Not Found]
    AUTH -->|Yes| LOAD["Load all MeterChains for property\nSingle readOnly transaction"]

    LOAD --> FOREACH[For each MeterChain]
    FOREACH --> READINGS{Readings exist\nin or adjacent to period?}

    READINGS -->|No readings at all| GAP["Mark segment GAP\nDataQuality = INCOMPLETE"]
    READINGS -->|Readings exist| INTERP{Exact reading\nat period boundary?}

    INTERP -->|Yes| EXACT["Use exact values\nDataQuality = COMPLETE\nInterpolationMethod = EXACT"]
    INTERP -->|No| LINEAR["Linear interpolation\nBigDecimal scale=10 for fraction\nDataQuality = INTERPOLATED"]

    GAP & EXACT & LINEAR --> REPLACE{Meter replacement\nin period?}

    REPLACE -->|Yes| CHAIN["Split at replacement_date\nold meter segment plus new meter segment\nSum chain consumption"]
    REPLACE -->|No| SINGLE["Single meter consumption\nclosing minus opening reading value"]

    CHAIN & SINGLE --> TARIFF["Load UtilityTariffs for period"]
    TARIFF --> TCHECK{Tariff change\nor gap in period?}

    TCHECK -->|No change| SIMPLE["cost = units times pricePerUnit\nMoney.multiplyPrecise returns PreciseAmount"]
    TCHECK -->|Tariff change| SPLIT["Intersect tariff periods with reporting period\nCost per segment summed"]
    TCHECK -->|Gap in tariffs| WARN["Add TariffGapWarning\ncost = zero for gap\nDataQuality = TARIFF_GAP_DETECTED"]

    SIMPLE & SPLIT & WARN --> UTIL_TOTAL["Sum utility costs all MeterChains\nPreciseAmount accumulation\ntoStorageMoney at output boundary"]

    UTIL_TOTAL --> FIXED["Load FixedCostPeriods\nPro-rate by actual calendar days per month\nSum all items"]
    FIXED --> INCOME["Load active Contracts\nPro-rate by actual calendar days per month\nSum all contracts"]

    INCOME --> CURRENCY{Currency\nmismatch?}
    CURRENCY -->|Yes| CERR["422 CurrencyMismatchException"]
    CURRENCY -->|No| PROFIT["grossProfit = contractIncome minus utilityCost minus fixedCost"]

    PROFIT --> MARGIN["marginPercentage = profit divided by income times 100\nscale 4 HALF_UP\nnull if income = 0"]
    MARGIN --> QUALITY["Final DataQuality = worst quality across all segments\nCOMPLETE > INTERPOLATED > INCOMPLETE > TARIFF_GAP_DETECTED"]
    QUALITY --> SNAPSHOT["Persist ProfitabilitySnapshot\ncalculation_inputs JSONB with all source IDs\nis_stale = false"]
    SNAPSHOT --> RESPONSE([Return ProfitabilityResult with DataQuality and warnings])
```

### Diagram 7: Complete Entity Relationship Diagram

```mermaid
erDiagram
    user_accounts {
        uuid id PK
        varchar email UK
        text password_hash
        varchar role
        varchar status
        bigint version
        timestamptz created_at
        timestamptz deleted_at
    }
    refresh_tokens {
        uuid id PK
        uuid user_id
        text token_hash UK
        uuid family_id
        timestamptz expires_at
        timestamptz revoked_at
        timestamptz used_at
        timestamptz created_at
    }
    email_verification_tokens {
        uuid id PK
        uuid user_id
        text token_hash UK
        timestamptz expires_at
        timestamptz used_at
    }
    password_reset_tokens {
        uuid id PK
        uuid user_id
        text token_hash UK
        timestamptz expires_at
        timestamptz used_at
    }
    properties {
        uuid id PK
        uuid owner_user_id
        varchar name
        varchar street
        varchar city
        varchar postal_code
        char country
        text description
        varchar status
        bigint version
        timestamptz created_at
        timestamptz deleted_at
    }
    equipment {
        uuid id PK
        uuid property_id FK
        varchar name
        varchar category
        varchar serial_number
        date purchase_date
        numeric purchase_price
        char currency_code
        text notes
        timestamptz created_at
        timestamptz deleted_at
    }
    meter_chains {
        uuid id PK
        uuid property_id
        varchar utility_type
        varchar unit_of_measure
        bigint version
        timestamptz created_at
        timestamptz deleted_at
    }
    meters {
        uuid id PK
        uuid meter_chain_id FK
        varchar serial_number
        varchar status
        date installation_date
        date retired_at
        timestamptz created_at
    }
    meter_replacements {
        uuid id PK
        uuid meter_chain_id FK
        uuid old_meter_id FK
        uuid new_meter_id FK
        date replacement_date
        numeric final_reading_old
        numeric initial_reading_new
        timestamptz created_at
    }
    meter_readings {
        uuid id PK
        uuid meter_id FK
        uuid meter_chain_id
        date reading_date
        numeric reading_value
        boolean is_superseded
        uuid correction_of
        uuid photo_file_id
        uuid recorded_by_user_id
        timestamptz created_at
    }
    utility_tariffs {
        uuid id PK
        uuid property_id
        varchar utility_type
        numeric price_per_unit
        char currency_code
        varchar unit_of_measure
        date valid_from
        date valid_to
        bigint version
        timestamptz created_at
    }
    fixed_cost_items {
        uuid id PK
        uuid property_id
        varchar name
        varchar category
        bigint version
        timestamptz created_at
        timestamptz deleted_at
    }
    fixed_cost_periods {
        uuid id PK
        uuid item_id FK
        numeric amount_per_month
        char currency_code
        date valid_from
        date valid_to
        timestamptz created_at
    }
    tenants {
        uuid id PK
        uuid owner_user_id
        varchar first_name
        varchar last_name
        varchar email
        varchar phone
        varchar status
        bigint version
        timestamptz created_at
    }
    tenant_occupancy_periods {
        uuid id PK
        uuid tenant_id FK
        uuid property_id
        date start_date
        date end_date
        timestamptz created_at
    }
    contracts {
        uuid id PK
        uuid property_id
        numeric monthly_income_amount
        char currency_code
        date start_date
        date end_date
        bigint version
        timestamptz created_at
    }
    contract_tenants {
        uuid id PK
        uuid contract_id FK
        uuid tenant_id
        timestamptz created_at
    }
    contract_documents {
        uuid id PK
        uuid contract_id FK
        uuid file_id
        timestamptz created_at
    }
    stored_files {
        uuid id PK
        uuid owner_user_id
        varchar storage_key
        varchar mime_type
        bigint size_bytes
        varchar purpose
        varchar status
        timestamptz confirmed_at
        timestamptz created_at
    }
    profitability_snapshots {
        uuid id PK
        uuid property_id
        date period_start
        date period_end
        numeric total_contract_income
        char income_currency
        numeric total_utility_cost
        numeric total_fixed_cost
        numeric gross_profit
        numeric margin_percentage
        varchar data_quality
        boolean is_stale
        boolean has_warnings
        jsonb calculation_inputs
        int calculation_duration_ms
        uuid calculated_by_user_id
        timestamptz calculated_at
    }
    outbox_events {
        uuid id PK
        varchar event_type
        int event_version
        varchar aggregate_type
        uuid aggregate_id
        varchar status
        int retry_count
        timestamptz next_retry_at
        jsonb payload
        jsonb trace_context
        timestamptz created_at
        timestamptz processed_at
        timestamptz failed_at
        text last_error
    }
    processed_events {
        uuid event_id PK
        varchar event_type
        varchar consumer
        timestamptz processed_at
    }
    audit_log {
        uuid id PK
        varchar entity_type
        uuid entity_id
        varchar mutation_type
        uuid actor_user_id
        varchar ip_address
        timestamptz occurred_at
        jsonb before_value
        jsonb after_value
    }

    user_accounts ||--o{ refresh_tokens : "has"
    user_accounts ||--o{ email_verification_tokens : "has"
    user_accounts ||--o{ password_reset_tokens : "has"
    properties ||--o{ equipment : "has"
    meter_chains ||--o{ meters : "contains"
    meter_chains ||--o{ meter_replacements : "records"
    meters ||--o{ meter_readings : "has"
    meters ||--o{ meter_replacements : "old meter in"
    fixed_cost_items ||--o{ fixed_cost_periods : "has"
    tenants ||--o{ tenant_occupancy_periods : "has"
    contracts ||--o{ contract_tenants : "has"
    contracts ||--o{ contract_documents : "has"
```

---

*End of PMS Final Architecture — Definitive Specification v1.0*

*This document supersedes all previous phase documents (Phase 1 through Phase 10) where any conflict exists. All Code Reviewer findings from Phase 10 are incorporated. All open questions from Phase 1 are resolved. The module list in Section 3 is the authoritative list for all implementation work.*
