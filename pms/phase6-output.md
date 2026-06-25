# PMS Phase 6 — Event-Driven Subsystem Design

**Document version:** 1.0
**Date:** 2026-03-16
**Based on:** Phase 1 (Problem Analyst), Phase 2 (DDD), Phase 3 (Backend Architecture), Phase 4 (Database Schema), Phase 5 (Security Model)
**Author role:** Backend Architect + Software Architect (Event-Driven Systems)
**Runtime:** Java 21 + Spring Boot 3.3+ + PostgreSQL 16

---

## Table of Contents

1. [Event Taxonomy](#1-event-taxonomy)
   - 1.1 Domain Events (within bounded context, in-process only)
   - 1.2 Integration Events (cross-module, through outbox)
2. [Concrete JSON Payload Examples](#2-concrete-json-payload-examples)
3. [Event Flows](#3-event-flows)
4. [Transactional Outbox Implementation](#4-transactional-outbox-implementation)
5. [Idempotency Strategy](#5-idempotency-strategy)
6. [Event Versioning Strategy](#6-event-versioning-strategy)
7. [Consistency Guarantees](#7-consistency-guarantees)
8. [ShedLock Configuration](#8-shedlock-configuration)
9. [Monitoring and Observability](#9-monitoring-and-observability)
10. [Spring Cloud Stream Migration Path](#10-spring-cloud-stream-migration-path)

---

## 1. Event Taxonomy

### Design Principles

**Domain events** are raised by aggregate roots as a side-effect of state changes. They are published synchronously within the same transaction using `ApplicationEventPublisher.publishEvent()`. Domain event listeners annotated with `@TransactionalEventListener(phase = BEFORE_COMMIT)` write an `OutboxEntry` into `shared.outbox_events` in the same ACID transaction. If the transaction rolls back, the outbox entry does not exist. Zero events are lost on crash.

**Integration events** are the projection of domain events into the cross-module communication layer. Their names appear in `outbox_events.event_type` as dot-separated strings. They carry a self-contained payload — the consumer must not need to call back to the producer to reconstruct what happened.

**Naming convention:** all event names use past tense. A command is `RecordMeterReading`. The resulting domain event is `MeterReadingRecorded`. This is not cosmetic — it expresses that the event represents a fact that has already occurred and cannot be undone.

---

### 1.1 Domain Events (within a single bounded context)

Domain events are Java records implementing the `DomainEvent` sealed interface defined in `com.pms.shared`. They are package-private to their owning module's `domain.event` package unless explicitly declared public (which is only done when the AuditModule needs direct visibility).

#### IdentityModule domain events

| Event Class | Aggregate | Trigger | Key Fields |
|---|---|---|---|
| `UserRegistered` | `UserAccount` | `AuthService.register()` | `userId`, `email`, `occurredAt` |
| `EmailVerified` | `UserAccount` | `AuthService.verifyEmail()` | `userId`, `occurredAt` |
| `LoginSucceeded` | `UserAccount` | `AuthService.login()` | `userId`, `ipAddress`, `userAgent`, `occurredAt` |
| `LoginFailed` | `UserAccount` | `AuthService.login()` | `email`, `ipAddress`, `reason`, `occurredAt` |
| `PasswordResetRequested` | `UserAccount` | `AuthService.requestPasswordReset()` | `userId`, `rawToken`, `expiresAt`, `occurredAt` |
| `PasswordChanged` | `UserAccount` | `AuthService.resetPassword()` | `userId`, `occurredAt` — triggers session revocation |
| `TokenTheftDetected` | `UserAccount` | `AuthService.refresh()` — used token reuse | `userId`, `familyId`, `ipAddress`, `occurredAt` |

#### PropertyModule domain events

| Event Class | Aggregate | Trigger | Key Fields |
|---|---|---|---|
| `PropertyCreated` | `Property` | `PropertyService.createProperty()` | `propertyId`, `ownerUserId`, `name`, `address`, `occurredAt` |
| `PropertyUpdated` | `Property` | `PropertyService.updateProperty()` | `propertyId`, `ownerUserId`, `changedFields`, `occurredAt` |
| `PropertySoftDeleted` | `Property` | `PropertyService.softDeleteProperty()` | `propertyId`, `ownerUserId`, `deletedAt`, `occurredAt` |

#### MeteringModule domain events

| Event Class | Aggregate | Trigger | Key Fields |
|---|---|---|---|
| `MeterChainCreated` | `MeterChain` | `MeteringService.createMeterChain()` | `meterChainId`, `propertyId`, `utilityType`, `unitOfMeasure`, `occurredAt` |
| `MeterInstalled` | `MeterChain` | `MeteringService.createMeterChain()` — first meter in new chain | `meterChainId`, `meterId`, `propertyId`, `serialNumber`, `installedAt`, `initialReadingValue`, `initialReadingDate`, `occurredAt` |
| `MeterReadingRecorded` | `MeterChain` | `MeteringService.recordReading()` | `readingId`, `meterId`, `meterChainId`, `propertyId`, `readingValue`, `readingDate`, `previousReadingValue`, `previousReadingDate`, `hasPhoto`, `recordedByUserId`, `occurredAt` |
| `MeterReplaced` | `MeterChain` | `MeteringService.replaceMeter()` | `replacementId`, `meterChainId`, `propertyId`, `oldMeterId`, `oldMeterFinalReading`, `newMeterId`, `newMeterInitialReading`, `replacementDate`, `occurredAt` |
| `UtilityTariffCreated` | `UtilityTariff` | `TariffService.createTariff()` | `tariffId`, `propertyId`, `utilityType`, `pricePerUnit`, `currencyCode`, `validFrom`, `occurredAt` |
| `UtilityTariffSuperseded` | `UtilityTariff` | `TariffService.createTariff()` — closes predecessor | `supersededTariffId`, `propertyId`, `utilityType`, `validTo`, `supersededByTariffId`, `occurredAt` |

#### FixedCostModule domain events

| Event Class | Aggregate | Trigger | Key Fields |
|---|---|---|---|
| `FixedCostItemCreated` | `FixedCostItem` | `FixedCostService.createItem()` | `itemId`, `propertyId`, `name`, `category`, `occurredAt` |
| `FixedCostPeriodStarted` | `FixedCostItem` | `FixedCostService.startNewPeriod()` | `periodId`, `itemId`, `propertyId`, `amountPerMonth`, `currencyCode`, `validFrom`, `occurredAt` |
| `FixedCostPeriodClosed` | `FixedCostItem` | `FixedCostService.startNewPeriod()` — closes predecessor | `periodId`, `itemId`, `propertyId`, `validTo`, `occurredAt` |

#### OccupancyModule domain events

| Event Class | Aggregate | Trigger | Key Fields |
|---|---|---|---|
| `TenantCreated` | `Tenant` | `OccupancyService.createTenant()` | `tenantId`, `ownerUserId`, `firstName`, `lastName`, `occurredAt` |
| `TenantOccupancyStarted` | `Tenant` | `OccupancyService.assignTenant()` | `occupancyId`, `tenantId`, `propertyId`, `startDate`, `occurredAt` |
| `TenantOccupancyEnded` | `Tenant` | `OccupancyService.recordDeparture()` | `occupancyId`, `tenantId`, `propertyId`, `endDate`, `occurredAt` |

#### ContractModule domain events

| Event Class | Aggregate | Trigger | Key Fields |
|---|---|---|---|
| `ContractCreated` | `Contract` | `ContractService.createContract()` | `contractId`, `propertyId`, `tenantIds`, `monthlyIncomeAmount`, `currencyCode`, `startDate`, `endDate`, `occurredAt` |
| `ContractTerminated` | `Contract` | `ContractService.terminateContract()` | `contractId`, `propertyId`, `terminationDate`, `finalIncomeAmount`, `occurredAt` |

---

### 1.2 Integration Events (cross-module, through outbox)

Integration events flow from a source module through `shared.outbox_events` to one or more target modules. In V1 the `OutboxWorker` dispatches them via in-process method calls. In V2 it publishes them to RabbitMQ exchanges. The event payload format does not change between V1 and V2 — only the transport layer changes.

The `event_type` column in `shared.outbox_events` uses the format `{source-module}.{entity}.{action}` in kebab-case.

| Event Type | Source Module | Target Module(s) | Trigger Domain Event | Idempotency Key |
|---|---|---|---|---|
| `metering.meter-reading.recorded` | MeteringModule | ProfitabilityModule | `MeterReadingRecorded` | `readingId` (UUID) |
| `metering.meter.replaced` | MeteringModule | ProfitabilityModule, AuditModule | `MeterReplaced` | `replacementId` (UUID) |
| `metering.tariff.created` | MeteringModule | ProfitabilityModule, AuditModule | `UtilityTariffCreated` | `tariffId` (UUID) |
| `metering.tariff.superseded` | MeteringModule | AuditModule | `UtilityTariffSuperseded` | `supersededTariffId` (UUID) |
| `fixed-cost.period.started` | FixedCostModule | ProfitabilityModule, AuditModule | `FixedCostPeriodStarted` | `periodId` (UUID) |
| `fixed-cost.period.closed` | FixedCostModule | ProfitabilityModule, AuditModule | `FixedCostPeriodClosed` | `periodId` (UUID) |
| `contract.created` | ContractModule | ProfitabilityModule, AuditModule | `ContractCreated` | `contractId` (UUID) |
| `contract.terminated` | ContractModule | ProfitabilityModule, AuditModule | `ContractTerminated` | `contractId` (UUID) |
| `identity.user.registered` | IdentityModule | NotificationModule | `UserRegistered` | `userId` (UUID) |
| `identity.password-reset.requested` | IdentityModule | NotificationModule | `PasswordResetRequested` | `userId + tokenHash` composite |
| `identity.password.changed` | IdentityModule | AuditModule | `PasswordChanged` | `userId + occurredAt` composite |
| `identity.token-theft.detected` | IdentityModule | AuditModule, NotificationModule | `TokenTheftDetected` | `familyId` (UUID) |
| `property.created` | PropertyModule | AuditModule | `PropertyCreated` | `propertyId` (UUID) |
| `property.deleted` | PropertyModule | MeteringModule, OccupancyModule, ContractModule | `PropertySoftDeleted` | `propertyId` (UUID) |

#### Integration event payload design rules

1. Every integration event payload includes: `eventId` (UUID for idempotency), `eventType`, `eventVersion` (integer), `occurredAt` (ISO 8601 with milliseconds and Z suffix), `aggregateId`, `aggregateType`, `sourceModule`, `payload` (nested object).
2. The `payload` object is self-contained. It includes denormalized data the consumer needs without a callback. For example, `metering.meter-reading.recorded` includes `propertyId`, `ownerUserId`, and `utilityType` even though these could be looked up from `meterChainId` — the consumer must not need to make a lookup.
3. Monetary amounts in payloads are strings with fixed decimal notation (e.g., `"1234.560000"`) to avoid floating-point precision loss in JSON. Six decimal places for calculation intermediaries, two for storage-level amounts.
4. Dates are `LocalDate` serialized as `"YYYY-MM-DD"` strings. Timestamps are `Instant` serialized as `"YYYY-MM-DDTHH:mm:ss.SSSZ"` strings.

---

## 2. Concrete JSON Payload Examples

### 2.1 metering.meter-reading.recorded

```json
{
  "eventId": "550e8400-e29b-41d4-a716-446655440000",
  "eventType": "metering.meter-reading.recorded",
  "eventVersion": 1,
  "occurredAt": "2026-03-15T14:23:45.123Z",
  "aggregateId": "a1b2c3d4-0001-0001-0001-000000000001",
  "aggregateType": "MeterChain",
  "sourceModule": "metering",
  "payload": {
    "readingId": "b2c3d4e5-0002-0002-0002-000000000002",
    "meterId": "c3d4e5f6-0003-0003-0003-000000000003",
    "meterChainId": "a1b2c3d4-0001-0001-0001-000000000001",
    "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
    "ownerUserId": "e5f6a7b8-0005-0005-0005-000000000005",
    "readingId": "b2c3d4e5-0002-0002-0002-000000000002",
    "readingDate": "2026-03-15",
    "readingValue": "5234.543210",
    "previousReadingDate": "2026-02-15",
    "previousReadingValue": "5100.123456",
    "consumedUnits": "134.419754",
    "utilityType": "ELECTRICITY",
    "unitOfMeasure": "kWh",
    "hasPhoto": true,
    "photoFileId": "f6a7b8c9-0006-0006-0006-000000000006",
    "recordedByUserId": "e5f6a7b8-0005-0005-0005-000000000005"
  }
}
```

### 2.2 metering.meter.replaced

```json
{
  "eventId": "660e8400-e29b-41d4-a716-446655440001",
  "eventType": "metering.meter.replaced",
  "eventVersion": 1,
  "occurredAt": "2026-03-10T09:00:00.000Z",
  "aggregateId": "a1b2c3d4-0001-0001-0001-000000000001",
  "aggregateType": "MeterChain",
  "sourceModule": "metering",
  "payload": {
    "replacementId": "a9b8c7d6-0009-0009-0009-000000000009",
    "meterChainId": "a1b2c3d4-0001-0001-0001-000000000001",
    "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
    "ownerUserId": "e5f6a7b8-0005-0005-0005-000000000005",
    "utilityType": "ELECTRICITY",
    "unitOfMeasure": "kWh",
    "replacementDate": "2026-03-10",
    "oldMeterId": "c3d4e5f6-0003-0003-0003-000000000003",
    "oldMeterSerialNumber": "ELEC-OLD-00123",
    "oldMeterFinalReadingId": "r1r1r1r1-0011-0011-0011-000000000011",
    "oldMeterFinalReadingValue": "15000.000000",
    "oldMeterFinalReadingDate": "2026-03-10",
    "newMeterId": "d4e5f6a7-0012-0012-0012-000000000012",
    "newMeterSerialNumber": "ELEC-NEW-00456",
    "newMeterInitialReadingId": "r2r2r2r2-0013-0013-0013-000000000013",
    "newMeterInitialReadingValue": "0.000000",
    "newMeterInitialReadingDate": "2026-03-10",
    "replacedByUserId": "e5f6a7b8-0005-0005-0005-000000000005",
    "notes": "Meter failed calibration; replaced under warranty"
  }
}
```

### 2.3 metering.tariff.created and metering.tariff.superseded

When a new tariff is created, the predecessor tariff (if any) is closed atomically in the same transaction. Two separate integration events are written to the outbox in the same transaction: one for the superseded tariff and one for the new tariff.

**metering.tariff.superseded** (written first — predecessor closure):

```json
{
  "eventId": "770e8400-e29b-41d4-a716-446655440002",
  "eventType": "metering.tariff.superseded",
  "eventVersion": 1,
  "occurredAt": "2026-04-01T00:00:00.000Z",
  "aggregateId": "t1t1t1t1-0021-0021-0021-000000000021",
  "aggregateType": "UtilityTariff",
  "sourceModule": "metering",
  "payload": {
    "supersededTariffId": "t1t1t1t1-0021-0021-0021-000000000021",
    "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
    "ownerUserId": "e5f6a7b8-0005-0005-0005-000000000005",
    "utilityType": "ELECTRICITY",
    "previousPricePerUnit": "0.680000",
    "currencyCode": "PLN",
    "validFrom": "2026-01-01",
    "validTo": "2026-03-31",
    "supersededByTariffId": "t2t2t2t2-0022-0022-0022-000000000022"
  }
}
```

**metering.tariff.created** (written second — new tariff):

```json
{
  "eventId": "880e8400-e29b-41d4-a716-446655440003",
  "eventType": "metering.tariff.created",
  "eventVersion": 1,
  "occurredAt": "2026-04-01T00:00:00.000Z",
  "aggregateId": "t2t2t2t2-0022-0022-0022-000000000022",
  "aggregateType": "UtilityTariff",
  "sourceModule": "metering",
  "payload": {
    "tariffId": "t2t2t2t2-0022-0022-0022-000000000022",
    "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
    "ownerUserId": "e5f6a7b8-0005-0005-0005-000000000005",
    "utilityType": "ELECTRICITY",
    "pricePerUnit": "0.750000",
    "currencyCode": "PLN",
    "unitOfMeasure": "kWh",
    "validFrom": "2026-04-01",
    "validTo": null,
    "supersededTariffId": "t1t1t1t1-0021-0021-0021-000000000021",
    "createdByUserId": "e5f6a7b8-0005-0005-0005-000000000005"
  }
}
```

### 2.4 contract.created

```json
{
  "eventId": "990e8400-e29b-41d4-a716-446655440004",
  "eventType": "contract.created",
  "eventVersion": 1,
  "occurredAt": "2026-03-01T10:15:00.000Z",
  "aggregateId": "cc1cc1cc-0031-0031-0031-000000000031",
  "aggregateType": "Contract",
  "sourceModule": "contract",
  "payload": {
    "contractId": "cc1cc1cc-0031-0031-0031-000000000031",
    "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
    "ownerUserId": "e5f6a7b8-0005-0005-0005-000000000005",
    "tenants": [
      {
        "tenantId": "tt1tt1tt-0041-0041-0041-000000000041",
        "firstName": "Jan",
        "lastName": "Kowalski",
        "isPrimary": true
      },
      {
        "tenantId": "tt2tt2tt-0042-0042-0042-000000000042",
        "firstName": "Anna",
        "lastName": "Kowalska",
        "isPrimary": false
      }
    ],
    "monthlyIncomeAmount": "2500.00",
    "currencyCode": "PLN",
    "startDate": "2026-03-01",
    "endDate": "2027-02-28",
    "hasDocument": true,
    "documentFileId": "fd1fd1fd-0051-0051-0051-000000000051",
    "createdByUserId": "e5f6a7b8-0005-0005-0005-000000000005"
  }
}
```

### 2.5 contract.terminated

```json
{
  "eventId": "aa0e8400-e29b-41d4-a716-446655440005",
  "eventType": "contract.terminated",
  "eventVersion": 1,
  "occurredAt": "2026-09-15T16:30:00.000Z",
  "aggregateId": "cc1cc1cc-0031-0031-0031-000000000031",
  "aggregateType": "Contract",
  "sourceModule": "contract",
  "payload": {
    "contractId": "cc1cc1cc-0031-0031-0031-000000000031",
    "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
    "ownerUserId": "e5f6a7b8-0005-0005-0005-000000000005",
    "terminationDate": "2026-09-30",
    "originalEndDate": "2027-02-28",
    "monthlyIncomeAmount": "2500.00",
    "currencyCode": "PLN",
    "contractStartDate": "2026-03-01",
    "proRationNote": "Income for September 2026 will be pro-rated: 30 active days / 30 days in month = full month",
    "terminatedByUserId": "e5f6a7b8-0005-0005-0005-000000000005"
  }
}
```

### 2.6 fixed-cost.period.started and fixed-cost.period.closed

**fixed-cost.period.closed** (predecessor closure — written atomically before new period):

```json
{
  "eventId": "bb0e8400-e29b-41d4-a716-446655440006",
  "eventType": "fixed-cost.period.closed",
  "eventVersion": 1,
  "occurredAt": "2026-04-01T00:00:00.000Z",
  "aggregateId": "fc1fc1fc-0061-0061-0061-000000000061",
  "aggregateType": "FixedCostItem",
  "sourceModule": "fixed-cost",
  "payload": {
    "periodId": "fp1fp1fp-0071-0071-0071-000000000071",
    "itemId": "fc1fc1fc-0061-0061-0061-000000000061",
    "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
    "ownerUserId": "e5f6a7b8-0005-0005-0005-000000000005",
    "itemName": "Building Management Fee",
    "amountPerMonth": "350.00",
    "currencyCode": "PLN",
    "validFrom": "2026-01-01",
    "validTo": "2026-03-31",
    "closedByNewPeriodId": "fp2fp2fp-0072-0072-0072-000000000072"
  }
}
```

**fixed-cost.period.started** (new period — written second):

```json
{
  "eventId": "cc0e8400-e29b-41d4-a716-446655440007",
  "eventType": "fixed-cost.period.started",
  "eventVersion": 1,
  "occurredAt": "2026-04-01T00:00:00.000Z",
  "aggregateId": "fc1fc1fc-0061-0061-0061-000000000061",
  "aggregateType": "FixedCostItem",
  "sourceModule": "fixed-cost",
  "payload": {
    "periodId": "fp2fp2fp-0072-0072-0072-000000000072",
    "itemId": "fc1fc1fc-0061-0061-0061-000000000061",
    "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
    "ownerUserId": "e5f6a7b8-0005-0005-0005-000000000005",
    "itemName": "Building Management Fee",
    "amountPerMonth": "420.00",
    "currencyCode": "PLN",
    "validFrom": "2026-04-01",
    "validTo": null,
    "previousPeriodId": "fp1fp1fp-0071-0071-0071-000000000071",
    "previousAmountPerMonth": "350.00",
    "createdByUserId": "e5f6a7b8-0005-0005-0005-000000000005"
  }
}
```

---

## 3. Event Flows

### 3.1 Meter Reading Recorded Flow

**Trigger:** `POST /api/v1/meter-chains/{meterChainId}/readings`

**Happy path:**

```
1.  CLIENT sends POST /api/v1/meter-chains/{meterChainId}/readings
    Body: { "readingDate": "2026-03-15", "readingValue": "5234.54321", "notes": "..." }
    Headers: Authorization: Bearer <accessToken>

2.  MeteringController validates request via @Valid on CreateMeterReadingRequest record.
    Extracts userId from JWT SecurityContext.

3.  MeteringController calls MeteringService.recordReading(meterChainId, userId, request).

4.  @Transactional begins (REQUIRED propagation, default isolation READ COMMITTED).

5.  PropertyAuthorizationService.verifyOwnership(meterChainId, userId) — loads MeterChain,
    verifies chain.propertyId is owned by userId.
    If not found or not owned: throw ResourceNotFoundException (404).

6.  MeterChainRepository.findByIdForUpdate(meterChainId) — SELECT FOR UPDATE on
    metering.meter_chains row. Prevents concurrent reads/replacements during this write.

7.  MeteringService validates domain invariants:
    a. Chain has exactly one ACTIVE meter (BR-007).
    b. readingValue >= activeMeter.lastReadingValue (BR-004).
    c. readingDate > activeMeter.lastReadingDate (BR-005).
    d. readingDate is not in the future (application rule).
    If any fail: throw domain exception → transaction rolls back → 422 response.

8.  meterChain.recordReading(meterId, readingDate, readingValue, userId) — creates MeterReading
    entity, appends to chain's reading collection, raises MeterReadingRecorded domain event
    via this.domainEvents.add(new MeterReadingRecorded(...)).

9.  MeterChainRepository.save(meterChain) — Hibernate flushes:
    INSERT INTO metering.meter_readings (id, meter_id, meter_chain_id, reading_value, ...)
    Unique constraint uq_meter_readings_meter_date enforces BR-005 at DB level as a safety net.

10. ApplicationEventPublisher.publishEvent(meterReadingRecordedEvent) — synchronous call within
    the same thread. Spring dispatches to all registered @TransactionalEventListener handlers.

11. MeteringOutboxListener.onMeterReadingRecorded(event)
    annotated @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    Executes while the transaction is still open.
    Builds OutboxEntry with:
      event_type    = "metering.meter-reading.recorded"
      aggregate_type = "MeterChain"
      aggregate_id   = meterChainId
      payload        = { self-contained JSON — see Section 2.1 }
      status         = "PENDING"
      event_version  = 1
    OutboxEntryRepository.save(entry) — INSERT INTO shared.outbox_events

12. Transaction commits atomically. Both meter_readings row AND outbox_events row commit or
    neither commits. This is the outbox guarantee.

13. MeteringService returns MeterReadingResponse to controller.
    Controller returns HTTP 201 Created with Location header pointing to new reading.

--- (async, separate thread) ---

14. OutboxWorker @Scheduled(fixedDelay = 1000) fires.
    @SchedulerLock(name = "outbox-worker", lockAtMostFor = "PT30S") prevents concurrent workers.
    Queries: SELECT * FROM shared.outbox_events WHERE status = 'PENDING'
             AND (next_retry_at IS NULL OR next_retry_at <= NOW())
             ORDER BY created_at ASC LIMIT 100 FOR UPDATE SKIP LOCKED

15. For each pending OutboxEntry:
    a. UPDATE shared.outbox_events SET status = 'PROCESSING' WHERE id = :entryId
    b. OutboxDispatcher.dispatch(entry) — looks up handler by event_type.
    c. For "metering.meter-reading.recorded": calls ProfitabilityEventConsumer.onMeterReadingRecorded(entry)

16. ProfitabilityEventConsumer.onMeterReadingRecorded(entry):
    @Transactional — own transaction separate from the original write transaction.
    a. INSERT INTO shared.processed_events (event_id, event_type, consumer, processed_at)
       VALUES (:entryId, :eventType, 'profitability', NOW())
       ON CONFLICT (event_id, consumer) DO NOTHING
       → if 0 rows inserted: event already processed by this consumer — skip (idempotency).
       → if 1 row inserted: proceed.
    b. Deserialize payload. Extract propertyId.
    c. Mark any existing profitability_snapshots for this propertyId as stale:
       UPDATE profitability.profitability_snapshots
       SET invalidated_at = NOW()
       WHERE property_id = :propertyId AND invalidated_at IS NULL
       (In V1, profitability is on-demand; this prepares V2 snapshot cache invalidation.)
    d. Commit consumer transaction.

17. OutboxWorker:
    UPDATE shared.outbox_events SET status = 'SENT', processed_at = NOW() WHERE id = :entryId

18. OutboxWorker logs: eventId, eventType, aggregateId, processingDurationMs (structured JSON).
    Micrometer counter: outbox.events.sent.increment(tags: eventType="metering.meter-reading.recorded")
```

**Failure path — consumer throws exception:**

```
15c. ProfitabilityEventConsumer throws RuntimeException.
     Consumer transaction rolls back (processed_events row not inserted).
16.  OutboxWorker catches exception.
     scheduleNextRetry(entry) — sets next_retry_at = NOW() + 2^retryCount seconds, increments retry_count.
     UPDATE shared.outbox_events SET status = 'PENDING', retry_count = :newCount,
            next_retry_at = :nextRetryAt, last_error = :exceptionMessage WHERE id = :entryId
17.  If retry_count >= 5:
     UPDATE shared.outbox_events SET status = 'FAILED', failed_at = NOW() WHERE id = :entryId
     log.error("Dead-lettered event", eventId, eventType, lastError)
     Micrometer counter: outbox.events.failed.increment()
     If total FAILED count exceeds threshold: log.warn("ALERT: outbox dead-letter backlog > 10")
```

---

### 3.2 Meter Replaced Flow

**Trigger:** `POST /api/v1/meter-chains/{meterChainId}/replacement`

```
1.  CLIENT sends POST /api/v1/meter-chains/{meterChainId}/replacement
    Body: {
      "replacementDate": "2026-03-10",
      "oldMeterFinalReadingValue": "15000.000000",
      "newMeterSerialNumber": "ELEC-NEW-00456",
      "newMeterInitialReadingValue": "0.000000",
      "notes": "Meter failed calibration"
    }

2.  MeteringController validates request. Extracts userId.

3.  MeteringService.replaceMeter(meterChainId, userId, request).
    @Transactional begins.

4.  PropertyAuthorizationService.verifyOwnership(meterChainId, userId).

5.  MeterChainRepository.findByIdForUpdate(meterChainId) — SELECT FOR UPDATE.
    Critical: prevents any concurrent reading submission or second replacement.

6.  Validation:
    a. Chain has exactly one ACTIVE meter (oldMeter).
    b. replacementDate >= oldMeter.lastReadingDate (BR-009).
    c. oldMeterFinalReadingValue >= oldMeter.lastReadingValue (BR-004 for final reading).
    d. newMeterInitialReadingValue >= 0.
    e. New serial number not already used in this user's properties (BR-003).

7.  meterChain.replaceMeter(request) executes atomically:
    a. Creates new Meter entity (status = ACTIVE, installedAt = replacementDate).
    b. Updates old Meter: status = RETIRED, retiredAt = replacementDate.
    c. Inserts MeterReading for old meter final reading (reading_date = replacementDate).
    d. Inserts MeterReading for new meter initial reading (reading_date = replacementDate).
    e. Creates MeterReplacement entity.
    f. Raises two domain events:
       - MeterReplaced (for cross-module integration)
       - MeterInstalled (for the new meter — internal audit trail)

8.  MeterChainRepository.save(meterChain) — Hibernate flushes all of the above in one flush.
    DB unique constraints validate:
    - uq_meters_chain_active: only new meter is ACTIVE now.
    - uq_meter_readings_meter_date: final and initial readings dated correctly.
    - uq_meter_replacements_old_meter and uq_meter_replacements_new_meter.

9.  ApplicationEventPublisher publishes both domain events.

10. MeteringOutboxListener handles MeterReplaced:
    Writes OutboxEntry: event_type = "metering.meter.replaced" — see Section 2.2.
    This single event carries full context: both old and new meter data, both readings.

11. Transaction commits.

--- (async) ---

12. OutboxWorker picks up "metering.meter.replaced" entry.

13. Dispatches to ProfitabilityEventConsumer.onMeterReplaced(entry):
    a. Idempotency check on (replacementId, 'profitability').
    b. Invalidate snapshots for propertyId.
    c. Log replacement event for future consumption recalculation context.

14. Dispatches to AuditEventConsumer.onMeterReplaced(entry):
    a. Idempotency check on (replacementId, 'audit').
    b. INSERT INTO shared.audit_log (event_type='METER_REPLACED', aggregate_type='MeterChain',
       aggregate_id=meterChainId, actor_user_id=replacedByUserId, payload=fullJsonPayload)
```

---

### 3.3 Tariff Changed Flow

**Trigger:** `POST /api/v1/properties/{propertyId}/tariffs`

```
1.  CLIENT sends POST /api/v1/properties/{propertyId}/tariffs
    Body: { "utilityType": "ELECTRICITY", "pricePerUnit": "0.750000",
            "currencyCode": "PLN", "validFrom": "2026-04-01" }

2.  TariffController validates request. Extracts userId.

3.  TariffService.createTariff(propertyId, userId, request).
    @Transactional begins.

4.  PropertyAuthorizationService.verifyOwnership(propertyId, userId).

5.  TariffRepository.findOpenTariff(propertyId, utilityType)
    SELECT * FROM metering.utility_tariffs WHERE property_id = ? AND utility_type = ?
    AND valid_to IS NULL FOR UPDATE
    → acquires row lock to prevent concurrent tariff creation race.

6.  Validation:
    a. If existing open tariff: new validFrom > existingTariff.validFrom (no retroactive insert
       that would overlap the current tariff).
    b. Check no existing tariff starts on exactly validFrom date (unique constraint will catch this
       at DB level, but validate early for a clean error message).
    c. Gap check: if validFrom > existingTariff.validFrom + 1 day → record as warning in response
       (per A-03 resolution: warn, do not block).

7.  TariffPeriodClosureService.closeCurrentTariff(existingTariff, newValidFrom):
    UPDATE metering.utility_tariffs SET valid_to = :newValidFrom - 1 day
    WHERE id = :existingTariffId

8.  New UtilityTariff aggregate created and saved:
    INSERT INTO metering.utility_tariffs (id, property_id, utility_type, price_per_unit, ...)

9.  Two domain events raised:
    a. UtilityTariffSuperseded { supersededTariffId, propertyId, validTo }
    b. UtilityTariffCreated { tariffId, propertyId, pricePerUnit, validFrom }

10. ApplicationEventPublisher publishes both domain events.

11. MeteringOutboxListener handles UtilityTariffSuperseded:
    Writes OutboxEntry: event_type = "metering.tariff.superseded"
    MeteringOutboxListener handles UtilityTariffCreated:
    Writes OutboxEntry: event_type = "metering.tariff.created"
    Both entries written in same transaction. created_at values are identical (same instant).

12. GIST exclusion constraint excl_utility_tariffs_no_overlap on metering.utility_tariffs
    enforces non-overlap at the DB level as a final safety net.
    If constraint violation: transaction rolls back with 409 Conflict to client.

13. Transaction commits. Two outbox entries exist.

--- (async) ---

14. OutboxWorker processes "metering.tariff.superseded":
    AuditEventConsumer.onTariffSuperseded: writes audit log entry.

15. OutboxWorker processes "metering.tariff.created":
    ProfitabilityEventConsumer.onTariffCreated:
    a. Idempotency check on (tariffId, 'profitability').
    b. Invalidate ALL profitability snapshots for propertyId with period_end >= newTariff.validFrom.
       These snapshots used the old tariff rate and are now stale.
    AuditEventConsumer.onTariffCreated: writes audit log entry.

NOTE on ordering: the two events are guaranteed to have created_at timestamps within the same
transaction. The OutboxWorker processes them in created_at ASC order. Because both were committed
atomically, the SUPERSEDED event always appears before the CREATED event in the queue.
Consumers handle each independently; neither depends on the other being processed first.
```

---

### 3.4 Contract Created Flow

**Trigger:** `POST /api/v1/properties/{propertyId}/contracts`

```
1.  CLIENT sends POST /api/v1/properties/{propertyId}/contracts
    Body: { "tenantIds": ["tt1tt1tt-...", "tt2tt2tt-..."],
            "primaryTenantId": "tt1tt1tt-...",
            "monthlyIncomeAmount": "2500.00",
            "currencyCode": "PLN",
            "startDate": "2026-03-01",
            "endDate": "2027-02-28" }

2.  ContractController validates request. Extracts userId.

3.  ContractService.createContract(propertyId, userId, request).
    @Transactional begins.

4.  PropertyAuthorizationService.verifyOwnership(propertyId, userId).

5.  For each tenantId in request.tenantIds:
    OccupancyQueryService.verifyTenantOwnedBy(tenantId, userId)
    — cross-module synchronous read call (allowed for read-only operations).
    If any tenant not found or not owned by userId: throw 422.

6.  Validation:
    a. startDate <= endDate if endDate provided (BR-023, BR-024).
    b. monthlyIncomeAmount >= 0 (BR-025).
    c. At least one tenantId provided (BR-026).
    d. Open questions A-06 resolution: multiple active contracts allowed; no overlap check.

7.  Contract aggregate created. ContractTenant associations created.
    INSERT INTO contract.contracts (id, property_id, owner_user_id, monthly_income_amount, ...)
    INSERT INTO contract.contract_tenants (contract_id, tenant_id, is_primary) for each tenant.

8.  ContractCreated domain event raised.

9.  ContractOutboxListener.onContractCreated(event):
    @TransactionalEventListener(phase = BEFORE_COMMIT)
    Writes OutboxEntry: event_type = "contract.created" — see Section 2.4.

10. Transaction commits.

--- (async) ---

11. OutboxWorker processes "contract.created":
    ProfitabilityEventConsumer.onContractCreated:
    a. Idempotency check on (contractId, 'profitability').
    b. Invalidate profitability snapshots for propertyId overlapping with contract date range.
    AuditEventConsumer.onContractCreated:
    a. Idempotency check on (contractId, 'audit').
    b. INSERT INTO shared.audit_log with full contract creation payload.
```

---

### 3.5 Contract Terminated Flow

**Trigger:** `POST /api/v1/properties/{propertyId}/contracts/{contractId}/terminate`

```
1.  CLIENT sends POST /api/v1/.../contracts/{contractId}/terminate
    Body: { "terminationDate": "2026-09-30" }

2.  ContractService.terminateContract(contractId, userId, terminationDate).
    @Transactional begins.

3.  PropertyAuthorizationService.verifyOwnership for contract's propertyId.

4.  Load Contract. Validate:
    a. Contract status = ACTIVE.
    b. terminationDate >= contract.startDate (BR-024).
    c. If contract already has endDate: terminationDate <= endDate.

5.  contract.terminate(terminationDate):
    UPDATE contract.contracts SET status = 'CLOSED', end_date = :terminationDate

6.  ContractTerminated domain event raised.

7.  ContractOutboxListener.onContractTerminated(event):
    Writes OutboxEntry: event_type = "contract.terminated" — see Section 2.5.

8.  Transaction commits.

--- (async) ---

9.  ProfitabilityEventConsumer.onContractTerminated:
    Invalidate snapshots for propertyId with period_end >= terminationDate.
    (Income for periods after terminationDate = 0; previously computed values are wrong.)

10. AuditEventConsumer.onContractTerminated:
    Writes audit log with before/after contract state.
```

---

### 3.6 Profitability Recalculation Triggered

This flow describes the V2 background recalculation. In V1, profitability is calculated on-demand when `GET /api/v1/properties/{propertyId}/profitability` is called. The outbox-driven invalidation in V1 marks snapshots stale; the snapshot table exists but is not actively refreshed by a background job until V2. The design below is written for V2 readiness.

```
TRIGGER: ProfitabilityEventConsumer receives any of:
  - metering.meter-reading.recorded
  - metering.meter.replaced
  - metering.tariff.created
  - fixed-cost.period.started
  - fixed-cost.period.closed
  - contract.created
  - contract.terminated

1.  ProfitabilityEventConsumer.handle(entry):
    Marks snapshot(s) as stale (invalidated_at = NOW()) for affected propertyId.
    Publishes internal "ProfitabilityRecalculationNeeded" trigger (not an outbox event —
    this is an in-process signal; in V2 it becomes a separate queue message).

2.  ProfitabilityRecalcWorker receives trigger for propertyId.
    @SchedulerLock(name = "profitability-recalc-" + propertyId,
                   lockAtMostFor = "PT2M", lockAtLeastFor = "PT5S")
    The ShedLock key is dynamic per propertyId. This allows concurrent recalculations for
    different properties while serializing recalculations for the same property.

3.  Check if snapshot is stale:
    SELECT id, invalidated_at FROM profitability.profitability_snapshots
    WHERE property_id = :propertyId AND invalidated_at IS NOT NULL

4.  If no stale snapshots: skip (already up-to-date).

5.  Begin recalculation:
    a. ContractIncomeService.calculateIncome(propertyId, periodStart, periodEnd):
       Queries contract.contracts and computes pro-rated income per BR-027.
       daily_rate = monthly_amount / actual_days_in_month
       active_days = overlap of [contract.startDate, contract.endDate] and [periodStart, periodEnd]
       income = sum(daily_rate * active_days) across all active contracts

    b. UtilityCostCalculationService.calculateCost(propertyId, periodStart, periodEnd):
       For each MeterChain on the property:
         - Fetches all meter readings in period (with boundary readings adjacent to period).
         - Fetches all MeterReplacements in period.
         - Splits consumption at replacement boundaries (BR-010).
         - Fetches all UtilityTariffs applicable in period.
         - Splits consumption at tariff boundaries (BR-014).
         - Applies linear interpolation within each tariff sub-period.
         - Accumulates cost = sum(consumption_in_subperiod * tariff.pricePerUnit)

    c. FixedCostService.calculateFixedCosts(propertyId, periodStart, periodEnd):
       For each FixedCostItem on the property:
         - Fetches all FixedCostPeriods overlapping [periodStart, periodEnd].
         - Pro-rates: cost = (active_days_in_period / days_in_month) * amountPerMonth
         - Accumulates across all periods and items.

6.  Compute net profit:
    netProfit = totalIncome - totalUtilityCost - totalFixedCost

7.  Upsert snapshot (INSERT ... ON CONFLICT DO UPDATE):
    INSERT INTO profitability.profitability_snapshots
      (id, property_id, period_start, period_end, total_income, total_utility_cost,
       total_fixed_cost, net_profit, currency_code, computed_at, invalidated_at, snapshot_version)
    VALUES (:newId, :propertyId, :periodStart, :periodEnd, :income, :utilityCost, :fixedCost,
            :netProfit, :currencyCode, NOW(), NULL, :version + 1)
    ON CONFLICT (property_id, period_start, period_end) DO UPDATE SET
      total_income       = EXCLUDED.total_income,
      total_utility_cost = EXCLUDED.total_utility_cost,
      total_fixed_cost   = EXCLUDED.total_fixed_cost,
      net_profit         = EXCLUDED.net_profit,
      computed_at        = EXCLUDED.computed_at,
      invalidated_at     = NULL,
      snapshot_version   = profitability_snapshots.snapshot_version + 1

8.  ShedLock released.

9.  log.info("Profitability recalculated", propertyId, periodStart, periodEnd,
             durationMs, snapshotVersion) — structured log.
    Micrometer timer: profitability.recalc.duration.record(durationMs)
```

---

## 4. Transactional Outbox Implementation

### 4.1 OutboxEntry JPA Entity

```java
package com.pms.shared.outbox;

import com.vladmihalcea.hibernate.type.json.JsonBinaryType;
import jakarta.persistence.*;
import org.hibernate.annotations.Type;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

@Entity
@Table(
    name = "outbox_events",
    schema = "shared",
    indexes = {
        @Index(name = "ix_outbox_events_pending",
               columnList = "created_at",
               unique = false)
        // Partial index WHERE status = 'PENDING' is defined in Flyway migration only.
    }
)
public class OutboxEntry {

    @Id
    @Column(nullable = false, updatable = false)
    private UUID id;

    @Column(name = "event_type", nullable = false, length = 255)
    private String eventType;

    @Column(name = "event_version", nullable = false)
    private int eventVersion;

    @Column(name = "aggregate_type", nullable = false, length = 100)
    private String aggregateType;

    @Column(name = "aggregate_id", nullable = false)
    private UUID aggregateId;

    @Type(JsonBinaryType.class)
    @Column(name = "payload", nullable = false, columnDefinition = "jsonb")
    private Map<String, Object> payload;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private OutboxStatus status;

    @Column(name = "retry_count", nullable = false)
    private int retryCount;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @Column(name = "processed_at")
    private Instant processedAt;

    @Column(name = "failed_at")
    private Instant failedAt;

    @Column(name = "next_retry_at")
    private Instant nextRetryAt;

    @Column(name = "last_error", columnDefinition = "TEXT")
    private String lastError;

    protected OutboxEntry() {}

    public static OutboxEntry create(
            String eventType,
            int eventVersion,
            String aggregateType,
            UUID aggregateId,
            Map<String, Object> payload) {
        var entry = new OutboxEntry();
        entry.id = UUID.randomUUID();
        entry.eventType = eventType;
        entry.eventVersion = eventVersion;
        entry.aggregateType = aggregateType;
        entry.aggregateId = aggregateId;
        entry.payload = payload;
        entry.status = OutboxStatus.PENDING;
        entry.retryCount = 0;
        entry.createdAt = Instant.now();
        return entry;
    }

    /** Call when processing succeeds. */
    public void markSent() {
        this.status = OutboxStatus.SENT;
        this.processedAt = Instant.now();
        this.nextRetryAt = null;
    }

    /** Call when processing fails and retries remain. */
    public void scheduleNextRetry(String errorMessage) {
        this.retryCount++;
        this.lastError = errorMessage;
        if (this.retryCount >= 5) {
            this.status = OutboxStatus.FAILED;
            this.failedAt = Instant.now();
            this.nextRetryAt = null;
        } else {
            this.status = OutboxStatus.PENDING;
            // Exponential backoff: 2^retryCount seconds (1s, 2s, 4s, 8s, 16s)
            long backoffSeconds = (long) Math.pow(2, this.retryCount);
            this.nextRetryAt = Instant.now().plusSeconds(backoffSeconds);
        }
    }

    // Getters (no setters outside of this class — controlled mutation only)
    public UUID getId()            { return id; }
    public String getEventType()   { return eventType; }
    public int getEventVersion()   { return eventVersion; }
    public String getAggregateType() { return aggregateType; }
    public UUID getAggregateId()   { return aggregateId; }
    public Map<String, Object> getPayload() { return payload; }
    public OutboxStatus getStatus() { return status; }
    public int getRetryCount()     { return retryCount; }
    public Instant getCreatedAt()  { return createdAt; }
    public Instant getProcessedAt() { return processedAt; }
    public Instant getFailedAt()   { return failedAt; }
    public Instant getNextRetryAt() { return nextRetryAt; }
    public String getLastError()   { return lastError; }
}
```

```java
package com.pms.shared.outbox;

public enum OutboxStatus {
    PENDING,     // Waiting to be dispatched
    PROCESSING,  // Currently being dispatched by the OutboxWorker
    SENT,        // Successfully dispatched (never deleted — kept for audit/replay)
    FAILED       // Exhausted retries — awaiting admin intervention
}
```

### 4.2 OutboxEntry Spring Data Repository

```java
package com.pms.shared.outbox;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public interface OutboxEntryRepository extends JpaRepository<OutboxEntry, UUID> {

    /**
     * Fetches up to 100 events ready for dispatch, oldest first.
     * FOR UPDATE SKIP LOCKED ensures multiple worker instances (V2) do not double-process.
     * In V1 ShedLock already prevents concurrent workers, but SKIP LOCKED adds safety.
     */
    @Query(value = """
        SELECT * FROM shared.outbox_events
        WHERE status IN ('PENDING')
          AND (next_retry_at IS NULL OR next_retry_at <= :now)
        ORDER BY created_at ASC
        LIMIT 100
        FOR UPDATE SKIP LOCKED
        """, nativeQuery = true)
    List<OutboxEntry> findDispatchable(@Param("now") Instant now);

    @Query(value = """
        SELECT COUNT(*) FROM shared.outbox_events WHERE status = 'PENDING'
        """, nativeQuery = true)
    long countPending();

    @Query(value = """
        SELECT COUNT(*) FROM shared.outbox_events WHERE status = 'FAILED'
        """, nativeQuery = true)
    long countFailed();

    @Query(value = """
        SELECT * FROM shared.outbox_events WHERE status = 'FAILED'
        ORDER BY failed_at DESC
        LIMIT 50
        """, nativeQuery = true)
    List<OutboxEntry> findFailed();
}
```

### 4.3 OutboxWorker Scheduler

```java
package com.pms.shared.outbox;

import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import net.javacrumbs.shedlock.spring.annotation.SchedulerLock;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;

@Component
public class OutboxWorker {

    private static final Logger log = LoggerFactory.getLogger(OutboxWorker.class);
    private static final int DEAD_LETTER_ALERT_THRESHOLD = 10;

    private final OutboxEntryRepository repository;
    private final OutboxDispatcher dispatcher;
    private final MeterRegistry meterRegistry;

    public OutboxWorker(OutboxEntryRepository repository,
                        OutboxDispatcher dispatcher,
                        MeterRegistry meterRegistry) {
        this.repository = repository;
        this.dispatcher = dispatcher;
        this.meterRegistry = meterRegistry;
    }

    @Scheduled(fixedDelay = 1000)
    @SchedulerLock(name = "outbox-worker", lockAtMostFor = "PT30S", lockAtLeastFor = "PT1S")
    @Transactional
    public void processOutbox() {
        List<OutboxEntry> entries = repository.findDispatchable(Instant.now());

        if (entries.isEmpty()) {
            return;
        }

        log.debug("OutboxWorker processing {} entries", entries.size());

        for (OutboxEntry entry : entries) {
            Timer.Sample sample = Timer.start(meterRegistry);
            try {
                dispatcher.dispatch(entry);
                entry.markSent();
                meterRegistry.counter("outbox.events.sent",
                    "eventType", entry.getEventType()).increment();
                log.info("outbox.dispatched eventId={} eventType={} aggregateId={} retryCount={}",
                    entry.getId(), entry.getEventType(), entry.getAggregateId(), entry.getRetryCount());

            } catch (Exception ex) {
                entry.scheduleNextRetry(truncateError(ex.getMessage()));
                meterRegistry.counter("outbox.events.retry",
                    "eventType", entry.getEventType()).increment();
                log.warn("outbox.dispatch-failed eventId={} eventType={} retryCount={} error={}",
                    entry.getId(), entry.getEventType(), entry.getRetryCount(), ex.getMessage());

                if (entry.getStatus() == OutboxStatus.FAILED) {
                    meterRegistry.counter("outbox.events.failed",
                        "eventType", entry.getEventType()).increment();
                    log.error("outbox.dead-lettered eventId={} eventType={} aggregateId={}",
                        entry.getId(), entry.getEventType(), entry.getAggregateId());
                    checkDeadLetterThreshold();
                }
            } finally {
                sample.stop(meterRegistry.timer("outbox.processing.duration",
                    "eventType", entry.getEventType()));
                repository.save(entry);
            }
        }

        // Gauge for pending backlog — update after processing batch
        meterRegistry.gauge("outbox.events.pending", repository.countPending());
    }

    private void checkDeadLetterThreshold() {
        long failedCount = repository.countFailed();
        if (failedCount > DEAD_LETTER_ALERT_THRESHOLD) {
            log.warn("ALERT outbox.dead-letter-threshold-exceeded failedCount={}", failedCount);
            meterRegistry.gauge("outbox.events.failed.total", failedCount);
        }
    }

    private String truncateError(String message) {
        if (message == null) return "null";
        return message.length() > 1000 ? message.substring(0, 1000) + "...[truncated]" : message;
    }
}
```

### 4.4 OutboxDispatcher

```java
package com.pms.shared.outbox;

import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.stream.Collectors;

@Component
public class OutboxDispatcher {

    private final Map<String, OutboxEventHandler> handlersByEventType;

    public OutboxDispatcher(List<OutboxEventHandler> handlers) {
        this.handlersByEventType = handlers.stream()
            .flatMap(h -> h.supportedEventTypes().stream()
                .map(type -> Map.entry(type, h)))
            .collect(Collectors.toMap(Map.Entry::getKey, Map.Entry::getValue));
    }

    public void dispatch(OutboxEntry entry) {
        String key = entry.getEventType();
        OutboxEventHandler handler = handlersByEventType.get(key);
        if (handler == null) {
            throw new IllegalStateException(
                "No handler registered for event type: " + key);
        }
        handler.handle(entry);
    }
}
```

```java
package com.pms.shared.outbox;

import java.util.List;

public interface OutboxEventHandler {
    List<String> supportedEventTypes();
    void handle(OutboxEntry entry);
}
```

### 4.5 MeteringOutboxListener

```java
package com.pms.metering.infrastructure.event;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.pms.metering.domain.event.*;
import com.pms.shared.outbox.OutboxEntry;
import com.pms.shared.outbox.OutboxEntryRepository;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

import java.util.Map;

/**
 * Listens to domain events raised by MeteringModule aggregates.
 * Writes OutboxEntry within BEFORE_COMMIT phase — the same transaction that
 * produced the domain state change. Atomicity guaranteed by ACID.
 *
 * BEFORE_COMMIT (not AFTER_COMMIT): if the transaction rolls back after
 * AFTER_COMMIT listeners run, we could write an outbox entry for a state
 * change that never persisted. BEFORE_COMMIT prevents this.
 */
@Component
public class MeteringOutboxListener {

    private final OutboxEntryRepository outboxRepository;
    private final ObjectMapper objectMapper;

    public MeteringOutboxListener(OutboxEntryRepository outboxRepository,
                                   ObjectMapper objectMapper) {
        this.outboxRepository = outboxRepository;
        this.objectMapper = objectMapper;
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onMeterReadingRecorded(MeterReadingRecorded event) {
        outboxRepository.save(OutboxEntry.create(
            "metering.meter-reading.recorded",
            1,
            "MeterChain",
            event.meterChainId(),
            buildMeterReadingPayload(event)
        ));
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onMeterReplaced(MeterReplaced event) {
        outboxRepository.save(OutboxEntry.create(
            "metering.meter.replaced",
            1,
            "MeterChain",
            event.meterChainId(),
            buildMeterReplacedPayload(event)
        ));
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onUtilityTariffSuperseded(UtilityTariffSuperseded event) {
        outboxRepository.save(OutboxEntry.create(
            "metering.tariff.superseded",
            1,
            "UtilityTariff",
            event.supersededTariffId(),
            buildTariffSupersededPayload(event)
        ));
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onUtilityTariffCreated(UtilityTariffCreated event) {
        outboxRepository.save(OutboxEntry.create(
            "metering.tariff.created",
            1,
            "UtilityTariff",
            event.tariffId(),
            buildTariffCreatedPayload(event)
        ));
    }

    // Private payload builders — keep logic out of the event listener methods
    @SuppressWarnings("unchecked")
    private Map<String, Object> buildMeterReadingPayload(MeterReadingRecorded event) {
        return objectMapper.convertValue(event, Map.class);
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> buildMeterReplacedPayload(MeterReplaced event) {
        return objectMapper.convertValue(event, Map.class);
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> buildTariffSupersededPayload(UtilityTariffSuperseded event) {
        return objectMapper.convertValue(event, Map.class);
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> buildTariffCreatedPayload(UtilityTariffCreated event) {
        return objectMapper.convertValue(event, Map.class);
    }
}
```

### 4.6 ContractOutboxListener

```java
package com.pms.contract.infrastructure.event;

import com.pms.contract.domain.event.*;
import com.pms.shared.outbox.OutboxEntry;
import com.pms.shared.outbox.OutboxEntryRepository;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

@Component
public class ContractOutboxListener {

    private final OutboxEntryRepository outboxRepository;

    public ContractOutboxListener(OutboxEntryRepository outboxRepository) {
        this.outboxRepository = outboxRepository;
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onContractCreated(ContractCreated event) {
        outboxRepository.save(OutboxEntry.create(
            "contract.created", 1, "Contract",
            event.contractId(), buildPayload(event)));
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onContractTerminated(ContractTerminated event) {
        outboxRepository.save(OutboxEntry.create(
            "contract.terminated", 1, "Contract",
            event.contractId(), buildPayload(event)));
    }

    private java.util.Map<String, Object> buildPayload(Object event) {
        throw new UnsupportedOperationException("Implement with ObjectMapper.convertValue()");
    }
}
```

### 4.7 FixedCostOutboxListener

```java
package com.pms.fixedcost.infrastructure.event;

import com.pms.fixedcost.domain.event.*;
import com.pms.shared.outbox.OutboxEntry;
import com.pms.shared.outbox.OutboxEntryRepository;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

@Component
public class FixedCostOutboxListener {

    private final OutboxEntryRepository outboxRepository;

    public FixedCostOutboxListener(OutboxEntryRepository outboxRepository) {
        this.outboxRepository = outboxRepository;
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onFixedCostPeriodStarted(FixedCostPeriodStarted event) {
        outboxRepository.save(OutboxEntry.create(
            "fixed-cost.period.started", 1, "FixedCostItem",
            event.itemId(), buildPayload(event)));
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onFixedCostPeriodClosed(FixedCostPeriodClosed event) {
        outboxRepository.save(OutboxEntry.create(
            "fixed-cost.period.closed", 1, "FixedCostItem",
            event.itemId(), buildPayload(event)));
    }

    private java.util.Map<String, Object> buildPayload(Object event) {
        throw new UnsupportedOperationException("Implement with ObjectMapper.convertValue()");
    }
}
```

### 4.8 IdentityOutboxListener

```java
package com.pms.identity.infrastructure.event;

import com.pms.identity.domain.event.*;
import com.pms.shared.outbox.OutboxEntry;
import com.pms.shared.outbox.OutboxEntryRepository;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

@Component
public class IdentityOutboxListener {

    private final OutboxEntryRepository outboxRepository;

    public IdentityOutboxListener(OutboxEntryRepository outboxRepository) {
        this.outboxRepository = outboxRepository;
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onUserRegistered(UserRegistered event) {
        outboxRepository.save(OutboxEntry.create(
            "identity.user.registered", 1, "UserAccount",
            event.userId(), buildPayload(event)));
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onPasswordResetRequested(PasswordResetRequested event) {
        // NOTE: rawToken is included in the payload for the NotificationModule to embed in email.
        // This is intentional — the outbox_events row in the DB already contains hashed tokens;
        // the raw token only travels through the trusted internal notification path.
        outboxRepository.save(OutboxEntry.create(
            "identity.password-reset.requested", 1, "UserAccount",
            event.userId(), buildPayload(event)));
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onPasswordChanged(PasswordChanged event) {
        outboxRepository.save(OutboxEntry.create(
            "identity.password.changed", 1, "UserAccount",
            event.userId(), buildPayload(event)));
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onTokenTheftDetected(TokenTheftDetected event) {
        outboxRepository.save(OutboxEntry.create(
            "identity.token-theft.detected", 1, "UserAccount",
            event.userId(), buildPayload(event)));
    }

    private java.util.Map<String, Object> buildPayload(Object event) {
        throw new UnsupportedOperationException("Implement with ObjectMapper.convertValue()");
    }
}
```

### 4.9 PropertyOutboxListener

```java
package com.pms.property.infrastructure.event;

import com.pms.property.domain.event.*;
import com.pms.shared.outbox.OutboxEntry;
import com.pms.shared.outbox.OutboxEntryRepository;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

@Component
public class PropertyOutboxListener {

    private final OutboxEntryRepository outboxRepository;

    public PropertyOutboxListener(OutboxEntryRepository outboxRepository) {
        this.outboxRepository = outboxRepository;
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onPropertyCreated(PropertyCreated event) {
        outboxRepository.save(OutboxEntry.create(
            "property.created", 1, "Property",
            event.propertyId(), buildPayload(event)));
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onPropertySoftDeleted(PropertySoftDeleted event) {
        // This triggers the PropertyDeletion saga (Section 7.4).
        outboxRepository.save(OutboxEntry.create(
            "property.deleted", 1, "Property",
            event.propertyId(), buildPayload(event)));
    }

    private java.util.Map<String, Object> buildPayload(Object event) {
        throw new UnsupportedOperationException("Implement with ObjectMapper.convertValue()");
    }
}
```

### 4.10 Retry Schedule

| retry_count after failure | next_retry_at delay | Status |
|---|---|---|
| 0 → 1 | +1 second | PENDING |
| 1 → 2 | +2 seconds | PENDING |
| 2 → 3 | +4 seconds | PENDING |
| 3 → 4 | +8 seconds | PENDING |
| 4 → 5 | +16 seconds | PENDING |
| 5 (max) | no more retries | FAILED (dead-letter) |

Total elapsed time before dead-letter: 1 + 2 + 4 + 8 + 16 = 31 seconds from first failure.

### 4.11 Dead-Letter Handling

```java
package com.pms.shared.outbox;

import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/admin/outbox")
@PreAuthorize("hasRole('ADMIN')")
public class OutboxAdminController {

    private final OutboxEntryRepository repository;

    public OutboxAdminController(OutboxEntryRepository repository) {
        this.repository = repository;
    }

    /** List all dead-lettered events. ADMIN only. */
    @GetMapping("/failed")
    public ResponseEntity<List<OutboxEntry>> listFailed() {
        return ResponseEntity.ok(repository.findFailed());
    }

    /**
     * Replay a dead-lettered event.
     * Resets status to PENDING and retry_count to 0.
     * OutboxWorker will pick it up on the next poll.
     */
    @PostMapping("/{eventId}/replay")
    public ResponseEntity<Void> replay(@PathVariable UUID eventId) {
        OutboxEntry entry = repository.findById(eventId)
            .orElseThrow(() -> new ResourceNotFoundException("OutboxEntry", eventId));
        if (entry.getStatus() != OutboxStatus.FAILED) {
            return ResponseEntity.badRequest().build();
        }
        // Reset for retry
        entry.resetForReplay();
        repository.save(entry);
        return ResponseEntity.noContent().build();
    }
}
```

Add `resetForReplay()` to `OutboxEntry`:

```java
/** Admin-initiated replay. Resets to initial PENDING state. */
public void resetForReplay() {
    this.status = OutboxStatus.PENDING;
    this.retryCount = 0;
    this.failedAt = null;
    this.nextRetryAt = null;
    this.lastError = null;
}
```

### 4.12 Additional SQL for Outbox Table

The `next_retry_at` column and `event_version` column must be added to the schema defined in Phase 4. Flyway migration:

```sql
-- V8_1__outbox_add_retry_columns.sql
ALTER TABLE shared.outbox_events
    ADD COLUMN IF NOT EXISTS next_retry_at  TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS event_version  INT         NOT NULL DEFAULT 1;

-- Index for retry dispatch: fetches PENDING events whose next_retry_at has passed
CREATE INDEX ix_outbox_events_retry
    ON shared.outbox_events (next_retry_at ASC)
    WHERE status = 'PENDING' AND next_retry_at IS NOT NULL;

-- Idempotency table for consumers
CREATE TABLE IF NOT EXISTS shared.processed_events (
    event_id      UUID         NOT NULL,
    event_type    VARCHAR(100) NOT NULL,
    consumer      VARCHAR(100) NOT NULL,
    processed_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT pk_processed_events PRIMARY KEY (event_id, consumer)
);

-- Lookup: has this consumer already processed this event?
CREATE INDEX ix_processed_events_lookup
    ON shared.processed_events (event_id, consumer);
```

---

## 5. Idempotency Strategy

### 5.1 Why idempotency is non-negotiable

The OutboxWorker delivers events at-least-once. If the JVM crashes between `entry.markSent()` and the `repository.save(entry)` call, the entry remains PENDING and will be re-dispatched on restart. The consumer therefore receives the same event more than once. Without idempotency, a `metering.meter-reading.recorded` event delivered twice would invalidate the profitability snapshot twice — which is harmless — but in a more complex consumer it could double-count income or duplicate an audit log record. The `processed_events` table is the universal defence.

### 5.2 processed_events table

```sql
CREATE TABLE shared.processed_events (
    event_id      UUID         NOT NULL,
    event_type    VARCHAR(100) NOT NULL,
    consumer      VARCHAR(100) NOT NULL,
    processed_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT pk_processed_events PRIMARY KEY (event_id, consumer)
);
```

The primary key is composite `(event_id, consumer)`. This is intentional: the same `contract.created` event must be processed independently by `profitability` and by `audit`. Using only `event_id` as the key would prevent the second consumer from processing an event already handled by the first.

### 5.3 Idempotent consumer pattern

```java
package com.pms.profitability.infrastructure.event;

import com.pms.shared.outbox.OutboxEntry;
import com.pms.shared.outbox.OutboxEventHandler;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

@Component
public class ProfitabilityEventConsumer implements OutboxEventHandler {

    private static final Logger log = LoggerFactory.getLogger(ProfitabilityEventConsumer.class);
    private static final String CONSUMER_NAME = "profitability";

    private final ProcessedEventRepository processedEventRepository;
    private final ProfitabilitySnapshotRepository snapshotRepository;

    public ProfitabilityEventConsumer(ProcessedEventRepository processedEventRepository,
                                       ProfitabilitySnapshotRepository snapshotRepository) {
        this.processedEventRepository = processedEventRepository;
        this.snapshotRepository = snapshotRepository;
    }

    @Override
    public List<String> supportedEventTypes() {
        return List.of(
            "metering.meter-reading.recorded",
            "metering.meter.replaced",
            "metering.tariff.created",
            "fixed-cost.period.started",
            "fixed-cost.period.closed",
            "contract.created",
            "contract.terminated"
        );
    }

    @Override
    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void handle(OutboxEntry entry) {
        // Step 1: Attempt to record this event as processed by this consumer.
        // ON CONFLICT DO NOTHING means: if row exists, 0 rows inserted → already processed.
        int inserted = processedEventRepository.insertIfAbsent(
            entry.getId(), entry.getEventType(), CONSUMER_NAME);

        if (inserted == 0) {
            log.info("idempotency.skip eventId={} eventType={} consumer={}",
                entry.getId(), entry.getEventType(), CONSUMER_NAME);
            return; // Already processed — no-op.
        }

        // Step 2: Route to the specific handler for this event type.
        switch (entry.getEventType()) {
            case "metering.meter-reading.recorded" -> handleMeterReadingRecorded(entry);
            case "metering.meter.replaced"         -> handleMeterReplaced(entry);
            case "metering.tariff.created"         -> handleTariffCreated(entry);
            case "fixed-cost.period.started"       -> handleFixedCostPeriodStarted(entry);
            case "fixed-cost.period.closed"        -> handleFixedCostPeriodClosed(entry);
            case "contract.created"                -> handleContractCreated(entry);
            case "contract.terminated"             -> handleContractTerminated(entry);
            default -> throw new IllegalStateException("Unhandled event type: " + entry.getEventType());
        }
    }

    private void handleMeterReadingRecorded(OutboxEntry entry) {
        String propertyId = (String) entry.getPayload().get("propertyId");
        invalidateSnapshots(java.util.UUID.fromString(propertyId));
    }

    private void handleMeterReplaced(OutboxEntry entry) {
        String propertyId = (String) entry.getPayload().get("propertyId");
        invalidateSnapshots(java.util.UUID.fromString(propertyId));
    }

    private void handleTariffCreated(OutboxEntry entry) {
        String propertyId = (String) entry.getPayload().get("propertyId");
        // A new tariff affects all snapshots from validFrom onwards.
        // Invalidate all snapshots for this property — full recalculation on next read.
        invalidateSnapshots(java.util.UUID.fromString(propertyId));
    }

    private void handleFixedCostPeriodStarted(OutboxEntry entry) {
        String propertyId = (String) entry.getPayload().get("propertyId");
        invalidateSnapshots(java.util.UUID.fromString(propertyId));
    }

    private void handleFixedCostPeriodClosed(OutboxEntry entry) {
        String propertyId = (String) entry.getPayload().get("propertyId");
        invalidateSnapshots(java.util.UUID.fromString(propertyId));
    }

    private void handleContractCreated(OutboxEntry entry) {
        String propertyId = (String) entry.getPayload().get("propertyId");
        invalidateSnapshots(java.util.UUID.fromString(propertyId));
    }

    private void handleContractTerminated(OutboxEntry entry) {
        String propertyId = (String) entry.getPayload().get("propertyId");
        invalidateSnapshots(java.util.UUID.fromString(propertyId));
    }

    private void invalidateSnapshots(java.util.UUID propertyId) {
        snapshotRepository.invalidateAllForProperty(propertyId);
        log.info("profitability.snapshots-invalidated propertyId={}", propertyId);
    }
}
```

```java
package com.pms.shared.outbox;

import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.Repository;
import org.springframework.data.repository.query.Param;

import java.util.UUID;

public interface ProcessedEventRepository extends Repository<ProcessedEvent, Void> {

    /**
     * Attempts to record that consumer has processed event_id.
     * Returns 1 if the row was inserted (first time), 0 if it already existed (duplicate).
     * ON CONFLICT (event_id, consumer) DO NOTHING is the idempotency mechanism.
     */
    @Modifying
    @Query(value = """
        INSERT INTO shared.processed_events (event_id, event_type, consumer, processed_at)
        VALUES (:eventId, :eventType, :consumer, NOW())
        ON CONFLICT (event_id, consumer) DO NOTHING
        """, nativeQuery = true)
    int insertIfAbsent(@Param("eventId") UUID eventId,
                       @Param("eventType") String eventType,
                       @Param("consumer") String consumer);
}
```

### 5.4 REQUIRES_NEW propagation in consumer

The consumer's `handle()` method runs in `Propagation.REQUIRES_NEW`. This is deliberate. The `OutboxWorker` runs in its own `@Transactional` transaction (to batch-update entry statuses). If a consumer's transaction were nested inside the worker's transaction, a consumer rollback would roll back the entire worker transaction including all previously-marked-SENT entries. With `REQUIRES_NEW`, each consumer's transaction is independent. A consumer failure rolls back only the consumer's work; the worker transaction continues to the next entry.

### 5.5 At-least-once delivery — why exactly-once is not achievable

Exactly-once delivery would require the consumer's commit and the outbox entry status update to be atomic — a distributed transaction (XA/2PC) spanning two separate operations. The cost of 2PC in latency and operational complexity exceeds the benefit for this domain. The correct design is: at-least-once delivery + idempotent consumers = effectively-once semantics from the consumer's perspective.

**Crash scenario analysis:**

| Crash moment | Effect | Recovery |
|---|---|---|
| Between `entry.markSent()` call and `repository.save()` commit | Entry remains PENDING. Dispatched again on restart. | Consumer's `ON CONFLICT DO NOTHING` skips re-processing. No side effect. |
| Consumer commits but OutboxWorker update not yet committed | Entry remains PENDING. Consumer processes it again. | `processed_events` row already exists. Consumer skips. No side effect. |
| OutboxWorker crashes mid-batch after marking 3 of 10 entries PROCESSING | On restart, PROCESSING entries are picked up as PENDING (worker resets PROCESSING → PENDING on startup) | Consumer idempotency handles the repeat dispatch. |

The PROCESSING state is used only within a single run of `processOutbox()`. On application restart, a Flyway migration or startup hook resets all PROCESSING entries back to PENDING:

```sql
-- Run on application startup (via @EventListener(ApplicationReadyEvent.class))
UPDATE shared.outbox_events SET status = 'PENDING'
WHERE status = 'PROCESSING';
```


---

## 6. Event Versioning Strategy

### 6.1 Versioning principles

Every outbox entry carries `event_version` (integer) in both the `shared.outbox_events.event_version` column and within the `payload.eventVersion` field. Consumers check both. The version in the column allows the OutboxWorker to route to a version-aware dispatcher before even deserializing the payload.

**Non-breaking changes (no version bump required):**
- Adding a new nullable field to the payload
- Adding a new optional nested object
- Changing the order of fields (JSON is unordered)

Consumers must always be annotated with `@JsonIgnoreProperties(ignoreUnknown = true)` on their deserialization DTOs. An unknown field in the payload is not an error.

**Breaking changes (version bump required):**
- Renaming an existing field
- Removing an existing field that consumers depend on
- Changing the type of an existing field (e.g., String → Object)
- Splitting one event into two events

### 6.2 Domain event Java records with versioning

```java
// Version 1 of MeterReadingRecorded domain event
package com.pms.metering.domain.event;

import com.pms.shared.DomainEvent;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.UUID;

public record MeterReadingRecorded(
    UUID readingId,
    UUID meterId,
    UUID meterChainId,
    UUID propertyId,
    UUID ownerUserId,
    BigDecimal readingValue,
    LocalDate readingDate,
    BigDecimal previousReadingValue,
    LocalDate previousReadingDate,
    BigDecimal consumedUnits,
    String utilityType,
    String unitOfMeasure,
    boolean hasPhoto,
    UUID photoFileId,         // null if hasPhoto = false
    UUID recordedByUserId,
    Instant occurredAt
) implements DomainEvent {}

// Version 2 — adds meterSerialNumber for consumer convenience (non-breaking would be fine,
// but we version it for documentation clarity)
// This example shows how a V2 record looks alongside V1.
//
// public record MeterReadingRecordedV2(
//     ... all V1 fields ...,
//     String meterSerialNumber   // new field
// ) implements DomainEvent {}
```

### 6.3 OutboxEntry version-aware payload builder

When publishing a new version, the outbox listener is updated to write `eventVersion = 2` and include the new fields. Old outbox entries with `eventVersion = 1` already in the table continue to be processed with the V1 handler.

```java
package com.pms.metering.infrastructure.event;

import com.pms.metering.domain.event.MeterReadingRecorded;
import com.pms.shared.outbox.OutboxEntry;
import com.pms.shared.outbox.OutboxEntryRepository;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

@Component
public class MeteringOutboxListenerV2 {

    private static final int CURRENT_VERSION = 2;

    private final OutboxEntryRepository outboxRepository;

    public MeteringOutboxListenerV2(OutboxEntryRepository outboxRepository) {
        this.outboxRepository = outboxRepository;
    }

    @TransactionalEventListener(phase = TransactionPhase.BEFORE_COMMIT)
    public void onMeterReadingRecorded(MeterReadingRecorded event) {
        Map<String, Object> payload = new LinkedHashMap<>();
        // V1 fields
        payload.put("eventVersion", CURRENT_VERSION);
        payload.put("readingId", event.readingId().toString());
        payload.put("meterId", event.meterId().toString());
        payload.put("meterChainId", event.meterChainId().toString());
        payload.put("propertyId", event.propertyId().toString());
        payload.put("ownerUserId", event.ownerUserId().toString());
        payload.put("readingDate", event.readingDate().toString());
        payload.put("readingValue", event.readingValue().toPlainString());
        payload.put("previousReadingDate", event.previousReadingDate() != null
            ? event.previousReadingDate().toString() : null);
        payload.put("previousReadingValue", event.previousReadingValue() != null
            ? event.previousReadingValue().toPlainString() : null);
        payload.put("consumedUnits", event.consumedUnits().toPlainString());
        payload.put("utilityType", event.utilityType());
        payload.put("unitOfMeasure", event.unitOfMeasure());
        payload.put("hasPhoto", event.hasPhoto());
        payload.put("photoFileId", event.photoFileId() != null
            ? event.photoFileId().toString() : null);
        payload.put("recordedByUserId", event.recordedByUserId().toString());
        payload.put("occurredAt", event.occurredAt().toString());
        // V2 addition — meter serial number denormalized for consumer convenience
        // payload.put("meterSerialNumber", event.meterSerialNumber());

        outboxRepository.save(OutboxEntry.create(
            "metering.meter-reading.recorded",
            CURRENT_VERSION,
            "MeterChain",
            event.meterChainId(),
            payload
        ));
    }
}
```

### 6.4 Multi-version consumer routing

```java
package com.pms.profitability.infrastructure.event;

import com.pms.shared.outbox.OutboxEntry;
import com.pms.shared.outbox.OutboxEventHandler;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Map;

@Component
public class MeterReadingEventHandler implements OutboxEventHandler {

    @Override
    public List<String> supportedEventTypes() {
        return List.of("metering.meter-reading.recorded");
    }

    @Override
    public void handle(OutboxEntry entry) {
        int version = entry.getEventVersion();
        switch (version) {
            case 1 -> handleV1(entry);
            case 2 -> handleV2(entry);
            default -> throw new IllegalArgumentException(
                "Unsupported version " + version + " for event " + entry.getEventType());
        }
    }

    private void handleV1(OutboxEntry entry) {
        Map<String, Object> payload = entry.getPayload();
        String propertyId = (String) payload.get("propertyId");
        // V1 processing: only propertyId available
        invalidateByPropertyId(propertyId);
    }

    private void handleV2(OutboxEntry entry) {
        Map<String, Object> payload = entry.getPayload();
        String propertyId = (String) payload.get("propertyId");
        // V2 processing: can also use meterSerialNumber if needed
        // String serial = (String) payload.get("meterSerialNumber");
        invalidateByPropertyId(propertyId);
    }

    private void invalidateByPropertyId(String propertyId) {
        // Snapshot invalidation logic
    }
}
```

### 6.5 Deprecation timeline

| Phase | Action |
|---|---|
| V2 released | V1 and V2 handlers both active. New outbox entries use `eventVersion = 2`. Existing PENDING V1 entries in outbox processed by V1 handler. |
| V2 + 1 month | All V1 entries in outbox have been processed (max retention is 31 seconds + processing window). V1 handler code remains deployed but inactive. |
| V2 + 6 months | V1 handler code removed. Any attempt to dispatch a V1 event logs ERROR and routes to dead-letter. Realistically impossible at this point since no new V1 events are written. |
| V2 + 2 years | Historical `outbox_events` rows with `event_version = 1` may be archived per data retention policy (NFR-009). Never deleted — only moved to cold storage. |

---

## 7. Consistency Guarantees

### 7.1 Within monolith — current V1

The transactional outbox provides the strongest consistency guarantee achievable without distributed transactions:

**Guarantee:** If a domain state change is committed to the database, the corresponding `OutboxEntry` row is also committed in the same ACID transaction. It is impossible for a state change to exist without an outbox entry, and impossible for an outbox entry to exist without the corresponding state change.

This is stronger than `ApplicationEventPublisher.publishEvent()` alone, which would fire events in-process but provides no durability — if the JVM crashes after the domain commit but before the in-process event handler executes, the event is lost.

**Sequence of guarantees:**

```
[Domain write] + [OutboxEntry write]  ← single ACID transaction
         ↓
    commit succeeds
         ↓
[OutboxWorker] reads entry (at-least-once)
         ↓
[Consumer] processes with idempotency guard
         ↓
[Consumer transaction] commits
```

At no point does a domain state change exist without an eventual consumer notification.

### 7.2 Cross-module read-only calls — acceptable synchronous coupling

Read-only cross-module calls do not violate module boundaries and do not require events. Examples:

- `ContractService` calls `OccupancyQueryService.verifyTenantOwnedBy()` before creating a contract — this is a pre-condition check, not a state-changing call.
- `ProfitabilityModule` calls `MeteringQueryService.getConsumptionForPeriod()` when generating a report — this is a query, not a command.

These are synchronous, in-process calls in V1. In V2, when modules are extracted, these become synchronous HTTP calls with circuit breakers (Resilience4j). The coupling is acceptable because: (a) it is read-only, (b) failure is visible immediately rather than silently deferred, and (c) profitability calculation correctness depends on reading current state, not replayed events.

**Rule:** Only state-changing cross-module operations go through the outbox. Read operations go through the owning module's public query service interface.

### 7.3 Ordering guarantees

**Within one aggregate:** Events are ordered by `created_at ASC` in the outbox. Since Hibernate flushes all domain events in the order they were raised within a single `save()` call, events from one aggregate are inserted into the outbox in causal order.

**Across aggregates:** No ordering guarantee across different aggregates or different modules. The `OutboxWorker` processes events in `created_at ASC` globally, but two events from different modules committed in the same millisecond have non-deterministic relative order.

**Consumer design rule:** Consumers must not assume events from different aggregates arrive in a specific order. The `ProfitabilityEventConsumer` handles this correctly — it simply invalidates the snapshot for a propertyId and triggers a full recalculation that reads from the database (source of truth), not from event payloads. The recalculation always reads the current DB state regardless of which event triggered it.

**Why ordering is not a problem for this domain:**

```
Scenario: MeterReadingRecorded and UtilityTariffCreated arrive out of order.

If tariff event processed first:
  → Snapshots invalidated.
  → On-demand recalculation uses the DB which has both: new tariff AND new reading.
  → Correct result.

If reading event processed first:
  → Snapshots invalidated.
  → On-demand recalculation uses the DB which has the new reading but not the new tariff.
  → Wait... but the tariff event hasn't committed yet? No — by the time the consumer processes
     the reading event, the tariff is already in the DB (events are published AFTER commit).
     The outbox entry exists because the tariff transaction committed.
  → Correct result.
```

The key insight: outbox entries are only written AFTER the domain transaction commits. By the time any consumer processes any event, all data referenced in that event is already durable in the database.

### 7.4 Saga pattern for PropertyDeletion (A-09 resolution)

Property deletion when active data exists is resolved using a choreography-based saga. There is no central orchestrator — each module emits clearance events independently, and the PropertyModule accumulates them.

**Saga state table:**

```sql
-- V9__create_saga_schema.sql
CREATE SCHEMA IF NOT EXISTS saga;

CREATE TABLE saga.property_deletion_sagas (
    id                  UUID         NOT NULL DEFAULT gen_random_uuid(),
    property_id         UUID         NOT NULL UNIQUE,
    initiated_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    status              VARCHAR(30)  NOT NULL DEFAULT 'PENDING',
    -- PENDING | AWAITING_CLEARANCE | COMPLETED | ABORTED
    metering_clearance  VARCHAR(10)  NULL,  -- GRANTED | DENIED
    occupancy_clearance VARCHAR(10)  NULL,  -- GRANTED | DENIED
    contract_clearance  VARCHAR(10)  NULL,  -- GRANTED | DENIED
    timeout_at          TIMESTAMPTZ  NOT NULL,
    -- Saga aborts if all clearances not received by timeout_at
    abort_reason        TEXT         NULL,
    completed_at        TIMESTAMPTZ  NULL,

    CONSTRAINT pk_property_deletion_sagas PRIMARY KEY (id),
    CONSTRAINT ck_saga_status CHECK (status IN ('PENDING','AWAITING_CLEARANCE','COMPLETED','ABORTED'))
);
```

**Saga choreography sequence:**

```
1.  USER calls DELETE /api/v1/properties/{propertyId}

2.  PropertyService.softDeleteProperty(propertyId, userId):
    @Transactional begins.
    a. Verify ownership.
    b. Set property.status = 'DELETION_PENDING' (new intermediate status).
    c. Insert saga.property_deletion_sagas row (status=AWAITING_CLEARANCE, timeout_at = NOW()+5s).
    d. Raise PropertyDeletionRequested domain event.
    e. PropertyOutboxListener writes OutboxEntry: "property.deletion-requested"
    f. Transaction commits.

3.  Return 202 Accepted to client with saga ID.
    (Deletion is asynchronous — client polls GET /api/v1/properties/{propertyId}/deletion-status)

4.  OutboxWorker dispatches "property.deletion-requested" to:
    - MeteringModule.onPropertyDeletionRequested()
    - OccupancyModule.onPropertyDeletionRequested()
    - ContractModule.onPropertyDeletionRequested()

5.  Each module independently checks for active data:
    MeteringModule: SELECT COUNT(*) FROM metering.meter_chains
                    WHERE property_id = ? AND deleted_at IS NULL → if 0: GRANTED else DENIED
    OccupancyModule: SELECT COUNT(*) FROM occupancy.tenant_occupancy_periods
                     WHERE property_id = ? AND end_date IS NULL → if 0: GRANTED else DENIED
    ContractModule: SELECT COUNT(*) FROM contract.contracts
                    WHERE property_id = ? AND status = 'ACTIVE' → if 0: GRANTED else DENIED

6.  Each module emits its clearance event via outbox:
    "metering.property-deletion-clearance" { propertyId, clearance: "GRANTED"|"DENIED", reason }
    "occupancy.property-deletion-clearance" { ... }
    "contract.property-deletion-clearance" { ... }

7.  PropertyModule.SagaCoordinator consumes all three clearance events:
    For each event: UPDATE saga.property_deletion_sagas
                    SET {module}_clearance = :clearance WHERE property_id = :propertyId

    After each update, check if saga is complete:
    IF all three clearances = GRANTED:
      → Complete deletion:
         UPDATE property.properties SET status='SOFT_DELETED', deleted_at=NOW()
         UPDATE saga.property_deletion_sagas SET status='COMPLETED', completed_at=NOW()
         Emit "property.deleted" outbox event.
    IF any clearance = DENIED:
      → Abort:
         UPDATE property.properties SET status='ACTIVE' (revert intermediate status)
         UPDATE saga.property_deletion_sagas SET status='ABORTED', abort_reason=:reason
         Return 409 on next client status poll.

8.  Timeout check — @Scheduled(fixedDelay = 1000):
    SELECT * FROM saga.property_deletion_sagas
    WHERE status = 'AWAITING_CLEARANCE' AND timeout_at < NOW()
    For each timed-out saga:
      → Abort (same path as DENIED clearance).
      → Log WARN: "property-deletion-saga-timeout propertyId=..."
```

### 7.5 Future microservices with RabbitMQ

When any module is extracted to a microservice, the `OutboxWorker` is modified to publish to RabbitMQ instead of calling in-process handlers. The event payload format does not change. The idempotency mechanism does not change. Only the transport layer changes.

**Exchange topology:**

| Exchange | Type | Source Module |
|---|---|---|
| `pms.metering.events` | topic | MeteringModule |
| `pms.contract.events` | topic | ContractModule |
| `pms.fixed-cost.events` | topic | FixedCostModule |
| `pms.identity.events` | topic | IdentityModule |
| `pms.property.events` | topic | PropertyModule |

**Consumer queues (bound to exchanges):**

| Queue | Exchange | Routing Key | Consumer |
|---|---|---|---|
| `profitability.metering-readings` | `pms.metering.events` | `meter-reading.recorded` | ProfitabilityService |
| `profitability.metering-replacements` | `pms.metering.events` | `meter.replaced` | ProfitabilityService |
| `profitability.tariff-changes` | `pms.metering.events` | `tariff.created` | ProfitabilityService |
| `profitability.contract-events` | `pms.contract.events` | `#` | ProfitabilityService |
| `profitability.fixed-cost-events` | `pms.fixed-cost.events` | `#` | ProfitabilityService |
| `audit.metering-events` | `pms.metering.events` | `#` | AuditService |
| `audit.contract-events` | `pms.contract.events` | `#` | AuditService |
| `audit.identity-events` | `pms.identity.events` | `#` | AuditService |
| `notification.identity-events` | `pms.identity.events` | `user.registered\|password-reset.*\|token-theft.*` | NotificationService |

**Dead-letter exchange:** `pms.dlx` with per-consumer DLQ: `dlq.profitability.metering-readings`, etc.

**Ordering in RabbitMQ:** RabbitMQ does not guarantee global message ordering across multiple queues or with multiple consumers. Within a single queue with a single consumer, messages are ordered by FIFO. This is acceptable for this domain because consumers do not rely on ordering between different event types — they always recalculate from DB state.

---

## 8. ShedLock Configuration

### 8.1 Dependencies (pom.xml additions)

```xml
<!-- ShedLock core -->
<dependency>
    <groupId>net.javacrumbs.shedlock</groupId>
    <artifactId>shedlock-spring</artifactId>
    <version>5.10.0</version>
</dependency>

<!-- ShedLock Redis provider -->
<dependency>
    <groupId>net.javacrumbs.shedlock</groupId>
    <artifactId>shedlock-provider-redis-spring</artifactId>
    <version>5.10.0</version>
</dependency>

<!-- Spring Data Redis (for RedisConnectionFactory) -->
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-data-redis</artifactId>
</dependency>
```

### 8.2 ShedLock Spring configuration

```java
package com.pms.shared.config;

import net.javacrumbs.shedlock.core.LockProvider;
import net.javacrumbs.shedlock.provider.redis.spring.RedisLockProvider;
import net.javacrumbs.shedlock.spring.annotation.EnableSchedulerLock;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.scheduling.annotation.EnableScheduling;

@Configuration
@EnableScheduling
@EnableSchedulerLock(defaultLockAtMostFor = "PT10M")
public class ShedLockConfig {

    @Bean
    public LockProvider lockProvider(RedisConnectionFactory connectionFactory) {
        // "pms" is the key prefix in Redis. All ShedLock keys will be "pms:lock:{lockName}"
        return new RedisLockProvider(connectionFactory, "pms");
    }
}
```

### 8.3 OutboxWorker lock parameters explained

```java
@Scheduled(fixedDelay = 1000)
@SchedulerLock(
    name = "outbox-worker",
    lockAtMostFor = "PT30S",   // If the worker hangs and does not release the lock,
                                // Redis TTL of 30s ensures another worker can take over.
                                // Must be > worst-case processing time for a batch of 100 events.
    lockAtLeastFor = "PT1S"    // Prevents thrashing: if processing takes < 1s, the lock
                                // is held for 1s minimum before the next poll cycle starts.
)
@Transactional
public void processOutbox() { ... }
```

**lockAtMostFor rationale:** If the JVM is killed without releasing the ShedLock (e.g., OOM kill, `kill -9`), the Redis key has a TTL of 30 seconds. A new JVM instance can acquire the lock after 30 seconds. During those 30 seconds, outbox entries are not dispatched — this is the maximum delay on application crash. Acceptable for this system's SLA (NFR-008: 99.5% uptime, not real-time events).

**lockAtLeastFor rationale:** Prevents a fast-completing worker from immediately re-acquiring the lock and hammering the database when the outbox is empty. The 1-second minimum hold means at most 1 DB poll per second per application instance.

### 8.4 ProfitabilityRecalcWorker lock — dynamic lock name per propertyId

```java
package com.pms.profitability.application;

import net.javacrumbs.shedlock.core.LockAssert;
import net.javacrumbs.shedlock.core.LockProvider;
import net.javacrumbs.shedlock.core.LockConfiguration;
import net.javacrumbs.shedlock.core.SimpleLock;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.time.Instant;
import java.util.Optional;
import java.util.UUID;

/**
 * Handles profitability recalculation for a single property.
 * Uses a dynamic ShedLock key per propertyId so that recalculations for different
 * properties run concurrently, but recalculations for the same property are serialized.
 *
 * NOTE: @SchedulerLock cannot be used with dynamic names on instance methods.
 * We use the LockProvider directly for dynamic lock names.
 */
@Service
public class ProfitabilityRecalcService {

    private static final Logger log = LoggerFactory.getLogger(ProfitabilityRecalcService.class);
    private static final Duration LOCK_AT_MOST = Duration.ofMinutes(2);
    private static final Duration LOCK_AT_LEAST = Duration.ofSeconds(5);

    private final LockProvider lockProvider;
    private final ConsumptionCalculationService consumptionService;
    private final ContractIncomeService incomeService;
    private final FixedCostCalculationService fixedCostService;
    private final ProfitabilitySnapshotRepository snapshotRepository;

    public ProfitabilityRecalcService(LockProvider lockProvider,
                                       ConsumptionCalculationService consumptionService,
                                       ContractIncomeService incomeService,
                                       FixedCostCalculationService fixedCostService,
                                       ProfitabilitySnapshotRepository snapshotRepository) {
        this.lockProvider = lockProvider;
        this.consumptionService = consumptionService;
        this.incomeService = incomeService;
        this.fixedCostService = fixedCostService;
        this.snapshotRepository = snapshotRepository;
    }

    public void recalculateIfStale(UUID propertyId) {
        String lockName = "profitability-recalc-" + propertyId;
        LockConfiguration lockConfig = new LockConfiguration(
            Instant.now(), lockName, LOCK_AT_MOST, LOCK_AT_LEAST);

        Optional<SimpleLock> lock = lockProvider.lock(lockConfig);
        if (lock.isEmpty()) {
            // Another instance is already recalculating for this property. Skip.
            log.debug("profitability.recalc-skipped-lock-held propertyId={}", propertyId);
            return;
        }

        try {
            log.info("profitability.recalc-started propertyId={}", propertyId);
            long start = System.currentTimeMillis();
            // Actual recalculation logic (see Section 3.6 for full description)
            doRecalculate(propertyId);
            log.info("profitability.recalc-completed propertyId={} durationMs={}",
                propertyId, System.currentTimeMillis() - start);
        } finally {
            lock.get().unlock();
        }
    }

    private void doRecalculate(UUID propertyId) {
        // Query stale snapshots, recalculate each period, upsert results.
        // See Section 3.6 for detailed step-by-step description.
    }
}
```

### 8.5 Redis configuration in application.yml

```yaml
spring:
  data:
    redis:
      host: ${REDIS_HOST:localhost}
      port: ${REDIS_PORT:6379}
      password: ${REDIS_PASSWORD:}
      timeout: 2000ms
      lettuce:
        pool:
          max-active: 8
          max-idle: 4
          min-idle: 1
          max-wait: 1000ms
```

### 8.6 ShedLock without Redis — fallback for development

In development, Redis may not be available. Use the JDBC lock provider against the same PostgreSQL database:

```xml
<dependency>
    <groupId>net.javacrumbs.shedlock</groupId>
    <artifactId>shedlock-provider-jdbc-template</artifactId>
    <version>5.10.0</version>
</dependency>
```

```java
@Bean
@Profile("dev")
public LockProvider devLockProvider(DataSource dataSource) {
    return new JdbcTemplateLockProvider(
        JdbcTemplateLockProvider.Configuration.builder()
            .withJdbcTemplate(new JdbcTemplate(dataSource))
            .withTableName("shared.shedlock")
            .usingDbTime()
            .build()
    );
}
```

```sql
-- Required for dev JDBC lock provider:
CREATE TABLE IF NOT EXISTS shared.shedlock (
    name       VARCHAR(64)  NOT NULL,
    lock_until TIMESTAMPTZ  NOT NULL,
    locked_at  TIMESTAMPTZ  NOT NULL,
    locked_by  VARCHAR(255) NOT NULL,
    CONSTRAINT pk_shedlock PRIMARY KEY (name)
);
```

---

## 9. Monitoring and Observability for Events

### 9.1 Micrometer metrics

All metrics are emitted via `MeterRegistry` injected into the relevant components. Spring Boot Actuator exposes them at `/actuator/prometheus` for Prometheus scraping.

| Metric Name | Type | Tags | Description |
|---|---|---|---|
| `outbox.events.pending` | Gauge | — | Current count of PENDING outbox entries (backlog size) |
| `outbox.events.sent` | Counter | `eventType` | Total events successfully dispatched, per event type |
| `outbox.events.retry` | Counter | `eventType` | Total dispatch retries, per event type |
| `outbox.events.failed` | Counter | `eventType` | Total events exhausted retries (dead-lettered), per event type |
| `outbox.events.failed.total` | Gauge | — | Current count of FAILED (dead-letter) entries |
| `outbox.processing.duration` | Timer | `eventType` | Time from dispatch start to consumer commit, per event type |
| `outbox.retry.count` | Histogram | `eventType` | Distribution of retry counts at time of SENT |
| `profitability.recalc.duration` | Timer | — | Time to complete one profitability recalculation |
| `profitability.snapshots.invalidated` | Counter | — | Snapshots invalidated per event |

### 9.2 Structured logging fields

Every log statement in the outbox/event infrastructure must include these structured fields (via SLF4J MDC or explicit log arguments):

| Log Field | Value | Present In |
|---|---|---|
| `eventId` | UUID of the outbox entry | All outbox log statements |
| `eventType` | e.g., `metering.meter-reading.recorded` | All outbox log statements |
| `aggregateId` | UUID of the aggregate | All outbox log statements |
| `aggregateType` | e.g., `MeterChain` | All outbox log statements |
| `retryCount` | Integer | Retry and failure log statements |
| `consumer` | e.g., `profitability`, `audit` | Consumer log statements |
| `durationMs` | Processing duration in ms | SENT log statements |
| `correlationId` | HTTP request correlation ID (from MDC) | All log statements within request scope |

### 9.3 Log level conventions

| Level | When to use |
|---|---|
| `DEBUG` | Event dispatched successfully on first attempt (high volume; only in dev) |
| `INFO` | Event dispatched successfully after retry; snapshot invalidated; recalc completed |
| `WARN` | Retry scheduled; dead-letter threshold exceeded; saga timeout |
| `ERROR` | Event dead-lettered (status=FAILED); unhandled exception in consumer |

### 9.4 Alert thresholds

| Condition | Alert Level | Action |
|---|---|---|
| `outbox.events.pending > 100` for > 60 seconds | WARN | Outbox worker may be stalled; check PROCESSING-stuck entries |
| `outbox.events.failed.total > 10` | WARN | Dead-letter backlog growing; admin review needed |
| `outbox.processing.duration p99 > 5000ms` | WARN | Consumer too slow; check for N+1 queries or DB lock contention |
| `outbox.events.pending > 1000` for > 300 seconds | ERROR/PagerDuty | Outbox worker not running; immediate investigation required |
| Any event with `retryCount = 4` (one attempt remaining) | INFO | Pre-emptive alert before dead-letter |

### 9.5 Health check endpoint

```java
package com.pms.shared.outbox;

import org.springframework.boot.actuate.health.Health;
import org.springframework.boot.actuate.health.HealthIndicator;
import org.springframework.stereotype.Component;

@Component("outbox")
public class OutboxHealthIndicator implements HealthIndicator {

    private final OutboxEntryRepository repository;

    public OutboxHealthIndicator(OutboxEntryRepository repository) {
        this.repository = repository;
    }

    @Override
    public Health health() {
        long pending = repository.countPending();
        long failed = repository.countFailed();

        if (failed > 10) {
            return Health.down()
                .withDetail("pending", pending)
                .withDetail("failed", failed)
                .withDetail("reason", "Dead-letter backlog exceeds threshold")
                .build();
        }
        if (pending > 500) {
            return Health.down()
                .withDetail("pending", pending)
                .withDetail("failed", failed)
                .withDetail("reason", "Outbox backlog critically high")
                .build();
        }
        if (pending > 100) {
            return Health.status("DEGRADED")
                .withDetail("pending", pending)
                .withDetail("failed", failed)
                .build();
        }
        return Health.up()
            .withDetail("pending", pending)
            .withDetail("failed", failed)
            .build();
    }
}
```

---

## 10. Spring Cloud Stream Migration Path

### 10.1 Current state — in-process dispatch (V1)

```
OutboxWorker
    ↓ calls directly
OutboxDispatcher.dispatch(entry)
    ↓ looks up handler by event_type
ProfitabilityEventConsumer.handle(entry)
    ↓ in-process method call, same JVM
AuditEventConsumer.handle(entry)
```

### 10.2 Target state — RabbitMQ via Spring Cloud Stream (V2)

```
OutboxWorker
    ↓ calls
OutboxDispatcher.dispatch(entry)
    ↓ calls
StreamBridgeOutboxPublisher.publish(entry)
    ↓ StreamBridge.send("metering-readings-out", message)
RabbitMQ Exchange: pms.metering.events
    ↓ routes to
Consumer queue: profitability.metering-readings
Consumer queue: audit.metering-events
    ↓ Spring Cloud Stream @StreamListener / @Bean Function<>
ProfitabilityEventConsumer.handle(entry)   (in ProfitabilityService JVM)
AuditEventConsumer.handle(entry)            (in AuditService JVM)
```

### 10.3 Spring Cloud Stream dependencies

```xml
<dependency>
    <groupId>org.springframework.cloud</groupId>
    <artifactId>spring-cloud-stream</artifactId>
</dependency>
<dependency>
    <groupId>org.springframework.cloud</groupId>
    <artifactId>spring-cloud-stream-binder-rabbit</artifactId>
</dependency>
<dependency>
    <groupId>org.springframework.amqp</groupId>
    <artifactId>spring-rabbit</artifactId>
</dependency>
```

### 10.4 application.yml for V2 broker configuration

```yaml
spring:
  rabbitmq:
    host: ${RABBITMQ_HOST:localhost}
    port: ${RABBITMQ_PORT:5672}
    username: ${RABBITMQ_USER:pms}
    password: ${RABBITMQ_PASSWORD:secret}
    virtual-host: /pms
    listener:
      simple:
        retry:
          enabled: true
          initial-interval: 1000ms
          max-attempts: 5
          multiplier: 2.0
          max-interval: 16000ms

  cloud:
    stream:
      default-binder: rabbit
      bindings:
        # Producer bindings (OutboxWorker → RabbitMQ)
        metering-readings-out:
          destination: pms.metering.events
          content-type: application/json
          producer:
            routing-key-expression: headers['eventType']
        metering-replacements-out:
          destination: pms.metering.events
          content-type: application/json
        metering-tariffs-out:
          destination: pms.metering.events
          content-type: application/json
        contract-events-out:
          destination: pms.contract.events
          content-type: application/json
        fixed-cost-events-out:
          destination: pms.fixed-cost.events
          content-type: application/json
        identity-events-out:
          destination: pms.identity.events
          content-type: application/json
        property-events-out:
          destination: pms.property.events
          content-type: application/json

        # Consumer bindings (RabbitMQ → ProfitabilityService)
        profitability-metering-readings-in:
          destination: pms.metering.events
          group: profitability-service
          content-type: application/json
          consumer:
            max-attempts: 5
            back-off-initial-interval: 1000
            back-off-multiplier: 2.0
            back-off-max-interval: 16000
        profitability-contract-events-in:
          destination: pms.contract.events
          group: profitability-service
          content-type: application/json
        profitability-fixed-cost-events-in:
          destination: pms.fixed-cost.events
          group: profitability-service
          content-type: application/json

        # Consumer bindings (RabbitMQ → AuditService)
        audit-metering-events-in:
          destination: pms.metering.events
          group: audit-service
          content-type: application/json
        audit-contract-events-in:
          destination: pms.contract.events
          group: audit-service
          content-type: application/json
        audit-identity-events-in:
          destination: pms.identity.events
          group: audit-service
          content-type: application/json

        # Consumer bindings (RabbitMQ → NotificationService)
        notification-identity-events-in:
          destination: pms.identity.events
          group: notification-service
          content-type: application/json

      rabbit:
        bindings:
          # Dead-letter exchange configuration for all consumer queues
          profitability-metering-readings-in:
            consumer:
              auto-bind-dlq: true
              dlq-dead-letter-exchange: pms.dlx
              republish-to-dlq: true
          audit-metering-events-in:
            consumer:
              auto-bind-dlq: true
              dlq-dead-letter-exchange: pms.dlx
              republish-to-dlq: true
          # ... repeat for all consumer bindings
```

### 10.5 OutboxDispatcher change — fewer than 10 lines

The entire migration from in-process to RabbitMQ is isolated to the `OutboxDispatcher`. In V1 it calls handlers directly. In V2 it publishes to Spring Cloud Stream. **The OutboxWorker, all domain events, all outbox listeners, and the idempotency mechanism are unchanged.**

**V1 OutboxDispatcher:**
```java
// In-process call
handler.handle(entry);
```

**V2 OutboxDispatcher (StreamBridge version):**
```java
package com.pms.shared.outbox;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.cloud.stream.function.StreamBridge;
import org.springframework.messaging.support.MessageBuilder;
import org.springframework.stereotype.Component;

import java.util.Map;

@Component
public class StreamBridgeOutboxPublisher {

    private final StreamBridge streamBridge;
    private final ObjectMapper objectMapper;
    private static final Map<String, String> EVENT_TYPE_TO_BINDING = Map.of(
        "metering.meter-reading.recorded", "metering-readings-out",
        "metering.meter.replaced",         "metering-replacements-out",
        "metering.tariff.created",         "metering-tariffs-out",
        "contract.created",                "contract-events-out",
        "contract.terminated",             "contract-events-out",
        "fixed-cost.period.started",       "fixed-cost-events-out",
        "fixed-cost.period.closed",        "fixed-cost-events-out",
        "identity.user.registered",        "identity-events-out",
        "identity.password-reset.requested","identity-events-out",
        "identity.password.changed",       "identity-events-out",
        "identity.token-theft.detected",   "identity-events-out",
        "property.created",                "property-events-out",
        "property.deleted",                "property-events-out"
    );

    public StreamBridgeOutboxPublisher(StreamBridge streamBridge, ObjectMapper objectMapper) {
        this.streamBridge = streamBridge;
        this.objectMapper = objectMapper;
    }

    public void publish(OutboxEntry entry) {
        String binding = EVENT_TYPE_TO_BINDING.get(entry.getEventType());
        if (binding == null) {
            throw new IllegalStateException("No binding for event type: " + entry.getEventType());
        }
        streamBridge.send(binding,
            MessageBuilder.withPayload(entry.getPayload())
                .setHeader("eventId",      entry.getId().toString())
                .setHeader("eventType",    entry.getEventType())
                .setHeader("eventVersion", entry.getEventVersion())
                .setHeader("aggregateId",  entry.getAggregateId().toString())
                .build());
    }
}
```

The change to `OutboxDispatcher.dispatch()` is three lines:

```java
// V1: handler.handle(entry);
// V2:
streamBridgePublisher.publish(entry);
```

### 10.6 Consumer side in V2 microservice

```java
package com.pms.profitability.infrastructure.event;

import com.pms.shared.outbox.OutboxEntry;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.util.function.Consumer;

@Configuration
public class ProfitabilityStreamConsumers {

    private final ProfitabilityEventConsumer consumer;

    public ProfitabilityStreamConsumers(ProfitabilityEventConsumer consumer) {
        this.consumer = consumer;
    }

    /**
     * Spring Cloud Stream function binding.
     * Maps to: profitability-metering-readings-in in application.yml
     * The Consumer<Map> receives the deserialized JSON payload.
     * We reconstruct an OutboxEntry-like object from the message headers + body.
     */
    @Bean
    public Consumer<org.springframework.messaging.Message<java.util.Map<String, Object>>>
        profitabilityMeteringReadingsIn() {
        return message -> {
            // Headers carry the outbox metadata
            String eventId      = (String) message.getHeaders().get("eventId");
            String eventType    = (String) message.getHeaders().get("eventType");
            Integer eventVersion = (Integer) message.getHeaders().get("eventVersion");
            String aggregateId  = (String) message.getHeaders().get("aggregateId");

            // Reconstruct enough of OutboxEntry for the consumer to work
            // The consumer uses the same idempotency logic as in V1
            consumer.handleMessage(eventId, eventType, eventVersion,
                aggregateId, message.getPayload());
        };
    }
}
```

The `ProfitabilityEventConsumer.handleMessage()` method in V2 accepts the decomposed fields and calls the same `processedEventRepository.insertIfAbsent()` idempotency check as in V1. The application logic is identical; only the entry point changes from `OutboxWorker` calling it directly to a Spring Cloud Stream `Consumer<>` function.

---

## Appendix A: Domain Event Java Records (complete declarations)

```java
// com/pms/shared/DomainEvent.java
package com.pms.shared;

public sealed interface DomainEvent permits
    // Identity
    com.pms.identity.domain.event.UserRegistered,
    com.pms.identity.domain.event.EmailVerified,
    com.pms.identity.domain.event.LoginSucceeded,
    com.pms.identity.domain.event.LoginFailed,
    com.pms.identity.domain.event.PasswordResetRequested,
    com.pms.identity.domain.event.PasswordChanged,
    com.pms.identity.domain.event.TokenTheftDetected,
    // Property
    com.pms.property.domain.event.PropertyCreated,
    com.pms.property.domain.event.PropertyUpdated,
    com.pms.property.domain.event.PropertySoftDeleted,
    // Metering
    com.pms.metering.domain.event.MeterChainCreated,
    com.pms.metering.domain.event.MeterInstalled,
    com.pms.metering.domain.event.MeterReadingRecorded,
    com.pms.metering.domain.event.MeterReplaced,
    com.pms.metering.domain.event.UtilityTariffCreated,
    com.pms.metering.domain.event.UtilityTariffSuperseded,
    // FixedCost
    com.pms.fixedcost.domain.event.FixedCostItemCreated,
    com.pms.fixedcost.domain.event.FixedCostPeriodStarted,
    com.pms.fixedcost.domain.event.FixedCostPeriodClosed,
    // Occupancy
    com.pms.occupancy.domain.event.TenantCreated,
    com.pms.occupancy.domain.event.TenantOccupancyStarted,
    com.pms.occupancy.domain.event.TenantOccupancyEnded,
    // Contract
    com.pms.contract.domain.event.ContractCreated,
    com.pms.contract.domain.event.ContractTerminated
{ }
```

```java
// AggregateRoot base class — shared
package com.pms.shared;

import java.util.ArrayList;
import java.util.List;

public abstract class AggregateRoot {

    private final List<DomainEvent> domainEvents = new ArrayList<>();

    protected void registerEvent(DomainEvent event) {
        domainEvents.add(event);
    }

    /**
     * Called by the application service after repository.save().
     * Returns all accumulated events and clears the list.
     * Application service then calls ApplicationEventPublisher.publishEvent() for each.
     */
    public List<DomainEvent> pullDomainEvents() {
        List<DomainEvent> events = List.copyOf(domainEvents);
        domainEvents.clear();
        return events;
    }
}
```

---

## Appendix B: Complete Flyway Migration List for Event Infrastructure

```
db/migration/shared/
├── V8__create_shared_schema.sql          (Phase 4 — outbox_events, audit_log)
├── V8_1__outbox_add_retry_columns.sql    (Phase 6 — next_retry_at, event_version)
├── V8_2__create_processed_events.sql     (Phase 6 — idempotency table)
├── V8_3__create_shedlock_table.sql       (Phase 6 — dev JDBC lock provider fallback)
└── V9__create_saga_schema.sql            (Phase 6 — PropertyDeletion saga state)
```

---

## Appendix C: Key Design Decisions Summary

| Decision | Choice | Rationale |
|---|---|---|
| Event publication mechanism | `ApplicationEventPublisher` + `@TransactionalEventListener(BEFORE_COMMIT)` | Ensures outbox entry is written in same transaction as domain change. BEFORE_COMMIT prevents orphaned outbox entries on rollback. |
| Outbox worker lock | ShedLock + Redis | Prevents concurrent workers across multiple JVM instances. Redis TTL ensures automatic recovery on crash. |
| Consumer transaction isolation | `REQUIRES_NEW` | Each consumer failure rolls back only its own transaction. Worker continues with next entry. |
| Idempotency key | `(event_id, consumer)` composite | Allows the same event to be consumed by multiple independent consumers (profitability AND audit). |
| Event ordering strategy | Application-level causal order within aggregate; no cross-aggregate ordering guarantee | Consumers recalculate from DB state on every trigger, so ordering between different event types does not affect correctness. |
| Broker for V2 | RabbitMQ via Spring Cloud Stream | Spring Cloud Stream abstraction allows swapping to Kafka in V3 without changing application code. |
| Dead-letter strategy | Never delete, admin replay via REST endpoint | Events are immutable facts. Replay is always possible. Audit trail preserved. |
| Schema evolution | Integer `eventVersion` + `@JsonIgnoreProperties(ignoreUnknown=true)` | Additive changes (new nullable fields) require no version bump. Breaking changes increment version. Old versions supported 6 months. |
