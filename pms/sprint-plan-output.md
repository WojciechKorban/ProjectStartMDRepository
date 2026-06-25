# PMS Sprint Implementation Plan

**Version:** 1.0
**Date:** 2026-03-17
**Authority:** Synthesised from Phase 1–11 outputs. Phase 11 is the authoritative source; Phase 10 Code Reviewer fixes are incorporated without exception.
**Team size:** 2 developers
**Sprint duration:** 2 weeks each
**Total sprints:** 18 (Sprints 1–12 = MVP, Sprints 13–18 = Post-MVP)

---

## Table of Contents

1. [Sprint 1 — Foundation](#sprint-1)
2. [Sprint 2 — Identity: Registration + Email Verification](#sprint-2)
3. [Sprint 3 — Identity: Login + JWT + Refresh Tokens](#sprint-3)
4. [Sprint 4 — Property Module](#sprint-4)
5. [Sprint 5 — Metering: Meter Chains + Meter Installation](#sprint-5)
6. [Sprint 6 — Metering: Readings + Meter Replacement](#sprint-6)
7. [Sprint 7 — File Storage Module](#sprint-7)
8. [Sprint 8 — Utility Tariffs + Fixed Costs + Rate Limiting](#sprint-8)
9. [Sprint 9 — Occupancy + Tenants + Contracts](#sprint-9)
10. [Sprint 10 — Profitability Calculation Engine (MVP Milestone)](#sprint-10)
11. [Sprint 11 — Security Hardening](#sprint-11)
12. [Sprint 12 — Observability + Production Readiness](#sprint-12)
13. [Sprint 13 — Notifications + Audit Log](#sprint-13)
14. [Sprint 14 — Reporting + Data Export](#sprint-14)
15. [Sprint 15 — Admin Panel + User Management](#sprint-15)
16. [Sprint 16 — Performance Testing + Optimisation](#sprint-16)
17. [Sprints 17–18 — Identity Microservice Extraction](#sprints-17-18)
18. [Appendix A — AbstractIntegrationTest Base Class](#appendix-a)
19. [Appendix B — Complete docker-compose.yml](#appendix-b)
20. [Appendix C — GitHub Actions CI Pipeline](#appendix-c)
21. [Appendix D — Testing Pyramid Summary](#appendix-d)
22. [Appendix E — MVP Definition](#appendix-e)

---

## Assumptions and Resolved Open Questions

All open questions from Phase 1 are resolved per Phase 11 Section 1.3. The decisions that directly affect sprint planning are:

- **A-02 (pro-ration):** Actual calendar days. `dailyRate = monthlyAmount / daysInMonth(month)`.
- **A-03 (tariff gap):** WARN, not error. `DataQuality.TARIFF_GAP_DETECTED`; cost for gap = 0 with explicit warning.
- **A-06 (multiple contracts):** Allowed. Income summed additively.
- **A-09 (property deletion with active deps):** BLOCK with 409 `PROPERTY_HAS_ACTIVE_DEPENDENCIES`.
- **A-10 (ADMIN write):** READ-ONLY in V1.
- **A-11 (multi-currency):** BLOCKED within one property. `CurrencyMismatchException` at calculation time.
- **Password hashing:** Argon2id (`Argon2PasswordEncoder(65536, 3, 1, 32, 64)`). All BCrypt references from Phase 5 are superseded by Phase 11 Section 1.2 (WP-11 fix).
- **Refresh token TTL:** 7 days (WP-16 fix).
- **Build tool:** The prompt specifies Gradle (Kotlin DSL). Phase 11 Table lists Maven. This sprint plan uses **Gradle with Kotlin DSL** per the technology constraints given in the prompt. All `./gradlew` commands are used throughout.

---

## Sprint 1 — Foundation {#sprint-1}

### 1. Sprint Goal

Working project skeleton with CI pipeline, Docker Compose local environment, Flyway baseline migrations, and shared kernel value objects tested and green.

### 2. Features to Implement

- Gradle multi-module project structure with Kotlin DSL (`build.gradle.kts`)
- Base `PmsApplication` Spring Boot entry point
- Docker Compose environment: PostgreSQL 16, Redis 7, MinIO, MailHog
- Flyway schema baseline: all 8 PostgreSQL schemas + shared infrastructure tables
- Shared kernel: `Money`, `PreciseAmount`, `CalculationScale`, `DateRange`, `AggregateRoot`, `DomainEvent`, `DomainException`
- `OutboxEntry` JPA entity with SKIP LOCKED repository query
- `AbstractIntegrationTest` base class with Testcontainers (PostgreSQL + Redis + MinIO)
- `AbstractRepositoryTest` base class for `@DataJpaTest` slices (PostgreSQL only)
- GitHub Actions CI pipeline: separate unit-test and integration-test jobs

### 3. Spring Boot Components to Create

```
com.pms.PmsApplication                                    @SpringBootApplication
com.pms.shared.domain.AggregateRoot                       abstract class, @MappedSuperclass
com.pms.shared.domain.DomainEvent                         sealed interface
com.pms.shared.domain.DomainException                     abstract class extends RuntimeException
com.pms.shared.domain.money.Money                         Java record
com.pms.shared.domain.money.PreciseAmount                 Java record
com.pms.shared.domain.money.CalculationScale              final class (constants only)
com.pms.shared.domain.money.CurrencyMismatchException     class extends DomainException
com.pms.shared.domain.DateRange                           Java record
com.pms.shared.infrastructure.outbox.OutboxEntry          @Entity, schema="shared", table="outbox_events"
com.pms.shared.infrastructure.outbox.OutboxRepository     JpaRepository<OutboxEntry, UUID>
com.pms.shared.infrastructure.outbox.OutboxStatus         enum PENDING, SENT, FAILED
com.pms.shared.infrastructure.config.JpaConfig            @Configuration, schema search path
com.pms.shared.infrastructure.config.FlywayConfig         @Configuration, default-schema=shared
com.pms.shared.web.GlobalExceptionHandler                  @RestControllerAdvice, RFC 7807 ProblemDetail
```

`OutboxRepository` native query (SKIP LOCKED — correct boundary, not inside outer `@Transactional`):

```java
@Query(value = """
    SELECT * FROM shared.outbox_events
    WHERE status = 'PENDING'
      AND (next_retry_at IS NULL OR next_retry_at <= NOW())
    ORDER BY created_at ASC
    LIMIT :limit
    FOR UPDATE SKIP LOCKED
    """, nativeQuery = true)
List<OutboxEntry> findDispatchableForUpdate(@Param("limit") int limit);
```

Note: this query is only called from `OutboxEventProcessor.processOne()` which carries `@Transactional(propagation = REQUIRES_NEW)`. The SKIP LOCKED semantics are correct at the per-event transaction boundary per WP-01 and WP-02 fixes.

### 4. Database Migrations

```
V001__bootstrap_extensions.sql   — CREATE EXTENSION btree_gist; shared.set_updated_at() trigger function
V002__create_all_schemas.sql     — CREATE SCHEMA IF NOT EXISTS for: identity, property, metering,
                                   fixed_cost, occupancy, contract, profitability, shared
V003__create_shared_tables.sql   — shared.outbox_events, shared.processed_events, shared.audit_log,
                                   shared.flyway_schema_history (Flyway default-schema config)
```

`shared.outbox_events` DDL (V003):

```sql
CREATE TABLE shared.outbox_events (
    id             UUID         NOT NULL DEFAULT gen_random_uuid(),
    event_type     VARCHAR(100) NOT NULL,
    event_version  INT          NOT NULL DEFAULT 1,
    aggregate_id   UUID         NOT NULL,
    aggregate_type VARCHAR(100) NOT NULL,
    source_module  VARCHAR(50)  NOT NULL,
    payload        JSONB        NOT NULL,
    status         VARCHAR(20)  NOT NULL DEFAULT 'PENDING',
    trace_context  JSONB        NULL,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    processed_at   TIMESTAMPTZ  NULL,
    failed_at      TIMESTAMPTZ  NULL,
    next_retry_at  TIMESTAMPTZ  NULL,
    retry_count    INT          NOT NULL DEFAULT 0,
    last_error     TEXT         NULL,

    CONSTRAINT pk_outbox_events  PRIMARY KEY (id),
    CONSTRAINT ck_outbox_status  CHECK (status IN ('PENDING','SENT','FAILED'))
);

CREATE INDEX ix_outbox_pending ON shared.outbox_events (created_at)
    WHERE status = 'PENDING';
```

`shared.processed_events` DDL (V003):

```sql
CREATE TABLE shared.processed_events (
    idempotency_key  VARCHAR(200) NOT NULL,
    consumer_name    VARCHAR(100) NOT NULL,
    processed_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_processed_events PRIMARY KEY (idempotency_key, consumer_name)
);
```

`shared.audit_log` DDL (V003):

```sql
CREATE TABLE shared.audit_log (
    id             UUID         NOT NULL DEFAULT gen_random_uuid(),
    event_type     VARCHAR(100) NOT NULL,
    aggregate_type VARCHAR(100) NOT NULL,
    aggregate_id   UUID         NOT NULL,
    actor_user_id  UUID         NULL,
    ip_address     VARCHAR(45)  NULL,
    payload        JSONB        NOT NULL DEFAULT '{}',
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_audit_log PRIMARY KEY (id)
);

CREATE INDEX ix_audit_log_aggregate ON shared.audit_log (aggregate_type, aggregate_id, created_at DESC);
CREATE INDEX ix_audit_log_actor     ON shared.audit_log (actor_user_id, created_at DESC)
    WHERE actor_user_id IS NOT NULL;
```

### 5. Unit Tests to Write

**`MoneyTest`** (`com.pms.shared.domain.money`):
- `add_sameCurrency_returnsSum()`
- `add_differentCurrency_throwsCurrencyMismatchException()`
- `subtract_sameCurrency_returnsDifference()`
- `subtract_differentCurrency_throwsCurrencyMismatchException()`
- `multiplyPrecise_returnsPreciseAmountAtScale6()`
- `multiplyPrecise_doesNotRoundIntermediately()`
- `scale2_roundsHalfUp()`
- `constructor_normalizesToScale2()`
- `zero_returnsZeroAmount()`
- `isZero_trueForZeroAmount()`

**`PreciseAmountTest`**:
- `toStorageMoney_roundsToScale2AtOutputBoundary()`
- `add_atScale6_noIntermediateRounding()`
- `chainedMultiplication_lowerErrorThanEarlyRounding()`

**`DateRangeTest`**:
- `overlaps_completeOverlap_returnsTrue()`
- `overlaps_noOverlap_returnsFalse()`
- `overlaps_adjacentRanges_returnsFalse()`
- `overlaps_openEndedRange_overlapsAll()`
- `contains_dateInsideRange_returnsTrue()`
- `contains_dateOnStart_returnsTrue()`
- `contains_dateOnEnd_returnsTrue()`
- `contains_dateBeforeStart_returnsFalse()`
- `constructor_startAfterEnd_throwsIllegalArgument()`
- `daysInRange_singleDay_returns1()`
- `daysInRange_fullMonth_returnsCorrectCount()`

### 6. Integration Tests to Write

**`OutboxRepositoryIntegrationTest`** (`@DataJpaTest` + Testcontainers PostgreSQL):
- `save_pendingEntry_persistedWithStatusPending()`
- `findDispatchableForUpdate_returnsPendingEntries()`
- `findDispatchableForUpdate_skipLockedSemantics_concurrentConnectionsDoNotSeeLockedRows()`
  - Scenario: connection A acquires lock; connection B runs SKIP LOCKED query; connection B result excludes locked rows
- `statusTransition_pendingToSent_persisted()`
- `statusTransition_pendingToFailed_withRetryCount_persisted()`

Testcontainers required: `PostgreSQLContainer` (shared static instance).

### 7. Docker Compose Changes

Initial `docker-compose.yml` created with four services:

```yaml
services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: pms
      POSTGRES_USER: pms
      POSTGRES_PASSWORD: pms
    ports: ["5432:5432"]
    healthcheck:
      test: ["CMD", "pg_isready", "-U", "pms"]
      interval: 5s
      timeout: 3s
      retries: 5

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s

  minio:
    image: minio/minio:latest
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: minioadmin
      MINIO_ROOT_PASSWORD: minioadmin
    ports: ["9000:9000", "9001:9001"]
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 5s

  mailhog:
    image: mailhog/mailhog:latest
    ports: ["1025:1025", "8025:8025"]
```

### 8. Definition of Done

- [ ] `./gradlew build` completes with zero compilation warnings
- [ ] `./gradlew test` — `MoneyTest`, `PreciseAmountTest`, `DateRangeTest` all green
- [ ] `./gradlew integrationTest` — `OutboxRepositoryIntegrationTest` green using Testcontainers PostgreSQL
- [ ] SKIP LOCKED concurrency test passes: two connections, one sees empty result when other holds lock
- [ ] `docker-compose up` starts all four services and all healthchecks pass
- [ ] Flyway migrations V001–V003 run on application startup without errors
- [ ] GitHub Actions pipeline runs on push: unit-tests job and integration-tests job both green
- [ ] `spring.jpa.open-in-view=false` confirmed in `application.yml`
- [ ] `server.shutdown=graceful` and `spring.lifecycle.timeout-per-shutdown-phase=30s` in `application.yml`
- [ ] `spring.flyway.default-schema=shared` in `application.yml`

### 9. MVP Milestone Marker

No milestone. Foundation sprint — no user-visible features.

---

## Sprint 2 — Identity: Registration + Email Verification {#sprint-2}

### 1. Sprint Goal

Users can register with email and password, receive a verification email via MailHog, and activate their account by verifying the token.

### 2. Features to Implement

- User registration with Argon2id password hashing (WP-11: BCrypt superseded)
- Email address normalisation (lowercase + trim)
- Email verification token generation (SHA-256 stored, 24h TTL)
- Email sending via SMTP (MailHog in dev profile)
- `UserAccount` aggregate with `@Version Long version` (WP-03 fix)
- Duplicate email detection (409, not silent)
- Rate limiting stub: 3 registrations per IP per hour (full Redis rate limiting in Sprint 8)

### 3. Spring Boot Components to Create

```
com.pms.identity.domain.UserAccount                             @Entity, aggregate root, @Version
com.pms.identity.domain.EmailVerificationToken                  @Entity
com.pms.identity.domain.PasswordResetToken                      @Entity
com.pms.identity.domain.vo.EmailAddress                         Java record, validation
com.pms.identity.domain.vo.UserRole                             enum USER, ADMIN
com.pms.identity.domain.vo.AccountStatus                        enum PENDING_VERIFICATION, ACTIVE, SUSPENDED
com.pms.identity.domain.event.UserRegistered                    record implements DomainEvent
com.pms.identity.domain.event.EmailVerified                     record implements DomainEvent
com.pms.identity.application.IdentityApplicationService         @Service
com.pms.identity.application.dto.RegisterRequest                Java record, @NotBlank @Email @Size
com.pms.identity.application.dto.VerifyEmailRequest             Java record
com.pms.identity.application.dto.UserSummaryResponse            Java record
com.pms.identity.infrastructure.persistence.UserAccountRepository           JpaRepository
com.pms.identity.infrastructure.persistence.EmailVerificationTokenRepository JpaRepository
com.pms.identity.infrastructure.persistence.PasswordResetTokenRepository     JpaRepository
com.pms.identity.infrastructure.email.EmailService              interface
com.pms.identity.infrastructure.email.SmtpEmailService          @Service @Profile("!test"), Spring Mail
com.pms.identity.infrastructure.email.NoOpEmailService          @Service @Profile("test")
com.pms.identity.infrastructure.outbox.IdentityOutboxListener   @Component, @TransactionalEventListener(BEFORE_COMMIT)
com.pms.identity.api.AuthController                             @RestController, /api/v1/auth/**
```

Key implementation notes:
- `UserAccount` must carry `@Version Long version = 0L` (WP-03).
- Password hashing: `Argon2PasswordEncoder(65536, 3, 1, 32, 64)` declared as a `@Bean` in `IdentityConfig`. The encoder is injected, not constructed inline.
- Email verification token: `UUID.randomUUID().toString()` is the raw token; `sha256Hex(rawToken)` is stored. Raw token travels in email link only.
- `IdentityOutboxListener` writes `OutboxEntry` in the same transaction as the user account insert (`BEFORE_COMMIT` phase guarantees this).

### 4. Database Migrations

```
V004__create_identity_schema.sql
```

Contents: `identity.user_accounts`, `identity.refresh_tokens`, `identity.email_verification_tokens`, `identity.password_reset_tokens` with all constraints and indexes per Phase 4 Section 2.1. The `version BIGINT NOT NULL DEFAULT 0` column is present on `user_accounts` from the start (not added by a later migration).

Critical columns confirmed present from Phase 11 WP-18 fix:
- `identity.refresh_tokens`: `family_id UUID NOT NULL`, `used_at TIMESTAMPTZ NULL`

### 5. Unit Tests to Write

**`EmailAddressTest`**:
- `valid_standardFormat_accepted()`
- `valid_withPlusSuffix_accepted()`
- `invalid_missingAtSign_rejected()`
- `invalid_emptyString_rejected()`
- `normalise_uppercaseInput_lowercased()`
- `normalise_trailingWhitespace_trimmed()`

**`UserAccountTest`**:
- `register_hashesPassword_neverStoresPlaintext()`
- `register_initialStatus_isPendingVerification()`
- `verifyEmail_transitionsStatus_toActive()`
- `verifyEmail_alreadyActive_throwsDomainException()`
- `verifyEmail_expiredToken_throwsDomainException()`
- `verifyEmail_usedToken_throwsDomainException()`

**`IdentityApplicationServiceTest`** (Mockito, no Spring context):
- `register_newEmail_savesAccountAndToken_andPublishesEvent()`
- `register_duplicateEmail_throwsDuplicateEmailException()`
- `verifyEmail_validToken_activatesAccount()`
- `verifyEmail_expiredToken_throwsTokenExpiredException()`
- `verifyEmail_alreadyUsedToken_throwsTokenAlreadyUsedException()`
- `verifyEmail_tokenNotFound_throwsTokenInvalidException()`

### 6. Integration Tests to Write

**`AuthRegistrationIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `POST_register_validRequest_returns201_userInDb()`
- `POST_register_duplicateEmail_returns409_withErrorCode()`
- `POST_register_missingEmail_returns400_withFieldErrors()`
- `POST_register_passwordTooShort_returns400()`
- `POST_verifyEmail_validToken_returns200_statusActive()`
- `POST_verifyEmail_expiredToken_returns410()`
- `POST_verifyEmail_alreadyUsedToken_returns410()`
- `POST_verifyEmail_unknownToken_returns404()`
- `POST_register_passwordNotStoredAsPlaintext_verifiedInDb()` — directly queries DB, asserts password_hash does not equal submitted password
- `POST_register_outboxEntry_writtenInSameTransaction()` — asserts outbox row exists after 201

Testcontainers required: `PostgreSQLContainer`.

MailHog is available in Docker Compose for local dev verification but is NOT a Testcontainer in automated tests. Email sending is handled by `NoOpEmailService` in the `test` profile.

### 7. Docker Compose Changes

No new services added. `app` service entry added as a commented block (to be uncommented in Sprint 12). Developer runs the app from IDE pointing at Docker Compose services.

### 8. Definition of Done

- [ ] All unit tests green
- [ ] All integration tests green
- [ ] `POST /api/v1/auth/register` creates user with Argon2id hash (query DB to verify hash prefix `$argon2id`)
- [ ] `POST /api/v1/auth/verify-email` transitions status from `PENDING_VERIFICATION` to `ACTIVE`
- [ ] V004 migration runs cleanly on fresh database
- [ ] `@Version` column present on `identity.user_accounts` (verified by test asserting `version=0` after insert)
- [ ] No plaintext password in any DB column or log output (test explicitly checks)
- [ ] Outbox entry exists in `shared.outbox_events` after successful registration (integration test verifies)

### 9. MVP Milestone Marker

No milestone. Partial IAM capability.

---

## Sprint 3 — Identity: Login + JWT + Refresh Tokens {#sprint-3}

### 1. Sprint Goal

Users can log in, receive RS256-signed JWTs, and safely rotate refresh tokens with family-based theft detection. The JWT filter rejects `alg=none`, wrong issuer, and wrong audience.

### 2. Features to Implement

- RS256 JWT generation and validation (Nimbus JOSE JWT library)
- `JwtKeyConfig`: load `JWT_PRIVATE_KEY` and `JWT_PUBLIC_KEY` from PEM environment variables at startup
- Login flow: Argon2id verification + ACTIVE status gate
- JWT claims: `sub` (userId), `iss` ("pms-api"), `aud` ("pms-client"), `role`, `exp`, `iat`, `jti`
- Refresh token rotation with `family_id` (7-day TTL per WP-16)
- Token theft detection: reuse of used token revokes entire family
- `JwtAuthenticationFilter`: validates `alg==RS256` (explicit, rejects `none` and `HS256`), `iss`, `aud`, `exp`, `sub` (WP-07 fix)
- Spring Security 6 filter chain: `STATELESS`, no CSRF, no sessions
- Logout (single session), logout-all (all sessions)
- Forgot password + reset password (SHA-256 token, 1h expiry)
- `CorrelationIdFilter`: injects `X-Correlation-ID` into MDC for every request
- `PmsAuthenticationEntryPoint`: JSON 401
- `PmsAccessDeniedHandler`: JSON 403

### 3. Spring Boot Components to Create

```
com.pms.identity.domain.RefreshToken                            @Entity, child of UserAccount
com.pms.identity.domain.event.LoginSucceeded                    record implements DomainEvent
com.pms.identity.domain.event.LoginFailed                       record implements DomainEvent
com.pms.identity.domain.event.PasswordChanged                   record implements DomainEvent
com.pms.identity.domain.event.TokenTheftDetected                record implements DomainEvent
com.pms.identity.domain.event.PasswordResetRequested            record implements DomainEvent
com.pms.identity.infrastructure.jwt.JwtService                  @Service, RS256 sign + verify
com.pms.identity.infrastructure.jwt.JwtKeyConfig                @Configuration, PEM loading
com.pms.identity.infrastructure.jwt.JwtVerifier                 @Component, claim validation
com.pms.identity.application.dto.LoginRequest                   Java record
com.pms.identity.application.dto.TokenResponse                  Java record
com.pms.identity.application.dto.RefreshRequest                 Java record
com.pms.identity.application.dto.ForgotPasswordRequest          Java record
com.pms.identity.application.dto.ResetPasswordRequest           Java record
com.pms.security.JwtAuthenticationFilter                        OncePerRequestFilter
com.pms.security.SecurityConfig                                 @Configuration @EnableWebSecurity
com.pms.security.PmsUserPrincipal                               record implements UserDetails
com.pms.security.CorrelationIdFilter                            OncePerRequestFilter, @Order(HIGHEST_PRECEDENCE)
com.pms.security.PmsAuthenticationEntryPoint                    AuthenticationEntryPoint, JSON 401
com.pms.security.PmsAccessDeniedHandler                         AccessDeniedHandler, JSON 403
```

`JwtVerifier` claim validation (WP-07 fix — all four checks mandatory):

```java
// Must reject all four cases or fail the security test
if (!JWSAlgorithm.RS256.equals(header.getAlgorithm())) {
    throw new JwtValidationException("Unsupported algorithm: " + header.getAlgorithm());
}
if (!"pms-api".equals(claims.getIssuer())) {
    throw new JwtValidationException("Invalid issuer");
}
if (!claims.getAudience().contains("pms-client")) {
    throw new JwtValidationException("Invalid audience");
}
if (claims.getExpirationTime().before(new Date())) {
    throw new JwtValidationException("Token expired");
}
```

### 4. Database Migrations

No new migration. `identity.refresh_tokens` was fully defined in V004 with `family_id` and `used_at` columns (WP-18 fix already applied in Sprint 2).

`application-dev.yml` changes: add `JWT_PRIVATE_KEY` and `JWT_PUBLIC_KEY` as environment variable references. Generate a test RSA key pair for local dev and commit the public key only. Private key goes in `.env` (gitignored).

### 5. Unit Tests to Write

**`JwtServiceTest`**:
- `signAndVerify_roundTrip_subjectMatches()`
- `verify_expiredToken_throwsJwtValidationException()`
- `verify_algNone_throwsJwtValidationException()`
- `verify_algHS256_throwsJwtValidationException()`
- `verify_wrongIssuer_throwsJwtValidationException()`
- `verify_wrongAudience_throwsJwtValidationException()`
- `verify_validToken_returnsClaimsSet()`
- `verify_nullSubject_throwsJwtValidationException()`

**`RefreshTokenRotationTest`** (Mockito):
- `refresh_validToken_issuesNewPairAndRevokesOld()`
- `refresh_alreadyUsedToken_revokesEntireFamily_andThrowsTheftException()`
- `refresh_revokedToken_throwsUnauthorizedException()`
- `refresh_expiredToken_throwsUnauthorizedException()`
- `refresh_newTokenHasSameFamilyId()`

### 6. Integration Tests to Write

**`AuthLoginIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `POST_login_validCredentials_returns200_withAccessAndRefreshTokens()`
- `POST_login_unverifiedUser_returns401_ACCOUNT_NOT_VERIFIED()`
- `POST_login_wrongPassword_returns401()`
- `POST_login_unknownEmail_returns401_noEmailEnumeration()`
- `POST_refresh_validToken_returns200_newTokenPair()`
- `POST_refresh_alreadyUsedToken_returns401_TOKEN_FAMILY_COMPROMISED_andAllFamilyRevoked()`
- `POST_refresh_expiredToken_returns401()`
- `POST_logout_validToken_returns204_tokenRevoked()`
- `POST_logoutAll_returns204_allSessionsRevoked()`
- `GET_anyProtectedEndpoint_noToken_returns401()`
- `GET_anyProtectedEndpoint_expiredToken_returns401()`
- `GET_anyProtectedEndpoint_validToken_returns200()`
- `GET_anyProtectedEndpoint_algNone_returns401()`
- `POST_forgotPassword_existingEmail_returns200_tokenCreated()`
- `POST_resetPassword_validToken_returns200_passwordChanged_allSessionsRevoked()`
- `POST_resetPassword_expiredToken_returns400()`
- `POST_resetPassword_usedToken_returns400()`

Testcontainers required: `PostgreSQLContainer`.

### 7. Docker Compose Changes

Add `JWT_PRIVATE_KEY` and `JWT_PUBLIC_KEY` as environment variables in a `.env` file (gitignored). Dev RSA key pair committed to `src/test/resources/keys/` for use in tests only.

### 8. Definition of Done

- [ ] All JWT unit tests green
- [ ] All login/refresh integration tests green
- [ ] `alg=none` attack returns 401 (integration test proves it)
- [ ] Concurrent refresh token test: two simultaneous requests with same token — one succeeds, one receives 401 with `TOKEN_FAMILY_COMPROMISED`
- [ ] `SecurityConfig` uses `SessionCreationPolicy.STATELESS`
- [ ] No `HttpSession` created: integration test verifies `response.getHeader("Set-Cookie")` is null
- [ ] Forgot/reset password flow: token works once, second use returns 410
- [ ] `CorrelationIdFilter` adds `X-Correlation-ID` to all responses (integration test verifies header presence)

### 9. MVP Milestone Marker

**IAM MILESTONE:** Full authentication and session management complete.

---

## Sprint 4 — Property Module {#sprint-4}

### 1. Sprint Goal

Authenticated users can create and manage properties with full ownership isolation: a user receives 404 (not 403) when accessing another user's property.

### 2. Features to Implement

- Property CRUD (create, read, update, soft-delete)
- Equipment CRUD within a property (FR-038–040)
- `PropertyAuthorizationService`: 404-not-403 pattern for foreign resources
- `@Version Long version` on `Property` aggregate (WP-03)
- Soft-delete: `deleted_at` timestamp; default list excludes deleted properties
- Property deletion blocked if active meters or active occupancies exist (A-09 resolution)
- `@PreAuthorize("hasRole('USER')")` on all property endpoints (Spring Security method security)
- RFC 7807 `ProblemDetail` on all error responses (`spring.mvc.problemdetails.enabled=true`)

### 3. Spring Boot Components to Create

```
com.pms.property.domain.Property                                @Entity, @Version, aggregate root
com.pms.property.domain.Equipment                               @Entity, child entity
com.pms.property.domain.vo.Address                              @Embeddable
com.pms.property.domain.vo.PropertyStatus                       enum ACTIVE, SOFT_DELETED
com.pms.property.domain.event.PropertyCreated                   record implements DomainEvent
com.pms.property.domain.event.PropertyUpdated                   record implements DomainEvent
com.pms.property.domain.event.PropertySoftDeleted               record implements DomainEvent
com.pms.property.application.PropertyApplicationService         @Service
com.pms.property.application.PropertyAuthorizationService       @Service
com.pms.property.application.dto.CreatePropertyRequest          Java record
com.pms.property.application.dto.UpdatePropertyRequest          Java record
com.pms.property.application.dto.PropertyResponse               Java record
com.pms.property.application.dto.CreateEquipmentRequest         Java record
com.pms.property.application.dto.EquipmentResponse              Java record
com.pms.property.infrastructure.persistence.PropertyRepository  JpaRepository
com.pms.property.infrastructure.persistence.EquipmentRepository JpaRepository
com.pms.property.infrastructure.outbox.PropertyOutboxListener   @Component, @TransactionalEventListener(BEFORE_COMMIT)
com.pms.property.api.PropertyController                         @RestController, /api/v1/properties/**
com.pms.property.api.EquipmentController                        @RestController, nested under /properties/{id}/equipment
com.pms.shared.exception.ResourceNotFoundException              extends DomainException, HTTP 404
com.pms.shared.exception.ConflictException                      extends DomainException, HTTP 409
```

`PropertyAuthorizationService.verifyOwnership()`:

```java
public Property verifyOwnership(UUID propertyId, UUID ownerUserId) {
    return propertyRepository
        .findByIdAndOwnerUserIdAndDeletedAtIsNull(propertyId, ownerUserId)
        .orElseThrow(() -> new ResourceNotFoundException("Property", propertyId));
    // Throws 404 whether property does not exist OR belongs to another user.
    // Never 403. Prevents IDOR enumeration.
}
```

`GlobalExceptionHandler` additions:
- `ResourceNotFoundException` → 404 ProblemDetail
- `ConflictException` → 409 ProblemDetail
- `ObjectOptimisticLockingFailureException` → 409 ProblemDetail with code `CONCURRENT_MODIFICATION` (WP-03 fix)

### 4. Database Migrations

```
V005__create_property_schema.sql
```

Contents: `property.properties` (with `version BIGINT NOT NULL DEFAULT 0`) and `property.equipment`, all constraints, indexes per Phase 4 Section 2.2.

### 5. Unit Tests to Write

**`PropertyTest`**:
- `softDelete_setsDeletedAt_andChangesStatus()`
- `softDelete_alreadyDeleted_throwsDomainException()`
- `addEquipment_addsToCollection()`
- `softDeleteEquipment_setsDeletedAt()`
- `updateName_emptyName_throwsDomainException()`

**`PropertyAuthorizationServiceTest`** (Mockito):
- `verifyOwnership_ownedProperty_returnsProperty()`
- `verifyOwnership_foreignProperty_throwsResourceNotFoundException()`
- `verifyOwnership_softDeletedProperty_throwsResourceNotFoundException()`
- `verifyOwnership_nonExistentProperty_throwsResourceNotFoundException()`

**`PropertyApplicationServiceTest`** (Mockito):
- `createProperty_validRequest_savesAndPublishesEvent()`
- `updateProperty_verifiedOwner_updatesFields()`
- `deleteProperty_noActiveDeps_softDeletes()`
- `deleteProperty_activeMeterExists_throws409()`
- `deleteProperty_activeOccupancyExists_throws409()`

### 6. Integration Tests to Write

**`PropertyApiIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `POST_properties_authenticated_returns201_withPropertyId()`
- `GET_properties_returnsOnlyOwnProperties_notOtherUsers()`
- `GET_properties_softDeletedExcludedByDefault()`
- `GET_properties_includeDeletedParam_includesSoftDeleted()`
- `GET_property_foreignPropertyId_returns404_not403()`
- `PUT_property_validUpdate_returns200_updatedFields()`
- `PUT_property_foreignProperty_returns404()`
- `DELETE_property_noActiveDeps_returns204_softDeleted()`
- `DELETE_property_softDeletedAgain_returns404()`
- `PUT_property_concurrentUpdate_returns409_CONCURRENT_MODIFICATION()`
  - Two threads load same property, both update, second save returns 409
- `POST_equipment_validRequest_returns201()`
- `GET_equipment_returnsOnlyPropertyEquipment()`
- `PUT_equipment_validUpdate_returns200()`
- `DELETE_equipment_returns204_softDeleted()`
- `DELETE_equipment_foreignProperty_returns404()`

Testcontainers required: `PostgreSQLContainer`.

### 7. Docker Compose Changes

No new services. Application continues to run from IDE.

### 8. Definition of Done

- [ ] USER A cannot access USER B's property: returns 404 not 403 (integration test proves it)
- [ ] `@Version` on `Property` entity: concurrent update test returns 409 with ProblemDetail
- [ ] Soft-deleted properties invisible in default list
- [ ] RFC 7807 ProblemDetail format on all 4xx and 5xx responses
- [ ] Equipment CRUD fully functional including ownership enforcement
- [ ] Property deletion blocked with 409 if active meters or occupancies exist
- [ ] V005 migration runs cleanly
- [ ] `spring.mvc.problemdetails.enabled=true` set in `application.yml`
- [ ] All endpoints annotated with `@PreAuthorize("hasRole('USER')")`

### 9. MVP Milestone Marker

No milestone. Property management complete.

---

## Sprint 5 — Metering: Meter Chains + Meter Installation {#sprint-5}

### 1. Sprint Goal

Properties have meter chains for each utility type and meters can be installed with atomic initial readings, enforcing the single-active-meter-per-chain invariant.

### 2. Features to Implement

- `MeterChain` creation: one per utility type per property (duplicate utility type on same property = 409)
- First meter installation with initial reading (atomic: chain + meter + reading in one `@Transactional`)
- `@Version Long version` on `MeterChain` aggregate (WP-03)
- `SELECT FOR UPDATE` on MeterChain before any state-changing operation (SP-08)
- `MeterReading` entity annotated `@Immutable` (WP-05 fix)
- `cascade = {PERSIST, MERGE}` + `orphanRemoval = false` on MeterChain → MeterReading (WP-05 fix)
- `ReadingValue` value object: validates non-negative, max 6 decimal places

### 3. Spring Boot Components to Create

```
com.pms.metering.domain.MeterChain                              @Entity, @Version, aggregate root
com.pms.metering.domain.Meter                                   @Entity, immutable lifecycle fields after retirement
com.pms.metering.domain.MeterReading                            @Entity, @Immutable (Hibernate)
com.pms.metering.domain.vo.UtilityType                          enum ELECTRICITY, GAS, COLD_WATER, HOT_WATER, HEAT, OTHER
com.pms.metering.domain.vo.MeterStatus                          enum ACTIVE, RETIRED
com.pms.metering.domain.vo.ReadingValue                         Java record, BigDecimal, validation
com.pms.metering.domain.event.MeterChainCreated                 record implements DomainEvent
com.pms.metering.domain.event.MeterInstalled                    record implements DomainEvent
com.pms.metering.domain.event.MeterReadingRecorded              record implements DomainEvent
com.pms.metering.application.MeteringApplicationService         @Service, @Transactional
com.pms.metering.application.MeteringQueryService               @Service (public interface for cross-module calls)
com.pms.metering.application.dto.CreateMeterChainRequest        Java record
com.pms.metering.application.dto.MeterChainResponse             Java record
com.pms.metering.application.dto.MeterResponse                  Java record
com.pms.metering.application.dto.MeterReadingResponse           Java record
com.pms.metering.infrastructure.persistence.MeterChainRepository    JpaRepository, SELECT FOR UPDATE query
com.pms.metering.infrastructure.persistence.MeterRepository         JpaRepository
com.pms.metering.infrastructure.persistence.MeterReadingRepository  JpaRepository, no update/delete methods
com.pms.metering.infrastructure.outbox.MeteringOutboxListener        @Component, @TransactionalEventListener(BEFORE_COMMIT)
com.pms.metering.api.MeterChainController                       @RestController, /api/v1/properties/{id}/meter-chains
com.pms.metering.api.MeterController                            @RestController, /api/v1/meter-chains/{id}/meters
```

`MeterChainRepository` — locking query:

```java
@Query(value = "SELECT * FROM metering.meter_chains WHERE id = :id FOR UPDATE",
       nativeQuery = true)
Optional<MeterChain> findByIdForUpdate(@Param("id") UUID id);
```

`MeterReading` cascade configuration (WP-05 fix):

```java
// In MeterChain JPA entity
@OneToMany(mappedBy = "meterChain",
           cascade = {CascadeType.PERSIST, CascadeType.MERGE},
           orphanRemoval = false,
           fetch = FetchType.LAZY)
private List<MeterReading> readings = new ArrayList<>();
```

### 4. Database Migrations

```
V006__create_metering_schema.sql
```

Contents: `metering.meter_chains` (with `version BIGINT NOT NULL DEFAULT 0`), `metering.meters`, `metering.meter_readings` (with `@Immutable` note in comment), all indexes per Phase 4 Section 2.3. The `meter_readings` table has no `UPDATE` or `DELETE` triggers — the DDL comment states "NEVER updated or deleted after creation."

### 5. Unit Tests to Write

**`ReadingValueTest`**:
- `valid_positiveValue_accepted()`
- `valid_zeroValue_accepted()`
- `invalid_negativeValue_rejected()`
- `invalid_moreThan6DecimalPlaces_rejected()`
- `valid_exactly6DecimalPlaces_accepted()`

**`MeterChainTest`**:
- `installFirstMeter_createsActiveMeterAndInitialReading_atomically()`
- `installFirstMeter_negativeInitialReading_throwsDomainException()`
- `installFirstMeter_whenActiveMeterExists_throwsDomainException()`
- `createMeterChain_duplicateUtilityType_throwsDomainException()`

### 6. Integration Tests to Write

**`MeterChainApiIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `POST_meterChains_validRequest_returns201_chainAndMeterAndReadingCreated()`
- `POST_meterChains_duplicateUtilityType_sameProperty_returns409()`
- `GET_meterChains_returns200_onlyForOwnProperty()`
- `POST_meterChains_foreignProperty_returns404()`
- `GET_meterChain_validId_returns200()`
- `GET_meterChain_foreignId_returns404()`
- `POST_meterChains_concurrentCreate_sameUtilityType_oneSucceeds_oneGets409()`
  - Two threads create ELECTRICITY chain for same property concurrently; optimistic lock or constraint catches second

Testcontainers required: `PostgreSQLContainer`.

### 7. Docker Compose Changes

No new services.

### 8. Definition of Done

- [ ] `POST /meter-chains` creates chain + active meter + initial reading in one transaction
- [ ] Duplicate utility type on same property returns 409
- [ ] `@Version` on `MeterChain` entity
- [ ] `MeterReading` annotated with Hibernate `@Immutable`
- [ ] `orphanRemoval = false` on all `@OneToMany` to immutable entities (verified by code review)
- [ ] Concurrent chain creation test passes: one 201, one 409
- [ ] V006 migration runs cleanly
- [ ] `MeterReadingRepository` has no methods with `save()`, `delete()`, or `update` — only insert via cascade from chain

### 9. MVP Milestone Marker

No milestone. Metering foundation in place.

---

## Sprint 6 — Metering: Readings + Meter Replacement {#sprint-6}

### 1. Sprint Goal

Meter readings are recorded with monotonicity validation, meter replacement is fully atomic, and an outbox entry is written in the same transaction as every reading.

### 2. Features to Implement

- Meter reading submission: monotonicity check (value >= previous, date > previous)
- `MeteringOutboxListener` (`@TransactionalEventListener(BEFORE_COMMIT)`) — outbox entry in same transaction as reading
- Meter replacement: retire old meter + install new meter + write both readings atomically in one `@Transactional`
- Reading correction: insert new reading with `correction_of` FK, mark original as `is_superseded = true`
- `SELECT FOR UPDATE` on MeterChain before reading submission (prevents concurrent monotonicity bypass)
- `MeterReplacement` entity: immutable record of the replacement event

### 3. Spring Boot Components to Create

```
com.pms.metering.domain.MeterReplacement                        @Entity, @Immutable after creation
com.pms.metering.domain.event.MeterReplaced                     record implements DomainEvent
com.pms.metering.application.MeterReplacementService            @Service, single @Transactional method
com.pms.metering.application.dto.ReplaceMeterRequest            Java record
com.pms.metering.application.dto.MeterReplacementResponse       Java record
com.pms.metering.application.dto.RecordReadingRequest           Java record
com.pms.metering.application.dto.CorrectReadingRequest          Java record
com.pms.metering.infrastructure.persistence.MeterReplacementRepository  JpaRepository, no update/delete
com.pms.metering.api.MeterReadingController                     @RestController, /api/v1/meter-chains/{id}/readings
```

Reading submission flow in `MeteringApplicationService.recordReading()`:

```java
@Transactional
public MeterReadingResponse recordReading(UUID meterChainId, UUID userId, RecordReadingRequest req) {
    MeterChain chain = meterChainRepository.findByIdForUpdate(meterChainId)  // SELECT FOR UPDATE
        .orElseThrow(() -> new ResourceNotFoundException("MeterChain", meterChainId));
    propertyAuthorizationService.verifyOwnership(chain.getPropertyId(), userId);

    MeterReading reading = chain.recordReading(req.readingDate(), req.readingValue(), req.photoFileId());
    meterReadingRepository.save(reading);  // persist the new immutable reading
    eventPublisher.publishEvent(new MeterReadingRecorded(...));  // triggers BEFORE_COMMIT outbox write
    return MeterReadingResponse.from(reading);
}
```

### 4. Database Migrations

```
V007__add_meter_replacements.sql    — metering.meter_replacements table
V008__add_reading_correction.sql    — correction_of UUID NULL, is_superseded BOOLEAN NOT NULL DEFAULT false
                                      columns on metering.meter_readings
```

### 5. Unit Tests to Write

**`MeterReadingMonotonicityTest`**:
- `recordReading_valueGreaterThanPrevious_accepted()`
- `recordReading_valueEqualToPrevious_accepted()`
- `recordReading_valueLessThanPrevious_throwsMonotonicityViolationException()`
- `recordReading_dateSameDayAsPrevious_throwsDateViolationException()`
- `recordReading_dateBeforePrevious_throwsDateViolationException()`
- `recordReading_firstReadingOnMeter_anyPositiveValue_accepted()`
- `recordReading_retiredMeter_throwsDomainException()`

**`MeterReplacementTest`**:
- `replaceMeter_valid_oldMeterRetired_newMeterActive_bothReadingsCreated()`
- `replaceMeter_finalReadingOnOldMeter_lessThanPreviousReading_rejected()`
- `replaceMeter_replacementDateBeforeLastReading_rejected()`
- `replaceMeter_newMeterInitialReading_atZero_accepted()`
- `replaceMeter_onSameDayAsLastReading_accepted()`

**`MeterReplacementEdgeCaseTest`**:
- `replaceMeter_noExistingReadings_allowsFirstReplacement()`
- `replaceMeter_producesImmutableReplacementRecord()`

### 6. Integration Tests to Write

**`MeterReadingIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `POST_readings_validReading_returns201_outboxEntryCreated()`
- `POST_readings_valueLessThanPrevious_returns422_withErrorCode()`
- `POST_readings_sameDateAsPrevious_returns422()`
- `POST_readings_retiredMeter_returns409()`
- `POST_replace_validReplacement_returns201_oldRetired_newActive()`
- `POST_replace_replacementDateBeforeLastReading_returns422()`
- `POST_replace_concurrentReplacement_secondReturns409()`
  - Two concurrent replace requests: optimistic lock (`@Version`) on MeterChain ensures second fails
- `POST_correct_validCorrection_returns201_originalIsSuperseded()`
- `GET_readings_excludesSupersededReadings_byDefault()`

Testcontainers required: `PostgreSQLContainer`.

### 7. Docker Compose Changes

No new services.

### 8. Definition of Done

- [ ] Monotonicity validation cannot be bypassed by concurrent requests (optimistic lock test)
- [ ] Meter replacement is atomic: no partial state observable in DB mid-operation
- [ ] `OutboxEntry` exists in `shared.outbox_events` after every successful reading submission
- [ ] `MeterReplacement` entity is immutable: Hibernate `@Immutable` annotation present
- [ ] Reading correction marks original `is_superseded = true`; corrected reading has `correction_of` FK
- [ ] V007 and V008 migrations run cleanly
- [ ] All meter operations on foreign property return 404

### 9. MVP Milestone Marker

No milestone. Core metering capability complete.

---
## Sprint 7 — File Storage Module {#sprint-7}

### 1. Sprint Goal

Meter reading photos and contract documents can be uploaded via pre-signed S3/MinIO PUT URLs, confirmed after upload, and downloaded via pre-signed GET URLs, with orphan cleanup for unconfirmed files.

### 2. Features to Implement

- Pre-signed PUT URL generation for file upload (15-minute TTL)
- File confirmation endpoint (HEAD request to S3/MinIO to verify upload)
- Pre-signed GET URL generation for download (5-minute TTL)
- Orphan cleanup `@Scheduled` job: PENDING files not confirmed within 1 hour are deleted from S3 + DB
- Content-type whitelist enforcement at URL generation time (not trusting client Content-Type header)
- File size limits enforced via pre-signed URL policy conditions: 10MB for photos, 25MB for contract documents
- MinIO Testcontainer for integration tests
- `FilePurpose` enum drives limit selection

### 3. Spring Boot Components to Create

```
com.pms.filestorage.domain.StoredFile                           @Entity
com.pms.filestorage.domain.vo.FilePurpose                       enum METER_PHOTO, CONTRACT_DOCUMENT
com.pms.filestorage.domain.vo.FileStatus                        enum PENDING, CONFIRMED, DELETED
com.pms.filestorage.domain.vo.AllowedMimeType                   enum + set, JPEG/PNG/HEIC for photos, PDF/DOCX/JPG/PNG for contracts
com.pms.filestorage.application.FileStorageService              @Service
com.pms.filestorage.application.dto.RequestUploadUrlRequest     Java record
com.pms.filestorage.application.dto.UploadUrlResponse           Java record
com.pms.filestorage.application.dto.ConfirmUploadRequest        Java record
com.pms.filestorage.application.dto.DownloadUrlResponse         Java record
com.pms.filestorage.infrastructure.s3.S3StorageAdapter          @Component, AWS SDK v2 S3Presigner
com.pms.filestorage.infrastructure.s3.S3Config                  @Configuration, S3Client + S3Presigner beans
com.pms.filestorage.infrastructure.s3.OrphanCleanupJob          @Component, @Scheduled(fixedDelay = 30min)
com.pms.filestorage.infrastructure.persistence.StoredFileRepository  JpaRepository
com.pms.filestorage.api.FileStorageController                   @RestController, /api/v1/files/**
```

`FileStorageService.requestUploadUrl()` logic:
1. Validate `mimeType` against `AllowedMimeType` for the given `FilePurpose`
2. Validate `fileSizeBytes` against per-purpose limit (10MB photos, 25MB contracts)
3. Insert `StoredFile` record with status `PENDING`
4. Generate pre-signed PUT URL with `ContentLengthRange` condition
5. Return `{fileId, uploadUrl, expiresAt}`

`FileStorageService.confirmUpload()`:
1. Load `StoredFile` by `fileId`, verify owner
2. `HeadObject` request to S3/MinIO — if object not found, return 404
3. Update status to `CONFIRMED`
4. Return confirmed file metadata

`OrphanCleanupJob`:
```java
@Scheduled(fixedDelayString = "${pms.storage.orphan-cleanup-interval:1800000}")
public void cleanOrphanedFiles() {
    Instant cutoff = Instant.now().minus(1, ChronoUnit.HOURS);
    List<StoredFile> orphans = storedFileRepository.findPendingBefore(cutoff);
    for (StoredFile orphan : orphans) {
        try {
            s3StorageAdapter.deleteObject(orphan.getS3Key());
            orphan.markDeleted();
            storedFileRepository.save(orphan);
        } catch (Exception ex) {
            log.warn("Failed to clean orphan {}: {}", orphan.getId(), ex.getMessage());
        }
    }
}
```

### 4. Database Migrations

```
V009__create_filestorage_schema.sql
```

Contents: `filestorage.stored_files` table with columns: `id`, `owner_user_id`, `purpose`, `status`, `s3_key`, `original_filename`, `mime_type`, `size_bytes`, `created_at`, `confirmed_at`, `deleted_at`. Index on `(status, created_at)` for orphan cleanup query.

### 5. Unit Tests to Write

**`FilePurposeLimitsTest`**:
- `meterPhoto_over10MB_rejected()`
- `meterPhoto_exactly10MB_accepted()`
- `contractDocument_over25MB_rejected()`
- `contractDocument_exactly25MB_accepted()`
- `meterPhoto_invalidMimeType_PDF_rejected()`
- `meterPhoto_validMimeType_JPEG_accepted()`
- `meterPhoto_validMimeType_PNG_accepted()`
- `meterPhoto_validMimeType_HEIC_accepted()`
- `contractDocument_validMimeType_PDF_accepted()`
- `contractDocument_validMimeType_DOCX_accepted()`

**`OrphanCleanupJobTest`** (Mockito):
- `cleanOrphanedFiles_pendingFilesOlderThan1Hour_deletedFromS3AndDb()`
- `cleanOrphanedFiles_pendingFilesNewerThan1Hour_notDeleted()`
- `cleanOrphanedFiles_s3DeleteFails_continuesWithNextOrphan()`
- `cleanOrphanedFiles_confirmedFiles_notTouched()`

### 6. Integration Tests to Write

**`FileStorageIntegrationTest`** (`@SpringBootTest` + MinIO Testcontainer):
- `POST_uploadUrl_validRequest_returns200_withPresignedPutUrl()`
- `PUT_toMinIO_withPresignedUrl_fileStoredInBucket()`
- `POST_confirm_afterUpload_returns200_statusConfirmed()`
- `GET_downloadUrl_confirmedFile_returns200_withPresignedGetUrl()`
- `GET_downloadUrl_pendingFile_returns409()`
- `POST_confirm_fileNotUploadedToMinIO_returns404()`
- `POST_uploadUrl_invalidMimeType_returns422()`
- `POST_uploadUrl_oversizeFile_returns422()`
- `DELETE_file_confirmedFile_returns204_markedDeleted()`
- `cleanOrphanedFiles_integrationTest_pendingFileOver1Hour_cleanedFromMinIO()`

Testcontainers required: `MinIOContainer`.

### 7. Docker Compose Changes

Add `minio-init` service to create the upload bucket on first start:

```yaml
minio-init:
  image: minio/mc:latest
  depends_on:
    minio:
      condition: service_healthy
  entrypoint: >
    /bin/sh -c "
    mc alias set local http://minio:9000 minioadmin minioadmin;
    mc mb local/pms-uploads-dev --ignore-existing;
    mc anonymous set none local/pms-uploads-dev;
    exit 0;"
  restart: on-failure
```

### 8. Definition of Done

- [ ] Full upload → confirm → download cycle works against MinIO Testcontainer
- [ ] `FilePurpose.METER_PHOTO` enforces 10MB limit (unit test)
- [ ] `FilePurpose.CONTRACT_DOCUMENT` enforces 25MB limit (unit test)
- [ ] Orphan cleanup removes PENDING files older than 1h from both MinIO and DB
- [ ] MinIO Testcontainer used in integration tests (no mocked S3 client)
- [ ] V009 migration runs cleanly
- [ ] Pre-signed URLs expire correctly (test with URL after TTL using real MinIO)
- [ ] `FileStorageController` requires `USER` role on all endpoints

### 9. MVP Milestone Marker

No milestone. File storage capability complete.

---

## Sprint 8 — Utility Tariffs + Fixed Costs + Rate Limiting {#sprint-8}

### 1. Sprint Goal

Properties have time-versioned utility tariffs and fixed cost items with non-overlapping period enforcement at both application and database layers, and all authentication endpoints are rate-limited via Redis.

### 2. Features to Implement

- Utility tariff CRUD with non-overlapping period enforcement: GIST exclusion constraint at DB + advisory lock at app (WP-12 fix)
- `TariffPeriodClosureService`: atomic close-previous + create-new in one `@Transactional`
- `pg_advisory_xact_lock(hashtext(propertyId::text || utilityType))` acquired before SELECT + INSERT (WP-12)
- Fixed cost item creation with initial period
- Fixed cost period history: close previous period, start new one
- `FixedCostPeriodClosureService`: same closure pattern as tariff
- GIST exclusion constraint on `fixed_cost.fixed_cost_periods` (Flyway-only — cannot be Hibernate-generated)
- `@Version` on `UtilityTariff` and `FixedCostItem` aggregates (WP-03)
- Bucket4j + Redis rate limiting on auth endpoints: 10 attempts per IP per 15 min, 5 per email per 15 min
- `RateLimitFilter`: `OncePerRequestFilter`, applied only to `/api/v1/auth/**`

### 3. Spring Boot Components to Create

```
com.pms.metering.domain.UtilityTariff                           @Entity, @Version
com.pms.metering.domain.event.UtilityTariffCreated              record implements DomainEvent
com.pms.metering.domain.event.UtilityTariffSuperseded           record implements DomainEvent
com.pms.metering.application.TariffPeriodClosureService         @Service, @Transactional
com.pms.metering.application.dto.CreateTariffRequest            Java record
com.pms.metering.application.dto.TariffResponse                 Java record
com.pms.metering.infrastructure.persistence.UtilityTariffRepository  JpaRepository
com.pms.metering.api.TariffController                           @RestController, /api/v1/properties/{id}/tariffs

com.pms.fixedcost.domain.FixedCostItem                          @Entity, @Version
com.pms.fixedcost.domain.FixedCostPeriod                        @Entity, @Immutable after creation
com.pms.fixedcost.domain.event.FixedCostItemCreated             record implements DomainEvent
com.pms.fixedcost.domain.event.FixedCostPeriodStarted           record implements DomainEvent
com.pms.fixedcost.domain.event.FixedCostPeriodClosed            record implements DomainEvent
com.pms.fixedcost.application.FixedCostApplicationService       @Service
com.pms.fixedcost.application.FixedCostPeriodClosureService     @Service, @Transactional
com.pms.fixedcost.application.FixedCostQueryService             @Service (public interface for ProfitabilityModule)
com.pms.fixedcost.application.dto.CreateFixedCostRequest        Java record
com.pms.fixedcost.application.dto.FixedCostResponse             Java record
com.pms.fixedcost.application.dto.FixedCostForPeriod            Java record (used by ProfitabilityModule)
com.pms.fixedcost.infrastructure.persistence.FixedCostItemRepository   JpaRepository
com.pms.fixedcost.infrastructure.persistence.FixedCostPeriodRepository JpaRepository
com.pms.fixedcost.infrastructure.outbox.FixedCostOutboxListener @Component, @TransactionalEventListener(BEFORE_COMMIT)
com.pms.fixedcost.api.FixedCostController                       @RestController, /api/v1/properties/{id}/fixed-costs

com.pms.security.ratelimit.RateLimitFilter                      OncePerRequestFilter
com.pms.security.ratelimit.RateLimitConfig                      @Configuration, Bucket4j bucket definitions
com.pms.security.ratelimit.RedisRateLimitService                @Service, Bucket4j + Spring Data Redis
```

`TariffPeriodClosureService.createTariff()` pattern (WP-12 fix):

```java
@Transactional
public TariffResponse createTariff(UUID propertyId, UUID userId, CreateTariffRequest req) {
    propertyAuthorizationService.verifyOwnership(propertyId, userId);

    // Advisory lock prevents race condition on first-tariff creation
    // hash of propertyId + utilityType provides per-(property,type) granularity
    entityManager.createNativeQuery(
        "SELECT pg_advisory_xact_lock(hashtext(:key))")
        .setParameter("key", propertyId + req.utilityType().name())
        .getSingleResult();

    // Now safe to check for existing open tariff and close it
    utilityTariffRepository.findCurrentOpenTariff(propertyId, req.utilityType())
        .ifPresent(existing -> {
            existing.closePeriod(req.validFrom().minusDays(1));
            // publishes UtilityTariffSuperseded event
        });

    UtilityTariff newTariff = UtilityTariff.create(propertyId, req);
    utilityTariffRepository.save(newTariff);
    eventPublisher.publishEvent(new UtilityTariffCreated(...));
    return TariffResponse.from(newTariff);
}
```

### 4. Database Migrations

```
V010__create_utility_tariffs.sql
V011__create_fixed_cost_schema.sql
```

`V010` includes the GIST exclusion constraint (Flyway-only, not Hibernate-generated):

```sql
-- metering.utility_tariffs
ALTER TABLE metering.utility_tariffs
ADD COLUMN version BIGINT NOT NULL DEFAULT 0;

-- Non-overlapping tariff periods per (property, utility_type)
ALTER TABLE metering.utility_tariffs
ADD CONSTRAINT excl_utility_tariffs_no_overlap
EXCLUDE USING gist (
    property_id WITH =,
    utility_type WITH =,
    daterange(valid_from, COALESCE(valid_to, '9999-12-31'::date), '[)') WITH &&
);
```

`V011` includes the GIST exclusion constraint on fixed cost periods:

```sql
-- fixed_cost.fixed_cost_periods
ADD CONSTRAINT excl_fixed_cost_periods_no_overlap
EXCLUDE USING gist (
    fixed_cost_item_id WITH =,
    daterange(valid_from, COALESCE(valid_to, '9999-12-31'::date), '[)') WITH &&
);
```

### 5. Unit Tests to Write

**`TariffPeriodClosureServiceTest`** (Mockito):
- `createTariff_noPreviousTariff_createsWithOpenEnd()`
- `createTariff_withPreviousOpenTariff_closesPreviousAtNewValidFromMinusOne()`
- `createTariff_sameValidFromAsPrevious_throws409_TARIFF_PERIOD_OVERLAP()`
- `createTariff_validFromBeforePreviousValidFrom_throws409()`

**`TariffPeriodClosureConcurrencyTest`** (integration-style unit test with Mockito):
- `createTariff_twoSimultaneousCreations_advisoryLockPreventsRace()`
  - Verify advisory lock is acquired before SELECT

**`FixedCostPeriodClosureServiceTest`** (Mockito):
- `createPeriod_noPrevious_createsWithOpenEnd()`
- `createPeriod_withPreviousOpen_closesPreviousCorrectly()`
- `createPeriod_overlappingDates_throws409()`

**`FixedCostQueryServiceTest`** (Mockito):
- `getFixedCostsForPeriod_returnsProRatedAmountsForOverlappingPeriods()`
- `getFixedCostsForPeriod_noFixedCosts_returnsEmptyList()`

### 6. Integration Tests to Write

**`UtilityTariffApiIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `POST_tariffs_firstTariff_returns201_withOpenEnd()`
- `POST_tariffs_secondTariff_returns201_previousClosed()`
- `POST_tariffs_sameValidFrom_returns409_TARIFF_PERIOD_OVERLAP()`
- `GET_tariffs_returnsFullHistory_orderedByValidFromDesc()`
- `GET_tariffs_current_returnsActiveTariff()`
- `POST_tariffs_gistConstraint_directJdbcInsert_blocksOverlap()`
  - Direct JDBC insert of overlapping tariff bypassing app layer → DB throws constraint violation

**`RateLimitIntegrationTest`** (`@SpringBootTest` + Redis Testcontainer):
- `POST_login_5AttemptsInWindow_6thReturns429_withRetryAfterHeader()`
- `POST_login_counterResets_afterWindowExpires()`
- `POST_register_3RegistrationsFromSameIP_4thReturns429()`
- `GET_nonAuthEndpoint_notRateLimited_returns200()`

Testcontainers required: `PostgreSQLContainer`, `GenericContainer` (Redis).

### 7. Docker Compose Changes

No new services. Redis already in compose from Sprint 1.

### 8. Definition of Done

- [ ] GIST exclusion constraint present in V010 (verified by direct JDBC insert test)
- [ ] Advisory lock acquired before tariff SELECT+INSERT (unit test verifies order of operations)
- [ ] Tariff period closure atomic: no partial state possible
- [ ] Rate limit test passes with real Redis Testcontainer (not mocked)
- [ ] `Retry-After` header present on 429 responses
- [ ] `@Version` on `UtilityTariff` and `FixedCostItem` entities
- [ ] V010 and V011 migrations run cleanly
- [ ] GIST constraint on `fixed_cost_periods` enforced at DB level

### 9. MVP Milestone Marker

No milestone. Tariff and cost management complete.

---

## Sprint 9 — Occupancy + Tenants + Contracts {#sprint-9}

### 1. Sprint Goal

Tenants can be created and assigned to properties via occupancy periods, and rental contracts with income amounts are created with optional document uploads.

### 2. Features to Implement

- Tenant CRUD (scoped to ownerUserId, soft-delete only per BR-019)
- Occupancy management: one active occupancy per tenant enforced (BR-020)
- Occupancy period overlap prevention with GIST constraint
- Contract CRUD with tenant associations (at least one tenant required, BR-026)
- Multiple active contracts per property allowed (A-06 resolution)
- Contract document upload via file storage reference
- `ContractQueryService` public interface for `ProfitabilityModule`
- `@Version` on `Tenant` and `Contract` aggregates (WP-03)
- Contract income pro-ration service (used in Sprint 10): `ContractIncomeCalculationService`

### 3. Spring Boot Components to Create

```
com.pms.occupancy.domain.Tenant                                 @Entity, @Version
com.pms.occupancy.domain.Occupancy                              @Entity, GIST-protected
com.pms.occupancy.domain.vo.TenantStatus                        enum ACTIVE, SOFT_DELETED
com.pms.occupancy.domain.event.TenantCreated                    record implements DomainEvent
com.pms.occupancy.domain.event.TenantOccupancyStarted           record implements DomainEvent
com.pms.occupancy.domain.event.TenantOccupancyEnded             record implements DomainEvent
com.pms.occupancy.application.OccupancyApplicationService       @Service
com.pms.occupancy.application.OccupancyQueryService             @Service (public interface for ContractModule)
com.pms.occupancy.application.dto.CreateTenantRequest           Java record
com.pms.occupancy.application.dto.TenantResponse                Java record
com.pms.occupancy.application.dto.AssignOccupancyRequest        Java record
com.pms.occupancy.application.dto.OccupancyResponse             Java record
com.pms.occupancy.infrastructure.persistence.TenantRepository   JpaRepository
com.pms.occupancy.infrastructure.persistence.OccupancyRepository JpaRepository
com.pms.occupancy.api.TenantController                          @RestController, /api/v1/tenants/**
com.pms.occupancy.api.OccupancyController                       @RestController, /api/v1/properties/{id}/occupancies

com.pms.contract.domain.Contract                                @Entity, @Version
com.pms.contract.domain.ContractTenant                          @Entity (join table with metadata)
com.pms.contract.domain.vo.ContractStatus                       enum ACTIVE, TERMINATED
com.pms.contract.domain.event.ContractCreated                   record implements DomainEvent
com.pms.contract.domain.event.ContractTerminated                record implements DomainEvent
com.pms.contract.application.ContractApplicationService         @Service
com.pms.contract.application.ContractQueryService               @Service (public interface for ProfitabilityModule)
com.pms.contract.application.ContractIncomeCalculationService   @Service, pure BigDecimal, no Spring context needed
com.pms.contract.application.dto.CreateContractRequest          Java record
com.pms.contract.application.dto.ContractResponse               Java record
com.pms.contract.application.dto.ContractForPeriod              Java record (used by ProfitabilityModule)
com.pms.contract.infrastructure.persistence.ContractRepository  JpaRepository
com.pms.contract.infrastructure.persistence.ContractTenantRepository JpaRepository
com.pms.contract.infrastructure.outbox.ContractOutboxListener   @Component, @TransactionalEventListener(BEFORE_COMMIT)
com.pms.contract.api.ContractController                         @RestController, /api/v1/properties/{id}/contracts
```

### 4. Database Migrations

```
V012__create_occupancy_schema.sql
V013__create_contract_schema.sql
```

`V012` includes GIST exclusion constraint on occupancy periods:

```sql
ALTER TABLE occupancy.occupancy_periods
ADD CONSTRAINT excl_occupancy_periods_no_overlap
EXCLUDE USING gist (
    tenant_id WITH =,
    property_id WITH =,
    daterange(start_date, COALESCE(end_date, '9999-12-31'::date), '[)') WITH &&
);
```

`occupancy.tenants` carries `version BIGINT NOT NULL DEFAULT 0`.
`contract.contracts` carries `version BIGINT NOT NULL DEFAULT 0`.

### 5. Unit Tests to Write

**`TenantOccupancyTest`**:
- `assignOccupancy_noExistingOccupancy_creates()`
- `assignOccupancy_withExistingOpenOccupancy_closesBeforeCreatingNew()`
- `assignOccupancy_overlapWithExistingClosed_rejected()`
- `recordDeparture_setsEndDate_onCurrentOccupancy()`
- `recordDeparture_endDateBeforeStartDate_rejected()`
- `softDeleteTenant_preservesOccupancyHistory()`

**`ContractIncomeCalculationServiceTest`** (pure JUnit 5, no Spring context, BigDecimal precision):
- `fullMonth_exactMonthlyAmount()`
  - January 1–31, monthly=2500.00 PLN → income=2500.00 PLN
- `partialMonthStart_midMonthStart_correctProRation()`
  - January 15–31 (17 days), monthly=2500.00 PLN → 2500.00 / 31 * 17 = 1370.97 PLN
- `partialMonthEnd_correctProRation()`
  - January 1–15 (15 days), monthly=2500.00 PLN → 2500.00 / 31 * 15 = 1209.68 PLN
- `contractSpanning3Months_sumOfEachMonthsProRation()`
- `twoSimultaneousContracts_incomesSummedAdditively()`
- `contractInDifferentCurrency_throwsCurrencyMismatchException()`
- `contractStartsOnLastDayOfMonth_oneDay_correctResult()`
- `monthlyAmount_nonTerminatingDivision_noArithmeticException()`
  - Explicitly: 2500.00 / 31 must not throw ArithmeticException
- `contractEndDateNull_openEnded_includesFullOverlap()`
- `zeroMonthlyAmount_returnsZeroNotError()`

### 6. Integration Tests to Write

**`OccupancyApiIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `POST_tenants_validRequest_returns201()`
- `GET_tenants_returnsOnlyOwnTenants_notOtherUsers()`
- `POST_occupancies_validRequest_returns201()`
- `POST_occupancies_alreadyActiveOccupancy_closesPrevious()`
- `POST_occupancies_gistConstraint_overlappingPeriod_returns409()`

**`ContractApiIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `POST_contracts_withTenant_returns201()`
- `POST_contracts_withDocumentFileId_linksToStoredFile()`
- `GET_contracts_multipleActiveContracts_bothReturned()`
- `POST_contracts_noTenants_returns422()`
- `GET_contracts_foreignProperty_returns404()`

Testcontainers required: `PostgreSQLContainer`.

### 7. Docker Compose Changes

No new services.

### 8. Definition of Done

- [ ] `ContractIncomeCalculationServiceTest` passes all BigDecimal precision assertions
- [ ] No `ArithmeticException` from any division operation in the test suite
- [ ] Tenant ownership isolation confirmed: USER A cannot see USER B's tenants (404)
- [ ] Single-active-occupancy invariant enforced by GIST constraint (integration test verifies)
- [ ] Multiple simultaneous contracts on same property: both returned in list, incomes sum correctly
- [ ] V012 and V013 migrations run cleanly
- [ ] `@Version` on `Tenant` and `Contract` entities

### 9. MVP Milestone Marker

No milestone. Tenant and contract management complete.

---

## Sprint 10 — Profitability Calculation Engine {#sprint-10}

### 1. Sprint Goal (MVP Milestone)

Complete end-to-end profitability calculation with BigDecimal precision, INCOMPLETE_DATA detection, outbox-driven snapshot staleness, and a full integration test that matches the Phase 7 worked example to 2 decimal places.

### 2. Features to Implement

- `ConsumptionCalculationService`: single meter, meter replacement chain, linear interpolation, gap detection
- `UtilityCostCalculationService`: tariff boundary splitting, gap warnings (`DataQuality.TARIFF_GAP_DETECTED`)
- `FixedCostCalculationService`: calendar-day pro-ration using `FixedCostQueryService`
- `ProfitabilityCalculationService`: orchestrates all four calculation services, assembles result, persists snapshot
- `ProfitabilitySnapshot` persistence: immutable after creation, `is_stale` flag updated by event consumers
- `OutboxWorker`: `@Scheduled` + `@SchedulerLock` — NOT `@Transactional` (WP-01 fix)
- `OutboxEventProcessor`: `@Transactional(propagation = REQUIRES_NEW, timeout = 30)` per event (WP-01 + WP-02 fix)
- `ProfitabilityEventConsumer`: marks snapshots stale on relevant events
- GET `/api/v1/properties/{id}/profitability?from=&to=` endpoint
- ShedLock configuration: JDBC provider in dev, Redis provider in prod

### 3. Spring Boot Components to Create

```
com.pms.profitability.application.ConsumptionCalculationService     @Service, pure BigDecimal
com.pms.profitability.application.UtilityCostCalculationService     @Service, pure BigDecimal
com.pms.profitability.application.FixedCostCalculationService       @Service, delegates to FixedCostQueryService
com.pms.profitability.application.ProfitabilityCalculationService   @Service, @Transactional(readOnly=true, timeout=30)
com.pms.profitability.application.dto.ProfitabilityRequest          Java record
com.pms.profitability.application.dto.ProfitabilityResponse         Java record (full breakdown)
com.pms.profitability.application.dto.ConsumptionSegment            Java record
com.pms.profitability.application.dto.UtilityCostSegment            Java record
com.pms.profitability.domain.ProfitabilitySnapshot                  @Entity, @Immutable after first save
com.pms.profitability.domain.DataQuality                            enum COMPLETE, INTERPOLATED, INCOMPLETE, PARTIAL, TARIFF_GAP_DETECTED
com.pms.profitability.infrastructure.persistence.ProfitabilitySnapshotRepository  JpaRepository
com.pms.profitability.infrastructure.consumer.ProfitabilityEventConsumer  @Service, handles outbox events
com.pms.profitability.api.ProfitabilityController                   @RestController, /api/v1/properties/{id}/profitability

com.pms.shared.infrastructure.outbox.OutboxWorker                  @Component, @Scheduled(fixedDelay=1000)
com.pms.shared.infrastructure.outbox.OutboxEventProcessor          @Service, @Transactional(propagation=REQUIRES_NEW, timeout=30)
com.pms.shared.infrastructure.outbox.OutboxDispatcher              @Service, routes event_type to consumer
com.pms.shared.infrastructure.outbox.OutboxSchedulingConfiguration @Configuration, @EnableScheduling, @EnableSchedulerLock
com.pms.shared.infrastructure.shedlock.ShedLockConfig              @Configuration, LockProvider bean (JDBC dev, Redis prod)
```

Critical: `OutboxWorker.processOutbox()` must NOT have `@Transactional` (WP-01 fix):

```java
// CORRECT — no @Transactional on the outer method
@Scheduled(fixedDelay = 1000)
@SchedulerLock(name = "outbox-worker", lockAtMostFor = "PT30S", lockAtLeastFor = "PT1S")
public void processOutbox() {
    // Fetch only IDs — non-locking read
    List<UUID> ids = outboxEventProcessor.fetchPendingIds(100);
    for (UUID id : ids) {
        outboxEventProcessor.processOne(id);  // Each event: own REQUIRES_NEW transaction
    }
}

// CORRECT — REQUIRES_NEW gives each event its own transaction boundary
@Transactional(propagation = Propagation.REQUIRES_NEW, timeout = 30)
public void processOne(UUID entryId) {
    OutboxEntry entry = outboxRepository.findByIdForUpdate(entryId).orElseThrow();
    try {
        dispatcher.dispatch(entry);
        entry.markSent();
    } catch (Exception ex) {
        entry.scheduleNextRetry(ex.getMessage());
    }
    outboxRepository.save(entry);
}
```

### 4. Database Migrations

```
V014__create_profitability_schema.sql   — profitability.profitability_snapshots table
V015__add_version_to_aggregates.sql     — adds version column to any aggregate missing it (safety migration)
V016__add_shedlock_table.sql            — shedlock table for JDBC provider
```

`profitability.profitability_snapshots`:

```sql
CREATE TABLE profitability.profitability_snapshots (
    id                  UUID         NOT NULL DEFAULT gen_random_uuid(),
    property_id         UUID         NOT NULL,
    period_start        DATE         NOT NULL,
    period_end          DATE         NOT NULL,
    contract_income     NUMERIC(20,2) NOT NULL,
    utility_costs       NUMERIC(20,2) NOT NULL,
    fixed_costs         NUMERIC(20,2) NOT NULL,
    gross_profit        NUMERIC(20,2) NOT NULL,
    margin_percentage   NUMERIC(10,4) NULL,
    data_quality        VARCHAR(30)   NOT NULL,
    warnings            JSONB         NOT NULL DEFAULT '[]',
    is_stale            BOOLEAN       NOT NULL DEFAULT false,
    calculation_inputs  JSONB         NOT NULL DEFAULT '{}',
    calculated_at       TIMESTAMPTZ   NOT NULL DEFAULT now(),
    currency_code       CHAR(3)       NOT NULL,

    CONSTRAINT pk_profitability_snapshots PRIMARY KEY (id)
);

CREATE INDEX ix_profitability_snapshots_property_period
    ON profitability.profitability_snapshots (property_id, period_start, period_end);
```

### 5. Unit Tests to Write

**`ConsumptionCalculationServiceTest`** (pure JUnit 5, BigDecimal precision):
- `singleMeter_singlePeriod_exactConsumption()`
  - Readings: 5100.123456 on Feb 15, 5234.543210 on Mar 15 → consumption = 134.419754
- `singleMeter_interpolatedStart_periodStartsBeforeFirstReading()`
- `singleMeter_interpolatedEnd_periodEndsAfterLastReading()`
- `singleMeter_bothBoundariesInterpolated()`
- `meterReplacement_midPeriod_chainConsumption_matchesWorkedExample()`
  - Phase 7 worked example: old meter 14850→15000 (150 units), new meter 0→84.43 (84.43 units) = 234.43 total
- `meterReplacement_replacementDateEqualsReportingStart()`
- `meterReplacement_newMeterInitialReadingZero_accepted()`
- `noReadings_returnsGapWithDataQualityIncomplete()`
- `singleReading_noConsumptionCalculable_dataQualityIncomplete()`
- `divisionByDays_nonTerminatingDecimal_noArithmeticException()`
  - Explicit: 17.000000 / 31 must use scale 10 and not throw

**`UtilityCostCalculationServiceTest`** (pure JUnit 5):
- `singleTariff_exactCost_to2dp()`
  - 134.419754 units × 0.387500 PLN/unit = 52.087654 → stored as 52.09
- `tariffChange_midPeriod_costsSegmented_summedCorrectly()`
- `tariffGap_produces_dataQualityWarning_notException()`
- `tariffGap_costForGapPeriodIsZero_notSilent_warningPresent()`
- `zeroTariffPrice_accepted_zeroCost()`

**`ProfitabilityCalculationServiceTest`** (Mockito):
- `fullCalculation_completeData_assemblesTotalProfitCorrectly()`
- `partialData_someChainsMissingReadings_dataQualityPartial()`
- `currencyMismatch_throwsCurrencyMismatchException()`
- `zeroIncome_marginPercentage_isNull_noDivisionByZero()`
- `noContracts_incomePeriod_zeroIncome_notError()`

**`OutboxWorkerTransactionTest`** (Spring integration test):
- `processOutbox_methodNotAnnotatedWithTransactional_verifiedByAnnotationAbsence()`
  - Uses reflection to assert `processOutbox()` has no `@Transactional`
- `processOne_annotatedWithRequiresNew_verifiedByReflection()`

### 6. Integration Tests to Write

**`ProfitabilityApiIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL + Redis + MinIO):

Full end-to-end scenario (matches Phase 7 worked example):
- `fullScenario_createProperty_installMeter_submitReadings_createTariff_createContract_calculateProfitability_matchesWorkedExample()`
  - Property created, electricity meter installed, two readings submitted (5100.123456 → 5234.543210)
  - Tariff: 0.387500 PLN/kWh
  - Contract: 2500.00 PLN/month, Jan 15 – Feb 15
  - Fixed cost: 350.00 PLN/month
  - Period: Feb 1 – Feb 28
  - Expected gross profit matches Phase 7 Section 6.2 to 2dp
- `missingReadings_returnsDataQualityIncomplete()`
- `meterReplacementInPeriod_correctChainConsumption()`
- `tariffGap_returnsWarning_notError()`
- `outboxWorker_processesEvents_marksSnapshotStale_afterReadingSubmission()`
- `outboxWorker_50Events_noDeadlock_allProcessed()` — stress test, 50 concurrent events

**`OutboxWorkerIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL + Redis):
- `outboxWorker_shedLock_preventsDoubleFiring_whenRunConcurrently()`
- `outboxWorker_failingConsumer_doesNotRollbackOtherEvents()`
  - One event consumer throws; other events in batch still processed (REQUIRES_NEW isolation)
- `outboxWorker_idempotency_duplicateEvent_processedOnce()`
  - Same event ID processed twice; second processing skipped via `processed_events` table

Testcontainers required: `PostgreSQLContainer`, `GenericContainer` (Redis), `MinIOContainer`.

### 7. Docker Compose Changes

Add the `app` service (uncomment existing stub):

```yaml
app:
  build: .
  ports: ["8080:8080"]
  environment:
    SPRING_PROFILES_ACTIVE: dev
    SPRING_DATASOURCE_URL: jdbc:postgresql://postgres:5432/pms
    SPRING_DATASOURCE_USERNAME: pms
    SPRING_DATASOURCE_PASSWORD: pms
    SPRING_DATA_REDIS_HOST: redis
    SPRING_DATA_REDIS_PORT: 6379
    AWS_S3_ENDPOINT: http://minio:9000
    AWS_S3_ACCESS_KEY: minioadmin
    AWS_S3_SECRET_KEY: minioadmin
    JWT_PRIVATE_KEY: ${JWT_PRIVATE_KEY}
    JWT_PUBLIC_KEY: ${JWT_PUBLIC_KEY}
    SPRING_MAIL_HOST: mailhog
    SPRING_MAIL_PORT: 1025
  depends_on:
    postgres: { condition: service_healthy }
    redis: { condition: service_healthy }
    minio: { condition: service_healthy }
  healthcheck:
    test: ["CMD", "curl", "-f", "http://localhost:8080/actuator/health/liveness"]
    interval: 10s
    timeout: 5s
    retries: 5
    start_period: 60s
```

### 8. Definition of Done (MVP Gate)

- [ ] All `ConsumptionCalculationServiceTest` methods green including interpolation and replacement
- [ ] All `UtilityCostCalculationServiceTest` methods green
- [ ] No `ArithmeticException` from any BigDecimal division in the entire test suite
- [ ] Full integration test matches Phase 7 worked example to 2dp
- [ ] `OutboxWorker.processOutbox()` has no `@Transactional` annotation (reflection test proves it)
- [ ] `OutboxEventProcessor.processOne()` has `@Transactional(propagation = REQUIRES_NEW)`
- [ ] OutboxWorker stress test: 50 events processed, no deadlock, all consumed exactly once
- [ ] `is_stale = true` set on snapshot after outbox event processed
- [ ] `docker-compose up` + seed script → profitability calculation works end-to-end
- [ ] V014, V015, V016 migrations run cleanly

### 9. MVP Milestone Marker

**MVP CORE MILESTONE:** Core property profitability calculation is working end-to-end. A user can register, create a property, install meters, submit readings, configure tariffs and costs, create contracts, and view a profitability calculation for any date range with accurate BigDecimal results.

---

## Sprint 11 — Security Hardening {#sprint-11}

### 1. Sprint Goal

All security gaps identified in Phase 10 (Code Reviewer) are fixed, tested with integration tests, and no known attack vector remains.

### 2. Features to Implement

- JWT `alg=none` prevention confirmed by integration test (WP-07 — already implemented in Sprint 3, test suite expanded here)
- `iss` + `aud` claim validation confirmed by integration test
- `@Version` optimistic locking: `ObjectOptimisticLockingFailureException` maps to 409 with ProblemDetail (WP-03 — already in `GlobalExceptionHandler`, confirmed by integration tests across all modules)
- Graceful shutdown integration test: in-flight request completes before SIGTERM kills process
- `@Transactional(timeout=30)` verified on all long-running service methods
- `@Validated` on all `@Service` classes that accept external input
- `open-in-view=false` confirmed in all Spring profiles (dev, test, prod)
- Concurrent refresh token rotation: race condition test (two threads, one token)
- `Content-Security-Policy` header added to all responses
- CORS: production origin whitelist enforced; startup failure if list empty (WP-15 fix)
- HikariCP RDS failover config: `connection-timeout=30000` in prod profile (WP-08 fix)

### 3. Spring Boot Components to Create

No new major components. Changes are in existing classes:

```
com.pms.security.SecurityConfig           — add CSP header via headers DSL; CORS production config
com.pms.security.JwtVerifier              — confirm all four checks present (alg, iss, aud, exp)
com.pms.shared.web.GlobalExceptionHandler — confirm ObjectOptimisticLockingFailureException → 409
application-prod.yml                      — connection-timeout: 30000, keepalive-time: 60000
application.yml                           — @Validated on all @Service classes that use @NotNull/@NotBlank
```

`SecurityConfig` CSP header addition:

```java
http.headers(headers -> headers
    .contentSecurityPolicy(csp -> csp
        .policyDirectives("default-src 'self'; frame-ancestors 'none'; script-src 'self'")
    )
    .frameOptions(frame -> frame.deny())
    .xssProtection(xss -> xss.headerValue(XXssProtectionHeaderWriter.HeaderValue.ENABLED_MODE_BLOCK))
);
```

### 4. Database Migrations

No new migrations in this sprint.

### 5. Unit Tests to Write

**`JwtSecurityHardeningTest`**:
- `algNone_rejected()` — token with header `{"alg":"none"}` returns 401
- `algHS256_rejected()` — symmetric algorithm token rejected
- `wrongIssuer_rejected()` — `iss: "evil-issuer"` returns 401
- `wrongAudience_rejected()` — `aud: ["wrong-service"]` returns 401
- `expiredByOneSecond_rejected()` — token 1 second past `exp` returns 401
- `validToken_allClaimsCorrect_accepted()` — baseline positive test

### 6. Integration Tests to Write

**`SecurityHardeningIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL + Redis):
- `algNone_attack_returns401()` — construct raw JWT with `alg: none`, no signature; send as Bearer token
- `wrongIssuer_returns401()`
- `wrongAudience_returns401()`
- `concurrentRefreshTokenRotation_twoThreadsSameToken_oneSucceeds_oneGets401()`
  - Both threads submit `POST /auth/refresh` with same refresh token simultaneously
  - One returns 200 + new tokens; other returns 401 `TOKEN_FAMILY_COMPROMISED`
  - Verify DB: all tokens in family are revoked after theft detection
- `optimisticLockFailure_returns409_withProblemDetail()`
  - Two concurrent `PUT /properties/{id}` requests; second receives 409
  - Response body is RFC 7807 ProblemDetail with `title` and `detail` fields
- `rateLimitLogin_5Attempts_6thIs429_withRetryAfter()`
- `corsUnknownOrigin_returns403()` — request from `Origin: https://evil.com`
- `gracefulShutdown_inFlightRequest_completesBeforeShutdown()`
  - Start slow endpoint handler with `Thread.sleep(2000)`; initiate graceful shutdown; verify response received before timeout
- `contentSecurityPolicyHeader_presentOnAllResponses()`
- `openInView_false_confirmedByNoLazyLoadOutsideTransaction()`

Testcontainers required: `PostgreSQLContainer`, `GenericContainer` (Redis).

### 7. Docker Compose Changes

No new services. `application-prod.yml` updated (not used in local compose).

### 8. Definition of Done

- [ ] All security hardening unit tests green
- [ ] All security hardening integration tests green
- [ ] `alg=none` attack integration test returns 401
- [ ] Concurrent refresh token race condition test: one 200, one 401, all family tokens revoked in DB
- [ ] 409 returned for optimistic lock failure with correct ProblemDetail body
- [ ] Graceful shutdown test: in-flight 2-second request completes before process exits
- [ ] CSP header present on all responses (integration test verifies header)
- [ ] CORS test: unknown origin gets 403
- [ ] `open-in-view=false` in all profiles (test, dev, prod) — confirmed by test loading context with each profile

### 9. MVP Milestone Marker

**SECURITY HARDENING MILESTONE:** All Phase 10 critical and high findings resolved and integration-tested.

---

## Sprint 12 — Observability + Production Readiness {#sprint-12}

### 1. Sprint Goal

The system is observable with structured logging, custom metrics, distributed tracing, health indicators, and is deployable to AWS ECS via GitHub Actions with manual production approval gate.

### 2. Features to Implement

- `OutboxHealthIndicator`, `S3HealthIndicator`, `DatabaseHealthIndicator`
- Micrometer custom metrics: meter readings submitted, calculations performed, outbox queue depth, failed events count, auth failures
- Structured JSON logging via `logstash-logback-encoder` with MDC fields: `correlationId`, `userId`, `propertyId`, `spanId`, `traceId`
- Micrometer Tracing + Brave: 10% sample rate normal, 100% on errors
- ArchUnit module boundary enforcement tests (replaces Spring Modulith for MVP)
- ECS Fargate task definition files: `task-definition-staging.json`, `task-definition-prod.json`
- GitHub Actions deploy workflow: staging auto-deploy on main merge, production requires manual approval
- Pre-launch checklist verification (Phase 9 Appendix B items)
- `Dockerfile` multi-stage build: compile stage (JDK 21) + runtime stage (`eclipse-temurin:21-jre-alpine`)

### 3. Spring Boot Components to Create

```
com.pms.shared.health.OutboxHealthIndicator     implements HealthIndicator
com.pms.shared.health.S3HealthIndicator         implements HealthIndicator
com.pms.shared.health.DatabaseHealthIndicator   implements HealthIndicator
com.pms.shared.metrics.PmsMetricsRegistrar      @Component, registers Micrometer gauges + counters
com.pms.shared.tracing.TracingConfig            @Configuration, Brave sampler
com.pms.shared.logging.RequestLoggingFilter     OncePerRequestFilter, structured request/response logging
```

`OutboxHealthIndicator`:

```java
@Component
public class OutboxHealthIndicator implements HealthIndicator {
    @Override
    public Health health() {
        long failedCount = outboxRepository.countByStatus(OutboxStatus.FAILED);
        long pendingCount = outboxRepository.countByStatus(OutboxStatus.PENDING);
        if (failedCount > 10) {
            return Health.down()
                .withDetail("failedEvents", failedCount)
                .withDetail("pendingEvents", pendingCount)
                .build();
        }
        return Health.up()
            .withDetail("failedEvents", failedCount)
            .withDetail("pendingEvents", pendingCount)
            .build();
    }
}
```

Liveness vs readiness: `DatabaseHealthIndicator` and `OutboxHealthIndicator` are registered under `readiness` group only. Liveness group contains only a simple `PingHealthIndicator` — DB unavailability must not cause pod restart.

`application.yml` health group configuration:

```yaml
management:
  health:
    livenessstate:
      enabled: true
    readinessstate:
      enabled: true
  endpoint:
    health:
      group:
        liveness:
          include: livenessState
        readiness:
          include: readinessState, db, outbox, s3
  endpoints:
    web:
      exposure:
        include: health, metrics, info, prometheus
```

### 4. Database Migrations

No new application migrations. `V016` already created `shedlock` table in Sprint 10.

### 5. Unit Tests to Write

No new unit tests specific to this sprint. All new capability is infrastructure/integration.

### 6. Integration Tests to Write

**`HealthIndicatorIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL + Redis + MinIO):
- `actuator_health_allHealthy_returnsUP()`
- `actuator_health_readiness_DOWN_whenPostgresUnavailable()`
  - Stop PostgreSQL Testcontainer mid-test; verify `/actuator/health/readiness` returns DOWN
- `actuator_health_liveness_UP_evenWhenPostgresUnavailable()`
  - Same stopped container scenario; verify `/actuator/health/liveness` still returns UP
- `actuator_health_outbox_DOWN_when10FailedEventsExist()`
  - Insert 11 FAILED outbox events; verify OutboxHealthIndicator returns DOWN
- `actuator_metrics_customMetrics_visibleAtEndpoint()`

**`ArchUnitModuleBoundaryTest`** (ArchUnit, no Testcontainers):
- `meteringModule_doesNotImportFromContractPackage()`
- `meteringModule_doesNotImportFromProfitabilityPackage()`
- `profitabilityModule_onlyAccessesOtherModulesViaPublicServiceInterfaces()`
- `sharedKernel_doesNotImportFromAnyModule()`
- `noFieldInjection_constructorInjectionOnlyEverywhere()`
  - Asserts no `@Autowired` on fields anywhere in `com.pms`
- `allRestControllers_inApiSubpackage()`
- `allRepositories_inInfrastructurePersistenceSubpackage()`
- `domainPackages_doNotImportFromInfrastructurePackages()`

Testcontainers required (HealthIndicator tests): `PostgreSQLContainer`, `GenericContainer` (Redis), `MinIOContainer`.

### 7. Docker Compose Changes

Final `docker-compose.yml` is complete as shown in Appendix B. All services active including `app` and `minio-init`.

### 8. Definition of Done (Production Readiness Gate)

- [ ] All ArchUnit module boundary tests green in CI
- [ ] `/actuator/health` returns structured health with all four component statuses
- [ ] Liveness check does NOT fail when DB is unavailable (pod restart prevention)
- [ ] Custom Micrometer metrics visible at `/actuator/metrics`
- [ ] GitHub Actions deploy workflow deploys Docker image to ECS staging automatically on main push
- [ ] Production deploy requires manual approval (GitHub environment protection rule)
- [ ] `Dockerfile` multi-stage build: image size < 200MB (JRE only, no JDK in runtime stage)
- [ ] All ArchUnit boundary violations = 0 in CI output
- [ ] No `@Autowired` field injection anywhere in the codebase (ArchUnit test enforces)
- [ ] Pre-launch checklist items verified in staging environment

### 9. MVP Milestone Marker

**PRODUCTION READINESS MILESTONE:** System is observable, deployable, and ready for first user in staging. MVP is complete after staging sign-off.

---
## Sprint 13 — Notifications + Audit Log {#sprint-13}

### 1. Sprint Goal

Email notifications are reliable and the audit log captures all financial mutations with an ADMIN-only query endpoint.

### 2. Features to Implement

- `AuditEventConsumer`: consumes outbox events for all financial mutations, writes immutable `AuditEntry` records
- `AuditEntry` entity: `@Immutable` (Hibernate), append-only
- ADMIN-only audit log query endpoint: `GET /api/v1/admin/audit-log?entityType=&entityId=&page=&size=`
- AWS SES integration for production email (prod Spring profile)
- MailHog SMTP for dev profile (already in Docker Compose)
- Notification outbox consumer: `NotificationEventConsumer` handles `identity.user.registered` and `identity.password-reset.requested`
- Password change endpoint: `POST /api/v1/auth/change-password` (authenticated, requires current password)

### 3. Spring Boot Components to Create

```
com.pms.audit.domain.AuditEntry                                 @Entity, @Immutable
com.pms.audit.infrastructure.persistence.AuditRepository        JpaRepository (find only; no save by app code)
com.pms.audit.infrastructure.consumer.AuditEventConsumer         @Service, handles financial mutation events
com.pms.audit.api.AuditController                               @RestController, @PreAuthorize("hasRole('ADMIN')")
com.pms.identity.infrastructure.email.SesEmailService           @Service @Profile("prod"), AWS SES
com.pms.identity.infrastructure.notification.NotificationEventConsumer  @Service, handles user registration + reset events
com.pms.identity.application.ChangePasswordService              @Service
com.pms.identity.application.dto.ChangePasswordRequest          Java record
```

`AuditEventConsumer` handles these event types (all via outbox):
- `metering.meter-reading.recorded`
- `metering.tariff.created`
- `fixed-cost.period.started`
- `contract.created`
- `contract.terminated`
- `property.created`
- `identity.user.registered`
- `identity.password.changed`
- `identity.token-theft.detected`

`AuditEntry` immutability enforcement:

```java
@Entity
@Immutable  // Hibernate silently discards any UPDATE attempts — this is intentional
@Table(name = "audit_log", schema = "shared")
public class AuditEntry {
    // No setter methods. No @Version. Constructed once, never modified.
    // AuditRepository has no save(modifiedEntry) usage in application code.
}
```

### 4. Database Migrations

No new migrations. `shared.audit_log` was created in V003 (Sprint 1).

### 5. Unit Tests to Write

No new calculation-layer unit tests. Tests focus on consumer routing and immutability guarantees.

### 6. Integration Tests to Write

**`AuditLogIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `tariffCreation_producesAuditEntry_inAuditLog()`
- `contractCreation_producesAuditEntry_inAuditLog()`
- `meterReadingSubmission_producesAuditEntry_inAuditLog()`
- `auditEntry_immutable_hibernateDiscardsUpdate()`
  - Load `AuditEntry`, call `entry.setSomething()` (via reflection), save — verify DB row unchanged
- `GET_adminAuditLog_asAdmin_returns200_withEntries()`
- `GET_adminAuditLog_asUser_returns403()`
- `GET_adminAuditLog_unauthenticated_returns401()`
- `auditLog_pagination_defaultPageSize20_honoured()`

**`NotificationIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `userRegistered_outboxEvent_triggersEmailViaNoOpService_inTestProfile()`
- `passwordResetRequested_outboxEvent_triggersEmailViaNoOpService()`
- `changePassword_validCurrentPassword_changesPassword_revokesAllSessions()`
- `changePassword_wrongCurrentPassword_returns401()`

Testcontainers required: `PostgreSQLContainer`.

### 7. Docker Compose Changes

No new services. SES is prod-only (not in local compose).

### 8. Definition of Done

- [ ] Financial mutations produce audit entries (integration tests for tariff, contract, meter reading)
- [ ] `@Immutable` on `AuditEntry` — Hibernate discards updates (integration test proves it)
- [ ] ADMIN-only audit log endpoint enforced (403 for USER role)
- [ ] Password change endpoint: changes password + revokes all refresh tokens
- [ ] Notification consumer processes registration and password reset outbox events

### 9. MVP Milestone Marker

No milestone. Post-MVP enhancements.

---

## Sprint 14 — Reporting + Data Export {#sprint-14}

### 1. Sprint Goal

Users can export profitability reports as CSV and PDF covering any date range, with correct BigDecimal formatting.

### 2. Features to Implement

- CSV export: `GET /api/v1/properties/{id}/profitability/export?format=csv&from=&to=`
- PDF export: same endpoint with `format=pdf`
- Report structure: property details, period, income breakdown per contract, utility costs per meter chain, fixed costs per item, net profit, margin percentage
- BigDecimal formatting: plain decimal notation (no scientific notation), 2dp for money, 4dp for margin
- Report generation is synchronous in V1 (streaming response for large reports deferred to V2)

### 3. Spring Boot Components to Create

```
com.pms.profitability.application.ReportExportService           @Service
com.pms.profitability.infrastructure.export.CsvReportWriter     @Component, Apache Commons CSV
com.pms.profitability.infrastructure.export.PdfReportWriter     @Component, Apache PDFBox
com.pms.profitability.api.ReportExportController                @RestController (method on ProfitabilityController)
```

### 4. Database Migrations

No new migrations.

### 5. Unit Tests to Write

**`CsvReportWriterTest`**:
- `writeReport_validData_csvStructureCorrect()`
- `writeReport_bigDecimalFormatting_noScientificNotation()`
- `writeReport_bigDecimalFormatting_2dpForMoney()`
- `writeReport_emptyPeriod_noDataRows_headerRowPresent()`

**`PdfReportWriterTest`**:
- `writeReport_validData_pdfNotEmpty()`
- `writeReport_validData_pdfIsValidPdf()` — verify PDF magic bytes `%PDF`
- `writeReport_propertyNameInTitle()`

### 6. Integration Tests to Write

**`ReportExportIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `GET_export_csv_returns200_contentTypeCsv()`
- `GET_export_pdf_returns200_contentTypePdf()`
- `GET_export_foreignProperty_returns404()`
- `GET_export_invalidFormat_returns400()`

Testcontainers required: `PostgreSQLContainer`.

### 7. Docker Compose Changes

No changes.

### 8. Definition of Done

- [ ] CSV export produces correctly formatted file with all breakdown fields
- [ ] PDF export produces valid PDF with property and period in title
- [ ] No scientific notation in any numeric output (`toPlainString()` used throughout)
- [ ] Export endpoints enforce ownership (404 for foreign property)

### 9. MVP Milestone Marker

No milestone. Reporting capability added.

---

## Sprint 15 — Admin Panel + User Management {#sprint-15}

### 1. Sprint Goal

ADMIN users can view all properties across all users, read audit logs, manage user accounts, and replay failed outbox events.

### 2. Features to Implement

- `GET /api/v1/admin/properties`: list all properties across all users (no ownership filter) — FR-012
- `GET /api/v1/admin/users`: list all users with pagination — FR-007
- `PATCH /api/v1/admin/users/{id}/status`: ADMIN can suspend or reactivate user accounts
- `GET /api/v1/admin/outbox/failed`: list failed outbox events
- `POST /api/v1/admin/outbox/{id}/replay`: reset failed event to PENDING for reprocessing
- All admin endpoints: `@PreAuthorize("hasRole('ADMIN')")` + read-only for non-replay endpoints (A-10 resolution)

### 3. Spring Boot Components to Create

```
com.pms.identity.api.AdminUserController        @RestController, /api/v1/admin/users/**
com.pms.property.api.AdminPropertyController    @RestController, /api/v1/admin/properties/**
com.pms.shared.api.AdminOutboxController        @RestController, /api/v1/admin/outbox/**
com.pms.shared.application.OutboxAdminService   @Service, replay logic
```

### 4. Database Migrations

No new migrations.

### 5. Unit Tests to Write

**`OutboxAdminServiceTest`** (Mockito):
- `replayEvent_failedEvent_resetsToPending()`
- `replayEvent_sentEvent_throwsDomainException()` — cannot replay already-sent event
- `replayEvent_pendingEvent_throwsDomainException()` — already pending

### 6. Integration Tests to Write

**`AdminApiIntegrationTest`** (`@SpringBootTest` + Testcontainers PostgreSQL):
- `GET_adminProperties_asAdmin_returns200_allProperties()`
- `GET_adminProperties_asUser_returns403()`
- `GET_adminUsers_asAdmin_returns200_paginatedList()`
- `PATCH_adminUserStatus_asAdmin_suspendsUser()`
- `GET_adminOutboxFailed_returns200_failedEvents()`
- `POST_adminOutboxReplay_resetsEventToPending()`

Testcontainers required: `PostgreSQLContainer`.

### 7. Docker Compose Changes

No changes.

### 8. Definition of Done

- [ ] Admin property list returns all users' properties (no ownership filter)
- [ ] Admin user management: suspend/reactivate works
- [ ] Outbox replay: failed event reset to PENDING and reprocessed by OutboxWorker
- [ ] All admin endpoints return 403 for USER role

### 9. MVP Milestone Marker

No milestone. Admin capability added.

---

## Sprint 16 — Performance Testing + Optimisation {#sprint-16}

### 1. Sprint Goal

System handles 500 concurrent users without breaching SLOs: profitability calculation < 2s at P95, list endpoints < 500ms at P95.

### 2. Features to Implement

- Gatling or k6 load test scenarios: registration, login, property list, meter reading submission, profitability calculation
- HikariCP pool size tuning based on real load data (not theoretical)
- Slow query identification via PostgreSQL `pg_stat_statements` extension
- Additional indexes if `EXPLAIN ANALYZE` reveals sequential scans on hot paths
- Profitability calculation caching evaluation: measure uncached P95 under load; decide if Redis cache needed

### 3. Spring Boot Components to Create

No new production components. Load test scripts only.

### 4. Database Migrations

Conditional only: new indexes if `EXPLAIN ANALYZE` reveals missing ones on profitability calculation hot paths.

### 5. Unit Tests to Write

No new unit tests. Load test scripts are in `src/load-test/` directory.

### 6. Integration Tests to Write

**`PerformanceBenchmarkTest`** (`@SpringBootTest` + Testcontainers — run separately, not in default test task):
- `profitabilityCalculation_12Months_10Meters_365ReadingsEach_under2Seconds()`
  - Seeds 10 meter chains, 365 readings each, 12 months of tariff history
  - Measures `GET /profitability?from=2025-01-01&to=2025-12-31` response time
  - Asserts P50 < 500ms, P95 < 2000ms

### 7. Docker Compose Changes

No new services. Load tests run against staging environment.

### 8. Definition of Done

- [ ] k6/Gatling load test: 500 concurrent users, profitability P95 < 2s
- [ ] List endpoints P95 < 500ms under load
- [ ] HikariCP pool size documented in `application-prod.yml` with rationale
- [ ] No full sequential table scans on profitability hot paths (EXPLAIN ANALYZE output reviewed)
- [ ] Decision documented: profitability caching needed? yes/no with data

### 9. MVP Milestone Marker

No milestone. Performance validation.

---

## Sprints 17–18 — Identity Microservice Extraction {#sprints-17-18}

### 1. Sprint Goal

`IdentityModule` extracted as a standalone Spring Boot service. The remaining monolith validates JWT against the Identity service's JWKS endpoint. RabbitMQ introduced as the first message broker.

### 2. Trigger Condition

Extract only when: Auth P95 latency > 200ms sustained for 7 days, OR a security audit explicitly requires credential store isolation in a separate database. Do not extract speculatively.

### 3. Features to Implement (Sprint 17)

- New Gradle subproject: `identity-service` with its own `PmsIdentityApplication`
- Identity service owns `identity.*` PostgreSQL schema exclusively
- JWKS endpoint: `GET /.well-known/jwks.json` on Identity service (Nimbus JOSE)
- Spring Cloud Gateway introduction: replaces direct ALB → monolith routing
- Monolith: `JwtVerifier` changes from local PEM key loading to JWKS URI fetching with 1h cache
- Monolith: `IdentityQueryService` implementation changes from direct bean to Feign client

### 4. Features to Implement (Sprint 18)

- RabbitMQ introduced: `UserRegistered` event migrated from outbox to RabbitMQ exchange
- Spring Cloud Stream binder configuration (RabbitMQ)
- Dead-letter queue for `identity.events` exchange
- Remaining monolith Identity outbox events: migrate `identity.token-theft.detected` and `identity.password.changed` to RabbitMQ
- Feature flag: `identity-service.enabled` SSM parameter — monolith falls back to local beans if service unavailable

### 5. Database Migrations

Sprint 17: Identity service gets its own Flyway migration history. Monolith's `spring.flyway.schemas` list removes `identity`. No data migration needed (same RDS instance, different connection string per service).

### 6. Unit Tests to Write

**`IdentityServiceClientTest`** (Mockito):
- `findById_returnsUserSummary_fromFeign()`
- `findById_serviceUnavailable_throwsServiceUnavailableException()`
- `jwksEndpoint_returnsPublicKey_parseable()`

### 7. Integration Tests to Write

**`GatewayRoutingIntegrationTest`** (`@SpringBootTest` + Testcontainers):
- `authRequest_routedToIdentityService_notMonolith()`
- `propertyRequest_routedToMonolith()`
- `jwksEndpoint_returnsValidJwkSet()`

### 8. Definition of Done

- [ ] Identity service starts independently and passes own health check
- [ ] JWKS endpoint returns valid RSA public key in JWK format
- [ ] Monolith validates JWT against JWKS endpoint (not local key file)
- [ ] Monolith `IdentityQueryService` calls Identity service via Feign (integration test proves)
- [ ] RabbitMQ exchange `identity.events` created and `UserRegistered` message published
- [ ] Dead-letter queue configured and tested (simulate consumer failure)
- [ ] All existing tests still green after extraction

### 9. MVP Milestone Marker

**EXTRACTION MILESTONE:** First microservice extracted. Architecture proven extractable.

---

## Appendix A — AbstractIntegrationTest Base Class {#appendix-a}

### Full `AbstractIntegrationTest`

```java
package com.pms;

import org.junit.jupiter.api.TestInstance;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.containers.MinIOContainer;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Testcontainers;

/**
 * Base class for all integration tests.
 *
 * Static container fields ensure containers are started once per JVM and reused
 * across all test classes that extend this base — not once per test class.
 * Testcontainers Desktop reuse (.withReuse(true)) further speeds up local dev cycles.
 *
 * CI: TESTCONTAINERS_REUSE_ENABLE=false ensures clean state per CI run.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Testcontainers
@ActiveProfiles("test")
public abstract class AbstractIntegrationTest {

    static final PostgreSQLContainer<?> POSTGRES =
        new PostgreSQLContainer<>("postgres:16-alpine")
            .withDatabaseName("pms_test")
            .withUsername("pms_test")
            .withPassword("pms_test")
            .withReuse(true);

    @SuppressWarnings("resource")
    static final GenericContainer<?> REDIS =
        new GenericContainer<>("redis:7-alpine")
            .withExposedPorts(6379)
            .withReuse(true);

    static final MinIOContainer MINIO =
        new MinIOContainer("minio/minio:latest")
            .withUserName("minioadmin")
            .withPassword("minioadmin")
            .withReuse(true);

    static {
        POSTGRES.start();
        REDIS.start();
        MINIO.start();
    }

    @DynamicPropertySource
    static void configureProperties(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
        registry.add("spring.data.redis.host", REDIS::getHost);
        registry.add("spring.data.redis.port", () -> REDIS.getMappedPort(6379));
        registry.add("aws.s3.endpoint",
            () -> "http://" + MINIO.getHost() + ":" + MINIO.getMappedPort(9000));
        registry.add("aws.s3.access-key", () -> "minioadmin");
        registry.add("aws.s3.secret-key", () -> "minioadmin");
        registry.add("spring.profiles.active", () -> "test");
    }
}
```

### Lightweight `AbstractRepositoryTest` (PostgreSQL only)

```java
package com.pms;

import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Testcontainers;

/**
 * Lightweight base for @DataJpaTest slices.
 * Starts only PostgreSQL. No Redis, no MinIO.
 * Faster startup than AbstractIntegrationTest — use for repository layer tests.
 */
@DataJpaTest
@Testcontainers
@ActiveProfiles("test")
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
public abstract class AbstractRepositoryTest {

    static final PostgreSQLContainer<?> POSTGRES =
        new PostgreSQLContainer<>("postgres:16-alpine")
            .withDatabaseName("pms_test")
            .withUsername("pms_test")
            .withPassword("pms_test")
            .withReuse(true);

    static {
        POSTGRES.start();
    }

    @DynamicPropertySource
    static void configureProperties(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
    }
}
```

---

## Appendix B — Complete docker-compose.yml {#appendix-b}

Final `docker-compose.yml` for Sprint 12+ (all services active):

```yaml
version: '3.9'

services:
  app:
    build: .
    ports: ["8080:8080"]
    environment:
      SPRING_PROFILES_ACTIVE: dev
      SPRING_DATASOURCE_URL: jdbc:postgresql://postgres:5432/pms
      SPRING_DATASOURCE_USERNAME: pms
      SPRING_DATASOURCE_PASSWORD: pms
      SPRING_DATA_REDIS_HOST: redis
      SPRING_DATA_REDIS_PORT: 6379
      AWS_S3_ENDPOINT: http://minio:9000
      AWS_S3_ACCESS_KEY: minioadmin
      AWS_S3_SECRET_KEY: minioadmin
      JWT_PRIVATE_KEY: ${JWT_PRIVATE_KEY}
      JWT_PUBLIC_KEY: ${JWT_PUBLIC_KEY}
      SPRING_MAIL_HOST: mailhog
      SPRING_MAIL_PORT: 1025
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      minio:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8080/actuator/health/liveness"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 60s
    restart: unless-stopped

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: pms
      POSTGRES_USER: pms
      POSTGRES_PASSWORD: pms
    ports: ["5432:5432"]
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD", "pg_isready", "-U", "pms"]
      interval: 5s
      timeout: 3s
      retries: 5

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5

  minio:
    image: minio/minio:latest
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: minioadmin
      MINIO_ROOT_PASSWORD: minioadmin
    ports: ["9000:9000", "9001:9001"]
    volumes:
      - minio_data:/data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 5s
      timeout: 3s
      retries: 5

  minio-init:
    image: minio/mc:latest
    depends_on:
      minio:
        condition: service_healthy
    entrypoint: >
      /bin/sh -c "
      mc alias set local http://minio:9000 minioadmin minioadmin;
      mc mb local/pms-uploads-dev --ignore-existing;
      mc anonymous set none local/pms-uploads-dev;
      echo 'MinIO bucket initialised';
      exit 0;"
    restart: on-failure

  mailhog:
    image: mailhog/mailhog:latest
    ports: ["1025:1025", "8025:8025"]

volumes:
  postgres_data:
  redis_data:
  minio_data:
```

`Dockerfile` (multi-stage, Sprint 12):

```dockerfile
# Stage 1: Build
FROM eclipse-temurin:21-jdk-alpine AS build
WORKDIR /app
COPY gradlew settings.gradle.kts build.gradle.kts ./
COPY gradle/ gradle/
RUN ./gradlew dependencies --no-daemon 2>/dev/null || true
COPY src/ src/
RUN ./gradlew bootJar --no-daemon -x test

# Stage 2: Runtime — JRE only, minimal attack surface
FROM eclipse-temurin:21-jre-alpine AS runtime
RUN addgroup -S pms && adduser -S pms -G pms
WORKDIR /app
COPY --from=build /app/build/libs/*.jar app.jar
USER pms
EXPOSE 8080
ENTRYPOINT ["java", \
  "-XX:+UseContainerSupport", \
  "-XX:MaxRAMPercentage=75.0", \
  "-Djava.security.egd=file:/dev/./urandom", \
  "-jar", "app.jar"]
```

---

## Appendix C — GitHub Actions CI Pipeline {#appendix-c}

### `.github/workflows/ci.yml`

```yaml
name: CI

on:
  push:
    branches: ["**"]
  pull_request:
    branches: [main]

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  unit-tests:
    name: Unit Tests
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Java 21
        uses: actions/setup-java@v4
        with:
          java-version: '21'
          distribution: 'temurin'
          cache: gradle

      - name: Run unit tests
        run: ./gradlew test -x integrationTest --parallel

      - name: Upload unit test results
        uses: actions/upload-artifact@v4
        if: failure()
        with:
          name: unit-test-results
          path: build/reports/tests/test/

  integration-tests:
    name: Integration Tests
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Java 21
        uses: actions/setup-java@v4
        with:
          java-version: '21'
          distribution: 'temurin'
          cache: gradle

      - name: Run integration tests
        run: ./gradlew integrationTest
        env:
          TESTCONTAINERS_REUSE_ENABLE: "false"

      - name: Upload integration test results
        uses: actions/upload-artifact@v4
        if: failure()
        with:
          name: integration-test-results
          path: build/reports/tests/integrationTest/

  build-image:
    name: Build Docker Image
    runs-on: ubuntu-latest
    needs: [unit-tests, integration-tests]
    if: github.ref == 'refs/heads/main'
    steps:
      - uses: actions/checkout@v4

      - name: Set up Java 21
        uses: actions/setup-java@v4
        with:
          java-version: '21'
          distribution: 'temurin'
          cache: gradle

      - name: Build JAR
        run: ./gradlew bootJar -x test

      - name: Build Docker image
        run: docker build -t pms-backend:${{ github.sha }} .

      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: eu-central-1

      - name: Push to ECR
        run: |
          aws ecr get-login-password --region eu-central-1 \
            | docker login --username AWS --password-stdin ${{ secrets.ECR_REGISTRY }}
          docker tag pms-backend:${{ github.sha }} \
            ${{ secrets.ECR_REGISTRY }}/pms-backend:${{ github.sha }}
          docker push ${{ secrets.ECR_REGISTRY }}/pms-backend:${{ github.sha }}

  deploy-staging:
    name: Deploy to Staging
    runs-on: ubuntu-latest
    needs: build-image
    environment: staging
    steps:
      - uses: actions/checkout@v4

      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: eu-central-1

      - name: Update ECS task definition with new image
        id: render-task-def
        uses: aws-actions/amazon-ecs-render-task-definition@v1
        with:
          task-definition: .aws/task-definition-staging.json
          container-name: pms-backend
          image: ${{ secrets.ECR_REGISTRY }}/pms-backend:${{ github.sha }}

      - name: Deploy to ECS staging
        uses: aws-actions/amazon-ecs-deploy-task-definition@v1
        with:
          task-definition: ${{ steps.render-task-def.outputs.task-definition }}
          service: pms-backend-staging
          cluster: pms-staging
          wait-for-service-stability: true

  deploy-production:
    name: Deploy to Production
    runs-on: ubuntu-latest
    needs: deploy-staging
    environment: production    # GitHub environment with required reviewer — manual approval gate
    steps:
      - uses: actions/checkout@v4

      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: eu-central-1

      - name: Update ECS task definition with new image
        id: render-task-def
        uses: aws-actions/amazon-ecs-render-task-definition@v1
        with:
          task-definition: .aws/task-definition-prod.json
          container-name: pms-backend
          image: ${{ secrets.ECR_REGISTRY }}/pms-backend:${{ github.sha }}

      - name: Deploy to ECS production
        uses: aws-actions/amazon-ecs-deploy-task-definition@v1
        with:
          task-definition: ${{ steps.render-task-def.outputs.task-definition }}
          service: pms-backend-prod
          cluster: pms-prod
          wait-for-service-stability: true
```

### `build.gradle.kts` — Separate Unit and Integration Test Tasks

```kotlin
plugins {
    id("org.springframework.boot") version "3.3.5"
    id("io.spring.dependency-management") version "1.1.6"
    kotlin("jvm") version "1.9.25"
    kotlin("plugin.spring") version "1.9.25"
    java
}

group = "com.pms"
version = "0.0.1-SNAPSHOT"

java {
    toolchain {
        languageVersion = JavaLanguageVersion.of(21)
    }
}

repositories {
    mavenCentral()
}

dependencies {
    implementation("org.springframework.boot:spring-boot-starter-web")
    implementation("org.springframework.boot:spring-boot-starter-data-jpa")
    implementation("org.springframework.boot:spring-boot-starter-security")
    implementation("org.springframework.boot:spring-boot-starter-validation")
    implementation("org.springframework.boot:spring-boot-starter-actuator")
    implementation("org.springframework.boot:spring-boot-starter-mail")
    implementation("org.springframework.boot:spring-boot-starter-data-redis")
    implementation("org.flywaydb:flyway-core")
    implementation("org.flywaydb:flyway-database-postgresql")
    implementation("org.postgresql:postgresql")
    implementation("com.nimbusds:nimbus-jose-jwt:9.40")
    implementation("net.javacrumbs.shedlock:shedlock-spring:5.16.0")
    implementation("net.javacrumbs.shedlock:shedlock-provider-jdbc-template:5.16.0")
    implementation("net.javacrumbs.shedlock:shedlock-provider-redis-spring:5.16.0")
    implementation("com.bucket4j:bucket4j-redis:8.10.1")
    implementation("software.amazon.awssdk:s3:2.26.25")
    implementation("net.logstash.logback:logstash-logback-encoder:7.4")
    implementation("io.micrometer:micrometer-tracing-bridge-brave")

    testImplementation("org.springframework.boot:spring-boot-starter-test")
    testImplementation("org.springframework.security:spring-security-test")
    testImplementation("org.testcontainers:junit-jupiter")
    testImplementation("org.testcontainers:postgresql")
    testImplementation("org.testcontainers:minio")
    testImplementation("com.tngtech.archunit:archunit-junit5:1.3.0")
}

// -----------------------------------------------------------------------
// Integration test source set — separate from unit tests
// -----------------------------------------------------------------------
sourceSets {
    create("integrationTest") {
        java.srcDir("src/integrationTest/java")
        resources.srcDir("src/integrationTest/resources")
        compileClasspath += sourceSets["main"].output + sourceSets["test"].output
        runtimeClasspath += sourceSets["main"].output + sourceSets["test"].output
    }
}

configurations {
    getByName("integrationTestImplementation") {
        extendsFrom(configurations["testImplementation"])
    }
    getByName("integrationTestRuntimeOnly") {
        extendsFrom(configurations["testRuntimeOnly"])
    }
}

// Unit test task — excludes integration tests
tasks.named<Test>("test") {
    useJUnitPlatform {
        excludeTags("integration")
    }
    jvmArgs("-XX:+EnableDynamicAgentLoading")
}

// Integration test task — includes only @Tag("integration") tests
val integrationTest by tasks.registering(Test::class) {
    description = "Runs integration tests with Testcontainers."
    group = "verification"
    testClassesDirs = sourceSets["integrationTest"].output.classesDirs
    classpath = sourceSets["integrationTest"].runtimeClasspath
    shouldRunAfter("test")
    useJUnitPlatform {
        includeTags("integration")
    }
    jvmArgs("-XX:+EnableDynamicAgentLoading")
    systemProperty("testcontainers.reuse.enable",
        System.getenv("TESTCONTAINERS_REUSE_ENABLE") ?: "true")
}

tasks.named("check") {
    dependsOn(integrationTest)
}
```

Integration test classes must be annotated with `@Tag("integration")`:

```java
@Tag("integration")
public class OutboxRepositoryIntegrationTest extends AbstractRepositoryTest {
    // ...
}
```

---

## Appendix D — Testing Pyramid Summary {#appendix-d}

| Sprint | Unit Tests | Integration Tests | Total | New Testcontainers Used |
|--------|-----------|-------------------|-------|------------------------|
| 1  | 23 | 5  | 28  | PostgreSQL |
| 2  | 18 | 10 | 28  | PostgreSQL |
| 3  | 14 | 16 | 30  | PostgreSQL |
| 4  | 15 | 15 | 30  | PostgreSQL |
| 5  | 10 | 7  | 17  | PostgreSQL |
| 6  | 14 | 9  | 23  | PostgreSQL |
| 7  | 14 | 10 | 24  | MinIO |
| 8  | 16 | 11 | 27  | PostgreSQL, Redis |
| 9  | 20 | 10 | 30  | PostgreSQL |
| 10 | 35 | 12 | 47  | PostgreSQL, Redis, MinIO |
| 11 | 12 | 16 | 28  | PostgreSQL, Redis |
| 12 | 0  | 12 | 12  | PostgreSQL, Redis, MinIO |
| **Cumulative at Sprint 10 (MVP)** | **~163** | **~105** | **~268** | |
| **Cumulative at Sprint 12 (Prod-ready)** | **~175** | **~133** | **~308** | |
| 13 | 0  | 10 | 10  | PostgreSQL |
| 14 | 6  | 4  | 10  | PostgreSQL |
| 15 | 4  | 6  | 10  | PostgreSQL |
| 16 | 0  | 2  | 2   | PostgreSQL |
| 17–18 | 6 | 4 | 10 | PostgreSQL |
| **Final cumulative (Sprint 18)** | **~191** | **~159** | **~350** | |

Notes:
- Unit test counts include all method-level tests, not just class counts.
- Integration test counts are scenario counts (each scenario = one `@Test` method).
- Sprint 12 has no unit tests because all Sprint 12 work is infrastructure integration (health indicators, ArchUnit, metrics).
- ArchUnit tests are counted as integration tests for Sprint 12 even though they require no Testcontainers.
- Counts are estimates; actual numbers will vary as edge cases are discovered during implementation.

---

## Appendix E — MVP Definition {#appendix-e}

### What MVP Means for This Project

MVP is complete when: **Sprints 1–10 are all green** AND **Sprint 12 production readiness checklist is signed off in staging**.

Sprint 11 (security hardening) is technically optional for the first staging deployment but must be completed before any real user data is handled. The recommended sequence is: complete Sprint 11 before Sprint 12 production deploy.

### Minimum Features for First User

All of the following must be in place before a real user can be onboarded:

1. **Registration and login** (Sprints 2–3): user can create an account, verify email, log in, and receive JWT tokens.
2. **Property management** (Sprint 4): user can create properties and manage equipment.
3. **Meter installation and readings** (Sprints 5–6): user can install meters, submit readings, and replace meters.
4. **Utility tariffs and fixed costs** (Sprint 8): user can configure tariffs and recurring costs.
5. **Tenants and contracts** (Sprint 9): user can create tenants, assign occupancy, and create contracts.
6. **File uploads** (Sprint 7): user can attach photos to meter readings and upload contract documents.
7. **Profitability calculation** (Sprint 10): user can request a profitability report for any date range.
8. **System is observable** (Sprint 12): health checks, metrics, and structured logging are in place.
9. **System is deployable** (Sprint 12): ECS Fargate deployment via GitHub Actions works.

### Explicitly NOT Required for MVP

The following are confirmed post-MVP. No sprint before Sprint 13 needs to implement them:

- Email notifications for contract expiry or meter reading reminders (Sprint 13)
- PDF and CSV report export (Sprint 14)
- Admin management panel (Sprint 15)
- Audit log query endpoint (Sprint 13)
- Multi-currency support within one property (Phase 11 deferred list)
- Retroactive meter reading insertion (Phase 11 resolved A-04: not allowed in V1)
- GDPR data export workflow (post-MVP backlog)
- Equipment depreciation in profitability calculations (Phase 11 resolved A-13: not in V1)
- Contract amendment (FR-033 deferred from MVP per Phase 1 MVP scope list)
- Mobile application

### Sprint-to-Milestone Mapping

| Milestone | Sprint | Description |
|-----------|--------|-------------|
| IAM Complete | Sprint 3 | Full authentication, JWT, refresh token rotation |
| Property Complete | Sprint 4 | Properties, equipment, ownership isolation |
| Metering Complete | Sprint 6 | Meter chains, readings, replacement, outbox |
| File Storage Complete | Sprint 7 | Pre-signed URLs, MinIO, orphan cleanup |
| Financial Config Complete | Sprint 8 | Tariffs, fixed costs, rate limiting |
| Tenant + Contract Complete | Sprint 9 | Occupancy, contracts, income calculation service |
| **MVP Core** | **Sprint 10** | **End-to-end profitability calculation working** |
| Security Hardened | Sprint 11 | All Phase 10 critical/high findings resolved |
| **Production Ready** | **Sprint 12** | **Observable, deployable, staging sign-off** |
| Notifications + Audit | Sprint 13 | Email notifications, audit log endpoint |
| Reporting | Sprint 14 | CSV + PDF export |
| Admin Panel | Sprint 15 | Admin endpoints, outbox replay |
| Performance Validated | Sprint 16 | SLOs confirmed under load |
| **First Microservice** | **Sprint 18** | **Identity extracted, RabbitMQ introduced** |

### Total Calendar Time

At 2 weeks per sprint, 18 sprints = 36 weeks = approximately 9 months for a 2-developer team.

MVP Core (Sprint 10) = 20 weeks = 5 months.
Production Ready (Sprint 12) = 24 weeks = 6 months.

These estimates assume full-time development. Part-time development doubles calendar time.
