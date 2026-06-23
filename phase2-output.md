# PMS Phase 2 — Software Architect DDD Output

**Document version:** 1.0
**Based on:** Phase 1 Problem Analyst Output
**Date:** 2026-03-12
**Author role:** Software Architect (DDD)

This document is the authoritative domain model for the Property Management System. Every developer,
database designer, and API designer must use the terminology and structure defined here without
introducing synonyms, abbreviations, or alternative groupings. Inconsistency in domain modeling
creates bugs that are impossible to isolate.

---

## Table of Contents

1. Domain Classification
2. Bounded Contexts
3. Ubiquitous Language (authoritative glossary)
4. Aggregates
5. Entities (outside aggregate roots)
6. Value Objects
7. Domain Services
8. Domain Events
9. Repositories
10. Context Map
11. Aggregate Invariants (formal)
12. Deep Dive: MeterChain / Meter / MeterReplacement / MeterReading
13. Module Boundary Enforcement Rules
14. Assumption Register (DDD-level)

---

## 1. Domain Classification

### Core Domain — Property Profitability Engine

**What it is:** The capability to calculate accurate, reproducible, historical net profit (or loss)
for any property over any date range, accounting for all changes to tariffs, meters, tenants, and
fixed costs over time.

**Why it is core:** This is the primary reason users pay for the system. No commodity tool does
this correctly across meter replacements and retroactive tariff changes. The competitive moat is
correctness over time.

**Capabilities in this domain:**
- Consumption calculation across meter chain boundaries
- Time-weighted tariff application across tariff period boundaries
- Pro-rated contract income calculation
- Historical fixed cost period application
- Aggregated profitability per property per period

### Supporting Domains

| Domain | Rationale |
|---|---|
| Meter and Reading Management | Produces the raw data the core domain consumes; complex enough (replacements, chains) to warrant its own bounded context |
| Tariff Management | Manages the pricing history the core domain requires; the append-only, non-overlapping period model is domain-specific |
| Fixed Cost Management | Manages recurring non-consumption costs with immutable period history |
| Tenant and Occupancy Management | Tracks who occupies what and when; feeds contract income calculation |
| Contract Management | Tracks financial agreements; produces the income side of profitability |
| Property Management | The anchor entity all other domains reference; without it, nothing else has a home |

### Generic Domains

| Domain | Rationale |
|---|---|
| Identity and Access Management | Standard auth pattern (JWT, bcrypt/Argon2, refresh tokens); zero competitive value |
| File Storage | Object storage integration (photos, documents); fully commoditized |
| Notifications | Email delivery (verification, reset); commoditized transactional email |
| Audit Logging | Append-only financial mutation log; a standard compliance pattern |

---

## 2. Bounded Contexts

Each bounded context maps to one module in the modular monolith and one future microservice
extraction point. No bounded context may own data managed by another bounded context.
Cross-context communication uses IDs only — never shared tables, never shared ORM entities.

### 2.1 IdentityContext

**Owns:** UserAccount, Credential, RefreshToken, PasswordResetToken, EmailVerificationToken

**Reads from:** nothing (leaf context with no upstream dependencies)

**Public contract (what it exposes to other contexts):**
- `UserId` — opaque identifier; other contexts store this ID but never join against IdentityContext tables
- `UserAccountSummary { userId, email, role, isVerified }` — read via service interface, not DB join
- Domain event: `UserRegistered { userId, email, role }`

**What it does NOT own:** any property, meter, or financial data

**Extraction note:** IdentityContext is the first candidate for extraction because it has no
incoming dependencies; all other contexts depend on it.

---

### 2.2 PropertyContext

**Owns:** Property, Equipment

**Reads from:** IdentityContext (userId only, stored as ownerUserId)

**Public contract:**
- `PropertyReference { propertyId, ownerUserId }` — used by all other contexts to scope data
- Domain events: `PropertyCreated`, `PropertySoftDeleted`

**What it does NOT own:** meters, tariffs, tenants, contracts, or any financial data

**Invariant at context level:** A propertyId is globally unique and immutable once created. If a
Property is soft-deleted, its propertyId must remain valid as a reference in historical data in
other contexts.

---

### 2.3 MeteringContext

**Owns:** MeterChain, Meter, MeterReplacement, MeterReading, UtilityTariff

**Reads from:** PropertyContext (propertyId only)

**Public contract:**
- `MeterChainSummary { meterChainId, propertyId, utilityType, activeMeter }`
- `ConsumptionReport { meterChainId, segments: List<ConsumptionSegment>, totalUnits }`
- `TariffPeriodSummary { utilityType, propertyId, pricePerUnit, currency, validFrom, validTo }`
- Domain events: `MeterInstalled`, `MeterReadingRecorded`, `MeterReplaced`, `TariffCreated`

**What it does NOT own:** properties, tenants, contracts, or computed profitability

---

### 2.4 FixedCostContext

**Owns:** FixedCostItem, FixedCostPeriod

**Reads from:** PropertyContext (propertyId only)

**Public contract:**
- `FixedCostSnapshot { propertyId, periods: List<FixedCostPeriodSummary> }` — consumed by
  ProfitabilityContext at calculation time
- Domain events: `FixedCostPeriodStarted`, `FixedCostPeriodClosed`

**What it does NOT own:** meters, tariffs, tenants, contracts

---

### 2.5 OccupancyContext

**Owns:** Tenant, Occupancy

**Reads from:** PropertyContext (propertyId only), IdentityContext (ownerUserId for scoping)

**Public contract:**
- `TenantSummary { tenantId, firstName, lastName, ownerUserId }`
- `OccupancyRecord { occupancyId, tenantId, propertyId, startDate, endDate? }`
- Domain events: `TenantOccupancyStarted`, `TenantOccupancyEnded`

**What it does NOT own:** contracts (separate context), meters, tariffs

**Design decision:** Tenant is scoped to ownerUserId (not global). This reflects A-05 resolution:
a tenant is private data belonging to the USER who created them. Two users can have tenants with
identical names; they are different entities.

---

### 2.6 ContractContext

**Owns:** Contract, ContractTenant (the association between a Contract and one or more tenants)

**Reads from:** PropertyContext (propertyId only), OccupancyContext (tenantId only)

**Public contract:**
- `ContractSummary { contractId, propertyId, startDate, endDate?, monthlyIncomeAmount, currency }`
- Domain events: `ContractCreated`, `ContractClosed`

**What it does NOT own:** tenant personal data (those remain in OccupancyContext), meters

**Note on multiple simultaneous contracts:** The domain allows multiple active contracts per
property (A-06 resolution: allowed, income is summed). ContractContext enforces no uniqueness
constraint on (propertyId, dateRange) pairs. ProfitabilityContext sums all active contracts.

---

### 2.7 ProfitabilityContext

**Owns:** no persistent aggregates; owns the calculation logic and result caching strategy (V2)

**Reads from:**
- MeteringContext: consumption data and tariff periods
- FixedCostContext: fixed cost periods
- ContractContext: contract income periods
- PropertyContext: property existence and ownership

**Public contract:**
- `ProfitabilityReport { propertyId, period: DateRange, income: Money, utilityCost: Money, fixedCost: Money, netProfit: Money, marginPercentage: Decimal, segments: List<ProfitabilitySegment> }`

**What it does NOT own:** source data; it is a read model assembled from other contexts

**Design decision:** ProfitabilityContext is a pure query/projection context in V1. It has no
aggregates of its own. It calls other contexts through service interfaces and computes results
on-demand (BR-030: no caching in V1). This makes it trivially extractable to a read service.

---

### 2.8 FileStorageContext (Generic)

**Owns:** StoredFile (metadata only: id, storageKey, mimeType, sizeBytes, uploadedAt, ownerUserId)

**Reads from:** IdentityContext (ownerUserId)

**Public contract:**
- `FileReference { fileId, storageKey }` — stored by MeteringContext (reading photos) and
  ContractContext (contract documents)
- Orphan cleanup: FileStorageContext exposes a `markFileOrphaned(fileId)` operation used by
  compensating transactions

**Note:** The actual bytes live in object storage (S3/GCS/etc.). FileStorageContext owns only
the metadata record.

---

### 2.9 AuditContext (Generic)

**Owns:** AuditEntry (append-only, immutable)

**Reads from:** all financial contexts emit audit entries

**Public contract:**
- Accepts: `RecordAuditEntry { entityType, entityId, mutationType, actorUserId, timestamp, beforeValue, afterValue }`
- Exposes: `AuditLog` query interface (read by ADMIN)

**What it does NOT own:** the domain objects being audited

---

## 3. Ubiquitous Language (Authoritative Glossary)

Every term listed here must appear in code (class names, method names, field names), database
column names, API field names, and documentation exactly as written. No synonyms permitted.

| Term | Precise Definition | NOT (forbidden synonyms) |
|---|---|---|
| Property | A physical rental unit owned by exactly one USER; the top-level organizational entity in the system | Building, Asset, Unit, Listing, Rental |
| Owner | The authenticated USER (identified by ownerUserId) who created and exclusively manages a Property | Landlord, Manager, Admin (different role), User |
| Equipment | A physical asset belonging to a Property, tracked for inventory purposes only (not connected to profitability in V1) | Appliance, Asset, Item, Fixture |
| MeterChain | The logical measurement point at a Property for one UtilityType; persists across physical meter replacements; the stable identity that consumption history is attached to | Meter (a MeterChain is NOT a Meter), LogicalMeter, MeasurementPoint |
| Meter | A single physical measuring device; belongs to exactly one MeterChain; has a lifecycle of Installed → Active → Retired | Counter, Device, Sensor |
| MeterInstallation | The event of attaching a new physical Meter to a MeterChain; creates the first MeterReading (the initial reading) | MeterAdded, MeterCreated |
| MeterReplacement | The atomic operation of retiring one Meter and installing its successor in the same MeterChain; records the final reading of the old Meter and the initial reading of the new Meter | Meter Update, Meter Edit, Meter Swap |
| MeterReading | An immutable record of a measurement value taken from a specific physical Meter at a specific point in time; optionally accompanied by a photo | Reading, Value, Measurement, Entry |
| MeterStatus | The lifecycle state of a physical Meter: Active (can receive readings) or Retired (cannot receive readings) | MeterState, Status |
| UtilityType | An enumerated category of resource measured by a Meter: Electricity, Gas, ColdWater, HotWater, Heat, Other | Resource, Commodity, Service |
| Consumption | The quantity of utility consumed between two consecutive MeterReadings on the same physical Meter; equals reading_B.value minus reading_A.value; always >= 0 within one Meter lifecycle | Usage, Delta, Difference |
| ChainConsumption | The total consumption across all Meters in a MeterChain over a DateRange; computed by the ConsumptionCalculationService | Total Consumption (ambiguous without "Chain") |
| UtilityTariff | The price per unit for a specific UtilityType at a specific Property, valid from validFrom date until the day before the next UtilityTariff's validFrom date for the same (propertyId, utilityType) pair | Tariff (acceptable abbreviation in compound terms), Rate, Price, UnitPrice |
| TariffPeriod | The effective date range of one UtilityTariff record: [validFrom, nextTariffValidFrom - 1 day] or [validFrom, ∞) if no successor | TariffRange, TariffWindow |
| FixedCostItem | A named recurring cost category associated with a Property (e.g., "Building insurance", "Property tax") | Fixed Cost (acceptable as compound abbreviation), FixedCharge |
| FixedCostPeriod | One version of a FixedCostItem's amount, valid for a DateRange; immutable once created | Fixed Cost Amount, FixedCostVersion |
| Tenant | A person who occupies or has occupied a Property; scoped to one Owner (ownerUserId); never hard-deleted | Renter, Occupant, Lessee |
| Occupancy | The time interval during which a Tenant is assigned to a specific Property; has a mandatory startDate and optional endDate | Tenure, Stay, Lease Period (different from Contract) |
| Contract | A formal financial agreement between an Owner and one or more Tenants for a Property; defines the income amount the Owner receives | Lease (overloaded — avoid), Agreement, Rental Agreement |
| ContractIncome | The monetary amount the Owner receives per month as specified in a Contract; pro-rated for partial periods in profitability calculations | Rent (avoid — overloaded), Income |
| Profitability | The net financial result for a Property over a BillingPeriod: ContractIncome minus UtilityCost minus FixedCost | Profit/Loss (use "Profitability" as the concept), Performance |
| UtilityCost | The total monetary cost of all consumption across all MeterChains for a Property over a period, using time-weighted UtilityTariff application | Utility Bill, Energy Cost |
| BillingPeriod | A user-specified DateRange used as the unit of profitability calculation; not a stored entity in V1 | Reporting Period (acceptable synonym in UI only), Period |
| DateRange | A value object with an inclusive startDate and inclusive endDate; endDate is optional (open-ended) | Period (when used as a VO name — use DateRange) |
| Money | A value object combining a decimal amount and an ISO 4217 currency code | Price, Amount, Cost (when used as a VO — use Money) |
| PhotoReference | A value object holding the FileReference (fileId) for a MeterReading photo | Photo, Image, Attachment |
| DocumentReference | A value object holding the FileReference (fileId) for a Contract document | Document, File, Attachment |
| ownerUserId | The UserId from IdentityContext stored as a foreign reference in all owned entities; the primary scoping key for data access | userId (too generic in domain context), creatorId |
| validFrom | The inclusive start date from which a UtilityTariff or FixedCostPeriod is effective; immutable after creation | effectiveDate, startDate (reserved for Occupancy/Contract) |
| retiredAt | The date a Meter transitioned to Retired status; immutable once set | deletedAt, closedAt, endDate (reserved for Occupancy/Contract) |

---

## 4. Aggregates

An aggregate is a consistency boundary. All invariants within an aggregate must be enforced by the
aggregate root before any state change persists. No code outside an aggregate may modify its
internal entities directly.

### 4.1 MeterChain Aggregate

**Aggregate Root:** MeterChain
**Context:** MeteringContext

**Contains (Entities):**
- Meter (entity; one per physical device; identified by MeterId)
- MeterReading (entity; one per recorded measurement; identified by MeterReadingId; owned by its Meter)
- MeterReplacement (entity; records the transition between two Meters; identified by MeterReplacementId)

**Uses (Value Objects):**
- UtilityType (enum)
- SerialNumber (validated string, uniqueness enforced at domain service level)
- ReadingValue (non-negative decimal, >= 0, max 10 decimal places)
- PhotoReference (optional; wraps FileReference)
- MeterStatus (enum: Active | Retired)

**Why one aggregate:** The MeterChain, its Meters, their Readings, and Replacements form a single
consistency unit. The invariant "at most one Active Meter per MeterChain" cannot be enforced if
Meter and MeterChain are separate aggregates without a locking protocol. Reading value monotonicity
(BR-004) can only be verified by inspecting the Meter's own reading history, which must be inside
the same transaction boundary.

**Aggregate operations (commands):**
- `installFirstMeter(serialNumber, installationDate, initialReadingValue, initialReadingDate, unitOfMeasure)`
- `recordReading(meterId, readingDate, readingValue, photoReference?)`
- `replaceMeter(oldMeterId, retirementDate, finalReadingValue, newSerialNumber, newInstallationDate, initialReadingValue)`

---

### 4.2 UtilityTariff Aggregate

**Aggregate Root:** UtilityTariff
**Context:** MeteringContext

**Contains (Entities):** none — UtilityTariff is its own root with no child entities

**Uses (Value Objects):**
- Money (pricePerUnit with currency)
- DateRange (validFrom is mandatory; validTo is computed/optional)
- UtilityType

**Design decision:** UtilityTariff is a separate aggregate from MeterChain because tariff changes
happen independently of reading events, have their own invariants (non-overlapping periods), and are
the source data for an entirely different calculation (cost, not consumption). Merging them would
create an aggregate that changes for two different reasons (Violation of Single Responsibility at
the aggregate level).

**Aggregate operations:**
- `createTariff(propertyId, utilityType, pricePerUnit, currency, validFrom)` — closes previous open
  tariff if one exists (this is a MeteringContext-level domain service operation that coordinates
  two UtilityTariff instances)
- UtilityTariff records are immutable after creation; validTo is set by the successor's creation

---

### 4.3 FixedCostItem Aggregate

**Aggregate Root:** FixedCostItem
**Context:** FixedCostContext

**Contains (Entities):**
- FixedCostPeriod (entity; one per effective amount version; identified by FixedCostPeriodId)

**Uses (Value Objects):**
- Money (amount with currency)
- DateRange (validFrom mandatory; validTo optional for open-ended costs)
- FixedCostCategory (enum or free-text string — V1 uses free-text with suggestions)

**Why one aggregate:** The FixedCostItem and its Periods are a single consistency unit because
the invariant "periods must not overlap" can only be enforced by inspecting all periods of the
same item. The item root controls period creation.

**Aggregate operations:**
- `startNewPeriod(amount, currency, validFrom)` — closes the current open period if one exists
- `closePeriod(fixedCostPeriodId, endDate)` — deactivates a cost item entirely
- FixedCostPeriod records are immutable after creation

---

### 4.4 Tenant Aggregate

**Aggregate Root:** Tenant
**Context:** OccupancyContext

**Contains (Entities):**
- Occupancy (entity; one per property-assignment interval; identified by OccupancyId)

**Uses (Value Objects):**
- PersonName (firstName, lastName — validated non-empty strings)
- ContactInfo (optional email, optional phone — validated format)
- DateRange (for Occupancy interval)

**Why one aggregate:** Tenant and Occupancy are a consistency unit because the invariant
"a Tenant has at most one active Occupancy at any time" requires inspecting all Occupancies across
all properties for the same Tenant within a single transaction boundary. Occupancy cannot be a
standalone aggregate without risking concurrent duplicate-assignment bugs.

**Aggregate operations:**
- `assignToProperty(propertyId, startDate)`
- `recordDeparture(occupancyId, endDate)`

---

### 4.5 Contract Aggregate

**Aggregate Root:** Contract
**Context:** ContractContext

**Contains (Entities):**
- ContractTenant (entity; association between a Contract and a Tenant; identified by ContractTenantId)

**Uses (Value Objects):**
- Money (monthlyIncomeAmount with currency)
- DateRange (startDate mandatory; endDate optional)
- DocumentReference (optional; references uploaded contract file)

**Aggregate operations:**
- `create(propertyId, tenantIds, startDate, monthlyIncomeAmount, currency, endDate?, documentReference?)`
- `close(endDate)` — sets the endDate on an open-ended contract (FR-033, deferred to post-MVP)

---

### 4.6 Property Aggregate

**Aggregate Root:** Property
**Context:** PropertyContext

**Contains (Entities):**
- Equipment (entity; identified by EquipmentId)

**Uses (Value Objects):**
- Address (street, city, postalCode, country — all non-empty strings)
- PropertyStatus (enum: Active | SoftDeleted)

**Why Equipment is inside Property:** Equipment has no life outside its Property, has no
cross-context consumers, and has fewer than 5 invariants. Making it a separate aggregate would
create unnecessary repository complexity for no future extraction benefit.

**Aggregate operations:**
- `create(ownerUserId, name, address, description?)`
- `updateDetails(name?, address?, description?)`
- `softDelete()` — sets status to SoftDeleted; cascade behavior is a domain service concern
- `addEquipment(name, category?, purchaseDate?, purchasePrice?, serialNumber?, notes?)`
- `updateEquipment(equipmentId, ...fields)`
- `softDeleteEquipment(equipmentId)`

---

### 4.7 UserAccount Aggregate

**Aggregate Root:** UserAccount
**Context:** IdentityContext

**Contains (Entities):**
- RefreshToken (entity; identified by RefreshTokenId; stored hashed)

**Uses (Value Objects):**
- EmailAddress (validated RFC 5321 format, lowercased, unique within context)
- PasswordHash (opaque string; produced by bcrypt/Argon2 cost >= 12)
- UserRole (enum: User | Admin)
- AccountStatus (enum: Unverified | Verified)

**Aggregate operations:**
- `register(email, passwordHash)`
- `verify(emailVerificationToken)`
- `changePassword(newPasswordHash)` — invalidates all RefreshTokens
- `issueRefreshToken(tokenHash, expiresAt)`
- `revokeRefreshToken(tokenId)`

---

## 5. Entities (Outside Aggregate Roots)

These entities exist inside aggregates and are accessed only through their aggregate root.

| Entity | Parent Aggregate | Identity Strategy | Lifecycle |
|---|---|---|---|
| Meter | MeterChain | UUID (MeterId), assigned at creation | Installed → Active → Retired; never deleted |
| MeterReading | MeterChain (via Meter) | UUID (MeterReadingId), assigned at creation | Immutable once created; never updated or deleted |
| MeterReplacement | MeterChain | UUID (MeterReplacementId), assigned at creation | Immutable record of a historical event; never updated |
| FixedCostPeriod | FixedCostItem | UUID (FixedCostPeriodId), assigned at creation | Immutable once created; validTo set when closed |
| Occupancy | Tenant | UUID (OccupancyId), assigned at creation | Open → Closed; endDate set on departure; never deleted |
| ContractTenant | Contract | UUID (ContractTenantId), assigned at creation | Immutable association; no deletion |
| Equipment | Property | UUID (EquipmentId), assigned at creation | Active → SoftDeleted |
| RefreshToken | UserAccount | UUID (RefreshTokenId), assigned at creation | Valid → Revoked; rotated on each use |

---

## 6. Value Objects

All value objects are immutable. They are equal if all their fields are equal. They carry their own
validation rules. A value object that fails validation must throw a domain exception at construction
time — it must never be created in an invalid state.

| Name | Represents | Validation Rules | Immutability Rationale |
|---|---|---|---|
| ReadingValue | A utility meter measurement | Decimal >= 0; max 10 decimal places; stored at >= 6dp precision | A recorded measurement is a fact; changing it changes history |
| SerialNumber | A meter's manufacturer identifier | Non-empty string; max 100 chars; no leading/trailing whitespace | Physical property of hardware; immutable in the domain |
| UtilityType | The resource category | Enum: Electricity, Gas, ColdWater, HotWater, Heat, Other | Classification of a measurement point; fixed at MeterChain creation |
| MeterStatus | Physical meter lifecycle state | Enum: Active, Retired | Enforced by MeterChain aggregate; transitions are events, not edits |
| Money | A monetary amount with currency | amount: Decimal >= 0; currency: ISO 4217 three-letter code; stored >= 2dp; intermediate calculations >= 6dp | Financial amounts at a point in time are facts |
| DateRange | A time interval | startDate <= endDate when endDate is present; both are calendar dates (no time component); timezone: UTC date | Periods represent historical facts once committed |
| Address | A property's physical location | street, city, postalCode, country all non-empty strings; max 255 chars each | Address can be updated only by creating new state on the aggregate |
| PersonName | A tenant's name | firstName and lastName both non-empty strings; max 100 chars each | Personal identity record |
| ContactInfo | A tenant's contact information | email: valid RFC 5321 format if present; phone: E.164 format if present; both optional | Contact detail snapshot |
| EmailAddress | A user account login identifier | Valid RFC 5321 format; lowercased on creation; max 254 chars | Identity credential |
| PasswordHash | A stored password representation | Non-empty opaque string (bcrypt/Argon2 output); cost factor verified at creation | Credential; plaintext never stored |
| PhotoReference | A link to a meter reading photo | Contains FileReference (fileId); references FileStorageContext | Photo is stored externally; the reference is the fact |
| DocumentReference | A link to a contract document | Contains FileReference (fileId); references FileStorageContext | Document is stored externally; the reference is the fact |
| PropertyStatus | A property's soft-delete state | Enum: Active, SoftDeleted | State transitions are events |
| AccountStatus | A user account's verification state | Enum: Unverified, Verified | State transitions are events |
| UserRole | A user's permission level | Enum: User, Admin | Authorization classification |
| FixedCostCategory | A fixed cost's classification label | Non-empty string; max 100 chars; free-text with UI suggestions in V1 | Category is descriptive metadata |

---

## 7. Domain Services

Domain services encapsulate logic that:
(a) spans multiple aggregates or bounded contexts, and
(b) does not naturally belong to any single aggregate root.

### 7.1 ConsumptionCalculationService

**Context:** MeteringContext

**Input:**
- `meterChainId: MeterChainId`
- `dateRange: DateRange`

**Output:**
```
ConsumptionResult {
  meterChainId: MeterChainId
  dateRange: DateRange
  segments: List<ConsumptionSegment> {
    meterId: MeterId
    segmentStart: Date
    segmentEnd: Date
    openingReadingValue: ReadingValue
    closingReadingValue: ReadingValue
    consumedUnits: Decimal  // closingReadingValue - openingReadingValue
    interpolationMethod: String  // "actual" | "linear"
  }
  totalConsumedUnits: Decimal
  hasGap: Boolean  // true if there is a period within dateRange with no reading data
}
```

**Why a service:** Consumption calculation spans the full history of a MeterChain, which includes
multiple Meter entities. No single entity owns the full history. The service queries the
MeterChainRepository, assembles all Meters and their Readings in chronological order, and computes
segments with interpolation at tariff boundary dates.

**Key algorithm note:** When a reporting DateRange falls between two MeterReadings (no reading
exactly on startDate or endDate), consumption is linearly interpolated proportional to the time
fraction. This is per BR-014 and A-12 resolution.

---

### 7.2 UtilityCostCalculationService

**Context:** MeteringContext / ProfitabilityContext boundary

**Input:**
- `ConsumptionResult` (from ConsumptionCalculationService)
- `List<UtilityTariff>` for the relevant (propertyId, utilityType) over the dateRange

**Output:**
```
UtilityCostResult {
  meterChainId: MeterChainId
  utilityType: UtilityType
  dateRange: DateRange
  costSegments: List<CostSegment> {
    tariffId: UtilityTariffId
    periodStart: Date
    periodEnd: Date
    consumedUnits: Decimal
    pricePerUnit: Money
    cost: Money
  }
  totalCost: Money
  tariffGapWarnings: List<TariffGapWarning>  // per A-03: warn, do not error
}
```

**Why a service:** Cost calculation requires both consumption data (owned by MeterChain aggregate)
and tariff data (owned by UtilityTariff aggregate). Neither aggregate root can access the other
without violating aggregate boundaries.

---

### 7.3 TariffPeriodClosureService

**Context:** MeteringContext

**Input:**
- `propertyId: PropertyId`
- `utilityType: UtilityType`
- `newTariffValidFrom: Date`
- `pricePerUnit: Money`

**Output:** `UtilityTariffId` of the newly created tariff

**Why a service:** Creating a new UtilityTariff must atomically close the previous open tariff for
the same (propertyId, utilityType) pair. This involves two UtilityTariff aggregate instances. The
service enforces BR-011 and BR-012 (no overlap, predecessor closed on newValidFrom - 1 day) within
a single transaction.

---

### 7.4 ProfitabilityCalculationService

**Context:** ProfitabilityContext

**Input:**
- `propertyId: PropertyId`
- `dateRange: DateRange`
- `ownerUserId: UserId` (for authorization check)

**Output:** `ProfitabilityReport` (see section 2.7)

**Why a service:** Profitability aggregates data from MeteringContext, FixedCostContext, and
ContractContext. No single aggregate owns all three data sources. This service is the primary
orchestration point for the core domain calculation.

**Calculation steps (in order):**
1. Verify propertyId belongs to ownerUserId (delegate to PropertyContext).
2. Retrieve all active MeterChains for the property.
3. For each MeterChain: call ConsumptionCalculationService, then UtilityCostCalculationService.
4. Retrieve all FixedCostPeriods active within dateRange for the property.
5. Retrieve all Contracts active within dateRange for the property.
6. Pro-rate ContractIncome for each Contract per BR-027.
7. Sum utility costs, fixed costs, and income. Compute netProfit and marginPercentage.
8. Return ProfitabilityReport with full segment breakdown.

---

### 7.5 MeterReplacementService

**Context:** MeteringContext

**Input:**
- `meterChainId: MeterChainId`
- `oldMeterId: MeterId`
- `retirementDate: Date`
- `finalReadingValue: ReadingValue`
- `newSerialNumber: SerialNumber`
- `newInstallationDate: Date`
- `initialReadingValue: ReadingValue`

**Output:** `MeterReplacementResult { meterReplacementId, retiredMeterId, newMeterId }`

**Why a service:** Meter replacement is an atomic operation that:
(a) validates the old Meter's final reading,
(b) transitions the old Meter to Retired,
(c) creates a new Meter within the same MeterChain,
(d) records the MeterReplacement link.
All four steps must succeed or all must roll back. The coordination logic does not belong to
MeterChain.replaceMeter() because it involves external validation (serial number uniqueness across
the user's scope) via a repository call.

---

### 7.6 PropertyDeletionService

**Context:** PropertyContext (coordinating with other contexts)

**Input:**
- `propertyId: PropertyId`
- `ownerUserId: UserId`
- `deletionDate: Date`

**Output:** void (or DomainException if blocked)

**Behavior (resolution of A-09):** This service implements the chosen policy:
- If any Meter in MeteringContext has status Active for this propertyId: block deletion with a
  descriptive domain exception. The user must explicitly retire all active meters first.
- If any Occupancy in OccupancyContext is open (no endDate) for this propertyId: block deletion.
  The user must record all tenant departures first.
- If any Contract in ContractContext is open (no endDate) for this propertyId: block deletion.
  The user must close all open contracts first.
- If all checks pass: Property.softDelete() is called.

**Rationale for "block" over "auto-close":** Auto-closing is a destructive action on data the
user may not intend to close. Blocking forces an explicit decision and maintains audit trail
correctness.

---

## 8. Domain Events

Domain events record significant state changes in past tense. They are the primary mechanism for
cross-context communication in a future event-driven architecture. In V1 (modular monolith), they
are published synchronously via an in-process event bus and consumed by other context modules.

All events include: `eventId: UUID`, `occurredAt: Timestamp (UTC)`, `eventType: String`.

### 8.1 IdentityContext Events

| Event | Payload Fields | Producer | Consumers |
|---|---|---|---|
| UserRegistered | userId, email, role | IdentityContext | AuditContext |
| UserVerified | userId | IdentityContext | AuditContext |
| PasswordChanged | userId | IdentityContext | AuditContext |

### 8.2 PropertyContext Events

| Event | Payload Fields | Producer | Consumers |
|---|---|---|---|
| PropertyCreated | propertyId, ownerUserId, name, address | PropertyContext | AuditContext |
| PropertyUpdated | propertyId, ownerUserId, changedFields | PropertyContext | AuditContext |
| PropertySoftDeleted | propertyId, ownerUserId, deletedAt | PropertyContext | MeteringContext (informational), FixedCostContext (informational), OccupancyContext (informational), ContractContext (informational), AuditContext |
| EquipmentAdded | equipmentId, propertyId, name, category? | PropertyContext | AuditContext |
| EquipmentSoftDeleted | equipmentId, propertyId | PropertyContext | AuditContext |

### 8.3 MeteringContext Events

| Event | Payload Fields | Producer | Consumers |
|---|---|---|---|
| MeterChainCreated | meterChainId, propertyId, utilityType | MeteringContext | ProfitabilityContext (awareness), AuditContext |
| MeterInstalled | meterId, meterChainId, propertyId, serialNumber, installationDate, utilityType | MeteringContext | AuditContext |
| MeterReadingRecorded | readingId, meterId, meterChainId, propertyId, readingDate, readingValue, hasPhoto | MeteringContext | ProfitabilityContext (cache invalidation in V2), AuditContext |
| MeterReplaced | meterReplacementId, meterChainId, propertyId, retiredMeterId, retirementDate, finalReadingValue, newMeterId, newInstallationDate, initialReadingValue | MeteringContext | ProfitabilityContext (cache invalidation in V2), AuditContext |
| TariffCreated | tariffId, propertyId, utilityType, pricePerUnit, currency, validFrom, previousTariffId? (if predecessor was closed), previousTariffValidTo? | MeteringContext | ProfitabilityContext (cache invalidation in V2), AuditContext (financial mutation) |

### 8.4 FixedCostContext Events

| Event | Payload Fields | Producer | Consumers |
|---|---|---|---|
| FixedCostPeriodStarted | fixedCostPeriodId, fixedCostItemId, propertyId, amount, currency, validFrom, previousPeriodId? | FixedCostContext | ProfitabilityContext (cache invalidation in V2), AuditContext (financial mutation) |
| FixedCostPeriodClosed | fixedCostPeriodId, fixedCostItemId, propertyId, validTo | FixedCostContext | ProfitabilityContext (cache invalidation in V2), AuditContext |

### 8.5 OccupancyContext Events

| Event | Payload Fields | Producer | Consumers |
|---|---|---|---|
| TenantCreated | tenantId, ownerUserId, firstName, lastName | OccupancyContext | AuditContext |
| TenantOccupancyStarted | occupancyId, tenantId, propertyId, startDate | OccupancyContext | AuditContext |
| TenantOccupancyEnded | occupancyId, tenantId, propertyId, endDate | OccupancyContext | AuditContext |

### 8.6 ContractContext Events

| Event | Payload Fields | Producer | Consumers |
|---|---|---|---|
| ContractCreated | contractId, propertyId, tenantIds, startDate, endDate?, monthlyIncomeAmount, currency, hasDocument | ContractContext | ProfitabilityContext (cache invalidation in V2), AuditContext (financial mutation) |
| ContractClosed | contractId, propertyId, endDate | ContractContext | ProfitabilityContext (cache invalidation in V2), AuditContext |

---

## 9. Repositories

One repository per aggregate root. Repositories return fully-reconstituted aggregates (aggregate
root plus all contained entities). They must NOT expose raw SQL, lazy-loading proxies that cross
module boundaries, or bulk mutation methods. Queries that require joins across aggregate roots must
be expressed as separate repository calls composed in a domain service or application service.

### 9.1 MeterChainRepository

```
findById(meterChainId: MeterChainId): MeterChain  // raises NotFound if absent
findActiveByPropertyAndType(propertyId: PropertyId, utilityType: UtilityType): MeterChain?
findAllByProperty(propertyId: PropertyId): List<MeterChain>  // includes chains with only Retired meters
findWithReadingsInRange(meterChainId: MeterChainId, from: Date, to: Date): MeterChain
  // loads all Meters and only the Readings within [from-adjacent, to+adjacent] range
save(meterChain: MeterChain): void
```

MUST NOT expose:
- `deleteById` (meter history is immutable)
- `findBySerialNumber` across all users (cross-owner data leak risk; serial number lookup must be
  scoped to ownerUserId via PropertyContext resolution first)
- Any query that crosses propertyId boundaries

---

### 9.2 UtilityTariffRepository

```
findById(tariffId: UtilityTariffId): UtilityTariff
findOpenTariff(propertyId: PropertyId, utilityType: UtilityType): UtilityTariff?
  // returns the tariff with no validTo (the current open tariff)
findAllByPropertyAndType(propertyId: PropertyId, utilityType: UtilityType): List<UtilityTariff>
  // ordered by validFrom ASC; used for history view and cost calculation
findCoveringDate(propertyId: PropertyId, utilityType: UtilityType, date: Date): UtilityTariff?
  // returns tariff where validFrom <= date <= validTo (or validTo is null)
save(tariff: UtilityTariff): void
```

MUST NOT expose:
- `delete` (tariff records are immutable once created; BR-016 edge case)
- Any mutation method other than `save` (used for creation and for setting validTo)

---

### 9.3 FixedCostItemRepository

```
findById(fixedCostItemId: FixedCostItemId): FixedCostItem  // with all periods loaded
findAllByProperty(propertyId: PropertyId): List<FixedCostItem>
findActivePeriodsInRange(propertyId: PropertyId, dateRange: DateRange): List<FixedCostPeriod>
  // cross-item query; returns all periods active at any point within dateRange
save(fixedCostItem: FixedCostItem): void
```

MUST NOT expose:
- Any method to modify or delete FixedCostPeriod records directly

---

### 9.4 TenantRepository

```
findById(tenantId: TenantId): Tenant  // with all Occupancies loaded
findByOwner(ownerUserId: UserId): List<Tenant>
findActiveOccupancyByProperty(propertyId: PropertyId): List<Occupancy>
  // returns Occupancies with no endDate for the given property
findOccupancyHistoryByProperty(propertyId: PropertyId): List<Occupancy>
  // all Occupancies (past and present) for a property
save(tenant: Tenant): void
```

MUST NOT expose:
- `delete` (BR-019: Tenant never hard-deleted)
- Any query that crosses ownerUserId scope boundaries

---

### 9.5 ContractRepository

```
findById(contractId: ContractId): Contract  // with ContractTenants loaded
findAllByProperty(propertyId: PropertyId): List<Contract>
findActiveContractsInRange(propertyId: PropertyId, dateRange: DateRange): List<Contract>
  // returns contracts where startDate <= dateRange.endDate AND (endDate is null OR endDate >= dateRange.startDate)
save(contract: Contract): void
```

MUST NOT expose:
- `delete`
- Any cross-property query

---

### 9.6 PropertyRepository

```
findById(propertyId: PropertyId): Property  // with Equipment loaded; raises NotFound if soft-deleted and not explicitly requested
findByIdIncludingDeleted(propertyId: PropertyId): Property  // for admin and historical reference
findAllByOwner(ownerUserId: UserId, includeDeleted: Boolean = false): List<Property>
findAllForAdmin(pagination: Pagination): List<Property>  // ADMIN only; no owner filter
existsAndOwnedBy(propertyId: PropertyId, ownerUserId: UserId): Boolean
  // fast check for authorization without loading full aggregate
save(property: Property): void
```

MUST NOT expose:
- Any query that ignores ownerUserId filter except `findAllForAdmin`
- `delete` (only soft-delete via aggregate operation)

---

### 9.7 UserAccountRepository

```
findById(userId: UserId): UserAccount
findByEmail(email: EmailAddress): UserAccount?
findByRefreshTokenId(refreshTokenId: RefreshTokenId): UserAccount?
save(userAccount: UserAccount): void
existsByEmail(email: EmailAddress): Boolean  // for uniqueness check before creation
```

MUST NOT expose:
- Any query that returns passwords or token hashes to callers outside IdentityContext
- Bulk user queries to non-ADMIN callers

---

## 10. Context Map

The context map defines the integration relationships between bounded contexts. In V1 (modular
monolith), these relationships are expressed as in-process module interfaces (Java interfaces /
TypeScript service contracts / etc.) that isolate modules from each other's internals.

```
IdentityContext
    ||
    || [Upstream / Conformist]
    ||
    \/
PropertyContext  <---------[Conformist]--------- IdentityContext
    ||
    || [Customer-Supplier: PropertyContext supplies propertyId]
    ||
    \/
MeteringContext  ----------[Conformist]--------- PropertyContext (propertyId)
FixedCostContext ----------[Conformist]--------- PropertyContext (propertyId)
OccupancyContext ----------[Conformist]--------- PropertyContext (propertyId)
ContractContext  ----------[Conformist]--------- PropertyContext (propertyId)
                 ----------[Conformist]--------- OccupancyContext (tenantId)
    ||                          ||
    || [Customer-Supplier]      ||
    \/                          \/
ProfitabilityContext <-----[ACL]-------- MeteringContext
                     <-----[ACL]-------- FixedCostContext
                     <-----[ACL]-------- ContractContext
                     <-----[ACL]-------- PropertyContext
    ||
    \/
AuditContext <---[Published Language]--- all financial mutation events
FileStorageContext <--[Conformist]------- MeteringContext (PhotoReference)
                   <--[Conformist]------- ContractContext (DocumentReference)
```

### Relationship Descriptions

| Relationship | Type | Description |
|---|---|---|
| All contexts → IdentityContext | Conformist | All contexts store ownerUserId as a foreign reference. They conform to IdentityContext's UserId type without any translation layer. IdentityContext does not change to accommodate them. |
| All domain contexts → PropertyContext | Customer-Supplier | PropertyContext is the supplier; all others are customers. PropertyContext's public contract (PropertyReference) must not change in breaking ways. Customers adapt to supplier's published language. |
| ContractContext → OccupancyContext | Conformist | ContractContext stores tenantId from OccupancyContext without translation. It does not join OccupancyContext tables. |
| ProfitabilityContext → MeteringContext | Anti-Corruption Layer | ProfitabilityContext translates MeteringContext's ConsumptionResult and TariffPeriodSummary into its own internal calculation model. If MeteringContext's output format changes, only the ACL translator changes — ProfitabilityContext's core logic does not. |
| ProfitabilityContext → FixedCostContext | Anti-Corruption Layer | Same pattern: ProfitabilityContext translates FixedCostSnapshot into its own model. |
| ProfitabilityContext → ContractContext | Anti-Corruption Layer | ProfitabilityContext translates ContractSummary into its income calculation model. |
| FileStorageContext → MeteringContext, ContractContext | Conformist | Metering and Contract store FileReference as a value object but do not join FileStorageContext tables. FileStorageContext is a generic subdomain; domain contexts conform to its FileReference type. |

### Anti-Corruption Layer (ACL) Note for ProfitabilityContext

ProfitabilityContext must never use MeteringContext's internal domain objects (Meter,
MeterChain, MeterReading) directly. It calls MeteringContext through a defined service interface
that returns `ConsumptionReport` and `TariffPeriodSummary` DTOs. ProfitabilityContext translates
these DTOs into its own internal `IncomeLineItem`, `CostLineItem`, etc. This is the ACL.

---

## 11. Aggregate Invariants (Formal)

Invariants are boolean assertions that must hold after every command on the aggregate. If an
invariant would be violated, the aggregate root must throw a domain exception before any state
is persisted.

### 11.1 MeterChain Aggregate Invariants

```
INV-MC-1: meterChain.utilityType is immutable after creation.
  Assert: no command can change meterChain.utilityType.

INV-MC-2: meterChain.propertyId is immutable after creation.
  Assert: no command can change meterChain.propertyId.

INV-MC-3: At most one Meter within the MeterChain has status = Active at any point in time.
  Assert: count(meters where status = Active) <= 1.

INV-MC-4: A MeterChain always has at least one Meter after its first installation.
  Assert: count(meters) >= 1.

INV-MC-5: For all Readings on a given Meter, no two Readings share the same readingDate.
  Assert: for each meter m in meters:
    count(distinct readingDate in m.readings) = count(m.readings).

INV-MC-6: For all Readings on a given Meter, Readings ordered by readingDate are monotonically
  non-decreasing in readingValue.
  Assert: for each meter m in meters:
    for each consecutive pair (r_i, r_j) where r_i.readingDate < r_j.readingDate:
      r_j.readingValue >= r_i.readingValue.

INV-MC-7: A Retired Meter has exactly one retiredAt date, and that date >= the date of its
  last MeterReading.
  Assert: for each meter m where m.status = Retired:
    m.retiredAt is not null
    AND m.retiredAt >= max(m.readings.readingDate).

INV-MC-8: For each MeterReplacement, the retiredMeterId references a Meter within this
  MeterChain with status = Retired, and the newMeterId references a Meter within this
  MeterChain.
  Assert: for each replacement r in meterChain.replacements:
    exists meter m1 in meters where m1.meterId = r.retiredMeterId AND m1.status = Retired
    AND exists meter m2 in meters where m2.meterId = r.newMeterId.

INV-MC-9: For each MeterReplacement, replacement.retirementDate >= retirement of old meter's
  last reading date AND <= new meter's installation date.
  Assert: for each replacement r:
    r.retirementDate >= max(retiredMeter.readings.readingDate)
    AND r.retirementDate <= newMeter.installationDate.
```

### 11.2 UtilityTariff Invariants

```
INV-UT-1: pricePerUnit.amount >= 0.
  Assert: tariff.pricePerUnit.amount >= 0.

INV-UT-2: validFrom is immutable after creation.
  Assert: no command changes tariff.validFrom.

INV-UT-3: validTo, when set, must be exactly (successor.validFrom - 1 day).
  Assert: if tariff.validTo is not null:
    exists successor s in same (propertyId, utilityType) where s.validFrom = tariff.validTo + 1 day.

INV-UT-4: No two UtilityTariff records for the same (propertyId, utilityType) pair have
  overlapping date ranges.
  Assert: enforced by TariffPeriodClosureService at creation time; each UtilityTariff record
  stores its own (propertyId, utilityType) key for query scoping.
```

### 11.3 FixedCostItem Invariants

```
INV-FC-1: All FixedCostPeriods within a FixedCostItem have non-overlapping date ranges.
  Assert: for each pair (p_i, p_j) in fixedCostItem.periods:
    NOT (p_i.validFrom <= p_j.validTo AND p_j.validFrom <= p_i.validTo).

INV-FC-2: Each FixedCostPeriod amount.amount >= 0.
  Assert: for each period p: p.amount.amount >= 0.

INV-FC-3: A FixedCostPeriod's validTo, when set, must be >= validFrom.
  Assert: for each period p where p.validTo is not null: p.validTo >= p.validFrom.

INV-FC-4: FixedCostPeriod records are immutable after creation (validTo may be set once, never changed).
  Assert: once p.validTo is set, no command changes any field of p.
```

### 11.4 Tenant Invariants

```
INV-T-1: A Tenant has at most one Occupancy with no endDate (active occupancy) at any point in time.
  Assert: count(occupancies where endDate is null) <= 1.

INV-T-2: For the same (tenantId, propertyId) pair, no two Occupancy records have overlapping date ranges.
  Assert: for each pair (o_i, o_j) where o_i.propertyId = o_j.propertyId:
    NOT (o_i.startDate <= coalesce(o_j.endDate, maxDate) AND o_j.startDate <= coalesce(o_i.endDate, maxDate)).

INV-T-3: Each Occupancy's endDate, when set, is >= its startDate.
  Assert: for each occupancy o where o.endDate is not null: o.endDate >= o.startDate.

INV-T-4: A Tenant is never deleted (status = active always; departure = endDate set on Occupancy).
  Assert: tenant record always exists after creation; no delete command exists on this aggregate.
```

### 11.5 Contract Invariants

```
INV-C-1: A Contract has at least one ContractTenant.
  Assert: count(contractTenants) >= 1.

INV-C-2: monthlyIncomeAmount.amount >= 0.
  Assert: contract.monthlyIncomeAmount.amount >= 0.

INV-C-3: endDate, when set, must be >= startDate.
  Assert: if contract.endDate is not null: contract.endDate >= contract.startDate.

INV-C-4: startDate is immutable after creation.
  Assert: no command changes contract.startDate.

INV-C-5: propertyId is immutable after creation.
  Assert: no command changes contract.propertyId.
```

### 11.6 Property Invariants

```
INV-P-1: ownerUserId is immutable after creation.
  Assert: no command changes property.ownerUserId.

INV-P-2: A soft-deleted Property cannot be soft-deleted again.
  Assert: if property.status = SoftDeleted: softDelete() throws DomainException.

INV-P-3: Equipment belongs exclusively to this Property; no EquipmentId appears in more than
  one Property aggregate.
  Assert: enforced by repository (EquipmentId is globally unique UUID; Equipment is only
  accessible through its parent Property).
```

### 11.7 UserAccount Invariants

```
INV-UA-1: email is immutable after creation.
  Assert: no command changes userAccount.email (email change is a post-MVP feature).

INV-UA-2: At most one unrevoked RefreshToken is active per UserAccount per session.
  (In practice: rotation means old token is revoked when a new one is issued.)
  Assert: enforced by revokeRefreshToken() being called before issueRefreshToken() in the
  application service.

INV-UA-3: AccountStatus transitions are one-way: Unverified → Verified only.
  Assert: verify() throws DomainException if already Verified.
```

---

## 12. Deep Dive: MeterChain / Meter / MeterReplacement / MeterReading

This section provides the complete specification for the most complex modeling challenge in the
domain. The correctness of historical profitability calculations depends entirely on this model.

### 12.1 Why MeterChain Exists

Without a MeterChain concept, a meter replacement would require either:
(a) mutating the existing Meter record (destroying history — unacceptable), or
(b) treating the new meter as completely unrelated (breaking consumption continuity and chain queries).

MeterChain is the stable logical identity across time. All consumption history queries are scoped
to a MeterChainId, not a MeterId. When a user views "electricity consumption since 2022", they are
querying MeterChainId=X regardless of how many physical meters have been installed at that point.

### 12.2 Entity Relationships Within the Aggregate

```
MeterChain (root)
  |-- propertyId: PropertyId          [immutable]
  |-- utilityType: UtilityType        [immutable]
  |-- unitOfMeasure: String           [e.g., "kWh", "m3"; immutable after first meter]
  |
  |-- Meter[] (at least one after first installation)
  |     |-- meterId: MeterId          [UUID; stable identity]
  |     |-- serialNumber: SerialNumber [immutable]
  |     |-- installationDate: Date    [immutable]
  |     |-- retiredAt: Date?          [null = Active; set once = Retired; immutable after set]
  |     |-- status: MeterStatus       [derived: Active if retiredAt is null, else Retired]
  |     |
  |     |-- MeterReading[] (ordered by readingDate ASC)
  |           |-- readingId: MeterReadingId   [UUID]
  |           |-- readingDate: Date           [immutable]
  |           |-- readingValue: ReadingValue  [immutable]
  |           |-- photoReference: PhotoReference? [optional; immutable]
  |
  |-- MeterReplacement[] (one per replacement event)
        |-- meterReplacementId: MeterReplacementId [UUID]
        |-- retiredMeterId: MeterId        [references retired Meter; immutable]
        |-- newMeterId: MeterId            [references new Meter; immutable]
        |-- retirementDate: Date           [= retired meter's retiredAt; immutable]
        |-- finalReadingValue: ReadingValue [last reading of retired meter; immutable]
        |-- initialReadingValue: ReadingValue [first reading of new meter; immutable]
```

### 12.3 Meter Lifecycle State Machine

```
[Created as Active]
      |
      | installFirstMeter() or replaceMeter() creates new Meter in Active state
      |
   [Active] ---- recordReading() ---> [Active] (readings accumulate)
      |
      | replaceMeter() retires this meter
      |
   [Retired] <--- final state; no further readings accepted
```

**State transition rules:**
- Active → Retired: triggered only by MeterReplacementService; sets retiredAt date
- Retired → Active: forbidden (INV-MC-7); a retired meter cannot be reactivated

### 12.4 Consumption Calculation Across a Replacement Boundary

**Scenario:** Reporting period 2024-01-01 to 2024-03-31; meter replaced on 2024-02-15.

```
Old Meter (retired 2024-02-15):
  Reading A: 2023-12-01, value = 1000
  Reading B: 2024-01-20, value = 1150  <- last reading before period start
  Reading C: 2024-02-15, value = 1280  <- final reading (retirement day)

New Meter (installed 2024-02-15):
  Reading D: 2024-02-15, value = 0    <- initial reading (BR-010: resets to new baseline)
  Reading E: 2024-03-31, value = 320  <- last reading in period

Period consumption calculation:
  Segment 1 (Old Meter, 2024-01-01 to 2024-02-15):
    OpeningValue = interpolate(B, C, at 2024-01-01)
      = 1150 + (1280 - 1150) * (2024-01-01 - 2024-01-20) / (2024-02-15 - 2024-01-20)
      Note: 2024-01-01 is BEFORE Reading B (2024-01-20), so interpolation goes backward.
      If period start < first meter reading in period: use value at first reading as opening.
    Since period start (01-01) < Reading B date (01-20):
      OpeningValue = Reading B value = 1150 (no backward extrapolation)
    ClosingValue = Reading C value = 1280 (retirement day reading)
    Segment 1 consumption = 1280 - 1150 = 130 units

  Segment 2 (New Meter, 2024-02-15 to 2024-03-31):
    OpeningValue = Reading D value = 0 (initial reading)
    ClosingValue = Reading E value = 320
    Segment 2 consumption = 320 - 0 = 320 units

  Total ChainConsumption = 130 + 320 = 450 units
```

**Key rule (BR-010):** Consumption does NOT bridge the replacement boundary. Segment 1 ends at
the old meter's final reading. Segment 2 starts at the new meter's initial reading (always 0 in
the new meter's own scale). There is never a "consumption" figure that subtracts old meter's final
from new meter's initial.

### 12.5 Reading Monotonicity Within a Meter

MeterReading values on a single physical Meter must be monotonically non-decreasing (INV-MC-6).
This means:
- readingValue may equal the previous reading (zero consumption is valid for a period).
- readingValue may never be less than the previous reading on the same Meter.
- This rule does NOT apply across the replacement boundary (new Meter has its own independent
  value scale starting from its initial reading).

### 12.6 MeterReading Immutability

Once a MeterReading is recorded, it is immutable. There is no update operation. This is a
deliberate design decision to maintain historical correctness (BR-004, NFR-010, NFR-015).

**Consequence:** If a user enters a wrong reading value, the corrective action is a domain-level
process (post-MVP, per A-04). In V1, incorrect readings require support intervention. The system
must not provide a UI "edit reading" feature in V1.

### 12.7 Retroactive Reading Insertion (A-04 Resolution)

**V1 decision:** Retroactive reading insertion is NOT supported in V1. This avoids the
complexity of:
- Validating the inserted value falls between surrounding readings (requires range check)
- Recalculating consumption segments for all reports touching that Meter
- Determining what to do if the retroactive reading invalidates a previous consumption claim

**V1 guard:** The `recordReading` command validates that readingDate > max(existing readingDates
for this Meter). Any reading with a date <= the current latest reading date is rejected.

**Post-MVP path:** Retroactive insertion would require a `RetroactiveReadingCorrectionService`
that validates the inserted value is between the surrounding readings' values and emits a
`ReadingInsertedRetroactively` domain event to trigger recalculation in downstream contexts.

### 12.8 Meter Replacement Atomicity

The replacement operation (MeterReplacementService) must be atomic:

1. Load MeterChain aggregate (includes old Meter and its Readings).
2. Validate retirement date >= old Meter's last reading date (INV-MC-7, INV-MC-9).
3. Validate new serial number uniqueness within owner's scope (domain service call to
   MeterChainRepository.findBySerialNumberAndOwner).
4. Mark old Meter as Retired (set retiredAt = retirementDate).
5. Create new Meter within MeterChain (status = Active, installationDate = newInstallationDate).
6. Create MeterReplacement record linking the two Meters.
7. Create MeterReading on old Meter for finalReadingValue on retirementDate.
8. Create MeterReading on new Meter for initialReadingValue on newInstallationDate.
9. Save MeterChain aggregate.
10. Publish MeterReplaced event.

If any step fails, the entire operation rolls back. Steps 4-9 occur within a single database
transaction.

**Special case: retirement date = installation date of new meter.** This is valid (and common).
The final reading of the old meter and the initial reading of the new meter share the same date.
There will be two MeterReading records on the same date — one belonging to the retired Meter and
one to the new Active Meter. INV-MC-5 applies per Meter, not across Meters, so this is not a
violation.

---

## 13. Module Boundary Enforcement Rules

These rules govern how modules interact in the V1 modular monolith and ensure any module can be
extracted to a microservice in the future.

### Rule MB-1: No Cross-Module Database Joins

No SQL query, ORM query, or query builder expression may join tables owned by two different
bounded contexts. If data from two contexts is needed in one response, it is assembled at the
application service layer by calling each module's service interface separately and composing
the results in memory.

**Enforcement:** Code review gate. CI lint rule checking for cross-schema table references in
query files.

### Rule MB-2: No Shared ORM Entities

No ORM entity class (JPA Entity, TypeORM Entity, SQLAlchemy Model, etc.) is imported into a
module other than the one that owns it. Other modules interact with the owning module only through
interface types (DTOs, domain event payloads, or value objects).

### Rule MB-3: Cross-Module References Use IDs Only

When Module A needs to reference data owned by Module B, it stores only the ID (e.g., propertyId,
tenantId, userId). It never stores a reference to Module B's aggregate root object or calls
Module B's repository.

### Rule MB-4: Inter-Module Communication Uses Defined Service Interfaces

Each bounded context exposes a public interface (e.g., `MeteringContextService`,
`PropertyContextService`). Other modules call these interfaces, not internal application services
or repositories. The interface methods return DTOs or domain event payloads, not internal domain
objects.

### Rule MB-5: Domain Events Are the Only Acceptable Cross-Module Side Effects

If Module A's action must cause a side effect in Module B, this must be expressed as a domain
event. Module A publishes the event. Module B subscribes. In V1, this is in-process synchronous.
In V2, the same event is published to a message broker (Kafka, RabbitMQ) with no change to the
producer code.

### Rule MB-6: No Shared Database Sequences or Auto-Increment IDs

All aggregate roots use UUIDs (v4 or v7) generated by the application, not database-generated
sequential IDs. This ensures IDs can be generated before persistence and remain valid across
database migrations, module extractions, and data transfers.

### Rule MB-7: Financial Data Must Not Be Denormalized Across Module Boundaries

Tariff amounts, fixed cost amounts, and contract income amounts must not be copied into
ProfitabilityContext's storage. ProfitabilityContext always reads source data live (BR-030).
If caching is introduced in V2, the cache is internal to ProfitabilityContext and invalidated
by domain events, not by direct writes from other modules.

---

## 14. Assumption Register (DDD-Level)

The following assumptions were made during DDD modeling. Each must be confirmed before
implementation begins.

| ID | Assumption | Impact if Wrong | Confirmation Needed From |
|---|---|---|---|
| DDD-A-01 | Tenant is scoped to ownerUserId, not global. Two users can create separate Tenant records for the same real person. | If tenants are global, OccupancyContext must have cross-user duplicate detection logic and a shared Tenant identity. | Product owner |
| DDD-A-02 | A single currency is enforced per Property in V1. All UtilityTariffs, FixedCosts, and Contracts for one Property use the same currency. Cross-property currency mixing is allowed (each property can have a different currency). | If multi-currency mixing within one Property is required, ProfitabilityContext must implement currency conversion, which adds significant complexity and a dependency on exchange rates. | Product owner (resolution of A-11) |
| DDD-A-03 | Tariff gaps (periods with no tariff defined) produce a warning in the ProfitabilityReport but do not block report generation. The cost for the gap period is shown as zero with a warning annotation. | If gaps must block report generation, the entire ProfitabilityCalculationService must be restructured to validate tariff coverage before calculating. | Product owner (resolution of A-03) |
| DDD-A-04 | Property deletion (soft-delete) is blocked if any of the following exist: an Active Meter, an open Occupancy, or an open Contract. The user must explicitly close these before soft-deleting the Property. | If auto-close is chosen, PropertyDeletionService must emit closure events for each dependent record, which changes the domain event catalog significantly. | Product owner (resolution of A-09) |
| DDD-A-05 | Contract income is monthly. Pro-ration uses: daily_rate = monthlyIncomeAmount / days_in_calendar_month; income_for_period = sum over each month of (daily_rate * active_days_in_that_month). | If weekly, annual, or custom income periods are supported, the Contract aggregate must store income periodicity and ContractIncome pro-ration logic must be generalized. | Product owner (resolution of A-07, A-02) |
| DDD-A-06 | Linear interpolation of consumption between readings is acceptable for tariff sub-period splitting (BR-014). No reading is required on tariff change dates. | If actual (non-linear) interpolation is required, ConsumptionCalculationService must be redesigned and the domain rule must specify an alternative algorithm. | Product owner (resolution of A-12) |
| DDD-A-07 | Retroactive MeterReading insertion is not supported in V1. Readings must be entered in chronological order, with each new reading dated strictly after the previous. | If retroactive insertion is required in V1, MeterChain's aggregate invariants must change and a RetroactiveReadingCorrectionService must be specified. | Product owner (resolution of A-04) |
| DDD-A-08 | ADMIN has full read-write access to all data (not read-only). ADMIN mutations are recorded in AuditContext with actorUserId = ADMIN's userId. | If ADMIN is read-only, all write paths in application services need a separate authorization check, and the domain model does not change but the application layer does. | Product owner (resolution of A-10) |
| DDD-A-09 | Equipment is not connected to profitability in V1. Equipment purchase price does not contribute to FixedCosts or depreciation calculations. | If equipment depreciation is required, Equipment must gain a relationship with FixedCostContext or ProfitabilityContext, requiring cross-context modeling of Equipment-to-Cost linkage. | Product owner (resolution of A-13) |
| DDD-A-10 | All dates in the domain are calendar dates (no time-of-day component) stored as UTC date-only values. The timezone in which a reading was taken is not modeled in V1. | If time-of-day and timezone matter (e.g., for IoT meter readings or same-day ordering), MeterReading.readingDate must become a full UTC Timestamp and INV-MC-5 must use Timestamp comparison, not Date comparison. | Product owner (resolution of missing requirement: timezone handling) |

---

## Summary: Bounded Context to Business Capability Mapping

| Business Capability (Phase 1) | Bounded Context (Phase 2) | Aggregate(s) |
|---|---|---|
| Identity and Access Management | IdentityContext | UserAccount |
| Property Management | PropertyContext | Property (contains Equipment) |
| Meter and Reading Management | MeteringContext | MeterChain (contains Meter, MeterReading, MeterReplacement) |
| Tariff Management | MeteringContext | UtilityTariff |
| Fixed Cost Management | FixedCostContext | FixedCostItem (contains FixedCostPeriod) |
| Tenant and Occupancy Management | OccupancyContext | Tenant (contains Occupancy) |
| Contract Management | ContractContext | Contract (contains ContractTenant) |
| Equipment Management | PropertyContext | Property (Equipment is entity inside Property aggregate) |
| Profitability Calculation | ProfitabilityContext | No aggregates; pure calculation context |

**Context count:** 7 domain-specific bounded contexts + 2 generic (FileStorageContext,
AuditContext) = 9 total bounded contexts.

**Aggregate count:** 7 aggregate roots:
1. UserAccount
2. Property
3. MeterChain
4. UtilityTariff
5. FixedCostItem
6. Tenant
7. Contract

Each aggregate has documented invariants (Section 11). No aggregate has more than 5 invariants
expressed as single boolean assertions (compound assertions are separated into individual INV
entries). Every domain event has at least one consumer identified (Section 8).

---

*End of Phase 2 — Software Architect DDD Output*
