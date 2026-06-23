# PMS Phase 4 — Database Schema Design

**Document version:** 1.0
**Date:** 2026-03-14
**Based on:** Phase 1 (Problem Analyst), Phase 2 (DDD), Phase 3 (Backend Architecture)
**Author role:** Database Optimizer
**Target database:** PostgreSQL 16
**ORM:** Hibernate 6 via Spring Data JPA (Spring Boot 3.3+)

---

## Table of Contents

1. [Schema Overview](#1-schema-overview)
2. [Full Table Definitions](#2-full-table-definitions)
   - 2.1 [identity schema](#21-identity-schema)
   - 2.2 [property schema](#22-property-schema)
   - 2.3 [metering schema](#23-metering-schema)
   - 2.4 [fixed_cost schema](#24-fixed_cost-schema)
   - 2.5 [occupancy schema](#25-occupancy-schema)
   - 2.6 [contract schema](#26-contract-schema)
   - 2.7 [profitability schema](#27-profitability-schema)
   - 2.8 [shared schema](#28-shared-schema)
3. [All Constraints](#3-all-constraints)
4. [Index Strategy](#4-index-strategy)
5. [ERD in Text ASCII](#5-erd-in-text-ascii)
6. [ERD in Mermaid](#6-erd-in-mermaid)
7. [Historical Data Strategy](#7-historical-data-strategy)
8. [Flyway Migration File List](#8-flyway-migration-file-list)
9. [JPA Entity Mapping Notes](#9-jpa-entity-mapping-notes)
10. [Open Questions Impact](#10-open-questions-impact)

---

## 1. Schema Overview

### PostgreSQL Schemas and Module Ownership

| PostgreSQL Schema | Owning Module         | Java Package            | Purpose                                     |
|-------------------|-----------------------|-------------------------|---------------------------------------------|
| `identity`        | IdentityModule        | `com.pms.identity`      | User accounts, credentials, tokens          |
| `property`        | PropertyModule        | `com.pms.property`      | Properties and equipment                    |
| `metering`        | MeteringModule        | `com.pms.metering`      | Meter chains, meters, readings, tariffs     |
| `fixed_cost`      | FixedCostModule       | `com.pms.fixedcost`     | Fixed cost items and versioned periods      |
| `occupancy`       | OccupancyModule       | `com.pms.occupancy`     | Tenants and occupancy periods               |
| `contract`        | ContractModule        | `com.pms.contract`      | Contracts, tenant associations, documents  |
| `profitability`   | ProfitabilityModule   | `com.pms.profitability` | Snapshot cache (V2 only; table created V1) |
| `shared`          | Shared/Infrastructure | `com.pms.shared`        | Outbox events and audit log                |

### Cross-Schema Reference Rules

No FOREIGN KEY constraints cross schema boundaries. Cross-module references store only the UUID of the referenced entity as a plain column with no `REFERENCES` clause. Referential integrity across modules is enforced exclusively at the application layer.

Rationale (NFR-012, NFR-013): a modular monolith must be extractable to microservices without schema surgery. Cross-schema FK constraints create coupling that cannot survive schema separation into independent databases. When a module is extracted, the UUID becomes a network reference.

Enforcement mechanisms in place of cross-schema FKs:
- Application ownership checks (`propertyAuthorizationService.verifyAccess()`) before every write.
- ArchUnit tests preventing direct cross-module JPA entity access.
- Column comments in every DDL file explicitly naming the logically referenced table.
- Pre-insert checks via the owning module's query service interface for critical paths.

### Naming Conventions

| Object                  | Convention          | Example                              |
|-------------------------|---------------------|--------------------------------------|
| Tables                  | `snake_case`, plural | `meter_readings`                    |
| Columns                 | `snake_case`        | `reading_value`, `owner_user_id`     |
| Primary key constraint  | `pk_{table}`        | `pk_meter_readings`                  |
| Unique constraint       | `uq_{table}_{cols}` | `uq_meters_chain_serial`             |
| Check constraint        | `ck_{table}_{rule}` | `ck_tariffs_price_nonneg`            |
| FK (within schema only) | `fk_{table}_{ref}`  | `fk_meters_meter_chains`             |
| Index                   | `ix_{table}_{cols}` | `ix_meter_readings_chain_date`       |
| Partial index           | `ix_{table}_{cols}_{qual}` | `ix_meters_chain_active`      |
| Exclusion constraint    | `excl_{table}_{rule}` | `excl_utility_tariffs_no_overlap`  |
| Trigger                 | `trg_{table}_{event}` | `trg_properties_updated_at`        |
| Enum stored values      | `SCREAMING_SNAKE_CASE` | `'ACTIVE'`, `'RETIRED'`          |

---

## 2. Full Table Definitions

### Bootstrap: Extensions and Shared Trigger

```sql
-- V0__bootstrap.sql
-- PostgreSQL 16 provides gen_random_uuid() natively.
-- btree_gist is required for EXCLUDE USING gist on non-geometric types.
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- Shared trigger function used by every table with an updated_at column.
CREATE OR REPLACE FUNCTION shared.set_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;
```

---

### 2.1 identity schema

```sql
-- =============================================================
-- V1__create_identity_schema.sql
-- Module: IdentityModule
-- =============================================================
CREATE SCHEMA IF NOT EXISTS identity;

-- -----------------------------------------------------------
-- Table: identity.user_accounts
-- Aggregate root: UserAccount
-- JPA Entity: com.pms.identity.infrastructure.persistence.UserAccountJpaEntity
-- -----------------------------------------------------------
CREATE TABLE identity.user_accounts (
    id             UUID         NOT NULL DEFAULT gen_random_uuid(),
    email          VARCHAR(254) NOT NULL,
    password_hash  VARCHAR(255) NOT NULL,   -- Argon2id; plaintext never stored
    role           VARCHAR(20)  NOT NULL DEFAULT 'USER',
    status         VARCHAR(30)  NOT NULL DEFAULT 'PENDING_VERIFICATION',
    first_name     VARCHAR(100) NOT NULL,
    last_name      VARCHAR(100) NOT NULL,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    deleted_at     TIMESTAMPTZ  NULL,       -- soft delete

    CONSTRAINT pk_user_accounts       PRIMARY KEY (id),
    CONSTRAINT uq_user_accounts_email UNIQUE (email),
    CONSTRAINT ck_user_accounts_role
        CHECK (role IN ('USER', 'ADMIN')),
    CONSTRAINT ck_user_accounts_status
        CHECK (status IN ('PENDING_VERIFICATION', 'ACTIVE', 'SUSPENDED')),
    CONSTRAINT ck_user_accounts_email_length
        CHECK (char_length(email) >= 3)
);

CREATE TRIGGER trg_user_accounts_updated_at
    BEFORE UPDATE ON identity.user_accounts
    FOR EACH ROW EXECUTE FUNCTION shared.set_updated_at();

-- login lookup and duplicate-email check
CREATE INDEX ix_user_accounts_email_active
    ON identity.user_accounts (email)
    WHERE deleted_at IS NULL;

-- ADMIN list-users filtered by status
CREATE INDEX ix_user_accounts_status
    ON identity.user_accounts (status)
    WHERE deleted_at IS NULL;

-- -----------------------------------------------------------
-- Table: identity.refresh_tokens
-- Entity: RefreshToken (child of UserAccount aggregate)
-- JPA Entity: com.pms.identity.infrastructure.persistence.RefreshTokenJpaEntity
-- -----------------------------------------------------------
CREATE TABLE identity.refresh_tokens (
    id           UUID         NOT NULL DEFAULT gen_random_uuid(),
    user_id      UUID         NOT NULL,
    -- logical FK: identity.user_accounts.id
    token_hash   VARCHAR(255) NOT NULL,   -- Argon2id hash; plaintext returned to client once only
    expires_at   TIMESTAMPTZ  NOT NULL,
    revoked_at   TIMESTAMPTZ  NULL,
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_refresh_tokens            PRIMARY KEY (id),
    CONSTRAINT uq_refresh_tokens_hash       UNIQUE (token_hash),
    CONSTRAINT ck_refresh_tokens_expiry     CHECK (expires_at > created_at)
);

-- find active tokens for logout/refresh
CREATE INDEX ix_refresh_tokens_user_active
    ON identity.refresh_tokens (user_id)
    WHERE revoked_at IS NULL;

-- token lookup during refresh flow
CREATE INDEX ix_refresh_tokens_hash
    ON identity.refresh_tokens (token_hash)
    WHERE revoked_at IS NULL;

-- -----------------------------------------------------------
-- Table: identity.email_verification_tokens
-- JPA Entity: com.pms.identity.infrastructure.persistence.EmailVerificationTokenJpaEntity
-- -----------------------------------------------------------
CREATE TABLE identity.email_verification_tokens (
    id          UUID         NOT NULL DEFAULT gen_random_uuid(),
    user_id     UUID         NOT NULL,
    -- logical FK: identity.user_accounts.id
    token_hash  VARCHAR(255) NOT NULL,   -- SHA-256 of the one-time token sent by email
    expires_at  TIMESTAMPTZ  NOT NULL,   -- TTL: 24 hours (FR-002)
    used_at     TIMESTAMPTZ  NULL,       -- non-null = consumed; prevents reuse
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_email_verification_tokens       PRIMARY KEY (id),
    CONSTRAINT uq_email_verification_tokens_hash  UNIQUE (token_hash),
    CONSTRAINT ck_email_verification_tokens_expiry CHECK (expires_at > created_at)
);

-- token lookup during email verification (primary query path)
CREATE INDEX ix_email_verification_tokens_hash
    ON identity.email_verification_tokens (token_hash)
    WHERE used_at IS NULL;

-- check if pending verification exists for a user
CREATE INDEX ix_email_verification_tokens_user
    ON identity.email_verification_tokens (user_id)
    WHERE used_at IS NULL;

-- -----------------------------------------------------------
-- Table: identity.password_reset_tokens
-- JPA Entity: com.pms.identity.infrastructure.persistence.PasswordResetTokenJpaEntity
-- -----------------------------------------------------------
CREATE TABLE identity.password_reset_tokens (
    id          UUID         NOT NULL DEFAULT gen_random_uuid(),
    user_id     UUID         NOT NULL,
    -- logical FK: identity.user_accounts.id
    token_hash  VARCHAR(255) NOT NULL,   -- SHA-256 of the one-time reset token
    expires_at  TIMESTAMPTZ  NOT NULL,   -- TTL: 1 hour (FR-005)
    used_at     TIMESTAMPTZ  NULL,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_password_reset_tokens       PRIMARY KEY (id),
    CONSTRAINT uq_password_reset_tokens_hash  UNIQUE (token_hash),
    CONSTRAINT ck_password_reset_tokens_expiry CHECK (expires_at > created_at)
);

-- token lookup during reset flow
CREATE INDEX ix_password_reset_tokens_hash
    ON identity.password_reset_tokens (token_hash)
    WHERE used_at IS NULL;

-- invalidate all tokens for a user on password change (FR-006)
CREATE INDEX ix_password_reset_tokens_user
    ON identity.password_reset_tokens (user_id)
    WHERE used_at IS NULL;
```

---

### 2.2 property schema

```sql
-- =============================================================
-- V2__create_property_schema.sql
-- Module: PropertyModule
-- =============================================================
CREATE SCHEMA IF NOT EXISTS property;

-- -----------------------------------------------------------
-- Table: property.properties
-- Aggregate root: Property
-- JPA Entity: com.pms.property.infrastructure.persistence.PropertyJpaEntity
-- -----------------------------------------------------------
CREATE TABLE property.properties (
    id             UUID         NOT NULL DEFAULT gen_random_uuid(),
    owner_user_id  UUID         NOT NULL,
    -- logical FK: identity.user_accounts.id (cross-schema; no DB constraint)
    name           VARCHAR(200) NOT NULL,
    street         VARCHAR(255) NOT NULL,
    city           VARCHAR(100) NOT NULL,
    postal_code    VARCHAR(20)  NOT NULL,
    country        CHAR(2)      NOT NULL,   -- ISO 3166-1 alpha-2
    description    TEXT         NULL,
    status         VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE',
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    deleted_at     TIMESTAMPTZ  NULL,       -- soft delete; retained >= 2 years (NFR-009)

    CONSTRAINT pk_properties          PRIMARY KEY (id),
    CONSTRAINT ck_properties_status
        CHECK (status IN ('ACTIVE', 'SOFT_DELETED')),
    CONSTRAINT ck_properties_country
        CHECK (country ~ '^[A-Z]{2}$'),
    CONSTRAINT ck_properties_name_nonempty
        CHECK (char_length(trim(name)) > 0)
);

CREATE TRIGGER trg_properties_updated_at
    BEFORE UPDATE ON property.properties
    FOR EACH ROW EXECUTE FUNCTION shared.set_updated_at();

-- list active properties for a USER (FR-011 primary path)
CREATE INDEX ix_properties_owner_active
    ON property.properties (owner_user_id)
    WHERE deleted_at IS NULL;

-- ADMIN list all; USER list including soft-deleted (history)
CREATE INDEX ix_properties_owner_all
    ON property.properties (owner_user_id, created_at DESC);

-- -----------------------------------------------------------
-- Table: property.equipment
-- Entity: Equipment (child of Property aggregate)
-- JPA Entity: com.pms.property.infrastructure.persistence.EquipmentJpaEntity
-- -----------------------------------------------------------
CREATE TABLE property.equipment (
    id              UUID          NOT NULL DEFAULT gen_random_uuid(),
    property_id     UUID          NOT NULL,
    name            VARCHAR(200)  NOT NULL,
    description     TEXT          NULL,
    category        VARCHAR(100)  NULL,
    serial_number   VARCHAR(100)  NULL,
    purchase_date   DATE          NULL,
    purchase_price  NUMERIC(20,2) NULL,
    currency_code   CHAR(3)       NULL,   -- ISO 4217; required when purchase_price is set
    notes           TEXT          NULL,
    installed_at    DATE          NULL,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT now(),
    deleted_at      TIMESTAMPTZ   NULL,

    CONSTRAINT pk_equipment               PRIMARY KEY (id),
    CONSTRAINT fk_equipment_properties
        FOREIGN KEY (property_id) REFERENCES property.properties (id)
        ON DELETE RESTRICT,
    CONSTRAINT ck_equipment_purchase_price
        CHECK (purchase_price IS NULL OR purchase_price >= 0),
    CONSTRAINT ck_equipment_currency
        CHECK (currency_code IS NULL OR currency_code ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_equipment_currency_price_paired
        CHECK (
            (purchase_price IS NULL AND currency_code IS NULL) OR
            (purchase_price IS NOT NULL AND currency_code IS NOT NULL)
        ),
    CONSTRAINT ck_equipment_name_nonempty
        CHECK (char_length(trim(name)) > 0)
);

CREATE TRIGGER trg_equipment_updated_at
    BEFORE UPDATE ON property.equipment
    FOR EACH ROW EXECUTE FUNCTION shared.set_updated_at();

-- list active equipment for a property (FR-038)
CREATE INDEX ix_equipment_property_active
    ON property.equipment (property_id)
    WHERE deleted_at IS NULL;

-- history view including soft-deleted
CREATE INDEX ix_equipment_property_all
    ON property.equipment (property_id, created_at DESC);
```

---

### 2.3 metering schema

```sql
-- =============================================================
-- V3__create_metering_schema.sql
-- Module: MeteringModule
-- NOTE: Contains GIST exclusion constraint on utility_tariffs.
--       Cannot be auto-generated by Hibernate/JPA.
--       Requires btree_gist extension (created in V0).
-- =============================================================
CREATE SCHEMA IF NOT EXISTS metering;

-- -----------------------------------------------------------
-- Table: metering.meter_chains
-- Aggregate root: MeterChain
-- JPA Entity: com.pms.metering.infrastructure.persistence.MeterChainJpaEntity
-- -----------------------------------------------------------
-- MeterChain is the stable logical identity for a measurement point at a property.
-- Its ID persists across physical meter replacements. All consumption history
-- attaches to meter_chain_id, not to individual meter IDs.
CREATE TABLE metering.meter_chains (
    id               UUID        NOT NULL DEFAULT gen_random_uuid(),
    property_id      UUID        NOT NULL,
    -- logical FK: property.properties.id (cross-schema; no DB constraint)
    utility_type     VARCHAR(30) NOT NULL,
    unit_of_measure  VARCHAR(20) NOT NULL,   -- e.g. kWh, m3, GJ
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at       TIMESTAMPTZ NULL,

    CONSTRAINT pk_meter_chains          PRIMARY KEY (id),
    CONSTRAINT ck_meter_chains_utility_type
        CHECK (utility_type IN (
            'ELECTRICITY', 'GAS', 'COLD_WATER', 'HOT_WATER', 'HEAT', 'OTHER'
        )),
    CONSTRAINT ck_meter_chains_unit_nonempty
        CHECK (char_length(trim(unit_of_measure)) > 0)
);

-- One active chain per (property, utility_type); enforced by partial unique index.
-- NOTE: requires Flyway migration, not JPA-generated.
CREATE UNIQUE INDEX uq_meter_chains_property_type_active
    ON metering.meter_chains (property_id, utility_type)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_meter_chains_updated_at
    BEFORE UPDATE ON metering.meter_chains
    FOR EACH ROW EXECUTE FUNCTION shared.set_updated_at();

-- list active meter chains for a property (primary path for all metering queries)
CREATE INDEX ix_meter_chains_property_active
    ON metering.meter_chains (property_id)
    WHERE deleted_at IS NULL;

-- -----------------------------------------------------------
-- Table: metering.meters
-- Entity: Meter (child of MeterChain aggregate)
-- JPA Entity: com.pms.metering.infrastructure.persistence.MeterJpaEntity
-- -----------------------------------------------------------
CREATE TABLE metering.meters (
    id               UUID         NOT NULL DEFAULT gen_random_uuid(),
    meter_chain_id   UUID         NOT NULL,
    serial_number    VARCHAR(100) NOT NULL,
    status           VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE',
    installed_at     DATE         NOT NULL,
    retired_at       DATE         NULL,   -- immutable once set; only transition: ACTIVE -> RETIRED
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_meters               PRIMARY KEY (id),
    CONSTRAINT fk_meters_meter_chains
        FOREIGN KEY (meter_chain_id) REFERENCES metering.meter_chains (id)
        ON DELETE RESTRICT,
    CONSTRAINT ck_meters_status
        CHECK (status IN ('ACTIVE', 'RETIRED')),
    CONSTRAINT ck_meters_retired_after_installed
        CHECK (retired_at IS NULL OR retired_at >= installed_at),
    CONSTRAINT ck_meters_serial_nonempty
        CHECK (char_length(trim(serial_number)) > 0)
);

-- BR-007: at most one ACTIVE meter per chain at any time.
-- NOTE: requires Flyway migration, not JPA-generated.
CREATE UNIQUE INDEX uq_meters_chain_active
    ON metering.meters (meter_chain_id)
    WHERE status = 'ACTIVE';

CREATE TRIGGER trg_meters_updated_at
    BEFORE UPDATE ON metering.meters
    FOR EACH ROW EXECUTE FUNCTION shared.set_updated_at();

-- load all meters in a chain (replacement validation, consumption calc)
CREATE INDEX ix_meters_chain_id
    ON metering.meters (meter_chain_id);

-- find active meter for a chain (BP-07 reading validation)
CREATE INDEX ix_meters_chain_active
    ON metering.meters (meter_chain_id)
    WHERE status = 'ACTIVE';

-- -----------------------------------------------------------
-- Table: metering.meter_readings
-- Entity: MeterReading (child of MeterChain aggregate) — IMMUTABLE
-- JPA Entity: com.pms.metering.infrastructure.persistence.MeterReadingJpaEntity
-- -----------------------------------------------------------
-- Records are NEVER updated or deleted after creation.
-- Corrections are new records (application policy enforced by @Immutable in JPA).
CREATE TABLE metering.meter_readings (
    id              UUID          NOT NULL DEFAULT gen_random_uuid(),
    meter_id        UUID          NOT NULL,
    meter_chain_id  UUID          NOT NULL,
    -- Denormalized from meter for efficient chain-level queries without joins.
    reading_value   NUMERIC(20,6) NOT NULL,
    reading_date    DATE          NOT NULL,
    photo_file_id   UUID          NULL,
    -- logical FK: filestorage.stored_files.id (cross-schema; no DB constraint)
    notes           TEXT          NULL,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT now(),
    created_by      UUID          NOT NULL,
    -- logical FK: identity.user_accounts.id (cross-schema; no DB constraint)

    CONSTRAINT pk_meter_readings          PRIMARY KEY (id),
    CONSTRAINT fk_meter_readings_meters
        FOREIGN KEY (meter_id) REFERENCES metering.meters (id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_meter_readings_chains
        FOREIGN KEY (meter_chain_id) REFERENCES metering.meter_chains (id)
        ON DELETE RESTRICT,
    CONSTRAINT uq_meter_readings_meter_date
        UNIQUE (meter_id, reading_date),
    -- BR-005: one reading per meter per calendar day
    CONSTRAINT ck_meter_readings_value_nonneg
        CHECK (reading_value >= 0)
    -- BR-004: value >= 0; monotonicity (>= previous) enforced at application layer
    -- because DB cannot reference previous row efficiently in a check constraint.
);

-- monotonicity validation; find last reading before a new insert
CREATE INDEX ix_meter_readings_meter_date
    ON metering.meter_readings (meter_id, reading_date ASC);

-- consumption calculation across full chain — hot path for NFR-001
CREATE INDEX ix_meter_readings_chain_date
    ON metering.meter_readings (meter_chain_id, reading_date ASC);

-- covering index for profitability calculation: avoids heap fetch
-- Query: SELECT reading_date, reading_value FROM meter_readings
--        WHERE meter_chain_id = ? AND reading_date BETWEEN ? AND ?
CREATE INDEX ix_meter_readings_chain_date_covering
    ON metering.meter_readings (meter_chain_id, reading_date ASC)
    INCLUDE (reading_value);
-- NOTE: requires Flyway migration, not JPA-generated (INCLUDE clause)

-- -----------------------------------------------------------
-- Table: metering.reading_photos
-- Entity: ReadingPhoto (child within MeterChain aggregate)
-- JPA Entity: com.pms.metering.infrastructure.persistence.ReadingPhotoJpaEntity
-- -----------------------------------------------------------
-- Separate table rather than a column on meter_readings so that:
-- (a) the immutable reading record is not polluted by a mutable file-status reference,
-- (b) V2 can allow multiple photos per reading without schema migration.
CREATE TABLE metering.reading_photos (
    id           UUID        NOT NULL DEFAULT gen_random_uuid(),
    reading_id   UUID        NOT NULL,
    file_id      UUID        NOT NULL,
    -- logical FK: filestorage.stored_files.id (cross-schema; no DB constraint)
    uploaded_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    uploaded_by  UUID        NOT NULL,
    -- logical FK: identity.user_accounts.id (cross-schema; no DB constraint)

    CONSTRAINT pk_reading_photos              PRIMARY KEY (id),
    CONSTRAINT fk_reading_photos_readings
        FOREIGN KEY (reading_id) REFERENCES metering.meter_readings (id)
        ON DELETE RESTRICT,
    CONSTRAINT uq_reading_photos_reading_file UNIQUE (reading_id, file_id)
);

-- load photos for a reading on detail view
CREATE INDEX ix_reading_photos_reading_id
    ON metering.reading_photos (reading_id);

-- -----------------------------------------------------------
-- Table: metering.utility_tariffs
-- Aggregate root: UtilityTariff (append-only history)
-- JPA Entity: com.pms.metering.infrastructure.persistence.UtilityTariffJpaEntity
-- -----------------------------------------------------------
-- APPEND-ONLY after creation. valid_to is the only mutable column
-- (set to successor.valid_from - 1 day when a new tariff is created).
-- All other columns are immutable.
CREATE TABLE metering.utility_tariffs (
    id              UUID          NOT NULL DEFAULT gen_random_uuid(),
    property_id     UUID          NOT NULL,
    -- logical FK: property.properties.id (cross-schema; no DB constraint)
    utility_type    VARCHAR(30)   NOT NULL,
    price_per_unit  NUMERIC(20,6) NOT NULL,
    -- >= 0; 0 is valid (included utilities per BR-013)
    currency_code   CHAR(3)       NOT NULL,
    valid_from      DATE          NOT NULL,
    valid_to        DATE          NULL,
    -- NULL = currently active; set by TariffPeriodClosureService
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT now(),
    created_by      UUID          NOT NULL,
    -- logical FK: identity.user_accounts.id (cross-schema; no DB constraint)

    CONSTRAINT pk_utility_tariffs           PRIMARY KEY (id),
    CONSTRAINT ck_utility_tariffs_price
        CHECK (price_per_unit >= 0),
    CONSTRAINT ck_utility_tariffs_currency
        CHECK (currency_code ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_utility_tariffs_utility_type
        CHECK (utility_type IN (
            'ELECTRICITY', 'GAS', 'COLD_WATER', 'HOT_WATER', 'HEAT', 'OTHER'
        )),
    CONSTRAINT ck_utility_tariffs_date_order
        CHECK (valid_to IS NULL OR valid_to > valid_from)
);

-- NOTE: GIST exclusion constraint — requires Flyway migration, NOT JPA-generated.
-- Prevents overlapping tariff periods for same (property_id, utility_type). BR-012.
ALTER TABLE metering.utility_tariffs
    ADD CONSTRAINT excl_utility_tariffs_no_overlap
    EXCLUDE USING gist (
        property_id  WITH =,
        utility_type WITH =,
        daterange(valid_from, COALESCE(valid_to, '9999-12-31'::date), '[)') WITH &&
    );

-- tariff lookup for cost calculation: WHERE property_id = ? AND utility_type = ?
--   AND valid_from <= :date AND (valid_to IS NULL OR valid_to >= :date)
CREATE INDEX ix_utility_tariffs_property_type_from
    ON metering.utility_tariffs (property_id, utility_type, valid_from ASC);

-- find current open tariff (TariffPeriodClosureService)
CREATE INDEX ix_utility_tariffs_open
    ON metering.utility_tariffs (property_id, utility_type)
    WHERE valid_to IS NULL;

-- meter_replacements depends on meters, so it goes after meters are created
-- -----------------------------------------------------------
-- Table: metering.meter_replacements
-- Entity: MeterReplacement (child of MeterChain aggregate) — IMMUTABLE
-- JPA Entity: com.pms.metering.infrastructure.persistence.MeterReplacementJpaEntity
-- -----------------------------------------------------------
CREATE TABLE metering.meter_replacements (
    id                   UUID          NOT NULL DEFAULT gen_random_uuid(),
    meter_chain_id       UUID          NOT NULL,
    old_meter_id         UUID          NOT NULL,
    new_meter_id         UUID          NOT NULL,
    replacement_date     DATE          NOT NULL,
    final_reading_old    NUMERIC(20,6) NOT NULL,
    -- snapshot of old meter's last reading_value (denorm for audit)
    initial_reading_new  NUMERIC(20,6) NOT NULL,
    -- snapshot of new meter's first reading_value (denorm for audit)
    notes                TEXT          NULL,
    created_at           TIMESTAMPTZ   NOT NULL DEFAULT now(),
    created_by           UUID          NOT NULL,
    -- logical FK: identity.user_accounts.id (cross-schema; no DB constraint)

    CONSTRAINT pk_meter_replacements          PRIMARY KEY (id),
    CONSTRAINT fk_meter_replacements_chain
        FOREIGN KEY (meter_chain_id) REFERENCES metering.meter_chains (id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_meter_replacements_old
        FOREIGN KEY (old_meter_id) REFERENCES metering.meters (id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_meter_replacements_new
        FOREIGN KEY (new_meter_id) REFERENCES metering.meters (id)
        ON DELETE RESTRICT,
    CONSTRAINT uq_meter_replacements_old_meter
        UNIQUE (old_meter_id),
    -- a meter can be retired in at most one replacement event
    CONSTRAINT uq_meter_replacements_new_meter
        UNIQUE (new_meter_id),
    -- a meter can be the replacement in at most one event
    CONSTRAINT ck_meter_replacements_final_nonneg
        CHECK (final_reading_old >= 0),
    CONSTRAINT ck_meter_replacements_initial_nonneg
        CHECK (initial_reading_new >= 0),
    CONSTRAINT ck_meter_replacements_distinct_meters
        CHECK (old_meter_id <> new_meter_id)
);

-- load replacement history for a chain in date order
CREATE INDEX ix_meter_replacements_chain_date
    ON metering.meter_replacements (meter_chain_id, replacement_date ASC);

-- FK support index for old_meter_id
CREATE INDEX ix_meter_replacements_old_meter
    ON metering.meter_replacements (old_meter_id);

-- FK support index for new_meter_id
CREATE INDEX ix_meter_replacements_new_meter
    ON metering.meter_replacements (new_meter_id);
```

---

### 2.4 fixed_cost schema

```sql
-- =============================================================
-- V4__create_fixed_cost_schema.sql
-- Module: FixedCostModule
-- NOTE: Contains GIST exclusion constraint on fixed_cost_periods.
--       Cannot be auto-generated by Hibernate/JPA.
-- =============================================================
CREATE SCHEMA IF NOT EXISTS fixed_cost;

-- -----------------------------------------------------------
-- Table: fixed_cost.fixed_cost_items
-- Aggregate root: FixedCostItem
-- JPA Entity: com.pms.fixedcost.infrastructure.persistence.FixedCostItemJpaEntity
-- -----------------------------------------------------------
CREATE TABLE fixed_cost.fixed_cost_items (
    id           UUID         NOT NULL DEFAULT gen_random_uuid(),
    property_id  UUID         NOT NULL,
    -- logical FK: property.properties.id (cross-schema; no DB constraint)
    name         VARCHAR(200) NOT NULL,
    description  TEXT         NULL,
    category     VARCHAR(100) NULL,
    -- free-text with UI suggestions: Insurance, Tax, Management Fee, etc.
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    deleted_at   TIMESTAMPTZ  NULL,

    CONSTRAINT pk_fixed_cost_items          PRIMARY KEY (id),
    CONSTRAINT ck_fixed_cost_items_name
        CHECK (char_length(trim(name)) > 0)
);

CREATE TRIGGER trg_fixed_cost_items_updated_at
    BEFORE UPDATE ON fixed_cost.fixed_cost_items
    FOR EACH ROW EXECUTE FUNCTION shared.set_updated_at();

-- list active items for a property
CREATE INDEX ix_fixed_cost_items_property_active
    ON fixed_cost.fixed_cost_items (property_id)
    WHERE deleted_at IS NULL;

-- history including soft-deleted
CREATE INDEX ix_fixed_cost_items_property_all
    ON fixed_cost.fixed_cost_items (property_id, created_at DESC);

-- -----------------------------------------------------------
-- Table: fixed_cost.fixed_cost_periods
-- Entity: FixedCostPeriod (child of FixedCostItem aggregate) — IMMUTABLE once created
-- JPA Entity: com.pms.fixedcost.infrastructure.persistence.FixedCostPeriodJpaEntity
-- -----------------------------------------------------------
-- valid_to is the ONLY column that may be set post-creation (via bulk update query).
-- All other columns are written once and immutable. BR-018.
CREATE TABLE fixed_cost.fixed_cost_periods (
    id                UUID          NOT NULL DEFAULT gen_random_uuid(),
    item_id           UUID          NOT NULL,
    amount_per_month  NUMERIC(20,2) NOT NULL,
    currency_code     CHAR(3)       NOT NULL,
    valid_from        DATE          NOT NULL,
    valid_to          DATE          NULL,
    -- NULL = currently active; set to (successor.valid_from - 1 day) on new period
    created_at        TIMESTAMPTZ   NOT NULL DEFAULT now(),
    created_by        UUID          NOT NULL,
    -- logical FK: identity.user_accounts.id (cross-schema; no DB constraint)

    CONSTRAINT pk_fixed_cost_periods          PRIMARY KEY (id),
    CONSTRAINT fk_fixed_cost_periods_items
        FOREIGN KEY (item_id) REFERENCES fixed_cost.fixed_cost_items (id)
        ON DELETE RESTRICT,
    CONSTRAINT ck_fixed_cost_periods_amount
        CHECK (amount_per_month >= 0),
    CONSTRAINT ck_fixed_cost_periods_currency
        CHECK (currency_code ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_fixed_cost_periods_dates
        CHECK (valid_to IS NULL OR valid_to > valid_from)
);

-- NOTE: GIST exclusion constraint — requires Flyway migration, NOT JPA-generated.
-- Prevents overlapping periods for same item_id. BR-017.
ALTER TABLE fixed_cost.fixed_cost_periods
    ADD CONSTRAINT excl_fixed_cost_periods_no_overlap
    EXCLUDE USING gist (
        item_id WITH =,
        daterange(valid_from, COALESCE(valid_to, '9999-12-31'::date), '[)') WITH &&
    );

-- history view; chronological order per item
CREATE INDEX ix_fixed_cost_periods_item_from
    ON fixed_cost.fixed_cost_periods (item_id, valid_from ASC);

-- find current open period per item (FixedCostItem.startNewPeriod)
CREATE INDEX ix_fixed_cost_periods_item_active
    ON fixed_cost.fixed_cost_periods (item_id)
    WHERE valid_to IS NULL;

-- covering index for profitability calculation — avoids heap fetch
-- Query: SELECT item_id, amount_per_month, currency_code, valid_from, valid_to
--        WHERE item_id = ANY(?) AND valid_from <= ? AND (valid_to IS NULL OR valid_to >= ?)
CREATE INDEX ix_fixed_cost_periods_profitability
    ON fixed_cost.fixed_cost_periods (item_id, valid_from, valid_to)
    INCLUDE (amount_per_month, currency_code);
-- NOTE: requires Flyway migration, not JPA-generated (INCLUDE clause)
```

---

### 2.5 occupancy schema

```sql
-- =============================================================
-- V5__create_occupancy_schema.sql
-- Module: OccupancyModule
-- NOTE: Contains GIST exclusion constraint on tenant_occupancy_periods.
--       Cannot be auto-generated by Hibernate/JPA.
-- =============================================================
CREATE SCHEMA IF NOT EXISTS occupancy;

-- -----------------------------------------------------------
-- Table: occupancy.tenants
-- Aggregate root: Tenant
-- JPA Entity: com.pms.occupancy.infrastructure.persistence.TenantJpaEntity
-- -----------------------------------------------------------
-- Tenants are NEVER hard-deleted per BR-019.
-- Soft delete only. Scoped to ownerUserId (A-05 resolution: private to creator).
CREATE TABLE occupancy.tenants (
    id             UUID         NOT NULL DEFAULT gen_random_uuid(),
    owner_user_id  UUID         NOT NULL,
    -- logical FK: identity.user_accounts.id (cross-schema; no DB constraint)
    first_name     VARCHAR(100) NOT NULL,
    last_name      VARCHAR(100) NOT NULL,
    email          VARCHAR(254) NULL,
    phone          VARCHAR(30)  NULL,
    notes          TEXT         NULL,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    deleted_at     TIMESTAMPTZ  NULL,   -- soft delete ONLY; never hard-deleted

    CONSTRAINT pk_tenants               PRIMARY KEY (id),
    CONSTRAINT ck_tenants_first_name
        CHECK (char_length(trim(first_name)) > 0),
    CONSTRAINT ck_tenants_last_name
        CHECK (char_length(trim(last_name)) > 0),
    CONSTRAINT ck_tenants_email_format
        CHECK (email IS NULL OR email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$')
);

CREATE TRIGGER trg_tenants_updated_at
    BEFORE UPDATE ON occupancy.tenants
    FOR EACH ROW EXECUTE FUNCTION shared.set_updated_at();

-- list tenants for a USER (FR-026)
CREATE INDEX ix_tenants_owner_active
    ON occupancy.tenants (owner_user_id)
    WHERE deleted_at IS NULL;

-- tenant search/autocomplete within owner scope
CREATE INDEX ix_tenants_owner_name
    ON occupancy.tenants (owner_user_id, last_name, first_name)
    WHERE deleted_at IS NULL;

-- -----------------------------------------------------------
-- Table: occupancy.tenant_occupancy_periods
-- Entity: Occupancy (child of Tenant aggregate)
-- JPA Entity: com.pms.occupancy.infrastructure.persistence.TenantOccupancyPeriodJpaEntity
-- -----------------------------------------------------------
CREATE TABLE occupancy.tenant_occupancy_periods (
    id           UUID        NOT NULL DEFAULT gen_random_uuid(),
    tenant_id    UUID        NOT NULL,
    property_id  UUID        NOT NULL,
    -- logical FK: property.properties.id (cross-schema; no DB constraint)
    start_date   DATE        NOT NULL,
    end_date     DATE        NULL,
    -- NULL = tenant currently occupying; set by recordDeparture operation
    notes        TEXT        NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT pk_tenant_occupancy_periods        PRIMARY KEY (id),
    CONSTRAINT fk_tenant_occupancy_periods_tenant
        FOREIGN KEY (tenant_id) REFERENCES occupancy.tenants (id)
        ON DELETE RESTRICT,
    CONSTRAINT ck_tenant_occupancy_periods_dates
        CHECK (end_date IS NULL OR end_date >= start_date)
    -- BR-022: end_date >= start_date
);

CREATE TRIGGER trg_tenant_occupancy_periods_updated_at
    BEFORE UPDATE ON occupancy.tenant_occupancy_periods
    FOR EACH ROW EXECUTE FUNCTION shared.set_updated_at();

-- BR-020: at most one active (open-ended) occupancy per tenant at any time.
-- NOTE: requires Flyway migration, not JPA-generated.
CREATE UNIQUE INDEX uq_tenant_occupancy_periods_tenant_active
    ON occupancy.tenant_occupancy_periods (tenant_id)
    WHERE end_date IS NULL;

-- NOTE: GIST exclusion constraint — requires Flyway migration, NOT JPA-generated.
-- BR-021: no overlapping occupancy periods for same (tenant_id, property_id).
ALTER TABLE occupancy.tenant_occupancy_periods
    ADD CONSTRAINT excl_occupancy_no_overlap
    EXCLUDE USING gist (
        tenant_id   WITH =,
        property_id WITH =,
        daterange(start_date, COALESCE(end_date, '9999-12-31'::date), '[)') WITH &&
    );

-- occupancy history for a tenant
CREATE INDEX ix_tenant_occupancy_periods_tenant
    ON occupancy.tenant_occupancy_periods (tenant_id, start_date DESC);

-- occupancy history for a property (FR-029)
CREATE INDEX ix_tenant_occupancy_periods_property
    ON occupancy.tenant_occupancy_periods (property_id, start_date DESC);

-- check for active occupancy before property deletion (PropertyDeletionService)
CREATE INDEX ix_tenant_occupancy_periods_property_active
    ON occupancy.tenant_occupancy_periods (property_id)
    WHERE end_date IS NULL;
```

---

### 2.6 contract schema

```sql
-- =============================================================
-- V6__create_contract_schema.sql
-- Module: ContractModule
-- =============================================================
CREATE SCHEMA IF NOT EXISTS contract;

-- -----------------------------------------------------------
-- Table: contract.contracts
-- Aggregate root: Contract
-- JPA Entity: com.pms.contract.infrastructure.persistence.ContractJpaEntity
-- -----------------------------------------------------------
-- Multiple simultaneously active contracts per property are ALLOWED (A-06 resolution).
-- ProfitabilityModule sums all active contract incomes.
CREATE TABLE contract.contracts (
    id                     UUID          NOT NULL DEFAULT gen_random_uuid(),
    property_id            UUID          NOT NULL,
    -- logical FK: property.properties.id (cross-schema; no DB constraint)
    monthly_income_amount  NUMERIC(20,2) NOT NULL,
    currency_code          CHAR(3)       NOT NULL,
    start_date             DATE          NOT NULL,
    end_date               DATE          NULL,
    -- NULL = open-ended contract (valid per BR-023)
    status                 VARCHAR(20)   NOT NULL DEFAULT 'ACTIVE',
    notes                  TEXT          NULL,
    created_at             TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at             TIMESTAMPTZ   NOT NULL DEFAULT now(),

    CONSTRAINT pk_contracts                PRIMARY KEY (id),
    CONSTRAINT ck_contracts_income
        CHECK (monthly_income_amount >= 0),
    CONSTRAINT ck_contracts_currency
        CHECK (currency_code ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_contracts_dates
        CHECK (end_date IS NULL OR end_date >= start_date),
    CONSTRAINT ck_contracts_status
        CHECK (status IN ('ACTIVE', 'CLOSED'))
);

CREATE TRIGGER trg_contracts_updated_at
    BEFORE UPDATE ON contract.contracts
    FOR EACH ROW EXECUTE FUNCTION shared.set_updated_at();

-- find active contracts for profitability (primary hot path)
CREATE INDEX ix_contracts_property_active
    ON contract.contracts (property_id)
    WHERE status = 'ACTIVE';

-- list all contracts for a property including CLOSED (FR-032)
CREATE INDEX ix_contracts_property_all
    ON contract.contracts (property_id, start_date DESC);

-- covering index for profitability income calculation — avoids heap fetch
-- Query: SELECT id, monthly_income_amount, currency_code, start_date, end_date
--        WHERE property_id = ? AND status = 'ACTIVE'
--        AND start_date <= ? AND (end_date IS NULL OR end_date >= ?)
CREATE INDEX ix_contracts_profitability
    ON contract.contracts (property_id, start_date, end_date)
    WHERE status = 'ACTIVE'
    INCLUDE (monthly_income_amount, currency_code);
-- NOTE: requires Flyway migration, not JPA-generated (INCLUDE clause)

-- -----------------------------------------------------------
-- Table: contract.contract_tenants
-- Entity: ContractTenant (child of Contract aggregate — junction)
-- JPA Entity: com.pms.contract.infrastructure.persistence.ContractTenantJpaEntity
-- -----------------------------------------------------------
-- IMMUTABLE association. BR-026: a contract must have at least one tenant
-- (enforced at application layer on contract creation; cannot be expressed in SQL).
CREATE TABLE contract.contract_tenants (
    id           UUID        NOT NULL DEFAULT gen_random_uuid(),
    contract_id  UUID        NOT NULL,
    tenant_id    UUID        NOT NULL,
    -- logical FK: occupancy.tenants.id (cross-schema; no DB constraint)
    is_primary   BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT pk_contract_tenants               PRIMARY KEY (id),
    CONSTRAINT fk_contract_tenants_contracts
        FOREIGN KEY (contract_id) REFERENCES contract.contracts (id)
        ON DELETE RESTRICT,
    CONSTRAINT uq_contract_tenants_pair
        UNIQUE (contract_id, tenant_id)
);

-- load all tenants for a contract (detail view)
CREATE INDEX ix_contract_tenants_contract
    ON contract.contract_tenants (contract_id);

-- find all contracts for a tenant
CREATE INDEX ix_contract_tenants_tenant
    ON contract.contract_tenants (tenant_id);

-- -----------------------------------------------------------
-- Table: contract.contract_documents
-- Entity: ContractDocument (child of Contract aggregate)
-- JPA Entity: com.pms.contract.infrastructure.persistence.ContractDocumentJpaEntity
-- -----------------------------------------------------------
CREATE TABLE contract.contract_documents (
    id                UUID         NOT NULL DEFAULT gen_random_uuid(),
    contract_id       UUID         NOT NULL,
    file_id           UUID         NOT NULL,
    -- logical FK: filestorage.stored_files.id (cross-schema; no DB constraint)
    document_type     VARCHAR(50)  NULL,
    -- e.g. LEASE_AGREEMENT, ADDENDUM, TERMINATION_NOTICE
    original_filename VARCHAR(255) NULL,
    uploaded_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    uploaded_by       UUID         NOT NULL,
    -- logical FK: identity.user_accounts.id (cross-schema; no DB constraint)

    CONSTRAINT pk_contract_documents            PRIMARY KEY (id),
    CONSTRAINT fk_contract_documents_contracts
        FOREIGN KEY (contract_id) REFERENCES contract.contracts (id)
        ON DELETE RESTRICT,
    CONSTRAINT uq_contract_documents_pair
        UNIQUE (contract_id, file_id)
);

-- list documents for a contract
CREATE INDEX ix_contract_documents_contract
    ON contract.contract_documents (contract_id, uploaded_at DESC);
```

---

### 2.7 profitability schema

```sql
-- =============================================================
-- V7__create_profitability_schema.sql
-- Module: ProfitabilityModule
-- STATUS: V2 cache table. Created in V1 for schema stability.
--         Not written in V1 (pure on-demand calculation per BR-030).
-- =============================================================
CREATE SCHEMA IF NOT EXISTS profitability;

-- -----------------------------------------------------------
-- Table: profitability.profitability_snapshots
-- Infrastructure: read-model cache (not a domain aggregate)
-- JPA Entity: com.pms.profitability.infrastructure.persistence.ProfitabilitySnapshotJpaEntity
-- -----------------------------------------------------------
CREATE TABLE profitability.profitability_snapshots (
    id                  UUID          NOT NULL DEFAULT gen_random_uuid(),
    property_id         UUID          NOT NULL,
    -- logical FK: property.properties.id (cross-schema; no DB constraint)
    period_start        DATE          NOT NULL,
    period_end          DATE          NOT NULL,
    total_income        NUMERIC(20,2) NOT NULL,
    total_utility_cost  NUMERIC(20,2) NOT NULL,
    total_fixed_cost    NUMERIC(20,2) NOT NULL,
    net_profit          NUMERIC(20,2) NOT NULL,
    currency_code       CHAR(3)       NOT NULL,
    computed_at         TIMESTAMPTZ   NOT NULL DEFAULT now(),
    invalidated_at      TIMESTAMPTZ   NULL,
    -- Non-null = stale; V2 background job recomputes
    snapshot_version    BIGINT        NOT NULL DEFAULT 1,

    CONSTRAINT pk_profitability_snapshots          PRIMARY KEY (id),
    CONSTRAINT ck_profitability_snapshots_period
        CHECK (period_end >= period_start),
    CONSTRAINT ck_profitability_snapshots_currency
        CHECK (currency_code ~ '^[A-Z]{3}$'),
    CONSTRAINT uq_profitability_snapshots_key
        UNIQUE (property_id, period_start, period_end)
);

-- V2 cache-hit lookup before falling back to on-demand calculation
CREATE INDEX ix_profitability_snapshots_key
    ON profitability.profitability_snapshots (property_id, period_start, period_end)
    WHERE invalidated_at IS NULL;
```

---

### 2.8 shared schema

```sql
-- =============================================================
-- V8__create_shared_schema.sql
-- Infrastructure: outbox events and audit log
-- NOTE: JSONB columns require hypersistence-utils in the JPA layer.
--       See Section 9 for dependency details.
-- =============================================================
CREATE SCHEMA IF NOT EXISTS shared;

-- The set_updated_at trigger function lives here (declared in V0 bootstrap):
-- CREATE OR REPLACE FUNCTION shared.set_updated_at() ...

-- -----------------------------------------------------------
-- Table: shared.outbox_events
-- Infrastructure: transactional outbox pattern
-- JPA Entity: com.pms.shared.outbox.OutboxEventJpaEntity
-- -----------------------------------------------------------
CREATE TABLE shared.outbox_events (
    id              UUID         NOT NULL DEFAULT gen_random_uuid(),
    event_type      VARCHAR(255) NOT NULL,
    aggregate_type  VARCHAR(100) NOT NULL,
    aggregate_id    UUID         NOT NULL,
    payload         JSONB        NOT NULL,
    -- NOTE: JSONB — requires @Column(columnDefinition = "jsonb")
    --       + @Type(JsonBinaryType.class) from hypersistence-utils in JPA entity
    status          VARCHAR(20)  NOT NULL DEFAULT 'PENDING',
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    processed_at    TIMESTAMPTZ  NULL,
    failed_at       TIMESTAMPTZ  NULL,
    retry_count     INT          NOT NULL DEFAULT 0,
    last_error      TEXT         NULL,

    CONSTRAINT pk_outbox_events         PRIMARY KEY (id),
    CONSTRAINT ck_outbox_events_status
        CHECK (status IN ('PENDING', 'PROCESSING', 'SENT', 'FAILED')),
    CONSTRAINT ck_outbox_events_retry
        CHECK (retry_count >= 0)
);

-- background poller: oldest unprocessed events first
CREATE INDEX ix_outbox_events_pending
    ON shared.outbox_events (created_at ASC)
    WHERE status = 'PENDING';

-- operational monitoring: dead-letter review
CREATE INDEX ix_outbox_events_failed
    ON shared.outbox_events (failed_at DESC)
    WHERE status = 'FAILED';

-- idempotency check and debugging: event history for an aggregate
CREATE INDEX ix_outbox_events_aggregate
    ON shared.outbox_events (aggregate_type, aggregate_id, created_at DESC);

-- -----------------------------------------------------------
-- Table: shared.audit_log
-- Infrastructure: append-only financial mutation log (NFR-010)
-- JPA Entity: com.pms.audit.infrastructure.persistence.AuditLogJpaEntity
-- -----------------------------------------------------------
-- APPEND-ONLY: no UPDATE, no DELETE, no soft-delete.
-- Partitioning by recorded_at recommended when row count exceeds 10M (see Section 7).
CREATE TABLE shared.audit_log (
    id              UUID         NOT NULL DEFAULT gen_random_uuid(),
    event_type      VARCHAR(100) NOT NULL,
    aggregate_type  VARCHAR(100) NOT NULL,
    aggregate_id    UUID         NOT NULL,
    actor_user_id   UUID         NULL,
    -- NULL for system-initiated actions (scheduled jobs, migrations)
    -- logical FK: identity.user_accounts.id (cross-schema; no DB constraint)
    before_value    JSONB        NULL,
    -- NULL for CREATE events
    -- NOTE: JSONB — requires @Column(columnDefinition = "jsonb")
    --       + @Type(JsonBinaryType.class) from hypersistence-utils
    after_value     JSONB        NULL,
    -- NULL for DELETE events
    payload         JSONB        NOT NULL,
    -- full event context (user agent, request ID, etc.)
    ip_address      INET         NULL,
    recorded_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT pk_audit_log PRIMARY KEY (id)
    -- No other constraints: append-only; no uniqueness requirements.
);

-- audit trail for a specific entity
CREATE INDEX ix_audit_log_aggregate
    ON shared.audit_log (aggregate_type, aggregate_id, recorded_at DESC);

-- audit trail for a specific user (ADMIN investigation)
CREATE INDEX ix_audit_log_actor
    ON shared.audit_log (actor_user_id, recorded_at DESC)
    WHERE actor_user_id IS NOT NULL;

-- time-range audit queries; partition pruning key in V2
CREATE INDEX ix_audit_log_recorded_at
    ON shared.audit_log (recorded_at DESC);

-- filter audit log by event type
CREATE INDEX ix_audit_log_event_type
    ON shared.audit_log (event_type, recorded_at DESC);
```

---

## 3. All Constraints

### 3.1 Primary Keys

Every table uses `CONSTRAINT pk_{table} PRIMARY KEY (id)` with `id UUID NOT NULL DEFAULT gen_random_uuid()`. Hibernate mapping: `@Id @GeneratedValue @UuidGenerator`. The `DEFAULT gen_random_uuid()` at the database level ensures UUIDs are assigned even for raw SQL inserts in Flyway seed scripts.

### 3.2 Unique Constraints

| Constraint Name | Table | Columns | Enforcement |
|---|---|---|---|
| `uq_user_accounts_email` | `identity.user_accounts` | `(email)` | Global; email lowercased at application layer before storage |
| `uq_refresh_tokens_hash` | `identity.refresh_tokens` | `(token_hash)` | Prevents duplicate hashed token storage |
| `uq_email_verification_tokens_hash` | `identity.email_verification_tokens` | `(token_hash)` | One-time token uniqueness |
| `uq_password_reset_tokens_hash` | `identity.password_reset_tokens` | `(token_hash)` | One-time token uniqueness |
| `uq_meter_chains_property_type_active` | `metering.meter_chains` | `(property_id, utility_type) WHERE deleted_at IS NULL` | One active chain per property+utility_type |
| `uq_meters_chain_active` | `metering.meters` | `(meter_chain_id) WHERE status = 'ACTIVE'` | BR-007: at most one active meter per chain |
| `uq_meter_readings_meter_date` | `metering.meter_readings` | `(meter_id, reading_date)` | BR-005: one reading per meter per calendar day |
| `uq_meter_replacements_old_meter` | `metering.meter_replacements` | `(old_meter_id)` | A meter can be retired in at most one replacement |
| `uq_meter_replacements_new_meter` | `metering.meter_replacements` | `(new_meter_id)` | A meter can be the replacement in at most one event |
| `uq_reading_photos_reading_file` | `metering.reading_photos` | `(reading_id, file_id)` | No duplicate file reference on a reading |
| `uq_contract_tenants_pair` | `contract.contract_tenants` | `(contract_id, tenant_id)` | No duplicate tenant association on a contract |
| `uq_contract_documents_pair` | `contract.contract_documents` | `(contract_id, file_id)` | No duplicate document on a contract |
| `uq_tenant_occupancy_periods_tenant_active` | `occupancy.tenant_occupancy_periods` | `(tenant_id) WHERE end_date IS NULL` | BR-020: at most one active occupancy per tenant |
| `uq_profitability_snapshots_key` | `profitability.profitability_snapshots` | `(property_id, period_start, period_end)` | One snapshot per property+period pair |

### 3.3 GIST Exclusion Constraints (Flyway-only)

All three use `daterange(valid_from, COALESCE(valid_to, '9999-12-31'::date), '[)')` with the `&&` (overlaps) operator and require the `btree_gist` extension.

| Constraint Name | Table | Prevents |
|---|---|---|
| `excl_utility_tariffs_no_overlap` | `metering.utility_tariffs` | Overlapping tariff periods for same `(property_id, utility_type)` — BR-012 |
| `excl_fixed_cost_periods_no_overlap` | `fixed_cost.fixed_cost_periods` | Overlapping cost periods for same `item_id` — BR-017 |
| `excl_occupancy_no_overlap` | `occupancy.tenant_occupancy_periods` | Overlapping occupancy periods for same `(tenant_id, property_id)` — BR-021 |

**Why `[)` (half-open interval):** A period ending on `2024-06-30` with `valid_to = '2024-06-30'` is represented as `[2024-01-01, 2024-06-30)` in the daterange. A successor starting `2024-07-01` becomes `[2024-07-01, 9999-12-31)`. These do not overlap. Using `[]` (closed) would falsely detect an overlap between adjacent periods that share no actual day.

### 3.4 Check Constraints (business-rule enforcement)

| Table | Constraint | Rule | Business Rule |
|---|---|---|---|
| `identity.user_accounts` | `ck_user_accounts_role` | `role IN ('USER', 'ADMIN')` | Enum integrity |
| `identity.user_accounts` | `ck_user_accounts_status` | `status IN ('PENDING_VERIFICATION', 'ACTIVE', 'SUSPENDED')` | Enum integrity |
| `identity.refresh_tokens` | `ck_refresh_tokens_expiry` | `expires_at > created_at` | Token expiry must be in future |
| `identity.email_verification_tokens` | `ck_email_verification_tokens_expiry` | `expires_at > created_at` | Token expiry must be in future |
| `identity.password_reset_tokens` | `ck_password_reset_tokens_expiry` | `expires_at > created_at` | Token expiry must be in future |
| `property.properties` | `ck_properties_status` | `status IN ('ACTIVE', 'SOFT_DELETED')` | Enum integrity |
| `property.properties` | `ck_properties_country` | `country ~ '^[A-Z]{2}$'` | ISO 3166-1 alpha-2 |
| `property.equipment` | `ck_equipment_purchase_price` | `purchase_price IS NULL OR purchase_price >= 0` | Non-negative price |
| `property.equipment` | `ck_equipment_currency` | `currency_code IS NULL OR currency_code ~ '^[A-Z]{3}$'` | ISO 4217 |
| `property.equipment` | `ck_equipment_currency_price_paired` | Both null or both non-null | Price requires currency and vice versa |
| `metering.meter_chains` | `ck_meter_chains_utility_type` | `utility_type IN (...)` | Enum integrity |
| `metering.meters` | `ck_meters_status` | `status IN ('ACTIVE', 'RETIRED')` | BR-006 enum |
| `metering.meters` | `ck_meters_retired_after_installed` | `retired_at IS NULL OR retired_at >= installed_at` | BR-009 partial enforcement |
| `metering.meter_readings` | `ck_meter_readings_value_nonneg` | `reading_value >= 0` | BR-004 |
| `metering.meter_replacements` | `ck_meter_replacements_final_nonneg` | `final_reading_old >= 0` | Data integrity |
| `metering.meter_replacements` | `ck_meter_replacements_initial_nonneg` | `initial_reading_new >= 0` | Data integrity |
| `metering.meter_replacements` | `ck_meter_replacements_distinct_meters` | `old_meter_id <> new_meter_id` | Cannot replace a meter with itself |
| `metering.utility_tariffs` | `ck_utility_tariffs_price` | `price_per_unit >= 0` | BR-013 |
| `metering.utility_tariffs` | `ck_utility_tariffs_currency` | `currency_code ~ '^[A-Z]{3}$'` | ISO 4217 — NFR-014 |
| `metering.utility_tariffs` | `ck_utility_tariffs_utility_type` | `utility_type IN (...)` | Enum integrity |
| `metering.utility_tariffs` | `ck_utility_tariffs_date_order` | `valid_to IS NULL OR valid_to > valid_from` | Period integrity |
| `fixed_cost.fixed_cost_periods` | `ck_fixed_cost_periods_amount` | `amount_per_month >= 0` | BR-016 |
| `fixed_cost.fixed_cost_periods` | `ck_fixed_cost_periods_currency` | `currency_code ~ '^[A-Z]{3}$'` | ISO 4217 |
| `fixed_cost.fixed_cost_periods` | `ck_fixed_cost_periods_dates` | `valid_to IS NULL OR valid_to > valid_from` | Period integrity |
| `occupancy.tenants` | `ck_tenants_first_name` | `char_length(trim(first_name)) > 0` | Non-empty name |
| `occupancy.tenants` | `ck_tenants_last_name` | `char_length(trim(last_name)) > 0` | Non-empty name |
| `occupancy.tenant_occupancy_periods` | `ck_tenant_occupancy_periods_dates` | `end_date IS NULL OR end_date >= start_date` | BR-022 |
| `contract.contracts` | `ck_contracts_income` | `monthly_income_amount >= 0` | BR-025 |
| `contract.contracts` | `ck_contracts_currency` | `currency_code ~ '^[A-Z]{3}$'` | ISO 4217 |
| `contract.contracts` | `ck_contracts_dates` | `end_date IS NULL OR end_date >= start_date` | BR-024 |
| `contract.contracts` | `ck_contracts_status` | `status IN ('ACTIVE', 'CLOSED')` | Enum integrity |
| `shared.outbox_events` | `ck_outbox_events_status` | `status IN ('PENDING', 'PROCESSING', 'SENT', 'FAILED')` | Enum integrity |
| `shared.outbox_events` | `ck_outbox_events_retry` | `retry_count >= 0` | Non-negative |
| `profitability.profitability_snapshots` | `ck_profitability_snapshots_period` | `period_end >= period_start` | Period integrity |
| `profitability.profitability_snapshots` | `ck_profitability_snapshots_currency` | `currency_code ~ '^[A-Z]{3}$'` | ISO 4217 |

### 3.5 Foreign Keys (within-schema only)

| Constraint Name | Table | References | ON DELETE |
|---|---|---|---|
| `fk_equipment_properties` | `property.equipment` | `property.properties(id)` | RESTRICT |
| `fk_meters_meter_chains` | `metering.meters` | `metering.meter_chains(id)` | RESTRICT |
| `fk_meter_readings_meters` | `metering.meter_readings` | `metering.meters(id)` | RESTRICT |
| `fk_meter_readings_chains` | `metering.meter_readings` | `metering.meter_chains(id)` | RESTRICT |
| `fk_meter_replacements_chain` | `metering.meter_replacements` | `metering.meter_chains(id)` | RESTRICT |
| `fk_meter_replacements_old` | `metering.meter_replacements` | `metering.meters(id)` | RESTRICT |
| `fk_meter_replacements_new` | `metering.meter_replacements` | `metering.meters(id)` | RESTRICT |
| `fk_reading_photos_readings` | `metering.reading_photos` | `metering.meter_readings(id)` | RESTRICT |
| `fk_fixed_cost_periods_items` | `fixed_cost.fixed_cost_periods` | `fixed_cost.fixed_cost_items(id)` | RESTRICT |
| `fk_tenant_occupancy_periods_tenant` | `occupancy.tenant_occupancy_periods` | `occupancy.tenants(id)` | RESTRICT |
| `fk_contract_tenants_contracts` | `contract.contract_tenants` | `contract.contracts(id)` | RESTRICT |
| `fk_contract_documents_contracts` | `contract.contract_documents` | `contract.contracts(id)` | RESTRICT |

`ON DELETE RESTRICT` is used universally. No cascade deletes exist. Rationale: all meaningful deletes in this system are soft deletes at the application layer. A hard delete of any parent record with children present must be blocked, never silently cascaded. Historical financial records (readings, tariffs, periods) are permanently retained.

---

## 4. Index Strategy

### 4.1 NFR-001 Profitability Calculation Index Chain

The profitability calculation for one property over 12 months traverses five tables. The index chain below ensures no sequential scans occur at V1 data volumes (10 meters, up to 3650 readings total).

1. `ix_meter_chains_property_active` — range scan on `property_id` to find all chains; returns ~10 rows
2. `ix_meter_readings_chain_date_covering` — for each `meter_chain_id`, range scan on `reading_date` between period boundaries; covering index returns `reading_value` without heap fetch
3. `ix_meter_replacements_chain_date` — for each chain, load replacement boundaries in date order; drives segment splitting
4. `ix_utility_tariffs_property_type_from` — for each `(property_id, utility_type)`, index range on `valid_from` to find all tariff periods overlapping the calculation window
5. `ix_fixed_cost_periods_profitability` — covering index on `(item_id, valid_from, valid_to)` INCLUDE `(amount_per_month, currency_code)` avoids all heap fetches
6. `ix_contracts_profitability` — covering index on `(property_id, start_date, end_date)` WHERE `status = 'ACTIVE'` INCLUDE `(monthly_income_amount, currency_code)`

### 4.2 Complete Index Reference

#### identity schema

| Index Name | Table | Columns / Condition | Serves |
|---|---|---|---|
| `ix_user_accounts_email_active` | `user_accounts` | `(email) WHERE deleted_at IS NULL` | Login, registration duplicate check |
| `ix_user_accounts_status` | `user_accounts` | `(status) WHERE deleted_at IS NULL` | Admin user list filtered by status |
| `ix_refresh_tokens_user_active` | `refresh_tokens` | `(user_id) WHERE revoked_at IS NULL` | Logout, session invalidation on password change |
| `ix_refresh_tokens_hash` | `refresh_tokens` | `(token_hash) WHERE revoked_at IS NULL` | Token rotation lookup |
| `ix_email_verification_tokens_hash` | `email_verification_tokens` | `(token_hash) WHERE used_at IS NULL` | Email verification flow |
| `ix_email_verification_tokens_user` | `email_verification_tokens` | `(user_id) WHERE used_at IS NULL` | Check pending verification exists |
| `ix_password_reset_tokens_hash` | `password_reset_tokens` | `(token_hash) WHERE used_at IS NULL` | Password reset flow |
| `ix_password_reset_tokens_user` | `password_reset_tokens` | `(user_id) WHERE used_at IS NULL` | Invalidate all tokens on password change |

#### property schema

| Index Name | Table | Columns / Condition | Serves |
|---|---|---|---|
| `ix_properties_owner_active` | `properties` | `(owner_user_id) WHERE deleted_at IS NULL` | FR-011: list user's active properties |
| `ix_properties_owner_all` | `properties` | `(owner_user_id, created_at DESC)` | Admin list; user history view |
| `ix_equipment_property_active` | `equipment` | `(property_id) WHERE deleted_at IS NULL` | FR-038: list active equipment |
| `ix_equipment_property_all` | `equipment` | `(property_id, created_at DESC)` | History view including deleted |

#### metering schema

| Index Name | Table | Columns / Condition | Serves |
|---|---|---|---|
| `uq_meter_chains_property_type_active` | `meter_chains` | `(property_id, utility_type) WHERE deleted_at IS NULL` | Uniqueness + lookup |
| `ix_meter_chains_property_active` | `meter_chains` | `(property_id) WHERE deleted_at IS NULL` | List chains for a property |
| `ix_meters_chain_id` | `meters` | `(meter_chain_id)` | Load all meters in a chain |
| `ix_meters_chain_active` | `meters` | `(meter_chain_id) WHERE status = 'ACTIVE'` | Find active meter for validation |
| `ix_meter_readings_meter_date` | `meter_readings` | `(meter_id, reading_date ASC)` | Monotonicity validation; per-meter consumption |
| `ix_meter_readings_chain_date` | `meter_readings` | `(meter_chain_id, reading_date ASC)` | Chain-level consumption calculation |
| `ix_meter_readings_chain_date_covering` | `meter_readings` | `(meter_chain_id, reading_date ASC) INCLUDE (reading_value)` | Covering index for profitability hot path |
| `ix_meter_replacements_chain_date` | `meter_replacements` | `(meter_chain_id, replacement_date ASC)` | Replacement history; boundary detection |
| `ix_meter_replacements_old_meter` | `meter_replacements` | `(old_meter_id)` | FK support |
| `ix_meter_replacements_new_meter` | `meter_replacements` | `(new_meter_id)` | FK support |
| `ix_reading_photos_reading_id` | `reading_photos` | `(reading_id)` | Load photos for a reading |
| `ix_utility_tariffs_property_type_from` | `utility_tariffs` | `(property_id, utility_type, valid_from ASC)` | Tariff period lookup for cost calculation |
| `ix_utility_tariffs_open` | `utility_tariffs` | `(property_id, utility_type) WHERE valid_to IS NULL` | Find current open tariff |

#### fixed_cost schema

| Index Name | Table | Columns / Condition | Serves |
|---|---|---|---|
| `ix_fixed_cost_items_property_active` | `fixed_cost_items` | `(property_id) WHERE deleted_at IS NULL` | List active items |
| `ix_fixed_cost_items_property_all` | `fixed_cost_items` | `(property_id, created_at DESC)` | History view |
| `ix_fixed_cost_periods_item_from` | `fixed_cost_periods` | `(item_id, valid_from ASC)` | Chronological history per item |
| `ix_fixed_cost_periods_item_active` | `fixed_cost_periods` | `(item_id) WHERE valid_to IS NULL` | Find current open period |
| `ix_fixed_cost_periods_profitability` | `fixed_cost_periods` | `(item_id, valid_from, valid_to) INCLUDE (amount_per_month, currency_code)` | Covering for profitability |

#### occupancy schema

| Index Name | Table | Columns / Condition | Serves |
|---|---|---|---|
| `ix_tenants_owner_active` | `tenants` | `(owner_user_id) WHERE deleted_at IS NULL` | List tenants for user |
| `ix_tenants_owner_name` | `tenants` | `(owner_user_id, last_name, first_name) WHERE deleted_at IS NULL` | Search/autocomplete |
| `ix_tenant_occupancy_periods_tenant` | `tenant_occupancy_periods` | `(tenant_id, start_date DESC)` | Occupancy history per tenant |
| `ix_tenant_occupancy_periods_property` | `tenant_occupancy_periods` | `(property_id, start_date DESC)` | FR-029: occupancy history per property |
| `ix_tenant_occupancy_periods_property_active` | `tenant_occupancy_periods` | `(property_id) WHERE end_date IS NULL` | PropertyDeletionService check |

#### contract schema

| Index Name | Table | Columns / Condition | Serves |
|---|---|---|---|
| `ix_contracts_property_active` | `contracts` | `(property_id) WHERE status = 'ACTIVE'` | Profitability income lookup |
| `ix_contracts_property_all` | `contracts` | `(property_id, start_date DESC)` | FR-032: list all contracts |
| `ix_contracts_profitability` | `contracts` | `(property_id, start_date, end_date) WHERE ACTIVE INCLUDE (monthly_income_amount, currency_code)` | Covering for profitability |
| `ix_contract_tenants_contract` | `contract_tenants` | `(contract_id)` | Load tenants for a contract |
| `ix_contract_tenants_tenant` | `contract_tenants` | `(tenant_id)` | Find contracts for a tenant |
| `ix_contract_documents_contract` | `contract_documents` | `(contract_id, uploaded_at DESC)` | List documents |

#### shared schema

| Index Name | Table | Columns / Condition | Serves |
|---|---|---|---|
| `ix_outbox_events_pending` | `outbox_events` | `(created_at ASC) WHERE status = 'PENDING'` | Background poller oldest-first |
| `ix_outbox_events_failed` | `outbox_events` | `(failed_at DESC) WHERE status = 'FAILED'` | Dead-letter monitoring |
| `ix_outbox_events_aggregate` | `outbox_events` | `(aggregate_type, aggregate_id, created_at DESC)` | Idempotency / debugging |
| `ix_audit_log_aggregate` | `audit_log` | `(aggregate_type, aggregate_id, recorded_at DESC)` | Entity audit trail |
| `ix_audit_log_actor` | `audit_log` | `(actor_user_id, recorded_at DESC) WHERE actor_user_id IS NOT NULL` | User audit trail |
| `ix_audit_log_recorded_at` | `audit_log` | `(recorded_at DESC)` | Time-range queries; partition key |
| `ix_audit_log_event_type` | `audit_log` | `(event_type, recorded_at DESC)` | Filter by event type |

---

## 5. ERD in Text ASCII

```
IDENTITY SCHEMA
===============
user_accounts
  id (PK), email [UNIQUE], password_hash, role, status
  first_name, last_name, created_at, updated_at, deleted_at
      |
      |-- refresh_tokens
      |     id (PK), user_id [logical→user_accounts], token_hash [UNIQUE]
      |     expires_at, revoked_at, created_at
      |
      |-- email_verification_tokens
      |     id (PK), user_id [logical→user_accounts], token_hash [UNIQUE]
      |     expires_at, used_at, created_at
      |
      `-- password_reset_tokens
            id (PK), user_id [logical→user_accounts], token_hash [UNIQUE]
            expires_at, used_at, created_at

PROPERTY SCHEMA
===============
properties
  id (PK), owner_user_id [logical→identity.user_accounts]
  name, street, city, postal_code, country
  status, description, created_at, updated_at, deleted_at
      |
      `-- equipment
            id (PK), property_id (FK→properties)
            name, description, category, serial_number
            purchase_date, purchase_price, currency_code
            installed_at, created_at, updated_at, deleted_at

METERING SCHEMA
===============
meter_chains
  id (PK), property_id [logical→property.properties]
  utility_type, unit_of_measure
  created_at, updated_at, deleted_at
  [UNIQUE: (property_id, utility_type) WHERE deleted_at IS NULL]
      |
      |-- meters
      |     id (PK), meter_chain_id (FK→meter_chains)
      |     serial_number, status (ACTIVE|RETIRED)
      |     installed_at, retired_at
      |     created_at, updated_at
      |     [UNIQUE: (meter_chain_id) WHERE status='ACTIVE']
      |         |
      |         |-- meter_readings  [IMMUTABLE]
      |         |     id (PK)
      |         |     meter_id (FK→meters)
      |         |     meter_chain_id (FK→meter_chains)  [denorm]
      |         |     reading_value, reading_date
      |         |     photo_file_id [logical→filestorage]
      |         |     notes, created_at, created_by
      |         |     [UNIQUE: (meter_id, reading_date)]
      |         |         |
      |         |         `-- reading_photos
      |         |               id (PK), reading_id (FK→meter_readings)
      |         |               file_id [logical→filestorage]
      |         |               uploaded_at, uploaded_by
      |         |
      |         `-- [referenced by meter_replacements.old_meter_id / new_meter_id]
      |
      |-- meter_replacements  [IMMUTABLE]
      |     id (PK), meter_chain_id (FK→meter_chains)
      |     old_meter_id (FK→meters) [UNIQUE]
      |     new_meter_id (FK→meters) [UNIQUE]
      |     replacement_date
      |     final_reading_old, initial_reading_new
      |     notes, created_at, created_by
      |
      `-- utility_tariffs  [APPEND-ONLY]
            id (PK), property_id [logical→property.properties]
            utility_type, price_per_unit, currency_code
            valid_from, valid_to (NULL=active)
            created_at, created_by
            [EXCL: (property_id, utility_type, daterange) no overlap]

FIXED_COST SCHEMA
=================
fixed_cost_items
  id (PK), property_id [logical→property.properties]
  name, description, category
  created_at, updated_at, deleted_at
      |
      `-- fixed_cost_periods  [IMMUTABLE once created; valid_to settable]
            id (PK), item_id (FK→fixed_cost_items)
            amount_per_month, currency_code
            valid_from, valid_to (NULL=active)
            created_at, created_by
            [EXCL: (item_id, daterange) no overlap]

OCCUPANCY SCHEMA
================
tenants
  id (PK), owner_user_id [logical→identity.user_accounts]
  first_name, last_name, email, phone, notes
  created_at, updated_at, deleted_at  [soft-delete ONLY; NEVER hard-deleted]
      |
      `-- tenant_occupancy_periods
            id (PK), tenant_id (FK→tenants)
            property_id [logical→property.properties]
            start_date, end_date (NULL=active)
            notes, created_at, updated_at
            [UNIQUE: (tenant_id) WHERE end_date IS NULL]
            [EXCL: (tenant_id, property_id, daterange) no overlap]

CONTRACT SCHEMA
===============
contracts
  id (PK), property_id [logical→property.properties]
  monthly_income_amount, currency_code
  start_date, end_date (NULL=open), status (ACTIVE|CLOSED)
  notes, created_at, updated_at
  [Multiple active contracts per property allowed — A-06]
      |
      |-- contract_tenants  [IMMUTABLE association]
      |     id (PK), contract_id (FK→contracts)
      |     tenant_id [logical→occupancy.tenants]
      |     is_primary, created_at
      |     [UNIQUE: (contract_id, tenant_id)]
      |
      `-- contract_documents
            id (PK), contract_id (FK→contracts)
            file_id [logical→filestorage]
            document_type, original_filename
            uploaded_at, uploaded_by [logical→identity]
            [UNIQUE: (contract_id, file_id)]

PROFITABILITY SCHEMA (V2 — table created V1, writes deferred to V2)
====================================================================
profitability_snapshots
  id (PK), property_id [logical→property.properties]
  period_start, period_end, currency_code
  total_income, total_utility_cost, total_fixed_cost, net_profit
  computed_at, invalidated_at, snapshot_version

SHARED SCHEMA
=============
outbox_events
  id (PK), event_type, aggregate_type, aggregate_id
  payload (JSONB), status (PENDING|PROCESSING|SENT|FAILED)
  created_at, processed_at, failed_at
  retry_count, last_error

audit_log  [APPEND-ONLY; NO UPDATE; NO DELETE]
  id (PK), event_type, aggregate_type, aggregate_id
  actor_user_id [logical→identity.user_accounts]
  before_value (JSONB), after_value (JSONB), payload (JSONB)
  ip_address (INET), recorded_at
```

---

## 6. ERD in Mermaid

```mermaid
erDiagram
    %% ---- IDENTITY SCHEMA ----
    user_accounts {
        UUID id PK
        VARCHAR email
        VARCHAR password_hash
        VARCHAR role
        VARCHAR status
        VARCHAR first_name
        VARCHAR last_name
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
        TIMESTAMPTZ deleted_at
    }
    refresh_tokens {
        UUID id PK
        UUID user_id
        VARCHAR token_hash
        TIMESTAMPTZ expires_at
        TIMESTAMPTZ revoked_at
        TIMESTAMPTZ created_at
    }
    email_verification_tokens {
        UUID id PK
        UUID user_id
        VARCHAR token_hash
        TIMESTAMPTZ expires_at
        TIMESTAMPTZ used_at
        TIMESTAMPTZ created_at
    }
    password_reset_tokens {
        UUID id PK
        UUID user_id
        VARCHAR token_hash
        TIMESTAMPTZ expires_at
        TIMESTAMPTZ used_at
        TIMESTAMPTZ created_at
    }

    %% ---- PROPERTY SCHEMA ----
    properties {
        UUID id PK
        UUID owner_user_id
        VARCHAR name
        VARCHAR street
        VARCHAR city
        VARCHAR postal_code
        CHAR country
        TEXT description
        VARCHAR status
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
        TIMESTAMPTZ deleted_at
    }
    equipment {
        UUID id PK
        UUID property_id FK
        VARCHAR name
        TEXT description
        VARCHAR category
        VARCHAR serial_number
        DATE purchase_date
        NUMERIC purchase_price
        CHAR currency_code
        DATE installed_at
        TIMESTAMPTZ created_at
        TIMESTAMPTZ deleted_at
    }

    %% ---- METERING SCHEMA ----
    meter_chains {
        UUID id PK
        UUID property_id
        VARCHAR utility_type
        VARCHAR unit_of_measure
        TIMESTAMPTZ created_at
        TIMESTAMPTZ deleted_at
    }
    meters {
        UUID id PK
        UUID meter_chain_id FK
        VARCHAR serial_number
        VARCHAR status
        DATE installed_at
        DATE retired_at
        TIMESTAMPTZ created_at
    }
    meter_readings {
        UUID id PK
        UUID meter_id FK
        UUID meter_chain_id FK
        NUMERIC reading_value
        DATE reading_date
        UUID photo_file_id
        TEXT notes
        TIMESTAMPTZ created_at
        UUID created_by
    }
    meter_replacements {
        UUID id PK
        UUID meter_chain_id FK
        UUID old_meter_id FK
        UUID new_meter_id FK
        DATE replacement_date
        NUMERIC final_reading_old
        NUMERIC initial_reading_new
        TEXT notes
        TIMESTAMPTZ created_at
        UUID created_by
    }
    reading_photos {
        UUID id PK
        UUID reading_id FK
        UUID file_id
        TIMESTAMPTZ uploaded_at
        UUID uploaded_by
    }
    utility_tariffs {
        UUID id PK
        UUID property_id
        VARCHAR utility_type
        NUMERIC price_per_unit
        CHAR currency_code
        DATE valid_from
        DATE valid_to
        TIMESTAMPTZ created_at
        UUID created_by
    }

    %% ---- FIXED_COST SCHEMA ----
    fixed_cost_items {
        UUID id PK
        UUID property_id
        VARCHAR name
        TEXT description
        VARCHAR category
        TIMESTAMPTZ created_at
        TIMESTAMPTZ deleted_at
    }
    fixed_cost_periods {
        UUID id PK
        UUID item_id FK
        NUMERIC amount_per_month
        CHAR currency_code
        DATE valid_from
        DATE valid_to
        TIMESTAMPTZ created_at
        UUID created_by
    }

    %% ---- OCCUPANCY SCHEMA ----
    tenants {
        UUID id PK
        UUID owner_user_id
        VARCHAR first_name
        VARCHAR last_name
        VARCHAR email
        VARCHAR phone
        TIMESTAMPTZ created_at
        TIMESTAMPTZ deleted_at
    }
    tenant_occupancy_periods {
        UUID id PK
        UUID tenant_id FK
        UUID property_id
        DATE start_date
        DATE end_date
        TEXT notes
        TIMESTAMPTZ created_at
    }

    %% ---- CONTRACT SCHEMA ----
    contracts {
        UUID id PK
        UUID property_id
        NUMERIC monthly_income_amount
        CHAR currency_code
        DATE start_date
        DATE end_date
        VARCHAR status
        TEXT notes
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }
    contract_tenants {
        UUID id PK
        UUID contract_id FK
        UUID tenant_id
        BOOLEAN is_primary
        TIMESTAMPTZ created_at
    }
    contract_documents {
        UUID id PK
        UUID contract_id FK
        UUID file_id
        VARCHAR document_type
        VARCHAR original_filename
        TIMESTAMPTZ uploaded_at
        UUID uploaded_by
    }

    %% ---- PROFITABILITY SCHEMA ----
    profitability_snapshots {
        UUID id PK
        UUID property_id
        DATE period_start
        DATE period_end
        NUMERIC total_income
        NUMERIC total_utility_cost
        NUMERIC total_fixed_cost
        NUMERIC net_profit
        CHAR currency_code
        TIMESTAMPTZ computed_at
        TIMESTAMPTZ invalidated_at
        BIGINT snapshot_version
    }

    %% ---- SHARED SCHEMA ----
    outbox_events {
        UUID id PK
        VARCHAR event_type
        VARCHAR aggregate_type
        UUID aggregate_id
        JSONB payload
        VARCHAR status
        TIMESTAMPTZ created_at
        TIMESTAMPTZ processed_at
        INT retry_count
        TEXT last_error
    }
    audit_log {
        UUID id PK
        VARCHAR event_type
        VARCHAR aggregate_type
        UUID aggregate_id
        UUID actor_user_id
        JSONB before_value
        JSONB after_value
        JSONB payload
        INET ip_address
        TIMESTAMPTZ recorded_at
    }

    %% ---- RELATIONSHIPS ----
    %% identity (logical cross-schema — no DB FK)
    user_accounts ||--o{ refresh_tokens : "has (logical)"
    user_accounts ||--o{ email_verification_tokens : "has (logical)"
    user_accounts ||--o{ password_reset_tokens : "has (logical)"

    %% property (within-schema FK)
    properties ||--o{ equipment : "has"

    %% metering (within-schema FKs)
    meter_chains ||--o{ meters : "contains"
    meter_chains ||--o{ meter_replacements : "records"
    meter_chains ||--o{ meter_readings : "denorm ref"
    meters ||--o{ meter_readings : "has"
    meter_readings ||--o{ reading_photos : "has"
    meters ||--o| meter_replacements : "retired as old"
    meters ||--o| meter_replacements : "installed as new"

    %% fixed_cost (within-schema FK)
    fixed_cost_items ||--o{ fixed_cost_periods : "versioned by"

    %% occupancy (within-schema FK)
    tenants ||--o{ tenant_occupancy_periods : "has"

    %% contract (within-schema FKs)
    contracts ||--o{ contract_tenants : "associated with"
    contracts ||--o{ contract_documents : "has"
```

---

## 7. Historical Data Strategy

### 7.1 MeterChain as the Stable Identity for Consumption History

The core challenge: a landlord asks "how much electricity did apartment 3 use in 2024?" The meter may have been physically replaced mid-year. Without a stable identity above the physical device, the query requires prior knowledge of which devices existed at which times.

`metering.meter_chains` is that stable identity. Its `id` is assigned at the first meter installation and never changes. All consumption calculations use `meter_chain_id` as the grouping key.

The `meter_chain_id` column on `metering.meter_readings` is denormalized from the meter's parent chain. This avoids a join through `metering.meters` in the profitability hot path. The trade-off is that this column must be set correctly at insert time and never changed — enforced by the `@Immutable` JPA annotation on `MeterReadingJpaEntity`.

**Reading history across a replacement event:**

The query for all readings in a chain across a replacement is:

```sql
SELECT reading_value, reading_date, meter_id
FROM metering.meter_readings
WHERE meter_chain_id = :chainId
  AND reading_date BETWEEN :periodStart AND :periodEnd
ORDER BY reading_date ASC;
```

The `metering.meter_replacements` table provides the boundary date. When `ConsumptionCalculationService` detects a `replacement_date` within the period, it treats the transition as two independent segments: old meter contributes `[periodStart, replacement_date]`, new meter contributes `[replacement_date + 1, periodEnd]`. Per BR-010, consumption is not continuous across a replacement; the new meter starts from its own baseline.

### 7.2 Tariff History Preservation (UtilityTariff Append-Only)

When a new tariff is created for `(property_id, utility_type)`:

1. `TariffPeriodClosureService` sets `valid_to = newTariff.valid_from - 1 day` on the currently-active tariff (the row with `valid_to IS NULL`) via a targeted bulk UPDATE.
2. A new row is inserted with `valid_to = NULL`.
3. Both operations execute in a single `@Transactional` boundary.
4. The GIST exclusion constraint is the final guard: even under concurrent writes, two tariff periods cannot overlap.

**Immutability guarantee:** Only `valid_to` is ever modified after creation. `price_per_unit`, `valid_from`, `currency_code`, `property_id`, and `utility_type` are written once. This is enforced at the application layer (no update methods on `UtilityTariff` aggregate except `close(validTo)`). A Flyway migration can add a trigger to enforce this at the database level in V2 if needed.

**Retroactive tariff changes and profitability (BR-030):** Because `utility_tariffs` is append-only with immutable values, any retroactive recalculation simply re-queries the table for the relevant date range. No cached results exist in V1. The calculation is always deterministic given the same data.

### 7.3 Fixed Cost Period History

Same append-only model as tariffs. `fixed_cost_periods` rows are immutable after creation except for `valid_to`. The `FixedCostItem` aggregate root coordinates period creation and closure atomically. When an item is deactivated entirely:

1. `valid_to` on the current open period is set to the explicit deactivation date.
2. The `fixed_cost_items` row is soft-deleted (`deleted_at` set) to suppress it from active item listings.
3. Historical profitability queries still find the item's periods by querying `fixed_cost_periods` by `item_id` and date range — the soft-deleted item row is irrelevant to the period query.

### 7.4 Tenant Occupancy History

Occupancy records are never deleted. `end_date = NULL` means the tenant is currently occupying. Departure is recorded by setting `end_date`. The entire history of who occupied a property and when is always available:

```sql
SELECT t.first_name, t.last_name, top.start_date, top.end_date
FROM occupancy.tenant_occupancy_periods top
JOIN occupancy.tenants t ON t.id = top.tenant_id
WHERE top.property_id = :propertyId
ORDER BY top.start_date ASC;
```

The GIST exclusion constraint prevents any two occupancy records for the same `(tenant_id, property_id)` from having overlapping date ranges, even if entered retroactively.

### 7.5 Soft-Deleted Entity Handling in JPA

Tables with `deleted_at`: `user_accounts`, `properties`, `equipment`, `meter_chains`, `fixed_cost_items`, `tenants`.

In Hibernate 6 the recommended annotation is `@SQLRestriction` (replaces the deprecated `@Where`):

```java
@Entity
@SQLRestriction("deleted_at IS NULL")
public class PropertyJpaEntity { ... }
```

This appends `AND deleted_at IS NULL` to all JPQL and Criteria API queries automatically. For admin views that need to see soft-deleted records, use `@Filter` instead, which can be toggled per session:

```java
@Entity
@FilterDef(name = "activeOnly", defaultCondition = "deleted_at IS NULL")
@Filter(name = "activeOnly")
public class PropertyJpaEntity { ... }
// In the service: entityManager.unwrap(Session.class).enableFilter("activeOnly");
```

### 7.6 Partition Strategy Recommendation (V2)

**`metering.meter_readings`** — Partition by `RANGE (reading_date)` with annual partitions. At 10 meters × 365 readings/year × N properties this is the fastest-growing table. Annual partitions give the query planner partition pruning for date-bounded profitability queries. Trigger: partition when row count exceeds 5 million or when profitability calculation p95 exceeds 1 second.

```sql
-- V2 example (not in V1 migration set)
CREATE TABLE metering.meter_readings (... ) PARTITION BY RANGE (reading_date);
CREATE TABLE metering.meter_readings_2024
    PARTITION OF metering.meter_readings
    FOR VALUES FROM ('2024-01-01') TO ('2025-01-01');
```

**`shared.audit_log`** — Partition by `RANGE (recorded_at)` with monthly partitions. Audit log is write-heavy and queries are almost always bounded by time range. Monthly partitions allow archiving old partitions to cold storage. Trigger: partition when row count exceeds 10 million.

**`shared.outbox_events`** — Do not partition. A scheduled cleanup job should delete `SENT` and `FAILED` events older than 7 days. This table should stay under 10,000 rows at all times.

---

## 8. Flyway Migration File List

All migration files live in `src/main/resources/db/migration/`. Flyway is configured with `locations=classpath:db/migration` and `schemas=identity,property,metering,fixed_cost,occupancy,contract,profitability,shared`.

| File | Creates | GIST Constraints | Notes |
|---|---|---|---|
| `V1__create_shared_infrastructure.sql` | `shared` schema, `shared.set_updated_at()` trigger function | None | Must run first; trigger function referenced by all subsequent triggers |
| `V2__create_identity_schema.sql` | `identity` schema, `identity.user_accounts`, `identity.refresh_tokens`, `identity.email_verification_tokens`, `identity.password_reset_tokens` | None | |
| `V3__create_property_schema.sql` | `property` schema, `property.properties`, `property.equipment` | None | |
| `V4__create_metering_schema.sql` | `metering` schema, `metering.meter_chains`, `metering.meters`, `metering.meter_readings`, `metering.meter_replacements`, `metering.reading_photos`, `metering.utility_tariffs` | `excl_utility_tariffs_no_overlap` | **Contains GIST exclusion constraint.** Requires `btree_gist` (added in V1). |
| `V5__create_fixed_cost_schema.sql` | `fixed_cost` schema, `fixed_cost.fixed_cost_items`, `fixed_cost.fixed_cost_periods` | `excl_fixed_cost_periods_no_overlap` | **Contains GIST exclusion constraint.** |
| `V6__create_occupancy_schema.sql` | `occupancy` schema, `occupancy.tenants`, `occupancy.tenant_occupancy_periods` | `excl_occupancy_no_overlap` | **Contains GIST exclusion constraint** and partial unique index `uq_tenant_occupancy_periods_tenant_active`. |
| `V7__create_contract_schema.sql` | `contract` schema, `contract.contracts`, `contract.contract_tenants`, `contract.contract_documents` | None | Contains covering indexes with INCLUDE clause (Flyway-only). |
| `V8__create_profitability_schema.sql` | `profitability` schema, `profitability.profitability_snapshots` | None | V2 table; no application code writes to it in V1. |
| `V9__create_shared_tables.sql` | `shared.outbox_events`, `shared.audit_log` | None | JSONB columns; see Section 9 for hypersistence-utils dependency. |

### Notes for GIST Migrations (V4, V5, V6)

The `ALTER TABLE ... ADD CONSTRAINT excl_... EXCLUDE USING gist (...)` statement must appear in the Flyway SQL file, not in any Hibernate schema generation. If `spring.jpa.hibernate.ddl-auto` is set to anything other than `validate`, Hibernate will attempt to generate the schema and will produce incorrect DDL for GIST constraints.

Production configuration:
```yaml
# application-prod.yml
spring:
  jpa:
    hibernate:
      ddl-auto: validate
  flyway:
    enabled: true
    locations: classpath:db/migration
```

Development configuration:
```yaml
# application-dev.yml
spring:
  jpa:
    hibernate:
      ddl-auto: validate   # Flyway runs first; Hibernate only validates
  flyway:
    enabled: true
    clean-disabled: false  # allow flyway:clean in dev only
```

---

## 9. JPA Entity Mapping Notes

### 9.1 Dependency: hypersistence-utils for JSONB

`shared.outbox_events` and `shared.audit_log` use JSONB columns. These require:

```xml
<!-- pom.xml -->
<dependency>
    <groupId>io.hypersistence</groupId>
    <artifactId>hypersistence-utils-hibernate-63</artifactId>
    <version>3.7.0</version>
</dependency>
```

Use the `-hibernate-63` artifact variant for Hibernate 6.3.x (Spring Boot 3.3+). Verify the artifact version matches the Hibernate minor version in use.

### 9.2 identity.user_accounts

```java
@Entity
@Table(name = "user_accounts", schema = "identity")
@SQLRestriction("deleted_at IS NULL")
public class UserAccountJpaEntity {

    @Id @GeneratedValue @UuidGenerator
    private UUID id;

    @Column(nullable = false, unique = true, length = 254)
    private String email;

    @Column(nullable = false, length = 255)
    private String passwordHash;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private UserRole role;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 30)
    private AccountStatus status;

    @Column(nullable = false, length = 100)
    private String firstName;

    @Column(nullable = false, length = 100)
    private String lastName;

    @CreationTimestamp
    private Instant createdAt;

    @UpdateTimestamp
    private Instant updatedAt;

    private Instant deletedAt;
}
```

`@SQLRestriction("deleted_at IS NULL")` — Hibernate 6 replacement for deprecated `@Where`. Applied to the entity class, not the field.

Cross-schema entities (`refresh_tokens`, `email_verification_tokens`, `password_reset_tokens`) store `userId` as a plain `UUID` field — no `@ManyToOne`. The `user_id` column references `user_accounts.id` logically but no JPA association is declared.

### 9.3 metering.meter_chains

```java
@Entity
@Table(name = "meter_chains", schema = "metering")
@SQLRestriction("deleted_at IS NULL")
public class MeterChainJpaEntity {

    @Id @GeneratedValue @UuidGenerator
    private UUID id;

    @Column(nullable = false)
    private UUID propertyId;   // logical FK — no @ManyToOne

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 30)
    private UtilityType utilityType;

    @Column(nullable = false, length = 20)
    private String unitOfMeasure;

    @OneToMany(mappedBy = "meterChain", cascade = CascadeType.ALL,
               orphanRemoval = true, fetch = FetchType.LAZY)
    @OrderBy("installedAt ASC")
    private List<MeterJpaEntity> meters = new ArrayList<>();

    @OneToMany(mappedBy = "meterChain", cascade = CascadeType.ALL,
               fetch = FetchType.LAZY)
    @OrderBy("replacementDate ASC")
    private List<MeterReplacementJpaEntity> replacements = new ArrayList<>();

    @CreationTimestamp
    private Instant createdAt;

    @UpdateTimestamp
    private Instant updatedAt;

    private Instant deletedAt;
}
```

### 9.4 metering.meter_readings — IMMUTABLE

```java
@Entity
@Table(name = "meter_readings", schema = "metering")
@Immutable   // Hibernate: suppresses all UPDATE generation for this entity
public class MeterReadingJpaEntity {

    @Id @GeneratedValue @UuidGenerator
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "meter_id", nullable = false,
                foreignKey = @ForeignKey(name = "fk_meter_readings_meters"))
    private MeterJpaEntity meter;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "meter_chain_id", nullable = false,
                foreignKey = @ForeignKey(name = "fk_meter_readings_chains"))
    private MeterChainJpaEntity meterChain;

    @Column(nullable = false, precision = 20, scale = 6)
    private BigDecimal readingValue;

    @Column(nullable = false)
    private LocalDate readingDate;

    private UUID photoFileId;   // logical FK — no @ManyToOne

    private UUID createdBy;     // logical FK — no @ManyToOne

    @CreationTimestamp
    private Instant createdAt;
}
```

`@Immutable` means Hibernate will not issue any `UPDATE` statement even if the entity's fields are changed in memory. This is the second enforcement layer after the application's no-update policy. Attempting to flush a dirty `MeterReadingJpaEntity` will be silently ignored by Hibernate.

### 9.5 metering.utility_tariffs

```java
@Entity
@Table(name = "utility_tariffs", schema = "metering")
// NOTE: GIST exclusion constraint excl_utility_tariffs_no_overlap is defined
// in V4__create_metering_schema.sql and CANNOT be represented as a JPA annotation.
public class UtilityTariffJpaEntity {

    @Id @GeneratedValue @UuidGenerator
    private UUID id;

    @Column(nullable = false)
    private UUID propertyId;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 30)
    private UtilityType utilityType;

    @Column(nullable = false, precision = 20, scale = 6)
    private BigDecimal pricePerUnit;

    @Column(nullable = false, length = 3)
    private String currencyCode;

    @Column(nullable = false)
    private LocalDate validFrom;

    @Column
    private LocalDate validTo;   // nullable — null means currently active

    @CreationTimestamp
    private Instant createdAt;

    @Column(nullable = false)
    private UUID createdBy;
}
```

Only `validTo` is mutable after creation. The `TariffPeriodClosureService` sets it via a `@Modifying` JPQL query to avoid loading the full entity:

```java
@Modifying
@Query("UPDATE UtilityTariffJpaEntity t SET t.validTo = :validTo WHERE t.id = :id")
void closeTariff(UUID id, LocalDate validTo);
```

### 9.6 fixed_cost.fixed_cost_periods — effectively immutable

```java
@Entity
@Table(name = "fixed_cost_periods", schema = "fixed_cost")
// NOTE: GIST exclusion constraint excl_fixed_cost_periods_no_overlap is defined
// in V5__create_fixed_cost_schema.sql and CANNOT be represented as a JPA annotation.
public class FixedCostPeriodJpaEntity {

    @Id @GeneratedValue @UuidGenerator
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "item_id", nullable = false,
                foreignKey = @ForeignKey(name = "fk_fixed_cost_periods_items"))
    private FixedCostItemJpaEntity item;

    @Column(nullable = false, precision = 20, scale = 2)
    private BigDecimal amountPerMonth;

    @Column(nullable = false, length = 3)
    private String currencyCode;

    @Column(nullable = false)
    private LocalDate validFrom;

    @Column
    private LocalDate validTo;   // null = active; set via @Modifying query only

    @CreationTimestamp
    private Instant createdAt;

    @Column(nullable = false)
    private UUID createdBy;
}
```

### 9.7 occupancy.tenant_occupancy_periods

```java
@Entity
@Table(name = "tenant_occupancy_periods", schema = "occupancy")
// NOTE: GIST exclusion constraint excl_occupancy_no_overlap is defined
// in V6__create_occupancy_schema.sql and CANNOT be represented as a JPA annotation.
// NOTE: Partial unique index uq_tenant_occupancy_periods_tenant_active is defined
// in V6__create_occupancy_schema.sql and CANNOT be represented as a JPA annotation.
public class TenantOccupancyPeriodJpaEntity {

    @Id @GeneratedValue @UuidGenerator
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "tenant_id", nullable = false,
                foreignKey = @ForeignKey(name = "fk_tenant_occupancy_periods_tenant"))
    private TenantJpaEntity tenant;

    @Column(nullable = false)
    private UUID propertyId;   // logical FK — no @ManyToOne

    @Column(nullable = false)
    private LocalDate startDate;

    @Column
    private LocalDate endDate;   // null = currently occupying

    private String notes;

    @CreationTimestamp
    private Instant createdAt;

    @UpdateTimestamp
    private Instant updatedAt;
}
```

### 9.8 shared.outbox_events — JSONB

```java
@Entity
@Table(name = "outbox_events", schema = "shared")
public class OutboxEventJpaEntity {

    @Id @GeneratedValue @UuidGenerator
    private UUID id;

    @Column(nullable = false, length = 255)
    private String eventType;

    @Column(nullable = false, length = 100)
    private String aggregateType;

    @Column(nullable = false)
    private UUID aggregateId;

    @Type(JsonBinaryType.class)
    @Column(columnDefinition = "jsonb", nullable = false)
    private String payload;   // raw JSON; deserialized by consumer

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private OutboxEventStatus status;

    @CreationTimestamp
    private Instant createdAt;

    private Instant processedAt;
    private Instant failedAt;

    @Column(nullable = false)
    private int retryCount;

    private String lastError;
}
```

`@Type(JsonBinaryType.class)` is from `io.hypersistence.utils.hibernate.type.json.JsonBinaryType`. It maps the `String` field to the `jsonb` PostgreSQL type, enabling storage of arbitrary JSON without manual serialization in the entity.

### 9.9 shared.audit_log — JSONB, IMMUTABLE

```java
@Entity
@Table(name = "audit_log", schema = "shared")
@Immutable   // append-only; no updates ever
public class AuditLogJpaEntity {

    @Id @GeneratedValue @UuidGenerator
    private UUID id;

    @Column(nullable = false, length = 100)
    private String eventType;

    @Column(nullable = false, length = 100)
    private String aggregateType;

    @Column(nullable = false)
    private UUID aggregateId;

    private UUID actorUserId;   // nullable; null for system actions

    @Type(JsonBinaryType.class)
    @Column(columnDefinition = "jsonb")
    private String beforeValue;   // null for CREATE events

    @Type(JsonBinaryType.class)
    @Column(columnDefinition = "jsonb")
    private String afterValue;    // null for DELETE events

    @Type(JsonBinaryType.class)
    @Column(columnDefinition = "jsonb", nullable = false)
    private String payload;

    @Column(columnDefinition = "inet")
    private String ipAddress;
    // PostgreSQL INET type; no native Java type; stored as String;
    // consider a custom @Type for INET if validation is needed

    @CreationTimestamp
    private Instant recordedAt;
}
```

### 9.10 Cross-Cutting JPA Rules

**Fetch strategy:** Every `@ManyToOne` and `@OneToMany` uses `fetch = FetchType.LAZY`. Eager loading is prohibited. ArchUnit rule:

```java
@ArchTest
static final ArchRule noEagerFetching =
    noFields()
        .that().areAnnotatedWith(ManyToOne.class)
        .or().areAnnotatedWith(OneToMany.class)
        .should().beAnnotatedWith(
            AnnotationCondition.of(ManyToOne.class, a -> a.fetch() == FetchType.EAGER)
        );
```

**`spring.jpa.hibernate.ddl-auto=validate`** in all environments. Flyway owns all DDL. Hibernate only validates that the schema matches entity mappings at startup. Any schema mismatch fails fast at application startup, not silently at runtime.

**`@CreationTimestamp` / `@UpdateTimestamp`:** Hibernate-specific annotations mapping to `created_at` and `updated_at` columns. They are set by Hibernate before insert/update respectively. For entities that are `@Immutable`, `@UpdateTimestamp` is not present (immutable entities have no `updated_at` column).

**Column naming:** `SpringPhysicalNamingStrategy` (the Spring Boot default) converts camelCase Java field names to `snake_case` column names automatically. Field `readingValue` maps to column `reading_value`. No `@Column(name = ...)` is needed for standard fields — only for cases where the Java name would not produce the correct column name (e.g., `UUID propertyId` → `property_id` — this works correctly).

---

## 10. Open Questions Impact

### A-02: Pro-ration formula for contract income

**Schema impact:** None. `monthly_income_amount NUMERIC(20,2)` stores the monthly amount regardless of which formula is chosen. Pro-ration is arithmetic in `ProfitabilityCalculationService`. No schema migration needed when A-02 is resolved.

**Recommendation:** Use actual calendar days: `pro_rated = monthly_income_amount / days_in_month * active_days_in_period`. This is the most financially accurate method, avoids surprises on months with different day counts, and requires only `LocalDate` arithmetic with no additional stored columns.

### A-03: Tariff gap handling

**Current schema state:** The GIST exclusion constraint prevents overlapping periods but does not prevent gaps. A date range with no tariff record is a valid database state.

**Impact if "warn and continue" is chosen (recommended):** No schema change. `UtilityCostCalculationService` detects gaps and returns them in a `List<TariffGapWarning>` within its result object. No table needed.

**Impact if a warning persistence table is added in V2:**
```sql
-- V10__add_tariff_gap_warnings.sql (V2 only — not in V1 migration set)
CREATE TABLE metering.tariff_gap_warnings (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    property_id  UUID         NOT NULL,
    utility_type VARCHAR(30)  NOT NULL,
    gap_start    DATE         NOT NULL,
    gap_end      DATE         NOT NULL,
    detected_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);
```

### A-09: Property deletion with active tenants / meters

**Current schema:** All within-schema FKs use `ON DELETE RESTRICT`. Cross-schema references have no DB constraint.

**Chosen behavior (Phase 2, PropertyDeletionService):** Block deletion if any of the following exist for the property:
- Active meters (`metering.meters WHERE status = 'ACTIVE'`)
- Open occupancies (`occupancy.tenant_occupancy_periods WHERE end_date IS NULL`)
- Open contracts (`contract.contracts WHERE status = 'ACTIVE' AND end_date IS NULL`)

The schema supports this without changes. `ON DELETE RESTRICT` within the `property` schema (equipment) is already correct. Cross-schema blocking is implemented in application code.

**If "auto-close" policy were chosen instead:** Requires `ON DELETE CASCADE` on within-schema FKs and cross-schema cascade logic. This is a destructive change requiring:
```sql
-- would require in a new migration:
ALTER TABLE property.equipment
    DROP CONSTRAINT fk_equipment_properties,
    ADD CONSTRAINT fk_equipment_properties
        FOREIGN KEY (property_id) REFERENCES property.properties(id)
        ON DELETE CASCADE;
```
The current `RESTRICT` design intentionally prevents this from happening silently. Reversing this is a deliberate, breaking migration decision.

### A-10: ADMIN write scope (read-only vs. full CRUD)

**Current schema:** No row-level security (RLS) is applied. All ownership scoping is in application code (`@PreAuthorize`, `verifyAccess()`).

**If ADMIN is confirmed read-only at the DB level (V2 option):** PostgreSQL RLS policies can enforce this without schema changes:

```sql
-- Example: restrict writes to owner only at DB level (V2 consideration)
ALTER TABLE property.properties ENABLE ROW LEVEL SECURITY;
CREATE POLICY properties_owner_write ON property.properties
    FOR ALL TO pms_app_role
    USING (true)   -- all rows visible (ADMIN can read all via app-layer bypass)
    WITH CHECK (owner_user_id = current_setting('app.current_user_id')::uuid);
```

**V1 recommendation:** Do not implement RLS in V1. Application-layer authorization is sufficient for a modular monolith. RLS adds complexity to HikariCP connection pooling (the `SET LOCAL app.current_user_id` pattern requires careful transaction management). Revisit if ADMIN write restriction becomes a hard compliance requirement.

**No schema migration is needed when A-10 is resolved** — authorization is a behavioral change, not a structural one, unless RLS is chosen.

---

*End of Phase 4 — Database Schema Design*

*Document version 1.0 | Date 2026-03-14*
*Based on: Phase 1 (Problem Analyst output), Phase 2 (DDD Architect output), Phase 3 (Backend Architect output)*
*Stack: PostgreSQL 16 + Flyway + Hibernate 6 + Spring Data JPA (Spring Boot 3.3+) + Java 21*
