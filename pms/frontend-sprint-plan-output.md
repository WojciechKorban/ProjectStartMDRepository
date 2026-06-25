# LokalManager — Angular 18 Frontend Sprint Plan

**Version:** 1.0
**Date:** 2026-03-23
**Status:** Implementation-ready
**Based on:** Live backend controllers, existing frontend codebase, frontend-architecture-output.md, whimsy-output.md

---

## Summary

- **9 sprints** (F1–F9), 2 weeks each = **18 weeks total**
- **Tech stack:** Angular 18, Angular Material 18 (M3), Apache ECharts via ngx-echarts, @jsverse/transloco v7+, Playwright, Jest + Angular Testing Library
- **State:** Angular Signals (local) + NgRx SignalStore (shared feature state)
- **Forms:** Reactive Forms with typed `FormGroup<T>`
- **Test data:** Jan Kowalski, ul. Marszałkowska 12/4, Warszawa, PLN
- **Component count:** 68 components across layout, shared, and feature layers

---

## Key Observations from Code Analysis

### Already built well (do not rebuild)
- `AuthService` — complete: login, register, logout, logoutAll, forgotPassword, resetPassword, verifyEmail, refresh. Uses Signals and TokenService. File: `src/app/core/auth/auth.service.ts`
- `app.routes.ts` — complete routing tree with lazy-loaded components for all modules. Needs no structural changes.
- `TokenService` — JWT decode, expiry check, sessionStorage persistence
- `auth.guard.ts` and `admin.guard.ts` — functional guards in place
- All 5 HTTP interceptors — auth, token-refresh, correlation-id, error, loading — already exist
- i18n infrastructure — `LanguageService`, `TranslocoHttpLoader`, 3 locale pipes (`translatedDate`, `translatedCurrency`, `translatedNumber`), `ErrorTranslationService`
- Shared components scaffolded — `PageHeaderComponent`, `EmptyStateComponent`, `SkeletonLoaderComponent`, `ConfirmationDialogComponent`, `LoadingSpinnerComponent`, `StatusBadgeComponent`, `FileUploadComponent`, `DateRangePickerComponent`
- Feature services scaffolded — `PropertyService`, `MeterService`, `MeterReadingService`, `ReadingPhotoService`, `TariffService`, `TenantService`, `ContractService`, `FixedCostService`, `ReportService`, `AdminService`, `NotificationService`
- Feature models defined — `property.models.ts`, `meter.models.ts`, `tenant.models.ts`, `contract.models.ts`, `fixed-cost.models.ts`, `report.models.ts`, `admin.models.ts`
- `DashboardComponent` — basic properties count card and empty state; needs 3 more stat cards + ECharts + alerts
- `PropertyListComponent` — complete: grid, search, delete with confirm dialog
- Most feature component files exist as stubs; need template + logic implementation

### Critical gaps (must be built in sprints)
- Auth page templates (login, register, forgot/reset, verify-email) — files exist but templates are stubs
- `MainLayoutComponent` header and sidebar — scaffolded but incomplete
- `PropertyFormComponent`, `PropertyCardComponent`, `PropertyDetailComponent` — stubs
- All meter components templates — `MeterListComponent`, `MeterCardComponent`, `MeterFormComponent`, `MeterDetailComponent`, `ReadingFormComponent`, `MeterReplacementFormComponent`
- All tenant components — list, form, detail with occupancy timeline
- All contract components — list, form, detail, terminate dialog
- Profitability dashboard — exists as stub, needs full ECharts integration
- Reports module — `ReportHubComponent`, `AsyncReportComponent`, `CsvDownloadComponent` all stubs
- Settings module — profile and language settings stubs
- `NotificationPreferencesComponent`, `NotificationHistoryComponent` stubs
- Admin module — all 5 admin components stubs
- i18n translation JSON files — no `src/assets/i18n/` files exist yet
- No unit tests exist for feature components
- No Playwright e2e tests exist
- No Docker setup
- No visual regression baseline

---

## TypeScript Interfaces

All interfaces live in `src/app/features/{module}/models/{module}.models.ts` (already scaffolded) or in `src/app/shared/models/`.

```typescript
// src/app/core/auth/auth.models.ts (already exists — shown for reference)
export interface AuthUser {
  userId: string;
  email: string;
  roles: string[];
}

export interface TokenResponse {
  accessToken: string;
  refreshToken: string;
}

export interface JwtPayload {
  sub: string;
  email: string;
  roles: string[];
  exp: number;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password: string;
}

// src/app/features/properties/models/property.models.ts
export interface PropertyResponse {
  id: string;
  name: string;
  address: string;
  city: string;
  postalCode: string;
  country: string;
  description?: string;
  createdAt: string;
  updatedAt: string;
}

export interface CreatePropertyRequest {
  name: string;
  address: string;
  city: string;
  postalCode: string;
  country: string;
  description?: string;
}

export type UpdatePropertyRequest = CreatePropertyRequest;

// src/app/features/meters/models/meter.models.ts
export type UtilityType = 'ELECTRICITY' | 'GAS' | 'WATER_COLD' | 'WATER_HOT' | 'HEAT';
export type MeterStatus = 'ACTIVE' | 'REPLACED' | 'DECOMMISSIONED';

export interface MeterResponse {
  id: string;
  propertyId: string;
  serialNumber: string;
  utilityType: UtilityType;
  status: MeterStatus;
  installDate: string;
  initialReadingValue: number;
  unit: string;
  createdAt: string;
}

export interface MeterReadingResponse {
  id: string;
  meterId: string;
  readingDate: string;
  value: number;
  consumption: number;
  photoKey?: string;
  createdAt: string;
}

export interface MeterReplacementResponse {
  id: string;
  oldMeterId: string;
  newMeterId: string;
  replacementDate: string;
  oldFinalReading: number;
  newInitialReading: number;
  reason?: string;
}

export interface AddMeterRequest {
  serialNumber: string;
  utilityType: UtilityType;
  installDate: string;
  initialReadingValue: number;
  unit: string;
}

export interface RecordReadingRequest {
  readingDate: string;
  value: number;
  photoKey?: string;
}

export interface ReplaceMeterRequest {
  newSerialNumber: string;
  replacementDate: string;
  oldFinalReading: number;
  newInitialReading: number;
  reason?: string;
}

// src/app/features/tenants/models/tenant.models.ts
export interface TenantResponse {
  id: string;
  firstName: string;
  lastName: string;
  email?: string;
  phone?: string;
  notes?: string;
  createdAt: string;
}

export interface TenantOccupancyResponse {
  id: string;
  tenantId: string;
  propertyId: string;
  tenant: TenantResponse;
  startDate: string;
  endDate?: string;
  active: boolean;
}

export interface CreateTenantRequest {
  firstName: string;
  lastName: string;
  email?: string;
  phone?: string;
  notes?: string;
}

export type UpdateTenantRequest = CreateTenantRequest;

export interface AssignTenantRequest {
  startDate: string;
}

// src/app/features/contracts/models/contract.models.ts
export type ContractStatus = 'ACTIVE' | 'TERMINATED' | 'EXPIRED';

export interface ContractResponse {
  id: string;
  propertyId: string;
  tenantId: string;
  tenant: TenantResponse;
  startDate: string;
  endDate?: string;
  status: ContractStatus;
  monthlyRent: number;
  depositAmount: number;
  currency: string;
  terminatedAt?: string;
  terminationReason?: string;
  createdAt: string;
}

export interface ContractDocumentResponse {
  id: string;
  contractId: string;
  filename: string;
  contentType: string;
  uploadedAt: string;
  s3Key: string;
}

export interface CreateContractRequest {
  tenantId: string;
  startDate: string;
  endDate?: string;
  monthlyRent: number;
  depositAmount: number;
  currency: string;
}

export interface TerminateContractRequest {
  terminationDate?: string;
  reason?: string;
}

export interface DocumentUploadUrlResponse {
  uploadUrl: string;
  s3Key: string;
  expiresAt: string;
}

export interface ConfirmDocumentRequest {
  s3Key: string;
  filename: string;
  contentType: string;
}

// src/app/features/reports/models/report.models.ts
export type ReportType = 'METER_READINGS_CSV' | 'PROFITABILITY_PDF' | 'PROFITABILITY_COMPARISON_PDF';
export type ReportStatus = 'PENDING' | 'PROCESSING' | 'COMPLETE' | 'FAILED';

export interface ReportRequestResponse {
  id: string;
  status: ReportStatus;
  downloadUrl?: string;
  errorMessage?: string;
}

export interface AsyncReportRequest {
  reportType: ReportType;
  fromDate: string;
  toDate: string;
}

export interface ProfitabilityResult {
  propertyId: string;
  periodStart: string;
  periodEnd: string;
  totalIncome: number;
  totalCosts: number;
  grossProfit: number;
  netProfit: number;
  currency: string;
  incomeBreakdown: IncomeItem[];
  costBreakdown: CostItem[];
}

export interface IncomeItem {
  label: string;
  amount: number;
  type: 'RENT' | 'DEPOSIT' | 'OTHER';
}

export interface CostItem {
  label: string;
  amount: number;
  type: 'UTILITY' | 'FIXED_COST' | 'OTHER';
}

// src/app/features/dashboard/models/dashboard.models.ts (NEW — to create in F2)
export interface DashboardStats {
  propertyCount: number;
  activeTenantsCount: number;
  readingsDueThisMonth: number;
  netProfitThisMonth: number;
  currency: string;
  expiringContracts: ExpiringContractAlert[];
}

export interface ExpiringContractAlert {
  contractId: string;
  propertyName: string;
  tenantName: string;
  endDate: string;
  daysUntilExpiry: number;
}

// src/app/features/notifications/models/notification.models.ts (to update in F8)
export interface NotificationPreferences {
  id: string;
  userId: string;
  emailOnReadingDue: boolean;
  emailOnContractExpiry: boolean;
  emailOnContractExpiryDaysAhead: number;
  language: string;
}
```

---

## Services

All services live in `src/app/features/{module}/services/` or `src/app/core/services/`. They are already scaffolded — the sprint work is filling in the method bodies.

### AuthService — `src/app/core/auth/auth.service.ts` (COMPLETE)
| Method | HTTP | Endpoint |
|--------|------|----------|
| `login(email, password)` | POST | `/api/v1/auth/login` |
| `register(name, email, password)` | POST | `/api/v1/auth/register` |
| `logout()` | POST | `/api/v1/auth/logout` |
| `logoutAll()` | POST | `/api/v1/auth/logout-all` |
| `forgotPassword(email)` | POST | `/api/v1/auth/forgot-password` |
| `resetPassword(token, newPassword)` | POST | `/api/v1/auth/reset-password` |
| `verifyEmail(token)` | POST | `/api/v1/auth/verify-email` |
| `refresh()` | POST | `/api/v1/auth/refresh` |
| `restoreSession()` | — | localStorage + refresh if needed |

### PropertyService — `src/app/features/properties/services/property.service.ts`
| Method | HTTP | Endpoint |
|--------|------|----------|
| `getAll()` | GET | `/api/v1/properties` |
| `getById(id)` | GET | `/api/v1/properties/{id}` |
| `create(request)` | POST | `/api/v1/properties` |
| `update(id, request)` | PUT | `/api/v1/properties/{id}` |
| `delete(id)` | DELETE | `/api/v1/properties/{id}` |

### MeterService — `src/app/features/meters/services/meter.service.ts`
| Method | HTTP | Endpoint |
|--------|------|----------|
| `getAll(propertyId)` | GET | `/api/v1/properties/{propertyId}/meters` |
| `getById(propertyId, meterId)` | GET | `/api/v1/properties/{propertyId}/meters/{meterId}` |
| `add(propertyId, request)` | POST | `/api/v1/properties/{propertyId}/meters` |
| `replace(propertyId, meterId, request)` | POST | `/api/v1/properties/{propertyId}/meters/{meterId}/replace` |
| `getReplacements(propertyId)` | GET | `/api/v1/properties/{propertyId}/meters/replacements` |

### MeterReadingService — `src/app/features/meters/services/meter-reading.service.ts`
| Method | HTTP | Endpoint |
|--------|------|----------|
| `getReadings(propertyId, meterId)` | GET | `/api/v1/properties/{propertyId}/meters/{meterId}/readings` |
| `recordReading(propertyId, meterId, request)` | POST | `/api/v1/properties/{propertyId}/meters/{meterId}/readings` |

### TenantService — `src/app/features/tenants/services/tenant.service.ts`
| Method | HTTP | Endpoint |
|--------|------|----------|
| `getAll()` | GET | `/api/v1/tenants` |
| `getById(tenantId)` | GET | `/api/v1/tenants/{tenantId}` |
| `create(request)` | POST | `/api/v1/tenants` |
| `update(tenantId, request)` | PUT | `/api/v1/tenants/{tenantId}` |
| `delete(tenantId)` | DELETE | `/api/v1/tenants/{tenantId}` |
| `getPropertyTenants(propertyId)` | GET | `/api/v1/properties/{propertyId}/tenants` |
| `assignToProperty(propertyId, tenantId, request)` | POST | `/api/v1/properties/{propertyId}/tenants/{tenantId}/assign` |
| `removeFromProperty(propertyId, tenantId)` | POST | `/api/v1/properties/{propertyId}/tenants/{tenantId}/remove` |

### ContractService — `src/app/features/contracts/services/contract.service.ts`
| Method | HTTP | Endpoint |
|--------|------|----------|
| `getAll(propertyId)` | GET | `/api/v1/properties/{propertyId}/contracts` |
| `getById(propertyId, contractId)` | GET | `/api/v1/properties/{propertyId}/contracts/{contractId}` |
| `create(propertyId, request)` | POST | `/api/v1/properties/{propertyId}/contracts` |
| `terminate(propertyId, contractId, request?)` | POST | `/api/v1/properties/{propertyId}/contracts/{contractId}/terminate` |
| `getDocuments(propertyId, contractId)` | GET | `/api/v1/properties/{propertyId}/contracts/{contractId}/documents` |
| `getUploadUrl(propertyId, contractId, filename, contentType)` | GET | `/api/v1/properties/{propertyId}/contracts/{contractId}/documents/upload-url` |
| `confirmDocument(propertyId, contractId, request)` | POST | `/api/v1/properties/{propertyId}/contracts/{contractId}/documents/confirm` |
| `getDownloadUrl(propertyId, contractId, docId)` | GET | `/api/v1/properties/{propertyId}/contracts/{contractId}/documents/{docId}/download-url` |

### ReportService — `src/app/features/reports/services/report.service.ts`
| Method | HTTP | Endpoint |
|--------|------|----------|
| `getMeterReadingsCsv(propertyId, from, to)` | GET | `/api/v1/properties/{propertyId}/reports/meter-readings/csv` |
| `getProfitabilityPdf(propertyId, from, to)` | GET | `/api/v1/properties/{propertyId}/reports/profitability/pdf` |
| `getProfitabilityComparison(propertyId, periods)` | GET | `/api/v1/properties/{propertyId}/reports/profitability/comparison` |
| `requestAsyncReport(propertyId, request)` | POST | `/api/v1/properties/{propertyId}/reports/async` |
| `getReportStatus(propertyId, reportRequestId)` | GET | `/api/v1/properties/{propertyId}/reports/{reportRequestId}` |

### NotificationService — `src/app/features/notifications/services/notification.service.ts`
| Method | HTTP | Endpoint |
|--------|------|----------|
| `getPreferences()` | GET | `/api/v1/notifications/preferences` |
| `updatePreferences(request)` | PUT | `/api/v1/notifications/preferences` |

### AdminService — `src/app/features/admin/services/admin.service.ts`
| Method | HTTP | Endpoint |
|--------|------|----------|
| `getUsers(page, size)` | GET | `/api/v1/admin/users` |
| `getUserById(userId)` | GET | `/api/v1/admin/users/{userId}` |
| `getAllProperties()` | GET | `/api/v1/admin/properties` |
| `getAuditLog(filters)` | GET | `/api/v1/admin/audit-log` |
| `getSystemHealth()` | GET | `/api/v1/admin/system/health-detailed` |

---

## Routing (app.routes.ts structure)

The routing file already exists at `src/app/app.routes.ts` and is structurally complete. The complete lazy-loaded tree is:

```
/                         → redirect to /dashboard
/auth                     → AuthLayoutComponent (lazy)
  /login                  → LoginComponent
  /register               → RegisterComponent
  /register/success       → RegisterSuccessComponent
  /verify-email           → VerifyEmailComponent
  /forgot-password        → ForgotPasswordComponent
  /reset-password         → ResetPasswordComponent
/verify-email             → VerifyEmailComponent (top-level for email links)

/ (canActivate: authGuard) → MainLayoutComponent (lazy)
  /dashboard              → DashboardComponent
  /tenants                → TenantListComponent
  /tenants/new            → TenantFormComponent
  /tenants/:tenantId      → TenantDetailComponent
  /tenants/:tenantId/edit → TenantFormComponent
  /properties             → PropertyListComponent
  /properties/new         → PropertyFormComponent
  /properties/:id/edit    → PropertyFormComponent
  /properties/:id         → PropertyDetailComponent
  /properties/:id/meters              → MeterListComponent
  /properties/:id/meters/new          → MeterFormComponent
  /properties/:id/meters/:meterId     → MeterDetailComponent
  /properties/:id/meters/:meterId/edit → MeterFormComponent
  /properties/:id/meters/:meterId/replace → MeterReplacementFormComponent
  /properties/:id/contracts/new       → ContractFormComponent
  /properties/:id/contracts/:id       → ContractDetailComponent
  /properties/:id/profitability       → ProfitabilityDashboardComponent
  /notifications/preferences          → NotificationPreferencesComponent
  /notifications/history              → NotificationHistoryComponent
  /reports                → ReportHubComponent
  /reports/meter-readings → CsvDownloadComponent
  /reports/async          → AsyncReportComponent
  /settings/profile       → ProfileSettingsComponent
  /settings/language      → LanguageSettingsComponent
  /admin (canActivate: adminGuard)
    /admin                → AdminDashboardComponent
    /admin/users          → AdminUserListComponent
    /admin/users/:id      → AdminUserDetailComponent
    /admin/audit-log      → AdminAuditLogComponent
    /admin/properties     → AdminPropertyListComponent
    /admin/system         → AdminSystemHealthComponent
/**                       → NotFoundComponent
```

---

## Component Inventory

### Layout Components

| Selector | File Path | Key @Input/@Output | Material Components |
|----------|-----------|-------------------|---------------------|
| `pms-auth-layout` | `layout/auth-layout/auth-layout.component.ts` | — | MatCard |
| `pms-main-layout` | `layout/main-layout/main-layout.component.ts` | — | MatSidenavModule |
| `pms-header` | `layout/main-layout/header/header.component.ts` | — | MatToolbar, MatMenu, MatBadge |
| `pms-sidebar` | `layout/main-layout/sidebar/sidebar.component.ts` | — | MatList, MatIcon |

### Shared Components

| Selector | File Path | Key @Input/@Output | Material Components |
|----------|-----------|-------------------|---------------------|
| `pms-language-switcher` | `shared/components/language-switcher/language-switcher.component.ts` | — | MatMenu, MatButton |
| `pms-loading-spinner` | `shared/components/loading-spinner/loading-spinner.component.ts` | `@Input() overlay: boolean` | MatProgressSpinner |
| `pms-skeleton-loader` | `shared/components/skeleton-loader/skeleton-loader.component.ts` | `@Input() type: 'card'\|'list'\|'table'`, `@Input() rowCount: number` | — |
| `pms-confirmation-dialog` | `shared/components/confirmation-dialog/confirmation-dialog.component.ts` | MAT_DIALOG_DATA: `{title, message, confirmLabel, cancelLabel, dangerous}` | MatDialog, MatButton |
| `pms-page-header` | `shared/components/page-header/page-header.component.ts` | `@Input() title: string`, `@Input() subtitle?: string`, `ng-content` for actions | — |
| `pms-empty-state` | `shared/components/empty-state/empty-state.component.ts` | `@Input() icon`, `@Input() title`, `@Input() description`, `@Input() actionLabel`, `@Output() actionClick` | MatIcon, MatButton |
| `pms-error-state` | `shared/components/error-state/error-state.component.ts` | `@Input() message: string`, `@Output() retry` | MatButton, MatIcon |
| `pms-status-badge` | `shared/components/status-badge/status-badge.component.ts` | `@Input() status: string`, `@Input() type: 'contract'\|'meter'\|'tenant'` | MatChip |
| `pms-date-range-picker` | `shared/components/date-range-picker/date-range-picker.component.ts` | `@Input() fromDate`, `@Input() toDate`, `@Output() rangeChange` | MatDatepicker, MatFormField |
| `pms-file-upload` | `shared/components/file-upload/file-upload.component.ts` | `@Input() accept: string`, `@Input() maxSizeMb: number`, `@Output() fileSelected`, `@Output() uploadComplete` | MatProgressBar |
| `pms-currency-display` | `shared/components/currency-display/currency-display.component.ts` | `@Input() amount: number`, `@Input() currency: string` | — |

### Feature Components — Auth

| Selector | File Path | Type | Material Components |
|----------|-----------|------|---------------------|
| `pms-login` | `features/auth/login/login.component.ts` | Smart | MatCard, MatFormField, MatInput, MatButton, MatProgressSpinner |
| `pms-register` | `features/auth/register/register.component.ts` | Smart | MatCard, MatFormField, MatInput, MatButton |
| `pms-register-success` | `features/auth/register-success/register-success.component.ts` | Smart | MatCard, MatIcon, MatButton |
| `pms-forgot-password` | `features/auth/forgot-password/forgot-password.component.ts` | Smart | MatCard, MatFormField, MatInput, MatButton |
| `pms-reset-password` | `features/auth/reset-password/reset-password.component.ts` | Smart | MatCard, MatFormField, MatInput, MatButton |
| `pms-verify-email` | `features/auth/verify-email/verify-email.component.ts` | Smart | MatCard, MatIcon, MatProgressSpinner |

### Feature Components — Dashboard

| Selector | File Path | Type | Material Components |
|----------|-----------|------|---------------------|
| `pms-dashboard` | `features/dashboard/dashboard.component.ts` | Smart | MatCard, MatIcon |
| `pms-stat-card` | `features/dashboard/stat-card/stat-card.component.ts` | Dumb | MatCard, MatIcon |
| `pms-lease-alert-banner` | `features/dashboard/lease-alert-banner/lease-alert-banner.component.ts` | Dumb | MatIcon |

### Feature Components — Properties

| Selector | File Path | Type | Material Components |
|----------|-----------|------|---------------------|
| `pms-property-list` | `features/properties/property-list/property-list.component.ts` | Smart | MatFormField, MatInput, MatButton |
| `pms-property-card` | `features/properties/property-card/property-card.component.ts` | Dumb | MatCard, MatChip, MatMenu, MatIcon |
| `pms-property-form` | `features/properties/property-form/property-form.component.ts` | Smart | MatFormField, MatInput, MatButton, MatCard |
| `pms-property-detail` | `features/properties/property-detail/property-detail.component.ts` | Smart | MatTab, MatCard, MatButton |

### Feature Components — Meters

| Selector | File Path | Type | Material Components |
|----------|-----------|------|---------------------|
| `pms-meter-list` | `features/meters/meter-list/meter-list.component.ts` | Smart | MatButton, MatIcon |
| `pms-meter-card` | `features/meters/meter-card/meter-card.component.ts` | Dumb | MatCard, MatChip, MatIcon |
| `pms-meter-form` | `features/meters/meter-form/meter-form.component.ts` | Smart | MatFormField, MatInput, MatSelect, MatDatepicker, MatButton |
| `pms-meter-detail` | `features/meters/meter-detail/meter-detail.component.ts` | Smart | MatTab, MatCard, MatTable |
| `pms-reading-form` | `features/meters/reading-form/reading-form.component.ts` | Smart | MatFormField, MatInput, MatDatepicker, MatButton, MatProgressBar |
| `pms-reading-history` | `features/meters/reading-history/reading-history.component.ts` | Smart | MatTable, MatPaginator |
| `pms-reading-row` | `features/meters/reading-row/reading-row.component.ts` | Dumb | MatIcon |
| `pms-meter-replacement-form` | `features/meters/meter-replacement-form/meter-replacement-form.component.ts` | Smart | MatFormField, MatInput, MatDatepicker, MatButton |
| `pms-tariff-list` | `features/meters/tariff-list/tariff-list.component.ts` | Smart | MatTable, MatButton |
| `pms-tariff-form` | `features/meters/tariff-form/tariff-form.component.ts` | Smart | MatFormField, MatInput, MatDatepicker, MatDialog |

### Feature Components — Tenants

| Selector | File Path | Type | Material Components |
|----------|-----------|------|---------------------|
| `pms-tenant-list` | `features/tenants/tenant-list/tenant-list.component.ts` | Smart | MatTable, MatPaginator, MatButton |
| `pms-tenant-form` | `features/tenants/tenant-form/tenant-form.component.ts` | Smart | MatFormField, MatInput, MatButton, MatCard |
| `pms-tenant-detail` | `features/tenants/tenant-detail/tenant-detail.component.ts` | Smart | MatCard, MatTab, MatTimeline |
| `pms-occupancy-assign` | `features/tenants/occupancy-assign/occupancy-assign.component.ts` | Smart | MatDialog, MatFormField, MatDatepicker |
| `pms-occupancy-remove-dialog` | `features/tenants/occupancy-remove-dialog/occupancy-remove-dialog.component.ts` | Smart | MatDialog, MatButton |

### Feature Components — Contracts

| Selector | File Path | Type | Material Components |
|----------|-----------|------|---------------------|
| `pms-contract-list` | `features/contracts/contract-list/contract-list.component.ts` | Smart | MatTable, MatChip, MatButton |
| `pms-contract-form` | `features/contracts/contract-form/contract-form.component.ts` | Smart | MatFormField, MatInput, MatSelect, MatDatepicker, MatButton |
| `pms-contract-detail` | `features/contracts/contract-detail/contract-detail.component.ts` | Smart | MatCard, MatTab, MatList |
| `pms-contract-terminate-dialog` | `features/contracts/contract-terminate-dialog/contract-terminate-dialog.component.ts` | Smart | MatDialog, MatFormField, MatDatepicker |

### Feature Components — Profitability

| Selector | File Path | Type | Material Components |
|----------|-----------|------|---------------------|
| `pms-profitability-dashboard` | `features/reports/profitability-dashboard/profitability-dashboard.component.ts` | Smart | MatCard, MatTab, MatButton |
| `pms-profitability-chart` | `features/profitability/profitability-chart/profitability-chart.component.ts` | Dumb | NgxEcharts |
| `pms-consumption-breakdown` | `features/profitability/consumption-breakdown/consumption-breakdown.component.ts` | Dumb | MatTable |
| `pms-stale-banner` | `features/profitability/stale-banner/stale-banner.component.ts` | Dumb | MatIcon |

### Feature Components — Reports

| Selector | File Path | Type | Material Components |
|----------|-----------|------|---------------------|
| `pms-report-hub` | `features/reports/report-hub/report-hub.component.ts` | Smart | MatCard, MatButton, MatIcon |
| `pms-csv-download` | `features/reports/csv-download/csv-download.component.ts` | Smart | MatFormField, MatSelect, MatDatepicker, MatButton, MatProgressBar |
| `pms-async-report` | `features/reports/async-report/async-report.component.ts` | Smart | MatCard, MatProgressSpinner, MatChip |

### Feature Components — Settings / Notifications

| Selector | File Path | Type | Material Components |
|----------|-----------|------|---------------------|
| `pms-profile-settings` | `features/settings/profile-settings/profile-settings.component.ts` | Smart | MatTab, MatFormField, MatInput, MatButton |
| `pms-language-settings` | `features/settings/language-settings/language-settings.component.ts` | Smart | MatCard, MatRadioGroup |
| `pms-notification-preferences` | `features/notifications/notification-preferences/notification-preferences.component.ts` | Smart | MatSlideToggle, MatSelect, MatButton |
| `pms-notification-history` | `features/notifications/notification-history/notification-history.component.ts` | Smart | MatTable, MatPaginator |

### Feature Components — Admin

| Selector | File Path | Type | Material Components |
|----------|-----------|------|---------------------|
| `pms-admin-dashboard` | `features/admin/admin-dashboard/admin-dashboard.component.ts` | Smart | MatCard, MatIcon |
| `pms-admin-user-list` | `features/admin/admin-user-list/admin-user-list.component.ts` | Smart | MatTable, MatPaginator, MatButton |
| `pms-admin-user-detail` | `features/admin/admin-user-detail/admin-user-detail.component.ts` | Smart | MatCard, MatTab, MatTable |
| `pms-admin-property-list` | `features/admin/admin-property-list/admin-property-list.component.ts` | Smart | MatTable, MatPaginator |
| `pms-admin-audit-log` | `features/admin/admin-audit-log/admin-audit-log.component.ts` | Smart | MatTable, MatChip, MatDatepicker |
| `pms-admin-system-health` | `features/admin/admin-system-health/admin-system-health.component.ts` | Smart | MatCard, MatIcon, MatProgressBar |

---

## Sprint Plans (F1–F9)

---

### Sprint F1: Foundation + Auth

**Goal:** Deliver a fully working authentication flow — login, register, email verify, forgot/reset password — with i18n (PL/EN) and the visual foundation (design tokens, typography, global styles).

**Mockup:** `design/whimsy-output.md` sections: Empty States (for auth states), Language Switch Animation (section 3)

**Already exists:**
- `AuthService` — complete with all 8 auth methods
- `TokenService` — complete
- `auth.guard.ts`, `admin.guard.ts` — complete
- All 5 HTTP interceptors — complete
- `LanguageService`, `ErrorTranslationService`, 3 locale pipes — complete
- `TranslocoHttpLoader` — complete
- `AuthLayoutComponent` — scaffold exists, needs full template
- Auth component files — all 6 exist, need full templates and reactive forms
- `PasswordMatchValidator` — exists

**Files to create:**
```
src/assets/i18n/pl/common.json
src/assets/i18n/pl/auth.json
src/assets/i18n/pl/validation.json
src/assets/i18n/en/common.json
src/assets/i18n/en/auth.json
src/assets/i18n/en/validation.json
src/styles/tokens.css                        (design tokens — colors, spacing, radius, shadows, utility colors)
src/styles/typography.scss
src/styles/reset.scss
src/styles/utilities.scss
src/app/features/dashboard/models/dashboard.models.ts
```

**Files to complete (templates + logic):**
```
src/app/layout/auth-layout/auth-layout.component.ts
src/app/features/auth/login/login.component.ts
src/app/features/auth/register/register.component.ts
src/app/features/auth/register-success/register-success.component.ts
src/app/features/auth/verify-email/verify-email.component.ts
src/app/features/auth/forgot-password/forgot-password.component.ts
src/app/features/auth/reset-password/reset-password.component.ts
src/app/shared/components/language-switcher/language-switcher.component.ts
```

**Components:**
- `pms-auth-layout` — centered card layout, language switcher in top-right, logo
- `pms-login` — email + password ReactiveForm, submit with loading state, link to register and forgot-password
- `pms-register` — firstName, lastName, email, password, confirmPassword (PasswordMatchValidator), link to login
- `pms-register-success` — "Sprawdź skrzynkę pocztową" card with check-mark icon, link back to login
- `pms-verify-email` — reads `?token=` from URL, auto-POSTs, shows spinner → success or error
- `pms-forgot-password` — email input, submit returns success card regardless of backend
- `pms-reset-password` — reads `?token=` from URL, new-password + confirm fields
- `pms-language-switcher` — MatMenu with PL/EN options, flag emoji, calls LanguageService

**API endpoints:**
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/verify-email`
- `POST /api/v1/auth/forgot-password`
- `POST /api/v1/auth/reset-password`

**i18n keys (new files):**
- `pl/auth.json` + `en/auth.json`: `auth.login.*`, `auth.register.*`, `auth.forgotPassword.*`, `auth.resetPassword.*`, `auth.verifyEmail.*`, `auth.errors.*`
- `pl/common.json` + `en/common.json`: `nav.*`, `buttons.*`, `common.errors.*`, `common.languageSwitcher.*`, `app.*`
- `pl/validation.json` + `en/validation.json`: `validation.required`, `validation.email`, `validation.minlength`, `validation.maxlength`, `validation.passwordMismatch`, `validation.passwordStrength`

**Animations (from whimsy-output.md):**
- Language switch fade: `.lang-transitioning { animation: langFade 200ms ease-in-out }` — applied to `#main-content` on language change
- Language switch toast: slides in from right, 2500ms auto-dismiss
- `@media (prefers-reduced-motion: reduce)` — disable all animations

**Unit tests:**
- `LoginComponent: renders email and password fields`
- `LoginComponent: disables submit button when form is invalid`
- `LoginComponent: calls AuthService.login on valid submit`
- `LoginComponent: shows error snackbar on login failure`
- `LoginComponent: navigates to /dashboard on successful login`
- `RegisterComponent: validates password confirmation match`
- `RegisterComponent: calls AuthService.register on valid submit`
- `RegisterComponent: navigates to register/success on 201`
- `ForgotPasswordComponent: calls AuthService.forgotPassword and shows success state`
- `ResetPasswordComponent: reads token from query params and calls resetPassword`
- `VerifyEmailComponent: auto-submits token on init and navigates to login`
- `LanguageSwitcherComponent: calls LanguageService.setLanguage on selection`
- `LanguageSwitcherComponent: shows current language flag and name`
- `AuthService: stores tokens after successful login`
- `AuthService: clears tokens on logout`
- `AuthService: calls refresh when access token expired`

**E2E tests (Playwright):**
- `Auth: user can log in with valid credentials and sees dashboard`
- `Auth: login form shows validation errors for empty fields`
- `Auth: login shows error for wrong password`
- `Auth: user can register and sees register-success page`
- `Auth: email verification succeeds and redirects to login`
- `Auth: forgot password form accepts email and shows success state`
- `Auth: reset password form validates matching passwords`
- `Auth: language switcher changes UI to English`
- `Auth: language preference persists after page reload`

**Definition of Done:**
- [ ] All 6 auth pages render correctly in PL and EN
- [ ] Login flow completes end-to-end with real backend
- [ ] Register → verify-email flow completes end-to-end
- [ ] Language switch persists to localStorage
- [ ] All translation keys present in both PL and EN JSON files
- [ ] `@media (prefers-reduced-motion: reduce)` respected
- [ ] All 15 unit tests pass
- [ ] All 9 E2E scenarios pass in Chromium
- [ ] No TypeScript strict-mode errors
- [ ] Lighthouse a11y score ≥ 90 on login page

---

### Sprint F2: App Shell + Dashboard

**Goal:** Deliver the authenticated shell (sidebar navigation, header with user menu and notification bell) and a fully instrumented dashboard with 4 stat cards, an ECharts revenue chart, and lease-expiry alert banners.

**Mockup:** `design/whimsy-output.md` sections: 1.3 StatCard Stagger, 1.2 Profitability Positive Result, 2.1 No Properties empty state

**Already exists:**
- `DashboardComponent` — basic shell with single property-count card and empty state; needs 3 more stat cards + ECharts
- `MainLayoutComponent` — scaffold exists, needs sidenav + header wiring
- `SidebarComponent` — scaffold exists, needs nav items and active state
- `HeaderComponent` — scaffold exists
- `PageHeaderComponent` — complete
- `EmptyStateComponent` — complete
- `SkeletonLoaderComponent` — complete

**Files to create:**
```
src/app/features/dashboard/stat-card/stat-card.component.ts
src/app/features/dashboard/stat-card/stat-card.component.scss
src/app/features/dashboard/lease-alert-banner/lease-alert-banner.component.ts
src/app/features/dashboard/lease-alert-banner/lease-alert-banner.component.scss
src/app/layout/main-layout/sidebar/nav-item.component.ts
src/assets/i18n/pl/dashboard.json
src/assets/i18n/en/dashboard.json
```

**Files to complete:**
```
src/app/layout/main-layout/main-layout.component.ts
src/app/layout/main-layout/main-layout.component.scss
src/app/layout/main-layout/header/header.component.ts
src/app/layout/main-layout/header/header.component.scss
src/app/layout/main-layout/sidebar/sidebar.component.ts
src/app/layout/main-layout/sidebar/sidebar.component.scss
src/app/features/dashboard/dashboard.component.ts
```

**Components:**
- `pms-main-layout` — `MatSidenav` with responsive breakpoint (mobile: overlay; desktop: side). Header + sidebar + router-outlet.
- `pms-header` — MatToolbar with app logo, page title via Router events, `pms-language-switcher`, user menu (profile, settings, logout), notification bell with MatBadge count
- `pms-sidebar` — MatNavList with links: Dashboard, Properties, Tenants, Reports, Settings, Admin (role-gated). Active link highlight via RouterLinkActive
- `pms-stat-card` — `@Input() label: string`, `@Input() value: number | string`, `@Input() icon: string`, `@Input() color: 'primary' | 'success' | 'warning' | 'error'`, `@Input() route?: string`. Emits `fadeSlideUp` stagger animation on init
- `pms-lease-alert-banner` — `@Input() alerts: ExpiringContractAlert[]`. Renders amber left-border alert cards with pulsing bell icon. "Umowa wygasa za N dni — [adres]"
- `pms-dashboard` — fetches properties, computes counts, renders 4 stat cards: Nieruchomości, Aktywni najemcy, Odczyty do zrobienia, Zysk netto (this month). ECharts bar chart of last 6 months income/costs. LeaseAlertBanner. Empty state if no properties

**API endpoints:**
- `GET /api/v1/properties` — for property count and expiring contract derivation
- `GET /api/v1/tenants` — for active tenant count

**i18n keys:**
- `dashboard.welcome`, `dashboard.welcomeGeneric`, `dashboard.stats.properties`, `dashboard.stats.tenants`, `dashboard.stats.readingsDue`, `dashboard.stats.netProfit`, `dashboard.emptyState.*`, `dashboard.chart.title`, `dashboard.chart.income`, `dashboard.chart.costs`, `dashboard.alerts.expiringContract`, `dashboard.alerts.daysUntilExpiry`

**Animations (from whimsy-output.md section 1.3):**
- StatCard stagger: `fadeSlideUp 400ms cubic-bezier(0,0,0.2,1)` with delays 50ms / 120ms / 190ms / 260ms
- Profit StatCard glow: `profitGlowPulse 600ms ease-out 600ms 1 both` when `grossProfit > 0`
- Profit counter: animates from 0 to value using `animateProfitCounter` (duration 400ms ease-out cubic)
- Bell icon pulse: `bellPulse 2s ease-in-out 1s 1` on lease expiry alerts (plays once)
- All animations respect `prefers-reduced-motion: reduce`

**Unit tests:**
- `StatCardComponent: renders label and value`
- `StatCardComponent: applies correct color class`
- `StatCardComponent: navigates on click when route provided`
- `DashboardComponent: renders 4 stat cards when properties exist`
- `DashboardComponent: shows empty state when no properties`
- `DashboardComponent: shows skeleton loader during loading`
- `LeaseAlertBannerComponent: renders one alert per expiring contract`
- `LeaseAlertBannerComponent: displays days-until-expiry correctly`
- `SidebarComponent: highlights active nav item`
- `SidebarComponent: hides admin link for non-admin user`
- `HeaderComponent: shows user email in menu`
- `HeaderComponent: calls AuthService.logout on logout click`

**E2E tests (Playwright):**
- `Dashboard: authenticated user sees sidebar and header`
- `Dashboard: sidebar navigation links open correct pages`
- `Dashboard: 4 stat cards visible with numeric values`
- `Dashboard: empty state shows when user has no properties`
- `Dashboard: lease expiry alert visible when contract expires within 30 days`
- `Dashboard: mobile view collapses sidebar to hamburger`
- `Dashboard: header user menu shows logout option`

**Definition of Done:**
- [ ] Sidebar navigates to all 6 main sections
- [ ] Header shows user email and language switcher
- [ ] Dashboard shows 4 stat cards with real data from API
- [ ] ECharts chart renders (even with mock data if profitability endpoint not yet wired)
- [ ] Lease alert banners render for contracts expiring within 30 days
- [ ] Stagger animation plays on dashboard load
- [ ] Responsive layout: sidebar overlays on mobile
- [ ] All 12 unit tests pass
- [ ] All 7 E2E scenarios pass

---

### Sprint F3: Properties Module

**Goal:** Deliver a complete property management experience — card grid with search/filter, create and edit forms with validation, and a tabbed property detail page hosting child module links.

**Mockup:** `design/whimsy-output.md` section 2.1 (No Properties empty state)

**Already exists:**
- `PropertyListComponent` — complete (search, grid, delete with confirm dialog)
- `PropertyCardComponent` — scaffold exists with `@Input() property`, `@Output() editClick`, `@Output() deleteClick`
- `PropertyFormComponent` — scaffold exists
- `PropertyDetailComponent` — scaffold exists
- `PropertyService` — `getAll()`, `getById()`, `create()`, `update()`, `delete()` scaffolded
- `property.models.ts` — `PropertyResponse`, `CreatePropertyRequest` defined

**Files to create:**
```
src/assets/i18n/pl/properties.json
src/assets/i18n/en/properties.json
src/app/features/properties/property-detail/property-tabs/property-tabs.component.ts
```

**Files to complete:**
```
src/app/features/properties/property-card/property-card.component.ts
src/app/features/properties/property-card/property-card.component.scss
src/app/features/properties/property-form/property-form.component.ts
src/app/features/properties/property-detail/property-detail.component.ts
src/app/features/properties/services/property.service.ts
```

**Components:**
- `pms-property-card` — MatCard with property name, address (ul. Marszałkowska 12/4, Warszawa), city, MatMenu with Edit/Delete actions, `pms-status-badge` for active contract indicator
- `pms-property-form` — ReactiveForm: name (required, max 100), address (required), city (required), postalCode (format validator `\d{2}-\d{3}`), country (default 'PL'), description (optional textarea). Dual-mode: create (POST) and edit (PUT). Cancel → navigate back. Success → navigate to property detail
- `pms-property-detail` — MatTabGroup with tabs: Overview (address card, stats), Meters (router-link), Tenants (router-link), Contracts (router-link), Profitability (router-link). Page header with Edit and Delete buttons

**API endpoints:**
- `GET /api/v1/properties` (already wired in PropertyListComponent)
- `GET /api/v1/properties/{id}`
- `POST /api/v1/properties`
- `PUT /api/v1/properties/{id}`
- `DELETE /api/v1/properties/{id}`

**i18n keys:**
- `properties.list.*`, `properties.card.*`, `properties.form.*`, `properties.detail.*`, `properties.delete.*`, `properties.errors.*`
- Polish test data in E2E: name="Mieszkanie Marszałkowska", address="ul. Marszałkowska 12/4", city="Warszawa", postalCode="00-001"

**Animations:**
- Card hover: `box-shadow` transition 200ms ease — subtle elevation increase on hover
- Delete confirmation dialog: standard MatDialog enter/exit animation

**Unit tests:**
- `PropertyCardComponent: renders property name and address`
- `PropertyCardComponent: emits editClick with property id`
- `PropertyCardComponent: emits deleteClick with property object`
- `PropertyFormComponent: renders in create mode without pre-filled data`
- `PropertyFormComponent: pre-fills fields in edit mode from route param`
- `PropertyFormComponent: validates required fields`
- `PropertyFormComponent: validates Polish postal code format`
- `PropertyFormComponent: calls PropertyService.create on submit in create mode`
- `PropertyFormComponent: calls PropertyService.update on submit in edit mode`
- `PropertyFormComponent: navigates to property detail after successful create`
- `PropertyDetailComponent: renders tabs for Meters, Tenants, Contracts, Profitability`
- `PropertyDetailComponent: shows property name in page header`
- `PropertyService: getAll returns list of properties`
- `PropertyService: create POSTs to correct endpoint`
- `PropertyService: delete sends DELETE request`

**E2E tests (Playwright):**
- `Properties: user can create new property with Polish address`
- `Properties: newly created property appears in property list`
- `Properties: user can edit property name and address`
- `Properties: user can delete property with confirmation dialog`
- `Properties: property list search filters by name`
- `Properties: property list search filters by city`
- `Properties: empty state shows on first load with no properties`
- `Properties: property detail shows tabs for sub-modules`

**Definition of Done:**
- [ ] Property CRUD works end-to-end with real backend
- [ ] Polish postal code format validated (00-001)
- [ ] Search filters client-side in real time
- [ ] Delete requires confirmation dialog
- [ ] Property detail shows 5 tabs
- [ ] All 15 unit tests pass
- [ ] All 8 E2E scenarios pass

---

### Sprint F4: Tenants Module

**Goal:** Deliver a complete tenant management experience — data table with search, create/edit form, and a detail page with occupancy timeline showing assignment and removal history.

**Mockup:** `design/whimsy-output.md` section 2.4 (No Tenants empty state)

**Already exists:**
- `TenantListComponent` — scaffold exists
- `TenantFormComponent` — scaffold exists
- `TenantDetailComponent` — scaffold exists
- `OccupancyAssignComponent` — scaffold exists
- `OccupancyRemoveDialogComponent` — scaffold exists
- `TenantService` — all methods scaffolded
- `tenant.models.ts` — interfaces defined

**Files to create:**
```
src/assets/i18n/pl/tenants.json
src/assets/i18n/en/tenants.json
src/app/features/tenants/occupancy-timeline/occupancy-timeline.component.ts
src/app/features/tenants/occupancy-timeline/occupancy-timeline.component.scss
```

**Files to complete:**
```
src/app/features/tenants/tenant-list/tenant-list.component.ts
src/app/features/tenants/tenant-form/tenant-form.component.ts
src/app/features/tenants/tenant-detail/tenant-detail.component.ts
src/app/features/tenants/occupancy-assign/occupancy-assign.component.ts
src/app/features/tenants/occupancy-remove-dialog/occupancy-remove-dialog.component.ts
src/app/features/tenants/services/tenant.service.ts
```

**Components:**
- `pms-tenant-list` — MatTable (displayedColumns: name, email, phone, currentProperty, actions). Client-side search by name/email. MatPaginator (10 per page). Add button navigates to `/tenants/new`. Row click navigates to detail.
- `pms-tenant-form` — ReactiveForm: firstName (required), lastName (required), email (optional, email validator), phone (optional), notes (optional textarea). Dual-mode create/edit.
- `pms-tenant-detail` — Tabs: Info (name, contact data, notes card), Occupancy History (timeline). Assign to Property button opens `pms-occupancy-assign` dialog. Remove from property opens `pms-occupancy-remove-dialog`.
- `pms-occupancy-timeline` — Dumb component. `@Input() occupancies: TenantOccupancyResponse[]`. Renders vertical CSS timeline with property name, start date, end date (or "Aktualnie" if active). Active period in green, ended in grey.
- `pms-occupancy-assign` — MatDialog form: property selector (MatSelect from GET /properties), start date (MatDatepicker). Calls `TenantService.assignToProperty()`.
- `pms-occupancy-remove-dialog` — MatDialog with confirmation text and today's date as removal date.

**API endpoints:**
- `GET /api/v1/tenants`
- `GET /api/v1/tenants/{tenantId}`
- `POST /api/v1/tenants`
- `PUT /api/v1/tenants/{tenantId}`
- `DELETE /api/v1/tenants/{tenantId}`
- `GET /api/v1/properties/{propertyId}/tenants`
- `POST /api/v1/properties/{propertyId}/tenants/{tenantId}/assign`
- `POST /api/v1/properties/{propertyId}/tenants/{tenantId}/remove`

**i18n keys:**
- `tenants.list.*`, `tenants.form.*`, `tenants.detail.*`, `tenants.occupancy.*`, `tenants.errors.*`
- Polish test data: firstName="Jan", lastName="Kowalski", email="jan.kowalski@example.com", phone="+48 600 123 456"

**Animations:**
- Occupancy timeline items: `fadeSlideUp` stagger with 60ms delay between items (max 5 items animated)

**Unit tests:**
- `TenantListComponent: renders tenant rows in table`
- `TenantListComponent: filters by name on search input`
- `TenantListComponent: navigates to detail on row click`
- `TenantFormComponent: validates required firstName and lastName`
- `TenantFormComponent: validates email format when provided`
- `TenantFormComponent: calls TenantService.create in create mode`
- `TenantFormComponent: calls TenantService.update in edit mode`
- `TenantDetailComponent: renders tenant name in header`
- `TenantDetailComponent: shows occupancy timeline tab`
- `OccupancyTimelineComponent: renders active occupancy in green`
- `OccupancyTimelineComponent: renders ended occupancy with end date`
- `OccupancyAssignComponent: calls assignToProperty with selected property and date`
- `TenantService: getAll returns tenants list`
- `TenantService: assignToProperty POSTs to correct nested endpoint`

**E2E tests (Playwright):**
- `Tenants: user can create tenant Jan Kowalski`
- `Tenants: tenant appears in list after creation`
- `Tenants: user can edit tenant contact details`
- `Tenants: user can delete tenant with confirmation`
- `Tenants: search filters tenant list by name`
- `Tenants: tenant detail shows occupancy history tab`
- `Tenants: user can assign tenant to property`

**Definition of Done:**
- [ ] Tenant CRUD works end-to-end
- [ ] Occupancy assign and remove work
- [ ] Timeline renders active/ended states with correct colors
- [ ] Table paginates at 10 items
- [ ] All 14 unit tests pass
- [ ] All 7 E2E scenarios pass

---

### Sprint F5: Meters Module

**Goal:** Deliver the complete meter lifecycle — meter cards with utility-type color identity, add/edit meter form, meter detail with reading history, the mobile-optimized reading submission form with photo upload, and the meter replacement workflow.

**Mockup:** `design/whimsy-output.md` sections: 1.1 Meter Reading Submission Success (all 4 sub-animations), 4 Utility Type Visual Identity, 4.3 Utility Icon CSS

**Already exists:**
- `MeterListComponent`, `MeterCardComponent`, `MeterFormComponent`, `MeterDetailComponent` — scaffolds exist
- `ReadingFormComponent`, `MeterReplacementFormComponent` — scaffolds exist
- `TariffListComponent`, `TariffFormComponent` — scaffolds exist
- `MeterService`, `MeterReadingService`, `ReadingPhotoService`, `TariffService` — scaffolded
- `meter.models.ts` — all interfaces defined
- `FileUploadComponent` — complete
- `StatusBadgeComponent` — complete

**Files to create:**
```
src/assets/i18n/pl/meters.json
src/assets/i18n/en/meters.json
src/app/features/meters/reading-history/reading-history.component.ts
src/app/features/meters/reading-row/reading-row.component.ts
src/app/features/meters/reading-success-overlay/reading-success-overlay.component.ts
src/app/features/meters/reading-success-overlay/reading-success-overlay.component.scss
src/styles/utilities/utility-colors.css      (utility token definitions from whimsy-output.md §4.1)
```

**Files to complete:**
```
src/app/features/meters/meter-list/meter-list.component.ts
src/app/features/meters/meter-card/meter-card.component.ts
src/app/features/meters/meter-card/meter-card.component.scss
src/app/features/meters/meter-form/meter-form.component.ts
src/app/features/meters/meter-detail/meter-detail.component.ts
src/app/features/meters/reading-form/reading-form.component.ts
src/app/features/meters/reading-form/reading-form.component.scss
src/app/features/meters/meter-replacement-form/meter-replacement-form.component.ts
src/app/features/meters/tariff-list/tariff-list.component.ts
src/app/features/meters/tariff-form/tariff-form.component.ts
src/app/features/meters/services/meter.service.ts
src/app/features/meters/services/meter-reading.service.ts
src/app/features/meters/services/reading-photo.service.ts
```

**Components:**
- `pms-meter-list` — grid of `pms-meter-card` components. Add meter FAB. Fetches `GET /api/v1/properties/{propertyId}/meters` using propertyId from route params.
- `pms-meter-card` — utility-type icon with color identity (Electricity=amber bolt, Gas=orange flame, Water=blue water_drop, Heat=red thermostat). Serial number in monospace. Status badge (ACTIVE/REPLACED). "Dodaj odczyt" primary button. Last reading value + date. Card click → meter detail.
- `pms-meter-form` — Add meter: serialNumber (required), utilityType (MatSelect), installDate (MatDatepicker), initialReadingValue (required, min 0), unit (auto-populated by utilityType: kWh/m³/GJ). Edit mode for serialNumber only.
- `pms-meter-detail` — Tabs: Odczyty (ReadingHistoryComponent), Taryfy (TariffListComponent), Wymiany (replacement history table). Header shows utility icon, serial, status badge, "Dodaj odczyt" and "Wymień licznik" buttons.
- `pms-reading-form` — Previous value displayed (read-only). New value input (min: previousValue, required). Date picker (default: today). Optional photo upload via `pms-file-upload`. "Delta zużycia" live calculation below input. On success → show `pms-reading-success-overlay`. Large touch targets for mobile.
- `pms-reading-success-overlay` — Fullscreen overlay (or modal). Green circle with springy scaleIn 400ms. Counter animates 0→delta using `animateCounter` (300ms ease-out). `success-delta-card` fades in 400ms after circle. "Odczyt zapisany!" toast slides in from right. Auto-navigates back after 2s.
- `pms-reading-history` — MatTable: date, value, consumption (delta), photo link. MatPaginator 10/page.
- `pms-reading-row` — Dumb row component with formatted date and consumption.
- `pms-meter-replacement-form` — newSerialNumber, replacementDate, oldFinalReading, newInitialReading (must be ≥ 0), reason (optional). Confirms before submit (ConfirmationDialog).
- `pms-tariff-list` — Table of tariffs with effectiveFrom, pricePerUnit, unit. Add tariff button.
- `pms-tariff-form` — MatDialog form: effectiveFrom (DatePicker), pricePerUnit, unit.

**API endpoints:**
- `GET /api/v1/properties/{propertyId}/meters`
- `GET /api/v1/properties/{propertyId}/meters/{meterId}`
- `POST /api/v1/properties/{propertyId}/meters`
- `GET /api/v1/properties/{propertyId}/meters/{meterId}/readings`
- `POST /api/v1/properties/{propertyId}/meters/{meterId}/readings`
- `POST /api/v1/properties/{propertyId}/meters/{meterId}/replace`
- `GET /api/v1/properties/{propertyId}/meters/replacements`

**i18n keys:**
- `meters.list.*`, `meters.card.*`, `meters.form.*`, `meters.detail.*`, `meters.reading.*`, `meters.replacement.*`, `meters.tariff.*`, `meters.utilityType.*` (Energia elektryczna / Gaz ziemny / Woda zimna / Woda ciepła / Ciepłomierz), `meters.errors.*`

**Animations (from whimsy-output.md §1.1):**
- Reading success: green circle `scaleIn 400ms cubic-bezier(0.34, 1.56, 0.64, 1)` (springy overshoot)
- Counter: `animateCounter(el, delta, 300, '+', ' kWh')` — ease-out cubic
- Delta card: `fadeSlideUp 400ms delay-400ms`
- Toast: `toastSlideIn 250ms cubic-bezier(0,0,0.2,1)` from right, `toastSlideOut 200ms` on dismiss
- Utility icon: no animation — static color identity
- All animations respect `prefers-reduced-motion`

**Unit tests:**
- `MeterCardComponent: renders utility icon with correct color class for ELECTRICITY`
- `MeterCardComponent: renders utility icon with correct color class for GAS`
- `MeterCardComponent: renders utility icon with correct color class for WATER_COLD`
- `MeterCardComponent: renders serial number in monospace`
- `MeterCardComponent: shows ACTIVE status badge`
- `MeterFormComponent: populates unit field based on utilityType selection`
- `MeterFormComponent: validates initialReadingValue is non-negative`
- `MeterFormComponent: calls MeterService.add on valid submit`
- `ReadingFormComponent: shows previous reading value`
- `ReadingFormComponent: computes consumption delta live`
- `ReadingFormComponent: rejects value less than previous reading`
- `ReadingFormComponent: triggers file upload flow on photo selection`
- `ReadingFormComponent: shows success overlay after successful POST`
- `ReadingHistoryComponent: renders readings in table with formatted dates`
- `MeterReplacementFormComponent: validates newInitialReading is non-negative`
- `MeterService: getAll calls correct nested URL`
- `MeterReadingService: recordReading POSTs to correct endpoint`

**E2E tests (Playwright):**
- `Meters: user can add electricity meter to property`
- `Meters: electricity meter card shows amber bolt icon`
- `Meters: gas meter card shows orange flame icon`
- `Meters: user can record a meter reading`
- `Meters: reading success overlay shows with animated counter`
- `Meters: reading value below previous value shows validation error`
- `Meters: user can upload photo with meter reading`
- `Meters: user can replace meter with new serial number`
- `Meters: reading history shows previous readings in table`

**Definition of Done:**
- [ ] All 4 utility types render with correct color, icon, background
- [ ] Reading form shows previous value and live delta
- [ ] Success overlay animates (unless `prefers-reduced-motion`)
- [ ] Photo upload pre-signed URL flow works end-to-end
- [ ] Meter replacement creates new meter and archives old one
- [ ] All 17 unit tests pass
- [ ] All 9 E2E scenarios pass

---

### Sprint F6: Profitability Module — MVP Milestone

**Goal:** Deliver the profitability dashboard — the central value proposition of LokalManager. Period selector, ECharts combo chart (income bars + costs bars + profit line), fixed-costs management, contract management, and the profit counter animation. This sprint marks the MVP milestone.

**Mockup:** `design/whimsy-output.md` sections: 1.2 Profitability Positive Result, 2.5 No Contracts empty state

**Already exists:**
- `ProfitabilityDashboardComponent` — stub at `features/reports/profitability-dashboard/`
- `ContractListComponent`, `ContractFormComponent`, `ContractDetailComponent`, `ContractTerminateDialogComponent` — scaffolds
- `FixedCostListComponent`, `FixedCostFormComponent` — scaffolds
- `ContractService`, `FixedCostService` — scaffolded
- `contract.models.ts`, `fixed-cost.models.ts` — interfaces defined
- `DateRangePickerComponent` — complete

**Files to create:**
```
src/assets/i18n/pl/profitability.json
src/assets/i18n/en/profitability.json
src/assets/i18n/pl/contracts.json
src/assets/i18n/en/contracts.json
src/assets/i18n/pl/fixed-costs.json
src/assets/i18n/en/fixed-costs.json
src/app/features/profitability/profitability-chart/profitability-chart.component.ts
src/app/features/profitability/profitability-chart/profitability-chart.component.scss
src/app/features/profitability/consumption-breakdown/consumption-breakdown.component.ts
src/app/features/profitability/stale-banner/stale-banner.component.ts
```

**Files to complete:**
```
src/app/features/reports/profitability-dashboard/profitability-dashboard.component.ts
src/app/features/contracts/contract-list/contract-list.component.ts
src/app/features/contracts/contract-form/contract-form.component.ts
src/app/features/contracts/contract-detail/contract-detail.component.ts
src/app/features/contracts/contract-terminate-dialog/contract-terminate-dialog.component.ts
src/app/features/fixed-costs/fixed-cost-list/fixed-cost-list.component.ts
src/app/features/fixed-costs/fixed-cost-form/fixed-cost-form.component.ts
src/app/features/contracts/services/contract.service.ts
src/app/features/fixed-costs/services/fixed-cost.service.ts
```

**Components:**
- `pms-profitability-dashboard` — Period selector (DateRangePicker with presets: This Month, Last Month, Last 3 Months, Custom). StatCards: Przychody, Koszty, Zysk brutto, Zysk netto. ECharts combo chart. ConsumptionBreakdown table. StaleBanner if data is old. PDF download button. Profit counter animation if grossProfit > 0.
- `pms-profitability-chart` — Dumb. `@Input() data: ProfitabilityResult`. ECharts option: grouped bar (income/costs per month). Overlaid profit line. Responsive. `ngx-echarts` directive.
- `pms-consumption-breakdown` — Dumb. `@Input() costBreakdown: CostItem[]`. MatTable: label, type, amount (TranslatedCurrencyPipe). Sorted by amount descending.
- `pms-stale-banner` — Dumb. `@Input() lastCalculated: string`. Amber banner "Dane mogą być nieaktualne. Ostatnia kalkulacja: {date}".
- `pms-contract-list` — MatTable: tenant name, startDate, endDate, monthlyRent, status chip. Add contract button. Terminate action in row menu. Filter by status (MatButtonToggle: ALL / ACTIVE / TERMINATED).
- `pms-contract-form` — Tenant selector (MatSelect from GET /api/v1/tenants), startDate, endDate (optional), monthlyRent (required, min 0.01), depositAmount, currency (MatSelect, default PLN), document upload section (pms-file-upload, pre-signed URL flow).
- `pms-contract-detail` — Contract info card (tenant, dates, rent, deposit, status). Documents list with download links. Terminate button.
- `pms-contract-terminate-dialog` — MatDialog: optional terminationDate (DatePicker, default today), optional reason textarea.
- `pms-fixed-cost-list` — MatTable: label, amount, frequency, startDate. Add button opens form dialog. Edit/delete row actions.
- `pms-fixed-cost-form` — MatDialog form: label, amount, frequency (MatSelect: MONTHLY/QUARTERLY/ANNUALLY), startDate, endDate (optional).

**API endpoints:**
- `GET /api/v1/properties/{propertyId}/reports/profitability/pdf?from=&to=`
- `GET /api/v1/properties/{propertyId}/reports/profitability/comparison?periods=`
- `GET /api/v1/properties/{propertyId}/contracts`
- `POST /api/v1/properties/{propertyId}/contracts`
- `GET /api/v1/properties/{propertyId}/contracts/{contractId}`
- `POST /api/v1/properties/{propertyId}/contracts/{contractId}/terminate`
- `GET /api/v1/properties/{propertyId}/contracts/{contractId}/documents/upload-url`
- `POST /api/v1/properties/{propertyId}/contracts/{contractId}/documents/confirm`
- `GET /api/v1/properties/{propertyId}/contracts/{contractId}/documents`
- `GET /api/v1/properties/{propertyId}/contracts/{contractId}/documents/{docId}/download-url`

**i18n keys:**
- `profitability.dashboard.*`, `profitability.chart.*`, `profitability.stats.*`, `profitability.periods.*`, `profitability.breakdown.*`
- `contracts.list.*`, `contracts.form.*`, `contracts.detail.*`, `contracts.terminate.*`, `contracts.status.*`, `contracts.documents.*`, `contracts.errors.*`
- `fixedCosts.list.*`, `fixedCosts.form.*`, `fixedCosts.frequency.*`, `fixedCosts.errors.*`

**Animations (from whimsy-output.md §1.2):**
- Profit counter: `animateProfitCounter(el, targetValue, 'zł')` — duration 400ms ease-out cubic. Only when `grossProfit > 0`.
- Profit glow: `.stat-card.profit-positive { animation: profitGlowPulse 600ms ease-out 600ms 1 both }`. Applied only when profit positive.
- ECharts chart: `animation: true`, `animationDuration: 600`, `animationEasing: 'cubicOut'` in ECharts option.

**Unit tests:**
- `ProfitabilityDashboardComponent: renders period preset buttons`
- `ProfitabilityDashboardComponent: calls report service with selected date range`
- `ProfitabilityDashboardComponent: applies profit-positive class when grossProfit > 0`
- `ProfitabilityDashboardComponent: does not apply profit-positive class when grossProfit <= 0`
- `ProfitabilityChartComponent: receives data input and configures ECharts option`
- `ConsumptionBreakdownComponent: sorts cost items by amount descending`
- `ContractListComponent: renders contract rows with status chips`
- `ContractListComponent: filters by ACTIVE status`
- `ContractFormComponent: validates monthlyRent is positive`
- `ContractFormComponent: requires tenantId selection`
- `ContractTerminateDialogComponent: defaults to today as termination date`
- `FixedCostFormComponent: validates frequency selection`
- `ContractService: create POSTs to correct nested URL`
- `ContractService: terminate POSTs to correct terminate endpoint`
- `ContractService: getUploadUrl calls correct documents/upload-url endpoint`

**E2E tests (Playwright):**
- `Profitability: dashboard renders with empty state when no data`
- `Profitability: period selector changes date range and refetches`
- `Profitability: PDF download button triggers file download`
- `Contracts: user can create contract for Jan Kowalski with rent 2400 PLN`
- `Contracts: contract appears in list with ACTIVE status`
- `Contracts: user can terminate contract with reason`
- `Contracts: user can upload PDF document to contract`
- `Contracts: document download link generates pre-signed URL`
- `FixedCosts: user can add monthly fixed cost "Zarządzanie nieruchomością" 200 PLN`

**Definition of Done:**
- [ ] Profitability dashboard loads and renders ECharts chart
- [ ] Profit counter animates when profit is positive
- [ ] Contract CRUD complete including document upload
- [ ] Fixed cost CRUD complete
- [ ] PDF download triggers browser file save
- [ ] MVP feature set complete — property, meter, reading, contract, profitability all functional
- [ ] All 15 unit tests pass
- [ ] All 9 E2E scenarios pass

---

### Sprint F7: Reports Module

**Goal:** Deliver the full reports hub — synchronous CSV export, synchronous profitability PDF, and asynchronous report generation with polling and download history.

**Mockup:** `design/whimsy-output.md` section 1.1 toast animation (reused for report ready toast)

**Already exists:**
- `ReportHubComponent`, `CsvDownloadComponent` (as `csv-download`), `AsyncReportComponent` (as `async-report`) — scaffolds
- `ReportService` — all methods scaffolded
- `report.models.ts` — `ReportRequestResponse`, `AsyncReportRequest`, `ReportType`, `ReportStatus` defined
- `DateRangePickerComponent` — complete

**Files to create:**
```
src/assets/i18n/pl/reports.json
src/assets/i18n/en/reports.json
src/app/features/reports/download-history/download-history.component.ts
src/app/features/reports/report-card/report-card.component.ts
```

**Files to complete:**
```
src/app/features/reports/report-hub/report-hub.component.ts
src/app/features/reports/csv-download/csv-download.component.ts
src/app/features/reports/async-report/async-report.component.ts
src/app/features/reports/services/report.service.ts
```

**Components:**
- `pms-report-hub` — Grid of `pms-report-card` components. Cards: "Odczyty CSV" (description, date range required, download instantly), "Rentowność PDF" (description, date range, download instantly), "Raport asynchroniczny" (large/slow report, triggers async generation, polls status).
- `pms-report-card` — Dumb. `@Input() title`, `@Input() description`, `@Input() icon`, `@Input() route`. MatCard with hover elevation.
- `pms-csv-download` — Property selector (MatSelect from GET /properties), DateRangePicker. Download button. On click: triggers `GET /api/v1/properties/{id}/reports/meter-readings/csv` and uses `<a download>` trick to save file. MatProgressBar during request.
- `pms-async-report` — Property selector, DateRangePicker, ReportType selector (CSV/PDF). "Generuj raport" button → POST async → shows pending card with MatProgressSpinner. Polls `GET /reports/{requestId}` every 3 seconds with RxJS `interval + switchMap + takeUntil`. On COMPLETE: shows download link and success toast. On FAILED: shows error message. Download history list at bottom.
- `pms-download-history` — Local state (sessionStorage). Lists completed report downloads with filename, date, download link (if URL still valid).

**API endpoints:**
- `GET /api/v1/properties/{propertyId}/reports/meter-readings/csv?from=&to=`
- `GET /api/v1/properties/{propertyId}/reports/profitability/pdf?from=&to=`
- `GET /api/v1/properties/{propertyId}/reports/profitability/comparison?periods=`
- `POST /api/v1/properties/{propertyId}/reports/async`
- `GET /api/v1/properties/{propertyId}/reports/{reportRequestId}`

**i18n keys:**
- `reports.hub.*`, `reports.csv.*`, `reports.pdf.*`, `reports.async.*`, `reports.status.*` (PENDING/PROCESSING/COMPLETE/FAILED), `reports.history.*`, `reports.errors.*`

**Animations:**
- Report ready toast: reuse `toastSlideIn` animation from whimsy-output.md §1.1 with "Raport gotowy do pobrania!" message
- Async pending spinner: standard MatProgressSpinner (indeterminate)
- Report card hover: `box-shadow` transition 200ms ease

**Unit tests:**
- `ReportHubComponent: renders 3 report cards`
- `CsvDownloadComponent: requires property and date range selection`
- `CsvDownloadComponent: triggers file download on button click`
- `CsvDownloadComponent: shows progress bar during download`
- `AsyncReportComponent: submits POST and shows pending state`
- `AsyncReportComponent: polls report status every 3 seconds`
- `AsyncReportComponent: shows download link when status is COMPLETE`
- `AsyncReportComponent: shows error message when status is FAILED`
- `AsyncReportComponent: stops polling when component is destroyed`
- `ReportService: getMeterReadingsCsv calls correct URL with date params`
- `ReportService: requestAsyncReport POSTs with reportType and dates`
- `ReportService: getReportStatus calls correct status URL`

**E2E tests (Playwright):**
- `Reports: report hub shows 3 report type cards`
- `Reports: CSV download requires property and date range`
- `Reports: CSV download triggers file download with correct filename`
- `Reports: async report shows pending spinner after submission`
- `Reports: async report shows download link when complete`
- `Reports: profitability PDF download triggers file save`

**Definition of Done:**
- [ ] CSV download works end-to-end with real backend
- [ ] PDF profitability download works
- [ ] Async report polling works (3s interval, stops on COMPLETE or FAILED)
- [ ] Report-ready toast appears on completion
- [ ] Polling stops cleanly on component destroy (no memory leak)
- [ ] All 12 unit tests pass
- [ ] All 6 E2E scenarios pass

---

### Sprint F8: Settings Module

**Goal:** Deliver the settings area — profile editing (name/email), password change, language card selection (PL/EN), and notification preference toggles with the full backend persistence flow.

**Mockup:** `design/whimsy-output.md` section 3 (Language Switch Animation), section 1.1 toast (reused for settings save confirmation)

**Already exists:**
- `ProfileSettingsComponent`, `LanguageSettingsComponent` — scaffolds
- `NotificationPreferencesComponent`, `NotificationHistoryComponent` — scaffolds
- `NotificationService` — scaffolded
- `LanguageService` — complete with `setLanguage()` and Transloco integration
- `LanguageSwitcherComponent` — complete

**Files to create:**
```
src/assets/i18n/pl/settings.json
src/assets/i18n/en/settings.json
src/assets/i18n/pl/notifications.json
src/assets/i18n/en/notifications.json
src/app/features/settings/settings-shell/settings-shell.component.ts
```

**Files to complete:**
```
src/app/features/settings/profile-settings/profile-settings.component.ts
src/app/features/settings/language-settings/language-settings.component.ts
src/app/features/notifications/notification-preferences/notification-preferences.component.ts
src/app/features/notifications/notification-history/notification-history.component.ts
src/app/features/notifications/services/notification.service.ts
```

**Components:**
- `pms-settings-shell` — MatTabGroup with 4 tabs: Profil, Bezpieczeństwo, Język, Powiadomienia. Route-driven tab selection via query param `?tab=`.
- `pms-profile-settings` — ReactiveForm: firstName, lastName (display name split), email (read-only, shows current). Change password section: currentPassword, newPassword, confirmNewPassword. Save button with loading state. Success toast.
- `pms-language-settings` — Grid of language selection cards (one per SUPPORTED_LANGUAGE). Active language card has primary border and checkmark overlay. Click → `LanguageService.setLanguage(code)` → content fade animation → success toast in NEW language. Spinner on active card during load.
- `pms-notification-preferences` — GET /api/v1/notifications/preferences on load. MatSlideToggle for each preference: email na odczyt wymagany (emailOnReadingDue), email na wygasającą umowę (emailOnContractExpiry). MatSelect for days-ahead (7/14/30/60). PUT on save.
- `pms-notification-history` — MatTable of past notifications with type, message, sentAt, read status. Client-side display only.

**API endpoints:**
- `GET /api/v1/notifications/preferences`
- `PUT /api/v1/notifications/preferences`
- `GET /api/v1/notifications/history` (if backend endpoint exists; otherwise mock)
- `GET /api/v1/auth/me` (profile data — may need to be added to AuthController if not present)

**i18n keys:**
- `settings.profile.*`, `settings.security.*`, `settings.language.*`, `settings.tabs.*`
- `notifications.preferences.*`, `notifications.history.*`, `notifications.types.*`

**Animations (from whimsy-output.md §3):**
- Language switch: `langFade 200ms ease-in-out` on `#main-content`. Applied in `LanguageService.setLanguage()` by adding/removing `.lang-transitioning` class.
- Language card selection: active card border transitions 150ms ease.
- Settings save toast: `toastSlideIn` with "Zapisano ustawienia" message.
- `prefers-reduced-motion: reduce` → skip langFade.

**Unit tests:**
- `ProfileSettingsComponent: renders firstName and lastName fields`
- `ProfileSettingsComponent: validates new password length (min 8)`
- `ProfileSettingsComponent: validates confirm password matches`
- `ProfileSettingsComponent: calls update API on valid submit`
- `LanguageSettingsComponent: renders card for each supported language`
- `LanguageSettingsComponent: marks active language card`
- `LanguageSettingsComponent: calls LanguageService.setLanguage on card click`
- `LanguageSettingsComponent: shows spinner on language card during load`
- `NotificationPreferencesComponent: loads preferences on init`
- `NotificationPreferencesComponent: calls PUT on save`
- `NotificationPreferencesComponent: shows saved state after successful PUT`
- `NotificationService: getPreferences calls correct endpoint`
- `NotificationService: updatePreferences PUTs correct payload`

**E2E tests (Playwright):**
- `Settings: profile tab renders with user name fields`
- `Settings: user can update display name`
- `Settings: language tab shows PL and EN cards`
- `Settings: selecting EN language card switches UI to English`
- `Settings: language switch triggers content fade animation`
- `Settings: language preference persists after page reload`
- `Settings: notification preferences load from backend`
- `Settings: user can toggle notification preferences and save`

**Definition of Done:**
- [ ] Profile name update works
- [ ] Language card selection changes UI language with content fade
- [ ] Language preference persisted to backend (PUT /notifications/preferences)
- [ ] Language preference persisted to localStorage
- [ ] Notification toggles save and reload correctly
- [ ] Content fade animation plays (unless prefers-reduced-motion)
- [ ] All 13 unit tests pass
- [ ] All 8 E2E scenarios pass

---

### Sprint F9: Polish + Performance + Accessibility

**Goal:** Production-ready finish — bundle optimization, Core Web Vitals, WCAG 2.1 AA audit, PWA manifest, visual regression baseline with Playwright, and Docker production build.

**Mockup:** All whimsy animations validated for `prefers-reduced-motion`

**Already exists:**
- All feature modules from F1–F8
- Basic app.config.ts with `provideAnimationsAsync()`

**Files to create:**
```
Dockerfile
nginx.conf
docker-compose.yml
docker-compose.dev.yml
.dockerignore
e2e/visual-regression/dashboard.spec.ts
e2e/visual-regression/login.spec.ts
e2e/visual-regression/property-list.spec.ts
e2e/visual-regression/meter-card.spec.ts
e2e/visual-regression/profitability.spec.ts
playwright.config.ts                       (if not already present)
playwright-vr.config.ts                    (separate config for VR tests)
src/manifest.webmanifest
src/app/shared/components/not-found/not-found.component.ts    (if stub only)
src/app/features/admin/admin-audit-log/admin-audit-log.component.ts
src/app/features/admin/admin-user-list/admin-user-list.component.ts
src/app/features/admin/admin-user-detail/admin-user-detail.component.ts
src/app/features/admin/admin-property-list/admin-property-list.component.ts
src/app/features/admin/admin-system-health/admin-system-health.component.ts
src/app/features/admin/admin-dashboard/admin-dashboard.component.ts
src/assets/i18n/pl/admin.json
src/assets/i18n/en/admin.json
```

**Work items:**
1. **Bundle optimization:**
   - `provideRouter(appRoutes, withPreloading(PreloadAllModules))` — already in app.config.ts
   - Audit ngx-echarts import: import only required charts (not all) via `import { BarChart, LineChart } from 'echarts/charts'`
   - Verify all feature routes are lazy-loaded (already done in app.routes.ts)
   - `ng build --configuration production` — verify no chunk >500KB
   - Add `budget` entries to `angular.json`: error at 1MB initial, 500KB any chunk

2. **Admin module — complete stubs:**
   - `pms-admin-user-list` — MatTable: userId, email, roles, createdAt. MatPaginator. Search input.
   - `pms-admin-audit-log` — MatTable with filters: AuditAction chip group (CREATE/UPDATE/DELETE), entity type, date range. MatPaginator.
   - `pms-admin-property-list` — MatTable: propertyId, owner email, property name, meterCount, createdAt.
   - `pms-admin-system-health` — Health status cards: DB, S3, outbox queue size. Color-coded: green=UP, red=DOWN.
   - `pms-admin-dashboard` — Summary cards: total users, total properties, outbox pending.

3. **WCAG 2.1 AA audit:**
   - All form inputs have `<label>` or `aria-label`
   - Color is never the sole differentiator (icon + color on all utility types, status badges)
   - Focus indicators visible (MatFocusIndicator set to `display: block`)
   - Skip-to-main-content link at top of layout
   - `role="alert"` on lease expiry banners (already in whimsy-output.md)
   - MatDialog: `aria-labelledby` on all dialogs
   - ARIA live region for snackbar notifications

4. **PWA:**
   - `src/manifest.webmanifest`: name="LokalManager", short_name="LokalMgr", start_url="/", display="standalone", theme_color="#1565C0", background_color="#FFFFFF"
   - Add `<link rel="manifest">` to index.html
   - Service worker deferred to post-launch (no `@angular/pwa` — too aggressive caching for data-heavy app)

5. **Visual regression baseline:**
   - Playwright screenshot comparisons using `expect(page).toHaveScreenshot()` with `maxDiffPixels: 50`
   - Baseline screenshots stored in `e2e/visual-regression/screenshots/`
   - 5 key screens: login, dashboard with data, property list, meter card grid, profitability chart

**Docker Setup:**

```dockerfile
# Dockerfile
# Stage 1: Build
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build -- --configuration production

# Stage 2: Serve
FROM nginx:1.27-alpine
COPY --from=builder /app/dist/pms-frontend/browser /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

```nginx
# nginx.conf
events { worker_connections 1024; }

http {
  include       /etc/nginx/mime.types;
  default_type  application/octet-stream;
  sendfile      on;
  gzip          on;
  gzip_types    text/plain text/css application/json application/javascript text/xml application/xml application/xml+rss text/javascript;
  gzip_min_length 1000;

  server {
    listen 80;
    server_name _;
    root /usr/share/nginx/html;
    index index.html;

    # Security headers
    add_header X-Frame-Options "DENY" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' https:;" always;

    # Cache static assets aggressively (hashed filenames)
    location ~* \.(js|css|woff2?|ttf|eot|svg|png|ico|webp)$ {
      expires 1y;
      add_header Cache-Control "public, immutable";
    }

    # i18n translation files — shorter cache (may be updated)
    location /assets/i18n/ {
      expires 1h;
      add_header Cache-Control "public, must-revalidate";
    }

    # API proxy to backend
    location /api/ {
      proxy_pass http://backend:8080;
      proxy_set_header Host $host;
      proxy_set_header X-Real-IP $remote_addr;
      proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
      proxy_set_header X-Forwarded-Proto $scheme;
      proxy_connect_timeout 10s;
      proxy_read_timeout 30s;
    }

    # SPA routing — all non-asset paths serve index.html
    location / {
      try_files $uri $uri/ /index.html;
    }
  }
}
```

```yaml
# docker-compose.yml (production)
version: '3.9'
services:
  frontend:
    build:
      context: .
      dockerfile: Dockerfile
    ports:
      - "80:80"
    environment:
      - NGINX_ENVSUBST_TEMPLATE_SUFFIX=.template
    depends_on:
      - backend
    restart: unless-stopped
    networks:
      - pms-network

networks:
  pms-network:
    external: true
    name: pms-backend_pms-network
```

```yaml
# docker-compose.dev.yml
version: '3.9'
services:
  frontend-dev:
    image: node:20-alpine
    working_dir: /app
    volumes:
      - .:/app
      - /app/node_modules
    ports:
      - "4200:4200"
    command: npm start -- --host 0.0.0.0 --proxy-config proxy.conf.json
    environment:
      - NODE_ENV=development
```

**Unit tests:**
- `NotFoundComponent: renders 404 message and back-to-dashboard link`
- `AdminUserListComponent: renders paginated user table`
- `AdminUserListComponent: filters users by email`
- `AdminAuditLogComponent: renders audit log entries`
- `AdminAuditLogComponent: filters by AuditAction type`
- `AdminSystemHealthComponent: shows green status for UP services`
- `AdminSystemHealthComponent: shows red status for DOWN services`

**E2E tests (Playwright):**
- `Admin: admin user sees admin link in sidebar`
- `Admin: non-admin user does not see admin link`
- `Admin: admin can access user list`
- `Admin: admin can view audit log with filter chips`
- `Performance: LCP < 2.5s on dashboard page`
- `Performance: no CLS on property list page`
- `Accessibility: login page has no critical axe violations`
- `Accessibility: dashboard page has no critical axe violations`
- `Accessibility: form fields have visible labels`
- `Visual regression: login page matches baseline screenshot`
- `Visual regression: dashboard page matches baseline screenshot`
- `Visual regression: meter card grid matches baseline screenshot`

**Definition of Done:**
- [ ] Production build succeeds with no chunk >1MB
- [ ] `ng build --stats-json` shows no duplicate dependencies
- [ ] All axe-core WCAG 2.1 AA violations fixed
- [ ] Skip-to-main-content link present and functional
- [ ] Admin module complete and protected by adminGuard
- [ ] PWA manifest present and valid
- [ ] Docker `docker build .` succeeds
- [ ] nginx SPA routing works (refresh on nested route returns app)
- [ ] API proxy forwards `/api/` to backend correctly
- [ ] All 7 admin unit tests pass
- [ ] All 12 E2E scenarios pass including visual regression baselines
- [ ] Playwright VR screenshots committed to `e2e/visual-regression/screenshots/`

---

## Visual Regression Testing

### Setup

Configuration file: `playwright-vr.config.ts`

```typescript
import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './e2e/visual-regression',
  snapshotDir: './e2e/visual-regression/screenshots',
  expect: {
    toHaveScreenshot: {
      maxDiffPixels: 50,
      threshold: 0.1,
    },
  },
  use: {
    baseURL: 'http://localhost:4200',
    screenshot: 'only-on-failure',
    viewport: { width: 1280, height: 720 },
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'mobile', use: { ...devices['Pixel 5'] } },
  ],
});
```

### Screenshot Scenarios

| File | Route | Setup | Purpose |
|------|-------|-------|---------|
| `login.spec.ts` | `/auth/login` | No auth | Login page baseline |
| `dashboard.spec.ts` | `/dashboard` | Auth + seed data | Dashboard with 3 properties, 1 expiring contract |
| `property-list.spec.ts` | `/properties` | Auth + 3 properties | Property grid baseline |
| `meter-card.spec.ts` | `/properties/{id}/meters` | Auth + 4 utility meters | All 4 utility color identities |
| `profitability.spec.ts` | `/properties/{id}/profitability` | Auth + reading + contract data | Chart renders correctly |

### Update workflow

```bash
# Generate new baselines (first run or after intentional visual change)
npx playwright test --config playwright-vr.config.ts --update-snapshots

# Verify in CI (fails on visual difference)
npx playwright test --config playwright-vr.config.ts
```

---

## Appendix: File Creation Checklist

### Already Exists (do not recreate)

| File | Status | Notes |
|------|--------|-------|
| `src/app/app.routes.ts` | Complete | Full routing tree present |
| `src/app/app.config.ts` | Complete | All providers registered |
| `src/app/core/auth/auth.service.ts` | Complete | All 8 auth methods |
| `src/app/core/auth/token.service.ts` | Complete | JWT decode + storage |
| `src/app/core/auth/auth.guard.ts` | Complete | Functional guard |
| `src/app/core/auth/admin.guard.ts` | Complete | Functional guard |
| `src/app/core/auth/auth.models.ts` | Complete | All interfaces |
| `src/app/core/http/auth.interceptor.ts` | Complete | Bearer token injection |
| `src/app/core/http/token-refresh.interceptor.ts` | Complete | 401 refresh logic |
| `src/app/core/http/correlation-id.interceptor.ts` | Complete | X-Correlation-ID + Accept-Language |
| `src/app/core/http/error.interceptor.ts` | Complete | Error→snackbar mapping |
| `src/app/core/http/loading.interceptor.ts` | Complete | Request counter |
| `src/app/core/i18n/language.service.ts` | Complete | setLanguage, signal, APP_INITIALIZER |
| `src/app/core/i18n/error-translation.service.ts` | Complete | Error code→i18n key map |
| `src/app/core/i18n/translated-date.pipe.ts` | Complete | date-fns locale pipe |
| `src/app/core/i18n/translated-currency.pipe.ts` | Complete | PLN/currency formatting |
| `src/app/core/i18n/translated-number.pipe.ts` | Complete | Locale number pipe |
| `src/app/core/i18n/transloco-loader.ts` | Complete | HTTP loader for /assets/i18n/ |
| `src/app/core/i18n/language.models.ts` | Complete | Language interface |
| `src/app/core/services/snackbar.service.ts` | Complete | success/error snackbar |
| `src/app/core/services/loading.service.ts` | Complete | Global loading signal |
| `src/app/shared/pipes/translated-validation-errors.pipe.ts` | Complete | Form error→i18n |
| `src/app/shared/validators/password-match.validator.ts` | Complete | confirm password |
| `src/app/shared/components/language-switcher/language-switcher.component.ts` | Needs template | Logic complete, template needed |
| `src/app/shared/components/page-header/page-header.component.ts` | Complete | |
| `src/app/shared/components/empty-state/empty-state.component.ts` | Complete | |
| `src/app/shared/components/skeleton-loader/skeleton-loader.component.ts` | Complete | |
| `src/app/shared/components/confirmation-dialog/confirmation-dialog.component.ts` | Complete | |
| `src/app/shared/components/loading-spinner/loading-spinner.component.ts` | Complete | |
| `src/app/shared/components/status-badge/status-badge.component.ts` | Complete | |
| `src/app/shared/components/file-upload/file-upload.component.ts` | Complete | Pre-signed URL flow |
| `src/app/shared/components/date-range-picker/date-range-picker.component.ts` | Complete | |
| `src/app/features/properties/property-list/property-list.component.ts` | Complete | Search, grid, delete |
| `src/app/features/properties/models/property.models.ts` | Complete | |
| `src/app/features/meters/models/meter.models.ts` | Complete | |
| `src/app/features/tenants/models/tenant.models.ts` | Complete | |
| `src/app/features/contracts/models/contract.models.ts` | Complete | |
| `src/app/features/fixed-costs/models/fixed-cost.models.ts` | Complete | |
| `src/app/features/reports/models/report.models.ts` | Complete | |
| `src/app/features/admin/models/admin.models.ts` | Complete | |

### Needs Completion (template + logic exist as stubs)

| File | Sprint | Primary Work |
|------|--------|-------------|
| `layout/auth-layout/auth-layout.component.ts` | F1 | Full template + language switcher placement |
| `layout/main-layout/main-layout.component.ts` | F2 | MatSidenav + responsive layout |
| `layout/main-layout/header/header.component.ts` | F2 | User menu, notification bell, logo |
| `layout/main-layout/sidebar/sidebar.component.ts` | F2 | NavList, active state, role gate |
| `features/auth/login/login.component.ts` | F1 | Full ReactiveForm template |
| `features/auth/register/register.component.ts` | F1 | Full ReactiveForm template |
| `features/auth/forgot-password/forgot-password.component.ts` | F1 | Full template |
| `features/auth/reset-password/reset-password.component.ts` | F1 | Full template |
| `features/auth/verify-email/verify-email.component.ts` | F1 | Auto-submit on init |
| `features/dashboard/dashboard.component.ts` | F2 | 4 stat cards + ECharts |
| `features/properties/property-card/property-card.component.ts` | F3 | Full card template |
| `features/properties/property-form/property-form.component.ts` | F3 | Full ReactiveForm |
| `features/properties/property-detail/property-detail.component.ts` | F3 | Tabbed detail |
| `features/properties/services/property.service.ts` | F3 | Fill HTTP methods |
| `features/meters/meter-list/meter-list.component.ts` | F5 | Grid with utility colors |
| `features/meters/meter-card/meter-card.component.ts` | F5 | Utility icon + reading |
| `features/meters/meter-form/meter-form.component.ts` | F5 | Add meter ReactiveForm |
| `features/meters/meter-detail/meter-detail.component.ts` | F5 | Tabbed detail |
| `features/meters/reading-form/reading-form.component.ts` | F5 | Mobile reading form + success overlay |
| `features/meters/meter-replacement-form/meter-replacement-form.component.ts` | F5 | Replacement workflow |
| `features/meters/tariff-list/tariff-list.component.ts` | F5 | Tariff table |
| `features/meters/tariff-form/tariff-form.component.ts` | F5 | Tariff dialog form |
| `features/meters/services/meter.service.ts` | F5 | Fill HTTP methods |
| `features/meters/services/meter-reading.service.ts` | F5 | Fill HTTP methods |
| `features/tenants/tenant-list/tenant-list.component.ts` | F4 | MatTable + search |
| `features/tenants/tenant-form/tenant-form.component.ts` | F4 | Create/edit form |
| `features/tenants/tenant-detail/tenant-detail.component.ts` | F4 | Tabs + occupancy |
| `features/tenants/occupancy-assign/occupancy-assign.component.ts` | F4 | Assign dialog |
| `features/tenants/occupancy-remove-dialog/occupancy-remove-dialog.component.ts` | F4 | Remove dialog |
| `features/tenants/services/tenant.service.ts` | F4 | Fill HTTP methods |
| `features/contracts/contract-list/contract-list.component.ts` | F6 | Table + status filter |
| `features/contracts/contract-form/contract-form.component.ts` | F6 | Create form + doc upload |
| `features/contracts/contract-detail/contract-detail.component.ts` | F6 | Detail + documents |
| `features/contracts/contract-terminate-dialog/contract-terminate-dialog.component.ts` | F6 | Terminate dialog |
| `features/contracts/services/contract.service.ts` | F6 | Fill HTTP methods |
| `features/fixed-costs/fixed-cost-list/fixed-cost-list.component.ts` | F6 | Table + CRUD |
| `features/fixed-costs/fixed-cost-form/fixed-cost-form.component.ts` | F6 | Dialog form |
| `features/fixed-costs/services/fixed-cost.service.ts` | F6 | Fill HTTP methods |
| `features/reports/profitability-dashboard/profitability-dashboard.component.ts` | F6 | Full profitability view |
| `features/reports/report-hub/report-hub.component.ts` | F7 | Report cards |
| `features/reports/csv-download/csv-download.component.ts` | F7 | CSV download form |
| `features/reports/async-report/async-report.component.ts` | F7 | Async + polling |
| `features/reports/services/report.service.ts` | F7 | Fill HTTP methods |
| `features/settings/profile-settings/profile-settings.component.ts` | F8 | Profile + password form |
| `features/settings/language-settings/language-settings.component.ts` | F8 | Language cards |
| `features/notifications/notification-preferences/notification-preferences.component.ts` | F8 | Toggles + save |
| `features/notifications/notification-history/notification-history.component.ts` | F8 | History table |
| `features/notifications/services/notification.service.ts` | F8 | GET/PUT preferences |
| `features/admin/admin-dashboard/admin-dashboard.component.ts` | F9 | Admin summary |
| `features/admin/admin-user-list/admin-user-list.component.ts` | F9 | Paginated user table |
| `features/admin/admin-user-detail/admin-user-detail.component.ts` | F9 | User detail |
| `features/admin/admin-property-list/admin-property-list.component.ts` | F9 | All properties table |
| `features/admin/admin-audit-log/admin-audit-log.component.ts` | F9 | Filterable log |
| `features/admin/admin-system-health/admin-system-health.component.ts` | F9 | Health cards |

### Net-new files to create across all sprints

| File | Sprint |
|------|--------|
| `src/assets/i18n/pl/common.json` | F1 |
| `src/assets/i18n/en/common.json` | F1 |
| `src/assets/i18n/pl/auth.json` | F1 |
| `src/assets/i18n/en/auth.json` | F1 |
| `src/assets/i18n/pl/validation.json` | F1 |
| `src/assets/i18n/en/validation.json` | F1 |
| `src/styles/tokens.css` | F1 |
| `src/styles/typography.scss` | F1 |
| `src/styles/utilities/utility-colors.css` | F5 |
| `src/assets/i18n/pl/dashboard.json` | F2 |
| `src/assets/i18n/en/dashboard.json` | F2 |
| `features/dashboard/stat-card/stat-card.component.ts` | F2 |
| `features/dashboard/lease-alert-banner/lease-alert-banner.component.ts` | F2 |
| `layout/main-layout/sidebar/nav-item.component.ts` | F2 |
| `src/assets/i18n/pl/properties.json` | F3 |
| `src/assets/i18n/en/properties.json` | F3 |
| `src/assets/i18n/pl/tenants.json` | F4 |
| `src/assets/i18n/en/tenants.json` | F4 |
| `features/tenants/occupancy-timeline/occupancy-timeline.component.ts` | F4 |
| `src/assets/i18n/pl/meters.json` | F5 |
| `src/assets/i18n/en/meters.json` | F5 |
| `features/meters/reading-history/reading-history.component.ts` | F5 |
| `features/meters/reading-row/reading-row.component.ts` | F5 |
| `features/meters/reading-success-overlay/reading-success-overlay.component.ts` | F5 |
| `src/assets/i18n/pl/profitability.json` | F6 |
| `src/assets/i18n/en/profitability.json` | F6 |
| `src/assets/i18n/pl/contracts.json` | F6 |
| `src/assets/i18n/en/contracts.json` | F6 |
| `src/assets/i18n/pl/fixed-costs.json` | F6 |
| `src/assets/i18n/en/fixed-costs.json` | F6 |
| `features/profitability/profitability-chart/profitability-chart.component.ts` | F6 |
| `features/profitability/consumption-breakdown/consumption-breakdown.component.ts` | F6 |
| `features/profitability/stale-banner/stale-banner.component.ts` | F6 |
| `src/assets/i18n/pl/reports.json` | F7 |
| `src/assets/i18n/en/reports.json` | F7 |
| `features/reports/download-history/download-history.component.ts` | F7 |
| `features/reports/report-card/report-card.component.ts` | F7 |
| `src/assets/i18n/pl/settings.json` | F8 |
| `src/assets/i18n/en/settings.json` | F8 |
| `src/assets/i18n/pl/notifications.json` | F8 |
| `src/assets/i18n/en/notifications.json` | F8 |
| `features/settings/settings-shell/settings-shell.component.ts` | F8 |
| `src/assets/i18n/pl/admin.json` | F9 |
| `src/assets/i18n/en/admin.json` | F9 |
| `Dockerfile` | F9 |
| `nginx.conf` | F9 |
| `docker-compose.yml` | F9 |
| `docker-compose.dev.yml` | F9 |
| `.dockerignore` | F9 |
| `src/manifest.webmanifest` | F9 |
| `playwright-vr.config.ts` | F9 |
| `e2e/visual-regression/dashboard.spec.ts` | F9 |
| `e2e/visual-regression/login.spec.ts` | F9 |
| `e2e/visual-regression/property-list.spec.ts` | F9 |
| `e2e/visual-regression/meter-card.spec.ts` | F9 |
| `e2e/visual-regression/profitability.spec.ts` | F9 |

---

## Sprint Summary Table

| Sprint | Name | Key Deliverable | New Components | New Tests | Week |
|--------|------|-----------------|----------------|-----------|------|
| F1 | Foundation + Auth | Working auth flow PL/EN | 8 | 24 (15u + 9e) | 1–2 |
| F2 | App Shell + Dashboard | Sidebar, header, 4 stat cards, ECharts | 5 | 19 (12u + 7e) | 3–4 |
| F3 | Properties | Full property CRUD + detail tabs | 4 | 23 (15u + 8e) | 5–6 |
| F4 | Tenants | Tenant CRUD + occupancy timeline | 6 | 21 (14u + 7e) | 7–8 |
| F5 | Meters | Meter lifecycle + reading success animation | 10 | 26 (17u + 9e) | 9–10 |
| F6 | Profitability (MVP) | ECharts profitability + contracts + fixed costs | 10 | 24 (15u + 9e) | 11–12 |
| F7 | Reports | CSV + PDF + async polling | 4 | 18 (12u + 6e) | 13–14 |
| F8 | Settings | Profile + language cards + notifications | 5 | 21 (13u + 8e) | 15–16 |
| F9 | Polish + Perf + A11y | Docker, PWA, VR tests, admin module | 6 | 19 (7u + 12e) | 17–18 |
| **Total** | | | **58** | **195** | |

**Total unit tests: ~110 | Total E2E scenarios: ~85**
