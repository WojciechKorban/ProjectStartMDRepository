# PMS Phase 7 — Financial Calculation Model

**Document version:** 1.0
**Date:** 2026-03-16
**Based on:** Phase 1 (Problem Analyst), Phase 2 (DDD), Phase 3 (Backend Architecture), Phase 4 (Database Schema), Phase 5 (Security Model), Phase 6 (Event-Driven)
**Author role:** Backend Architect (Financial Calculation Model)
**Runtime:** Java 21 + Spring Boot 3.3+ + PostgreSQL 16

---

## Table of Contents

1. [Precision and Rounding Rules](#1-precision-and-rounding-rules)
2. [Consumption Calculation Logic](#2-consumption-calculation-logic)
   - 2.1 Single Meter, Single Period
   - 2.2 Linear Interpolation
   - 2.3 Meter Replacement Continuity
   - 2.4 Gap Detection
3. [Tariff Splitting Logic](#3-tariff-splitting-logic)
   - 3.1 Date Range Intersection Algorithm
   - 3.2 Tariff Gap Handling
   - 3.3 Java Implementation
4. [Fixed Cost Pro-ration](#4-fixed-cost-pro-ration)
   - 4.1 Formula and Worked Example
   - 4.2 Multiple Fixed Cost Items
5. [Contract Income Pro-ration](#5-contract-income-pro-ration)
   - 5.1 Single Contract, Partial Month
   - 5.2 Contract Spanning Multiple Months
   - 5.3 Multiple Simultaneous Contracts
6. [Complete Profit Formula](#6-complete-profit-formula)
   - 6.1 Formula Definition
   - 6.2 Worked Complete Example
   - 6.3 ProfitabilityCalculationService Implementation
7. [Missing Readings — INCOMPLETE_DATA](#7-missing-readings--incomplete_data)
   - 7.1 Detection Rules
   - 7.2 DataQuality Enum
   - 7.3 Never Return Silent Zero
   - 7.4 ConsumptionSegment Record
8. [Corrected Readings](#8-corrected-readings)
   - 8.1 Correction Model
   - 8.2 Recalculation Trigger
   - 8.3 Snapshot Invalidation Scope
9. [Historical Recalculation Strategy](#9-historical-recalculation-strategy)
   - 9.1 Events That Trigger Recalculation
   - 9.2 Stale Snapshot Strategy (V1)
   - 9.3 Snapshot as Audit Trail (V2)
   - 9.4 ShedLock per Property
10. [ProfitabilitySnapshot Persistence](#10-profitabilitysnapshot-persistence)
    - 10.1 Snapshot Entity
    - 10.2 CalculationInputs JSONB Structure
    - 10.3 Enhanced Schema DDL
11. [API Response Structure](#11-api-response-structure)

---

## 1. Precision and Rounding Rules

### 1.1 Precision Contract Table

Every numeric value in the system has an explicit Java type, storage scale, calculation scale, and rounding mode. Deviating from this table is a correctness defect, not a style issue.

| Value Type | Java Type | DB Column Type | Storage Scale | Calculation Scale | Rounding Mode | Example |
|---|---|---|---|---|---|---|
| Meter reading value | `BigDecimal` | `NUMERIC(20,6)` | 6 dp | 6 dp | `HALF_UP` | `5234.543210` |
| Tariff unit price | `BigDecimal` | `NUMERIC(20,6)` | 6 dp | 6 dp | `HALF_UP` | `0.387500` |
| Consumed units (segment) | `BigDecimal` | not stored | 6 dp | 6 dp | `HALF_UP` | `134.419754` |
| Utility cost (segment, intermediate) | `BigDecimal` | not stored | 6 dp | 6 dp | `HALF_UP` | `52.087654` |
| Utility cost (total, final) | `BigDecimal` | `NUMERIC(20,2)` | 2 dp | 6 dp intermediate | `HALF_UP` | `52.09` |
| Monthly income amount | `BigDecimal` | `NUMERIC(20,2)` | 2 dp | 6 dp during pro-ration | `HALF_UP` | `2500.00` |
| Pro-rated income (final) | `BigDecimal` | `NUMERIC(20,2)` | 2 dp | 6 dp intermediate | `HALF_UP` | `1370.97` |
| Fixed cost amount per month | `BigDecimal` | `NUMERIC(20,2)` | 2 dp | 6 dp during pro-ration | `HALF_UP` | `350.00` |
| Pro-rated fixed cost (final) | `BigDecimal` | `NUMERIC(20,2)` | 2 dp | 6 dp intermediate | `HALF_UP` | `192.94` |
| Net profit | `BigDecimal` | `NUMERIC(20,2)` | 2 dp | 6 dp intermediate | `HALF_UP` | `1793.02` |
| Margin percentage | `BigDecimal` | `NUMERIC(10,4)` | 4 dp | 6 dp | `HALF_UP` | `71.7208` |
| Day count fraction | `BigDecimal` | not stored | 10 dp | 10 dp | `HALF_UP` | `0.5483870968` |

### 1.2 Division Rule

Every division operation must explicitly specify scale and RoundingMode before dividing. Never call `divide(divisor)` without these parameters — it throws `ArithmeticException` on non-terminating decimals and is a compile-time correctness hazard.

```java
// CORRECT — always specify scale and RoundingMode
BigDecimal fraction = numerator.divide(denominator, 10, RoundingMode.HALF_UP);

// FORBIDDEN — throws ArithmeticException on 1/3, 1/7, etc.
BigDecimal fraction = numerator.divide(denominator);
```

### 1.3 Accumulation Rule

Accumulate all intermediate results at scale 6 (or scale 10 for day-count fractions). Round to scale 2 only at the final output boundary — the last step before storing to the database or returning in an API response.

```
intermediate: 52.087654 + 104.890000 = 156.977654  (scale 6)
final output: 156.977654 → setScale(2, HALF_UP) = 156.98
```

Rounding at each intermediate step introduces cumulative error. One rounding at the output boundary does not.

### 1.4 Currency Isolation Rule

Never add or subtract `Money` values with different `currencyCode` values. Throw `CurrencyMismatchException` immediately. This protects against silently mixing PLN and EUR totals.

```java
public class CurrencyMismatchException extends DomainException {
    public CurrencyMismatchException(String a, String b) {
        super("CURRENCY_MISMATCH",
              "Cannot combine amounts in %s and %s".formatted(a, b));
    }
}
```

### 1.5 The `Money` Value Object

```java
package com.pms.shared.money;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Objects;

/**
 * Immutable monetary amount with explicit ISO 4217 currency code.
 * Storage scale: 2 dp. Intermediate calculation scale: 6 dp.
 * Never use double or float. Never add values with different currencies.
 */
public record Money(BigDecimal amount, String currencyCode) {

    public Money {
        Objects.requireNonNull(amount, "amount must not be null");
        Objects.requireNonNull(currencyCode, "currencyCode must not be null");
        if (currencyCode.length() != 3)
            throw new IllegalArgumentException("Currency code must be ISO 4217 (3 chars): " + currencyCode);
        // Normalize to 2dp storage scale on construction
        amount = amount.setScale(2, RoundingMode.HALF_UP);
    }

    /** Add two Money values. Currencies must match. */
    public Money add(Money other) {
        requireSameCurrency(other);
        return new Money(this.amount.add(other.amount), this.currencyCode);
    }

    /** Subtract another Money value. Currencies must match. */
    public Money subtract(Money other) {
        requireSameCurrency(other);
        return new Money(this.amount.subtract(other.amount), this.currencyCode);
    }

    /**
     * Multiply by a scale factor (e.g., a day-count fraction).
     * factor should be at scale 10; result is rounded to 2dp (HALF_UP).
     */
    public Money multiply(BigDecimal factor) {
        BigDecimal product = this.amount.multiply(factor)
                                        .setScale(2, RoundingMode.HALF_UP);
        return new Money(product, this.currencyCode);
    }

    /**
     * Return a version of this Money with scale forced to 2dp.
     * Useful when accumulating at 6dp intermediates and finalizing.
     */
    public Money scale2() {
        return new Money(this.amount.setScale(2, RoundingMode.HALF_UP), this.currencyCode);
    }

    /** Zero value for the given currency. */
    public static Money zero(String currencyCode) {
        return new Money(BigDecimal.ZERO, currencyCode);
    }

    public boolean isZero() {
        return this.amount.compareTo(BigDecimal.ZERO) == 0;
    }

    private void requireSameCurrency(Money other) {
        if (!this.currencyCode.equals(other.currencyCode))
            throw new CurrencyMismatchException(this.currencyCode, other.currencyCode);
    }

    @Override
    public String toString() {
        return amount.toPlainString() + " " + currencyCode;
    }
}
```

### 1.6 Scale Constants

Centralise magic numbers in one place to avoid inconsistency across service classes:

```java
package com.pms.shared.money;

import java.math.RoundingMode;

public final class CalculationScale {
    private CalculationScale() {}

    /** Scale for meter readings, consumed units, tariff prices. */
    public static final int READING  = 6;

    /** Scale for intermediate monetary calculations. */
    public static final int INTERMEDIATE = 6;

    /** Scale for day-count fractions (avoids accumulated error). */
    public static final int DAY_FRACTION = 10;

    /** Scale for final monetary output (storage + API). */
    public static final int STORAGE  = 2;

    /** Scale for margin percentage (storage + API). */
    public static final int MARGIN   = 4;

    /** All rounding uses HALF_UP throughout the system. */
    public static final RoundingMode ROUNDING = RoundingMode.HALF_UP;
}
```

---

## 2. Consumption Calculation Logic

### 2.1 Single Meter, Single Period (no replacement, no tariff boundary)

**Given:**
- `openingReading`: `{ date: 2026-01-01, value: 5000.000000 }`
- `closingReading`: `{ date: 2026-01-31, value: 5134.419754 }`
- `reportingPeriod`: `[2026-01-01, 2026-01-31]` (inclusive on both ends)

**Formula:**
```
consumedUnits = closingReading.value - openingReading.value
             = 5134.419754 - 5000.000000
             = 134.419754 units
```

Both readings are exact (dates match period boundaries exactly). No interpolation required. `InterpolationMethod = EXACT`.

**Validation:** `closingReading.value >= openingReading.value` must hold (BR-004). If violated, the segment is flagged as `INVALID_READING` and the calculation aborts for that segment.

### 2.2 Linear Interpolation (reporting boundary falls between readings)

When no reading exists exactly on the period start or end date, consumption for that boundary is computed by linear interpolation between the two surrounding readings (BR-014, A-12 resolution: confirmed acceptable).

**Given:**
- Reading A: `{ date: 2026-01-15, value: 5000.000000 }`
- Reading B: `{ date: 2026-02-15, value: 5186.000000 }`
- Reporting period: `[2026-01-01, 2026-01-31]`

**Step-by-step interpolation to find value at 2026-01-31:**

```
// Readings that bracket 2026-01-31: Reading A (2026-01-15) and Reading B (2026-02-15)

daysA_to_B      = ChronoUnit.DAYS.between(2026-01-15, 2026-02-15) = 31
daysA_to_target = ChronoUnit.DAYS.between(2026-01-15, 2026-01-31) = 16

fraction = 16 / 31
         = BigDecimal(16).divide(BigDecimal(31), 10, HALF_UP)
         = 0.5161290323   (scale 10)

delta = 5186.000000 - 5000.000000 = 186.000000

interpolatedValue at 2026-01-31
  = 5000.000000 + 186.000000 * 0.5161290323
  = 5000.000000 + 96.000000  (exact intermediate: 96.0000000078...)
  = 5096.000000   (scale 6 after setScale(6, HALF_UP))
```

**Step-by-step interpolation to find value at 2026-01-01:**

```
// No reading before 2026-01-15 to bracket 2026-01-01 from the left.
// ASSUMPTION: if no reading exists to the left of the reporting period start,
// the earliest available reading IS the opening value. This means consumption
// from the start of the period to the first reading is unknown.
// Flag as hasGap = true for [2026-01-01, 2026-01-14].

// If a reading does exist before period start (e.g., { date: 2026-01-01, value: 4980.000000 }):
daysA_to_B      = ChronoUnit.DAYS.between(2026-01-01, 2026-01-15) = 14
daysA_to_target = ChronoUnit.DAYS.between(2026-01-01, 2026-01-01) = 0
fraction        = 0 / 14 = 0.0000000000

interpolatedValue at 2026-01-01 = 4980.000000 + (5000.000000 - 4980.000000) * 0
                                 = 4980.000000  (exact — zero fraction)
```

**Consumed units for [2026-01-01, 2026-01-31]:**
```
consumedUnits = interpolatedValue(2026-01-31) - interpolatedValue(2026-01-01)
             = 5096.000000 - 4980.000000
             = 116.000000 units
```

**Java implementation:**

```java
package com.pms.metering.domain.service;

import com.pms.shared.money.CalculationScale;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.time.temporal.ChronoUnit;

@Service
public class ConsumptionCalculationService {

    /**
     * Linearly interpolate a meter reading value at targetDate,
     * given two surrounding readings at readingADate (value readingAValue)
     * and readingBDate (value readingBValue).
     *
     * Formula: interpolated = readingA + (readingB - readingA) * (days(A→target) / days(A→B))
     *
     * PRECONDITION: readingADate <= targetDate <= readingBDate
     * PRECONDITION: readingBValue >= readingAValue  (BR-004 monotonicity)
     */
    public BigDecimal linearInterpolate(
            LocalDate targetDate,
            LocalDate readingADate, BigDecimal readingAValue,
            LocalDate readingBDate, BigDecimal readingBValue) {

        long daysAtoB      = ChronoUnit.DAYS.between(readingADate, readingBDate);
        long daysAtoTarget = ChronoUnit.DAYS.between(readingADate, targetDate);

        if (daysAtoB == 0) {
            // Same-day readings: return readingAValue (they should be equal per BR-005)
            return readingAValue.setScale(CalculationScale.READING, CalculationScale.ROUNDING);
        }

        // fraction = daysAtoTarget / daysAtoB  — scale 10 to avoid accumulated error
        BigDecimal fraction = BigDecimal.valueOf(daysAtoTarget)
                .divide(BigDecimal.valueOf(daysAtoB),
                        CalculationScale.DAY_FRACTION, CalculationScale.ROUNDING);

        // delta = readingB - readingA
        BigDecimal delta = readingBValue.subtract(readingAValue);

        // interpolated = readingA + delta * fraction
        BigDecimal interpolated = readingAValue.add(
                delta.multiply(fraction)
                     .setScale(CalculationScale.READING, CalculationScale.ROUNDING));

        return interpolated.setScale(CalculationScale.READING, CalculationScale.ROUNDING);
    }

    /**
     * Calculate consumption for a MeterChain over a reporting period.
     * Handles: exact readings, interpolated boundaries, meter replacements,
     * and gap detection.
     *
     * @param chain           the MeterChain with all its Meter and MeterReading data
     * @param reportingPeriod the [startDate, endDate] inclusive range
     * @return ConsumptionResult containing one ConsumptionSegment per meter/tariff split
     */
    public ConsumptionResult calculate(MeterChain chain, DateRange reportingPeriod) {

        // 1. Load all readings for all meters in chain, ordered by readingDate ASC.
        //    Each reading knows which meter it belongs to.
        List<MeterReadingData> allReadings = chain.allReadingsOrderedByDate();

        // 2. Load all meter replacements for this chain, ordered by replacement_date ASC.
        List<MeterReplacementData> replacements = chain.replacementsOrderedByDate();

        // 3. Build meter segments: sub-periods where one physical meter was active.
        //    Each segment = [segmentStart, segmentEnd] for one Meter.
        List<MeterSegment> meterSegments = buildMeterSegments(chain, replacements, reportingPeriod);

        // 4. For each meter segment, find the opening and closing reading values.
        List<ConsumptionSegment> segments = new ArrayList<>();
        boolean anyGap = false;
        boolean anyInterpolated = false;

        for (MeterSegment seg : meterSegments) {
            ConsumptionSegment consumptionSeg = calculateSegment(seg, allReadings, reportingPeriod);
            segments.add(consumptionSeg);
            if (consumptionSeg.method() == InterpolationMethod.GAP) anyGap = true;
            if (consumptionSeg.method() == InterpolationMethod.INTERPOLATED) anyInterpolated = true;
        }

        // 5. Sum non-gap segments for total consumed units.
        BigDecimal totalConsumed = segments.stream()
                .filter(s -> s.consumedUnits() != null)
                .map(ConsumptionSegment::consumedUnits)
                .reduce(BigDecimal.ZERO, BigDecimal::add)
                .setScale(CalculationScale.READING, CalculationScale.ROUNDING);

        DataQuality quality = anyGap        ? DataQuality.INCOMPLETE
                            : anyInterpolated ? DataQuality.INTERPOLATED
                            : DataQuality.COMPLETE;

        // 6. Collect all reading IDs used (for snapshot traceability).
        List<UUID> readingIds = segments.stream()
                .flatMap(s -> s.sourceReadingIds().stream())
                .distinct()
                .toList();

        return new ConsumptionResult(
                chain.id(),
                chain.utilityType(),
                reportingPeriod,
                totalConsumed,
                segments,
                quality,
                readingIds
        );
    }

    private ConsumptionSegment calculateSegment(
            MeterSegment seg,
            List<MeterReadingData> allReadings,
            DateRange reportingPeriod) {

        // Filter readings to only those belonging to this meter
        List<MeterReadingData> meterReadings = allReadings.stream()
                .filter(r -> r.meterId().equals(seg.meterId()))
                .sorted(Comparator.comparing(MeterReadingData::readingDate))
                .toList();

        if (meterReadings.isEmpty()) {
            return ConsumptionSegment.gap(seg.meterId(), seg.segmentStart(), seg.segmentEnd(),
                    "No readings found for meter " + seg.meterId());
        }

        // Find opening value: reading exactly at segmentStart, or interpolate
        BigDecimalOrGap opening = resolveValue(seg.segmentStart(), meterReadings);
        BigDecimalOrGap closing = resolveValue(seg.segmentEnd(), meterReadings);

        if (opening.isGap() || closing.isGap()) {
            String warning = opening.isGap()
                    ? "No readings bracket segment start " + seg.segmentStart()
                    : "No readings bracket segment end " + seg.segmentEnd();
            return ConsumptionSegment.gap(seg.meterId(), seg.segmentStart(), seg.segmentEnd(), warning);
        }

        BigDecimal consumed = closing.value().subtract(opening.value())
                .setScale(CalculationScale.READING, CalculationScale.ROUNDING);

        // BR-004: consumption must not be negative (would indicate data error)
        if (consumed.compareTo(BigDecimal.ZERO) < 0) {
            return ConsumptionSegment.invalid(seg.meterId(), seg.segmentStart(), seg.segmentEnd(),
                    "Negative consumption: closing=" + closing.value() + " < opening=" + opening.value());
        }

        InterpolationMethod method = (opening.isInterpolated() || closing.isInterpolated())
                ? InterpolationMethod.INTERPOLATED
                : InterpolationMethod.EXACT;

        List<UUID> sourceIds = new ArrayList<>();
        opening.sourceReadingIds().forEach(sourceIds::add);
        closing.sourceReadingIds().forEach(sourceIds::add);

        return new ConsumptionSegment(
                seg.meterId(),
                seg.segmentStart(),
                seg.segmentEnd(),
                opening.value(),
                closing.value(),
                consumed,
                method,
                sourceIds,
                List.of()
        );
    }

    /**
     * Resolve the meter reading value at a target date.
     * Returns:
     *   - EXACT if a reading exists exactly on targetDate
     *   - INTERPOLATED if the date is bracketed by readings on both sides
     *   - GAP if no readings exist on one or both sides to bracket the date
     */
    private BigDecimalOrGap resolveValue(LocalDate targetDate, List<MeterReadingData> readings) {
        // Exact match
        Optional<MeterReadingData> exact = readings.stream()
                .filter(r -> r.readingDate().equals(targetDate))
                .findFirst();
        if (exact.isPresent()) {
            return BigDecimalOrGap.exact(exact.get().readingValue(), exact.get().id());
        }

        // Find the latest reading on or before targetDate (left bracket)
        Optional<MeterReadingData> left = readings.stream()
                .filter(r -> r.readingDate().isBefore(targetDate))
                .max(Comparator.comparing(MeterReadingData::readingDate));

        // Find the earliest reading after targetDate (right bracket)
        Optional<MeterReadingData> right = readings.stream()
                .filter(r -> r.readingDate().isAfter(targetDate))
                .min(Comparator.comparing(MeterReadingData::readingDate));

        if (left.isEmpty() || right.isEmpty()) {
            // Can't bracket the target date — this is a gap
            return BigDecimalOrGap.gap();
        }

        BigDecimal interpolated = linearInterpolate(
                targetDate,
                left.get().readingDate(), left.get().readingValue(),
                right.get().readingDate(), right.get().readingValue()
        );

        return BigDecimalOrGap.interpolated(interpolated,
                List.of(left.get().id(), right.get().id()));
    }
}
```

### 2.3 Meter Replacement Continuity

When a physical meter is replaced within the reporting period, the `MeterChain` is split into segments: one for the old meter (from period start to replacement date) and one for the new meter (from replacement date to period end). BR-010 establishes that the new meter starts from its own baseline — there is no continuity in absolute reading values, only in the logical measurement chain.

**Given:**
- Previous reading on old meter: `{ date: 2025-12-31, value: 4980.000000 }`
- Old meter final reading: `{ date: 2026-01-15, value: 5200.000000 }`
- New meter initial reading: `{ date: 2026-01-15, value: 0.000000 }`
- New meter reading: `{ date: 2026-01-31, value: 320.500000 }`
- Reporting period: `[2026-01-01, 2026-01-31]`

**Segment 1 — Old Meter, 2026-01-01 to 2026-01-15:**

```
openingValue at 2026-01-01:
  Bracket readings: left={date: 2025-12-31, value: 4980.000000}, right={date: 2026-01-15, value: 5200.000000}

  daysA_to_B      = ChronoUnit.DAYS.between(2025-12-31, 2026-01-15) = 15
  daysA_to_target = ChronoUnit.DAYS.between(2025-12-31, 2026-01-01) = 1

  fraction = BigDecimal(1).divide(BigDecimal(15), 10, HALF_UP)
           = 0.0666666667  (scale 10)

  delta = 5200.000000 - 4980.000000 = 220.000000

  openingValue = 4980.000000 + 220.000000 * 0.0666666667
              = 4980.000000 + 14.666666674  → setScale(6, HALF_UP)
              = 4980.000000 + 14.666667
              = 4994.666667

closingValue at 2026-01-15:
  Exact reading exists: 5200.000000

segment1Units = 5200.000000 - 4994.666667 = 205.333333 units
method = INTERPOLATED (opening was interpolated)
```

**Segment 2 — New Meter, 2026-01-15 to 2026-01-31:**

```
openingValue at 2026-01-15:
  Exact reading exists: 0.000000  (new meter initial reading)

closingValue at 2026-01-31:
  Exact reading exists: 320.500000

segment2Units = 320.500000 - 0.000000 = 320.500000 units
method = EXACT
```

**Total chain consumption:**
```
totalChainUnits = 205.333333 + 320.500000 = 525.833333 units

DataQuality = INTERPOLATED (segment 1 was interpolated)
```

**Key rule:** The `buildMeterSegments()` method splits the reporting period at each `replacement_date` from `meter_replacements`. The segment boundary date is the `replacement_date` itself — both the old meter's final reading and the new meter's initial reading are on that same date, so there is no gap at the boundary.

### 2.4 Gap Detection

`hasGap = true` for a segment when `resolveValue()` returns `BigDecimalOrGap.gap()` — meaning no readings exist on one or both sides of the target date to bracket it.

**Algorithm:**

```java
private boolean hasGap(LocalDate targetDate, List<MeterReadingData> readings) {
    boolean hasLeft = readings.stream()
            .anyMatch(r -> !r.readingDate().isAfter(targetDate));
    boolean hasRight = readings.stream()
            .anyMatch(r -> !r.readingDate().isBefore(targetDate));
    // Exact match satisfies both sides
    return !(hasLeft && hasRight);
}
```

**Gap scenarios:**

| Scenario | hasGap | Reason |
|---|---|---|
| No readings at all for meter in period | `true` | No left or right bracket |
| Only one reading, after period start and before period end | `false` (partial) | Can bracket end but not start — gap at start |
| Last reading was 6 months before period start | `true` | Right bracket missing entirely |
| Readings exist both before and after period boundaries | `false` | Can interpolate |

**Policy:** A gap is never silently replaced with zero. The `ConsumptionSegment.consumedUnits()` is `null` for gap segments, and `DataQuality.INCOMPLETE` is set on the result.

---

## 3. Tariff Splitting Logic

### 3.1 Algorithm: Date Range Intersection

When one or more tariff periods overlap with the reporting period, consumption must be split at each tariff boundary and each sub-period priced at its own tariff rate (FR-035, BR-014).

**Given:**
- Reporting period: `[2026-01-01, 2026-01-31]` (31 days)
- Tariff A: `{ validFrom: 2025-01-01, validTo: 2026-01-14, pricePerUnit: 0.320000 PLN }`
- Tariff B: `{ validFrom: 2026-01-15, validTo: null (open-ended), pricePerUnit: 0.387500 PLN }`

**Step 1: Intersect each tariff with the reporting period.**

For Tariff A:
```
effectiveStart = max(2025-01-01, 2026-01-01) = 2026-01-01
effectiveEnd   = min(2026-01-14, 2026-01-31) = 2026-01-14
intersection   = [2026-01-01, 2026-01-14]  (14 days, inclusive)
```

For Tariff B (validTo = null means open-ended, treat as far future):
```
effectiveStart = max(2026-01-15, 2026-01-01) = 2026-01-15
effectiveEnd   = min(9999-12-31, 2026-01-31) = 2026-01-31
intersection   = [2026-01-15, 2026-01-31]  (17 days, inclusive)
```

Validation: `14 + 17 = 31 days` equals total reporting period days. If this sum does not equal the reporting period length, a tariff gap exists.

**Step 2: For each intersection, calculate consumption via interpolation.**

```
TariffA sub-period [2026-01-01, 2026-01-14]:
  consumptionA = ConsumptionCalculationService.calculate(chain, DateRange(2026-01-01, 2026-01-14))
               = interpolated chain units for those 14 days
               = X units

TariffB sub-period [2026-01-15, 2026-01-31]:
  consumptionB = ConsumptionCalculationService.calculate(chain, DateRange(2026-01-15, 2026-01-31))
               = interpolated chain units for those 17 days
               = Y units
```

**Step 3: Calculate cost per segment.**

```
costA (intermediate, scale 6) = X * 0.320000
costB (intermediate, scale 6) = Y * 0.387500

totalUtilityCost (final, scale 2) = (costA + costB).setScale(2, HALF_UP)
```

**Concrete example with real numbers:**

Using the single-meter case from Section 2.1 (total consumed = 134.419754 kWh over 31 days), assuming linear daily consumption:

```
Daily rate = 134.419754 / 31 = 4.336121... kWh/day  (for illustration only)

TariffA (14 days): 4.336121 * 14 = 60.705694 kWh
  costA = 60.705694 * 0.320000 = 19.425822 PLN  (scale 6)

TariffB (17 days): 4.336121 * 17 = 73.714057 kWh
  costB = 73.714057 * 0.387500 = 28.564197 PLN  (scale 6)

totalUtilityCost = (19.425822 + 28.564197).setScale(2, HALF_UP)
                 = 47.990019 → 47.99 PLN
```

### 3.2 Tariff Gap Handling (A-03 Resolution: WARN, not ERROR)

If a sub-period within the reporting range has no covering tariff, the system produces a `TariffGapWarning` in the result. Cost for the gap sub-period is `BigDecimal.ZERO`. The calculation continues for all covered sub-periods. `UtilityCostResult.hasWarnings()` returns `true`.

This implements the A-03 resolution: block report generation is rejected because it prevents users from seeing any data when a historical tariff gap exists. Warn + partial result is the correct behavior.

```java
public record TariffGapWarning(
    LocalDate gapStart,
    LocalDate gapEnd,
    String utilityType,
    String message
) implements CalculationWarning {
    public TariffGapWarning {
        message = "No tariff defined for %s from %s to %s — cost for this period is 0"
                  .formatted(utilityType, gapStart, gapEnd);
    }
}
```

### 3.3 Java Implementation: `UtilityCostCalculationService`

```java
package com.pms.metering.domain.service;

import com.pms.shared.money.CalculationScale;
import com.pms.shared.money.Money;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.*;

@Service
public class UtilityCostCalculationService {

    private final ConsumptionCalculationService consumptionService;

    public UtilityCostCalculationService(ConsumptionCalculationService consumptionService) {
        this.consumptionService = consumptionService;
    }

    /**
     * Calculate total utility cost for a MeterChain over a reporting period,
     * splitting consumption at tariff boundaries and pricing each sub-period
     * at the applicable tariff rate.
     *
     * @param chain           the MeterChain (all meters + all readings)
     * @param tariffs         all UtilityTariff records for this (property, utilityType),
     *                        sorted by validFrom ASC
     * @param reportingPeriod [startDate, endDate] inclusive
     * @return UtilityCostResult with per-segment costs, warnings, and source IDs
     */
    public UtilityCostResult calculate(
            MeterChain chain,
            List<UtilityTariffData> tariffs,
            DateRange reportingPeriod) {

        List<TariffCostSegment> costSegments = new ArrayList<>();
        List<CalculationWarning> warnings = new ArrayList<>();
        List<UUID> tariffIds = new ArrayList<>();

        // 1. Find all tariff periods that overlap with reportingPeriod
        List<TariffIntersection> intersections = intersectTariffs(tariffs, reportingPeriod);

        // 2. Check for gaps between intersections
        List<DateRange> gaps = findTariffGaps(intersections, reportingPeriod);
        for (DateRange gap : gaps) {
            warnings.add(new TariffGapWarning(gap.startDate(), gap.endDate(),
                    chain.utilityType().name(),
                    "No tariff defined for gap [%s, %s]".formatted(gap.startDate(), gap.endDate())));
            // Cost for gap sub-period = ZERO (A-03 resolution)
            costSegments.add(TariffCostSegment.gap(gap.startDate(), gap.endDate(),
                    chain.utilityType().name()));
        }

        // 3. For each tariff intersection, calculate consumption and cost
        for (TariffIntersection intersection : intersections) {
            DateRange subPeriod = intersection.subPeriod();

            // Calculate consumption for this sub-period only
            ConsumptionResult subConsumption = consumptionService.calculate(chain, subPeriod);

            if (subConsumption.dataQuality() == DataQuality.INCOMPLETE) {
                warnings.add(new MissingReadingWarning(subPeriod.startDate(), subPeriod.endDate(),
                        "No readings available for tariff sub-period"));
                costSegments.add(TariffCostSegment.incomplete(
                        intersection.tariff().id(), subPeriod.startDate(), subPeriod.endDate()));
                continue;
            }

            BigDecimal consumedUnits = subConsumption.totalConsumedUnits();

            // cost = consumedUnits * pricePerUnit  at scale 6
            BigDecimal cost = consumedUnits
                    .multiply(intersection.tariff().pricePerUnit())
                    .setScale(CalculationScale.INTERMEDIATE, CalculationScale.ROUNDING);

            costSegments.add(new TariffCostSegment(
                    intersection.tariff().id(),
                    subPeriod.startDate(),
                    subPeriod.endDate(),
                    consumedUnits,
                    intersection.tariff().pricePerUnit(),
                    intersection.tariff().currencyCode(),
                    cost,
                    subConsumption.dataQuality(),
                    subConsumption.sourceReadingIds()
            ));

            tariffIds.add(intersection.tariff().id());
        }

        // 4. Sum all segment costs (at scale 6 intermediate, round at end)
        String currency = determineCurrency(tariffs, chain.utilityType());
        BigDecimal totalCostIntermediate = costSegments.stream()
                .filter(s -> s.cost() != null)
                .map(TariffCostSegment::cost)
                .reduce(BigDecimal.ZERO, BigDecimal::add);

        Money totalCost = new Money(
                totalCostIntermediate.setScale(CalculationScale.STORAGE, CalculationScale.ROUNDING),
                currency);

        DataQuality quality = deriveQuality(costSegments, warnings);

        return new UtilityCostResult(
                chain.id(),
                chain.utilityType(),
                reportingPeriod,
                totalCost,
                costSegments,
                quality,
                !warnings.isEmpty(),
                warnings,
                tariffIds,
                chain.unitOfMeasure()
        );
    }

    /**
     * Intersect a list of tariff periods with the reporting period.
     * Returns only non-null intersections, sorted by subPeriod.startDate ASC.
     */
    private List<TariffIntersection> intersectTariffs(
            List<UtilityTariffData> tariffs, DateRange reportingPeriod) {

        return tariffs.stream()
                .map(t -> {
                    DateRange intersection = intersect(reportingPeriod, t.validFrom(), t.validTo());
                    return intersection == null ? null : new TariffIntersection(t, intersection);
                })
                .filter(Objects::nonNull)
                .sorted(Comparator.comparing(i -> i.subPeriod().startDate()))
                .toList();
    }

    /**
     * Compute the intersection of a reporting period with a tariff validity range.
     * Returns null if there is no overlap.
     *
     * Both ranges are [inclusive, inclusive].
     * validTo = null is treated as open-ended (effective through end of time).
     */
    private DateRange intersect(DateRange period, LocalDate tariffFrom, LocalDate tariffTo) {
        LocalDate start = period.startDate().isBefore(tariffFrom)
                ? tariffFrom : period.startDate();

        LocalDate effectiveTariffTo = (tariffTo == null) ? LocalDate.of(9999, 12, 31) : tariffTo;

        LocalDate end = period.endDate().isAfter(effectiveTariffTo)
                ? effectiveTariffTo : period.endDate();

        if (start.isAfter(end)) return null;  // no overlap
        return new DateRange(start, end);
    }

    /**
     * Find date ranges within reportingPeriod not covered by any tariff intersection.
     */
    private List<DateRange> findTariffGaps(
            List<TariffIntersection> intersections, DateRange reportingPeriod) {

        List<DateRange> gaps = new ArrayList<>();
        LocalDate cursor = reportingPeriod.startDate();

        for (TariffIntersection intersection : intersections) {
            LocalDate segStart = intersection.subPeriod().startDate();
            if (cursor.isBefore(segStart)) {
                // Gap between cursor and this segment's start
                gaps.add(new DateRange(cursor, segStart.minusDays(1)));
            }
            cursor = intersection.subPeriod().endDate().plusDays(1);
        }

        // Gap after last tariff through period end
        if (cursor.isAfter(reportingPeriod.startDate())
                && !cursor.isAfter(reportingPeriod.endDate())) {
            gaps.add(new DateRange(cursor, reportingPeriod.endDate()));
        }

        return gaps;
    }
}
```

---

## 4. Fixed Cost Pro-ration

### 4.1 Formula and Worked Example

Fixed costs are stored as a monthly amount (`amount_per_month`). When the reporting period does not align exactly with calendar month boundaries, the cost is pro-rated by actual calendar days within each month.

**Given:**
- `FixedCostPeriod`: `{ validFrom: 2026-01-01, validTo: null, amountPerMonth: 350.00 PLN }`
- Reporting period: `[2026-01-15, 2026-02-14]` (31 days spanning two calendar months)

**Step 1: Intersect the fixed cost validity range with the reporting period.**
```
effectiveStart = max(2026-01-01, 2026-01-15) = 2026-01-15
effectiveEnd   = min(9999-12-31, 2026-02-14) = 2026-02-14
effective range = [2026-01-15, 2026-02-14]
```

**Step 2: Split by calendar month boundaries.**
```
January 2026 portion: [2026-01-15, 2026-01-31]
February 2026 portion: [2026-02-01, 2026-02-14]
```

**Step 3: Pro-rate each month portion.**

January:
```
activeDays   = ChronoUnit.DAYS.between(2026-01-15, 2026-02-01) = 17
               (between uses exclusive end, so this counts Jan 15 through Jan 31 = 17 days)
daysInMonth  = 31  (January has 31 days)
fraction     = BigDecimal(17).divide(BigDecimal(31), 10, HALF_UP)
             = 0.5483870968
januaryCost  = 350.00 * 0.5483870968
             = 192.935483880 → setScale(2, HALF_UP) = 192.94 PLN
```

February:
```
activeDays   = ChronoUnit.DAYS.between(2026-02-01, 2026-02-15) = 14
               (Feb 1 through Feb 14 = 14 days)
daysInMonth  = 28  (February 2026 has 28 days)
fraction     = BigDecimal(14).divide(BigDecimal(28), 10, HALF_UP)
             = 0.5000000000
februaryCost = 350.00 * 0.5000000000
             = 175.000000000 → setScale(2, HALF_UP) = 175.00 PLN
```

**Total fixed cost for the period:**
```
totalFixedCost = 192.94 + 175.00 = 367.94 PLN
```

**Rounding note:** Each monthly segment is rounded individually to 2dp and then summed. This is intentional — the monthly segment is the natural financial unit. Rounding only at the final sum would make the intermediate amounts non-displayable.

### 4.2 Java Implementation: `FixedCostCalculationService`

```java
package com.pms.fixedcost.domain.service;

import com.pms.shared.money.CalculationScale;
import com.pms.shared.money.Money;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.YearMonth;
import java.time.temporal.ChronoUnit;
import java.util.*;

@Service
public class FixedCostCalculationService {

    /**
     * Calculate total pro-rated fixed costs for a property over a reporting period.
     *
     * For each FixedCostItem, for each of its FixedCostPeriods that overlaps with
     * the reporting period, split by calendar month and pro-rate by actual days.
     *
     * @param items           all active FixedCostItem records for the property,
     *                        each carrying their FixedCostPeriod history
     * @param reportingPeriod [startDate, endDate] inclusive
     * @return FixedCostResult with itemized amounts and source period IDs
     */
    public FixedCostResult calculate(
            List<FixedCostItemData> items,
            DateRange reportingPeriod) {

        List<FixedCostLineItem> lineItems = new ArrayList<>();
        List<UUID> periodIds = new ArrayList<>();

        for (FixedCostItemData item : items) {
            for (FixedCostPeriodData period : item.periods()) {
                // Skip periods that don't overlap with the reporting period
                if (!overlaps(period, reportingPeriod)) continue;

                periodIds.add(period.id());

                // Intersect the fixed cost period with the reporting period
                LocalDate effectiveStart = period.validFrom().isAfter(reportingPeriod.startDate())
                        ? period.validFrom() : reportingPeriod.startDate();
                LocalDate effectiveEnd = (period.validTo() == null
                        || period.validTo().isAfter(reportingPeriod.endDate()))
                        ? reportingPeriod.endDate() : period.validTo();

                // Pro-rate by calendar month
                Money proRatedAmount = proRateByCalendarMonth(
                        period.amountPerMonth(),
                        period.currencyCode(),
                        effectiveStart,
                        effectiveEnd);

                lineItems.add(new FixedCostLineItem(
                        item.id(),
                        item.name(),
                        period.id(),
                        effectiveStart,
                        effectiveEnd,
                        period.amountPerMonth(),
                        proRatedAmount,
                        period.currencyCode()
                ));
            }
        }

        // Sum all line items — currencies must all match (CurrencyMismatchException if not)
        Money total = lineItems.stream()
                .map(FixedCostLineItem::proRatedAmount)
                .reduce(Money.zero(determineCurrency(lineItems)), Money::add);

        return new FixedCostResult(reportingPeriod, total, lineItems, periodIds);
    }

    /**
     * Pro-rate a monthly fixed cost amount over [effectiveStart, effectiveEnd] (inclusive)
     * by splitting on calendar month boundaries and dividing each month's portion
     * by the actual number of days in that month.
     *
     * This gives a financially correct result that matches what a landlord
     * would manually calculate for partial months.
     */
    private Money proRateByCalendarMonth(
            BigDecimal amountPerMonth,
            String currencyCode,
            LocalDate effectiveStart,
            LocalDate effectiveEnd) {

        BigDecimal total = BigDecimal.ZERO;

        YearMonth currentMonth = YearMonth.from(effectiveStart);
        YearMonth endMonth = YearMonth.from(effectiveEnd);

        while (!currentMonth.isAfter(endMonth)) {
            LocalDate monthStart = currentMonth.atDay(1);
            LocalDate monthEnd = currentMonth.atEndOfMonth();

            // Clamp to the effective range
            LocalDate segStart = effectiveStart.isAfter(monthStart) ? effectiveStart : monthStart;
            LocalDate segEnd   = effectiveEnd.isBefore(monthEnd)    ? effectiveEnd   : monthEnd;

            int daysInMonth = currentMonth.lengthOfMonth();

            // activeDays = ChronoUnit.DAYS.between(segStart, segEnd.plusDays(1))
            // because DAYS.between is exclusive on the end, and our range is inclusive
            long activeDays = ChronoUnit.DAYS.between(segStart, segEnd.plusDays(1));

            // fraction = activeDays / daysInMonth  (scale 10)
            BigDecimal fraction = BigDecimal.valueOf(activeDays)
                    .divide(BigDecimal.valueOf(daysInMonth),
                            CalculationScale.DAY_FRACTION, CalculationScale.ROUNDING);

            // monthSegmentCost = amountPerMonth * fraction, round to 2dp
            BigDecimal monthSegmentCost = amountPerMonth
                    .multiply(fraction)
                    .setScale(CalculationScale.STORAGE, CalculationScale.ROUNDING);

            total = total.add(monthSegmentCost);

            currentMonth = currentMonth.plusMonths(1);
        }

        return new Money(total, currencyCode);
    }

    private boolean overlaps(FixedCostPeriodData period, DateRange reportingPeriod) {
        boolean periodEndedBeforeReporting = period.validTo() != null
                && period.validTo().isBefore(reportingPeriod.startDate());
        boolean periodStartsAfterReporting = period.validFrom().isAfter(reportingPeriod.endDate());
        return !periodEndedBeforeReporting && !periodStartsAfterReporting;
    }
}
```

### 4.3 Multiple Fixed Cost Items

When a property has multiple active `FixedCostItem` records (e.g., "Insurance" and "Property Tax"), each item is processed independently by the loop in `calculate()`. Their pro-rated amounts are summed to produce the `totalFixedCost`.

**Example:**
```
Insurance:    amountPerMonth = 350.00 PLN, full month January 2026
              proRatedAmount = 350.00 PLN

Property Tax: amountPerMonth = 200.00 PLN, full month January 2026
              proRatedAmount = 200.00 PLN

totalFixedCost = 350.00 + 200.00 = 550.00 PLN
```

Items whose `valid_to < reportingPeriod.startDate` are excluded (the `overlaps()` check). Items with `valid_from > reportingPeriod.endDate` are also excluded. Items soft-deleted (`deleted_at IS NOT NULL` on the `fixed_cost_items` table) are not loaded by the repository query.

---

## 5. Contract Income Pro-ration

### 5.1 Single Contract, Partial Month

Contract income is pro-rated by actual calendar days. The pro-ration formula resolves A-02: use actual calendar days in month, not a fixed 30-day divisor.

**Given:**
- Contract: `{ startDate: 2026-01-15, endDate: null (open), monthlyIncomeAmount: 2500.00 PLN }`
- Reporting period: `[2026-01-01, 2026-01-31]`

```
Contract active portion in January: [2026-01-15, 2026-01-31]

activeDays = ChronoUnit.DAYS.between(2026-01-15, 2026-02-01) = 17
             (exclusive end means Jan 15 through Jan 31 = 17 days)

daysInMonth = 31  (January 2026)

fraction = BigDecimal(17).divide(BigDecimal(31), 10, HALF_UP)
         = 0.5483870968

proRatedIncome = 2500.00 * 0.5483870968
              = 1370.967741... → setScale(2, HALF_UP) = 1370.97 PLN
```

### 5.2 Contract Spanning Multiple Months

When the reporting period spans multiple calendar months, each month is processed independently.

**Given:**
- Contract: `{ startDate: 2026-01-10, endDate: 2026-03-20, monthlyIncomeAmount: 2500.00 PLN }`
- Reporting period: `[2026-01-01, 2026-03-31]`

```
Contract active portion: [2026-01-10, 2026-03-20]

January [2026-01-10, 2026-01-31]:
  activeDays  = ChronoUnit.DAYS.between(2026-01-10, 2026-02-01) = 22
  daysInMonth = 31
  fraction    = 22 / 31 = 0.7096774194
  janIncome   = 2500.00 * 0.7096774194 = 1774.193548... → 1774.19 PLN

February [2026-02-01, 2026-02-28] (full month):
  activeDays  = ChronoUnit.DAYS.between(2026-02-01, 2026-03-01) = 28
  daysInMonth = 28
  fraction    = 28 / 28 = 1.0000000000
  febIncome   = 2500.00 * 1.0000000000 = 2500.00 PLN

March [2026-03-01, 2026-03-20]:
  activeDays  = ChronoUnit.DAYS.between(2026-03-01, 2026-03-21) = 20
  daysInMonth = 31
  fraction    = 20 / 31 = 0.6451612903
  marIncome   = 2500.00 * 0.6451612903 = 1612.903225... → 1612.90 PLN

totalContractIncome = 1774.19 + 2500.00 + 1612.90 = 5887.09 PLN
```

### 5.3 Multiple Simultaneous Contracts (Additive)

A property may have multiple simultaneously active contracts (open question A-06 resolved as: allowed, income is additive per BR-010 edge case 10 in Phase 1).

```
contract1Income = 1370.97 PLN
contract2Income =  800.00 PLN

totalContractIncome = 1370.97 + 800.00 = 2170.97 PLN
```

Currencies must match. `CurrencyMismatchException` is thrown before addition if they differ.

### 5.4 Java Implementation: `ContractIncomeCalculationService`

```java
package com.pms.contract.domain.service;

import com.pms.shared.money.CalculationScale;
import com.pms.shared.money.Money;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.YearMonth;
import java.time.temporal.ChronoUnit;
import java.util.*;

@Service
public class ContractIncomeCalculationService {

    /**
     * Calculate total pro-rated contract income for a property over a reporting period.
     *
     * For each active Contract that overlaps the reporting period:
     *   - Determine the contract's active portion within the period
     *   - Split by calendar month
     *   - Pro-rate each month by actual days
     *   - Sum across all contracts (additive per A-06 resolution)
     *
     * @param contracts       all Contract records for the property (ACTIVE status,
     *                        pre-filtered to those overlapping reportingPeriod)
     * @param reportingPeriod [startDate, endDate] inclusive
     * @return ContractIncomeResult with per-contract breakdown and source IDs
     */
    public ContractIncomeResult calculate(
            List<ContractData> contracts,
            DateRange reportingPeriod) {

        List<ContractIncomeLineItem> lineItems = new ArrayList<>();
        List<UUID> contractIds = new ArrayList<>();

        for (ContractData contract : contracts) {
            if (!overlapsReportingPeriod(contract, reportingPeriod)) continue;

            contractIds.add(contract.id());

            // Active portion = intersection of [contract.startDate, contract.endDate] with reportingPeriod
            LocalDate activeStart = contract.startDate().isAfter(reportingPeriod.startDate())
                    ? contract.startDate() : reportingPeriod.startDate();

            LocalDate contractEnd = contract.endDate() != null
                    ? contract.endDate() : reportingPeriod.endDate();
            LocalDate activeEnd = contractEnd.isBefore(reportingPeriod.endDate())
                    ? contractEnd : reportingPeriod.endDate();

            // Pro-rate by calendar month
            Money proRatedIncome = proRateByCalendarMonth(
                    contract.monthlyIncomeAmount(),
                    contract.currencyCode(),
                    activeStart,
                    activeEnd);

            long totalActiveDays = ChronoUnit.DAYS.between(activeStart, activeEnd.plusDays(1));
            long totalPeriodDays = ChronoUnit.DAYS.between(
                    reportingPeriod.startDate(), reportingPeriod.endDate().plusDays(1));

            lineItems.add(new ContractIncomeLineItem(
                    contract.id(),
                    activeStart,
                    activeEnd,
                    (int) totalActiveDays,
                    (int) totalPeriodDays,
                    new Money(contract.monthlyIncomeAmount(), contract.currencyCode()),
                    proRatedIncome
            ));
        }

        // Sum all contract incomes — CurrencyMismatchException thrown if currencies differ
        String currency = lineItems.isEmpty() ? "PLN" : lineItems.get(0).proRatedAmount().currencyCode();
        Money total = lineItems.stream()
                .map(ContractIncomeLineItem::proRatedAmount)
                .reduce(Money.zero(currency), Money::add);

        return new ContractIncomeResult(reportingPeriod, total, lineItems, contractIds);
    }

    /**
     * Pro-rate a monthly income amount over [activeStart, activeEnd] (inclusive)
     * by splitting on calendar month boundaries.
     */
    private Money proRateByCalendarMonth(
            BigDecimal monthlyAmount,
            String currencyCode,
            LocalDate activeStart,
            LocalDate activeEnd) {

        BigDecimal total = BigDecimal.ZERO;
        YearMonth currentMonth = YearMonth.from(activeStart);
        YearMonth endMonth = YearMonth.from(activeEnd);

        while (!currentMonth.isAfter(endMonth)) {
            LocalDate monthStart = currentMonth.atDay(1);
            LocalDate monthEnd   = currentMonth.atEndOfMonth();

            // Clamp to active range
            LocalDate segStart = activeStart.isAfter(monthStart) ? activeStart : monthStart;
            LocalDate segEnd   = activeEnd.isBefore(monthEnd)    ? activeEnd   : monthEnd;

            int daysInMonth = currentMonth.lengthOfMonth();
            long activeDays = ChronoUnit.DAYS.between(segStart, segEnd.plusDays(1));

            BigDecimal fraction = BigDecimal.valueOf(activeDays)
                    .divide(BigDecimal.valueOf(daysInMonth),
                            CalculationScale.DAY_FRACTION, CalculationScale.ROUNDING);

            BigDecimal segmentIncome = monthlyAmount.multiply(fraction)
                    .setScale(CalculationScale.STORAGE, CalculationScale.ROUNDING);

            total = total.add(segmentIncome);
            currentMonth = currentMonth.plusMonths(1);
        }

        return new Money(total, currencyCode);
    }

    private boolean overlapsReportingPeriod(ContractData contract, DateRange reportingPeriod) {
        boolean endedBefore = contract.endDate() != null
                && contract.endDate().isBefore(reportingPeriod.startDate());
        boolean startsAfter = contract.startDate().isAfter(reportingPeriod.endDate());
        return !endedBefore && !startsAfter;
    }
}
```

---

## 6. Complete Profit Formula

### 6.1 Formula Definition

```
grossProfit = totalContractIncome - totalUtilityCost - totalFixedCost

where:
  totalContractIncome = Σ proRatedIncome(c, period) for all active contracts c
  totalUtilityCost    = Σ utilityCost(u, period) for all MeterChains u
  totalFixedCost      = Σ proRatedFixedCost(f, period) for all active FixedCostItems f

  utilityCost(u, period) = Σ (consumedUnits(u, tariffSubPeriod) * tariff.pricePerUnit)
                            for each TariffSubPeriod within period

  marginPercentage = (grossProfit / totalContractIncome) * 100
                     -- null if totalContractIncome = 0 (division by zero guard)
```

All intermediate sums are accumulated at scale 6. Only the four final output values (`totalContractIncome`, `totalUtilityCost`, `totalFixedCost`, `grossProfit`) are rounded to scale 2. `marginPercentage` uses scale 4.

### 6.2 Worked Complete Example

**Property:** "Apartment A", reporting period 2026-01-01 to 2026-01-31

**Inputs:**
- 2 MeterChains: Electricity (kWh), ColdWater (m³)
- 1 Contract: 2500.00 PLN/month, active full month
- 2 FixedCostItems: "Insurance" 350.00 PLN/month, "Property Tax" 200.00 PLN/month
- No meter replacements in January
- No tariff changes in January

**Electricity consumption:**
```
Opening reading: { date: 2026-01-01, value: 5000.000000 }  (exact)
Closing reading: { date: 2026-01-31, value: 5134.419754 }  (exact)
Consumed: 5134.419754 - 5000.000000 = 134.419754 kWh
Tariff: 0.387500 PLN/kWh (full month, single tariff)

electricityCost (intermediate) = 134.419754 * 0.387500
                                = 52.087654...
                                  (exact: 134.419754 * 0.387500 = 52.08755... let's be precise:
                                   134.419754 * 0.3875 = 52.0876547...)
                 setScale(6)   = 52.087655 PLN
electricityCost (final)        = 52.087655 → setScale(2, HALF_UP) = 52.09 PLN
```

**ColdWater consumption:**
```
Opening reading: { date: 2026-01-01, value: 200.000000 }  (exact)
Closing reading: { date: 2026-01-31, value: 212.340000 }  (exact)
Consumed: 212.340000 - 200.000000 = 12.340000 m³
Tariff: 8.500000 PLN/m³ (full month, single tariff)

coldWaterCost (intermediate) = 12.340000 * 8.500000 = 104.890000 PLN
coldWaterCost (final)        = 104.890000 → setScale(2, HALF_UP) = 104.89 PLN
```

**Total utility cost:**
```
totalUtilityCost = 52.09 + 104.89 = 156.98 PLN
```

**Contract income:**
```
Contract active: [2026-01-01, 2026-01-31] = full month
activeDays = 31, daysInMonth = 31
fraction = 31/31 = 1.0000000000
proRatedIncome = 2500.00 * 1.0 = 2500.00 PLN
totalContractIncome = 2500.00 PLN
```

**Fixed costs:**
```
Insurance: full month → 350.00 PLN
Property Tax: full month → 200.00 PLN
totalFixedCost = 350.00 + 200.00 = 550.00 PLN
```

**Profit calculation:**
```
grossProfit = 2500.00 - 156.98 - 550.00 = 1793.02 PLN

marginPercentage = (1793.02 / 2500.00) * 100
                 = 0.71721 * 100
                 = BigDecimal(1793.02)
                   .divide(BigDecimal(2500.00), 6, HALF_UP)  → 0.717208
                   .multiply(BigDecimal(100))
                   .setScale(4, HALF_UP)
                 = 71.7208 %
```

### 6.3 `ProfitabilityCalculationService` Java Implementation

```java
package com.pms.profitability.domain.service;

import com.pms.shared.money.CalculationScale;
import com.pms.shared.money.Money;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDateTime;
import java.util.*;

@Service
public class ProfitabilityCalculationService {

    private final PropertyAuthorizationService authorizationService;
    private final MeterChainQueryService meterChainQueryService;
    private final TariffQueryService tariffQueryService;
    private final FixedCostQueryService fixedCostQueryService;
    private final ContractQueryService contractQueryService;
    private final ConsumptionCalculationService consumptionService;
    private final UtilityCostCalculationService utilityCostService;
    private final FixedCostCalculationService fixedCostService;
    private final ContractIncomeCalculationService contractIncomeService;
    private final ProfitabilitySnapshotRepository snapshotRepository;

    // Constructor injection omitted for brevity — all fields are @Autowired via constructor

    /**
     * Calculate profitability for a property over a reporting period.
     *
     * This method is read-only — it does not persist any snapshot.
     * Snapshot persistence is a separate explicit action (POST .../calculate).
     *
     * Traceability: the returned ProfitabilityResult contains the IDs of every
     * database row consulted during the calculation.
     */
    @Transactional(readOnly = true)
    public ProfitabilityResult calculate(
            UUID propertyId,
            DateRange reportingPeriod,
            UUID requestedByUserId) {

        long startMs = System.currentTimeMillis();

        // 1. Verify property exists and requesting user has access
        authorizationService.verifyAccess(propertyId, requestedByUserId);

        // 2. Load all MeterChains for the property (active chains only)
        List<MeterChainData> meterChains = meterChainQueryService
                .findActiveChains(propertyId);

        // 3. Calculate utility costs for each MeterChain
        List<UtilityCostResult> utilityCostResults = new ArrayList<>();
        for (MeterChainData chain : meterChains) {
            List<UtilityTariffData> tariffs = tariffQueryService
                    .findTariffsOverlapping(propertyId, chain.utilityType(), reportingPeriod);
            UtilityCostResult costResult = utilityCostService.calculate(chain, tariffs, reportingPeriod);
            utilityCostResults.add(costResult);
        }

        // 4. Calculate fixed costs
        List<FixedCostItemData> fixedCostItems = fixedCostQueryService
                .findItemsWithPeriodsOverlapping(propertyId, reportingPeriod);
        FixedCostResult fixedCostResult = fixedCostService.calculate(fixedCostItems, reportingPeriod);

        // 5. Calculate contract income
        List<ContractData> contracts = contractQueryService
                .findActiveContractsOverlapping(propertyId, reportingPeriod);
        ContractIncomeResult incomeResult = contractIncomeService.calculate(contracts, reportingPeriod);

        // 6. Aggregate totals — all at scale 2 (already rounded by sub-services)
        Money totalUtilityCost = utilityCostResults.stream()
                .map(UtilityCostResult::totalCost)
                .reduce(Money.zero(determineCurrency(utilityCostResults, incomeResult)), Money::add);

        Money totalFixedCost  = fixedCostResult.total();
        Money totalIncome     = incomeResult.total();

        // grossProfit = income - utilityCost - fixedCost
        Money grossProfit = totalIncome
                .subtract(totalUtilityCost)
                .subtract(totalFixedCost);

        // marginPercentage: null when totalIncome = 0
        BigDecimal marginPercentage = null;
        if (!totalIncome.isZero()) {
            marginPercentage = grossProfit.amount()
                    .divide(totalIncome.amount(), 6, RoundingMode.HALF_UP)
                    .multiply(BigDecimal.valueOf(100))
                    .setScale(CalculationScale.MARGIN, CalculationScale.ROUNDING);
        }

        // 7. Determine overall data quality
        DataQuality overallQuality = deriveOverallQuality(utilityCostResults);

        // 8. Collect all source row IDs for traceability
        CalculationInputs inputs = buildCalculationInputs(
                utilityCostResults, fixedCostResult, incomeResult, meterChains);

        // 9. Collect all warnings
        List<CalculationWarning> allWarnings = collectAllWarnings(utilityCostResults);

        long durationMs = System.currentTimeMillis() - startMs;

        return new ProfitabilityResult(
                propertyId,
                reportingPeriod,
                totalIncome,
                totalUtilityCost,
                totalFixedCost,
                grossProfit,
                marginPercentage,
                overallQuality,
                !allWarnings.isEmpty(),
                allWarnings,
                inputs,
                utilityCostResults,
                fixedCostResult.lineItems(),
                incomeResult.lineItems(),
                LocalDateTime.now(),
                requestedByUserId,
                (int) durationMs
        );
    }

    /**
     * Calculate and persist a snapshot for audit trail purposes.
     * Called by POST /properties/{id}/profitability/calculate
     * and by the async recalculation handler.
     */
    @Transactional
    public ProfitabilitySnapshot calculateAndPersist(
            UUID propertyId,
            DateRange reportingPeriod,
            UUID requestedByUserId) {

        ProfitabilityResult result = calculate(propertyId, reportingPeriod, requestedByUserId);

        ProfitabilitySnapshot snapshot = ProfitabilitySnapshot.from(result);
        return snapshotRepository.save(snapshot);
    }

    private DataQuality deriveOverallQuality(List<UtilityCostResult> results) {
        boolean anyIncomplete    = results.stream().anyMatch(r -> r.dataQuality() == DataQuality.INCOMPLETE);
        boolean anyInterpolated  = results.stream().anyMatch(r -> r.dataQuality() == DataQuality.INTERPOLATED);
        boolean someIncomplete   = anyIncomplete && results.stream().anyMatch(r -> r.dataQuality() == DataQuality.COMPLETE);

        if (someIncomplete) return DataQuality.PARTIAL;
        if (anyIncomplete)  return DataQuality.INCOMPLETE;
        if (anyInterpolated) return DataQuality.INTERPOLATED;
        return DataQuality.COMPLETE;
    }

    private CalculationInputs buildCalculationInputs(
            List<UtilityCostResult> utilityCosts,
            FixedCostResult fixedCosts,
            ContractIncomeResult income,
            List<MeterChainData> chains) {

        List<UUID> readingIds = utilityCosts.stream()
                .flatMap(u -> u.sourceReadingIds().stream())
                .distinct().toList();

        List<UUID> tariffIds = utilityCosts.stream()
                .flatMap(u -> u.sourceTariffIds().stream())
                .distinct().toList();

        List<UUID> contractIds = income.sourceContractIds();
        List<UUID> fixedCostPeriodIds = fixedCosts.sourcePeriodIds();
        List<UUID> meterChainIds = chains.stream().map(MeterChainData::id).toList();

        List<InterpolatedSegmentRef> interpolatedSegments = utilityCosts.stream()
                .flatMap(u -> u.segments().stream())
                .filter(s -> s.dataQuality() == DataQuality.INTERPOLATED)
                .map(s -> new InterpolatedSegmentRef(s.meterChainId(), s.periodStart(), s.periodEnd()))
                .toList();

        return new CalculationInputs(
                readingIds, tariffIds, contractIds, fixedCostPeriodIds,
                meterChainIds, interpolatedSegments);
    }
}
```

---

## 7. Missing Readings — INCOMPLETE_DATA

### 7.1 Detection Rules

A `ConsumptionResult` has `dataQuality = INCOMPLETE` when any of the following are true:

1. No readings at all exist for any meter in the `MeterChain` during or adjacent to the reporting period. The gap covers the entire period.
2. A reading gap exists within the reporting period: there is a sub-interval where no readings exist on either side to bracket it, making interpolation impossible.
3. The only available reading for a meter is its initial installation reading, and no second reading exists to compute consumption against.
4. A `MeterSegment` has no readings for the meter that was active during that sub-period.

### 7.2 DataQuality Enum

```java
package com.pms.profitability.domain.model;

public enum DataQuality {

    /**
     * All data present. Every reading boundary has exact readings.
     * Result is precisely correct given the recorded meter values.
     */
    COMPLETE,

    /**
     * At least one boundary value was linearly interpolated between two real readings.
     * Result is an estimate based on assumed linear consumption between readings.
     * This is the normal case when billing periods do not align with reading dates.
     */
    INTERPOLATED,

    /**
     * A meter or meter chain has no readings (or insufficient readings) for the period.
     * The affected utility cost cannot be computed.
     * The returned result excludes this utility's cost — it is not set to zero.
     */
    INCOMPLETE,

    /**
     * Some MeterChains have COMPLETE or INTERPOLATED quality;
     * others have INCOMPLETE quality. The total utility cost is partial —
     * it represents only the utilities for which data exists.
     */
    PARTIAL
}
```

### 7.3 Never Return Silent Zero

This rule is absolute. Any path through the codebase that would produce a `BigDecimal.ZERO` cost for an `INCOMPLETE` segment must instead produce `null` for `consumedUnits` and flag the segment.

The API response `warnings` array must describe every gap:

```json
{
  "warnings": [
    {
      "type": "MISSING_READINGS",
      "utilityType": "COLD_WATER",
      "meterChainId": "uuid-of-chain",
      "affectedFrom": "2026-01-01",
      "affectedTo": "2026-01-31",
      "message": "No readings found for ColdWater meter chain in reporting period. Utility cost for this chain is excluded from the total."
    }
  ]
}
```

The `totalUtilityCost` in the summary will be understated by the excluded utility. The `dataQuality` field signals this to the API consumer.

### 7.4 Supporting Records

```java
package com.pms.profitability.domain.model;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

/**
 * One segment of consumption for one physical meter within a reporting period.
 * A reporting period may produce multiple segments:
 *   - One per physical meter (when a replacement occurred)
 *   - One per tariff boundary (when tariff changed mid-period)
 */
public record ConsumptionSegment(
    UUID meterId,
    LocalDate segmentStart,
    LocalDate segmentEnd,

    /**
     * Opening meter value at segmentStart.
     * null if this is a GAP segment (could not be determined).
     */
    BigDecimal openingValue,

    /**
     * Closing meter value at segmentEnd.
     * null if this is a GAP segment.
     */
    BigDecimal closingValue,

    /**
     * Units consumed in this segment.
     * null when method == GAP — never zero for a gap.
     */
    BigDecimal consumedUnits,

    /** How the boundary values were obtained. */
    InterpolationMethod method,

    /** IDs of meter_readings rows consulted for this segment (for snapshot traceability). */
    List<UUID> sourceReadingIds,

    /** Warnings about this segment (gaps, anomalies). */
    List<String> warnings
) {
    /** Factory: create a gap segment (no data available). */
    public static ConsumptionSegment gap(
            UUID meterId, LocalDate start, LocalDate end, String warning) {
        return new ConsumptionSegment(meterId, start, end,
                null, null, null, InterpolationMethod.GAP,
                List.of(), List.of(warning));
    }

    /** Factory: create an invalid segment (data integrity issue). */
    public static ConsumptionSegment invalid(
            UUID meterId, LocalDate start, LocalDate end, String warning) {
        return new ConsumptionSegment(meterId, start, end,
                null, null, null, InterpolationMethod.INVALID,
                List.of(), List.of(warning));
    }

    public boolean hasGap() {
        return method == InterpolationMethod.GAP;
    }

    public boolean isInvalid() {
        return method == InterpolationMethod.INVALID;
    }
}
```

```java
package com.pms.profitability.domain.model;

public enum InterpolationMethod {
    /** Both opening and closing values come from exact meter readings on those dates. */
    EXACT,

    /** At least one boundary value was linearly interpolated between surrounding readings. */
    INTERPOLATED,

    /** No readings available to bracket one or both boundaries — consumption unknown. */
    GAP,

    /** Readings exist but violate monotonicity (BR-004) — data integrity issue. */
    INVALID
}
```

---

## 8. Corrected Readings

### 8.1 Correction Model

A reading correction creates a new `meter_readings` row with the corrected value. The original row is never deleted (immutable audit trail, NFR-010). The superseded row is flagged so calculation queries exclude it.

**Recommended schema addition to `metering.meter_readings`:**

```sql
-- Added in a Flyway migration after initial schema
ALTER TABLE metering.meter_readings
    ADD COLUMN is_superseded BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN correction_of UUID NULL;
    -- logical FK to metering.meter_readings.id (self-referential, no DB constraint)

-- When a correction is created: UPDATE SET is_superseded = TRUE on the original row.
-- All calculation queries add: WHERE is_superseded = FALSE
```

**Calculation query filter:**

```sql
SELECT reading_date, reading_value, id
FROM metering.meter_readings
WHERE meter_chain_id = :meterChainId
  AND is_superseded = FALSE
  AND reading_date BETWEEN :periodStart AND :periodEnd
ORDER BY reading_date ASC;
```

**Java representation:**

```java
public record MeterReadingData(
    UUID id,
    UUID meterId,
    UUID meterChainId,
    BigDecimal readingValue,     // scale 6
    LocalDate readingDate,
    boolean isSuperseded,        // always false in calculation queries
    UUID correctionOf            // null for original readings
) {}
```

### 8.2 Recalculation Trigger

When a corrected reading is saved, the following sequence executes:

```
1. User submits POST /api/v1/meter-chains/{meterChainId}/readings/corrections
   Body: { originalReadingId: uuid, correctedValue: "5128.000000", reason: "typo" }

2. MeteringService.correctReading(meterChainId, userId, request):
   @Transactional begins
   a. Load original reading — verify it belongs to this chain and user owns the property.
   b. Validate correctedValue >= previous reading value (if original was not the first reading).
   c. Validate correctedValue <= next reading value (if one exists), or flag as DATA_INTEGRITY_ISSUE.
   d. UPDATE meter_readings SET is_superseded = TRUE WHERE id = :originalReadingId
   e. INSERT INTO meter_readings (... correctionOf = :originalReadingId, is_superseded = FALSE ...)
   f. Raise MeterReadingCorrected domain event.
   g. Outbox listener: INSERT INTO shared.outbox_events (event_type = 'metering.meter-reading.corrected')
   @Transactional commits

3. OutboxWorker dispatches 'metering.meter-reading.corrected' to ProfitabilityEventConsumer.

4. ProfitabilityEventConsumer.onMeterReadingCorrected(event):
   a. Idempotency check (processed_events table).
   b. Mark all profitability_snapshots as stale:
      UPDATE profitability.profitability_snapshots
      SET invalidated_at = NOW()
      WHERE property_id = :propertyId
        AND period_end >= :correctedReadingDate
        AND invalidated_at IS NULL
   c. Commit.
```

### 8.3 Which Snapshots to Invalidate

A corrected reading at date `D` affects all periods that used that reading as either an opening or closing value.

**Rule:** Invalidate all snapshots where `period_end >= correctedReadingDate`.

Rationale: A reading at date D can be the closing reading for any period ending on or after D (if D was the most recent reading), and the opening reading for any period starting before D (if D falls within the period). Invalidating from D forward is conservative and correct.

```java
// In ProfitabilityEventConsumer
private void markSnapshotsStale(UUID propertyId, LocalDate affectedFromDate) {
    int rowsUpdated = snapshotRepository.markStaleFromDate(propertyId, affectedFromDate);
    log.info("Marked {} snapshots as stale for property {} from {}",
             rowsUpdated, propertyId, affectedFromDate);
}
```

```sql
-- Repository query
UPDATE profitability.profitability_snapshots
SET invalidated_at = NOW()
WHERE property_id = :propertyId
  AND period_end >= :affectedFromDate
  AND invalidated_at IS NULL
RETURNING id;
```

---

## 9. Historical Recalculation Strategy

### 9.1 Events That Trigger Recalculation

| Integration Event | Source Module | Affected Snapshots | Invalidation Condition |
|---|---|---|---|
| `metering.meter-reading.recorded` | MeteringModule | All for property | `period_end >= readingDate` |
| `metering.meter-reading.corrected` | MeteringModule | All for property | `period_end >= correctedReadingDate` |
| `metering.meter.replaced` | MeteringModule | All for property | `period_end >= replacementDate` |
| `metering.tariff.created` | MeteringModule | All for property | `period_end >= tariff.validFrom` |
| `fixed-cost.period.started` | FixedCostModule | All for property | `period_end >= period.validFrom` |
| `fixed-cost.period.closed` | FixedCostModule | All for property | `period_end >= period.validTo` |
| `contract.created` | ContractModule | All for property | `period_end >= contract.startDate` |
| `contract.terminated` | ContractModule | All for property | `period_end >= contract.terminationDate` |

### 9.2 Stale Snapshot Strategy (V1)

V1 uses on-demand calculation. Snapshots exist in the schema for audit purposes but are not auto-refreshed in the background.

- `GET /properties/{id}/profitability` always recalculates fresh (does not use snapshot cache).
- `POST /properties/{id}/profitability/calculate` explicitly calculates and saves a snapshot.
- Event handlers mark existing snapshots `invalidated_at = NOW()` as a signal to the UI.
- There is no background recalculation job in V1.

**V1 flow:**
```
User requests GET /properties/{id}/profitability?from=2026-01-01&to=2026-01-31
→ ProfitabilityCalculationService.calculate() runs fresh
→ Returns ProfitabilityResult (not persisted unless user explicitly requests snapshot)
→ If is_stale=true on existing snapshot, API response includes isStale: true
```

### 9.3 Snapshot as Audit Trail (V2)

V2 adds a background recalculation job that processes stale snapshots asynchronously.

- Each snapshot is immutable after creation. `invalidated_at` is the only mutable column.
- A "current" snapshot is the one with `invalidated_at IS NULL` for a given `(property_id, period_start, period_end)`.
- Old snapshots (with non-null `invalidated_at`) are retained permanently — they form the historical record of what was calculated and when.
- `calculated_by_user_id` records who triggered the calculation.
- `calculation_inputs` JSONB records exactly which DB rows were used.

### 9.4 ShedLock per Property

Concurrent recalculation for the same property must be prevented to avoid duplicate snapshots and race conditions. ShedLock is configured with a per-property lock name.

```java
package com.pms.profitability.infrastructure.event;

import net.javacrumbs.shedlock.core.LockProvider;
import net.javacrumbs.shedlock.core.SimpleLock;
import net.javacrumbs.shedlock.core.LockConfiguration;
import java.time.Duration;
import java.time.Instant;

@Component
@Slf4j
public class ProfitabilityRecalculationHandler {

    private final LockProvider lockProvider;
    private final ProfitabilityCalculationService calculationService;
    private final ProfitabilitySnapshotRepository snapshotRepository;

    public ProfitabilityRecalculationHandler(
            LockProvider lockProvider,
            ProfitabilityCalculationService calculationService,
            ProfitabilitySnapshotRepository snapshotRepository) {
        this.lockProvider = lockProvider;
        this.calculationService = calculationService;
        this.snapshotRepository = snapshotRepository;
    }

    /**
     * Handles outbox-dispatched integration events that affect profitability.
     * Called by OutboxDispatcher — runs in its own @Transactional transaction.
     *
     * Uses ShedLock to prevent concurrent recalculation for the same property.
     */
    public void onMeterReadingRecorded(MeterReadingRecordedIntegrationEvent event) {
        handleWithLock(event.propertyId(), () -> markSnapshotsStale(
                event.propertyId(), event.readingDate()));
    }

    public void onTariffCreated(TariffCreatedIntegrationEvent event) {
        handleWithLock(event.propertyId(), () -> markSnapshotsStale(
                event.propertyId(), event.validFrom()));
    }

    public void onContractCreated(ContractCreatedIntegrationEvent event) {
        handleWithLock(event.propertyId(), () -> markSnapshotsStale(
                event.propertyId(), event.startDate()));
    }

    public void onFixedCostPeriodStarted(FixedCostPeriodStartedIntegrationEvent event) {
        handleWithLock(event.propertyId(), () -> markSnapshotsStale(
                event.propertyId(), event.validFrom()));
    }

    private void handleWithLock(UUID propertyId, Runnable action) {
        String lockName = "profitability-recalc-" + propertyId;
        LockConfiguration config = new LockConfiguration(
                Instant.now(),
                lockName,
                Duration.ofSeconds(30),   // lock at most 30s
                Duration.ofMillis(500));   // lock at least 500ms

        Optional<SimpleLock> lock = lockProvider.lock(config);
        if (lock.isPresent()) {
            try {
                action.run();
            } finally {
                lock.get().unlock();
            }
        } else {
            // Another instance is processing this property — skip (idempotent, will be retried)
            log.debug("Could not acquire lock for property {} — skipping stale marking", propertyId);
        }
    }

    @Transactional
    private void markSnapshotsStale(UUID propertyId, LocalDate fromDate) {
        int count = snapshotRepository.markStaleFromDate(propertyId, fromDate);
        log.info("Marked {} snapshots stale for property {} from date {}", count, propertyId, fromDate);
    }
}
```

---

## 10. ProfitabilitySnapshot Persistence

### 10.1 Snapshot Entity

```java
package com.pms.profitability.infrastructure.persistence;

import jakarta.persistence.*;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.UUID;

@Entity
@Table(name = "profitability_snapshots", schema = "profitability")
@org.hibernate.annotations.Immutable  // only invalidated_at and is_stale are mutable
public class ProfitabilitySnapshotJpaEntity {

    @Id
    @Column(columnDefinition = "uuid")
    private UUID id;

    @Column(name = "property_id", nullable = false, columnDefinition = "uuid")
    private UUID propertyId;

    @Column(name = "period_start", nullable = false)
    private LocalDate periodStart;

    @Column(name = "period_end", nullable = false)
    private LocalDate periodEnd;

    // --- Financial results (scale 2) ---

    @Column(name = "total_contract_income", nullable = false, precision = 20, scale = 2)
    private BigDecimal totalContractIncome;

    @Column(name = "income_currency_code", nullable = false, length = 3)
    private String incomeCurrencyCode;

    @Column(name = "total_utility_cost", nullable = false, precision = 20, scale = 2)
    private BigDecimal totalUtilityCost;

    @Column(name = "total_fixed_cost", nullable = false, precision = 20, scale = 2)
    private BigDecimal totalFixedCost;

    @Column(name = "gross_profit", nullable = false, precision = 20, scale = 2)
    private BigDecimal grossProfit;

    @Column(name = "margin_percentage", nullable = true, precision = 10, scale = 4)
    private BigDecimal marginPercentage;  // null when income = 0

    @Column(name = "currency_code", nullable = false, length = 3)
    private String currencyCode;

    // --- Data quality ---

    @Enumerated(EnumType.STRING)
    @Column(name = "data_quality", nullable = false, length = 20)
    private DataQuality dataQuality;

    @Column(name = "has_warnings", nullable = false)
    private boolean hasWarnings;

    // --- Traceability JSONB ---

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "calculation_inputs", nullable = false, columnDefinition = "jsonb")
    private CalculationInputs calculationInputs;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "warnings_detail", nullable = true, columnDefinition = "jsonb")
    private List<CalculationWarningRecord> warningsDetail;

    // --- Audit ---

    @Column(name = "is_stale", nullable = false)
    private boolean isStale;

    @Column(name = "invalidated_at")
    private LocalDateTime invalidatedAt;

    @Column(name = "calculated_by_user_id", columnDefinition = "uuid")
    private UUID calculatedByUserId;

    @Column(name = "calculated_at", nullable = false)
    private LocalDateTime calculatedAt;

    @Column(name = "calculation_duration_ms", nullable = false)
    private int calculationDurationMs;

    // --- Factory method ---

    public static ProfitabilitySnapshotJpaEntity from(ProfitabilityResult result) {
        ProfitabilitySnapshotJpaEntity e = new ProfitabilitySnapshotJpaEntity();
        e.id = UUID.randomUUID();
        e.propertyId = result.propertyId();
        e.periodStart = result.reportingPeriod().startDate();
        e.periodEnd   = result.reportingPeriod().endDate();
        e.totalContractIncome = result.totalContractIncome().amount();
        e.incomeCurrencyCode  = result.totalContractIncome().currencyCode();
        e.totalUtilityCost    = result.totalUtilityCost().amount();
        e.totalFixedCost      = result.totalFixedCost().amount();
        e.grossProfit         = result.grossProfit().amount();
        e.marginPercentage    = result.marginPercentage();
        e.currencyCode        = result.totalContractIncome().currencyCode();
        e.dataQuality         = result.dataQuality();
        e.hasWarnings         = result.hasWarnings();
        e.calculationInputs   = result.calculationInputs();
        e.isStale             = false;
        e.calculatedByUserId  = result.requestedByUserId();
        e.calculatedAt        = result.calculatedAt();
        e.calculationDurationMs = result.calculationDurationMs();
        return e;
    }
}
```

### 10.2 Enhanced Schema DDL

The Phase 4 schema for `profitability_snapshots` is extended to support the full audit trail:

```sql
-- V7b__enhance_profitability_snapshots.sql
-- Extends the V7 table to include full calculation traceability per Phase 7 design.

ALTER TABLE profitability.profitability_snapshots
    ADD COLUMN IF NOT EXISTS total_contract_income  NUMERIC(20,2) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS income_currency_code   CHAR(3)       NOT NULL DEFAULT 'PLN',
    ADD COLUMN IF NOT EXISTS total_utility_cost     NUMERIC(20,2) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS total_fixed_cost       NUMERIC(20,2) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS gross_profit           NUMERIC(20,2) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS margin_percentage      NUMERIC(10,4) NULL,
    ADD COLUMN IF NOT EXISTS data_quality           VARCHAR(20)   NOT NULL DEFAULT 'COMPLETE',
    ADD COLUMN IF NOT EXISTS has_warnings           BOOLEAN       NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS calculation_inputs     JSONB         NULL,
    ADD COLUMN IF NOT EXISTS warnings_detail        JSONB         NULL,
    ADD COLUMN IF NOT EXISTS is_stale               BOOLEAN       NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS calculated_by_user_id  UUID          NULL,
    ADD COLUMN IF NOT EXISTS calculation_duration_ms INT          NULL;

-- Rename computed_at to calculated_at for naming consistency with Java entity
ALTER TABLE profitability.profitability_snapshots
    RENAME COLUMN computed_at TO calculated_at;

-- Add data quality constraint
ALTER TABLE profitability.profitability_snapshots
    ADD CONSTRAINT ck_profitability_snapshots_quality
        CHECK (data_quality IN ('COMPLETE', 'INTERPOLATED', 'INCOMPLETE', 'PARTIAL'));

-- Index for stale snapshot identification (event handler queries)
CREATE INDEX ix_profitability_snapshots_stale
    ON profitability.profitability_snapshots (property_id, period_end)
    WHERE is_stale = FALSE AND invalidated_at IS NULL;

-- GIN index on calculation_inputs JSONB for traceability queries
-- (e.g., "which snapshots used reading X?")
CREATE INDEX ix_profitability_snapshots_inputs_gin
    ON profitability.profitability_snapshots USING gin (calculation_inputs);
```

### 10.3 CalculationInputs JSONB Structure

```json
{
  "readingIds": [
    "b2c3d4e5-0002-0002-0002-000000000002",
    "c3d4e5f6-0003-0003-0003-000000000003"
  ],
  "tariffIds": [
    "t1t1t1t1-0021-0021-0021-000000000021",
    "t2t2t2t2-0022-0022-0022-000000000022"
  ],
  "contractIds": [
    "cc1cc1cc-0031-0031-0031-000000000031"
  ],
  "fixedCostPeriodIds": [
    "fp1fp1fp-0071-0071-0071-000000000071",
    "fp2fp2fp-0072-0072-0072-000000000072"
  ],
  "meterChainIds": [
    "a1b2c3d4-0001-0001-0001-000000000001",
    "a2b3c4d5-0002-0002-0002-000000000002"
  ],
  "interpolatedSegments": [
    {
      "meterChainId": "a1b2c3d4-0001-0001-0001-000000000001",
      "segmentStart": "2026-01-01",
      "segmentEnd": "2026-01-14",
      "reason": "No exact reading at period boundary; interpolated between 2025-12-28 and 2026-01-15"
    }
  ]
}
```

**Traceability guarantee:** Given a `ProfitabilitySnapshot`, it is possible to reconstruct the exact calculation by reloading only the rows identified in `calculationInputs`. This satisfies the audit requirement (NFR-010, NFR-015) and enables debugging of historical disagreements.

---

## 11. API Response Structure

### 11.1 GET /properties/{id}/profitability?from=2026-01-01&to=2026-01-31

```json
{
  "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
  "period": {
    "from": "2026-01-01",
    "to": "2026-01-31"
  },
  "calculatedAt": "2026-03-16T10:23:45.123Z",
  "dataQuality": "INTERPOLATED",
  "summary": {
    "totalContractIncome": { "amount": "2500.00", "currency": "PLN" },
    "totalUtilityCost":    { "amount": "156.98",  "currency": "PLN" },
    "totalFixedCost":      { "amount": "550.00",  "currency": "PLN" },
    "grossProfit":         { "amount": "1793.02", "currency": "PLN" },
    "marginPercentage":    "71.7208"
  },
  "utilities": [
    {
      "utilityType": "ELECTRICITY",
      "meterChainId": "a1b2c3d4-0001-0001-0001-000000000001",
      "unitOfMeasure": "kWh",
      "consumedUnits": "134.419754",
      "cost": { "amount": "52.09", "currency": "PLN" },
      "dataQuality": "EXACT",
      "segments": [
        {
          "tariffId": "t2t2t2t2-0022-0022-0022-000000000022",
          "periodFrom": "2026-01-01",
          "periodTo": "2026-01-31",
          "consumedUnits": "134.419754",
          "pricePerUnit": "0.387500",
          "cost": { "amount": "52.09", "currency": "PLN" },
          "interpolationMethod": "EXACT"
        }
      ]
    },
    {
      "utilityType": "COLD_WATER",
      "meterChainId": "a2b3c4d5-0002-0002-0002-000000000002",
      "unitOfMeasure": "m3",
      "consumedUnits": "12.340000",
      "cost": { "amount": "104.89", "currency": "PLN" },
      "dataQuality": "EXACT",
      "segments": [
        {
          "tariffId": "tw1tw1tw-0023-0023-0023-000000000023",
          "periodFrom": "2026-01-01",
          "periodTo": "2026-01-31",
          "consumedUnits": "12.340000",
          "pricePerUnit": "8.500000",
          "cost": { "amount": "104.89", "currency": "PLN" },
          "interpolationMethod": "EXACT"
        }
      ]
    }
  ],
  "contracts": [
    {
      "contractId": "cc1cc1cc-0031-0031-0031-000000000031",
      "periodFrom": "2026-01-01",
      "periodTo": "2026-01-31",
      "activeDays": 31,
      "daysInPeriod": 31,
      "monthlyAmount": { "amount": "2500.00", "currency": "PLN" },
      "proRatedAmount": { "amount": "2500.00", "currency": "PLN" }
    }
  ],
  "fixedCosts": [
    {
      "fixedCostItemId": "fc1fc1fc-0061-0061-0061-000000000061",
      "name": "Insurance",
      "periodFrom": "2026-01-01",
      "periodTo": "2026-01-31",
      "activeDays": 31,
      "monthlyAmount": { "amount": "350.00", "currency": "PLN" },
      "proRatedAmount": { "amount": "350.00", "currency": "PLN" }
    },
    {
      "fixedCostItemId": "fc2fc2fc-0062-0062-0062-000000000062",
      "name": "Property Tax",
      "periodFrom": "2026-01-01",
      "periodTo": "2026-01-31",
      "activeDays": 31,
      "monthlyAmount": { "amount": "200.00", "currency": "PLN" },
      "proRatedAmount": { "amount": "200.00", "currency": "PLN" }
    }
  ],
  "warnings": [],
  "isStale": false,
  "snapshotId": null
}
```

### 11.2 Response with INCOMPLETE Data and Tariff Gap Warning

```json
{
  "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
  "period": { "from": "2026-01-01", "to": "2026-01-31" },
  "calculatedAt": "2026-03-16T10:23:45.123Z",
  "dataQuality": "PARTIAL",
  "summary": {
    "totalContractIncome": { "amount": "2500.00", "currency": "PLN" },
    "totalUtilityCost":    { "amount": "52.09",   "currency": "PLN" },
    "totalFixedCost":      { "amount": "550.00",  "currency": "PLN" },
    "grossProfit":         { "amount": "1897.91", "currency": "PLN" },
    "marginPercentage":    "75.9164"
  },
  "utilities": [
    {
      "utilityType": "ELECTRICITY",
      "meterChainId": "a1b2c3d4-0001-0001-0001-000000000001",
      "unitOfMeasure": "kWh",
      "consumedUnits": "134.419754",
      "cost": { "amount": "52.09", "currency": "PLN" },
      "dataQuality": "EXACT",
      "segments": [ "..." ]
    },
    {
      "utilityType": "COLD_WATER",
      "meterChainId": "a2b3c4d5-0002-0002-0002-000000000002",
      "unitOfMeasure": "m3",
      "consumedUnits": null,
      "cost": null,
      "dataQuality": "INCOMPLETE",
      "segments": []
    }
  ],
  "contracts": [ "..." ],
  "fixedCosts": [ "..." ],
  "warnings": [
    {
      "type": "MISSING_READINGS",
      "utilityType": "COLD_WATER",
      "meterChainId": "a2b3c4d5-0002-0002-0002-000000000002",
      "affectedFrom": "2026-01-01",
      "affectedTo": "2026-01-31",
      "message": "No readings found for ColdWater meter chain in reporting period. Utility cost for this chain is excluded from the total."
    },
    {
      "type": "TARIFF_GAP",
      "utilityType": "GAS",
      "meterChainId": "a3b4c5d6-0003-0003-0003-000000000003",
      "affectedFrom": "2026-01-01",
      "affectedTo": "2026-01-10",
      "message": "No tariff defined for GAS from 2026-01-01 to 2026-01-10. Cost for this sub-period is 0."
    }
  ],
  "isStale": false
}
```

### 11.3 POST /properties/{id}/profitability/calculate

Explicitly runs the calculation and persists a snapshot.

**Request:** `POST /api/v1/properties/{propertyId}/profitability/calculate`
```json
{
  "from": "2026-01-01",
  "to": "2026-01-31"
}
```

**Response 201 Created:**
```json
{
  "snapshotId": "snap1234-0001-0001-0001-000000000001",
  "propertyId": "d4e5f6a7-0004-0004-0004-000000000004",
  "period": { "from": "2026-01-01", "to": "2026-01-31" },
  "calculatedAt": "2026-03-16T10:23:45.123Z",
  "dataQuality": "COMPLETE",
  "summary": {
    "totalContractIncome": { "amount": "2500.00", "currency": "PLN" },
    "totalUtilityCost":    { "amount": "156.98",  "currency": "PLN" },
    "totalFixedCost":      { "amount": "550.00",  "currency": "PLN" },
    "grossProfit":         { "amount": "1793.02", "currency": "PLN" },
    "marginPercentage":    "71.7208"
  },
  "calculationDurationMs": 42,
  "isStale": false
}
```

### 11.4 Controller Implementation

```java
package com.pms.profitability.api;

import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;
import java.time.LocalDate;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/properties/{propertyId}/profitability")
public class ProfitabilityController {

    private final ProfitabilityCalculationService calculationService;
    private final ProfitabilityResponseMapper responseMapper;

    public ProfitabilityController(
            ProfitabilityCalculationService calculationService,
            ProfitabilityResponseMapper responseMapper) {
        this.calculationService = calculationService;
        this.responseMapper = responseMapper;
    }

    /**
     * GET /api/v1/properties/{propertyId}/profitability?from=2026-01-01&to=2026-01-31
     *
     * Always recalculates fresh in V1 (no snapshot cache).
     * Returns 200 even for INCOMPLETE data — warnings describe the gaps.
     */
    @GetMapping
    @PreAuthorize("@propertyAccessGuard.canAccess(#propertyId, authentication)")
    public ProfitabilityResponse getProfitability(
            @PathVariable UUID propertyId,
            @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate from,
            @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate to,
            @AuthenticationPrincipal JwtPrincipal principal) {

        validateDateRange(from, to);
        DateRange period = new DateRange(from, to);

        ProfitabilityResult result = calculationService.calculate(
                propertyId, period, principal.userId());

        return responseMapper.toResponse(result);
    }

    /**
     * POST /api/v1/properties/{propertyId}/profitability/calculate
     *
     * Explicitly calculates and persists a snapshot for the given period.
     * Returns 201 Created with the snapshot ID and summary.
     */
    @PostMapping("/calculate")
    @PreAuthorize("@propertyAccessGuard.canAccess(#propertyId, authentication)")
    @ResponseStatus(HttpStatus.CREATED)
    public ProfitabilitySnapshotResponse calculateAndSave(
            @PathVariable UUID propertyId,
            @RequestBody @Valid CalculateProfitabilityRequest request,
            @AuthenticationPrincipal JwtPrincipal principal) {

        validateDateRange(request.from(), request.to());
        DateRange period = new DateRange(request.from(), request.to());

        ProfitabilitySnapshot snapshot = calculationService.calculateAndPersist(
                propertyId, period, principal.userId());

        return responseMapper.toSnapshotResponse(snapshot);
    }

    private void validateDateRange(LocalDate from, LocalDate to) {
        if (from == null || to == null)
            throw new ValidationException("INVALID_DATE_RANGE", "from and to are required");
        if (from.isAfter(to))
            throw new ValidationException("INVALID_DATE_RANGE",
                    "from (%s) must not be after to (%s)".formatted(from, to));
        if (ChronoUnit.DAYS.between(from, to) > 366 * 5)
            throw new ValidationException("PERIOD_TOO_LONG",
                    "Reporting period cannot exceed 5 years");
    }
}
```

---

## Appendix A: Value Object Reference

### DateRange

```java
package com.pms.shared.model;

import java.time.LocalDate;
import java.time.temporal.ChronoUnit;

/**
 * Inclusive date range [startDate, endDate].
 * Both boundaries are included in the range.
 */
public record DateRange(LocalDate startDate, LocalDate endDate) {

    public DateRange {
        if (startDate == null) throw new IllegalArgumentException("startDate required");
        if (endDate == null)   throw new IllegalArgumentException("endDate required");
        if (startDate.isAfter(endDate))
            throw new IllegalArgumentException(
                    "startDate %s must not be after endDate %s".formatted(startDate, endDate));
    }

    /** Number of days in the range (inclusive). Jan 1 to Jan 31 = 31 days. */
    public long lengthInDays() {
        return ChronoUnit.DAYS.between(startDate, endDate.plusDays(1));
    }

    public boolean contains(LocalDate date) {
        return !date.isBefore(startDate) && !date.isAfter(endDate);
    }

    public boolean overlaps(DateRange other) {
        return !this.endDate.isBefore(other.startDate) && !other.endDate.isBefore(this.startDate);
    }
}
```

---

## Appendix B: Assumption Register

| ID | Assumption | Source | Impact if Wrong |
|---|---|---|---|
| CALC-01 | Linear interpolation is acceptable for consumption between readings (BR-014, A-12) | Phase 1 A-12 | Underestimates peak consumption in periods of heavy use |
| CALC-02 | Multiple simultaneous contracts are additive (A-06 resolution) | Phase 1 edge case 10 | Would require single-contract enforcement and re-design of income calculation |
| CALC-03 | Contract income is always monthly (A-07 resolution) | Phase 1 A-07 | Weekly/annual contracts would require new periodicity field |
| CALC-04 | Pro-ration uses actual calendar days per month (A-02 resolution) | Phase 1 A-02 | Landlords may expect 30-day month pro-ration |
| CALC-05 | Tariff gap results in zero cost with warning, not error (A-03 resolution) | Phase 1 A-03 | Reporting blocked until gap filled if error is chosen |
| CALC-06 | New tariff applies from start of its `valid_from` date (edge case 2) | Phase 1 edge case 2 | Reading on tariff change date must be consistently attributed |
| CALC-07 | Meter replacement: new meter starts from its own zero baseline (BR-010) | Phase 1 BR-010 | Chain consumption would be incorrect if baseline continuity assumed |
| CALC-08 | V1 uses on-demand calculation; snapshots are explicit-only (BR-030) | Phase 3, Phase 4 | Background recalculation would require job infrastructure in V1 |

---

*End of Phase 7 — Financial Calculation Model*
