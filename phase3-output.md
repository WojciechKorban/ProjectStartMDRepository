# PMS Phase 3 — Backend Architecture Output

**Document version:** 2.0
**Based on:** Phase 1 (Problem Analyst) and Phase 2 (DDD) outputs
**Date:** 2026-03-14
**Author role:** Backend Architect
**Runtime:** Java 21 + Spring Boot 3.3+

This document is the complete technical specification for implementing the Property Management
System V1 backend. It translates the domain model from Phase 2 into concrete technology choices,
project structure, API contracts, and implementation rules. Developers must not deviate from the
conventions and patterns specified here without a documented architectural decision record (ADR).

---

## Table of Contents

1. [Technology Stack Decision](#1-technology-stack-decision)
2. [Project Structure](#2-project-structure)
3. [Module Definitions (9 bounded contexts)](#3-module-definitions)
4. [Full REST API Endpoint Catalogue](#4-full-rest-api-endpoint-catalogue)
5. [File Storage Strategy](#5-file-storage-strategy)
6. [Transaction Boundaries](#6-transaction-boundaries)
7. [Cross-Module Async Communication](#7-cross-module-async-communication)
8. [Authentication and Authorization](#8-authentication-and-authorization)
9. [Migration Path to Microservices](#9-migration-path-to-microservices)
10. [Error Handling and API Response Conventions](#10-error-handling-and-api-response-conventions)
11. [Build Configuration — pom.xml Dependencies](#11-build-configuration)
12. [Observability](#12-observability)

---

## 1. Technology Stack Decision

### Language: Java 21

Java 21 is the current LTS release and provides three features that directly benefit this domain model:

**Records (JEP 395).** Value objects in the domain model are immutable data carriers. Java records enforce this at the language level with zero boilerplate. Every DTO, every value object that crosses a module boundary, and every domain event becomes a record. There is no accidental mutability.

```java
public record MonetaryAmount(BigDecimal value, Currency currency) {
    public MonetaryAmount {
        Objects.requireNonNull(value);
        Objects.requireNonNull(currency);
        if (value.scale() > 2) throw new IllegalArgumentException("Max 2dp for storage");
    }
}
```

**Sealed classes (JEP 409).** Domain exceptions and domain events form closed hierarchies. Sealed classes make the compiler enforce exhaustive handling. When a new event type is added, every switch expression that handles events fails to compile until the new case is handled.

```java
public sealed interface DomainEvent permits
    UserRegistered, PropertyCreated, MeterReadingRecorded,
    TariffCreated, ContractCreated, FixedCostPeriodStarted { }
```

**Virtual threads / Project Loom (JEP 444).** This application is I/O-bound: PostgreSQL queries, S3 API calls, email dispatch. Virtual threads allow the Tomcat thread pool to scale to tens of thousands of concurrent requests without the complexity of reactive programming. Spring Boot 3.2+ enables virtual threads with a single property: `spring.threads.virtual.enabled=true`. No WebFlux, no coroutines, no callback hell — plain blocking JDBC and HTTP clients run on virtual threads transparently.

**Rejected alternatives:**
- Kotlin: syntactically cleaner but adds a compiler toolchain and a language boundary. Java 21 records and sealed classes close the expressiveness gap for this domain.
- GraalVM native image: reduces startup time but breaks Hibernate reflection at compile time and complicates Testcontainers. Not worth the friction at V1.

### Framework: Spring Boot 3.3+

Spring Boot 3 requires Java 17 minimum, fully supports Java 21, and the ecosystem maturity is unmatched for production CRUD + domain logic applications.

**Starter justifications:**

`spring-boot-starter-web` — Spring MVC with embedded Tomcat. Jackson for JSON serialisation. Synchronous request/response model is appropriate for this application. WebFlux (reactive) is rejected because the domain logic is sequential (read meter → compute consumption → compute cost) and reactive streams add complexity without throughput benefit when virtual threads are in use.

`spring-boot-starter-security` — Spring Security 6 with the new lambda-style `SecurityFilterChain` API. Provides filter chain, method-level `@PreAuthorize`, and the `PasswordEncoder` abstraction. The old `WebSecurityConfigurerAdapter` was removed in Spring Security 6; the new API is cleaner.

`spring-boot-starter-data-jpa` — Hibernate 6 as the ORM. Important caveat: JPA is used for persistence mapping only, not as the domain model. Domain aggregates are plain Java classes. Repositories are Spring Data JPA interfaces but their return types are domain objects, not JPA entities directly exposed to callers. The mapping between JPA entities and domain aggregates is done in the infrastructure layer of each module. This is the Ports and Adapters pattern applied to persistence.

`spring-boot-starter-validation` — Jakarta Validation 3 (Bean Validation). Applied on incoming request DTOs (records annotated with `@NotNull`, `@Size`, etc.) at the controller layer. Domain invariants are enforced in the domain layer, not here. Validation annotations on requests are a first-pass guard; they do not replace domain logic.

`spring-boot-starter-actuator` — Health endpoint (`/actuator/health`) for load balancer probes. Metrics endpoint for Prometheus scraping. `/actuator/info` for build version. No additional actuator endpoints exposed in production without explicit security configuration.

`spring-boot-starter-mail` — JavaMailSender for transactional email (verification, password reset). In V1 this is sufficient. In V2 this becomes a dedicated notification service. Configured with SMTP credentials via environment variables.

**Rejected frameworks:**
- Quarkus: excellent framework but smaller ecosystem, fewer senior developers available, and Spring's module system (Spring Modulith) directly supports the modular monolith pattern needed here.
- Micronaut: compile-time DI is attractive but Hibernate support is less mature than Spring's, and the team must learn both a new framework and DDD patterns simultaneously.
- Plain JDBC (JOOQ/jdbi): removes ORM complexity but requires handwritten SQL for every query. Acceptable at scale; premature optimisation at V1. Switch to JOOQ in V2 if Hibernate becomes a bottleneck.

### Database: PostgreSQL 16

Strong ACID transactions, excellent `NUMERIC` type for monetary values, `JSONB` for audit payloads, row-level locking (`SELECT FOR UPDATE`) for meter chain operations, and UUID primary key support. Schema-per-module isolation is a first-class PostgreSQL feature.

**Flyway** for migrations. Each module owns its migration scripts in `src/main/resources/db/migration/{module}/`. Flyway is configured with a baseline and module-specific schemas. No Liquibase — Flyway is simpler for SQL-first teams.

### JWT: nimbus-jose-jwt 9.x

Spring Security's built-in OAuth2 resource server uses nimbus internally but the abstraction forces a particular token format and discovery document pattern that is overkill for a custom JWT implementation. Using nimbus-jose-jwt directly gives full control over claims, key loading, and token structure without the OAuth2 server scaffolding. RS256 (asymmetric) is mandatory: the private key signs tokens (held only by the auth service), and the public key verifies them (can be distributed to other services in V2 without exposing the private key).

### Password hashing: Argon2

`Argon2PasswordEncoder` from Spring Security. Argon2id is the winner of the Password Hashing Competition and is resistant to GPU and side-channel attacks. bcrypt is acceptable but Argon2 is the current standard. Memory cost, time cost, and parallelism configured via constructor parameters.

### Object Storage: AWS SDK v2

`software.amazon.awssdk:s3` (v2, not the legacy v1 SDK). The v2 SDK uses the S3Presigner API which generates pre-signed PUT and GET URLs without requiring the application to handle binary file data. MinIO in development exposes the same S3 API on `http://localhost:9000` — the same SDK code runs in both environments, controlled by `application-dev.yml` endpoint override.

### Testing

- **JUnit 5** — standard
- **Mockito 5** — mock boundary interfaces in unit tests
- **Testcontainers** — PostgreSQL 16 + MinIO containers for integration tests; `@SpringBootTest` slices for web layer tests
- **MockMvc** — controller layer tests without full Spring context
- **ArchUnit** — module boundary enforcement: `noClass().that().resideInPackage("..metering..").should().dependOnClassesThat().resideInPackage("..profitability..")`. This is the enforcement mechanism for cross-module dependency rules.
- **RestAssured** — end-to-end API contract tests against Testcontainers

### Build: Maven

Chosen over Gradle. Justification: Maven's `pom.xml` is verbose but deterministic and universally understood. Gradle's Kotlin DSL is more expressive but introduces a second JVM language and a more complex build cache. For a team focused on shipping V1, Maven's predictability outweighs Gradle's flexibility. Spring Initializr generates Maven projects by default; no translation step needed.

---

## 2. Project Structure

### Top-level layout

```
pms-backend/
├── pom.xml
├── src/
│   ├── main/
│   │   ├── java/
│   │   │   └── com/pms/
│   │   │       ├── PmsApplication.java
│   │   │       ├── shared/
│   │   │       ├── identity/
│   │   │       ├── property/
│   │   │       ├── metering/
│   │   │       ├── fixedcost/
│   │   │       ├── occupancy/
│   │   │       ├── contract/
│   │   │       ├── profitability/
│   │   │       ├── filestorage/
│   │   │       └── audit/
│   │   └── resources/
│   │       ├── application.yml
│   │       ├── application-dev.yml
│   │       ├── application-prod.yml
│   │       └── db/
│   │           └── migration/
│   │               ├── identity/
│   │               ├── property/
│   │               ├── metering/
│   │               ├── fixedcost/
│   │               ├── occupancy/
│   │               ├── contract/
│   │               ├── filestorage/
│   │               └── audit/
│   └── test/
│       └── java/
│           └── com/pms/
│               ├── shared/
│               ├── identity/
│               ├── architecture/
│               │   └── ModuleBoundaryTest.java
│               └── ...
```

### Per-module structure (example: metering)

```
com/pms/metering/
├── domain/
│   ├── model/
│   │   ├── MeterChain.java           (aggregate root — package-private constructor)
│   │   ├── Meter.java                (entity — package-private)
│   │   ├── MeterReading.java         (entity — package-private)
│   │   ├── MeterReplacement.java     (entity — package-private)
│   │   └── UtilityTariff.java        (aggregate root — package-private constructor)
│   ├── valueobject/
│   │   ├── UtilityType.java          (enum — public, referenced externally)
│   │   ├── ReadingValue.java         (record — package-private)
│   │   └── TariffPeriod.java         (record — package-private)
│   ├── service/
│   │   ├── ConsumptionCalculationService.java   (package-private)
│   │   ├── UtilityCostCalculationService.java   (package-private)
│   │   ├── TariffPeriodClosureService.java       (package-private)
│   │   └── MeterReplacementService.java          (package-private)
│   └── event/
│       ├── MeterInstalled.java       (record implements DomainEvent — package-private)
│       ├── MeterReadingRecorded.java (record implements DomainEvent — public, consumed by AuditContext)
│       ├── MeterReplaced.java        (record implements DomainEvent — public)
│       └── TariffCreated.java        (record implements DomainEvent — public)
├── application/
│   ├── MeteringService.java          (public @Service — the module's primary use-case facade)
│   ├── TariffService.java            (public @Service)
│   └── port/
│       └── out/
│           ├── MeterChainRepository.java  (interface — package-private, implemented in infra)
│           └── TariffRepository.java      (interface — package-private)
├── infrastructure/
│   ├── persistence/
│   │   ├── JpaMeterChainRepository.java   (package-private Spring Data JPA interface)
│   │   ├── MeterChainJpaEntity.java        (package-private @Entity)
│   │   ├── MeterChainMapper.java           (package-private, domain ↔ JPA entity)
│   │   └── ...
│   └── event/
│       └── OutboxEventPublisher.java      (package-private)
└── api/
    ├── MeteringController.java        (public @RestController)
    ├── TariffController.java          (public @RestController)
    └── dto/
        ├── CreateMeterReadingRequest.java  (public record)
        ├── MeterReadingResponse.java       (public record)
        └── ...
```

### Module boundary enforcement

Three complementary mechanisms enforce that modules do not reach into each other's internals:

**1. Package-private visibility.** Domain model classes (aggregates, entities, value objects, repositories) are package-private by default. Only the application service facade and public DTOs/events are `public`. A class in `com.pms.property` cannot instantiate `com.pms.metering.domain.model.Meter` because its constructor is package-private. This is enforced by the Java compiler with zero tooling.

**2. ArchUnit tests.** `ModuleBoundaryTest.java` in the test module uses ArchUnit to assert that:
- No class in any module imports a class from another module's `domain` or `infrastructure` packages.
- The only allowed cross-module imports are from the other module's `application` package (the public facade) and `api/dto` package (public DTOs).
- No module except `audit` imports from `audit`.

```java
@AnalyzeClasses(packages = "com.pms")
class ModuleBoundaryTest {

    @ArchTest
    static final ArchRule meteringDoesNotDependOnProfitability =
        noClasses()
            .that().resideInPackage("..metering..")
            .should().dependOnClassesThat()
            .resideInPackage("..profitability..");

    @ArchTest
    static final ArchRule noCrossModuleDomainAccess =
        noClasses()
            .that().resideInAPackage("..domain..")
            .should().dependOnClassesThat()
            .resideInAPackage("..domain..")
            .andShould().not().resideInTheSamePackage("..domain..");
}
```

**3. Spring Modulith (optional in V1).** If `spring-modulith-core` is added as a dependency, `@ApplicationModule` annotations on each module's package-info.java file make Spring Modulith verify boundaries at test time and generate architecture documentation. This is optional in V1 but recommended as a living documentation tool.

---

## 3. Module Definitions

### 3.1 Shared Module (`com.pms.shared`)

The shared module contains base classes and utilities used by all modules. It has no business logic and no database schema.

**Public classes:**

```java
// Base class for all aggregate roots
public abstract class AggregateRoot {
    protected final List<DomainEvent> domainEvents = new ArrayList<>();
    public List<DomainEvent> pullDomainEvents() {
        var events = List.copyOf(domainEvents);
        domainEvents.clear();
        return events;
    }
}

// Marker interface for all domain events
public sealed interface DomainEvent permits
    UserRegistered, UserVerified, PasswordChanged,
    PropertyCreated, PropertySoftDeleted,
    MeterInstalled, MeterReadingRecorded, MeterReplaced, TariffCreated,
    FixedCostPeriodStarted, FixedCostPeriodClosed,
    TenantOccupancyStarted, TenantOccupancyEnded,
    ContractCreated, ContractClosed,
    FileUploaded, FileOrphaned { }

// Base exception for all domain rule violations
public abstract class DomainException extends RuntimeException {
    private final String errorCode;
    public DomainException(String errorCode, String message) { ... }
    public String getErrorCode() { return errorCode; }
}

// Monetary amount value object
public record MonetaryAmount(BigDecimal value, String currencyCode) {
    public MonetaryAmount {
        Objects.requireNonNull(value);
        Objects.requireNonNull(currencyCode);
        value = value.setScale(2, RoundingMode.HALF_UP);
    }
    public MonetaryAmount add(MonetaryAmount other) {
        if (!this.currencyCode.equals(other.currencyCode))
            throw new DomainException("CURRENCY_MISMATCH", "Cannot add different currencies");
        return new MonetaryAmount(this.value.add(other.value), this.currencyCode);
    }
}

// For calculations that need 6dp precision
public record PreciseAmount(BigDecimal value, String currencyCode) {
    public PreciseAmount {
        value = value.setScale(6, RoundingMode.HALF_UP);
    }
    public MonetaryAmount toStorageAmount() {
        return new MonetaryAmount(value.setScale(2, RoundingMode.HALF_UP), currencyCode);
    }
}
```

**Outbox entity (shared schema):**

```java
@Entity
@Table(name = "outbox_entries", schema = "shared")
public class OutboxEntry {
    @Id
    private UUID id;
    private String eventType;
    private String payload;        // JSON
    private String aggregateType;
    private UUID aggregateId;
    private Instant createdAt;
    private Instant processedAt;   // null = pending
    private int retryCount;
}
```

**Database schema — shared:**

```sql
CREATE SCHEMA IF NOT EXISTS shared;

CREATE TABLE shared.outbox_entries (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type      VARCHAR(100)  NOT NULL,
    aggregate_type  VARCHAR(100)  NOT NULL,
    aggregate_id    UUID          NOT NULL,
    payload         JSONB         NOT NULL,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT now(),
    processed_at    TIMESTAMPTZ,
    retry_count     INTEGER       NOT NULL DEFAULT 0,
    last_error      TEXT
);

CREATE INDEX idx_outbox_pending ON shared.outbox_entries (created_at)
    WHERE processed_at IS NULL;
```

---

### 3.2 IdentityModule (`com.pms.identity`)

**Public interface (what other modules may call):**

```java
// Other modules call this to resolve user identity from a UUID they received in a JWT claim
public interface IdentityQueryService {
    Optional<UserSummary> findById(UUID userId);
    boolean existsById(UUID userId);
}

// Public DTOs
public record UserSummary(UUID id, String email, UserRole role, AccountStatus status) {}
public enum UserRole { GUEST, USER, ADMIN }
public enum AccountStatus { PENDING_VERIFICATION, ACTIVE, SUSPENDED }
```

**Application services (public beans, internal logic):**

```java
@Service
public class AuthService {
    @Transactional
    public AuthTokens register(RegisterRequest request) { ... }

    @Transactional
    public AuthTokens login(LoginRequest request) { ... }

    @Transactional
    public AuthTokens refresh(String refreshToken) { ... }

    @Transactional
    public void logout(String refreshToken) { ... }

    @Transactional
    public void verifyEmail(String token) { ... }

    @Transactional
    public void requestPasswordReset(String email) { ... }

    @Transactional
    public void resetPassword(String token, String newPassword) { ... }
}
```

**Key domain rules enforced:**
- Password minimum 8 characters, hashed with Argon2id before storage.
- Email uniqueness enforced at DB level (`UNIQUE` constraint) and caught as `DuplicateEmailException`.
- Refresh tokens stored as Argon2 hash in DB. The plaintext token is returned once to the client and never stored.
- `SELECT FOR UPDATE` on UserAccount during login to prevent concurrent session creation race.
- Access token: 15-minute expiry, RS256 signed, contains `sub` (userId UUID), `role`, `email`.
- Refresh token: 7-day expiry, opaque random UUID, stored as hash.

**Database schema — identity:**

```sql
CREATE SCHEMA IF NOT EXISTS identity;

CREATE TABLE identity.user_accounts (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email               VARCHAR(254) NOT NULL,
    password_hash       VARCHAR(255) NOT NULL,
    role                VARCHAR(20)  NOT NULL DEFAULT 'USER',
    status              VARCHAR(30)  NOT NULL DEFAULT 'PENDING_VERIFICATION',
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ  NOT NULL DEFAULT now(),
    deleted_at          TIMESTAMPTZ,
    CONSTRAINT uq_user_email UNIQUE (email)
);

CREATE TABLE identity.refresh_tokens (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID        NOT NULL,  -- no FK to user_accounts (cross-schema)
    token_hash      VARCHAR(255) NOT NULL,
    expires_at      TIMESTAMPTZ NOT NULL,
    revoked_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_refresh_token_hash UNIQUE (token_hash)
);

CREATE TABLE identity.email_verification_tokens (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID         NOT NULL,
    token_hash  VARCHAR(255) NOT NULL,
    expires_at  TIMESTAMPTZ  NOT NULL,
    used_at     TIMESTAMPTZ,
    CONSTRAINT uq_email_token UNIQUE (token_hash)
);

CREATE TABLE identity.password_reset_tokens (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID         NOT NULL,
    token_hash  VARCHAR(255) NOT NULL,
    expires_at  TIMESTAMPTZ  NOT NULL,
    used_at     TIMESTAMPTZ,
    CONSTRAINT uq_reset_token UNIQUE (token_hash)
);

CREATE INDEX idx_refresh_tokens_user ON identity.refresh_tokens (user_id)
    WHERE revoked_at IS NULL;
```

---

### 3.3 PropertyModule (`com.pms.property`)

**Public interface:**

```java
public interface PropertyQueryService {
    Optional<PropertySummary> findById(UUID propertyId);
    boolean existsAndOwnedBy(UUID propertyId, UUID ownerUserId);
}

public record PropertySummary(UUID id, UUID ownerUserId, String name, String address, PropertyStatus status) {}
public enum PropertyStatus { ACTIVE, SOFT_DELETED }
```

**Application service:**

```java
@Service
public class PropertyService {
    @Transactional
    public PropertyResponse createProperty(UUID ownerUserId, CreatePropertyRequest request) { ... }

    @Transactional(readOnly = true)
    public Page<PropertyResponse> listProperties(UUID ownerUserId, Pageable pageable) { ... }

    @Transactional(readOnly = true)
    public PropertyResponse getProperty(UUID propertyId, UUID requestingUserId) { ... }

    @Transactional
    public PropertyResponse updateProperty(UUID propertyId, UUID requestingUserId, UpdatePropertyRequest req) { ... }

    @Transactional
    public void softDeleteProperty(UUID propertyId, UUID requestingUserId) { ... }

    // Equipment
    @Transactional
    public EquipmentResponse addEquipment(UUID propertyId, UUID requestingUserId, CreateEquipmentRequest req) { ... }

    @Transactional
    public void removeEquipment(UUID propertyId, UUID equipmentId, UUID requestingUserId) { ... }

    @Transactional(readOnly = true)
    public List<EquipmentResponse> listEquipment(UUID propertyId, UUID requestingUserId) { ... }
}
```

**Key domain rules:**
- A USER can only see their own properties. `PropertyAuthorizationService.verifyAccess()` throws `ResourceNotFoundException` (404) for foreign resources — never 403.
- Soft-delete publishes `PropertySoftDeleted` event. MeteringModule listens and may block or cascade (TBD: A-09).
- Address is a value object with street, city, postalCode, country stored in flat columns (no normalisation at V1).

**Database schema — property:**

```sql
CREATE SCHEMA IF NOT EXISTS property;

CREATE TABLE property.properties (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id   UUID            NOT NULL,  -- references identity.user_accounts logically
    name            VARCHAR(200)    NOT NULL,
    street          VARCHAR(200),
    city            VARCHAR(100),
    postal_code     VARCHAR(20),
    country         VARCHAR(2),                -- ISO 3166-1 alpha-2
    status          VARCHAR(20)     NOT NULL DEFAULT 'ACTIVE',
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    deleted_at      TIMESTAMPTZ
);

CREATE TABLE property.equipment (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    property_id     UUID            NOT NULL,  -- logical FK, no constraint
    name            VARCHAR(200)    NOT NULL,
    description     TEXT,
    installed_at    DATE,
    removed_at      DATE,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now()
);

CREATE INDEX idx_properties_owner ON property.properties (owner_user_id)
    WHERE deleted_at IS NULL;

CREATE INDEX idx_equipment_property ON property.equipment (property_id)
    WHERE removed_at IS NULL;
```

---

### 3.4 MeteringModule (`com.pms.metering`)

This is the most complex module. It contains the MeterChain aggregate, the UtilityTariff aggregate, and the consumption/cost calculation domain services.

**Public interface:**

```java
public interface MeteringQueryService {
    ConsumptionResult getConsumptionForPeriod(UUID propertyId, UtilityType type, LocalDate from, LocalDate to);
    UtilityCostResult getUtilityCostForPeriod(UUID propertyId, UtilityType type, LocalDate from, LocalDate to);
    List<ActiveMeterSummary> getActiveMeters(UUID propertyId);
}

public record ConsumptionResult(
    UUID propertyId,
    UtilityType utilityType,
    LocalDate from,
    LocalDate to,
    BigDecimal totalConsumption,
    String unit
) {}

public record UtilityCostResult(
    UUID propertyId,
    UtilityType utilityType,
    LocalDate from,
    LocalDate to,
    MonetaryAmount totalCost,
    List<TariffSegmentCost> segments  // breakdown per tariff period
) {}

public record ActiveMeterSummary(UUID meterId, UUID meterChainId, UtilityType utilityType, String serialNumber) {}

public enum UtilityType { ELECTRICITY, GAS, WATER, HEATING }
```

**Application services:**

```java
@Service
public class MeteringService {
    // MeterChain management
    @Transactional
    public MeterChainResponse createMeterChain(UUID propertyId, UUID requestingUserId, CreateMeterChainRequest req) { ... }

    @Transactional(readOnly = true)
    public List<MeterChainResponse> listMeterChains(UUID propertyId, UUID requestingUserId) { ... }

    // Meter readings
    @Transactional
    public MeterReadingResponse recordReading(UUID meterChainId, UUID requestingUserId, CreateMeterReadingRequest req) { ... }

    @Transactional(readOnly = true)
    public List<MeterReadingResponse> getReadings(UUID meterChainId, UUID requestingUserId, LocalDate from, LocalDate to) { ... }

    // Meter replacement — complex transaction
    @Transactional
    public MeterReplacementResponse replaceMeter(UUID meterChainId, UUID requestingUserId, ReplaceMeterRequest req) { ... }
}

@Service
public class TariffService {
    @Transactional
    public TariffResponse createTariff(UUID propertyId, UUID requestingUserId, CreateTariffRequest req) { ... }

    @Transactional(readOnly = true)
    public List<TariffResponse> listTariffs(UUID propertyId, UUID requestingUserId, UtilityType type) { ... }
}
```

**Key domain rules:**
- MeterChain invariant: exactly zero or one Active Meter at any time. Enforced in the `MeterChain` aggregate with a domain exception on violation.
- Reading values monotonically non-decreasing within one Meter lifecycle. `MeterChain.recordReading()` validates this.
- `replaceMeter()` acquires `SELECT FOR UPDATE` on the MeterChain row to prevent concurrent replacements.
- Consumption calculation: linear interpolation between readings. If a tariff boundary falls between two readings, the consumption is split proportionally by calendar days.
- Tariff non-overlap: `TariffPeriodClosureService` closes the predecessor tariff (sets `valid_to = newTariff.validFrom - 1 day`) atomically with creating the new tariff.

**Database schema — metering:**

```sql
CREATE SCHEMA IF NOT EXISTS metering;

CREATE TABLE metering.meter_chains (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    property_id     UUID            NOT NULL,
    utility_type    VARCHAR(20)     NOT NULL,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    deleted_at      TIMESTAMPTZ
);

CREATE TABLE metering.meters (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meter_chain_id  UUID            NOT NULL,
    serial_number   VARCHAR(100)    NOT NULL,
    status          VARCHAR(20)     NOT NULL DEFAULT 'ACTIVE',  -- ACTIVE | RETIRED
    installed_at    DATE            NOT NULL,
    retired_at      DATE,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now()
);

CREATE TABLE metering.meter_readings (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meter_id        UUID            NOT NULL,
    meter_chain_id  UUID            NOT NULL,
    reading_value   NUMERIC(15,3)   NOT NULL,
    reading_date    DATE            NOT NULL,
    photo_file_id   UUID,                      -- references filestorage logically
    notes           TEXT,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    CONSTRAINT uq_reading_per_meter_date UNIQUE (meter_id, reading_date)
);

CREATE TABLE metering.meter_replacements (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meter_chain_id  UUID            NOT NULL,
    old_meter_id    UUID            NOT NULL,
    new_meter_id    UUID            NOT NULL,
    replacement_date DATE           NOT NULL,
    final_reading_old NUMERIC(15,3) NOT NULL,
    initial_reading_new NUMERIC(15,3) NOT NULL,
    notes           TEXT,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now()
);

CREATE TABLE metering.utility_tariffs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    property_id     UUID            NOT NULL,
    utility_type    VARCHAR(20)     NOT NULL,
    rate_per_unit   NUMERIC(20,6)   NOT NULL,
    currency_code   VARCHAR(3)      NOT NULL,
    unit            VARCHAR(20)     NOT NULL,  -- kWh, m3, etc.
    valid_from      DATE            NOT NULL,
    valid_to        DATE,                       -- NULL = currently open
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    CONSTRAINT uq_tariff_open_period UNIQUE (property_id, utility_type, valid_from)
);

CREATE INDEX idx_meter_chains_property ON metering.meter_chains (property_id)
    WHERE deleted_at IS NULL;

CREATE INDEX idx_meters_chain ON metering.meters (meter_chain_id)
    WHERE status = 'ACTIVE';

CREATE INDEX idx_readings_chain_date ON metering.meter_readings (meter_chain_id, reading_date);

CREATE INDEX idx_tariffs_property_type ON metering.utility_tariffs (property_id, utility_type, valid_from);
```

---

### 3.5 FixedCostModule (`com.pms.fixedcost`)

**Public interface:**

```java
public interface FixedCostQueryService {
    List<FixedCostForPeriod> getFixedCostsForPeriod(UUID propertyId, LocalDate from, LocalDate to);
}

public record FixedCostForPeriod(
    UUID itemId,
    String name,
    MonetaryAmount amountPerMonth,
    LocalDate periodFrom,
    LocalDate periodTo  // null = still active
) {}
```

**Application service:**

```java
@Service
public class FixedCostService {
    @Transactional
    public FixedCostItemResponse createItem(UUID propertyId, UUID requestingUserId, CreateFixedCostItemRequest req) { ... }

    @Transactional
    public FixedCostPeriodResponse startNewPeriod(UUID itemId, UUID requestingUserId, StartFixedCostPeriodRequest req) { ... }

    @Transactional
    public void closeCurrentPeriod(UUID itemId, UUID requestingUserId, LocalDate closedAt) { ... }

    @Transactional(readOnly = true)
    public List<FixedCostItemResponse> listItems(UUID propertyId, UUID requestingUserId) { ... }

    @Transactional(readOnly = true)
    public List<FixedCostPeriodResponse> listPeriods(UUID itemId, UUID requestingUserId) { ... }
}
```

**Key domain rules:**
- `FixedCostPeriod` records within one `FixedCostItem` must not overlap.
- `startNewPeriod()` closes the current open period (if any) and creates the new one atomically.
- Amount stored as `NUMERIC(20,2)` representing monthly amount.

**Database schema — fixedcost:**

```sql
CREATE SCHEMA IF NOT EXISTS fixedcost;

CREATE TABLE fixedcost.fixed_cost_items (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    property_id     UUID            NOT NULL,
    name            VARCHAR(200)    NOT NULL,
    description     TEXT,
    category        VARCHAR(50),
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    deleted_at      TIMESTAMPTZ
);

CREATE TABLE fixedcost.fixed_cost_periods (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    item_id         UUID            NOT NULL,
    amount_per_month NUMERIC(20,2)  NOT NULL,
    currency_code   VARCHAR(3)      NOT NULL,
    valid_from      DATE            NOT NULL,
    valid_to        DATE,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    CONSTRAINT chk_period_dates CHECK (valid_to IS NULL OR valid_to >= valid_from)
);

CREATE INDEX idx_fixed_cost_items_property ON fixedcost.fixed_cost_items (property_id)
    WHERE deleted_at IS NULL;

CREATE INDEX idx_fixed_cost_periods_item ON fixedcost.fixed_cost_periods (item_id, valid_from);
```

---

### 3.6 OccupancyModule (`com.pms.occupancy`)

**Public interface:**

```java
public interface OccupancyQueryService {
    List<OccupancyForPeriod> getOccupanciesForPeriod(UUID propertyId, LocalDate from, LocalDate to);
    Optional<ActiveOccupancy> getCurrentOccupancy(UUID propertyId);
}

public record OccupancyForPeriod(
    UUID tenantId,
    String tenantName,
    LocalDate startDate,
    LocalDate endDate  // null = still active
) {}

public record ActiveOccupancy(UUID tenantId, String tenantName, LocalDate startDate) {}
```

**Application service:**

```java
@Service
public class OccupancyService {
    @Transactional
    public TenantResponse createTenant(UUID ownerUserId, CreateTenantRequest request) { ... }

    @Transactional(readOnly = true)
    public List<TenantResponse> listTenants(UUID ownerUserId) { ... }

    @Transactional
    public OccupancyResponse startOccupancy(UUID propertyId, UUID tenantId, UUID requestingUserId, StartOccupancyRequest req) { ... }

    @Transactional
    public OccupancyResponse endOccupancy(UUID propertyId, UUID requestingUserId, EndOccupancyRequest req) { ... }

    @Transactional(readOnly = true)
    public List<OccupancyResponse> listOccupancies(UUID propertyId, UUID requestingUserId) { ... }
}
```

**Key domain rules:**
- A Tenant may only have one active Occupancy at a time across all properties.
- Tenants are scoped to `ownerUserId` — a USER cannot access tenants owned by another USER.
- Occupancy start date must not precede the last reading date for active meters (to prevent retroactive occupancy that would corrupt calculations). This is a warning in V1, configurable as error in V2.

**Database schema — occupancy:**

```sql
CREATE SCHEMA IF NOT EXISTS occupancy;

CREATE TABLE occupancy.tenants (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id   UUID            NOT NULL,
    first_name      VARCHAR(100)    NOT NULL,
    last_name       VARCHAR(100)    NOT NULL,
    email           VARCHAR(254),
    phone           VARCHAR(30),
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    deleted_at      TIMESTAMPTZ
);

CREATE TABLE occupancy.occupancies (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    property_id     UUID            NOT NULL,
    tenant_id       UUID            NOT NULL,
    start_date      DATE            NOT NULL,
    end_date        DATE,
    notes           TEXT,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    CONSTRAINT chk_occupancy_dates CHECK (end_date IS NULL OR end_date >= start_date)
);

-- Enforce at most one active occupancy per tenant at any time (no overlapping open records)
CREATE UNIQUE INDEX uq_tenant_active_occupancy
    ON occupancy.occupancies (tenant_id)
    WHERE end_date IS NULL;

CREATE INDEX idx_occupancies_property_period
    ON occupancy.occupancies (property_id, start_date, end_date);
```

---

### 3.7 ContractModule (`com.pms.contract`)

**Public interface:**

```java
public interface ContractQueryService {
    List<ContractIncomeForPeriod> getContractIncomeForPeriod(UUID propertyId, LocalDate from, LocalDate to);
}

public record ContractIncomeForPeriod(
    UUID contractId,
    MonetaryAmount monthlyRent,
    LocalDate periodFrom,
    LocalDate periodTo,
    BigDecimal proRatedDays,   // TBD A-02: actual calendar days
    MonetaryAmount proratedIncome
) {}
```

**Application service:**

```java
@Service
public class ContractService {
    @Transactional
    public ContractResponse createContract(UUID propertyId, UUID requestingUserId, CreateContractRequest req) { ... }

    @Transactional
    public ContractResponse closeContract(UUID contractId, UUID requestingUserId, CloseContractRequest req) { ... }

    @Transactional(readOnly = true)
    public List<ContractResponse> listContracts(UUID propertyId, UUID requestingUserId) { ... }

    @Transactional(readOnly = true)
    public ContractResponse getContract(UUID contractId, UUID requestingUserId) { ... }

    // Document management (via FileStorageModule)
    @Transactional
    public DocumentUploadInitiation initiateDocumentUpload(UUID contractId, UUID requestingUserId, String filename, long sizeBytes) { ... }

    @Transactional
    public void confirmDocumentUpload(UUID contractId, UUID fileId, UUID requestingUserId) { ... }
}
```

**Key domain rules:**
- Multiple active contracts per property are allowed (income summed). This was the resolution to A-06.
- Pro-ration formula for partial months: TBD A-02 (current recommendation: actual calendar days / days in month).
- Contract document upload uses the pre-signed URL flow through FileStorageModule.
- Maximum file size for contract documents: 25MB enforced by FileStorageModule.

**Database schema — contract:**

```sql
CREATE SCHEMA IF NOT EXISTS contract;

CREATE TABLE contract.contracts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    property_id     UUID            NOT NULL,
    monthly_rent    NUMERIC(20,2)   NOT NULL,
    currency_code   VARCHAR(3)      NOT NULL,
    start_date      DATE            NOT NULL,
    end_date        DATE,
    status          VARCHAR(20)     NOT NULL DEFAULT 'ACTIVE',  -- ACTIVE | CLOSED
    notes           TEXT,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    CONSTRAINT chk_contract_dates CHECK (end_date IS NULL OR end_date >= start_date)
);

CREATE TABLE contract.contract_tenants (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contract_id     UUID            NOT NULL,
    tenant_id       UUID            NOT NULL,  -- logical ref to occupancy.tenants
    is_primary      BOOLEAN         NOT NULL DEFAULT FALSE,
    added_at        DATE            NOT NULL,
    removed_at      DATE
);

CREATE TABLE contract.contract_documents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contract_id     UUID            NOT NULL,
    file_id         UUID            NOT NULL,  -- logical ref to filestorage.stored_files
    document_type   VARCHAR(50),
    uploaded_at     TIMESTAMPTZ     NOT NULL DEFAULT now()
);

CREATE INDEX idx_contracts_property ON contract.contracts (property_id)
    WHERE status = 'ACTIVE';
```

---

### 3.8 ProfitabilityModule (`com.pms.profitability`)

This module has no persistent aggregates. It is a pure calculation and read-query module. It calls other modules via their public interfaces.

**Dependencies (injected via interfaces):**
- `MeteringQueryService` — get utility costs per period
- `FixedCostQueryService` — get fixed costs per period
- `ContractQueryService` — get contract income per period

**Application service:**

```java
@Service
public class ProfitabilityService {

    // read-only, may use @Transactional(readOnly = true) for consistent snapshot
    @Transactional(readOnly = true)
    public ProfitabilityReport calculateProfitability(UUID propertyId, UUID requestingUserId, LocalDate from, LocalDate to) {
        // 1. Verify property access
        // 2. Get total contract income via ContractQueryService
        // 3. Get utility costs per type via MeteringQueryService
        // 4. Get fixed costs via FixedCostQueryService
        // 5. Compute: profit = income - utility costs - fixed costs
        // 6. Return ProfitabilityReport (no DB write)
    }

    @Transactional(readOnly = true)
    public UtilityCostBreakdown getUtilityCostBreakdown(UUID propertyId, UUID requestingUserId, LocalDate from, LocalDate to) { ... }
}
```

**Public DTOs:**

```java
public record ProfitabilityReport(
    UUID propertyId,
    LocalDate from,
    LocalDate to,
    MonetaryAmount totalIncome,
    MonetaryAmount totalUtilityCost,
    MonetaryAmount totalFixedCost,
    MonetaryAmount netProfit,
    String currencyCode,
    List<UtilityTypeCostSummary> utilityCostByType,
    List<FixedCostSummary> fixedCostBreakdown,
    List<ContractIncomeSummary> contractIncomeBreakdown
) {}
```

**Note on currency (A-11 TBD):** If a property has costs in multiple currencies, the calculation will throw `MultiCurrencyException` in V1. Currency mixing within one property is not supported until A-11 is resolved.

**No database schema.** This module owns no tables.

---

### 3.9 FileStorageModule (`com.pms.filestorage`)

**Public interface:**

```java
public interface FileStorageService {
    UploadUrlResult generateUploadUrl(UUID requestingUserId, FileUploadContext context);
    void confirmUpload(UUID fileId, UUID requestingUserId);
    DownloadUrlResult generateDownloadUrl(UUID fileId, UUID requestingUserId);
    void markFileOrphaned(UUID fileId);
    void deleteFile(UUID fileId, UUID requestingUserId);
}

public record UploadUrlResult(UUID fileId, String presignedPutUrl, Instant expiresAt) {}
public record DownloadUrlResult(String presignedGetUrl, Instant expiresAt) {}

public record FileUploadContext(
    FileUsageType usageType,   // METER_PHOTO | CONTRACT_DOCUMENT
    String originalFilename,
    String contentType,
    long maxSizeBytes
) {}

public enum FileUsageType { METER_PHOTO, CONTRACT_DOCUMENT }
```

**Implementation:**

```java
@Service
class FileStorageServiceImpl implements FileStorageService {

    private final S3Presigner s3Presigner;
    private final StoredFileRepository repository;

    @Override
    @Transactional
    public UploadUrlResult generateUploadUrl(UUID requestingUserId, FileUploadContext context) {
        // 1. Create StoredFile record in DB with status=PENDING
        // 2. Generate S3 pre-signed PUT URL with content-length-range condition
        // 3. Return fileId + pre-signed URL
        // If client never calls confirm, an @Scheduled job orphans PENDING files after 24h
    }

    @Override
    @Transactional
    public void confirmUpload(UUID fileId, UUID requestingUserId) {
        // 1. Verify file exists and belongs to requestingUserId
        // 2. Optionally: call S3 headObject to verify file exists in bucket
        // 3. Set status=CONFIRMED, set confirmed_at
    }
}
```

**S3 path conventions:**
- Meter photos: `meters/{propertyId}/{meterChainId}/{readingDate}/{fileId}/{filename}`
- Contract documents: `contracts/{propertyId}/{contractId}/{fileId}/{filename}`
- Pre-signed GET URL expiry: 15 minutes
- Pre-signed PUT URL expiry: 10 minutes
- File size limits enforced via S3 policy condition `content-length-range` embedded in the pre-signed URL

**Database schema — filestorage:**

```sql
CREATE SCHEMA IF NOT EXISTS filestorage;

CREATE TABLE filestorage.stored_files (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id       UUID            NOT NULL,
    usage_type          VARCHAR(30)     NOT NULL,
    s3_bucket           VARCHAR(100)    NOT NULL,
    s3_key              VARCHAR(500)    NOT NULL,
    original_filename   VARCHAR(255)    NOT NULL,
    content_type        VARCHAR(100),
    size_bytes          BIGINT,
    status              VARCHAR(20)     NOT NULL DEFAULT 'PENDING',  -- PENDING | CONFIRMED | ORPHANED | DELETED
    created_at          TIMESTAMPTZ     NOT NULL DEFAULT now(),
    confirmed_at        TIMESTAMPTZ,
    orphaned_at         TIMESTAMPTZ,
    deleted_at          TIMESTAMPTZ
);

CREATE INDEX idx_stored_files_owner ON filestorage.stored_files (owner_user_id)
    WHERE status = 'CONFIRMED';

CREATE INDEX idx_stored_files_pending ON filestorage.stored_files (created_at)
    WHERE status = 'PENDING';
```

---

### 3.10 AuditModule (`com.pms.audit`)

**Public interface:**

```java
public interface AuditService {
    void recordEvent(AuditEntryRequest request);
    Page<AuditEntry> queryAudit(AuditQuery query, Pageable pageable);  // ADMIN only
}

public record AuditEntryRequest(
    String eventType,
    String aggregateType,
    UUID aggregateId,
    UUID actorUserId,
    String payloadJson
) {}

public record AuditQuery(
    Optional<String> aggregateType,
    Optional<UUID> aggregateId,
    Optional<UUID> actorUserId,
    Optional<LocalDate> from,
    Optional<LocalDate> to
) {}
```

**Note:** `AuditService.recordEvent()` is called by event consumers (listening to domain events). It is append-only. No update or delete operations exist on audit entries by design.

**Database schema — audit:**

```sql
CREATE SCHEMA IF NOT EXISTS audit;

CREATE TABLE audit.audit_entries (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type      VARCHAR(100)    NOT NULL,
    aggregate_type  VARCHAR(100)    NOT NULL,
    aggregate_id    UUID            NOT NULL,
    actor_user_id   UUID,
    payload         JSONB           NOT NULL,
    recorded_at     TIMESTAMPTZ     NOT NULL DEFAULT now()
);

-- Append-only: no updates, no deletes, no soft-deletes
CREATE INDEX idx_audit_aggregate ON audit.audit_entries (aggregate_type, aggregate_id, recorded_at DESC);
CREATE INDEX idx_audit_actor ON audit.audit_entries (actor_user_id, recorded_at DESC);
CREATE INDEX idx_audit_time ON audit.audit_entries (recorded_at DESC);
```

---

## 4. Full REST API Endpoint Catalogue

### Base URL

All endpoints: `/api/v1`

Authentication: Bearer token in `Authorization` header unless noted.

### Legend

| Column | Meaning |
|--------|---------|
| Auth | PUBLIC = no token required; USER = valid USER/ADMIN JWT; ADMIN = ADMIN JWT only |
| Status | Primary success HTTP status |

---

### 4.1 Identity Endpoints — `IdentityController`

| Method | Path | Request Body | Response Body | Status | Auth | Notes |
|--------|------|-------------|---------------|--------|------|-------|
| POST | /auth/register | `RegisterRequest` | `AuthTokensResponse` | 201 | PUBLIC | Creates user, sends verification email |
| POST | /auth/login | `LoginRequest` | `AuthTokensResponse` | 200 | PUBLIC | Returns access + refresh tokens |
| POST | /auth/refresh | `RefreshRequest` | `AuthTokensResponse` | 200 | PUBLIC | Rotates refresh token |
| POST | /auth/logout | `LogoutRequest` | — | 204 | USER | Revokes refresh token |
| POST | /auth/verify-email | `VerifyEmailRequest` | — | 204 | PUBLIC | Marks account ACTIVE |
| POST | /auth/forgot-password | `ForgotPasswordRequest` | — | 204 | PUBLIC | Always returns 204 (no email enumeration) |
| POST | /auth/reset-password | `ResetPasswordRequest` | — | 204 | PUBLIC | |
| GET | /auth/me | — | `UserProfileResponse` | 200 | USER | Returns current user info |

**Request/Response records:**

```java
public record RegisterRequest(
    @NotBlank @Email String email,
    @NotBlank @Size(min = 8, max = 72) String password,
    @NotBlank String firstName,
    @NotBlank String lastName
) {}

public record LoginRequest(
    @NotBlank @Email String email,
    @NotBlank String password
) {}

public record AuthTokensResponse(
    String accessToken,
    String tokenType,        // "Bearer"
    int expiresIn,           // seconds (900 for 15 minutes)
    String refreshToken
) {}

public record RefreshRequest(@NotBlank String refreshToken) {}
public record LogoutRequest(@NotBlank String refreshToken) {}
public record VerifyEmailRequest(@NotBlank String token) {}
public record ForgotPasswordRequest(@NotBlank @Email String email) {}
public record ResetPasswordRequest(
    @NotBlank String token,
    @NotBlank @Size(min = 8, max = 72) String newPassword
) {}
```

---

### 4.2 Property Endpoints — `PropertyController`

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| GET | /properties | — | `Page<PropertyResponse>` | 200 | USER |
| POST | /properties | `CreatePropertyRequest` | `PropertyResponse` | 201 | USER |
| GET | /properties/{id} | — | `PropertyResponse` | 200 | USER |
| PUT | /properties/{id} | `UpdatePropertyRequest` | `PropertyResponse` | 200 | USER |
| DELETE | /properties/{id} | — | — | 204 | USER |
| GET | /properties/{id}/equipment | — | `List<EquipmentResponse>` | 200 | USER |
| POST | /properties/{id}/equipment | `CreateEquipmentRequest` | `EquipmentResponse` | 201 | USER |
| DELETE | /properties/{id}/equipment/{equipId} | — | — | 204 | USER |

**Key records:**

```java
public record CreatePropertyRequest(
    @NotBlank @Size(max = 200) String name,
    @NotBlank String street,
    @NotBlank String city,
    @NotBlank @Size(max = 20) String postalCode,
    @NotBlank @Size(min = 2, max = 2) String country
) {}

public record PropertyResponse(
    UUID id,
    String name,
    String street,
    String city,
    String postalCode,
    String country,
    String status,
    Instant createdAt
) {}

public record CreateEquipmentRequest(
    @NotBlank @Size(max = 200) String name,
    String description,
    LocalDate installedAt
) {}

public record EquipmentResponse(UUID id, String name, String description, LocalDate installedAt) {}
```

**`@PreAuthorize` expressions:**

```java
@RestController
@RequestMapping("/api/v1/properties")
@PreAuthorize("hasAnyRole('USER', 'ADMIN')")
public class PropertyController { ... }

// Within the service: propertyAuthorizationService.verifyOwnership(propertyId, userId)
// ADMIN bypasses ownership check
```

---

### 4.3 Metering Endpoints — `MeteringController`, `TariffController`

#### Meter Chains

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| GET | /properties/{id}/meter-chains | — | `List<MeterChainResponse>` | 200 | USER |
| POST | /properties/{id}/meter-chains | `CreateMeterChainRequest` | `MeterChainResponse` | 201 | USER |
| GET | /meter-chains/{chainId} | — | `MeterChainResponse` | 200 | USER |
| DELETE | /meter-chains/{chainId} | — | — | 204 | USER |

#### Meter Readings

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| GET | /meter-chains/{chainId}/readings | — | `List<MeterReadingResponse>` | 200 | USER |
| POST | /meter-chains/{chainId}/readings | `CreateMeterReadingRequest` | `MeterReadingResponse` | 201 | USER |
| GET | /meter-chains/{chainId}/readings/{readingId} | — | `MeterReadingResponse` | 200 | USER |
| DELETE | /meter-chains/{chainId}/readings/{readingId} | — | — | 204 | USER |

#### Meter Replacement

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| POST | /meter-chains/{chainId}/replace-meter | `ReplaceMeterRequest` | `MeterReplacementResponse` | 201 | USER |
| GET | /meter-chains/{chainId}/replacements | — | `List<MeterReplacementResponse>` | 200 | USER |

#### Tariffs

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| GET | /properties/{id}/tariffs | — | `List<TariffResponse>` | 200 | USER |
| POST | /properties/{id}/tariffs | `CreateTariffRequest` | `TariffResponse` | 201 | USER |
| GET | /tariffs/{tariffId} | — | `TariffResponse` | 200 | USER |
| DELETE | /tariffs/{tariffId} | — | — | 204 | USER |

**Key records:**

```java
public record CreateMeterChainRequest(
    @NotNull UtilityType utilityType,
    @NotBlank String serialNumber,
    @NotNull LocalDate installedAt,
    @NotNull @DecimalMin("0") BigDecimal initialReading
) {}

public record CreateMeterReadingRequest(
    @NotNull @DecimalMin("0") BigDecimal value,
    @NotNull LocalDate readingDate,
    UUID photoFileId,    // optional, reference to a CONFIRMED file
    String notes
) {}

public record ReplaceMeterRequest(
    @NotBlank String newSerialNumber,
    @NotNull LocalDate replacementDate,
    @NotNull @DecimalMin("0") BigDecimal finalReadingOldMeter,
    @NotNull @DecimalMin("0") BigDecimal initialReadingNewMeter,
    String notes
) {}

public record CreateTariffRequest(
    @NotNull UtilityType utilityType,
    @NotNull @DecimalMin("0") BigDecimal ratePerUnit,
    @NotBlank @Size(min = 3, max = 3) String currencyCode,
    @NotBlank String unit,
    @NotNull LocalDate validFrom
) {}
```

---

### 4.4 Fixed Cost Endpoints — `FixedCostController`

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| GET | /properties/{id}/fixed-cost-items | — | `List<FixedCostItemResponse>` | 200 | USER |
| POST | /properties/{id}/fixed-cost-items | `CreateFixedCostItemRequest` | `FixedCostItemResponse` | 201 | USER |
| GET | /fixed-cost-items/{itemId} | — | `FixedCostItemResponse` | 200 | USER |
| DELETE | /fixed-cost-items/{itemId} | — | — | 204 | USER |
| GET | /fixed-cost-items/{itemId}/periods | — | `List<FixedCostPeriodResponse>` | 200 | USER |
| POST | /fixed-cost-items/{itemId}/periods | `StartFixedCostPeriodRequest` | `FixedCostPeriodResponse` | 201 | USER |
| PUT | /fixed-cost-items/{itemId}/periods/current/close | `CloseFixedCostPeriodRequest` | `FixedCostPeriodResponse` | 200 | USER |

**Key records:**

```java
public record CreateFixedCostItemRequest(
    @NotBlank @Size(max = 200) String name,
    String description,
    String category,
    @NotNull @DecimalMin("0") BigDecimal initialAmountPerMonth,
    @NotBlank @Size(min = 3, max = 3) String currencyCode,
    @NotNull LocalDate validFrom
) {}

public record StartFixedCostPeriodRequest(
    @NotNull @DecimalMin("0") BigDecimal amountPerMonth,
    @NotBlank @Size(min = 3, max = 3) String currencyCode,
    @NotNull LocalDate validFrom
) {}
```

---

### 4.5 Occupancy Endpoints — `TenantController`, `OccupancyController`

#### Tenants

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| GET | /tenants | — | `Page<TenantResponse>` | 200 | USER |
| POST | /tenants | `CreateTenantRequest` | `TenantResponse` | 201 | USER |
| GET | /tenants/{id} | — | `TenantResponse` | 200 | USER |
| PUT | /tenants/{id} | `UpdateTenantRequest` | `TenantResponse` | 200 | USER |
| DELETE | /tenants/{id} | — | — | 204 | USER |

#### Occupancies

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| GET | /properties/{id}/occupancies | — | `List<OccupancyResponse>` | 200 | USER |
| POST | /properties/{id}/occupancies | `StartOccupancyRequest` | `OccupancyResponse` | 201 | USER |
| PUT | /properties/{id}/occupancies/current/end | `EndOccupancyRequest` | `OccupancyResponse` | 200 | USER |
| GET | /tenants/{id}/occupancies | — | `List<OccupancyResponse>` | 200 | USER |

**Key records:**

```java
public record CreateTenantRequest(
    @NotBlank String firstName,
    @NotBlank String lastName,
    @Email String email,
    String phone
) {}

public record StartOccupancyRequest(
    @NotNull UUID tenantId,
    @NotNull LocalDate startDate,
    String notes
) {}

public record EndOccupancyRequest(
    @NotNull LocalDate endDate,
    String notes
) {}
```

---

### 4.6 Contract Endpoints — `ContractController`

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| GET | /properties/{id}/contracts | — | `List<ContractResponse>` | 200 | USER |
| POST | /properties/{id}/contracts | `CreateContractRequest` | `ContractResponse` | 201 | USER |
| GET | /contracts/{id} | — | `ContractResponse` | 200 | USER |
| PUT | /contracts/{id}/close | `CloseContractRequest` | `ContractResponse` | 200 | USER |
| GET | /contracts/{id}/documents | — | `List<ContractDocumentResponse>` | 200 | USER |
| POST | /contracts/{id}/documents/upload-url | `DocumentUploadUrlRequest` | `UploadUrlResult` | 200 | USER |
| POST | /contracts/{id}/documents/{fileId}/confirm | — | `ContractDocumentResponse` | 201 | USER |
| DELETE | /contracts/{id}/documents/{fileId} | — | — | 204 | USER |

**Key records:**

```java
public record CreateContractRequest(
    @NotNull @DecimalMin("0") BigDecimal monthlyRent,
    @NotBlank @Size(min = 3, max = 3) String currencyCode,
    @NotNull LocalDate startDate,
    LocalDate endDate,
    List<UUID> tenantIds,
    String notes
) {}

public record DocumentUploadUrlRequest(
    @NotBlank String filename,
    @NotBlank String contentType,
    @NotNull @Max(26_214_400) long sizeBytes  // 25MB
) {}
```

---

### 4.7 Profitability Endpoints — `ProfitabilityController`

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| GET | /properties/{id}/profitability | — | `ProfitabilityReport` | 200 | USER |
| GET | /properties/{id}/utility-costs | — | `UtilityCostBreakdown` | 200 | USER |
| GET | /properties/{id}/fixed-costs/summary | — | `FixedCostSummary` | 200 | USER |
| GET | /properties/{id}/income/summary | — | `IncomeSummary` | 200 | USER |

Query parameters for all profitability endpoints: `from=YYYY-MM-DD&to=YYYY-MM-DD` (both required).

---

### 4.8 File Storage Endpoints — `FileStorageController`

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| POST | /files/upload-url | `GenerateUploadUrlRequest` | `UploadUrlResult` | 200 | USER |
| POST | /files/{fileId}/confirm | — | `StoredFileResponse` | 200 | USER |
| GET | /files/{fileId}/download-url | — | `DownloadUrlResult` | 200 | USER |
| DELETE | /files/{fileId} | — | — | 204 | USER |

```java
public record GenerateUploadUrlRequest(
    @NotNull FileUsageType usageType,
    @NotBlank String originalFilename,
    @NotBlank String contentType,
    @NotNull @Positive long sizeBytes
) {}
```

---

### 4.9 Audit Endpoints — `AuditController`

| Method | Path | Request Body | Response Body | Status | Auth |
|--------|------|-------------|---------------|--------|------|
| GET | /audit | — | `Page<AuditEntry>` | 200 | ADMIN |

Query parameters: `aggregateType`, `aggregateId`, `actorUserId`, `from`, `to`, `page`, `size`.

```java
@PreAuthorize("hasRole('ADMIN')")
@GetMapping("/api/v1/audit")
public Page<AuditEntry> queryAudit(@ModelAttribute AuditQueryParams params, Pageable pageable) { ... }
```

---

## 5. File Storage Strategy

### Pre-signed URL upload flow

The application server never handles binary data. The flow is:

```
1. Client → POST /files/upload-url
   Body: { usageType, originalFilename, contentType, sizeBytes }

2. Server:
   a. Validates sizeBytes against limit (METER_PHOTO: 10MB, CONTRACT_DOCUMENT: 25MB)
   b. Creates StoredFile record in DB with status=PENDING
   c. Calls S3Presigner.presignPutObject() with:
      - Key: {usageType}/{propertyId}/{entityId}/{fileId}/{filename}
      - Expires in: 10 minutes
      - Conditions: content-length-range (0, maxBytes)
   d. Returns: { fileId, presignedPutUrl, expiresAt }

3. Client → S3 PUT {presignedPutUrl}
   Headers: Content-Type, Content-Length
   Body: binary file data
   (Server is NOT involved in this step)

4. Client → POST /files/{fileId}/confirm
   Server:
   a. Loads StoredFile by fileId, verifies ownerUserId matches
   b. (Optional) S3 HeadObject to confirm file exists
   c. Updates status = CONFIRMED, sets confirmed_at
   d. Returns StoredFileResponse

5. Linking: caller (MeteringService, ContractService) associates the confirmed fileId
   with the domain entity.
```

### Pre-signed GET URL for download

```
1. Client → GET /files/{fileId}/download-url
2. Server: verifies ownership, calls S3Presigner.presignGetObject() with 15-min expiry
3. Returns: { presignedGetUrl, expiresAt }
4. Client → GET {presignedGetUrl} directly from S3
```

### FileStorageService implementation

```java
@Service
class FileStorageServiceImpl implements FileStorageService {

    private final S3Presigner s3Presigner;
    private final S3Client s3Client;
    private final StoredFileJpaRepository repository;
    private final String bucketName;

    @Override
    @Transactional
    public UploadUrlResult generateUploadUrl(UUID requestingUserId, FileUploadContext context) {
        validateFileSizeLimit(context);

        var fileId = UUID.randomUUID();
        var s3Key = buildS3Key(context.usageType(), fileId, context.originalFilename());

        var storedFile = new StoredFileJpaEntity();
        storedFile.setId(fileId);
        storedFile.setOwnerUserId(requestingUserId);
        storedFile.setUsageType(context.usageType().name());
        storedFile.setS3Bucket(bucketName);
        storedFile.setS3Key(s3Key);
        storedFile.setOriginalFilename(context.originalFilename());
        storedFile.setStatus("PENDING");
        repository.save(storedFile);

        var putRequest = PutObjectPresignRequest.builder()
            .signatureDuration(Duration.ofMinutes(10))
            .putObjectRequest(r -> r
                .bucket(bucketName)
                .key(s3Key)
                .contentType(context.contentType()))
            .build();

        var presigned = s3Presigner.presignPutObject(putRequest);

        return new UploadUrlResult(fileId, presigned.url().toString(),
            presigned.expiration());
    }

    private void validateFileSizeLimit(FileUploadContext context) {
        long maxBytes = switch (context.usageType()) {
            case METER_PHOTO -> 10 * 1024 * 1024L;
            case CONTRACT_DOCUMENT -> 25 * 1024 * 1024L;
        };
        if (context.maxSizeBytes() > maxBytes) {
            throw new FileSizeLimitExceededException(context.usageType(), maxBytes);
        }
    }
}
```

### MinIO local development configuration

```yaml
# application-dev.yml
pms:
  storage:
    endpoint: http://localhost:9000
    access-key: minioadmin
    secret-key: minioadmin
    bucket: pms-dev
    region: us-east-1
    path-style-access: true   # required for MinIO

# application-prod.yml
pms:
  storage:
    bucket: pms-production
    region: eu-west-1
    # credentials from EC2 instance profile / environment variables
```

```java
@Configuration
@ConfigurationProperties(prefix = "pms.storage")
public class StorageConfig {
    private String endpoint;  // null in prod (uses default AWS endpoint)
    private String accessKey;
    private String secretKey;
    private String bucket;
    private String region;
    private boolean pathStyleAccess;

    @Bean
    public S3Client s3Client() {
        var builder = S3Client.builder()
            .region(Region.of(region));

        if (endpoint != null) {
            builder.endpointOverride(URI.create(endpoint))
                   .forcePathStyle(pathStyleAccess)
                   .credentialsProvider(StaticCredentialsProvider.create(
                       AwsBasicCredentials.create(accessKey, secretKey)));
        }
        // In prod: uses DefaultCredentialsProvider (env vars / instance profile)
        return builder.build();
    }

    @Bean
    public S3Presigner s3Presigner() { ... }
}
```

### Orphan cleanup

```java
@Component
@RequiredArgsConstructor
class OrphanFileCleanupJob {

    private final StoredFileJpaRepository repository;
    private final S3Client s3Client;

    @Scheduled(cron = "0 0 3 * * *")  // 3 AM daily
    @Transactional
    public void cleanupOrphanedFiles() {
        var cutoff = Instant.now().minus(Duration.ofHours(24));
        var orphaned = repository.findPendingOlderThan(cutoff);
        for (var file : orphaned) {
            try {
                s3Client.deleteObject(r -> r.bucket(file.getS3Bucket()).key(file.getS3Key()));
                file.setStatus("ORPHANED");
                file.setOrphanedAt(Instant.now());
            } catch (Exception e) {
                log.warn("Failed to delete orphaned S3 object {}: {}", file.getS3Key(), e.getMessage());
            }
        }
    }
}
```

---

## 6. Transaction Boundaries

Every `@Transactional` boundary is listed here with its exact scope. All `@Transactional` without `readOnly=true` use the default `PROPAGATION_REQUIRED`.

### 6.1 IdentityModule

**`AuthService.register(RegisterRequest)`**
- Opens transaction
- Checks email uniqueness (pessimistic: INSERT + unique constraint catches race)
- Inserts `user_accounts` row
- Inserts `outbox_entries` row with `UserRegistered` event payload
- Commits
- `@TransactionalEventListener(AFTER_COMMIT)` picks up the outbox entry and sends verification email
- Failure: any DB error rolls back both the user account and the outbox entry atomically

**`AuthService.login(LoginRequest)`**
- Opens transaction
- `SELECT FOR UPDATE` on `user_accounts` (prevents concurrent session creation)
- Validates password hash
- Deletes all expired refresh tokens for user (cleanup)
- Inserts new `refresh_tokens` row (hashed token stored)
- Commits
- Returns access token (signed in-memory after commit, not part of transaction)

**`AuthService.refresh(String refreshToken)`**
- Opens transaction
- `SELECT FOR UPDATE` on `refresh_tokens` by hash (prevents concurrent rotation)
- Validates expiry, not revoked
- Revokes old token (sets `revoked_at`)
- Inserts new refresh token
- Commits
- Signs and returns new access token

**`AuthService.logout(String refreshToken)`**
- Opens transaction
- Finds refresh token by hash
- Sets `revoked_at = now()`
- Commits

### 6.2 MeteringModule

**`MeteringService.recordReading(UUID meterChainId, CreateMeterReadingRequest)`**
- Opens transaction
- Loads MeterChain with active Meter
- Validates: reading date not before last reading date
- Validates: reading value >= previous reading value
- Inserts `meter_readings` row
- Inserts `outbox_entries` row with `MeterReadingRecorded` event
- Commits

**`MeteringService.replaceMeter(UUID meterChainId, ReplaceMeterRequest)`**
- Opens transaction with `SELECT FOR UPDATE` on `meter_chains` row (prevents concurrent replacements)
- Validates: chain has exactly one ACTIVE meter
- Updates old Meter: `status=RETIRED`, `retired_at=replacementDate`
- Inserts final reading for old meter
- Inserts new Meter: `status=ACTIVE`, `installed_at=replacementDate`
- Inserts initial reading for new meter
- Inserts `meter_replacements` row
- Inserts `outbox_entries` row with `MeterReplaced` event
- Commits

**`TariffService.createTariff(UUID propertyId, CreateTariffRequest)`**
- Opens transaction
- Queries for existing open tariff for same (propertyId, utilityType)
- If found: validates `newTariff.validFrom > existingTariff.validFrom`, closes predecessor (`valid_to = newTariff.validFrom - 1 day`)
- Inserts new tariff
- Inserts `outbox_entries` row with `TariffCreated` event
- Commits

### 6.3 FixedCostModule

**`FixedCostService.startNewPeriod(UUID itemId, StartFixedCostPeriodRequest)`**
- Opens transaction
- Loads FixedCostItem
- Queries for current open period (where `valid_to IS NULL`)
- If found: validates `newPeriod.validFrom > currentPeriod.validFrom`, closes it (`valid_to = newPeriod.validFrom - 1 day`)
- Inserts new `fixed_cost_periods` row
- Inserts `outbox_entries` row with `FixedCostPeriodStarted` event
- Commits

### 6.4 ContractModule

**`ContractService.createContract(UUID propertyId, CreateContractRequest)`**
- Opens transaction
- Validates property exists (calls PropertyQueryService — read-only, no transaction needed)
- Inserts `contracts` row
- Inserts `contract_tenants` rows for each tenantId (validates tenant IDs are valid via OccupancyQueryService)
- Inserts `outbox_entries` row with `ContractCreated` event
- Commits

### 6.5 ProfitabilityModule

**`ProfitabilityService.calculateProfitability(...)`**
- `@Transactional(readOnly = true)` — provides consistent read snapshot across multiple module reads
- Calls `ContractQueryService.getContractIncomeForPeriod()` — reads `contract` schema
- Calls `MeteringQueryService.getUtilityCostForPeriod()` — reads `metering` schema
- Calls `FixedCostQueryService.getFixedCostsForPeriod()` — reads `fixedcost` schema
- No writes
- Note: all reads are in the same REPEATABLE READ transaction snapshot, preventing phantom reads if data changes during the calculation

### 6.6 FileStorageModule

**`FileStorageService.generateUploadUrl(UUID requestingUserId, FileUploadContext)`**
- Opens transaction
- Inserts `stored_files` row with status=PENDING
- Commits (before calling S3Presigner — S3 call is outside the transaction to avoid holding DB connection during network I/O)
- Calls S3Presigner post-commit
- If S3Presigner fails after commit: file record remains PENDING and will be cleaned up by the orphan job
- Design note: this is an acceptable inconsistency window (PENDING record with no S3 URL issued). The alternative — wrapping S3 in the transaction — would hold a DB connection for the duration of an external HTTP call.

---

## 7. Cross-Module Async Communication

### Transactional Outbox Pattern

Domain state changes and their associated events are written atomically to the same database transaction. A separate background process (the OutboxProcessor) reads unprocessed outbox entries and dispatches them to in-process event handlers. This guarantees: no event is lost if the application crashes between commit and event dispatch.

### OutboxEntry entity (shared schema — defined in Section 3.1)

### OutboxProcessor

```java
@Component
@RequiredArgsConstructor
class OutboxProcessor {

    private final OutboxEntryJpaRepository outboxRepository;
    private final ApplicationEventPublisher eventPublisher;
    private final ObjectMapper objectMapper;

    @Scheduled(fixedDelay = 1000)  // every 1 second
    @Transactional
    public void processOutbox() {
        var pending = outboxRepository.findTop50ByProcessedAtIsNullOrderByCreatedAtAsc();
        for (var entry : pending) {
            try {
                var event = deserializeEvent(entry);
                eventPublisher.publishEvent(event);
                entry.setProcessedAt(Instant.now());
            } catch (Exception e) {
                entry.setRetryCount(entry.getRetryCount() + 1);
                entry.setLastError(e.getMessage());
                if (entry.getRetryCount() >= 5) {
                    log.error("Outbox entry {} permanently failed after 5 retries", entry.getId(), e);
                    entry.setProcessedAt(Instant.now());  // mark processed to avoid infinite retry
                }
            }
        }
    }

    private DomainEvent deserializeEvent(OutboxEntry entry) throws Exception {
        return switch (entry.getEventType()) {
            case "UserRegistered" -> objectMapper.readValue(entry.getPayload(), UserRegistered.class);
            case "MeterReadingRecorded" -> objectMapper.readValue(entry.getPayload(), MeterReadingRecorded.class);
            case "TariffCreated" -> objectMapper.readValue(entry.getPayload(), TariffCreated.class);
            case "ContractCreated" -> objectMapper.readValue(entry.getPayload(), ContractCreated.class);
            case "FixedCostPeriodStarted" -> objectMapper.readValue(entry.getPayload(), FixedCostPeriodStarted.class);
            case "MeterReplaced" -> objectMapper.readValue(entry.getPayload(), MeterReplaced.class);
            case "PropertySoftDeleted" -> objectMapper.readValue(entry.getPayload(), PropertySoftDeleted.class);
            default -> throw new UnknownEventTypeException(entry.getEventType());
        };
    }
}
```

### Writing to the outbox (inside a domain transaction)

```java
// Inside MeteringService.recordReading() — within the @Transactional method:
private void publishEvent(DomainEvent event) {
    var entry = new OutboxEntry();
    entry.setId(UUID.randomUUID());
    entry.setEventType(event.getClass().getSimpleName());
    entry.setAggregateType(resolveAggregateType(event));
    entry.setAggregateId(resolveAggregateId(event));
    entry.setPayload(objectMapper.writeValueAsString(event));
    entry.setCreatedAt(Instant.now());
    outboxRepository.save(entry);
    // This save is part of the same @Transactional as the domain operation.
    // If the domain operation rolls back, this entry rolls back too.
}
```

### Event consumers (using @TransactionalEventListener)

The `@TransactionalEventListener(phase = AFTER_COMMIT)` annotation ensures the handler only fires after the publishing transaction commits. This prevents the audit record from being written if the domain transaction rolls back.

```java
@Component
@RequiredArgsConstructor
class AuditEventConsumer {

    private final AuditService auditService;

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void on(MeterReadingRecorded event) {
        auditService.recordEvent(new AuditEntryRequest(
            "MeterReadingRecorded",
            "MeterChain",
            event.meterChainId(),
            event.recordedByUserId(),
            objectMapper.writeValueAsString(event)
        ));
    }

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void on(ContractCreated event) { ... }

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void on(TariffCreated event) { ... }
}

@Component
@RequiredArgsConstructor
class NotificationEventConsumer {

    private final JavaMailSender mailSender;

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    @Async  // do not block the main thread for email sending
    public void on(UserRegistered event) {
        // send verification email
    }
}
```

### Inter-module event table

| Event | Published by | Consumed by | Consumer action |
|-------|-------------|-------------|-----------------|
| `UserRegistered` | IdentityModule | NotificationModule | Send verification email |
| `UserVerified` | IdentityModule | AuditModule | Record verification |
| `PasswordChanged` | IdentityModule | AuditModule, NotificationModule | Audit + security alert email |
| `PropertyCreated` | PropertyModule | AuditModule | Record creation |
| `PropertySoftDeleted` | PropertyModule | MeteringModule | Block if active meters (A-09 TBD) |
| `MeterInstalled` | MeteringModule | AuditModule | Record installation |
| `MeterReadingRecorded` | MeteringModule | AuditModule | Record reading (financial mutation) |
| `MeterReplaced` | MeteringModule | AuditModule | Record replacement |
| `TariffCreated` | MeteringModule | AuditModule | Record tariff change (financial mutation) |
| `FixedCostPeriodStarted` | FixedCostModule | AuditModule | Record cost change |
| `FixedCostPeriodClosed` | FixedCostModule | AuditModule | Record closure |
| `ContractCreated` | ContractModule | AuditModule | Record contract (financial mutation) |
| `ContractClosed` | ContractModule | AuditModule | Record closure |

### V2 broker swap

In V2, when modules are extracted into separate services, the `OutboxProcessor` is replaced by a Kafka or RabbitMQ publisher. The event consumer `@TransactionalEventListener` methods are replaced by Kafka `@KafkaListener` or RabbitMQ `@RabbitListener` methods. The event records themselves (Java records implementing `DomainEvent`) become the message payload — serialized as JSON. Zero application-level logic changes. Only the transport changes.

Spring Cloud Stream provides an abstraction layer: `@Input`/`@Output` channels in application code, with the binding to Kafka or RabbitMQ configured in `application.yml`. This is the recommended migration path.

---

## 8. Authentication and Authorization

### Spring Security 6 filter chain

```java
@Configuration
@EnableWebSecurity
@EnableMethodSecurity(prePostEnabled = true)
@RequiredArgsConstructor
public class SecurityConfig {

    private final JwtAuthenticationFilter jwtFilter;

    @Bean
    public SecurityFilterChain filterChain(HttpSecurity http) throws Exception {
        return http
            .csrf(AbstractHttpConfigurer::disable)  // stateless API, no CSRF needed
            .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .authorizeHttpRequests(auth -> auth
                .requestMatchers("/api/v1/auth/**").permitAll()
                .requestMatchers("/actuator/health").permitAll()
                .requestMatchers("/actuator/**").hasRole("ADMIN")
                .anyRequest().authenticated()
            )
            .addFilterBefore(jwtFilter, UsernamePasswordAuthenticationFilter.class)
            .exceptionHandling(ex -> ex
                .authenticationEntryPoint(new HttpStatusEntryPoint(HttpStatus.UNAUTHORIZED))
                .accessDeniedHandler((req, res, e) -> res.setStatus(HttpStatus.FORBIDDEN.value()))
            )
            .build();
    }

    @Bean
    public PasswordEncoder passwordEncoder() {
        return new Argon2PasswordEncoder(16, 32, 1, 65536, 3);
    }
}
```

### JWT filter

```java
@Component
@RequiredArgsConstructor
public class JwtAuthenticationFilter extends OncePerRequestFilter {

    private final JwtService jwtService;

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain filterChain) throws ServletException, IOException {
        var authHeader = request.getHeader("Authorization");
        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            filterChain.doFilter(request, response);
            return;
        }

        var token = authHeader.substring(7);
        try {
            var claims = jwtService.validateAndExtractClaims(token);
            var userId = UUID.fromString(claims.getSubject());
            var role = claims.getStringClaim("role");

            var authentication = new UsernamePasswordAuthenticationToken(
                userId,
                null,
                List.of(new SimpleGrantedAuthority("ROLE_" + role))
            );
            SecurityContextHolder.getContext().setAuthentication(authentication);
        } catch (JOSEException | ParseException e) {
            // Invalid token — do not set authentication, let the request proceed
            // without auth. The SecurityFilterChain will reject it at the path matcher.
        }

        filterChain.doFilter(request, response);
    }
}
```

### JwtService (RS256 with nimbus-jose-jwt)

```java
@Service
public class JwtService {

    private final RSAKey rsaKey;
    private final JWSVerifier verifier;

    public JwtService(@Value("${pms.jwt.private-key-pem}") String privateKeyPem,
                      @Value("${pms.jwt.public-key-pem}") String publicKeyPem) throws Exception {
        this.rsaKey = buildRsaKey(privateKeyPem, publicKeyPem);
        this.verifier = new RSASSAVerifier(rsaKey.toRSAPublicKey());
    }

    public String issueAccessToken(UUID userId, String email, UserRole role) throws JOSEException {
        var now = Instant.now();
        var claims = new JWTClaimsSet.Builder()
            .subject(userId.toString())
            .claim("email", email)
            .claim("role", role.name())
            .issueTime(Date.from(now))
            .expirationTime(Date.from(now.plusSeconds(900)))  // 15 minutes
            .jwtID(UUID.randomUUID().toString())
            .build();

        var header = new JWSHeader.Builder(JWSAlgorithm.RS256)
            .keyID(rsaKey.getKeyID())
            .build();

        var jwt = new SignedJWT(header, claims);
        jwt.sign(new RSASSASigner(rsaKey.toRSAPrivateKey()));
        return jwt.serialize();
    }

    public JWTClaimsSet validateAndExtractClaims(String token) throws ParseException, JOSEException {
        var jwt = SignedJWT.parse(token);
        if (!jwt.verify(verifier)) throw new JOSEException("Invalid signature");
        var claims = jwt.getJWTClaimsSet();
        if (claims.getExpirationTime().before(new Date())) throw new JOSEException("Token expired");
        return claims;
    }
}
```

**RS256 key configuration:**

```yaml
# application.yml — values injected from environment variables in production
pms:
  jwt:
    private-key-pem: ${PMS_JWT_PRIVATE_KEY}
    public-key-pem: ${PMS_JWT_PUBLIC_KEY}
```

In development, keys are generated once and stored in `application-dev.yml` as PEM strings. In production, they are injected via environment variables from a secrets manager (AWS Secrets Manager, HashiCorp Vault, etc.).

### Object-level authorization

Every service method that operates on a property-scoped resource must call `PropertyAuthorizationService` at the start. This centralises the 404-not-403 rule.

```java
@Service
@RequiredArgsConstructor
public class PropertyAuthorizationService {

    private final PropertyQueryService propertyQueryService;

    /**
     * Verifies the requesting user is allowed to access the given property.
     * ADMIN: allowed regardless of ownership.
     * USER: must be the owner.
     * Throws ResourceNotFoundException (-> HTTP 404) for all unauthorized access
     * to prevent property existence enumeration.
     */
    public PropertySummary verifyAccess(UUID propertyId, UUID requestingUserId, UserRole role) {
        var property = propertyQueryService.findById(propertyId)
            .orElseThrow(() -> new ResourceNotFoundException("property", propertyId));

        if (role == UserRole.ADMIN) return property;  // ADMIN read access always allowed

        if (!property.ownerUserId().equals(requestingUserId)) {
            // Return 404, not 403 — do not reveal that the resource exists
            throw new ResourceNotFoundException("property", propertyId);
        }

        if (property.status() == PropertyStatus.SOFT_DELETED) {
            throw new ResourceNotFoundException("property", propertyId);
        }

        return property;
    }
}
```

Usage in every property-scoped service method:

```java
@Transactional
public MeterReadingResponse recordReading(UUID meterChainId, UUID requestingUserId, UserRole role,
                                          CreateMeterReadingRequest request) {
    var chain = meterChainRepository.findById(meterChainId)
        .orElseThrow(() -> new ResourceNotFoundException("meter-chain", meterChainId));

    // Verify the requesting user owns the property this chain belongs to
    propertyAuthorizationService.verifyAccess(chain.getPropertyId(), requestingUserId, role);

    // ... proceed with business logic
}
```

### Token rotation on refresh

```java
@Transactional
public AuthTokens refresh(String rawRefreshToken) {
    var tokenHash = hashToken(rawRefreshToken);

    // SELECT FOR UPDATE prevents concurrent refresh with same token
    var stored = refreshTokenRepository.findByTokenHashForUpdate(tokenHash)
        .orElseThrow(() -> new InvalidTokenException("Refresh token not found"));

    if (stored.getRevokedAt() != null) {
        // Token reuse detected — revoke all tokens for this user (security measure)
        refreshTokenRepository.revokeAllForUser(stored.getUserId());
        throw new TokenReusedException("Refresh token already used");
    }

    if (stored.getExpiresAt().isBefore(Instant.now())) {
        throw new InvalidTokenException("Refresh token expired");
    }

    // Revoke old token
    stored.setRevokedAt(Instant.now());

    // Issue new refresh token
    var newRawToken = UUID.randomUUID().toString();
    var newToken = new RefreshTokenJpaEntity();
    newToken.setId(UUID.randomUUID());
    newToken.setUserId(stored.getUserId());
    newToken.setTokenHash(hashToken(newRawToken));
    newToken.setExpiresAt(Instant.now().plus(Duration.ofDays(7)));
    refreshTokenRepository.save(newToken);

    // Issue new access token
    var user = userAccountRepository.findById(stored.getUserId()).orElseThrow();
    var accessToken = jwtService.issueAccessToken(user.getId(), user.getEmail(),
        UserRole.valueOf(user.getRole()));

    return new AuthTokens(accessToken, newRawToken);
}
```

---

## 9. Migration Path to Microservices

### Phase 0 (V1) — Modular Monolith with Spring Modulith

All modules run in a single process. Spring Modulith `@ApplicationModule` annotations are added to each module's `package-info.java`. Spring Modulith's `ApplicationModuleTest` verifies that no module has undeclared dependencies on another module's internals. This is tested in CI, not at runtime.

```java
// com/pms/metering/package-info.java
@ApplicationModule(
    allowedDependencies = {"property", "filestorage", "shared"}
)
package com.pms.metering;
```

The schema-per-module design in PostgreSQL means each module's tables are already isolated. Extracting a module means pointing its Flyway migrations at a new database instance — no schema migration needed.

### Extraction sequence

**Phase 1: Extract IdentityModule → IdentityService**

IdentityModule has zero incoming dependencies (no other module calls it, they only read the JWT claims). It is the correct first extraction.

Steps:
1. Deploy IdentityService as a standalone Spring Boot application with the `identity` schema.
2. Configure Spring Cloud Gateway to route `/api/v1/auth/**` to IdentityService.
3. Distribute the RS256 public key to all remaining modules (they validate JWTs locally — no call to IdentityService for token verification).
4. Remove `IdentityModule` from the monolith.

The RS256 asymmetric signature design pays off here: other services never need to call the identity service to validate a token.

**Phase 2: Extract FileStorageModule → StorageService**

FileStorageModule is stateless from the application logic perspective (all state is in S3 + one DB table). Extraction steps:
1. Deploy StorageService with the `filestorage` schema.
2. Replace `FileStorageService` interface calls in other modules with HTTP client calls (use `WebClient` or Feign) to StorageService.
3. Route `/api/v1/files/**` to StorageService via gateway.

**Phase 3: Extract ProfitabilityModule → ProfitabilityService**

Currently ProfitabilityModule calls other modules synchronously. When extracted, this becomes a problem: it cannot synchronously call MeteringService, FixedCostService, and ContractService in a single user-facing request without introducing service-to-service HTTP calls (latency chains).

Two options:
- Option A (simple): Keep synchronous HTTP calls. ProfitabilityService calls MeteringService, FixedCostService, ContractService via REST. Add resilience with circuit breakers (Resilience4j). Acceptable at V1 scale.
- Option B (event-driven): ProfitabilityService maintains a local read model built from domain events. `MeterReadingRecorded`, `TariffCreated`, `ContractCreated`, `FixedCostPeriodStarted` events flow into ProfitabilityService via Kafka and update a pre-computed snapshot. Profitability queries are then served from the local snapshot. Higher complexity, but eliminates synchronous dependencies.

**Recommendation:** Start with Option A (synchronous HTTP), migrate to Option B only if latency becomes unacceptable.

**Phase 4: Extract remaining modules**

```
MeteringService         (MeteringModule)
FixedCostService        (FixedCostModule)
OccupancyService        (OccupancyModule)
ContractService         (ContractModule)
PropertyService         (PropertyModule)
AuditService            (AuditModule)
```

The `ApplicationEventPublisher` → Kafka swap is the key enabler. Each module that publishes events replaces `outboxRepository.save(outboxEntry)` with a Kafka producer call inside the transaction (via Kafka transactions). Or retains the outbox pattern with the OutboxProcessor publishing to Kafka instead of the in-process bus.

### Service-to-service communication

| Pattern | When to use |
|---------|-------------|
| Feign client (Spring Cloud OpenFeign) | Synchronous read queries between services (e.g., ProfitabilityService → MeteringService) |
| Spring Cloud Stream + Kafka | Domain events (async, fire-and-forget from publisher's perspective) |
| Spring Cloud Gateway | API routing, JWT validation at edge |

Feign client example:

```java
@FeignClient(name = "metering-service", url = "${services.metering.url}")
public interface MeteringClient {
    @GetMapping("/internal/properties/{propertyId}/utility-cost")
    UtilityCostResult getUtilityCostForPeriod(
        @PathVariable UUID propertyId,
        @RequestParam String utilityType,
        @RequestParam LocalDate from,
        @RequestParam LocalDate to
    );
}
```

The `MeteringQueryService` interface in ProfitabilityModule already abstracts this. In V1, the implementation is a direct in-process call. In V2, the implementation is the Feign client above. Zero changes to ProfitabilityService.

### Schema migration on extraction

Each module already owns its schema independently. To extract a module:
1. Create a new PostgreSQL instance (or separate database on the same instance).
2. Run the module's Flyway migrations against the new instance.
3. Copy data from the old schema to the new instance (pg_dump + restore, or application-level migration script).
4. Update the module's datasource configuration to point at the new instance.
5. Remove the module from the monolith's Flyway baseline.

No cross-schema foreign keys means no CASCADE constraints to worry about.

---

## 10. Error Handling and API Response Conventions

### Standard error response

```java
public record ErrorResponse(
    String code,
    String message,
    @Nullable Map<String, String> fieldErrors,  // null for non-validation errors
    Instant timestamp
) {
    public static ErrorResponse of(String code, String message) {
        return new ErrorResponse(code, message, null, Instant.now());
    }
}
```

### Domain exception hierarchy (sealed)

```java
public sealed abstract class DomainException extends RuntimeException
    permits ResourceNotFoundException,
            BusinessRuleViolationException,
            DuplicateResourceException,
            InvalidStateException,
            AuthenticationException,
            FileSizeLimitExceededException,
            MultiCurrencyException {

    private final String errorCode;

    protected DomainException(String errorCode, String message) {
        super(message);
        this.errorCode = errorCode;
    }

    public String getErrorCode() { return errorCode; }
}

// 404 — resource does not exist OR user has no access (see section 8)
public final class ResourceNotFoundException extends DomainException {
    public ResourceNotFoundException(String resourceType, UUID id) {
        super("RESOURCE_NOT_FOUND",
            String.format("%s with id %s not found", resourceType, id));
    }
}

// 422 — domain rule violated (e.g., reading value lower than previous)
public final class BusinessRuleViolationException extends DomainException {
    public BusinessRuleViolationException(String code, String message) {
        super(code, message);
    }
}

// 409 — resource already exists (e.g., duplicate email)
public final class DuplicateResourceException extends DomainException {
    public DuplicateResourceException(String resourceType) {
        super("DUPLICATE_" + resourceType.toUpperCase(),
            resourceType + " already exists");
    }
}

// 422 — aggregate in wrong state for the operation
public final class InvalidStateException extends DomainException {
    public InvalidStateException(String code, String message) {
        super(code, message);
    }
}
```

### Global exception handler

```java
@RestControllerAdvice
@Slf4j
public class GlobalExceptionHandler {

    @ExceptionHandler(ResourceNotFoundException.class)
    @ResponseStatus(HttpStatus.NOT_FOUND)
    public ErrorResponse handleNotFound(ResourceNotFoundException e) {
        return ErrorResponse.of(e.getErrorCode(), e.getMessage());
    }

    @ExceptionHandler({BusinessRuleViolationException.class, InvalidStateException.class,
                        FileSizeLimitExceededException.class, MultiCurrencyException.class})
    @ResponseStatus(HttpStatus.UNPROCESSABLE_ENTITY)
    public ErrorResponse handleDomainViolation(DomainException e) {
        return ErrorResponse.of(e.getErrorCode(), e.getMessage());
    }

    @ExceptionHandler(DuplicateResourceException.class)
    @ResponseStatus(HttpStatus.CONFLICT)
    public ErrorResponse handleConflict(DuplicateResourceException e) {
        return ErrorResponse.of(e.getErrorCode(), e.getMessage());
    }

    @ExceptionHandler(AuthenticationException.class)
    @ResponseStatus(HttpStatus.UNAUTHORIZED)
    public ErrorResponse handleAuth(AuthenticationException e) {
        return ErrorResponse.of(e.getErrorCode(), e.getMessage());
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    public ErrorResponse handleValidation(MethodArgumentNotValidException e) {
        var fieldErrors = e.getBindingResult()
            .getFieldErrors()
            .stream()
            .collect(Collectors.toMap(
                FieldError::getField,
                fe -> Objects.requireNonNullElse(fe.getDefaultMessage(), "invalid"),
                (a, b) -> a  // keep first error per field
            ));
        return new ErrorResponse("VALIDATION_ERROR", "Request validation failed",
            fieldErrors, Instant.now());
    }

    @ExceptionHandler(Exception.class)
    @ResponseStatus(HttpStatus.INTERNAL_SERVER_ERROR)
    public ErrorResponse handleUnexpected(Exception e) {
        log.error("Unexpected error", e);
        return ErrorResponse.of("INTERNAL_ERROR", "An unexpected error occurred");
    }
}
```

### HTTP status mapping table

| Exception type | HTTP Status | Notes |
|----------------|-------------|-------|
| `ResourceNotFoundException` | 404 | Also returned for ownership failures (no 403) |
| `BusinessRuleViolationException` | 422 | Domain invariant violated |
| `InvalidStateException` | 422 | Wrong aggregate state |
| `FileSizeLimitExceededException` | 422 | |
| `MultiCurrencyException` | 422 | A-11 TBD |
| `DuplicateResourceException` | 409 | |
| `AuthenticationException` | 401 | Bad credentials, expired token |
| `MethodArgumentNotValidException` | 400 | Jakarta Validation failures |
| `Exception` (unexpected) | 500 | |

---

## 11. Build Configuration

### pom.xml

```xml
<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0
         http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>

    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>
        <version>3.3.4</version>
        <relativePath/>
    </parent>

    <groupId>com.pms</groupId>
    <artifactId>pms-backend</artifactId>
    <version>0.1.0-SNAPSHOT</version>
    <packaging>jar</packaging>

    <properties>
        <java.version>21</java.version>
        <nimbus-jose-jwt.version>9.40</nimbus-jose-jwt.version>
        <aws-sdk.version>2.26.29</aws-sdk.version>
        <archunit.version>1.3.0</archunit.version>
        <testcontainers.version>1.20.1</testcontainers.version>
        <mapstruct.version>1.6.2</mapstruct.version>
        <spring-modulith.version>1.2.3</spring-modulith.version>
    </properties>

    <dependencies>

        <!-- ===== Core Spring Boot ===== -->
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>

        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-security</artifactId>
        </dependency>

        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-data-jpa</artifactId>
        </dependency>

        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-validation</artifactId>
        </dependency>

        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-actuator</artifactId>
        </dependency>

        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-mail</artifactId>
        </dependency>

        <!-- ===== Spring Modulith ===== -->
        <dependency>
            <groupId>org.springframework.experimental</groupId>
            <artifactId>spring-modulith-core</artifactId>
            <version>${spring-modulith.version}</version>
        </dependency>

        <!-- Virtual threads support is built into Spring Boot 3.2+ -->
        <!-- Enabled via spring.threads.virtual.enabled=true in application.yml -->

        <!-- ===== Database ===== -->
        <dependency>
            <groupId>org.postgresql</groupId>
            <artifactId>postgresql</artifactId>
            <version>42.7.3</version>
        </dependency>

        <dependency>
            <groupId>org.flywaydb</groupId>
            <artifactId>flyway-core</artifactId>
            <!-- Version managed by Spring Boot BOM -->
        </dependency>

        <dependency>
            <groupId>org.flywaydb</groupId>
            <artifactId>flyway-database-postgresql</artifactId>
            <!-- Version managed by Spring Boot BOM -->
        </dependency>

        <!-- ===== JWT ===== -->
        <dependency>
            <groupId>com.nimbusds</groupId>
            <artifactId>nimbus-jose-jwt</artifactId>
            <version>${nimbus-jose-jwt.version}</version>
        </dependency>

        <!-- ===== AWS SDK v2 ===== -->
        <dependency>
            <groupId>software.amazon.awssdk</groupId>
            <artifactId>s3</artifactId>
            <version>${aws-sdk.version}</version>
        </dependency>

        <dependency>
            <groupId>software.amazon.awssdk</groupId>
            <artifactId>sts</artifactId>
            <version>${aws-sdk.version}</version>
        </dependency>

        <!-- ===== DTO Mapping ===== -->
        <!--
            MapStruct is chosen over Lombok @Builder for DTO mapping because:
            1. Type-safe compile-time mapping between JPA entity and domain object
            2. Explicit mapping methods are visible and testable
            3. Lombok @Builder is fine for single-class construction,
               but MapStruct handles cross-type mapping cleanly.
            Both MapStruct and Lombok can coexist; see annotation processor ordering below.
        -->
        <dependency>
            <groupId>org.mapstruct</groupId>
            <artifactId>mapstruct</artifactId>
            <version>${mapstruct.version}</version>
        </dependency>

        <!-- Lombok — constructor generation, @Slf4j, @RequiredArgsConstructor -->
        <dependency>
            <groupId>org.projectlombok</groupId>
            <artifactId>lombok</artifactId>
            <optional>true</optional>
        </dependency>

        <!-- ===== Monitoring ===== -->
        <dependency>
            <groupId>io.micrometer</groupId>
            <artifactId>micrometer-registry-prometheus</artifactId>
        </dependency>

        <!-- ===== Testing ===== -->
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-test</artifactId>
            <scope>test</scope>
            <!-- Includes: JUnit 5, Mockito, MockMvc, AssertJ, Hamcrest -->
        </dependency>

        <dependency>
            <groupId>org.springframework.security</groupId>
            <artifactId>spring-security-test</artifactId>
            <scope>test</scope>
        </dependency>

        <dependency>
            <groupId>org.testcontainers</groupId>
            <artifactId>junit-jupiter</artifactId>
            <version>${testcontainers.version}</version>
            <scope>test</scope>
        </dependency>

        <dependency>
            <groupId>org.testcontainers</groupId>
            <artifactId>postgresql</artifactId>
            <version>${testcontainers.version}</version>
            <scope>test</scope>
        </dependency>

        <dependency>
            <groupId>org.testcontainers</groupId>
            <artifactId>minio</artifactId>
            <version>${testcontainers.version}</version>
            <scope>test</scope>
        </dependency>

        <dependency>
            <groupId>io.rest-assured</groupId>
            <artifactId>rest-assured</artifactId>
            <scope>test</scope>
        </dependency>

        <dependency>
            <groupId>com.tngtech.archunit</groupId>
            <artifactId>archunit-junit5</artifactId>
            <version>${archunit.version}</version>
            <scope>test</scope>
        </dependency>

        <dependency>
            <groupId>org.springframework.experimental</groupId>
            <artifactId>spring-modulith-test</artifactId>
            <version>${spring-modulith.version}</version>
            <scope>test</scope>
        </dependency>

    </dependencies>

    <build>
        <plugins>
            <plugin>
                <groupId>org.springframework.boot</groupId>
                <artifactId>spring-boot-maven-plugin</artifactId>
                <configuration>
                    <excludes>
                        <exclude>
                            <groupId>org.projectlombok</groupId>
                            <artifactId>lombok</artifactId>
                        </exclude>
                    </excludes>
                </configuration>
            </plugin>

            <plugin>
                <groupId>org.apache.maven.plugins</groupId>
                <artifactId>maven-compiler-plugin</artifactId>
                <configuration>
                    <release>21</release>
                    <annotationProcessorPaths>
                        <!-- Lombok must come before MapStruct -->
                        <path>
                            <groupId>org.projectlombok</groupId>
                            <artifactId>lombok</artifactId>
                        </path>
                        <path>
                            <groupId>org.mapstruct</groupId>
                            <artifactId>mapstruct-processor</artifactId>
                            <version>${mapstruct.version}</version>
                        </path>
                    </annotationProcessorPaths>
                    <compilerArgs>
                        <arg>-Amapstruct.defaultComponentModel=spring</arg>
                    </compilerArgs>
                </configuration>
            </plugin>

            <plugin>
                <groupId>org.flywaydb</groupId>
                <artifactId>flyway-maven-plugin</artifactId>
                <configuration>
                    <url>jdbc:postgresql://localhost:5432/pms</url>
                    <user>pms</user>
                    <password>${env.DB_PASSWORD}</password>
                </configuration>
            </plugin>
        </plugins>
    </build>

</project>
```

### application.yml (base)

```yaml
spring:
  application:
    name: pms-backend
  threads:
    virtual:
      enabled: true  # Project Loom — virtual threads for all @Async and Tomcat threads

  datasource:
    url: jdbc:postgresql://${DB_HOST:localhost}:${DB_PORT:5432}/${DB_NAME:pms}
    username: ${DB_USER:pms}
    password: ${DB_PASSWORD}
    hikari:
      maximum-pool-size: 20
      minimum-idle: 5
      connection-timeout: 30000

  jpa:
    hibernate:
      ddl-auto: validate  # Flyway owns schema creation; Hibernate only validates
    show-sql: false
    properties:
      hibernate:
        dialect: org.hibernate.dialect.PostgreSQLDialect
        default_schema: shared  # override per-entity with @Table(schema = "...")
        format_sql: true
        jdbc:
          time_zone: UTC

  flyway:
    enabled: true
    locations:
      - classpath:db/migration/shared
      - classpath:db/migration/identity
      - classpath:db/migration/property
      - classpath:db/migration/metering
      - classpath:db/migration/fixedcost
      - classpath:db/migration/occupancy
      - classpath:db/migration/contract
      - classpath:db/migration/filestorage
      - classpath:db/migration/audit
    schemas:
      - shared
      - identity
      - property
      - metering
      - fixedcost
      - occupancy
      - contract
      - filestorage
      - audit

  mail:
    host: ${SMTP_HOST:localhost}
    port: ${SMTP_PORT:587}
    username: ${SMTP_USER:}
    password: ${SMTP_PASSWORD:}
    properties:
      mail.smtp.auth: true
      mail.smtp.starttls.enable: true

pms:
  jwt:
    private-key-pem: ${PMS_JWT_PRIVATE_KEY}
    public-key-pem: ${PMS_JWT_PUBLIC_KEY}
  storage:
    bucket: ${S3_BUCKET:pms-dev}
    region: ${S3_REGION:us-east-1}

management:
  endpoints:
    web:
      exposure:
        include: health,info,prometheus
  endpoint:
    health:
      show-details: when-authorized
```

---

## 12. Observability

### Health checks

Spring Boot Actuator exposes `/actuator/health` with automatic checks for:
- PostgreSQL connectivity (via Spring Data JPA datasource health indicator)
- S3 connectivity (custom `HealthIndicator` bean)
- Disk space (built-in)

```java
@Component
public class S3HealthIndicator implements HealthIndicator {

    private final S3Client s3Client;
    private final String bucket;

    @Override
    public Health health() {
        try {
            s3Client.headBucket(r -> r.bucket(bucket));
            return Health.up().withDetail("bucket", bucket).build();
        } catch (Exception e) {
            return Health.down().withDetail("error", e.getMessage()).build();
        }
    }
}
```

### Metrics

Micrometer with Prometheus registry. Key custom metrics:

| Metric name | Type | Description |
|-------------|------|-------------|
| `pms.meter.readings.recorded` | Counter | Readings recorded per utilityType |
| `pms.contracts.created` | Counter | Contracts created |
| `pms.profitability.calculation.duration` | Timer | Time to compute ProfitabilityReport |
| `pms.outbox.pending.count` | Gauge | Unprocessed outbox entries |
| `pms.outbox.processing.duration` | Timer | OutboxProcessor cycle duration |
| `pms.files.upload.initiated` | Counter | Pre-signed URLs generated |
| `pms.files.orphaned` | Counter | Files marked orphaned by cleanup job |

All business metrics use `MeterRegistry` injected via constructor. Tag with `propertyId` is avoided — too high cardinality. Tag with `utilityType`, `status`, `role` where useful.

### Structured logging

All log output in JSON format in production (`logback-spring.xml` with `JsonEncoder`). Every log entry includes:
- `traceId` — MDC propagated from Spring Security context or generated per request
- `userId` — from SecurityContext
- `requestId` — from incoming `X-Request-ID` header or generated

```java
@Component
public class MdcLoggingFilter extends OncePerRequestFilter {
    @Override
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res,
                                    FilterChain chain) throws ServletException, IOException {
        var requestId = Optional.ofNullable(req.getHeader("X-Request-ID"))
            .orElse(UUID.randomUUID().toString());
        MDC.put("requestId", requestId);
        res.setHeader("X-Request-ID", requestId);
        try {
            chain.doFilter(req, res);
        } finally {
            MDC.clear();
        }
    }
}
```

### Distributed tracing

Micrometer Tracing with OpenTelemetry exporter. Dependency added in V1, configured to export to a local Jaeger instance in dev (`application-dev.yml`). In V2, exports to AWS X-Ray or Grafana Tempo. TraceId and SpanId are automatically included in JSON log output by the Micrometer Tracing bridge.

---

## Open Questions (carry-forward to Phase 4)

| ID | Question | Impact | Current Status |
|----|----------|--------|----------------|
| A-02 | Pro-ration formula for partial contract months | ContractQueryService income calculation | TBD — recommend actual calendar days / days in month |
| A-03 | Tariff gap handling (readings with no tariff covering their period) | `UtilityCostCalculationService` | TBD — V1 recommendation: warn, include zero-cost segment, add `warnings` array to `UtilityCostResult` |
| A-09 | Property soft-delete with active meters/tenants | `PropertySoftDeleted` event consumer in MeteringModule | TBD — V1 recommendation: block deletion (return 422 `PROPERTY_HAS_ACTIVE_METERS`) |
| A-10 | ADMIN write access scope | `PropertyAuthorizationService`, all service methods | TBD — V1 recommendation: ADMIN read-only across all properties |
| A-11 | Multi-currency mixing within one property | `ProfitabilityService.calculateProfitability()` | TBD — V1: throws `MultiCurrencyException` (422) if currencies differ across cost types on same property |

---

*End of Phase 3 Backend Architecture Document*

*Next phase: Phase 4 — Database Schema detailed design and Flyway migration scripts*
