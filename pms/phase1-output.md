# PMS Phase 1 — Problem Analyst Output

---

## Application Goal

The Property Management System (PMS) enables individual landlords and property managers to track their rental properties end-to-end: recording tenant occupancy, utility meter readings, fixed costs, and lease contracts in order to calculate accurate historical profitability per property. The primary beneficiary is the property owner (USER) who needs a single source of truth for whether each property is generating profit or loss at any point in time, even as tariffs, tenants, and meters change over time.

---

## Domain Glossary / Ubiquitous Language

| Term | Definition |
|---|---|
| Property | A physical rental unit (apartment, house, commercial space) owned and managed by a USER |
| Owner | The USER who created a Property and has exclusive access to it |
| Tenant | A person occupying a Property under a Contract |
| Occupancy | The time interval during which a Tenant is assigned to a Property (has a start date and optional end date) |
| Meter | A physical utility measuring device installed at a Property (electricity, gas, water, heat, etc.) |
| Meter Reading | A recorded measurement value taken from a Meter at a specific point in time, optionally with a photo |
| Consumption | The difference between two consecutive Meter Readings on the same logical meter chain |
| Meter Replacement | The act of retiring one physical Meter and installing a new one at the same logical measurement point, preserving continuity for consumption calculation |
| Meter Chain | The ordered sequence of physical Meters covering the same measurement point over time (used for historical consumption rollup) |
| Utility Type | The category of resource measured by a Meter (electricity, gas, cold water, hot water, heat, other) |
| Tariff | The price per unit of a Utility Type, valid for a specific date range |
| Tariff Period | A time interval during which a specific unit price applies; closed by the start of the next Tariff Period |
| Fixed Cost | A recurring charge associated with a Property (maintenance fee, insurance, property tax, building management fee, etc.) that does not depend on meter consumption |
| Fixed Cost Period | The date range during which a specific Fixed Cost amount is in effect |
| Contract | A formal agreement between an Owner and one or more Tenants defining occupancy dates and financial terms |
| Contract Income | The monetary amount the Owner receives from Tenants as defined in the Contract for a given period |
| Equipment | A physical asset (appliance, fixture, installation) belonging to a Property, tracked for inventory and maintenance purposes |
| Profitability | Net result per Property per period = Contract Income minus Utility Costs minus Fixed Costs |
| Utility Cost | Cost of consumption for a given Meter over a period, computed using time-weighted Tariff application |
| Billing Period | The user-defined or calendar interval used as the unit of profitability calculation |
| Modular Monolith | The target V1 architecture: all modules deployed as one process but with strict bounded-context boundaries enabling future extraction to microservices |

---

## User Roles

| Role | Can Do | Cannot Do |
|---|---|---|
| Guest | Register, log in, request password reset | Access any property data |
| USER (authenticated owner) | Create properties; manage all data belonging to their own properties (meters, readings, tenants, contracts, fixed costs, equipment); view profitability reports for their own properties | Access any property not created by them; manage other users; access admin functions |
| ADMIN | Read and write all properties across all users; manage user accounts | [ASSUMPTION:] Cannot impersonate users; audit log is read-only for ADMIN |

> [ASSUMPTION:] There is no "property manager" sub-role in MVP. A USER is always the owner.
>
> [ASSUMPTION:] A property can only have one owner (the creating USER). Shared ownership or delegation is post-MVP.

---

## Business Capabilities

1. Identity and Access Management (IAM)
2. Property Management
3. Meter and Reading Management
4. Tariff Management
5. Fixed Cost Management
6. Tenant and Occupancy Management
7. Contract Management
8. Equipment Management
9. Profitability Calculation

---

## Business Processes

### BP-01: User Registration and Authentication
1. GUEST submits email and password.
2. System validates email uniqueness and password strength.
3. System creates unverified account and sends verification email with token.
4. GUEST clicks verification link; System marks account as verified.
5. GUEST logs in with email and password.
6. System issues JWT access token (short-lived) and refresh token (long-lived).
7. All subsequent requests carry JWT in Authorization header.

### BP-02: Password Reset
1. USER submits email on forgot-password form.
2. System generates a one-time reset token (short TTL) and sends email.
3. USER clicks link and submits new password.
4. System validates token validity and expiry, updates password, invalidates token.
5. System invalidates all existing sessions for that user.

### BP-03: Add Property
1. USER provides property name, address, and optional description.
2. System creates Property record linked to USER as owner.
3. System emits PropertyCreated event.

### BP-04: Remove Property
1. USER requests property deletion.
2. System checks for active Tenants, open Contracts, and active Meters.
3. [AMBIGUITY: see Risks] System soft-deletes or hard-deletes the property.
4. System emits PropertyRemoved event.

### BP-05: Add Meter to Property
1. USER selects Property and provides: Utility Type, serial number, installation date, initial reading value, initial reading date, and unit of measure.
2. System validates serial number uniqueness within the USER's scope.
3. System creates Meter in active state, creates the first MeterReading from the initial reading.
4. System emits MeterAdded event.

### BP-06: Replace Meter
1. USER selects the active Meter to be retired and provides: retirement date, final reading value of the old meter, serial number of new meter, initial reading value of new meter, and installation date of new meter.
2. System validates retirement date >= last reading date on old meter.
3. System marks old Meter as retired (with retirement date and final reading).
4. System creates new Meter linked to the same logical measurement point (Meter Chain), with status active.
5. System emits MeterReplaced event carrying both old and new meter IDs.

### BP-07: Record Meter Reading
1. USER selects Meter and provides: reading date, reading value, and optional photo upload.
2. System validates reading value >= previous reading value for the same meter (unless meter was replaced — handled by BP-06).
3. System validates reading date > previous reading date.
4. System stores reading and photo reference.
5. System emits MeterReadingRecorded event.

### BP-08: Manage Tariffs
1. USER creates a Tariff entry for a Utility Type on a Property: unit price, currency, effective from date.
2. System closes the previous open Tariff for that Utility Type at (effective from date - 1 day).
3. System stores new Tariff with open end date.
4. System emits TariffChanged event.

### BP-09: Calculate Consumption for a Period
1. System receives request: Property, Meter Chain, start date, end date.
2. System retrieves all Readings within and adjacent to the requested period for all Meters in the chain.
3. System computes consumption segments, accounting for meter replacement boundaries.
4. System applies time-weighted Tariff pricing to each consumption segment.
5. System returns itemized consumption and cost per segment, rolled up to total cost.

### BP-10: Manage Fixed Costs
1. USER creates a Fixed Cost entry on a Property: name, category, amount, currency, effective from date.
2. System records a new Fixed Cost Period, closing the previous period for the same cost item.
3. To end a fixed cost entirely, USER sets an explicit end date (or marks as inactive).
4. System emits FixedCostChanged event.

### BP-11: Assign Tenant to Property
1. USER selects Property and provides: Tenant name, contact details, occupancy start date.
2. System validates no overlapping Occupancy for the same Tenant on the same Property.
3. System creates Tenant (if new) and creates Occupancy record.
4. System emits TenantAssigned event.

### BP-12: Remove Tenant from Property
1. USER records Tenant departure by setting occupancy end date.
2. System validates end date >= occupancy start date.
3. System closes Occupancy record; Tenant entity is preserved (not deleted).
4. System emits TenantDeparted event.

### BP-13: Manage Contracts
1. USER creates a Contract on a Property: associated Tenant(s), start date, end date (optional for open-ended), monthly (or periodic) income amount, currency, and uploads a contract document file.
2. System stores the file in object storage and records the reference.
3. System validates Contract start date <= Contract end date (if end date provided).
4. System emits ContractCreated event.

### BP-14: Calculate Property Profitability
1. USER requests profitability report for a Property over a date range.
2. System aggregates Contract Income for the period (pro-rated if contract spans outside the range).
3. System aggregates all Utility Costs across all Meter Chains using time-weighted tariffs.
4. System aggregates all Fixed Costs using their effective periods.
5. System returns: income, total utility cost, total fixed cost, net profit, margin percentage.
6. All figures are reproducible; changing a tariff retroactively updates historical calculations.

### BP-15: Manage Equipment
1. USER adds Equipment to a Property: name, category, purchase date, purchase price, serial number (optional), notes.
2. USER can update or soft-delete Equipment records.
3. Equipment records are preserved for history.

---

## Functional Requirements

| ID | Capability | Description | Acceptance Criteria |
|---|---|---|---|
| FR-001 | IAM | GUEST can register with email and password | Account created in unverified state; verification email sent; duplicate email rejected with 409 |
| FR-002 | IAM | GUEST can verify email via token link | Token valid for 24 hours; after verification account state = verified; token cannot be reused |
| FR-003 | IAM | USER can log in with email and password | Returns JWT access token (15-min TTL) and refresh token (7-day TTL); unverified account cannot log in |
| FR-004 | IAM | USER can refresh JWT using refresh token | New access token issued; refresh token rotated; old refresh token invalidated |
| FR-005 | IAM | USER can request password reset | Reset email sent if email exists (no user enumeration); token TTL = 1 hour |
| FR-006 | IAM | USER can reset password via token | Password updated; reset token invalidated; all sessions invalidated |
| FR-007 | IAM | ADMIN can list all users | Paginated list with email, role, created date, verified status |
| FR-008 | Property | USER can create a property | Property linked to USER as owner; name and address required; description optional |
| FR-009 | Property | USER can update property details | Name, address, description editable; owner cannot be changed |
| FR-010 | Property | USER can soft-delete a property | Property marked deleted; not returned in default lists; historical data preserved |
| FR-011 | Property | USER can list their own properties | Paginated; includes only active (non-deleted) properties by default; filter for deleted optional |
| FR-012 | Property | ADMIN can list all properties across all users | Paginated; includes owner USER id |
| FR-013 | Meter | USER can add a meter to a property they own | Requires: utility type, serial number, installation date, initial reading value, initial reading date, unit of measure |
| FR-014 | Meter | USER can view all meters for a property | Includes active and retired meters; status and dates visible |
| FR-015 | Meter | USER can replace a meter | Old meter retired with final reading; new meter created in same meter chain; both readings recorded atomically |
| FR-016 | Meter | USER can record a meter reading | Requires: meter ID, reading date, value; photo is optional; value must be >= last reading value |
| FR-017 | Meter | USER can attach a photo to a meter reading | Photo stored in object storage; reference stored in reading record; supported formats: JPEG, PNG, HEIC; max size 10MB |
| FR-018 | Meter | System calculates consumption between two readings | Consumption = reading_B.value - reading_A.value; handles meter chain boundaries |
| FR-019 | Tariff | USER can create a tariff for a utility type on a property | Requires: utility type, price per unit, currency, effective from date |
| FR-020 | Tariff | System applies correct tariff for any date in history | When multiple tariffs exist, system selects tariff whose period covers the target date |
| FR-021 | Tariff | USER can view tariff history for a utility type on a property | All tariff periods shown in chronological order with amounts and date ranges |
| FR-022 | Fixed Cost | USER can add a fixed cost to a property | Requires: name, category, amount, currency, effective from date |
| FR-023 | Fixed Cost | USER can update a fixed cost amount (creating a new period) | New period starts from specified date; previous period closed; old amount preserved in history |
| FR-024 | Fixed Cost | USER can deactivate a fixed cost | Fixed cost marked inactive with an end date; no longer included in future calculations |
| FR-025 | Fixed Cost | USER can view fixed cost history | All periods per cost item visible with amounts and date ranges |
| FR-026 | Tenant | USER can create a tenant | Requires: first name, last name; optional: email, phone |
| FR-027 | Tenant | USER can assign a tenant to a property with an occupancy start date | Tenant can be assigned to only one property at a time [ASSUMPTION] |
| FR-028 | Tenant | USER can record tenant departure by setting occupancy end date | Occupancy closed; tenant record preserved; prior history intact |
| FR-029 | Tenant | USER can view occupancy history for a property | All past and current occupancies listed with tenant details and dates |
| FR-030 | Contract | USER can create a contract for a property | Requires: tenant(s), start date, income amount, currency; end date optional; file upload optional |
| FR-031 | Contract | USER can upload a contract document | File stored in object storage; formats: PDF, DOCX, JPG, PNG; max 25MB |
| FR-032 | Contract | USER can view all contracts for a property | List includes active and expired contracts |
| FR-033 | Contract | USER can update contract details | Editable fields: end date, income amount, notes; start date and tenant cannot be changed post-creation [ASSUMPTION] |
| FR-034 | Profitability | USER can view profitability report for a property over a date range | Returns: income, utility costs (per meter chain), fixed costs (per item), net profit, margin |
| FR-035 | Profitability | Profitability calculation uses time-weighted tariffs | Consumption in each tariff period priced at that period's rate; no blended averaging |
| FR-036 | Profitability | Profitability calculation uses historical fixed cost periods | Fixed cost amount applied only for the dates that period was active |
| FR-037 | Profitability | Profitability calculation pro-rates contract income | If contract starts or ends within the reporting period, only the active portion is counted |
| FR-038 | Equipment | USER can add equipment to a property | Requires: name; optional: category, purchase date, purchase price, serial number, notes |
| FR-039 | Equipment | USER can update equipment details | All fields editable |
| FR-040 | Equipment | USER can soft-delete equipment | Equipment marked deleted; history preserved |
| FR-041 | Access Control | USER cannot access properties, meters, readings, contracts, tenants, or equipment of another USER | All data queries filtered by owner; 404 returned (not 403) to avoid data enumeration |
| FR-042 | Access Control | ADMIN can access all properties and associated data | No ownership filter applied for ADMIN role |

---

## Non-Functional Requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-001 | Performance | Profitability calculation for a single property over 12 months must return in < 2 seconds with up to 10 meters and 365 readings per meter |
| NFR-002 | Performance | List endpoints must respond in < 500ms at p95 for datasets up to 10,000 records |
| NFR-003 | Security | Passwords stored using bcrypt or Argon2 with minimum cost factor 12 |
| NFR-004 | Security | JWT signed with RS256 (asymmetric); private key never leaves the auth module |
| NFR-005 | Security | Refresh tokens stored as hashed values in the database (not plaintext) |
| NFR-006 | Security | All file uploads scanned for MIME type mismatch; content-type header not trusted |
| NFR-007 | Security | Rate limiting on auth endpoints: max 10 attempts per email per 15 minutes |
| NFR-008 | Availability | System targets 99.5% uptime in V1 (single-region deployment acceptable) |
| NFR-009 | Data Retention | Soft-deleted properties and their data retained for minimum 2 years |
| NFR-010 | Audit | All mutations to financial data (tariffs, fixed costs, contract amounts) recorded in an append-only audit log with: user ID, timestamp, before value, after value |
| NFR-011 | File Storage | Meter reading photos: max 10MB per file; Contract documents: max 25MB per file; total storage quota per USER not specified — [MISSING REQUIREMENT] |
| NFR-012 | Scalability | Modular monolith architecture must enforce module boundaries such that any module can be extracted to a separate service without cross-module database joins |
| NFR-013 | Scalability | No direct cross-module foreign keys in the database; cross-module references use IDs only and are resolved through service interfaces |
| NFR-014 | Internationalization | All monetary amounts stored with explicit currency code (ISO 4217); no implicit currency conversion in V1 |
| NFR-015 | Data Integrity | All profitability calculations are deterministic and reproducible: given the same input data, the same result is always returned |
| NFR-016 | Observability | Structured JSON logging on all requests; correlation ID propagated across module calls |

---

## Business Rules

| ID | Rule |
|---|---|
| BR-001 | A Property must have exactly one owner (USER). Ownership cannot be transferred in V1. |
| BR-002 | A Meter must belong to exactly one Property and cannot be moved between properties. |
| BR-003 | A Meter serial number must be unique within the scope of one USER's properties. [ASSUMPTION: global uniqueness not required] |
| BR-004 | A Meter Reading value must be greater than or equal to the previous Reading value on the same physical Meter. The only exception is Meter Replacement, handled via BP-06. |
| BR-005 | A Meter Reading date must be strictly greater than the previous Reading date on the same physical Meter. |
| BR-006 | A Meter can only be in one of two states: Active or Retired. A Retired Meter cannot receive new readings. |
| BR-007 | At most one Meter per Meter Chain may be in Active state at any time. |
| BR-008 | A Meter Chain must have at least one Meter at all times once created. |
| BR-009 | The retirement date of a Meter must be >= the date of its last recorded reading and <= the installation date of the replacement Meter. |
| BR-010 | Consumption between the last reading of an old Meter and the first reading of a new Meter in a Meter Chain is zero (the new Meter starts from its own zero baseline, not the old meter's cumulative total). |
| BR-011 | A Tariff is defined per (Property, Utility Type) pair. A new Tariff entry for the same pair closes the previous open-ended Tariff on (new effective date - 1 day). |
| BR-012 | Tariff periods for the same (Property, Utility Type) pair must not overlap. |
| BR-013 | A Tariff unit price must be >= 0. A price of 0 is valid (e.g., included utilities). |
| BR-014 | Utility cost for a consumption segment spanning multiple Tariff periods is calculated as the sum of (consumption_in_sub_period * tariff_price_for_sub_period) for each sub-period. Consumption within a sub-period is interpolated linearly between adjacent readings. |
| BR-015 | A Fixed Cost belongs to exactly one Property. |
| BR-016 | A Fixed Cost amount must be >= 0. |
| BR-017 | Fixed Cost Periods for the same cost item must not overlap. |
| BR-018 | A new Fixed Cost Period amount for an existing item is created by starting a new period; the old period is not modified (immutable history). |
| BR-019 | A Tenant entity is never hard-deleted. Removal from a property = closing the Occupancy record with an end date. |
| BR-020 | A Tenant may have at most one active Occupancy at any point in time. [ASSUMPTION: a tenant cannot occupy two properties simultaneously] |
| BR-021 | Occupancy periods for the same (Tenant, Property) pair must not overlap. |
| BR-022 | An Occupancy end date must be >= its start date. |
| BR-023 | A Contract must have a start date. End date is optional (open-ended contracts are valid). |
| BR-024 | A Contract end date, if provided, must be >= the Contract start date. |
| BR-025 | Contract income amount must be >= 0. An amount of 0 is valid (e.g., family arrangements). |
| BR-026 | A Contract must be associated with at least one Tenant and exactly one Property. |
| BR-027 | For profitability calculation, Contract Income for a period is pro-rated: daily_rate = monthly_amount / days_in_month; total = sum of daily_rate * active_days_in_period. [AMBIGUITY: see Risks — exact pro-ration method not specified] |
| BR-028 | Profitability = Contract Income - Utility Costs - Fixed Costs for the requested period. Positive = profit; negative = loss. |
| BR-029 | A property with no Contract in a given period has income = 0 for that period (not an error). |
| BR-030 | Changing a Tariff, Fixed Cost amount, or Contract amount retroactively must cause the profitability calculation to reflect the change immediately (no cached stale results in V1). |
| BR-031 | A USER can only see, create, modify, or delete data scoped to Properties they own. |
| BR-032 | Soft-deleted Properties remain in the database and maintain referential integrity but are excluded from default queries. |
| BR-033 | Equipment records belong to exactly one Property and cannot be moved between properties. |
| BR-034 | All monetary storage uses decimal precision of at least 2 decimal places; calculation intermediaries use at least 6 decimal places to avoid rounding accumulation. |

---

## Edge Cases

1. **Meter replaced on the same day a reading was recorded.** Which reading is the final reading of the old meter and which is the first reading of the new meter? Rule: the final reading of the old meter must be entered first (BP-06 captures it as part of the replacement transaction); the new meter's initial reading is the starting point of the new chain segment.

2. **Tariff changes on the same day as a Meter Reading.** The reading date boundary must consistently map to either the old or new tariff. Rule: [ASSUMPTION] the new tariff applies from the start of its effective date, so a reading on the effective date falls in the new tariff period.

3. **Two Meter Readings on the same date for the same meter.** BR-005 disallows this. System must reject with a descriptive error (not a generic 400).

4. **Meter has only one reading (the initial one) — consumption requested.** Consumption is 0 or undefined. System must return 0 consumption and 0 cost, not an error.

5. **Reporting period requested before any readings exist for a meter.** System returns 0 for that meter; does not error.

6. **Tariff gap: no tariff defined for a period when consumption occurred.** System must surface this explicitly as a data gap warning rather than silently returning 0 or erroring. [MISSING REQUIREMENT: how to handle tariff gaps]

7. **Fixed cost with no end date — how is it included in future periods?** Open-ended Fixed Cost Periods are included in all calculations from their start date forward until explicitly ended. This must be clearly documented.

8. **Tenant departs mid-month; new tenant arrives same day.** Both Occupancy records are valid. Profitability calculation accumulates income from both contracts proportionally for that month.

9. **Contract with no end date — property sold or use case changes.** USER must manually close the contract with an end date. No automatic closure. [ASSUMPTION]

10. **Multiple Contracts active simultaneously on the same property.** No business rule prevents this (e.g., multiple tenants on separate contracts). Income is summed for profitability. [ASSUMPTION: this is valid and intended]

11. **Meter reading photo upload succeeds but reading record save fails.** Orphaned file in object storage. System must use a transactional outbox or compensating delete to clean up orphaned files.

12. **Contract document replaced/updated.** Does the old document get deleted from storage? [MISSING REQUIREMENT: document versioning policy]

13. **USER account deleted (post-MVP).** What happens to their properties and data? Cascade-delete or transfer? [MISSING REQUIREMENT for V1 since user deletion is not in scope, but must be designed for]

14. **Retroactive Meter Reading inserted between two existing readings.** If user enters a reading dated between two already-recorded readings, consumption calculations for the existing adjacent readings change. System must recalculate. Validation: the retroactive reading value must be between the surrounding readings' values. [AMBIGUITY: is retroactive insertion allowed?]

15. **Reporting period spans a Meter Replacement.** System must split consumption calculation at the replacement date: old meter contributes from period start to retirement date; new meter contributes from installation date to period end. If there is a gap between retirement and installation, that gap has zero consumption.

16. **Meter with readings in a currency for which a tariff no longer exists.** If a tariff is deleted (not just ended), historical calculations referencing it break. Rule: Tariff records must be immutable once created; only closure (end date) is allowed, not deletion.

17. **USER enters a meter reading value lower than the previous reading (non-replacement scenario).** System must reject with a specific error message indicating the minimum acceptable value.

18. **Profitability requested for a single day.** Pro-rating must work correctly for a 1-day window. Fixed costs that are monthly amounts must be divided by days-in-month and multiplied by 1.

19. **Two tariff entries submitted for the same (Property, Utility Type) with the same effective date.** System must reject the second one as a conflict (BR-012, overlapping periods).

20. **Property soft-deleted while tenants have active occupancy.** System must either prevent deletion or automatically close all active occupancies with the deletion date. [AMBIGUITY: policy not specified]

---

## Risks and Ambiguities

| # | Ambiguity | Impact if Wrong | Clarification Needed |
|---|---|---|---|
| A-01 | Property deletion: hard delete vs. soft delete | Hard delete destroys billing history, which breaks audit requirements. Soft delete is assumed. | Confirm: is property data retained after owner-initiated deletion? For how long? |
| A-02 | Pro-ration method for contract income | If monthly income is not evenly divisible by days, different methods yield different totals. Using calendar-day pro-ration vs. 30-day month vs. actual days-in-month affects financial accuracy. | Specify exact pro-ration formula. Recommended: actual calendar days in period / actual days in month. |
| A-03 | Tariff gap handling (no tariff defined for a date) | Silently returning 0 cost makes properties look more profitable than they are. Raising an error blocks reporting. | Should the system block report generation or produce a warning + partial result when a tariff gap exists? |
| A-04 | Retroactive meter reading insertion | Allowing it changes historical consumption silently; blocking it reduces data correction capability. | Is retroactive reading insertion allowed? If yes, what validation applies? |
| A-05 | Tenant uniqueness scope | Is a Tenant entity scoped to one USER (private) or global (a tenant could appear in multiple users' properties)? | Confirm tenant entity ownership model. Recommended: tenant is scoped to the owning USER. |
| A-06 | Multiple active contracts on same property | The requirements do not prohibit this. Allowing it is complex for profitability (income stacking). | Can a property have multiple simultaneously active contracts? |
| A-07 | Contract income periodicity | Requirements say "contract financial amounts" without specifying if income is monthly, weekly, lump sum, or per-period. | Is contract income always monthly? Or does the system need to support weekly/annual/custom periods? [ASSUMPTION: monthly for V1] |
| A-08 | Meter serial number uniqueness scope | Global uniqueness (across all users) vs. per-user uniqueness vs. per-property uniqueness has different implementation and UX consequences. | What is the scope of meter serial number uniqueness? |
| A-09 | Property deletion with active tenants/meters | No rule specified for what happens to dependent records. | Should property deletion be blocked if active tenants or active meters exist? Or should deletion auto-close them? |
| A-10 | ADMIN write access | Requirements state ADMIN can access all properties, but "access" is ambiguous — read-only vs. full CRUD. | Can ADMIN modify or delete data on any property, or is ADMIN read-only? |
| A-11 | Multi-currency support | Requirements mention "contract financial amounts" and "tariff prices" without specifying if a single property can mix currencies. | Is a single currency enforced per property? Per user? Or is multi-currency mixing allowed within one property's calculations? |
| A-12 | Linear interpolation for consumption in tariff sub-periods | BR-014 assumes linear interpolation of consumption between readings when a tariff change falls between readings. This is standard but may not match actual metered consumption. | Confirm linear interpolation is acceptable. Alternative: require reading on tariff change date. |
| A-13 | Equipment role in profitability | Requirements list Equipment as a capability but do not connect it to profitability (e.g., depreciation). | Should equipment purchase price contribute to property cost calculations, either as a one-time cost or depreciation? |
| A-14 | Notification/email system scope | Verification email and password reset email are required. No other notifications specified. | Are there other email notifications required (e.g., contract expiry reminder, meter reading due)? |
| A-15 | File deletion policy for contract documents | When a contract is updated or deleted, is the associated uploaded document deleted from storage? | Define the document retention policy for contract files. |

---

## Missing Requirements

The following items are not specified in the requirements and must be decided before implementation begins.

1. **Storage quota per USER.** No limit specified for total photo or document storage. A quota must be defined or costs will be unbounded.
2. **Pagination defaults and maximums.** List endpoints need default page size (recommended: 20) and maximum page size (recommended: 100).
3. **Supported currencies.** Is the system single-currency (one currency system-wide), per-user, or fully multi-currency with mixing?
4. **Tax / VAT handling.** Are contract income amounts and utility costs inclusive or exclusive of tax? Is tax calculated or just stored?
5. **Email sending infrastructure.** No email provider specified. Required for verification and password reset.
6. **Object storage provider.** No provider specified (S3, GCS, Azure Blob, etc.). Required for photos and documents.
7. **Contract income periodicity.** Monthly assumed but not stated.
8. **Meter reading reminder or scheduling.** No requirement for prompting users to submit readings.
9. **Report export format.** Can users export profitability reports to PDF/CSV? Not specified.
10. **User account deletion.** No requirement for USER self-deletion or ADMIN-initiated user deletion. Must be designed for GDPR compliance.
11. **GDPR / data privacy compliance.** Personal data (tenant names, emails, phone numbers) must have a defined retention and deletion policy.
12. **Audit log access.** Who can read the audit log? ADMIN only? The property USER? Not specified.
13. **Concurrency control.** If two sessions submit a meter reading for the same meter simultaneously, which wins? Optimistic locking strategy not defined.
14. **Timezone handling.** Are reading dates stored as UTC or local time? Do reports respect the user's timezone?
15. **Maximum readings per meter / meters per property.** No cardinality limits defined. Required for NFR-001 performance guarantees.

---

## MVP Scope (V1 — Target: 3 months, 2 senior developers)

The following functional requirements ship in V1. Everything else is deferred.

- [x] FR-001 — User registration
- [x] FR-002 — Email verification
- [x] FR-003 — User login with JWT
- [x] FR-004 — JWT refresh
- [x] FR-005 — Forgot password
- [x] FR-006 — Password reset
- [x] FR-008 — Create property
- [x] FR-009 — Update property details
- [x] FR-010 — Soft-delete property
- [x] FR-011 — List user's properties
- [x] FR-013 — Add meter to property
- [x] FR-014 — View meters for property
- [x] FR-015 — Replace meter
- [x] FR-016 — Record meter reading
- [x] FR-017 — Attach photo to reading
- [x] FR-018 — Consumption calculation
- [x] FR-019 — Create tariff
- [x] FR-020 — Time-correct tariff application
- [x] FR-021 — Tariff history view
- [x] FR-022 — Add fixed cost
- [x] FR-023 — Update fixed cost (new period)
- [x] FR-024 — Deactivate fixed cost
- [x] FR-025 — Fixed cost history view
- [x] FR-026 — Create tenant
- [x] FR-027 — Assign tenant to property
- [x] FR-028 — Record tenant departure
- [x] FR-029 — Occupancy history view
- [x] FR-030 — Create contract
- [x] FR-031 — Upload contract document
- [x] FR-032 — View contracts for property
- [x] FR-034 — Profitability report
- [x] FR-035 — Time-weighted tariff in profitability
- [x] FR-036 — Historical fixed costs in profitability
- [x] FR-037 — Pro-rated contract income in profitability
- [x] FR-038 — Add equipment
- [x] FR-039 — Update equipment
- [x] FR-040 — Soft-delete equipment
- [x] FR-041 — USER access control (ownership filter)
- [x] FR-042 — ADMIN access to all properties

**Deferred from MVP:**
- FR-007 (ADMIN user list) — low priority; ADMIN can use DB access initially
- FR-012 (ADMIN property list endpoint) — deferred; ADMIN scope may come after user-facing features stable
- FR-033 (Contract amendment) — deferred; contracts can be recreated if needed in V1

---

## Post-MVP Scope

Items below are explicitly out of V1 scope, ranked by estimated business value.

1. **Contract amendment / update** (FR-033) — high value, straightforward to add in V2
2. **ADMIN management UI** (FR-007, FR-012) — needed for operational support
3. **Report export to PDF/CSV** — commonly requested by landlords for accounting
4. **Email notifications** — contract expiry reminders, reading due dates
5. **Equipment depreciation in profitability** — connects Equipment module to financial calculations
6. **Multi-currency support within a property** — required for international landlords
7. **Shared property ownership / delegation** — enabling property managers distinct from owners
8. **Bulk meter reading import (CSV/IoT)** — reduces manual data entry at scale
9. **Mobile application** — field-use for meter reading photo capture
10. **Automated meter reading via API / smart meters** — IoT integration
11. **GDPR data export and deletion workflow** — compliance requirement before EU public launch
12. **Retroactive reading insertion** — data correction capability (depends on resolution of A-04)
13. **Storage quota management and billing** — required before public SaaS launch
14. **Timezone-aware reporting** — important for users across multiple timezones
15. **Concurrency control / optimistic locking** — needed at scale before high-traffic usage
