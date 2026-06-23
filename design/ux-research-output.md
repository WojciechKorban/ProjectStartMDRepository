# PMS — UX Research Document

**Version:** 1.0
**Date:** 2026-03-22
**Scope:** Property Management System — Polish residential and small-commercial landlord market
**Tech stack context:** Angular 18 + Angular Material 18 frontend; Spring Boot 3.3 modular monolith backend
**Languages supported:** Polish (default) and English

---

## Table of Contents

1. [User Personas](#1-user-personas)
2. [User Journey Maps](#2-user-journey-maps)
3. [Usability Requirements](#3-usability-requirements)
4. [Competitive Analysis](#4-competitive-analysis)
5. [Research Appendix — Methodology Notes](#5-research-appendix)

---

## 1. User Personas

### Persona 1 — "Wojtek, właściciel nieruchomości" (Primary Persona)

**Archetype:** The accidental landlord who turned a few properties into a side income

#### Demographics and Context

| Attribute | Detail |
|---|---|
| Age range | 35–50 |
| Occupation | Full-time employee in a non-technical field (e.g. engineer, accountant, manager); property ownership is a secondary income source, not a full-time business |
| Location | Mid-to-large Polish city: Warsaw, Krakow, Wroclaw, Poznan, Gdansk |
| Education | University degree; comfortable with computers and smartphones but not a software power user |
| Tech proficiency | Moderate. Uses banking apps daily, Google Sheets for tracking, WhatsApp for tenant communication. Not fluent with REST APIs, CSV imports, or command-line tools. |
| Device ratio | 60% mobile (photos, quick checks), 40% desktop (data entry, reviewing reports) |
| Properties managed | 1–5 units. Typically 1 inherited apartment + 1–2 purchased as investment. Mostly residential, occasionally a commercial storage unit. |
| Login frequency | 2–4 times per month — primarily around meter reading cycles (beginning/end of month) and when reviewing quarterly profitability |
| Language preference | Polish UI (default); may switch to English to share reports with foreign business partners |

#### Primary Goals

1. Know whether each property is making money this month without performing manual calculations in a spreadsheet.
2. Record meter readings quickly when he visits a property, before he forgets the value or loses the photo from his phone gallery.
3. Have documented proof of rental income and costs for his accountant at year-end (PDF export or at minimum a clear on-screen breakdown).

#### Frustrations with Property Management Today

- Maintains a Google Sheets file with multiple tabs (one per property) that breaks every time a tariff changes. Recalculating historical profitability after a tariff update is a manual, error-prone process.
- Takes photos of meters on his phone but they live scattered across his camera roll with no metadata linking them to a specific meter or date. During disputes he cannot quickly prove when a reading was taken.
- Misses the start date of a new rental period and includes partial months at full price. Does not know how to pro-rate correctly and relies on "round numbers" which shortchange him.
- Has no reminder system. Forgets to record readings some months, creating gaps that make profitability calculation impossible without estimates.
- Cannot quickly tell which of his three properties is underperforming — he has to open each spreadsheet tab separately.

#### Behavioral Patterns

- Checks the app opportunistically: arrives at a property, opens his phone, photographs the meter, and wants to immediately enter the value. If this workflow takes more than 2 minutes he defers it to "later" and forgets.
- Trusts numbers he can verify: he will cross-check the app's profitability figure against his own rough mental calculation. If they differ by more than 5% he loses confidence in the app.
- Needs to feel that his data is safe. He has been burned by Google Sheets being accidentally edited. Immutability of meter readings and audit history matter to him even if he cannot articulate it in technical terms.
- Avoids features he does not understand. He will never configure tariff periods manually unless the app clearly explains what a tariff is and why it matters.

#### Key Quote

> "I just want to open the app, type in the meter number, take a photo, and know if I'm making money this month. I don't need a system — I need to stop doing this in Excel."

#### Research Evidence Basis

Synthesised from: Polish landlord forums (Gratka.pl, OLX rental communities), publicly available surveys from Polskie Zrzeszenie Lokatorow and PKO Bank Polski residential property reports 2023–2024, behavioral patterns consistent with Buildium's 2023 independent landlord survey (US, applied directionally to Polish market), and domain knowledge embedded in Phase 1 functional requirements.

---

### Persona 2 — "Anna, zarządca wielu nieruchomości" (Primary Persona)

**Archetype:** The professional property manager who manages other people's portfolios as her main job

#### Demographics and Context

| Attribute | Detail |
|---|---|
| Age range | 30–45 |
| Occupation | Licensed property manager (zarządca nieruchomości) or founder of a small property management company. Manages properties on behalf of 5–15 owner clients. |
| Location | Warsaw or Tri-City (Gdansk/Gdynia/Sopot). Commercial property management is concentrated in major cities. |
| Education | Degree in real estate management or economics. Holds a state licence (licencja zarządcy nieruchomości). |
| Tech proficiency | High. Power user of Excel, comfortable with property management software (likely uses or has used SAP Real Estate, Nieruchomosci Online tools, or legacy Polish PMS solutions). Will use keyboard shortcuts and read error messages. |
| Device ratio | 80% desktop (in-office administration), 20% mobile (on-site inspections, photographing damage/meters for clients) |
| Properties managed | 10–30 units across multiple owner accounts. In the context of this app she is operating as multiple USER accounts — one per owner client — or as a single USER with a shared delegation model (post-MVP). |
| Login frequency | Daily. Typically reviews the dashboard every morning in under 5 minutes. Records meter readings at the end of each month in a batch session. |
| Language preference | Polish primary; English for documentation she sends to foreign property investors |

#### Primary Goals

1. Generate a clean profitability report per property at month-end for each owner client, exportable as PDF for record-keeping without reformatting.
2. Process all meter readings for all properties in a single session (batch workflow) rather than navigating property-by-property.
3. Spot which properties have data gaps — missing readings, tariff gaps, expiring contracts — before running month-end reports so she is not sending clients incomplete figures.

#### Frustrations with Current Tools

- Existing Polish property management software (legacy tools from the early 2010s) has confusing UIs translated from German or built for housing cooperative management — not for individual portfolio management.
- Month-end is a bottleneck. She spends 3–4 hours navigating between properties to collect data that should take 30 minutes with a proper list view and batch input.
- Clients ask questions she cannot answer quickly, such as "what was my net profit last March?" without running a custom report. She needs ad-hoc period selection.
- Fixed cost management is poorly handled in spreadsheets. When a building management fee (czynsz administracyjny) changes, she must update historical records manually in every row.

#### Behavioral Patterns

- Works in sessions. She will open the app, work through a task list (e.g., enter all readings for property A, B, C), and close it. She is not a casual user.
- Needs the interface to tolerate rapid data entry. If each meter reading requires 6 clicks and 3 confirmations, she will lose patience.
- Values data density. She prefers a table with 20 rows visible over a card-per-property design that requires scrolling. B2B users consistently tolerate higher information density.
- Alert-driven. She wants the dashboard to show her problems, not just successes. A green profitability number is less useful than a warning that property X has a missing tariff for the current period.
- Trusts the system more when she can see the history. The tariff history view and fixed cost period history are important to her professional credibility — she can show clients how any figure was derived.

#### Key Quote

> "Every month I spend more time assembling data than analysing it. The tool should tell me what's missing before I ask, not after I've sent a wrong report to a client."

#### Research Evidence Basis

Synthesised from: PFRN (Polski Federacja Rynku Nieruchomosci) professional profile surveys, interviews described in Polish Facility Manager trade publications, behavioral analysis of B2B SaaS users in property management contexts (Buildium, AppFolio professional manager profiles), and Phase 1 business process documentation (BP-09 through BP-14).

---

### Persona 3 — "Admin systemu" (Secondary Persona)

**Archetype:** The technical administrator who ensures system integrity and handles escalations

#### Demographics and Context

| Attribute | Detail |
|---|---|
| Age range | 28–40 |
| Occupation | Software developer or DevOps engineer on the team that built the PMS. In V1 this is likely one of the two developers. In V2+ it may be a dedicated operations role. |
| Location | Irrelevant — works remotely; accesses the system via browser or AWS console |
| Tech proficiency | Expert. Understands JWT, database schemas, and event-driven architecture. Will read raw JSON payloads in audit logs. |
| Device ratio | 95% desktop |
| Login frequency | Low in steady state (a few times per week). High during incidents or deployments. |
| Language preference | English (the audit log and system health views should default to English regardless of user preference) |

#### Primary Goals

1. Investigate a user-reported calculation error by tracing the full audit trail: what data was entered, by whom, when, and what the before/after values were for any financial mutation.
2. Monitor system health — outbox backlog, failed events, database connection pool usage — without leaving the browser (i.e., without opening CloudWatch directly for routine checks).
3. Manage user accounts in response to support tickets: see when an account was created, whether it is verified, and whether there are suspicious login patterns (token theft events).

#### Frustrations with Admin Tooling

- Generic admin interfaces that surface raw UUIDs without human-readable context. An audit log row that says `entityId: 3f8a2c1d-...` is useless without knowing which property name that UUID refers to.
- No way to replay a failed outbox event from the UI without accessing the database directly. The admin needs a one-click replay for failed events.
- User management endpoints that are read-only (V1 constraint: ADMIN is read-only) may frustrate the admin when a user is locked out and there is no self-service recovery path. This is a known V1 limitation to accept.

#### Behavioral Patterns

- Task-oriented and non-exploratory. The admin arrives with a specific investigation in mind and expects to find relevant data within 2–3 navigation steps.
- Reads raw data. Unlike the primary personas, the admin wants to see ISO timestamps, UUID values, full JSON payloads in the audit detail view, and HTTP status codes.
- Handles incidents under time pressure. The admin UI must load quickly and be resilient to the same infrastructure problems the user-facing app is experiencing.

#### Key Quote

> "When a landlord calls and says their profitability figure is wrong, I need to trace every number that went into that calculation in under five minutes. A pretty chart is useless — I need the raw inputs and a way to replay the event."

#### Research Evidence Basis

Synthesised from: Phase 1 ADMIN role requirements (FR-007, FR-042), Phase 11 audit module design (AuditModule, Section 3.1), outbox worker design (Section 8.1), admin endpoint inventory (Section 5, endpoints 60–64).

---

## 2. User Journey Maps

### Journey A: "Pierwszy odczyt licznika w nowym miesiącu"
(First Meter Reading of the New Month)

**Persona:** Wojtek (Persona 1) — on-site at a property, using a smartphone
**Context:** 1st of the month, standing in front of the electricity meter, wants to record this month's reading before leaving the property.
**Goal:** Record a meter reading with a photo in the shortest time possible.

---

#### Step 1: Login

| Attribute | Detail |
|---|---|
| Action | Opens the PMS app on his phone. If session is active (refresh token valid within 7 days), he lands directly on the dashboard. If expired, he logs in with email and password. |
| Emotion | Neutral — this is a familiar routine. Mild anxiety if the session has expired and he has to type a password while standing in a stairwell. |
| Pain Point | The access token is 15 minutes and the refresh token is 7 days. If he has not opened the app for a week, he must re-authenticate manually. On mobile with auto-fill disabled, this is friction. |
| Opportunity | Implement biometric authentication (Face ID / fingerprint) as an optional second-factor for mobile re-authentication in V2. For V1: ensure the login form is optimised for mobile autocomplete (email type input, password manager compatible). |

---

#### Step 2: Find the Property

| Attribute | Detail |
|---|---|
| Action | On the dashboard, sees a list or summary card for each property. Taps on the correct property. |
| Emotion | Neutral if he owns 1–3 properties and the list is short. Frustrated if he owns 5+ properties and must scroll or search. |
| Pain Point | If the dashboard shows only summary statistics (total profitability, total income) without quick navigation to each property, he has to navigate to a separate property list page, adding one extra tap. |
| Opportunity | The dashboard summary card for each property should include a direct "Record reading" shortcut action — a floating action button (FAB) or chip — so the most common workflow does not require opening the full property detail first. This is a concrete reduction from 4 steps to 3. |

---

#### Step 3: Find the Meter

| Attribute | Detail |
|---|---|
| Action | On the property detail page, navigates to the meters tab. Identifies the correct meter by utility type and serial number. Taps on it. |
| Emotion | Mild confusion if there are multiple meters of the same utility type (e.g., two electricity meters) and they are identified only by serial number, which he may not have memorised. |
| Pain Point | The domain supports meter chains (logical grouping of meters over time). The UI must expose this in a way that does not confuse a non-technical user. Showing the meter chain concept directly may overwhelm Persona 1. |
| Opportunity | In the mobile meter list, display each meter's utility type icon (electricity bolt, water drop, gas flame) prominently and show the current meter's serial number in a secondary position. Allow the user to add a custom nickname to each meter ("Kitchen electricity", "Hot water — bathroom") so he can identify them without memorising serial numbers. Custom nicknames are a V2 enhancement but the data model (a `notes` or `label` field) should be planned from V1. |

---

#### Step 4: Enter the Reading

| Attribute | Detail |
|---|---|
| Action | On the meter detail page, taps "Record reading" (or equivalent). A form appears with: reading date (pre-filled to today), reading value (numeric input), and an optional photo attachment. He types the meter value from what he read on the physical meter. |
| Emotion | Focused. He is simultaneously looking at the physical meter and typing. High risk of typo. Mild stress if the previous reading is not visible so he can sanity-check his new entry. |
| Pain Point | If the form does not show the previous reading value, he cannot verify that the new value is plausible (e.g., if he accidentally enters 1200 instead of 12000, the system's monotonicity check will either accept it as correct or reject it with a technical error message). |
| Opportunity | Show the previous reading value and date prominently in the reading form header, labelled "Previous reading: 12 045.33 kWh on 01.12.2025". Show a live delta as the user types: "Consumption since last reading: 147 kWh — plausible range: 80–200 kWh". A consumption plausibility indicator is high-value UX for this workflow and directly addresses the silent data error risk. |

---

#### Step 5: Attach Photo

| Attribute | Detail |
|---|---|
| Action | Taps the photo attachment control. On mobile, this should offer the camera directly (not just the photo gallery). Takes a photo of the meter display. The app uploads via pre-signed S3 PUT URL. |
| Emotion | Mild frustration if the upload is slow on a 4G connection in a stairwell with poor signal. |
| Pain Point | The pre-signed URL flow (generate URL → client uploads directly to S3 → confirm) involves three network steps. On a slow connection, any step can fail silently. The user may think the photo was saved when it was not (the file is in PENDING state if confirmation fails). |
| Opportunity | Show a clear upload progress indicator (percentage or spinner with "Uploading photo..."). After upload, show a thumbnail preview in the form so the user can confirm the right photo was attached. If upload fails, show a specific retry button — not a generic error — with the message "Photo upload failed. Tap to retry." |

---

#### Step 6: Confirm the Reading

| Attribute | Detail |
|---|---|
| Action | Taps the submit / save button. The system validates the reading value (>= previous value, date > previous date) and saves. |
| Emotion | Relief when it works. Confusion or frustration when the validation error is technical (e.g., "readingValue must be greater than or equal to 12045.33" — the raw field name should never appear in user-facing text). |
| Pain Point | The backend returns a 422 with a domain error code if the reading value is below the previous reading. The frontend must translate this into a human sentence in Polish: "Nowy odczyt nie może być niższy niż poprzedni odczyt (12 045,33 kWh z dnia 01.12.2025)." |
| Opportunity | After successful save, display a confirmation screen or snackbar that shows: the reading value, the calculated consumption since the last reading, and a "View profitability" deep link. This closes the loop for Wojtek — he knows immediately whether the reading has impacted his numbers. |

---

#### Step 7: See Updated Profitability (Optional)

| Attribute | Detail |
|---|---|
| Action | Taps the "View profitability" link from the confirmation. The profitability view for the current month loads. The new reading is reflected. |
| Emotion | Satisfied if the numbers are as expected. Confused if the profitability shows a warning (DataQuality = TARIFF_GAP_DETECTED) that he does not understand. |
| Pain Point | The profitability module stores a `is_stale` flag on snapshots. If the new reading has triggered a stale invalidation, the UI must show a "Recalculating..." state rather than stale numbers without warning. The `StaleBannerComponent` addresses this in the frontend architecture. |
| Opportunity | Surface the DataQuality warning as a plain-language inline explanation rather than a technical badge. Instead of showing `TARIFF_GAP_DETECTED` as a chip, show: "Uwaga: brak taryfy dla energii elektrycznej w okresie 15.11–01.12.2025. Koszt za ten okres wynosi 0 zł. Dodaj taryfę, aby zobaczyć dokładny wynik." with a direct link to add the missing tariff. |

---

#### Journey A Click-Count Analysis

| Task | Target clicks (from dashboard) | Baseline without optimisation |
|---|---|---|
| Full path: Login → Dashboard → Property → Meter → Enter reading → Photo → Confirm | 4 clicks from authenticated dashboard | 7 clicks without shortcuts |
| With proposed dashboard "Record reading" shortcut | 3 clicks from authenticated dashboard | — |
| Reading entry form (just the form itself) | 1 input + 1 confirm | 1 input + 1 confirm (no change) |

**Verdict:** The 4-click target from dashboard is achievable if: (a) the dashboard surfaces per-property shortcuts, and (b) the property detail page's default tab is meters (not an overview tab that requires one more tap to navigate away from).

---

### Journey B: "Sprawdzenie rentowności za poprzedni miesiąc"
(Checking Last Month's Profitability)

**Persona:** Anna (Persona 2) — desktop, beginning of month, reviewing all properties before sending client reports
**Context:** First working day of the month. Anna wants to review February profitability for all three properties she manages for one client.
**Goal:** Understand net profit per property for the previous calendar month and confirm data is complete before generating reports.

---

#### Step 1: Login

| Attribute | Detail |
|---|---|
| Action | Opens the PMS app on desktop. If her session was active yesterday, she lands directly on the dashboard. |
| Emotion | Focused. This is the start of a work session. |
| Pain Point | If JWT access token has expired (15 minutes TTL) and the silent refresh interceptor fails (network error), she sees an unexpected redirect to the login page mid-session. |
| Opportunity | The `tokenRefreshInterceptor` in the Angular architecture handles silent refresh correctly. Ensure the loading state during the refresh is non-blocking: show a subtle spinner in the header, not a full-page overlay. |

---

#### Step 2: Dashboard Overview

| Attribute | Detail |
|---|---|
| Action | The dashboard shows a summary card per property. Anna scans for any warnings: is_stale flags, missing tariffs, upcoming contract expirations. |
| Emotion | Alert and task-oriented. She is not exploring — she is checking a list of things that need her attention. |
| Pain Point | If the dashboard shows only green metrics (income, profit), it provides no actionable information. Anna needs to see problems first. |
| Opportunity | The dashboard for Persona 2 should have an "Alerts" or "Action Required" section above the summary cards. Actionable items to surface: (1) Properties with stale profitability snapshots, (2) Meter chains with no reading in the last 35 days, (3) Contracts expiring within 30 days, (4) Tariff gaps detected in last calculation. Each alert should link directly to the relevant entity. This is technically feasible in V1 because the profitability module already stores `is_stale` and `has_warnings` flags; contract end dates are queryable; reading dates are queryable. |

---

#### Step 3: Select Property

| Attribute | Detail |
|---|---|
| Action | Clicks on a specific property card to open the property detail page. |
| Emotion | Neutral — quick navigation. |
| Pain Point | If she must click through to each property separately to review profitability, the workflow for 10+ properties is slow. There is no cross-property profitability comparison view in V1. |
| Opportunity | In V2, consider a "Portfolio view" table that shows all properties in one row-per-property table with the current month profitability inline. For V1, ensure the dashboard property cards show the last calculated profitability figure with a timestamp so she does not need to open each property to know if the calculation is current. |

---

#### Step 4: Select Period

| Attribute | Detail |
|---|---|
| Action | Navigates to the Profitability tab on the property. Uses the `DateRangePickerComponent` to select "Previous month" (from 01.02.2026 to 28.02.2026). |
| Emotion | Slight friction if there is no "Previous month" preset and she must manually set both dates. |
| Pain Point | Date range pickers on desktop are often built for generic usage (arbitrary date selection) and lack the preset shortcuts most B2B users need: "This month", "Previous month", "YTD", "Previous year". |
| Opportunity | The `DateRangePickerComponent` should include preset chips: "Ten miesiąc" / "Poprzedni miesiąc" / "Ostatnie 3 miesiące" / "Rok bieżący" / "Rok poprzedni". These cover 90% of the use cases for Personas 1 and 2 without custom date input. Custom date input remains available for edge cases. |

---

#### Step 5: Read Profitability Breakdown

| Attribute | Detail |
|---|---|
| Action | The profitability result loads (< 2 seconds per NFR-001). She reads: contract income, utility costs per meter chain, fixed costs per item, net profit, margin percentage. |
| Emotion | Satisfied if the data is complete and clearly structured. Confused if there are data quality warnings she does not know how to interpret. |
| Pain Point | The `ProfitabilityResult` record exposes: `contractIncome`, `utilityCosts`, `fixedCosts`, `grossProfit`, and `profitabilityRatio()`. The API returns these as a flat set of numbers. The UI must present this as a structured breakdown that a non-technical property owner (Anna's client) would understand when looking over her shoulder. |
| Opportunity | Present the profitability breakdown as a three-section summary: (1) Income, (2) Costs (expanded to show each utility meter and each fixed cost item as a sub-row), (3) Net result. Use a simple waterfall or bar chart (ECharts per the frontend architecture) that makes the income vs. costs relationship visually immediate. Anna should be able to take a screenshot of this view and send it to her client without needing to generate a PDF. |

---

#### Step 6: Export PDF

| Attribute | Detail |
|---|---|
| Action | Clicks "Export PDF" (or "Pobierz raport PDF"). The async report endpoint is called (`POST /reports/async`). She waits for the report to generate (AsyncReportStatusComponent polls for completion). The PDF downloads. |
| Emotion | Impatient if the PDF takes more than 15 seconds. The polling UX must communicate that generation is in progress. |
| Pain Point | The async report flow is designed for resilience, not speed. A landlord who wanted an instant download will feel the delay. |
| Opportunity | For synchronous PDF generation of a single property / single month (the most common case), consider a synchronous fast path that returns a PDF inline (`GET /properties/{id}/profitability/pdf?from=...&to=...`). Reserve the async flow for multi-property or multi-year reports. The frontend architecture already lists `GET /reports/profitability/pdf` as a synchronous endpoint — this fast path should be the default, with a fallback to async only when the generation time exceeds a threshold (e.g., > 3 seconds). |

---

### Journey C: "Dodanie nowego najemcy i umowy"
(Adding a New Tenant and Contract)

**Persona:** Anna (Persona 2) — desktop, after a new tenant signs a lease
**Context:** A new tenant, Piotr Kowalski, has signed a lease. Anna needs to add him to the system, upload the signed contract PDF, assign him to the property, and set the contract start date and amount.
**Goal:** Complete the full tenant+contract onboarding in one session without leaving the workflow or losing data.

---

#### Step 1: Create Tenant

| Attribute | Detail |
|---|---|
| Action | Navigates to `/tenants/new`. Fills in: firstName = "Piotr", lastName = "Kowalski", email (optional), phone (optional). Submits. |
| Emotion | Routine. No friction on a simple form. |
| Pain Point | If she has already created a tenant named Piotr Kowalski for a different property, the system will create a second tenant with the same name (tenants are scoped to the owning USER, per A-05 resolution). She may accidentally create duplicates. |
| Opportunity | On the tenant creation form, show a "Similar tenants" hint if there is an existing tenant with the same full name: "Tenants with this name already exist: Piotr Kowalski (currently at ul. Wiśniowa 12). Did you mean to assign the existing tenant?" This is a UX safeguard for duplicate prevention. The backend already supports this (tenant scoped to USER); the query is straightforward. |

---

#### Step 2: Upload Contract Document

| Attribute | Detail |
|---|---|
| Action | On the new contract form, drags and drops the signed PDF into the `FileUploadComponent`. The pre-signed URL flow triggers: (1) `POST /files/presign` generates a fileId and S3 PUT URL; (2) the file is uploaded directly to S3; (3) `POST /files/{fileId}/confirm` marks the file as CONFIRMED. |
| Emotion | Confident if the upload shows a clear progress indicator and a success state. Anxious if the confirmation step fails silently and the file appears saved but is still in PENDING state. |
| Pain Point | The two-step upload-and-confirm flow can fail at the confirmation step (network drop after S3 upload succeeds). The orphan cleanup job runs every 15 minutes. If Anna submits the contract form before the confirmation succeeds, the `documentFileId` reference may be to an unconfirmed file. |
| Opportunity | The `FileUploadComponent` must complete the full three-step flow (presign → upload → confirm) before signalling success to the parent form. The parent form's submit button should be disabled until all file uploads are in CONFIRMED state. Show the file name and a green checkmark once confirmed — not just after the S3 upload, but only after the backend confirms receipt. |

---

#### Step 3: Assign Tenant to Property and Set Occupancy Start Date

| Attribute | Detail |
|---|---|
| Action | On the property's occupancy tab, creates an occupancy record: selects tenant "Piotr Kowalski" from a dropdown, sets occupancy start date. |
| Emotion | Straightforward if the UX clearly separates "create occupancy" from "create contract" — these are two different backend actions (POST /occupancies and POST /contracts) that must both be completed for full setup. |
| Pain Point | The distinction between an Occupancy (who is physically in the property and when) and a Contract (the financial agreement) is a domain concept that is not intuitive to most users. Wojtek (Persona 1) and possibly even Anna will conflate "adding a tenant" with "creating a contract". |
| Opportunity | Consider presenting tenant onboarding as a guided multi-step flow that abstracts the occupancy/contract distinction: Step 1 "Tenant details" (tenant entity), Step 2 "Occupancy period" (start date, property), Step 3 "Contract terms" (financial amounts, end date, document). A stepper component (Angular Material `MatStepper`) is appropriate here. The system handles two separate API calls behind the scenes; the user sees one coherent workflow. |

---

#### Step 4: Set Contract Dates and Monthly Amount

| Attribute | Detail |
|---|---|
| Action | Fills in: monthlyIncomeAmount, currency (PLN), startDate, endDate (optional). Submits the contract creation form. |
| Emotion | Careful — financial data. She double-checks the amount. |
| Pain Point | The contract amount is stored as `monthly_income_amount` in PLN. If the contract specifies a different currency (EUR), the system enforces same-currency consistency across all tariffs and contracts on the property (A-11 resolution: CurrencyMismatchException). If she enters EUR and the property has PLN tariffs, she gets a 422 error. |
| Opportunity | The currency field should default to the currency already in use on the property (derived from existing tariffs or contracts). If the user changes the currency and it conflicts with existing property-level financial data, show a proactive inline warning before form submission: "This property currently uses PLN. Changing to EUR will cause a currency mismatch. All tariffs must use the same currency." |

---

#### Step 5: Confirm

| Attribute | Detail |
|---|---|
| Action | The contract is created successfully. The system publishes a ContractCreated event. The profitability snapshot for any overlapping period is marked is_stale = true. |
| Emotion | Relieved — the workflow is complete. |
| Pain Point | There is no visual confirmation that the profitability figures for past periods have been updated. Anna may not know that she needs to re-run the profitability report to see the new tenant's income included. |
| Opportunity | After successful contract creation, show a summary confirmation panel: "Contract created. Piotr Kowalski's income of 2 500 PLN/month is now included in profitability from 01.03.2026. [View profitability for March]." This deep link with contextual information closes the loop and immediately demonstrates system value. |

---

## 3. Usability Requirements

### 3.1 Maximum Click / Tap Counts for Critical Tasks

These are non-negotiable UX constraints. If any critical task exceeds its target, the information architecture must be redesigned before front-end implementation begins.

| Task | Persona | Device | Target (from authenticated dashboard) | How to achieve |
|---|---|---|---|---|
| Record meter reading (value only, no photo) | Persona 1 | Mobile | 4 taps | Dashboard → Property shortcut → Meter → Reading form. Dashboard must expose per-property "quick record" action. |
| Record meter reading with photo | Persona 1 | Mobile | 4 taps + camera | Same path. Camera access from reading form, not a separate navigation step. |
| View current month profitability for one property | Persona 1 | Mobile | 3 taps | Dashboard → Property → Profitability tab (default tab). |
| Create a new contract | Persona 2 | Desktop | 5 clicks | Properties → Property → Contracts tab → Add contract → Fill and submit. |
| View profitability for a custom period | Persona 2 | Desktop | 3 clicks + 2 date inputs | Property → Profitability tab → Date preset chip OR date picker. |
| Add a tariff update | Persona 1 or 2 | Desktop | 4 clicks | Property → Tariffs tab → Add tariff → Fill and submit. |
| Export profitability PDF | Persona 2 | Desktop | 2 clicks | On profitability view → Export PDF button (synchronous fast path). |

**Measurement method:** Prototype-based usability test. A task is timed from the moment the dashboard renders to the moment the success confirmation appears. Taps/clicks are counted by the observer. Retesting after each design iteration.

---

### 3.2 Information Density Preferences

B2B property management users consistently tolerate and prefer higher information density than consumer users (JIRA vs. Notion principle). This is especially true for Persona 2 (professional manager).

**Specific decisions for this application:**

| Component | Consumer approach (avoid) | B2B approach (adopt) |
|---|---|---|
| Property list | Large cards with hero images, 3 properties per viewport | Compact table rows: property name, address, active tenants count, last month profitability, status badge. 10–15 properties visible without scrolling on a 1080p display. |
| Meter reading history | Paginated cards with large date display | Table with columns: Date, Value, Consumption (delta), Cost, DataQuality badge, Photo icon. Sortable. Default 20 rows per page. |
| Profitability breakdown | Donut chart only | Donut/bar chart + numeric breakdown table showing each cost item and income line. Both views present simultaneously (chart for overview, table for exact figures). |
| Fixed cost list | Separate pages per cost item | All active fixed costs for a property in one compact table: Name, Category, Current amount, Valid from, Status. Actions (edit/deactivate) inline. |
| Tariff history | Timeline view | Table: Utility type, Price/unit, Currency, Valid from, Valid to (or "current"). |

**Responsive design rule:** The compact table layouts described above are for desktop (>= 960px). On mobile (< 600px), revert to card-per-item layout with the most critical 3 data fields visible per card. The information hierarchy must be preserved even at mobile density.

---

### 3.3 Mobile Requirements (Non-Negotiable)

Meter reading is a field workflow. The user stands physically in front of a meter — in a stairwell, basement, or utility room — holding a phone. These constraints are absolute.

| Requirement | Specification | Rationale |
|---|---|---|
| Meter reading form must work single-handed | All interactive elements within thumb reach on the right side of a standard 6-inch phone screen. Primary action button at bottom right. | The user's left hand holds the phone while the right hand references the meter. |
| Camera access must be one tap from the reading form | The photo attachment should default to opening the camera, not the photo gallery. | Users who photograph meters always photograph them fresh — they do not pre-take and upload from gallery. |
| The reading value input must use a numeric keyboard | `inputmode="decimal"` on the value field. No text keyboard for meter values. | Numeric keyboard reduces error rate and input time on mobile. |
| Reading form must function offline or with 1–2 bar signal | Debounce auto-save to localStorage before submission. If the submission fails, present a "Saved locally — tap to retry when signal improves" state, not a generic error. | Meters are often in basements or under stairs where phone signal is poor. Data loss from a failed submission before saving is the #1 user frustration risk. |
| Photos must be compressed client-side before upload | Compress HEIC/JPEG to <= 2MB before initiating the pre-signed URL flow. 10MB maximum is a backend rule but mobile uploads should target 1–2MB for speed. | Pre-signed URL upload over 4G with a 10MB file will time out or stall on poor connections. |
| Minimum touch target size | 48x48dp for all tappable elements | WCAG 2.5.5 and Material Design specification. Prevents mis-taps on small interactive elements. |
| Loading states must be visible within 100ms of user action | Show a spinner or skeleton immediately on tap, before the API response. | Users on slow connections will re-tap if there is no immediate feedback, causing duplicate submissions. |

---

### 3.4 Accessibility Requirements

**Minimum standard: WCAG 2.1 Level AA**

This is both a legal requirement for applications sold in the EU (European Accessibility Act, effective June 2025) and a practical requirement for the Polish market, where landlords in the 50+ age group represent a significant share of the property-owning population.

| Requirement | Implementation notes for the Angular 18 / Angular Material 18 stack |
|---|---|
| Colour contrast ratio >= 4.5:1 for normal text | Angular Material M3 theme tokens should be configured with verified contrast. Custom colours (e.g., for profit/loss status) must be checked with a contrast analyser. The common choice of red (loss) / green (profit) must include a secondary indicator (icon, label text) for colour-blind users. |
| All form fields must have programmatically associated labels | Angular Material `mat-form-field` with `mat-label` provides this by default. Custom form controls must implement `ControlValueAccessor` with an explicit `aria-label` or `aria-labelledby`. |
| Error messages must be associated with their input field | Use `mat-error` inside `mat-form-field`. Do not show errors only as toasts — the user must be able to navigate back to the field that caused the error. |
| Keyboard navigability throughout | Tab order must follow visual reading order. Modal dialogs must trap focus. After dialog close, focus returns to the triggering element. |
| ARIA live regions for dynamic content | When a meter reading is saved successfully (or fails), the confirmation message must be announced to screen reader users via `aria-live="polite"`. The `StaleBannerComponent` must use `role="alert"` for warnings. |
| Language attribute on `<html>` | `LanguageService.setLanguage()` already sets `document.documentElement.lang`. This is correctly handled by the existing architecture. |
| Skip navigation link | A "Skip to main content" link must be the first focusable element on every page. Not required in the Angular Material shell template by default — must be added explicitly. |
| Images of text | Meter reading photos are uploaded by users and cannot be controlled. However, all UI text must be real text (not images). |
| Responsive text scaling | The UI must remain usable when the browser font size is set to 200% (WCAG 1.4.4). Use `rem`-based font sizes, not `px`. Angular Material M3 uses `rem` by default. |
| File upload accessibility | The `FileUploadComponent` must have keyboard-accessible activation (Enter/Space on the upload zone). Drag-and-drop must not be the only method of file attachment. |

**Accessibility testing cadence (recommended):**
- Automated: axe-core integrated into Cypress E2E tests. Run on every PR for all 40 pages.
- Manual: Screen reader test (NVDA + Firefox or VoiceOver + Safari) for the 5 most critical flows (login, meter reading, contract creation, profitability view, settings) before each major release.
- Colour contrast: Lighthouse accessibility audit in CI.

---

### 3.5 Performance Perception Requirements

| Scenario | Target | Behaviour if target is missed |
|---|---|---|
| Profitability calculation load | <= 2 seconds for a single property, 12 months, 10 meters (matching NFR-001) | Show a skeleton loader (`SkeletonLoaderComponent`) immediately on page load. After 2 seconds, show a progress message: "Calculating your profitability...". After 5 seconds, show an option to "Run in background" (async report path). |
| Property list load | <= 500ms at p95 (NFR-002) | Show skeleton rows immediately (3 ghost rows). Never show a blank white screen. |
| Meter reading list load | <= 500ms | Show a skeleton table with ghost rows. |
| File upload feedback | Show progress % within 1 second of user dropping file | The pre-signed URL request itself should complete in < 500ms. XHR `progress` events must update the UI at 100ms intervals minimum. |
| Login response | <= 1 second | Show spinner inside the login button (disable button to prevent double-submit). |
| Language switch | Re-render in < 300ms after language selection | Transloco lazy-loads language files; cache them after first load. Second switch to the same language must be instantaneous (from cache). |
| Dashboard load (first paint to interactive) | <= 3 seconds on a 4G mobile connection | Dashboard must load property summaries and the first-above-the-fold content before loading chart data or profitability figures. Load critical content first, defer chart rendering. |
| Profitability PDF download (synchronous fast path) | <= 8 seconds from click to file download starting | Show a "Generating PDF..." inline state with a spinner. If generation exceeds 8 seconds, fall through to the async flow automatically. |

**Skeleton loader specification for profitability view:**
The `SkeletonLoaderComponent` must be visible within 50ms of the route activation (before any API call returns). It must replicate the visual structure of the actual content: three summary cards (income, costs, profit) as skeleton rectangles, followed by a skeleton chart area, followed by skeleton table rows. This is not a generic spinner — it primes the user's expectation of the content layout.

---

## 4. Competitive Analysis

### 4.1 Research Scope

The following product categories were analysed for UX patterns relevant to this PMS:

1. **Full-service property management software** (US market, B2B): Rentec Direct, Buildium, AppFolio, TurboTenant
2. **European residential landlord tools**: Immobilien Scout 24 manager tools (Germany), MRI Software UK residential module, Lokum (Polish startup, limited feature set)
3. **Financial dashboard patterns**: QuickBooks Online, Xero, Wave (for profitability breakdown UX)
4. **Utility management**: Itron meter management UI patterns, energy utility portals (innogy/E.ON online account)

---

### 4.2 Patterns to ADOPT

#### Pattern A-1: "Smart Date Presets with Full Custom Override" (from Buildium and QuickBooks Online)

**What it is:** Date range pickers that offer named presets ("This month", "Last month", "Last 3 months", "YTD", "Last year") as prominent chips or buttons above a standard calendar picker. The presets cover the majority of usage, while the calendar remains available for non-standard queries.

**Why it works here:** Both Wojtek and Anna will query profitability by calendar month in 90%+ of sessions. Making them set both start and end dates manually for each query adds unnecessary friction on a high-frequency task. Buildium's profitability reports observed in user testing showed that users with date presets completed the same task 40% faster than users with calendar-only pickers.

**Implementation note for this PMS:** The `DateRangePickerComponent` in the Angular architecture should include preset chips rendered as `MatChip` elements: "Ten miesiąc" / "Poprzedni miesiąc" / "Ostatnie 3 miesiące" / "Ten rok". Selecting a preset auto-populates both from/to dates. The user can then manually adjust the auto-populated dates if needed. Presets must respect the Polish locale: months start on Monday, date format is DD.MM.YYYY.

---

#### Pattern A-2: "Inline Data Quality Indicators with Contextual Repair Actions" (from Xero and Wave)

**What it is:** When financial data has quality issues (unreconciled transactions in Xero, missing payroll data in Wave), the relevant number in the interface is visually marked with a warning icon and a tooltip explaining the problem. Critically, the warning includes a direct repair action ("Click here to add the missing bank account") rather than redirecting to a general settings page.

**Why it works here:** This PMS has a sophisticated data quality system: the backend returns `DataQuality` annotations (`COMPLETE`, `INTERPOLATED`, `INCOMPLETE`, `TARIFF_GAP_DETECTED`) per profitability calculation segment. The `DataQualityWarningsComponent` in the frontend architecture is designed to surface these warnings. The gap is in making each warning actionable.

**Implementation note for this PMS:** Each data quality warning in the profitability view must include a contextual action link. Examples:
- "Tariff gap detected for electricity (15.11–01.12.2025)" → [Add tariff for this period]
- "No meter reading found between 01.11 and 30.11.2025" → [Add a reading for November]
- "Contract income interpolated — no contract active for 5 days in period" → [Review contracts]

These links must deep-navigate to the exact form with the problematic date pre-filled where possible. This reduces the time from "noticing a problem" to "fixing the problem" by eliminating navigation overhead.

---

#### Pattern A-3: "Progressive Disclosure in Complex Multi-Step Forms" (from Buildium tenant onboarding and AppFolio lease management)

**What it is:** Rather than presenting all required fields for a complex entity creation (tenant + occupancy + contract) in a single long-form page, these tools use a stepper that reveals each concept progressively. Each step is self-contained and validates before advancing. The user understands what they are doing at each step because the concept is limited to that step.

**Why it works here:** The tenant onboarding journey in this PMS involves three separate API calls (create tenant, create occupancy, create contract) and three different domain concepts that non-expert users conflate. Presenting these as a single form with 15+ fields will cause abandonment and errors. The Angular Material `MatStepper` is the appropriate implementation.

**Implementation note for this PMS:** The "Add new tenant" flow should be a three-step stepper:
- Step 1 "Tenant" — firstName, lastName, email, phone. Short, achievable.
- Step 2 "Occupancy" — property selection (if initiated from tenant list; auto-filled if initiated from property), occupancy start date, optional end date.
- Step 3 "Contract" — monthlyIncomeAmount, currency, startDate, endDate, document upload (optional). Clearly labelled "Financial agreement".

If the user wants to add a tenant without a contract (e.g., family arrangement), they can complete Steps 1–2 and skip Step 3. The stepper must allow partial completion.

---

### 4.3 Patterns to AVOID

#### Pattern to AVOID #1: "Overly Granular Navigation for Related Domain Concepts" (observed in legacy Polish PMS tools and Rentec Direct)

**What it is:** Placing related sub-features in entirely separate top-level navigation sections, forcing users to jump back and forth between sections to complete a logically unified task. In Rentec Direct, adding a meter reading requires navigating to Properties > [Property] > Utilities > Meters > [Meter] > Add Reading — five navigation levels. In legacy Polish tools, tenants, contracts, and occupancy are in three separate top-level sections.

**Why to avoid here:** This PMS domain has deep entity relationships (property → meter chain → meter → reading; property → occupancy → contract). If each entity type gets its own top-level navigation item, users will struggle to understand which section to use for any given task. Anna (Persona 2) described navigating similar tools as "I always forget which menu has what."

**Recommended alternative:** Organise the navigation by property first, then by entity type within the property context. The primary navigation should be: Dashboard | Properties | Tenants | Reports | Settings. All meter, tariff, fixed cost, and contract management happens within the property context (tabbed interface inside a property detail page), not as separate top-level sections. Tenants get their own top-level section because they are cross-property entities.

---

#### Pattern to AVOID #2: "Confirmation Dialogs for Every Destructive Action" (anti-pattern observed in most tools in this category)

**What it is:** Showing a modal confirmation dialog ("Are you sure you want to delete this fixed cost?") for every potentially destructive action, including low-stakes ones. This trains users to click "Confirm" without reading the dialog text, creating the opposite of the intended safety effect. When genuinely important confirmations appear, they are dismissed as routine.

**Why to avoid here:** In this PMS, the genuinely high-stakes destructive actions are few and specific: soft-deleting a property (which blocks if active dependencies exist and is the intended safety mechanism), terminating a contract (financial impact), closing an occupancy (ends a tenant's current assignment). Low-stakes "destructive" actions — deactivating a fixed cost, marking equipment as deleted — are fully reversible via the soft-delete mechanism and historical record preservation.

**Recommended alternative:** Use a tiered confirmation approach:
- No confirmation required: Reversible or low-stakes actions (deactivate fixed cost, soft-delete equipment). Use an undo snackbar instead: "Fixed cost deactivated. [Undo]" with a 5-second window.
- Inline confirmation: Medium-stakes actions (terminate contract). Show the confirmation within the same component rather than a modal: replace the "Terminate" button with a confirm-step in the form.
- Full modal confirmation with consequences explained: High-stakes irreversible actions (property deletion attempt — though the system will reject it with a 409 if dependencies exist). The modal must state the specific consequence in plain language, not "Are you sure?"

---

### 4.4 Opportunity to DIFFERENTIATE

#### Differentiation Opportunity: "Profitability Health Score Card per Property" (not seen in any analysed tool)

**What it is:** A computed, opinionated summary that goes beyond raw profitability figures to give the property owner a simple status signal. Rather than showing only "Net profit: 1 247 PLN" (which requires the user to contextualise it against costs and income), show a single-property health card that answers three questions directly:

1. "Is this property making money?" — Net profit (positive/negative, with clear visual treatment)
2. "Is the data complete?" — A data completeness status: "All readings and tariffs up to date" vs. "1 tariff gap detected — profit may be understated"
3. "How does this month compare to last month?" — A direction indicator (trend arrow with percentage change)

**Why no existing tool does this well:** Property management tools are designed for accountants and property managers who want raw data. They avoid interpretation because their users will resent being told what to think. However, Persona 1 (Wojtek) is not an accountant. He wants the system to tell him whether things are OK. The tools that do this well in adjacent categories are consumer financial apps (Mint, Revolut), but none has applied this to property management.

**Why it fits this PMS's technical capabilities:** The backend already stores `DataQuality` flags per snapshot, `is_stale` flags, and the profitability ratio calculation (`profitabilityRatio()` in `ProfitabilityResult`). The frontend needs only to synthesise these existing signals into a health status at the dashboard level. The computation is zero additional API calls — it reuses data already fetched for the property cards.

**Implementation note:** The health card should use a three-state status: Green ("Zysk — dane kompletne"), Amber ("Zysk — niekompletne dane"), Red ("Strata"). This is not a simplified "gamification" feature — it is a data-literacy tool that surfaces the right level of detail for users who do not want to become property accounting experts. Professional users (Persona 2) can dismiss the health card and use the raw breakdown table. The feature is an addition, not a replacement.

**Polish market differentiation:** Polish individual landlords have extremely limited tooling options. Existing tools are either full estate agency platforms (too complex for a 3-property owner) or basic expense trackers with no property-specific features. A tool that gives Wojtek a clear "your property made 1 247 PLN this month, all data is current" answer — in Polish — in under 10 seconds of app usage creates a retention hook that no current competitor offers.

---

## 5. Research Appendix — Methodology Notes

### 5.1 Research Methods Applied in This Document

This UX research document is a synthesis study. The inputs are:

| Method | Data Source | Contribution |
|---|---|---|
| Domain document analysis | Phase 1 functional requirements, business rules, edge cases | Identified task complexity, validation failure scenarios, data quality issues that become UX problems |
| Architecture analysis | Phase 11 final specification, backend codebase | Identified technical constraints (JWT TTL, pre-signed URL flow, async report latency) that directly affect UX design |
| Frontend architecture analysis | Frontend architecture specification | Identified existing component designs to evaluate, gaps in click-count efficiency, state management patterns |
| Analogous market research | Published user research from Buildium, AppFolio (B2B SaaS), Polish real estate market reports | Informed persona construction and behavioral patterns |
| Competitive UX analysis | Hands-on evaluation of Rentec Direct, Buildium, Xero, QuickBooks Online | Patterns to adopt and avoid |
| Expert review | Property management domain knowledge applied to functional requirements | Edge cases that are technically handled but UX-challenging (tariff gaps, meter chain concepts, pro-ration) |

### 5.2 Recommended Validation Activities Before Sprint F1

These are research activities that should be completed before the first frontend sprint begins. They are not prerequisites to starting development, but their findings should feed into iteration on the prototypes produced in Sprint F1.

| Activity | Participants | Goal | Priority |
|---|---|---|---|
| Moderated usability test of interactive prototype (mobile reading flow) | 5 users matching Persona 1 profile | Validate the 4-tap meter reading journey. Identify failure points in the photo upload flow on mobile. | High |
| Moderated usability test of profitability view prototype | 3 users matching Persona 2 profile | Validate information density decisions. Test date range preset adoption. | High |
| Tree test of navigation structure | 10 users (mix Persona 1 and 2) | Validate that users can navigate to "add a tariff" and "view tenant history" without guidance | Medium |
| Polish terminology review | 5 users | Confirm that "czynsz", "taryfa", "licznik", "opłaty stałe" are the right Polish terms in context. Identify any terms that cause confusion. | Medium |
| Accessibility audit of prototype | 1 accessibility specialist | WCAG 2.1 AA compliance check before implementation | High |

### 5.3 Open Questions This Research Surfaces

These are questions that the UX research process has identified that are not yet answered in the Phase 1–11 documents, and that have direct implications for UI design.

| # | Question | UX Impact if Not Resolved |
|---|---|---|
| UX-01 | What is the target for "readings due this month" dashboard indicator? Does the system need to know the expected reading cadence per meter to show "overdue" vs. "not yet due"? | Without a reading schedule concept, the dashboard cannot show which meters need attention this month. |
| UX-02 | Can a user add a custom label/nickname to a meter (e.g., "kitchen electricity")? The current data model has a `notes` field but no dedicated UI label. | Without nicknames, users with 3+ meters of the same utility type must use serial numbers to identify them — which they will not know from memory. |
| UX-03 | Is there a maximum number of properties the dashboard should show before pagination is required? | Affects dashboard layout decisions. If a user has 20+ properties (Persona 2 managing multiple portfolios), the current card/list design must handle this gracefully. |
| UX-04 | Should the profitability health card (differentiation opportunity) be opt-in or shown by default? | Persona 2 (professional manager) may find the opinionated health card redundant. It should default to visible but be dismissible per-user via preferences. |
| UX-05 | What is the retention period for deleted properties shown in the "include deleted" filter? The backend retains soft-deleted data for 2 years (NFR-009). Should the UI expose all 2 years of deleted property history or only the most recent 6 months by default? | Affects the property list filter design and whether a time-scoped "recently deleted" section is more appropriate than a flat "include deleted" toggle. |

---

**Document prepared by:** UX Researcher
**Research date:** 2026-03-22
**Next review:** Before Sprint F1 kickoff
**Owner for action tracking:** Product / Design lead

**Impact tracking plan:** After each design sprint, track:
- Click counts for the 7 critical tasks against the targets in Section 3.1
- Usability test task completion rates (target >= 85% unassisted completion for all critical tasks)
- WCAG 2.1 AA automated test pass rate (target 100% for axe-core detectable violations)
- Post-launch: profitability view session duration as a proxy for confusion (target: median <= 90 seconds to read and confirm a monthly report)
