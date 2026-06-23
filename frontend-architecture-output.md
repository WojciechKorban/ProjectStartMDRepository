# PMS Frontend Architecture — Complete Specification

**Version:** 1.0
**Date:** 2026-03-18
**Status:** Authoritative
**Based on:** Phase 1–11 outputs + live backend codebase inspection

---

## Table of Contents

1. [Part 1 — Frontend Problem Analysis](#part-1)
2. [Part 2 — i18n Architecture](#part-2)
3. [Part 3 — Frontend Architecture Design](#part-3)
4. [Part 4 — Complete Translation Files](#part-4)
5. [Part 5 — Sprint Plan F1–F8](#part-5)
6. [Part 6 — Technical Diagrams](#part-6)
7. [Part 7 — Docker + Backend Integration](#part-7)
8. [Part 8 — Testing Strategy for i18n](#part-8)

---

## Part 1 — Frontend Problem Analysis {#part-1}

### 1.1 User Journeys

#### Journey 1: New User Registration
1. Land on `/auth/login` — page renders in Polish (default).
2. Click language switcher → select English → page re-renders immediately in English.
3. Click "No account? Register" → navigate to `/auth/register`.
4. Fill form: firstName, lastName, email, password, confirmPassword. Submit.
5. Backend returns 201. Navigate to `/auth/register/success` — shows "Check your inbox" message.
6. User clicks link in email → browser opens `/auth/verify-email?token=<token>`.
7. Frontend POSTs token to `POST /api/v1/auth/verify-email`. On success → navigate to `/auth/login` with success snackbar.
8. Login → `POST /api/v1/auth/login` → receive accessToken + refreshToken.
9. APP_INITIALIZER fetches `GET /api/v1/notifications/preferences` for language (no dedicated preferences endpoint exists — language stored in notification_preferences; see Part 7 for migration).
10. LanguageService applies language from preferences or falls back to localStorage.
11. Navigate to `/dashboard`.

#### Journey 2: Property Owner — Core Flow
1. Login → dashboard shows empty state with "Add your first property" call-to-action.
2. Navigate to `/properties/new` → fill PropertyForm → POST `/api/v1/properties` → 201 → redirect to `/properties/:id`.
3. On property detail, click "Add meter" tab → navigate to `/properties/:id/meters/new`.
4. Fill MeterForm (utilityType, serialNumber, installDate, initialReadingValue) → POST `/api/v1/properties/:id/meters` → 201.
5. From meter detail, click "Record reading" → MeterReadingForm → POST `/api/v1/properties/:id/meters/:meterId/readings`.
6. Navigate to `/properties/:id/profitability` → select date range → GET `/api/v1/properties/:id/reports/profitability/pdf` or use comparison endpoint.

#### Journey 3: Daily Use
1. Login → dashboard shows summary cards: total properties, readings due this month, profitability trend.
2. Select property → meter list → click "Record reading" on active meter.
3. Enter value, optionally upload photo (pre-signed URL flow), submit.
4. Navigate to profitability → view updated chart.

#### Journey 4: Admin
1. Login with ADMIN credentials → dashboard shows system-wide summary.
2. Navigate to `/admin/users` → paginated user list.
3. Navigate to `/admin/audit-log` → filterable audit log with AuditAction filter chips.
4. Navigate to `/admin/properties` → all properties across all users.

#### Journey 5: Language Change
1. User clicks language switcher in header (authenticated) or on login page (public).
2. LanguageService.setLanguage('en') called.
3. TranslocoService.setActiveLang('en') fires.
4. Translation file loaded from cache or HTTP.
5. currentLanguage signal updated → all components using `transloco` pipe re-render.
6. localStorage updated with 'pms_language' = 'en'.
7. PUT `/api/v1/notifications/preferences` called in background to persist server-side (language field added via V025 migration).
8. `document.documentElement.lang` set to 'en'.
9. date-fns locale updated globally.
10. Success snackbar appears in the NEW language: "Language changed to English".

---

### 1.2 Page and View Inventory

| # | Route | Purpose | Key API Calls | Auth | Priority | ~i18n Keys |
|---|-------|---------|---------------|------|----------|------------|
| 1 | `/auth/login` | User login | POST /auth/login | Public | MVP | 18 |
| 2 | `/auth/register` | New account | POST /auth/register | Public | MVP | 24 |
| 3 | `/auth/register/success` | Post-registration confirmation | — | Public | MVP | 6 |
| 4 | `/auth/verify-email` | Email token verification | POST /auth/verify-email | Public | MVP | 8 |
| 5 | `/auth/forgot-password` | Request reset email | POST /auth/forgot-password | Public | MVP | 12 |
| 6 | `/auth/reset-password` | Set new password with token | POST /auth/reset-password | Public | MVP | 14 |
| 7 | `/dashboard` | Summary overview | GET /properties, GET /notifications/preferences | USER | MVP | 20 |
| 8 | `/properties` | Property list with search | GET /properties | USER | MVP | 16 |
| 9 | `/properties/new` | Create property form | POST /properties | USER | MVP | 22 |
| 10 | `/properties/:id` | Property detail (tabbed) | GET /properties/:id | USER | MVP | 18 |
| 11 | `/properties/:id/edit` | Edit property | PUT /properties/:id | USER | MVP | 14 |
| 12 | `/properties/:id/meters` | Meter list for property | GET /properties/:id/meters | USER | MVP | 16 |
| 13 | `/properties/:id/meters/new` | Add meter form | POST /properties/:id/meters | USER | MVP | 24 |
| 14 | `/properties/:id/meters/:meterId` | Meter detail + reading history | GET /meters/:id/readings | USER | MVP | 22 |
| 15 | `/properties/:id/meters/:meterId/readings/new` | Record reading + photo upload | POST /readings, POST /photos | USER | MVP | 18 |
| 16 | `/properties/:id/meters/:meterId/replace` | Meter replacement form | POST /meters/:id/replace | USER | MVP | 20 |
| 17 | `/properties/:id/tariffs` | Tariff list + add tariff | GET/POST /properties/:id/tariffs | USER | MVP | 18 |
| 18 | `/properties/:id/fixed-costs` | Fixed cost list + add/edit | GET/POST /properties/:id/fixed-costs | USER | MVP | 20 |
| 19 | `/properties/:id/tenants` | Tenant assignment for property | GET /properties/:id/tenants | USER | MVP | 16 |
| 20 | `/properties/:id/contracts` | Contract list for property | GET /properties/:id/contracts | USER | MVP | 14 |
| 21 | `/properties/:id/contracts/new` | Create contract + doc upload | POST /contracts, POST /files | USER | MVP | 26 |
| 22 | `/properties/:id/contracts/:contractId` | Contract detail + terminate | POST /contracts/:id/terminate | USER | MVP | 18 |
| 23 | `/properties/:id/profitability` | Profitability dashboard | GET /reports/profitability, GET /reports/comparison | USER | MVP | 30 |
| 24 | `/properties/:id/equipment` | Equipment list | GET /properties/:id/equipment | USER | Post-MVP | 16 |
| 25 | `/tenants` | Global tenant list | GET /tenants | USER | MVP | 14 |
| 26 | `/tenants/new` | Create tenant | POST /tenants | USER | MVP | 16 |
| 27 | `/tenants/:id` | Tenant detail + occupancy history | GET /tenants/:id | USER | MVP | 18 |
| 28 | `/reports` | Reports hub | — | USER | MVP | 12 |
| 29 | `/reports/meter-readings` | CSV download form | GET /reports/meter-readings/csv | USER | MVP | 14 |
| 30 | `/reports/profitability` | PDF + async report | POST /reports/async | USER | MVP | 16 |
| 31 | `/notifications/preferences` | Notification settings | GET/PUT /notifications/preferences | USER | MVP | 20 |
| 32 | `/notifications/history` | Notification history | GET /notifications/history | USER | MVP | 14 |
| 33 | `/settings/profile` | Edit profile name/email | GET /auth/me | USER | MVP | 16 |
| 34 | `/settings/language` | Language selection | PUT /notifications/preferences (language) | USER | MVP | 10 |
| 35 | `/admin/users` | All users paginated | GET /admin/users | ADMIN | MVP | 18 |
| 36 | `/admin/users/:id` | User detail | GET /admin/users/:id | ADMIN | MVP | 14 |
| 37 | `/admin/properties` | All properties | GET /admin/properties | ADMIN | MVP | 14 |
| 38 | `/admin/audit-log` | Audit log with filters | GET /admin/audit-log | ADMIN | MVP | 20 |
| 39 | `/admin/system` | System health + outbox | GET /admin/system/health-detailed | ADMIN | MVP | 16 |
| 40 | `/**` (wildcard) | 404 Not Found page | — | Public | MVP | 6 |

**Total pages/views: 40**

---

### 1.3 Component Hierarchy

#### Shell Components
```
AppComponent
├── AuthLayoutComponent          (wraps /auth/* routes)
│   ├── LanguageSwitcherComponent
│   └── <router-outlet>
└── MainLayoutComponent          (wraps all authenticated routes)
    ├── HeaderComponent
    │   ├── LanguageSwitcherComponent
    │   ├── UserMenuComponent
    │   └── NotificationBellComponent
    ├── SidebarComponent
    │   └── NavItemComponent (repeated)
    └── <router-outlet>
```

#### Shared Components
```
shared/components/
├── LanguageSwitcherComponent    (standalone; used in header + auth layout)
├── LoadingSpinnerComponent      (standalone; overlay + inline variants)
├── SkeletonLoaderComponent      (standalone; configurable rows/shape)
├── ConfirmationDialogComponent  (standalone; MatDialog wrapper)
├── PageHeaderComponent          (standalone; title + breadcrumb + actions slot)
├── DataTableComponent           (standalone; generic paginated table)
├── EmptyStateComponent          (standalone; icon + message + CTA)
├── ErrorStateComponent          (standalone; retry button)
├── CurrencyDisplayComponent     (standalone; uses TranslatedCurrencyPipe)
├── DateRangePickerComponent     (standalone; from/to with validation)
├── FileUploadComponent          (standalone; drag-drop + progress; pre-signed URL flow)
└── StatusBadgeComponent         (standalone; color-coded status chip)
```

#### Feature Components (Smart / Dumb split)
Smart components own service injection and state. Dumb components receive `@Input()` only.

```
features/auth/
├── LoginComponent               (smart — injects AuthService)
├── RegisterComponent            (smart)
├── ForgotPasswordComponent      (smart)
├── ResetPasswordComponent       (smart)
└── VerifyEmailComponent         (smart)

features/dashboard/
└── DashboardComponent           (smart — injects PropertyService, summary aggregation)

features/properties/
├── PropertyListComponent        (smart)
├── PropertyCardComponent        (dumb — @Input() property)
├── PropertyFormComponent        (smart — create + edit)
├── PropertyDetailComponent      (smart — tabbed shell)
└── PropertyDeleteDialogComponent (smart)

features/meters/
├── MeterListComponent           (smart)
├── MeterCardComponent           (dumb)
├── MeterFormComponent           (smart — add new meter)
├── MeterDetailComponent         (smart — tabbed: readings + replacements)
├── ReadingFormComponent         (smart — photo upload integrated)
├── ReadingHistoryComponent      (smart — paginated)
├── ReadingRowComponent          (dumb)
└── MeterReplacementFormComponent (smart)

features/tariffs/
├── TariffListComponent          (smart)
└── TariffFormComponent          (smart)

features/fixed-costs/
├── FixedCostListComponent       (smart)
└── FixedCostFormComponent       (smart)

features/tenants/
├── TenantListComponent          (smart)
├── TenantFormComponent          (smart)
└── TenantDetailComponent        (smart — occupancy history)

features/contracts/
├── ContractListComponent        (smart)
├── ContractFormComponent        (smart — with document upload)
├── ContractDetailComponent      (smart)
└── ContractTerminateDialogComponent (smart)

features/profitability/
├── ProfitabilityDashboardComponent (smart — date range + chart + table)
├── ProfitabilityChartComponent  (dumb — @Input() data; ECharts)
├── ConsumptionBreakdownComponent (dumb — @Input() segments)
├── StaleBannerComponent         (dumb — @Input() isStale, lastCalculated)
└── DataQualityWarningsComponent (dumb — @Input() warnings[])

features/reports/
├── ReportHubComponent           (smart)
├── CsvDownloadFormComponent     (smart)
└── AsyncReportStatusComponent   (smart — polling)

features/notifications/
├── NotificationPreferencesComponent (smart)
└── NotificationHistoryComponent (smart)

features/settings/
├── ProfileSettingsComponent     (smart)
└── LanguageSettingsComponent    (smart)

features/admin/
├── AdminUserListComponent       (smart)
├── AdminUserDetailComponent     (smart)
├── AdminPropertyListComponent   (smart)
├── AdminAuditLogComponent       (smart — filterable)
└── AdminSystemHealthComponent   (smart)
```

---

### 1.4 State Management

**Decision: Angular Signals for local/feature state. NgRx SignalStore for cross-component shared state.**

Justification:
- Angular 18 Signals are the idiomatic reactive primitive. No boilerplate.
- NgRx SignalStore provides structured feature stores with effects for async — used only where multiple unrelated components share state.
- No NgRx classic (actions/reducers/effects) — overkill for this application size.

#### Global State (NgRx SignalStore)

```typescript
// AuthStore — persisted across navigation
interface AuthState {
  user: UserSummary | null;
  accessToken: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
}

// LanguageStore — part of LanguageService (Signals only, no NgRx needed)
// currentLanguage signal<Language>
// isLoadingLanguage signal<boolean>
```

#### Feature State (NgRx SignalStore per feature)

```typescript
// PropertyStore
interface PropertyState {
  properties: PropertyResponse[];
  selectedProperty: PropertyResponse | null;
  isLoading: boolean;
  error: string | null;
  pagination: PaginationState;
}

// MeterStore (per selected property)
interface MeterState {
  meters: MeterResponse[];
  selectedMeter: MeterResponse | null;
  readings: MeterReadingResponse[];
  isLoading: boolean;
}
```

#### Local State (Component Signals)
- Form dirty/pristine state
- Pagination controls (page, size)
- Filter panel open/closed
- Dialog visibility
- Upload progress percentage

#### Language State
- Owned by `LanguageService` as Angular Signals
- `currentLanguage = signal<Language>(DEFAULT_LANGUAGE)`
- `isLoadingLanguage = signal<boolean>(false)`
- Propagated to all components via `TranslocoService` reactive observables
- No NgRx needed — Transloco's own reactive system handles template re-rendering

---

### 1.5 API Integration Analysis

All backend endpoints mapped to Angular services:

| Angular Service | Backend Endpoints Covered |
|----------------|--------------------------|
| `AuthService` | POST /auth/login, /register, /refresh, /logout, /logout-all, /forgot-password, /reset-password, GET /auth/me |
| `EmailVerificationService` | POST /auth/verify-email |
| `PropertyService` | GET/POST/PUT/DELETE /properties, GET /properties/:id |
| `EquipmentService` | GET/POST/PUT/DELETE /properties/:id/equipment |
| `MeterService` | GET/POST /properties/:id/meters, GET /properties/:id/meters/:id, POST /meters/:id/replace, GET /meters/replacements |
| `MeterReadingService` | GET/POST /meters/:id/readings, GET /upload-url, POST /confirm |
| `TariffService` | GET/POST /properties/:id/tariffs |
| `FixedCostService` | GET/POST/PUT/DELETE /properties/:id/fixed-costs |
| `TenantService` | GET/POST/PUT/DELETE /tenants, POST /properties/:id/tenants/:id/assign, POST /remove |
| `ContractService` | GET/POST /properties/:id/contracts, GET /contracts/:id, POST /terminate, GET /documents/upload-url, POST /confirm, GET /download-url |
| `ProfitabilityService` | GET /reports/profitability/pdf, GET /reports/profitability/comparison |
| `ReportService` | GET /reports/meter-readings/csv, POST /reports/async, GET /reports/:requestId |
| `NotificationPreferencesService` | GET/PUT /notifications/preferences |
| `NotificationHistoryService` | GET /notifications/history |
| `AdminService` | GET /admin/users, /admin/users/:id, /admin/users/:id/audit-log, /admin/properties, /admin/audit-log, POST /admin/events/:id/replay, POST /admin/rate-limits/:key/reset |
| `LanguageService` | PUT /notifications/preferences (language field only) |
| `FileUploadService` | Direct S3 PUT via pre-signed URL (no backend call) |

**Loading state strategy:** Every service method that calls an HTTP endpoint updates a feature store's `isLoading` signal. The `LoadingInterceptor` maintains a global request counter for the top-level progress bar. Individual skeleton loaders use feature-level signals.

**Error handling strategy:** The `ErrorInterceptor` intercepts all HTTP errors. It uses `ErrorTranslationService` to map backend error codes to translation keys, then dispatches to `SnackbarService` for user-facing display. The raw HTTP error is also forwarded to the feature store's `error` signal for inline display where appropriate.

---

## Part 2 — i18n Architecture {#part-2}

### 2.1 Technology Decision: @jsverse/transloco

**Chosen: @jsverse/transloco v7+**

Comparison:

| Criterion | @ngx-translate/core | Angular built-in i18n | @jsverse/transloco |
|-----------|--------------------|-----------------------|-------------------|
| Runtime language switch | Yes | No (compile-time) | Yes |
| Lazy loading per scope | Partial | No | Yes (first-class) |
| Angular Signals integration | No | N/A | Yes (v7+) |
| Typed translation keys | No | No | Yes (via plugin) |
| Active development | Maintenance mode | Google-maintained | Active, community-driven |
| SSR support | Partial | Full | Full |
| Pluralization | Via plugin | Full ICU | Built-in ICU |

Angular built-in i18n is eliminated immediately: it requires separate builds per language, making runtime switching impossible. Between @ngx-translate and Transloco, Transloco wins on Signals integration, lazy loading scopes per feature module, active development velocity, and built-in pluralization without a separate library.

**Justification for USER-PREFERENCE-based language (not browser detection):**
Transloco loads translations lazily per language code. `LanguageService.initLanguage()` runs as an `APP_INITIALIZER` and resolves the correct language code before any component renders. The resolved code is passed to `TranslocoService.setActiveLang()`. From that point, all `transloco` pipes and `translate()` calls use the user's stored preference automatically.

### 2.2 Translation File Structure

```
src/assets/i18n/
├── en/
│   ├── common.json
│   ├── auth.json
│   ├── properties.json
│   ├── meters.json
│   ├── tenants.json
│   ├── contracts.json
│   ├── profitability.json
│   ├── notifications.json
│   ├── admin.json
│   └── validation.json
└── pl/
    ├── common.json
    ├── auth.json
    ├── properties.json
    ├── meters.json
    ├── tenants.json
    ├── contracts.json
    ├── profitability.json
    ├── notifications.json
    ├── admin.json
    └── validation.json
```

**Key naming convention:** Dot-separated, hierarchical.
- First segment: feature scope (`auth`, `property`, `meter`, `common`)
- Second segment: sub-concept (`form`, `list`, `errors`, `status`)
- Third segment: element (`label`, `placeholder`, `button`, `title`, `message`)

Example: `meter.reading.form.value.label`

**Rules enforced in code review:**
1. No string literal in any component template or TypeScript file — zero exceptions.
2. Interpolation params use double-braces: `{{ 'common.errors.rateLimitExceeded' | transloco: { retryAfter: seconds } }}`
3. Pluralization uses Transloco ICU syntax: `{ count, plural, =1 {1 meter} other {{{ count }} meters} }`
4. All keys defined in EN file must exist in PL file — enforced by a lint script in CI.

### 2.3 Language Service Design

```typescript
// src/app/core/i18n/language.service.ts

export interface Language {
  code: string;
  name: string;          // Native name: "Polski", "English"
  flag: string;          // Emoji flag
  dateFormat: string;    // date-fns format string
  currencyFormat: CurrencyFormat;
  dateFnsLocale: Locale; // date-fns Locale object
}

export interface CurrencyFormat {
  symbol: string;
  position: 'before' | 'after';
  decimal: string;
  thousand: string;
}

export const SUPPORTED_LANGUAGES: Language[] = [
  {
    code: 'pl',
    name: 'Polski',
    flag: '🇵🇱',
    dateFormat: 'dd.MM.yyyy',
    dateFnsLocale: pl,       // from date-fns/locale/pl
    currencyFormat: { symbol: 'zł', position: 'after', decimal: ',', thousand: '\u00A0' }
  },
  {
    code: 'en',
    name: 'English',
    flag: '🇬🇧',
    dateFormat: 'MM/dd/yyyy',
    dateFnsLocale: enUS,     // from date-fns/locale/en-US
    currencyFormat: { symbol: '$', position: 'before', decimal: '.', thousand: ',' }
  }
];

export const DEFAULT_LANGUAGE = 'pl';
export const FALLBACK_LANGUAGE = 'en';
export const LANGUAGE_STORAGE_KEY = 'pms_language';

@Injectable({ providedIn: 'root' })
export class LanguageService {
  private readonly translocoService = inject(TranslocoService);
  private readonly http = inject(HttpClient);
  private readonly authService = inject(AuthService);

  readonly currentLanguage = signal<Language>(
    this.resolveLanguage(DEFAULT_LANGUAGE)
  );
  readonly isLoading = signal<boolean>(false);

  initLanguage(): Observable<void> {
    // Called by APP_INITIALIZER — runs before first render
    let langCode: string;

    if (this.authService.isAuthenticated()) {
      return this.http.get<NotificationPreferences>('/api/v1/notifications/preferences').pipe(
        map(prefs => prefs.language ?? DEFAULT_LANGUAGE),
        catchError(() => of(this.getStoredLanguage())),
        switchMap(code => this.setLanguage(code))
      );
    }

    langCode = this.getStoredLanguage();
    return this.setLanguage(langCode);
  }

  setLanguage(code: string): Observable<void> {
    const lang = this.resolveLanguage(code);
    this.isLoading.set(true);

    return this.translocoService.load(lang.code).pipe(
      tap(() => {
        this.translocoService.setActiveLang(lang.code);
        this.currentLanguage.set(lang);
        localStorage.setItem(LANGUAGE_STORAGE_KEY, lang.code);
        document.documentElement.lang = lang.code;
        this.isLoading.set(false);

        if (this.authService.isAuthenticated()) {
          // Fire-and-forget — do not block UI on backend save
          this.persistLanguagePreference(lang.code).subscribe();
        }
      }),
      catchError(err => {
        this.isLoading.set(false);
        return throwError(() => err);
      }),
      map(() => void 0)
    );
  }

  getDateFormat(): string {
    return this.currentLanguage().dateFormat;
  }

  getDateFnsLocale(): Locale {
    return this.currentLanguage().dateFnsLocale;
  }

  formatCurrency(amount: number, currencyCode: string): string {
    const fmt = this.currentLanguage().currencyFormat;
    const [intPart, decPart] = amount.toFixed(2).split('.');
    const formattedInt = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, fmt.thousand);
    const number = `${formattedInt}${fmt.decimal}${decPart}`;
    return fmt.position === 'before'
      ? `${fmt.symbol}${number}`
      : `${number}\u00A0${fmt.symbol}`;
  }

  private resolveLanguage(code: string): Language {
    return SUPPORTED_LANGUAGES.find(l => l.code === code)
      ?? SUPPORTED_LANGUAGES.find(l => l.code === FALLBACK_LANGUAGE)!;
  }

  private getStoredLanguage(): string {
    return localStorage.getItem(LANGUAGE_STORAGE_KEY) ?? DEFAULT_LANGUAGE;
  }

  private persistLanguagePreference(code: string): Observable<void> {
    return this.http.put<void>('/api/v1/notifications/preferences/language', { language: code });
  }
}
```

### 2.4 APP_INITIALIZER Integration

```typescript
// src/app/app.config.ts
export const appConfig: ApplicationConfig = {
  providers: [
    provideHttpClient(withInterceptors([
      authInterceptor,
      tokenRefreshInterceptor,
      correlationIdInterceptor,
      errorInterceptor,
      loadingInterceptor,
    ])),
    provideRouter(appRoutes, withPreloading(PreloadAllModules)),
    provideAnimationsAsync(),
    provideTransloco({
      config: {
        availableLangs: ['pl', 'en'],
        defaultLang: 'pl',
        fallbackLang: 'en',
        reRenderOnLangChange: true,
        prodMode: !isDevMode(),
        missingHandler: {
          useFallbackTranslation: true,
          logMissingKey: isDevMode(),
        },
      },
      loader: TranslocoHttpLoader,
    }),
    provideAppInitializer(() => {
      const languageService = inject(LanguageService);
      return () => languageService.initLanguage();
    }),
    provideAppInitializer(() => {
      const authService = inject(AuthService);
      return () => authService.restoreSession();
    }),
  ],
};
```

The two `APP_INITIALIZER` functions run in sequence. `restoreSession` runs first (registered second but Angular runs initializers in registration order for parallel execution — both are actually parallel here; auth state must be available before language init reads preferences, so auth is registered first).

### 2.5 Language Switcher Component

```typescript
// src/app/shared/components/language-switcher/language-switcher.component.ts
@Component({
  selector: 'pms-language-switcher',
  standalone: true,
  imports: [MatMenuModule, MatButtonModule, NgFor, TranslocoModule],
  template: `
    <button mat-button [matMenuTriggerFor]="langMenu"
            [attr.aria-label]="'common.languageSwitcher.ariaLabel' | transloco"
            [disabled]="languageService.isLoading()">
      <span>{{ languageService.currentLanguage().flag }}</span>
      <span class="lang-name">{{ languageService.currentLanguage().name }}</span>
      <mat-icon>arrow_drop_down</mat-icon>
    </button>

    <mat-menu #langMenu>
      @for (lang of supportedLanguages; track lang.code) {
        <button mat-menu-item (click)="selectLanguage(lang.code)"
                [class.active]="lang.code === languageService.currentLanguage().code">
          <span>{{ lang.flag }}</span>
          <span>{{ lang.name }}</span>
        </button>
      }
    </mat-menu>
  `
})
export class LanguageSwitcherComponent {
  protected readonly languageService = inject(LanguageService);
  protected readonly supportedLanguages = SUPPORTED_LANGUAGES;

  selectLanguage(code: string): void {
    this.languageService.setLanguage(code).subscribe();
  }
}
```

### 2.6 Backend Language Preference Integration

The backend `NotificationPreferences` entity does not currently have a `language` column. Part 7 documents the required V025 migration.

`NotificationPreferencesService` is the Angular service responsible for language persistence. It is separate from `LanguageService` to maintain separation of concerns.

```typescript
// src/app/core/services/notification-preferences.service.ts
@Injectable({ providedIn: 'root' })
export class NotificationPreferencesService {
  private readonly http = inject(HttpClient);

  getPreferences(): Observable<NotificationPreferencesResponse> {
    return this.http.get<NotificationPreferencesResponse>('/api/v1/notifications/preferences');
  }

  updatePreferences(request: UpdateNotificationPreferencesRequest): Observable<NotificationPreferencesResponse> {
    return this.http.put<NotificationPreferencesResponse>('/api/v1/notifications/preferences', request);
  }

  updateLanguage(language: string): Observable<void> {
    return this.getPreferences().pipe(
      switchMap(prefs => this.updatePreferences({ ...prefs, language })),
      map(() => void 0)
    );
  }
}
```

### 2.7 i18n Pipes

#### TranslatedDatePipe

```typescript
// src/app/core/i18n/translated-date.pipe.ts
@Pipe({ name: 'translatedDate', standalone: true, pure: false })
export class TranslatedDatePipe implements PipeTransform {
  private readonly languageService = inject(LanguageService);

  transform(value: string | Date | null | undefined, formatOverride?: string): string {
    if (!value) return '';
    const date = typeof value === 'string' ? parseISO(value) : value;
    const fmt = formatOverride ?? this.languageService.getDateFormat();
    return format(date, fmt, { locale: this.languageService.getDateFnsLocale() });
  }
}
```

#### TranslatedCurrencyPipe

```typescript
@Pipe({ name: 'translatedCurrency', standalone: true, pure: false })
export class TranslatedCurrencyPipe implements PipeTransform {
  private readonly languageService = inject(LanguageService);

  transform(value: number | null | undefined, _currencyCode?: string): string {
    if (value === null || value === undefined) return '';
    return this.languageService.formatCurrency(value, _currencyCode ?? 'PLN');
  }
}
```

#### TranslatedNumberPipe

```typescript
@Pipe({ name: 'translatedNumber', standalone: true, pure: false })
export class TranslatedNumberPipe implements PipeTransform {
  private readonly languageService = inject(LanguageService);

  transform(value: number | null | undefined, decimalPlaces: number = 2): string {
    if (value === null || value === undefined) return '';
    const fmt = this.languageService.currentLanguage().currencyFormat;
    const [intPart, decPart] = value.toFixed(decimalPlaces).split('.');
    const formattedInt = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, fmt.thousand);
    return decimalPlaces > 0 ? `${formattedInt}${fmt.decimal}${decPart}` : formattedInt;
  }
}
```

### 2.8 Translated Validation Errors Pipe

```typescript
@Pipe({ name: 'translatedValidationErrors', standalone: true, pure: false })
export class TranslatedValidationErrorsPipe implements PipeTransform {
  private readonly translocoService = inject(TranslocoService);

  transform(errors: ValidationErrors | null): string {
    if (!errors) return '';
    const firstKey = Object.keys(errors)[0];
    const errorValue = errors[firstKey];

    const paramMap: Record<string, Record<string, unknown>> = {
      minlength: { requiredLength: errorValue?.requiredLength },
      maxlength: { requiredLength: errorValue?.requiredLength },
      min: { min: errorValue?.min },
      max: { max: errorValue?.max },
      readingValue: { previousValue: errorValue?.previousValue },
      maxPeriodDays: { maxDays: errorValue?.maxDays },
    };

    return this.translocoService.translate(
      `validation.${firstKey}`,
      paramMap[firstKey] ?? {}
    );
  }
}
```

### 2.9 Error Translation Service

```typescript
@Injectable({ providedIn: 'root' })
export class ErrorTranslationService {
  private readonly translocoService = inject(TranslocoService);

  private readonly errorCodeMap: Record<string, string> = {
    // Auth errors
    'UNAUTHORIZED': 'auth.errors.invalidCredentials',
    'INVALID_TOKEN': 'auth.errors.invalidToken',
    'TOKEN_NOT_FOUND': 'auth.errors.tokenNotFound',
    'TOKEN_ALREADY_REVOKED': 'auth.errors.tokenAlreadyRevoked',
    // Resource errors
    'NOT_FOUND': 'common.errors.notFound',
    'CONFLICT': 'common.errors.conflict',
    'FORBIDDEN': 'common.errors.forbidden',
    'VALIDATION_ERROR': 'common.errors.validationError',
    // Domain errors
    'READING_VALUE_DECREASE': 'meters.errors.readingTooLow',
    'METER_NOT_ACTIVE': 'meters.errors.meterNotActive',
    'METER_REPLACEMENT_ERROR': 'meters.errors.replacementFailed',
    'DUPLICATE_READING': 'meters.errors.duplicateReading',
    'DUPLICATE_METER': 'meters.errors.activeAlreadyExists',
    'TENANT_ALREADY_ASSIGNED': 'tenants.errors.alreadyAssigned',
    'OCCUPANCY_OVERLAP': 'tenants.errors.occupancyOverlap',
    'CONTRACT_NOT_ACTIVE': 'contracts.errors.notActive',
    'CONTRACT_DOCUMENT_ERROR': 'contracts.errors.documentError',
    'INTERNAL_SERVER_ERROR': 'common.errors.serverError',
    // Rate limiting
    'RATE_LIMIT_EXCEEDED': 'common.errors.rateLimitExceeded',
  };

  translate(errorCode: string, params?: Record<string, unknown>): string {
    const key = this.errorCodeMap[errorCode] ?? 'common.errors.unknownError';
    return this.translocoService.translate(key, params ?? {});
  }
}
```

### 2.10 Accept-Language Header in Interceptor

```typescript
// In correlationIdInterceptor — adds Accept-Language to every request
export const correlationIdInterceptor: HttpInterceptorFn = (req, next) => {
  const languageService = inject(LanguageService);
  const correlationId = crypto.randomUUID();

  const modified = req.clone({
    setHeaders: {
      'X-Correlation-ID': correlationId,
      'Accept-Language': languageService.currentLanguage().code,
    }
  });

  if (isDevMode()) {
    console.debug(`[${correlationId}] ${req.method} ${req.url}`);
  }

  return next(modified);
};
```

---

## Part 3 — Frontend Architecture Design {#part-3}

### 3.1 Technology Decisions

| Layer | Technology | Version | Justification |
|-------|-----------|---------|---------------|
| Framework | Angular | 18+ | LTS, standalone components, Signals built-in |
| Language | TypeScript | 5.4+ | Strict mode required |
| State | Angular Signals + NgRx SignalStore | 18 / 17+ | Signals for local, SignalStore for shared feature state |
| i18n | @jsverse/transloco | 7+ | Runtime switching, lazy loading, Signals integration |
| HTTP | Angular HttpClient | 18 | Functional interceptors, typed responses |
| Forms | Angular Reactive Forms | 18 | Typed FormGroup<T>, FormBuilder inject() |
| UI Library | Angular Material | 18 (M3) | Official, accessible, i18n-ready MAT_DATE_LOCALE |
| CSS | SCSS + Angular Material theming | — | Custom palette, dark mode via CSS variables |
| Charts | Apache ECharts via ngx-echarts | 18 / 0.15+ | Locale support, rich types, responsive |
| Date handling | date-fns | 3+ | Tree-shakeable, locale per language, no global mutation |
| PDF viewer | ngx-extended-pdf-viewer | — | Contract document preview |
| Testing — unit | Jest + Angular Testing Library | — | Fast, no browser for unit tests |
| Testing — e2e | Playwright | — | Cross-browser, network interception |
| Build | Angular CLI (esbuild) | 18 | Native ESM, faster builds |

### 3.2 Project Structure

```
src/
├── app/
│   ├── app.component.ts            (root; minimal — just <router-outlet>)
│   ├── app.config.ts               (ApplicationConfig with all providers)
│   ├── app.routes.ts               (top-level lazy routes)
│   │
│   ├── core/
│   │   ├── auth/
│   │   │   ├── auth.service.ts
│   │   │   ├── auth.store.ts       (NgRx SignalStore)
│   │   │   ├── auth.guard.ts       (functional canActivate)
│   │   │   ├── admin.guard.ts
│   │   │   └── token.service.ts
│   │   ├── http/
│   │   │   ├── auth.interceptor.ts
│   │   │   ├── token-refresh.interceptor.ts
│   │   │   ├── correlation-id.interceptor.ts
│   │   │   ├── error.interceptor.ts
│   │   │   └── loading.interceptor.ts
│   │   ├── i18n/
│   │   │   ├── language.service.ts
│   │   │   ├── error-translation.service.ts
│   │   │   ├── translated-date.pipe.ts
│   │   │   ├── translated-currency.pipe.ts
│   │   │   ├── translated-number.pipe.ts
│   │   │   └── transloco-loader.ts
│   │   └── services/
│   │       ├── notification-preferences.service.ts
│   │       ├── loading.service.ts
│   │       └── snackbar.service.ts
│   │
│   ├── shared/
│   │   ├── components/
│   │   │   ├── language-switcher/
│   │   │   │   ├── language-switcher.component.ts
│   │   │   │   └── language-switcher.component.scss
│   │   │   ├── loading-spinner/
│   │   │   ├── skeleton-loader/
│   │   │   ├── confirmation-dialog/
│   │   │   ├── page-header/
│   │   │   ├── data-table/
│   │   │   ├── empty-state/
│   │   │   ├── error-state/
│   │   │   ├── currency-display/
│   │   │   ├── date-range-picker/
│   │   │   ├── file-upload/
│   │   │   └── status-badge/
│   │   ├── pipes/
│   │   │   └── translated-validation-errors.pipe.ts
│   │   ├── validators/
│   │   │   ├── date-range.validator.ts
│   │   │   ├── future-date.validator.ts
│   │   │   └── reading-value.validator.ts
│   │   └── models/
│   │       ├── api-response.model.ts
│   │       ├── page-response.model.ts
│   │       └── pagination.model.ts
│   │
│   ├── layout/
│   │   ├── main-layout/
│   │   │   ├── main-layout.component.ts
│   │   │   ├── main-layout.component.scss
│   │   │   ├── header/
│   │   │   │   ├── header.component.ts
│   │   │   │   └── header.component.scss
│   │   │   └── sidebar/
│   │   │       ├── sidebar.component.ts
│   │   │       └── nav-item.component.ts
│   │   └── auth-layout/
│   │       ├── auth-layout.component.ts
│   │       └── auth-layout.component.scss
│   │
│   └── features/
│       ├── auth/
│       │   ├── auth.routes.ts
│       │   ├── login/
│       │   ├── register/
│       │   ├── verify-email/
│       │   ├── forgot-password/
│       │   └── reset-password/
│       ├── dashboard/
│       │   ├── dashboard.routes.ts
│       │   └── dashboard/
│       ├── properties/
│       │   ├── properties.routes.ts
│       │   ├── services/
│       │   │   └── property.service.ts
│       │   ├── store/
│       │   │   └── property.store.ts
│       │   ├── property-list/
│       │   ├── property-form/
│       │   └── property-detail/
│       ├── meters/
│       │   ├── meters.routes.ts
│       │   ├── services/
│       │   │   ├── meter.service.ts
│       │   │   └── reading-photo.service.ts
│       │   ├── meter-list/
│       │   ├── meter-form/
│       │   ├── meter-detail/
│       │   ├── reading-form/
│       │   ├── reading-history/
│       │   └── meter-replacement-form/
│       ├── tariffs/
│       │   ├── services/tariff.service.ts
│       │   ├── tariff-list/
│       │   └── tariff-form/
│       ├── fixed-costs/
│       │   ├── services/fixed-cost.service.ts
│       │   ├── fixed-cost-list/
│       │   └── fixed-cost-form/
│       ├── tenants/
│       │   ├── tenants.routes.ts
│       │   ├── services/tenant.service.ts
│       │   ├── tenant-list/
│       │   ├── tenant-form/
│       │   └── tenant-detail/
│       ├── contracts/
│       │   ├── contracts.routes.ts
│       │   ├── services/contract.service.ts
│       │   ├── contract-list/
│       │   ├── contract-form/
│       │   ├── contract-detail/
│       │   └── contract-terminate-dialog/
│       ├── profitability/
│       │   ├── profitability.routes.ts
│       │   ├── services/profitability.service.ts
│       │   ├── profitability-dashboard/
│       │   ├── profitability-chart/
│       │   ├── consumption-breakdown/
│       │   └── stale-banner/
│       ├── reports/
│       │   ├── reports.routes.ts
│       │   ├── services/report.service.ts
│       │   ├── report-hub/
│       │   ├── csv-download-form/
│       │   └── async-report-status/
│       ├── notifications/
│       │   ├── notification-preferences/
│       │   └── notification-history/
│       ├── settings/
│       │   ├── settings.routes.ts
│       │   ├── profile-settings/
│       │   └── language-settings/
│       └── admin/
│           ├── admin.routes.ts
│           ├── services/admin.service.ts
│           ├── admin-user-list/
│           ├── admin-user-detail/
│           ├── admin-property-list/
│           ├── admin-audit-log/
│           └── admin-system-health/
│
├── assets/
│   ├── i18n/               (see Part 4)
│   └── icons/
│
└── environments/
    ├── environment.ts
    └── environment.prod.ts
```

### 3.3 Routing Architecture

```typescript
// src/app/app.routes.ts
export const appRoutes: Routes = [
  {
    path: 'auth',
    loadComponent: () => import('./layout/auth-layout/auth-layout.component'),
    children: [
      { path: '', redirectTo: 'login', pathMatch: 'full' },
      { path: 'login', loadComponent: () => import('./features/auth/login/login.component') },
      { path: 'register', loadComponent: () => import('./features/auth/register/register.component') },
      { path: 'register/success', loadComponent: () => import('./features/auth/register/register-success.component') },
      { path: 'verify-email', loadComponent: () => import('./features/auth/verify-email/verify-email.component') },
      { path: 'forgot-password', loadComponent: () => import('./features/auth/forgot-password/forgot-password.component') },
      { path: 'reset-password', loadComponent: () => import('./features/auth/reset-password/reset-password.component') },
    ]
  },
  {
    path: '',
    loadComponent: () => import('./layout/main-layout/main-layout.component'),
    canActivate: [authGuard],
    children: [
      { path: '', redirectTo: 'dashboard', pathMatch: 'full' },
      { path: 'dashboard', loadComponent: () => import('./features/dashboard/dashboard/dashboard.component') },
      {
        path: 'properties',
        loadChildren: () => import('./features/properties/properties.routes'),
      },
      {
        path: 'tenants',
        loadChildren: () => import('./features/tenants/tenants.routes'),
      },
      {
        path: 'reports',
        loadChildren: () => import('./features/reports/reports.routes'),
      },
      {
        path: 'notifications',
        children: [
          { path: 'preferences', loadComponent: () => import('./features/notifications/notification-preferences/notification-preferences.component') },
          { path: 'history', loadComponent: () => import('./features/notifications/notification-history/notification-history.component') },
        ]
      },
      {
        path: 'settings',
        loadChildren: () => import('./features/settings/settings.routes'),
      },
      {
        path: 'admin',
        canActivate: [adminGuard],
        loadChildren: () => import('./features/admin/admin.routes'),
      },
    ]
  },
  { path: '**', loadComponent: () => import('./features/not-found/not-found.component') },
];
```

**Route guards:**
```typescript
// auth.guard.ts
export const authGuard: CanActivateFn = (route, state) => {
  const authService = inject(AuthService);
  const router = inject(Router);
  if (authService.isAuthenticated()) return true;
  return router.createUrlTree(['/auth/login'], {
    queryParams: { returnUrl: state.url }
  });
};

// admin.guard.ts
export const adminGuard: CanActivateFn = () => {
  const authService = inject(AuthService);
  const router = inject(Router);
  if (authService.currentUser()?.role === 'ADMIN') return true;
  return router.createUrlTree(['/dashboard']);
};
```

### 3.4 HTTP Interceptors

#### authInterceptor
```typescript
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const tokenService = inject(TokenService);
  const publicPaths = ['/auth/login', '/auth/register', '/auth/forgot-password',
                       '/auth/reset-password', '/auth/verify-email', '/auth/refresh'];

  const isPublic = publicPaths.some(p => req.url.includes(p));
  if (isPublic || !tokenService.getAccessToken()) return next(req);

  return next(req.clone({
    setHeaders: { Authorization: `Bearer ${tokenService.getAccessToken()}` }
  }));
};
```

#### tokenRefreshInterceptor
```typescript
export const tokenRefreshInterceptor: HttpInterceptorFn = (req, next) => {
  const authService = inject(AuthService);
  const tokenService = inject(TokenService);
  const router = inject(Router);
  let isRefreshing = false;
  const refreshSubject = new BehaviorSubject<string | null>(null);

  return next(req).pipe(
    catchError(error => {
      if (error.status !== 401 || req.url.includes('/auth/refresh')) {
        return throwError(() => error);
      }
      if (!isRefreshing) {
        isRefreshing = true;
        refreshSubject.next(null);
        return authService.refreshToken().pipe(
          tap(tokens => {
            isRefreshing = false;
            refreshSubject.next(tokens.accessToken);
          }),
          switchMap(tokens => next(req.clone({
            setHeaders: { Authorization: `Bearer ${tokens.accessToken}` }
          }))),
          catchError(refreshError => {
            isRefreshing = false;
            authService.logout();
            router.navigate(['/auth/login']);
            return throwError(() => refreshError);
          })
        );
      }
      return refreshSubject.pipe(
        filter(token => token !== null),
        take(1),
        switchMap(token => next(req.clone({
          setHeaders: { Authorization: `Bearer ${token}` }
        })))
      );
    })
  );
};
```

#### errorInterceptor
```typescript
export const errorInterceptor: HttpInterceptorFn = (req, next) => {
  const errorTranslation = inject(ErrorTranslationService);
  const snackbar = inject(SnackbarService);
  const translocoService = inject(TranslocoService);

  return next(req).pipe(
    catchError((error: HttpErrorResponse) => {
      if (error.status === 0) {
        snackbar.error(translocoService.translate('common.errors.networkError'));
      } else if (error.status === 403) {
        snackbar.error(translocoService.translate('common.errors.forbidden'));
      } else if (error.status === 404) {
        // 404s are typically handled at component level (empty state)
        // Only show snackbar for non-GET 404s
        if (req.method !== 'GET') {
          snackbar.error(translocoService.translate('common.errors.notFound'));
        }
      } else if (error.status === 429) {
        const retryAfter = error.headers.get('Retry-After') ?? '60';
        snackbar.error(translocoService.translate('common.errors.rateLimitExceeded', { retryAfter }));
      } else if (error.status >= 400 && error.status < 500) {
        const errorCode = error.error?.error ?? error.error?.errorCode ?? 'UNKNOWN_ERROR';
        snackbar.error(errorTranslation.translate(errorCode));
      } else if (error.status >= 500) {
        snackbar.error(translocoService.translate('common.errors.serverError'));
      }
      return throwError(() => error);
    })
  );
};
```

### 3.5 Auth + Language Initialization Sequence

```
APP_INITIALIZER #1: AuthService.restoreSession()
  → reads accessToken from sessionStorage
  → if expired: calls POST /auth/refresh
  → populates AuthStore.user signal

APP_INITIALIZER #2: LanguageService.initLanguage()
  → if authenticated: GET /api/v1/notifications/preferences → read language field
  → if not authenticated: read localStorage 'pms_language'
  → if nothing: use 'pl'
  → call setLanguage(resolvedCode)
    → TranslocoService.load(code) — HTTP GET /assets/i18n/{code}/common.json etc.
    → TranslocoService.setActiveLang(code)
    → currentLanguage signal updated

First component renders in correct language.
```

### 3.6 Settings — Language Page

Route: `/settings/language`

The page renders all `SUPPORTED_LANGUAGES` as selectable cards. The currently active language card has an active highlight. Selecting a card calls `languageService.setLanguage(code)`. The button shows a spinner during the language file load. A success snackbar appears in the NEW language ("Language changed" translated in the newly selected language). The preference is persisted to backend asynchronously.

Language names are always displayed in their native language: "Polski" for Polish, "English" for English. They are never translated through the translation system (they are constants in `SUPPORTED_LANGUAGES`).

---

## Part 4 — Complete Translation Files {#part-4}

### EN Translation Files

#### src/assets/i18n/en/common.json

```json
{
  "app": {
    "name": "PMS",
    "tagline": "Property Management System"
  },
  "nav": {
    "dashboard": "Dashboard",
    "properties": "Properties",
    "tenants": "Tenants",
    "reports": "Reports",
    "notifications": "Notifications",
    "settings": "Settings",
    "admin": "Administration",
    "logout": "Log out"
  },
  "buttons": {
    "save": "Save",
    "cancel": "Cancel",
    "delete": "Delete",
    "edit": "Edit",
    "add": "Add",
    "back": "Back",
    "next": "Next",
    "confirm": "Confirm",
    "close": "Close",
    "search": "Search",
    "filter": "Filter",
    "export": "Export",
    "download": "Download",
    "refresh": "Refresh",
    "retry": "Retry",
    "view": "View",
    "manage": "Manage",
    "upload": "Upload",
    "submit": "Submit",
    "create": "Create",
    "update": "Update",
    "terminate": "Terminate",
    "assign": "Assign",
    "remove": "Remove",
    "calculate": "Calculate",
    "recalculate": "Recalculate",
    "replace": "Replace",
    "selectFile": "Select file",
    "changePhoto": "Change photo"
  },
  "labels": {
    "loading": "Loading...",
    "noData": "No data available",
    "error": "Error",
    "success": "Success",
    "warning": "Warning",
    "info": "Information",
    "optional": "optional",
    "required": "required",
    "yes": "Yes",
    "no": "No",
    "none": "None",
    "all": "All",
    "unknown": "Unknown"
  },
  "status": {
    "active": "Active",
    "inactive": "Inactive",
    "pending": "Pending",
    "complete": "Complete",
    "failed": "Failed",
    "deleted": "Deleted",
    "expired": "Expired",
    "terminated": "Terminated"
  },
  "pagination": {
    "showing": "Showing",
    "of": "of",
    "items": "items",
    "nextPage": "Next page",
    "previousPage": "Previous page",
    "itemsPerPage": "Items per page",
    "firstPage": "First page",
    "lastPage": "Last page"
  },
  "confirmations": {
    "deleteTitle": "Confirm deletion",
    "deleteMessage": "This action cannot be undone. Are you sure you want to delete this item?",
    "areYouSure": "Are you sure?",
    "yes": "Yes, proceed",
    "no": "No, go back"
  },
  "errors": {
    "networkError": "Network error. Please check your connection and try again.",
    "serverError": "An unexpected server error occurred. Please try again later.",
    "notFound": "The requested resource was not found.",
    "forbidden": "You do not have permission to perform this action.",
    "rateLimitExceeded": "Too many requests. Please wait {{ retryAfter }} seconds before trying again.",
    "unknownError": "An unknown error occurred.",
    "conflict": "This action conflicts with existing data.",
    "validationError": "Please correct the highlighted fields.",
    "loadFailed": "Failed to load data.",
    "saveFailed": "Failed to save changes.",
    "deleteFailed": "Failed to delete.",
    "uploadFailed": "File upload failed."
  },
  "time": {
    "today": "Today",
    "yesterday": "Yesterday",
    "daysAgo": "{{ count }} days ago",
    "hoursAgo": "{{ count }} hours ago",
    "minutesAgo": "{{ count }} minutes ago",
    "justNow": "Just now",
    "dateFormat": "MM/DD/YYYY",
    "timeFormat": "h:mm A",
    "dateTimeFormat": "MM/DD/YYYY h:mm A"
  },
  "languageSwitcher": {
    "ariaLabel": "Change language",
    "label": "Language"
  },
  "fileUpload": {
    "dragDrop": "Drag and drop a file here or",
    "browse": "browse",
    "maxSize": "Maximum file size: {{ size }} MB",
    "allowedTypes": "Allowed types: {{ types }}",
    "uploading": "Uploading...",
    "uploadSuccess": "File uploaded successfully.",
    "fileTooLarge": "File exceeds maximum size of {{ size }} MB.",
    "invalidType": "File type not allowed.",
    "removeFile": "Remove file"
  },
  "table": {
    "noResults": "No results found.",
    "clearFilters": "Clear filters",
    "actions": "Actions"
  }
}
```

#### src/assets/i18n/en/auth.json

```json
{
  "login": {
    "title": "Sign in to PMS",
    "subtitle": "Welcome back",
    "emailLabel": "Email address",
    "emailPlaceholder": "you@example.com",
    "passwordLabel": "Password",
    "passwordPlaceholder": "Enter your password",
    "submitButton": "Sign in",
    "forgotPassword": "Forgot password?",
    "noAccount": "Don't have an account?",
    "registerLink": "Register",
    "rememberMe": "Remember me",
    "successMessage": "Signed in successfully."
  },
  "register": {
    "title": "Create your account",
    "subtitle": "Start managing your properties",
    "firstNameLabel": "First name",
    "firstNamePlaceholder": "John",
    "lastNameLabel": "Last name",
    "lastNamePlaceholder": "Smith",
    "emailLabel": "Email address",
    "emailPlaceholder": "you@example.com",
    "passwordLabel": "Password",
    "passwordPlaceholder": "At least 8 characters",
    "confirmPasswordLabel": "Confirm password",
    "confirmPasswordPlaceholder": "Repeat your password",
    "submitButton": "Create account",
    "hasAccount": "Already have an account?",
    "loginLink": "Sign in",
    "termsAccept": "I agree to the Terms of Service and Privacy Policy",
    "successTitle": "Check your inbox",
    "successMessage": "We've sent a verification link to {{ email }}. Please check your email to activate your account."
  },
  "forgotPassword": {
    "title": "Forgot your password?",
    "description": "Enter the email address associated with your account and we will send you a password reset link.",
    "emailLabel": "Email address",
    "emailPlaceholder": "you@example.com",
    "submitButton": "Send reset link",
    "backToLogin": "Back to sign in",
    "successTitle": "Check your inbox",
    "successMessage": "If an account exists for {{ email }}, you will receive a password reset link shortly."
  },
  "resetPassword": {
    "title": "Set new password",
    "subtitle": "Choose a strong password for your account",
    "newPasswordLabel": "New password",
    "newPasswordPlaceholder": "At least 8 characters",
    "confirmLabel": "Confirm new password",
    "confirmPlaceholder": "Repeat your new password",
    "submitButton": "Set new password",
    "successTitle": "Password updated",
    "successMessage": "Your password has been changed successfully. You can now sign in with your new password.",
    "invalidToken": "This reset link is invalid or has expired. Please request a new one.",
    "backToLogin": "Back to sign in"
  },
  "emailVerification": {
    "title": "Verifying your email",
    "verifying": "Please wait while we verify your email...",
    "successTitle": "Email verified",
    "successMessage": "Your email address has been verified. You can now sign in.",
    "alreadyVerified": "This email address has already been verified.",
    "invalidToken": "This verification link is invalid or has expired.",
    "resendButton": "Resend verification email",
    "resendSuccess": "A new verification email has been sent."
  },
  "logout": {
    "confirmTitle": "Sign out",
    "confirmMessage": "Are you sure you want to sign out?",
    "logoutAll": "Sign out from all devices",
    "logoutAllDescription": "This will terminate all active sessions on all your devices.",
    "successMessage": "You have been signed out."
  },
  "errors": {
    "invalidCredentials": "Incorrect email address or password.",
    "emailNotVerified": "Please verify your email address before signing in.",
    "emailAlreadyExists": "An account with this email address already exists.",
    "tokenExpired": "This link has expired. Please request a new one.",
    "tokenNotFound": "This link is invalid. Please request a new one.",
    "tokenAlreadyRevoked": "This link has already been used.",
    "accountDisabled": "Your account has been disabled. Please contact support.",
    "invalidToken": "Authentication failed. Please sign in again.",
    "weakPassword": "Password must be at least 8 characters and contain letters and numbers.",
    "passwordMismatch": "Passwords do not match."
  }
}
```

#### src/assets/i18n/en/properties.json

```json
{
  "list": {
    "title": "Properties",
    "addButton": "Add property",
    "emptyStateTitle": "No properties yet",
    "emptyStateDescription": "Get started by adding your first property.",
    "emptyStateButton": "Add your first property",
    "searchPlaceholder": "Search by name or address...",
    "totalCount": "{{ count }} { count, plural, =1 {property} other {properties} }",
    "showDeleted": "Show deleted"
  },
  "detail": {
    "title": "Property details",
    "editButton": "Edit property",
    "deleteButton": "Delete property",
    "tabs": {
      "overview": "Overview",
      "meters": "Meters",
      "tenants": "Tenants",
      "contracts": "Contracts",
      "fixedCosts": "Fixed costs",
      "tariffs": "Tariffs",
      "profitability": "Profitability",
      "equipment": "Equipment"
    }
  },
  "form": {
    "createTitle": "Add new property",
    "editTitle": "Edit property",
    "nameLabel": "Property name",
    "namePlaceholder": "e.g. Apartment on Oak Street",
    "streetLabel": "Street address",
    "streetPlaceholder": "e.g. 123 Oak Street",
    "cityLabel": "City",
    "cityPlaceholder": "e.g. Warsaw",
    "postalCodeLabel": "Postal code",
    "postalCodePlaceholder": "e.g. 00-001",
    "countryLabel": "Country",
    "countryPlaceholder": "e.g. Poland",
    "descriptionLabel": "Description",
    "descriptionPlaceholder": "Optional notes about this property",
    "saveButton": "Save property",
    "createButton": "Create property",
    "saveSuccess": "Property saved successfully.",
    "createSuccess": "Property created successfully.",
    "deleteConfirmTitle": "Delete property",
    "deleteConfirmMessage": "Are you sure you want to delete \"{{ name }}\"? This action cannot be undone.",
    "deleteSuccess": "Property deleted.",
    "deleteBlockedTitle": "Cannot delete property",
    "deleteBlockedMessage": "This property has active meters or tenants. Please close all occupancies and retire all meters before deleting."
  },
  "card": {
    "meters": "{ count, plural, =0 {No meters} =1 {1 meter} other {{{ count }} meters} }",
    "activeTenant": "Tenant: {{ name }}",
    "noTenant": "No active tenant",
    "viewDetails": "View details"
  },
  "status": {
    "active": "Active",
    "deleted": "Deleted"
  },
  "address": {
    "label": "Address",
    "full": "{{ street }}, {{ city }} {{ postalCode }}, {{ country }}"
  },
  "equipment": {
    "title": "Equipment",
    "addButton": "Add equipment",
    "emptyState": "No equipment recorded for this property.",
    "nameLabel": "Name",
    "categoryLabel": "Category",
    "purchaseDateLabel": "Purchase date",
    "purchasePriceLabel": "Purchase price",
    "serialNumberLabel": "Serial number",
    "notesLabel": "Notes",
    "deleteSuccess": "Equipment removed.",
    "saveSuccess": "Equipment saved."
  }
}
```

#### src/assets/i18n/en/meters.json

```json
{
  "list": {
    "title": "Meters",
    "addButton": "Add meter",
    "emptyStateTitle": "No meters yet",
    "emptyStateDescription": "Add a meter to start recording utility readings.",
    "activeMeters": "Active meters",
    "replacedMeters": "Replaced meters",
    "allMeters": "All meters",
    "serialNumber": "Serial: {{ number }}",
    "installedOn": "Installed {{ date }}"
  },
  "utilityTypes": {
    "ELECTRICITY": "Electricity",
    "GAS": "Gas",
    "WATER": "Water",
    "HEAT": "Heat",
    "OTHER": "Other"
  },
  "units": {
    "kWh": "kWh",
    "m3": "m³",
    "GJ": "GJ",
    "units": "units"
  },
  "form": {
    "addTitle": "Add meter",
    "editTitle": "Edit meter",
    "utilityTypeLabel": "Utility type",
    "utilityTypePlaceholder": "Select utility type",
    "serialNumberLabel": "Serial number",
    "serialNumberPlaceholder": "e.g. MTR-2024-001",
    "unitOfMeasureLabel": "Unit of measure",
    "unitOfMeasurePlaceholder": "e.g. kWh",
    "installDateLabel": "Installation date",
    "initialReadingLabel": "Initial reading value",
    "initialReadingPlaceholder": "0.000000",
    "initialReadingDateLabel": "Initial reading date",
    "notesLabel": "Notes",
    "saveButton": "Add meter",
    "createSuccess": "Meter added successfully.",
    "updateSuccess": "Meter updated."
  },
  "status": {
    "ACTIVE": "Active",
    "REPLACED": "Replaced",
    "DECOMMISSIONED": "Decommissioned"
  },
  "reading": {
    "addTitle": "Record reading",
    "dateLabel": "Reading date",
    "valueLabel": "Reading value",
    "valuePlaceholder": "0.000000",
    "notesLabel": "Notes",
    "notesPlaceholder": "Optional notes",
    "photoLabel": "Photo",
    "uploadPhoto": "Upload photo",
    "photoOptional": "Photo is optional but recommended",
    "submitButton": "Record reading",
    "submitSuccess": "Reading recorded successfully.",
    "previousReading": "Previous reading: {{ value }} on {{ date }}",
    "consumption": "Consumption since last reading: {{ value }} {{ unit }}"
  },
  "replacement": {
    "title": "Replace meter",
    "description": "Record the final reading of the current meter and the initial reading of the new meter. Both readings will be saved atomically.",
    "currentMeterSection": "Current meter (being replaced)",
    "newMeterSection": "New meter",
    "oldMeterLabel": "Current meter serial: {{ serial }}",
    "finalReadingLabel": "Final reading of current meter",
    "finalReadingPlaceholder": "0.000000",
    "replacementDateLabel": "Replacement date",
    "newSerialNumberLabel": "New meter serial number",
    "newSerialNumberPlaceholder": "e.g. MTR-2024-002",
    "newMeterInitialReadingLabel": "Initial reading of new meter",
    "newMeterInitialReadingPlaceholder": "0.000000",
    "newInstallDateLabel": "New meter installation date",
    "notesLabel": "Replacement notes",
    "notesPlaceholder": "Optional reason or notes",
    "submitButton": "Complete replacement",
    "submitSuccess": "Meter replaced successfully.",
    "warning": "This operation cannot be undone. The current meter will be archived."
  },
  "history": {
    "title": "Reading history",
    "date": "Date",
    "value": "Value",
    "consumption": "Consumption",
    "unit": "Unit",
    "photo": "Photo",
    "notes": "Notes",
    "replacement": "Meter replacement",
    "noReadings": "No readings recorded yet.",
    "viewPhoto": "View photo",
    "correction": "Correction",
    "superseded": "Superseded",
    "originalReading": "Original reading"
  },
  "tariffs": {
    "title": "Utility tariffs",
    "addButton": "Add tariff",
    "emptyState": "No tariffs defined. Add a tariff to enable cost calculations.",
    "utilityTypeLabel": "Utility type",
    "pricePerUnitLabel": "Price per unit",
    "currencyLabel": "Currency",
    "validFromLabel": "Valid from",
    "currentTariff": "Current tariff",
    "history": "Tariff history",
    "validFrom": "Valid from {{ date }}",
    "validUntil": "Valid until {{ date }}",
    "noEndDate": "Active (no end date)",
    "addSuccess": "Tariff added.",
    "supersededBy": "Superseded on {{ date }}"
  },
  "errors": {
    "duplicateReading": "A reading for this date and time already exists.",
    "readingTooLow": "Reading value must not be lower than the previous reading ({{ previousValue }}).",
    "activeAlreadyExists": "An active meter of this type already exists for this property.",
    "meterNotActive": "This meter is no longer active.",
    "replacementFailed": "Meter replacement failed. Please check the reading values.",
    "photoUploadFailed": "Photo upload failed. The reading was saved without a photo.",
    "duplicateMeter": "A meter with this serial number already exists."
  },
  "photo": {
    "uploadTitle": "Upload reading photo",
    "uploadButton": "Upload photo",
    "confirmButton": "Confirm upload",
    "viewButton": "View photo",
    "downloadUrl": "Download photo",
    "uploadSuccess": "Photo uploaded and confirmed.",
    "noPhoto": "No photo"
  }
}
```

#### src/assets/i18n/en/tenants.json

```json
{
  "list": {
    "title": "Tenants",
    "addButton": "Add tenant",
    "emptyStateTitle": "No tenants yet",
    "emptyStateDescription": "Add tenants to assign them to properties and create contracts.",
    "searchPlaceholder": "Search by name or email...",
    "count": "{ count, plural, =1 {1 tenant} other {{{ count }} tenants} }"
  },
  "form": {
    "createTitle": "Add tenant",
    "editTitle": "Edit tenant",
    "firstNameLabel": "First name",
    "firstNamePlaceholder": "John",
    "lastNameLabel": "Last name",
    "lastNamePlaceholder": "Smith",
    "emailLabel": "Email address",
    "emailPlaceholder": "tenant@example.com",
    "phoneLabel": "Phone number",
    "phonePlaceholder": "+48 123 456 789",
    "saveButton": "Save tenant",
    "createButton": "Add tenant",
    "createSuccess": "Tenant added.",
    "updateSuccess": "Tenant updated.",
    "deleteSuccess": "Tenant removed.",
    "deleteConfirmTitle": "Remove tenant",
    "deleteConfirmMessage": "Are you sure you want to remove {{ name }}?"
  },
  "detail": {
    "title": "Tenant details",
    "editButton": "Edit",
    "currentProperty": "Currently at",
    "notAssigned": "Not currently assigned to any property",
    "occupancyHistory": "Occupancy history"
  },
  "occupancy": {
    "assignTitle": "Assign to property",
    "propertyLabel": "Property",
    "propertyPlaceholder": "Select a property",
    "startDateLabel": "Move-in date",
    "endDateLabel": "Move-out date",
    "currentlyOccupying": "Currently occupying: {{ property }}",
    "history": "Occupancy history",
    "noHistory": "No occupancy history.",
    "assignButton": "Assign",
    "removeButton": "Remove from property",
    "removeTitle": "Remove tenant from property",
    "removeMessage": "This will record the move-out date as today. Are you sure?",
    "endDateLabel2": "Move-out date",
    "confirmRemoval": "Confirm move-out",
    "assignSuccess": "Tenant assigned to property.",
    "removeSuccess": "Tenant removed from property.",
    "period": "{{ start }} — {{ end }}",
    "periodOpen": "{{ start }} — present",
    "moveIn": "Move-in",
    "moveOut": "Move-out"
  },
  "errors": {
    "alreadyAssigned": "This tenant is already assigned to another property.",
    "occupancyOverlap": "The selected period overlaps with an existing occupancy.",
    "tenantHasActiveOccupancy": "This tenant currently has an active occupancy. Remove them from their current property first."
  }
}
```

#### src/assets/i18n/en/contracts.json

```json
{
  "list": {
    "title": "Contracts",
    "addButton": "Add contract",
    "emptyStateTitle": "No contracts yet",
    "emptyStateDescription": "Add a contract to track rental income for this property.",
    "activeContracts": "Active contracts",
    "expiredContracts": "Expired contracts",
    "allContracts": "All contracts",
    "count": "{ count, plural, =1 {1 contract} other {{{ count }} contracts} }"
  },
  "form": {
    "createTitle": "Create contract",
    "tenantLabel": "Tenant",
    "tenantPlaceholder": "Select tenant(s)",
    "startDateLabel": "Start date",
    "endDateLabel": "End date",
    "noEndDateLabel": "Open-ended contract (no end date)",
    "monthlyAmountLabel": "Monthly income amount",
    "monthlyAmountPlaceholder": "0.00",
    "currencyLabel": "Currency",
    "currencyPlaceholder": "Select currency",
    "uploadDocumentLabel": "Contract document",
    "uploadDocumentDescription": "Upload a PDF or image of the signed contract (max 25 MB).",
    "createButton": "Create contract",
    "createSuccess": "Contract created.",
    "currencyWarning": "All contracts for this property must use the same currency."
  },
  "detail": {
    "title": "Contract details",
    "tenant": "Tenant",
    "tenants": "Tenants",
    "period": "Period",
    "monthlyIncome": "Monthly income",
    "status": "Status",
    "document": "Contract document",
    "createdAt": "Created"
  },
  "status": {
    "ACTIVE": "Active",
    "EXPIRED": "Expired",
    "TERMINATED": "Terminated"
  },
  "document": {
    "upload": "Upload document",
    "download": "Download document",
    "view": "View document",
    "noDocument": "No document attached",
    "uploadButton": "Upload contract",
    "uploadSuccess": "Document uploaded.",
    "downloadFailed": "Failed to download document."
  },
  "terminate": {
    "title": "Terminate contract",
    "description": "Enter the termination date. The contract will be marked as terminated and will no longer generate income after this date.",
    "terminationDateLabel": "Termination date",
    "confirmButton": "Terminate contract",
    "confirmMessage": "Are you sure you want to terminate this contract as of {{ date }}? This cannot be undone.",
    "success": "Contract terminated.",
    "reasonLabel": "Reason (optional)",
    "reasonPlaceholder": "e.g. Mutual agreement, tenant departure"
  },
  "errors": {
    "overlappingContract": "A contract already exists for this period.",
    "invalidDates": "End date must be after start date.",
    "notActive": "This contract is no longer active.",
    "documentError": "Failed to process the contract document.",
    "currencyMismatch": "This property already has contracts in a different currency. All contracts must use the same currency."
  },
  "income": {
    "label": "Monthly income",
    "daily": "Daily rate: {{ amount }}",
    "proRated": "Pro-rated for {{ days }} days: {{ amount }}"
  }
}
```

#### src/assets/i18n/en/profitability.json

```json
{
  "title": "Profitability",
  "subtitle": "Financial performance for {{ property }}",
  "calculateButton": "Calculate",
  "recalculateButton": "Recalculate",
  "exportPdf": "Export PDF",
  "exportCsv": "Export CSV",
  "comparison": "Compare periods",
  "period": {
    "selectPeriod": "Select period",
    "from": "From",
    "to": "To",
    "lastMonth": "Last month",
    "lastQuarter": "Last quarter",
    "lastYear": "Last year",
    "customRange": "Custom range",
    "apply": "Apply"
  },
  "summary": {
    "title": "Summary",
    "grossProfit": "Net profit",
    "contractIncome": "Rental income",
    "utilityCosts": "Utility costs",
    "fixedCosts": "Fixed costs",
    "totalCosts": "Total costs",
    "profitabilityRatio": "Profitability ratio",
    "profitPositive": "Profitable",
    "profitNegative": "Loss",
    "currency": "Currency: {{ code }}"
  },
  "status": {
    "complete": "Calculation complete",
    "incompleteData": "Incomplete data — some values may be missing",
    "noReadings": "No meter readings in this period",
    "noContracts": "No active contracts in this period",
    "calculationError": "Calculation error",
    "tariffGap": "Warning: tariff gap detected for {{ utilityType }} between {{ from }} and {{ to }}"
  },
  "stale": {
    "message": "Data has changed since this calculation. The results may be outdated.",
    "lastCalculated": "Last calculated: {{ date }}",
    "refreshButton": "Recalculate now"
  },
  "consumption": {
    "title": "Utility consumption breakdown",
    "utilityType": "Utility",
    "consumption": "Consumption",
    "unit": "Unit",
    "unitPrice": "Unit price",
    "totalCost": "Total cost",
    "segments": "Segments",
    "noData": "No consumption data for this period.",
    "tariffPeriod": "Tariff period: {{ from }} – {{ to }}",
    "interpolated": "Interpolated"
  },
  "income": {
    "title": "Income breakdown",
    "contract": "Contract",
    "tenant": "Tenant",
    "period": "Period",
    "monthlyAmount": "Monthly amount",
    "proRatedAmount": "Pro-rated amount",
    "days": "{{ days }} days",
    "noContracts": "No contract income in this period."
  },
  "fixedCosts": {
    "title": "Fixed costs breakdown",
    "name": "Cost item",
    "period": "Period",
    "monthly": "Monthly amount",
    "proRated": "Pro-rated amount",
    "noData": "No fixed costs in this period."
  },
  "noData": {
    "title": "No profitability data",
    "description": "To calculate profitability you need at least one meter reading, an active tariff, and a contract in the selected period.",
    "addReadingsButton": "Add readings",
    "addTariffButton": "Add tariff",
    "addContractButton": "Add contract"
  },
  "chart": {
    "title": "Monthly profitability",
    "income": "Income",
    "costs": "Costs",
    "profit": "Net profit",
    "monthly": "Monthly view",
    "quarterly": "Quarterly view",
    "annual": "Annual view",
    "noChartData": "Not enough data to display a chart.",
    "legend": {
      "income": "Income",
      "utilityCosts": "Utility costs",
      "fixedCosts": "Fixed costs",
      "netProfit": "Net profit"
    }
  },
  "dataQuality": {
    "warnings": "Data quality warnings",
    "tariffGapDetected": "Tariff gap: no tariff for {{ utilityType }} between {{ from }} and {{ to }}. Cost for this period is zero.",
    "noReadings": "No readings for {{ utilityType }} in this period.",
    "interpolated": "Consumption calculated by interpolation."
  },
  "snapshot": {
    "history": "Calculation history",
    "calculatedAt": "Calculated: {{ date }}",
    "period": "Period: {{ from }} – {{ to }}",
    "delete": "Delete snapshot",
    "deleteConfirm": "Delete this snapshot? The next request will trigger a fresh calculation.",
    "deleteSuccess": "Snapshot deleted."
  }
}
```

#### src/assets/i18n/en/notifications.json

```json
{
  "preferences": {
    "title": "Notification preferences",
    "subtitle": "Configure how and when you receive notifications",
    "emailEnabled": "Enable email notifications",
    "emailEnabledDescription": "Receive email alerts for all enabled notification types",
    "leaseExpiryDays": "Lease expiry warning (days before)",
    "leaseExpiryDaysDescription": "Receive a warning this many days before a contract expires",
    "meterReminderDay": "Meter reading reminder day of month",
    "meterReminderDayDescription": "Day of the month on which to send a reminder to record meter readings (1–28)",
    "profitabilityReport": "Monthly profitability report",
    "profitabilityReportDescription": "Receive an automated monthly profitability summary",
    "reportDay": "Report delivery day of month",
    "reportDayDescription": "Day of the month on which to send the profitability report",
    "saveButton": "Save preferences",
    "saveSuccess": "Notification preferences saved."
  },
  "history": {
    "title": "Notification history",
    "subtitle": "All notifications sent to your account",
    "emptyStateTitle": "No notifications yet",
    "emptyStateDescription": "Notifications you receive will appear here.",
    "status": "Status",
    "sentAt": "Sent at",
    "template": "Type",
    "recipient": "Recipient",
    "subject": "Subject",
    "viewDetails": "View details"
  },
  "status": {
    "SENT": "Sent",
    "FAILED": "Failed",
    "PENDING": "Pending",
    "SKIPPED": "Skipped"
  },
  "templates": {
    "VERIFY_EMAIL": "Email verification",
    "PASSWORD_RESET": "Password reset",
    "LEASE_EXPIRY_WARNING": "Lease expiry warning",
    "METER_READING_REMINDER": "Meter reading reminder",
    "PROFITABILITY_REPORT": "Monthly profitability report",
    "TOKEN_THEFT_DETECTED": "Security alert — suspicious login"
  },
  "languagePreference": {
    "title": "Language",
    "description": "Your language preference is saved to your account and applies on all devices.",
    "changeSuccess": "Language changed to {{ language }}.",
    "saving": "Saving preference..."
  }
}
```

#### src/assets/i18n/en/admin.json

```json
{
  "title": "Administration",
  "users": {
    "title": "All users",
    "searchPlaceholder": "Search by name or email...",
    "emailColumn": "Email",
    "nameColumn": "Name",
    "rolesColumn": "Role",
    "createdColumn": "Registered",
    "propertiesColumn": "Properties",
    "statusColumn": "Status",
    "actionsColumn": "Actions",
    "viewButton": "View details",
    "totalCount": "{{ count }} users",
    "detail": {
      "title": "User details",
      "userId": "User ID",
      "email": "Email",
      "name": "Name",
      "role": "Role",
      "status": "Status",
      "createdAt": "Registered",
      "lastLogin": "Last login",
      "properties": "Properties",
      "auditLog": "Audit log"
    }
  },
  "properties": {
    "title": "All properties",
    "ownerColumn": "Owner",
    "addressColumn": "Address",
    "nameColumn": "Name",
    "statusColumn": "Status",
    "createdColumn": "Created",
    "metersColumn": "Meters",
    "totalCount": "{{ count }} properties"
  },
  "auditLog": {
    "title": "Audit log",
    "subtitle": "Complete audit trail of all financial and security events",
    "actionColumn": "Action",
    "userColumn": "User",
    "entityColumn": "Entity",
    "entityIdColumn": "Entity ID",
    "dateColumn": "Date",
    "ipColumn": "IP address",
    "detailsColumn": "Details",
    "filterByAction": "Filter by action",
    "filterByUser": "Filter by user",
    "filterByDate": "Date range",
    "clearFilters": "Clear filters",
    "viewDetails": "View details",
    "beforeValues": "Before",
    "afterValues": "After",
    "noEntries": "No audit entries found."
  },
  "actions": {
    "USER_REGISTERED": "User registered",
    "EMAIL_VERIFIED": "Email verified",
    "LOGIN_SUCCESS": "Login successful",
    "LOGIN_FAILED": "Login failed",
    "PASSWORD_RESET_REQUESTED": "Password reset requested",
    "PASSWORD_RESET_COMPLETED": "Password reset completed",
    "REFRESH_TOKEN_ROTATED": "Token refreshed",
    "TOKEN_FAMILY_REVOKED": "Token family revoked (theft detected)",
    "LOGOUT": "Logged out",
    "LOGOUT_ALL": "Logged out from all devices",
    "PROPERTY_CREATED": "Property created",
    "PROPERTY_UPDATED": "Property updated",
    "PROPERTY_DELETED": "Property deleted",
    "PROPERTY_ACCESSED_BY_ADMIN": "Property accessed by admin",
    "METER_CREATED": "Meter added",
    "METER_REPLACED": "Meter replaced",
    "METER_READING_RECORDED": "Reading recorded",
    "TENANT_CREATED": "Tenant created",
    "TENANT_ASSIGNED": "Tenant assigned",
    "TENANT_REMOVED": "Tenant removed",
    "CONTRACT_CREATED": "Contract created",
    "CONTRACT_TERMINATED": "Contract terminated",
    "TARIFF_CREATED": "Tariff created",
    "FIXED_COST_CREATED": "Fixed cost created",
    "FIXED_COST_CHANGED": "Fixed cost changed",
    "PROFITABILITY_CALCULATED": "Profitability calculated",
    "ADMIN_USER_VIEWED": "User viewed by admin",
    "ADMIN_PROPERTY_ACCESSED": "Property accessed by admin",
    "ADMIN_RATE_LIMIT_RESET": "Rate limit reset by admin",
    "RATE_LIMIT_VIOLATED": "Rate limit violated",
    "UNAUTHORIZED_ACCESS_ATTEMPT": "Unauthorized access attempt"
  },
  "systemHealth": {
    "title": "System health",
    "database": "Database",
    "redis": "Redis",
    "outbox": "Outbox",
    "pendingEvents": "Pending events",
    "failedEvents": "Failed events",
    "replayButton": "Replay event",
    "resetRateLimit": "Reset rate limit",
    "bucketKeyLabel": "Rate limit bucket key",
    "status": {
      "UP": "Healthy",
      "DOWN": "Down",
      "UNKNOWN": "Unknown"
    },
    "replaySuccess": "Event queued for replay.",
    "rateLimitResetSuccess": "Rate limit reset."
  },
  "outbox": {
    "title": "Outbox events",
    "eventId": "Event ID",
    "eventType": "Type",
    "status": "Status",
    "createdAt": "Created",
    "nextRetry": "Next retry",
    "retryCount": "Retries",
    "replay": "Replay"
  }
}
```

#### src/assets/i18n/en/validation.json

```json
{
  "required": "This field is required.",
  "email": "Please enter a valid email address.",
  "minlength": "Minimum {{ requiredLength }} characters required.",
  "maxlength": "Maximum {{ requiredLength }} characters allowed.",
  "min": "Value must be at least {{ min }}.",
  "max": "Value must not exceed {{ max }}.",
  "pattern": "The entered value does not match the required format.",
  "passwordMismatch": "Passwords do not match.",
  "passwordStrength": "Password must be at least 8 characters and contain both letters and numbers.",
  "dateRange": "End date must be after start date.",
  "futureDate": "Date must be in the future.",
  "pastOrToday": "Date cannot be in the future.",
  "readingValue": "Reading value must not be less than the previous reading ({{ previousValue }}).",
  "maxPeriodDays": "Period cannot exceed {{ maxDays }} days.",
  "invalidDate": "Please enter a valid date.",
  "positiveNumber": "Value must be a positive number.",
  "nonNegativeNumber": "Value must be zero or greater.",
  "currencyCode": "Please enter a valid 3-letter currency code (e.g. PLN, EUR, USD).",
  "serialNumberFormat": "Serial number can only contain letters, numbers, and hyphens.",
  "dayOfMonth": "Day must be between 1 and 28.",
  "fileSize": "File size must not exceed {{ maxSize }} MB.",
  "fileType": "Only the following file types are allowed: {{ allowedTypes }}."
}
```

### PL Translation Files

#### src/assets/i18n/pl/common.json

```json
{
  "app": {
    "name": "PMS",
    "tagline": "System Zarządzania Nieruchomościami"
  },
  "nav": {
    "dashboard": "Panel główny",
    "properties": "Nieruchomości",
    "tenants": "Najemcy",
    "reports": "Raporty",
    "notifications": "Powiadomienia",
    "settings": "Ustawienia",
    "admin": "Administracja",
    "logout": "Wyloguj"
  },
  "buttons": {
    "save": "Zapisz",
    "cancel": "Anuluj",
    "delete": "Usuń",
    "edit": "Edytuj",
    "add": "Dodaj",
    "back": "Wstecz",
    "next": "Dalej",
    "confirm": "Potwierdź",
    "close": "Zamknij",
    "search": "Szukaj",
    "filter": "Filtruj",
    "export": "Eksportuj",
    "download": "Pobierz",
    "refresh": "Odśwież",
    "retry": "Ponów",
    "view": "Podgląd",
    "manage": "Zarządzaj",
    "upload": "Prześlij",
    "submit": "Wyślij",
    "create": "Utwórz",
    "update": "Zaktualizuj",
    "terminate": "Rozwiąż",
    "assign": "Przypisz",
    "remove": "Usuń",
    "calculate": "Oblicz",
    "recalculate": "Przelicz",
    "replace": "Wymień",
    "selectFile": "Wybierz plik",
    "changePhoto": "Zmień zdjęcie"
  },
  "labels": {
    "loading": "Ładowanie...",
    "noData": "Brak danych",
    "error": "Błąd",
    "success": "Sukces",
    "warning": "Ostrzeżenie",
    "info": "Informacja",
    "optional": "opcjonalnie",
    "required": "wymagane",
    "yes": "Tak",
    "no": "Nie",
    "none": "Brak",
    "all": "Wszystkie",
    "unknown": "Nieznany"
  },
  "status": {
    "active": "Aktywny",
    "inactive": "Nieaktywny",
    "pending": "Oczekujący",
    "complete": "Zakończony",
    "failed": "Nieudany",
    "deleted": "Usunięty",
    "expired": "Wygasły",
    "terminated": "Rozwiązany"
  },
  "pagination": {
    "showing": "Wyświetlanie",
    "of": "z",
    "items": "pozycji",
    "nextPage": "Następna strona",
    "previousPage": "Poprzednia strona",
    "itemsPerPage": "Pozycji na stronie",
    "firstPage": "Pierwsza strona",
    "lastPage": "Ostatnia strona"
  },
  "confirmations": {
    "deleteTitle": "Potwierdź usunięcie",
    "deleteMessage": "Tej operacji nie można cofnąć. Czy na pewno chcesz usunąć ten element?",
    "areYouSure": "Czy jesteś pewny?",
    "yes": "Tak, kontynuuj",
    "no": "Nie, wróć"
  },
  "errors": {
    "networkError": "Błąd sieci. Sprawdź połączenie i spróbuj ponownie.",
    "serverError": "Wystąpił nieoczekiwany błąd serwera. Spróbuj ponownie później.",
    "notFound": "Żądany zasób nie został znaleziony.",
    "forbidden": "Nie masz uprawnień do wykonania tej operacji.",
    "rateLimitExceeded": "Zbyt wiele żądań. Poczekaj {{ retryAfter }} sekund przed ponowną próbą.",
    "unknownError": "Wystąpił nieznany błąd.",
    "conflict": "Ta operacja jest niezgodna z istniejącymi danymi.",
    "validationError": "Popraw zaznaczone pola.",
    "loadFailed": "Nie udało się załadować danych.",
    "saveFailed": "Nie udało się zapisać zmian.",
    "deleteFailed": "Nie udało się usunąć.",
    "uploadFailed": "Przesyłanie pliku nie powiodło się."
  },
  "time": {
    "today": "Dzisiaj",
    "yesterday": "Wczoraj",
    "daysAgo": "{{ count }} dni temu",
    "hoursAgo": "{{ count }} godzin temu",
    "minutesAgo": "{{ count }} minut temu",
    "justNow": "Przed chwilą",
    "dateFormat": "DD.MM.RRRR",
    "timeFormat": "HH:mm",
    "dateTimeFormat": "DD.MM.RRRR HH:mm"
  },
  "languageSwitcher": {
    "ariaLabel": "Zmień język",
    "label": "Język"
  },
  "fileUpload": {
    "dragDrop": "Przeciągnij i upuść plik tutaj lub",
    "browse": "przeglądaj",
    "maxSize": "Maksymalny rozmiar pliku: {{ size }} MB",
    "allowedTypes": "Dozwolone typy: {{ types }}",
    "uploading": "Przesyłanie...",
    "uploadSuccess": "Plik przesłany pomyślnie.",
    "fileTooLarge": "Plik przekracza maksymalny rozmiar {{ size }} MB.",
    "invalidType": "Typ pliku jest niedozwolony.",
    "removeFile": "Usuń plik"
  },
  "table": {
    "noResults": "Nie znaleziono wyników.",
    "clearFilters": "Wyczyść filtry",
    "actions": "Akcje"
  }
}
```

#### src/assets/i18n/pl/auth.json

```json
{
  "login": {
    "title": "Zaloguj się do PMS",
    "subtitle": "Witamy z powrotem",
    "emailLabel": "Adres e-mail",
    "emailPlaceholder": "ty@przyklad.pl",
    "passwordLabel": "Hasło",
    "passwordPlaceholder": "Wprowadź hasło",
    "submitButton": "Zaloguj się",
    "forgotPassword": "Zapomniałeś hasła?",
    "noAccount": "Nie masz konta?",
    "registerLink": "Zarejestruj się",
    "rememberMe": "Zapamiętaj mnie",
    "successMessage": "Zalogowano pomyślnie."
  },
  "register": {
    "title": "Utwórz konto",
    "subtitle": "Zacznij zarządzać swoimi nieruchomościami",
    "firstNameLabel": "Imię",
    "firstNamePlaceholder": "Jan",
    "lastNameLabel": "Nazwisko",
    "lastNamePlaceholder": "Kowalski",
    "emailLabel": "Adres e-mail",
    "emailPlaceholder": "ty@przyklad.pl",
    "passwordLabel": "Hasło",
    "passwordPlaceholder": "Minimum 8 znaków",
    "confirmPasswordLabel": "Potwierdź hasło",
    "confirmPasswordPlaceholder": "Powtórz hasło",
    "submitButton": "Utwórz konto",
    "hasAccount": "Masz już konto?",
    "loginLink": "Zaloguj się",
    "termsAccept": "Akceptuję Regulamin i Politykę Prywatności",
    "successTitle": "Sprawdź skrzynkę pocztową",
    "successMessage": "Wysłaliśmy link weryfikacyjny na adres {{ email }}. Sprawdź pocztę, aby aktywować konto."
  },
  "forgotPassword": {
    "title": "Zapomniałeś hasła?",
    "description": "Podaj adres e-mail powiązany z Twoim kontem, a wyślemy Ci link do resetowania hasła.",
    "emailLabel": "Adres e-mail",
    "emailPlaceholder": "ty@przyklad.pl",
    "submitButton": "Wyślij link do resetowania",
    "backToLogin": "Powrót do logowania",
    "successTitle": "Sprawdź skrzynkę pocztową",
    "successMessage": "Jeśli konto dla {{ email }} istnieje, wkrótce otrzymasz link do resetowania hasła."
  },
  "resetPassword": {
    "title": "Ustaw nowe hasło",
    "subtitle": "Wybierz silne hasło dla swojego konta",
    "newPasswordLabel": "Nowe hasło",
    "newPasswordPlaceholder": "Minimum 8 znaków",
    "confirmLabel": "Potwierdź nowe hasło",
    "confirmPlaceholder": "Powtórz nowe hasło",
    "submitButton": "Ustaw nowe hasło",
    "successTitle": "Hasło zostało zmienione",
    "successMessage": "Twoje hasło zostało pomyślnie zmienione. Możesz teraz zalogować się nowym hasłem.",
    "invalidToken": "Ten link jest nieprawidłowy lub wygasł. Poproś o nowy.",
    "backToLogin": "Powrót do logowania"
  },
  "emailVerification": {
    "title": "Weryfikacja adresu e-mail",
    "verifying": "Trwa weryfikacja adresu e-mail...",
    "successTitle": "Adres e-mail zweryfikowany",
    "successMessage": "Twój adres e-mail został zweryfikowany. Możesz się teraz zalogować.",
    "alreadyVerified": "Ten adres e-mail został już wcześniej zweryfikowany.",
    "invalidToken": "Ten link weryfikacyjny jest nieprawidłowy lub wygasł.",
    "resendButton": "Wyślij ponownie e-mail weryfikacyjny",
    "resendSuccess": "Nowy e-mail weryfikacyjny został wysłany."
  },
  "logout": {
    "confirmTitle": "Wyloguj",
    "confirmMessage": "Czy na pewno chcesz się wylogować?",
    "logoutAll": "Wyloguj ze wszystkich urządzeń",
    "logoutAllDescription": "Spowoduje to zakończenie wszystkich aktywnych sesji na wszystkich Twoich urządzeniach.",
    "successMessage": "Zostałeś wylogowany."
  },
  "errors": {
    "invalidCredentials": "Nieprawidłowy adres e-mail lub hasło.",
    "emailNotVerified": "Zweryfikuj swój adres e-mail przed zalogowaniem.",
    "emailAlreadyExists": "Konto z tym adresem e-mail już istnieje.",
    "tokenExpired": "Ten link wygasł. Poproś o nowy.",
    "tokenNotFound": "Ten link jest nieprawidłowy. Poproś o nowy.",
    "tokenAlreadyRevoked": "Ten link został już wykorzystany.",
    "accountDisabled": "Twoje konto zostało zablokowane. Skontaktuj się z pomocą techniczną.",
    "invalidToken": "Uwierzytelnienie nie powiodło się. Zaloguj się ponownie.",
    "weakPassword": "Hasło musi mieć co najmniej 8 znaków i zawierać litery oraz cyfry.",
    "passwordMismatch": "Hasła nie są zgodne."
  }
}
```

#### src/assets/i18n/pl/properties.json

```json
{
  "list": {
    "title": "Nieruchomości",
    "addButton": "Dodaj nieruchomość",
    "emptyStateTitle": "Brak nieruchomości",
    "emptyStateDescription": "Zacznij od dodania swojej pierwszej nieruchomości.",
    "emptyStateButton": "Dodaj pierwszą nieruchomość",
    "searchPlaceholder": "Szukaj po nazwie lub adresie...",
    "totalCount": "{ count, plural, =1 {1 nieruchomość} =2 {{{ count }} nieruchomości} =3 {{{ count }} nieruchomości} =4 {{{ count }} nieruchomości} other {{{ count }} nieruchomości} }",
    "showDeleted": "Pokaż usunięte"
  },
  "detail": {
    "title": "Szczegóły nieruchomości",
    "editButton": "Edytuj nieruchomość",
    "deleteButton": "Usuń nieruchomość",
    "tabs": {
      "overview": "Przegląd",
      "meters": "Liczniki",
      "tenants": "Najemcy",
      "contracts": "Umowy",
      "fixedCosts": "Koszty stałe",
      "tariffs": "Taryfy",
      "profitability": "Rentowność",
      "equipment": "Wyposażenie"
    }
  },
  "form": {
    "createTitle": "Dodaj nową nieruchomość",
    "editTitle": "Edytuj nieruchomość",
    "nameLabel": "Nazwa nieruchomości",
    "namePlaceholder": "np. Mieszkanie na ul. Dębowej",
    "streetLabel": "Adres",
    "streetPlaceholder": "np. ul. Dębowa 123",
    "cityLabel": "Miasto",
    "cityPlaceholder": "np. Warszawa",
    "postalCodeLabel": "Kod pocztowy",
    "postalCodePlaceholder": "np. 00-001",
    "countryLabel": "Kraj",
    "countryPlaceholder": "np. Polska",
    "descriptionLabel": "Opis",
    "descriptionPlaceholder": "Opcjonalne uwagi dotyczące nieruchomości",
    "saveButton": "Zapisz nieruchomość",
    "createButton": "Utwórz nieruchomość",
    "saveSuccess": "Nieruchomość zapisana pomyślnie.",
    "createSuccess": "Nieruchomość została utworzona.",
    "deleteConfirmTitle": "Usuń nieruchomość",
    "deleteConfirmMessage": "Czy na pewno chcesz usunąć „{{ name }}"? Tej operacji nie można cofnąć.",
    "deleteSuccess": "Nieruchomość usunięta.",
    "deleteBlockedTitle": "Nie można usunąć nieruchomości",
    "deleteBlockedMessage": "Ta nieruchomość ma aktywne liczniki lub najemców. Zamknij wszystkie okresy najmu i wycofaj liczniki przed usunięciem."
  },
  "card": {
    "meters": "{ count, plural, =0 {Brak liczników} =1 {1 licznik} =2 {{{ count }} liczniki} =3 {{{ count }} liczniki} =4 {{{ count }} liczniki} other {{{ count }} liczników} }",
    "activeTenant": "Najemca: {{ name }}",
    "noTenant": "Brak aktywnego najemcy",
    "viewDetails": "Zobacz szczegóły"
  },
  "status": {
    "active": "Aktywna",
    "deleted": "Usunięta"
  },
  "address": {
    "label": "Adres",
    "full": "{{ street }}, {{ postalCode }} {{ city }}, {{ country }}"
  },
  "equipment": {
    "title": "Wyposażenie",
    "addButton": "Dodaj wyposażenie",
    "emptyState": "Brak wyposażenia dla tej nieruchomości.",
    "nameLabel": "Nazwa",
    "categoryLabel": "Kategoria",
    "purchaseDateLabel": "Data zakupu",
    "purchasePriceLabel": "Cena zakupu",
    "serialNumberLabel": "Numer seryjny",
    "notesLabel": "Uwagi",
    "deleteSuccess": "Wyposażenie usunięte.",
    "saveSuccess": "Wyposażenie zapisane."
  }
}
```

#### src/assets/i18n/pl/meters.json

```json
{
  "list": {
    "title": "Liczniki",
    "addButton": "Dodaj licznik",
    "emptyStateTitle": "Brak liczników",
    "emptyStateDescription": "Dodaj licznik, aby zacząć rejestrować odczyty.",
    "activeMeters": "Aktywne liczniki",
    "replacedMeters": "Wymienione liczniki",
    "allMeters": "Wszystkie liczniki",
    "serialNumber": "Nr seryjny: {{ number }}",
    "installedOn": "Zainstalowany {{ date }}"
  },
  "utilityTypes": {
    "ELECTRICITY": "Energia elektryczna",
    "GAS": "Gaz",
    "WATER": "Woda",
    "HEAT": "Ciepło",
    "OTHER": "Inne"
  },
  "units": {
    "kWh": "kWh",
    "m3": "m³",
    "GJ": "GJ",
    "units": "jednostki"
  },
  "form": {
    "addTitle": "Dodaj licznik",
    "editTitle": "Edytuj licznik",
    "utilityTypeLabel": "Typ medium",
    "utilityTypePlaceholder": "Wybierz typ medium",
    "serialNumberLabel": "Numer seryjny",
    "serialNumberPlaceholder": "np. LCZ-2024-001",
    "unitOfMeasureLabel": "Jednostka miary",
    "unitOfMeasurePlaceholder": "np. kWh",
    "installDateLabel": "Data instalacji",
    "initialReadingLabel": "Wartość odczytu początkowego",
    "initialReadingPlaceholder": "0,000000",
    "initialReadingDateLabel": "Data odczytu początkowego",
    "notesLabel": "Uwagi",
    "saveButton": "Dodaj licznik",
    "createSuccess": "Licznik dodany pomyślnie.",
    "updateSuccess": "Licznik zaktualizowany."
  },
  "status": {
    "ACTIVE": "Aktywny",
    "REPLACED": "Wymieniony",
    "DECOMMISSIONED": "Wycofany"
  },
  "reading": {
    "addTitle": "Dodaj odczyt",
    "dateLabel": "Data odczytu",
    "valueLabel": "Wartość odczytu",
    "valuePlaceholder": "0,000000",
    "notesLabel": "Uwagi",
    "notesPlaceholder": "Opcjonalne uwagi",
    "photoLabel": "Zdjęcie",
    "uploadPhoto": "Prześlij zdjęcie",
    "photoOptional": "Zdjęcie jest opcjonalne, ale zalecane",
    "submitButton": "Zapisz odczyt",
    "submitSuccess": "Odczyt zapisany pomyślnie.",
    "previousReading": "Poprzedni odczyt: {{ value }} z dnia {{ date }}",
    "consumption": "Zużycie od ostatniego odczytu: {{ value }} {{ unit }}"
  },
  "replacement": {
    "title": "Wymiana licznika",
    "description": "Podaj końcowy odczyt wymienianego licznika i odczyt początkowy nowego licznika. Oba odczyty zostaną zapisane jednocześnie.",
    "currentMeterSection": "Bieżący licznik (do wymiany)",
    "newMeterSection": "Nowy licznik",
    "oldMeterLabel": "Nr seryjny bieżącego licznika: {{ serial }}",
    "finalReadingLabel": "Końcowy odczyt bieżącego licznika",
    "finalReadingPlaceholder": "0,000000",
    "replacementDateLabel": "Data wymiany",
    "newSerialNumberLabel": "Numer seryjny nowego licznika",
    "newSerialNumberPlaceholder": "np. LCZ-2024-002",
    "newMeterInitialReadingLabel": "Odczyt początkowy nowego licznika",
    "newMeterInitialReadingPlaceholder": "0,000000",
    "newInstallDateLabel": "Data instalacji nowego licznika",
    "notesLabel": "Uwagi do wymiany",
    "notesPlaceholder": "Opcjonalny powód lub uwagi",
    "submitButton": "Zakończ wymianę",
    "submitSuccess": "Licznik wymieniony pomyślnie.",
    "warning": "Tej operacji nie można cofnąć. Bieżący licznik zostanie zarchiwizowany."
  },
  "history": {
    "title": "Historia odczytów",
    "date": "Data",
    "value": "Wartość",
    "consumption": "Zużycie",
    "unit": "Jednostka",
    "photo": "Zdjęcie",
    "notes": "Uwagi",
    "replacement": "Wymiana licznika",
    "noReadings": "Brak zarejestrowanych odczytów.",
    "viewPhoto": "Pokaż zdjęcie",
    "correction": "Korekta",
    "superseded": "Zastąpiony",
    "originalReading": "Oryginalny odczyt"
  },
  "tariffs": {
    "title": "Taryfy mediów",
    "addButton": "Dodaj taryfę",
    "emptyState": "Brak zdefiniowanych taryf. Dodaj taryfę, aby umożliwić obliczanie kosztów.",
    "utilityTypeLabel": "Typ medium",
    "pricePerUnitLabel": "Cena za jednostkę",
    "currencyLabel": "Waluta",
    "validFromLabel": "Obowiązuje od",
    "currentTariff": "Aktualna taryfa",
    "history": "Historia taryf",
    "validFrom": "Obowiązuje od {{ date }}",
    "validUntil": "Obowiązuje do {{ date }}",
    "noEndDate": "Aktywna (bez daty końcowej)",
    "addSuccess": "Taryfa dodana.",
    "supersededBy": "Zastąpiona {{ date }}"
  },
  "errors": {
    "duplicateReading": "Odczyt dla tej daty i godziny już istnieje.",
    "readingTooLow": "Wartość odczytu nie może być mniejsza niż poprzedni odczyt ({{ previousValue }}).",
    "activeAlreadyExists": "Aktywny licznik tego typu już istnieje dla tej nieruchomości.",
    "meterNotActive": "Ten licznik nie jest już aktywny.",
    "replacementFailed": "Wymiana licznika nie powiodła się. Sprawdź wartości odczytów.",
    "photoUploadFailed": "Przesyłanie zdjęcia nie powiodło się. Odczyt został zapisany bez zdjęcia.",
    "duplicateMeter": "Licznik o tym numerze seryjnym już istnieje."
  },
  "photo": {
    "uploadTitle": "Prześlij zdjęcie odczytu",
    "uploadButton": "Prześlij zdjęcie",
    "confirmButton": "Potwierdź przesyłanie",
    "viewButton": "Pokaż zdjęcie",
    "downloadUrl": "Pobierz zdjęcie",
    "uploadSuccess": "Zdjęcie przesłane i potwierdzone.",
    "noPhoto": "Brak zdjęcia"
  }
}
```

#### src/assets/i18n/pl/tenants.json

```json
{
  "list": {
    "title": "Najemcy",
    "addButton": "Dodaj najemcę",
    "emptyStateTitle": "Brak najemców",
    "emptyStateDescription": "Dodaj najemców, aby przypisywać ich do nieruchomości i tworzyć umowy.",
    "searchPlaceholder": "Szukaj po nazwisku lub e-mailu...",
    "count": "{ count, plural, =1 {1 najemca} =2 {{{ count }} najemców} =3 {{{ count }} najemców} =4 {{{ count }} najemców} other {{{ count }} najemców} }"
  },
  "form": {
    "createTitle": "Dodaj najemcę",
    "editTitle": "Edytuj najemcę",
    "firstNameLabel": "Imię",
    "firstNamePlaceholder": "Jan",
    "lastNameLabel": "Nazwisko",
    "lastNamePlaceholder": "Kowalski",
    "emailLabel": "Adres e-mail",
    "emailPlaceholder": "najemca@przyklad.pl",
    "phoneLabel": "Numer telefonu",
    "phonePlaceholder": "+48 123 456 789",
    "saveButton": "Zapisz najemcę",
    "createButton": "Dodaj najemcę",
    "createSuccess": "Najemca dodany.",
    "updateSuccess": "Najemca zaktualizowany.",
    "deleteSuccess": "Najemca usunięty.",
    "deleteConfirmTitle": "Usuń najemcę",
    "deleteConfirmMessage": "Czy na pewno chcesz usunąć {{ name }}?"
  },
  "detail": {
    "title": "Szczegóły najemcy",
    "editButton": "Edytuj",
    "currentProperty": "Aktualnie w",
    "notAssigned": "Nieprzypisany do żadnej nieruchomości",
    "occupancyHistory": "Historia najmu"
  },
  "occupancy": {
    "assignTitle": "Przypisz do nieruchomości",
    "propertyLabel": "Nieruchomość",
    "propertyPlaceholder": "Wybierz nieruchomość",
    "startDateLabel": "Data wprowadzenia",
    "endDateLabel": "Data wyprowadzenia",
    "currentlyOccupying": "Aktualnie mieszka w: {{ property }}",
    "history": "Historia najmu",
    "noHistory": "Brak historii najmu.",
    "assignButton": "Przypisz",
    "removeButton": "Usuń z nieruchomości",
    "removeTitle": "Usuń najemcę z nieruchomości",
    "removeMessage": "Spowoduje to zarejestrowanie daty wyprowadzenia jako dzisiaj. Czy jesteś pewny?",
    "endDateLabel2": "Data wyprowadzenia",
    "confirmRemoval": "Potwierdź wyprowadzenie",
    "assignSuccess": "Najemca przypisany do nieruchomości.",
    "removeSuccess": "Najemca usunięty z nieruchomości.",
    "period": "{{ start }} — {{ end }}",
    "periodOpen": "{{ start }} — do teraz",
    "moveIn": "Wprowadzenie",
    "moveOut": "Wyprowadzenie"
  },
  "errors": {
    "alreadyAssigned": "Ten najemca jest już przypisany do innej nieruchomości.",
    "occupancyOverlap": "Wybrany okres pokrywa się z istniejącym okresem najmu.",
    "tenantHasActiveOccupancy": "Ten najemca ma aktywny najem. Najpierw usuń go z bieżącej nieruchomości."
  }
}
```

#### src/assets/i18n/pl/contracts.json

```json
{
  "list": {
    "title": "Umowy",
    "addButton": "Dodaj umowę",
    "emptyStateTitle": "Brak umów",
    "emptyStateDescription": "Dodaj umowę, aby śledzić przychody z najmu dla tej nieruchomości.",
    "activeContracts": "Aktywne umowy",
    "expiredContracts": "Wygasłe umowy",
    "allContracts": "Wszystkie umowy",
    "count": "{ count, plural, =1 {1 umowa} =2 {{{ count }} umowy} =3 {{{ count }} umowy} =4 {{{ count }} umowy} other {{{ count }} umów} }"
  },
  "form": {
    "createTitle": "Utwórz umowę",
    "tenantLabel": "Najemca",
    "tenantPlaceholder": "Wybierz najemcę/najemców",
    "startDateLabel": "Data rozpoczęcia",
    "endDateLabel": "Data zakończenia",
    "noEndDateLabel": "Umowa bezterminowa (bez daty końcowej)",
    "monthlyAmountLabel": "Miesięczna kwota czynszu",
    "monthlyAmountPlaceholder": "0,00",
    "currencyLabel": "Waluta",
    "currencyPlaceholder": "Wybierz walutę",
    "uploadDocumentLabel": "Dokument umowy",
    "uploadDocumentDescription": "Prześlij plik PDF lub zdjęcie podpisanej umowy (maks. 25 MB).",
    "createButton": "Utwórz umowę",
    "createSuccess": "Umowa utworzona.",
    "currencyWarning": "Wszystkie umowy dla tej nieruchomości muszą być w tej samej walucie."
  },
  "detail": {
    "title": "Szczegóły umowy",
    "tenant": "Najemca",
    "tenants": "Najemcy",
    "period": "Okres",
    "monthlyIncome": "Miesięczny czynsz",
    "status": "Status",
    "document": "Dokument umowy",
    "createdAt": "Utworzona"
  },
  "status": {
    "ACTIVE": "Aktywna",
    "EXPIRED": "Wygasła",
    "TERMINATED": "Rozwiązana"
  },
  "document": {
    "upload": "Prześlij dokument",
    "download": "Pobierz dokument",
    "view": "Podgląd dokumentu",
    "noDocument": "Brak załączonego dokumentu",
    "uploadButton": "Prześlij umowę",
    "uploadSuccess": "Dokument przesłany.",
    "downloadFailed": "Nie udało się pobrać dokumentu."
  },
  "terminate": {
    "title": "Rozwiąż umowę",
    "description": "Podaj datę rozwiązania umowy. Umowa zostanie oznaczona jako rozwiązana i przestanie generować przychody po tej dacie.",
    "terminationDateLabel": "Data rozwiązania",
    "confirmButton": "Rozwiąż umowę",
    "confirmMessage": "Czy na pewno chcesz rozwiązać tę umowę z dniem {{ date }}? Tej operacji nie można cofnąć.",
    "success": "Umowa rozwiązana.",
    "reasonLabel": "Powód (opcjonalnie)",
    "reasonPlaceholder": "np. Porozumienie stron, wyprowadzka najemcy"
  },
  "errors": {
    "overlappingContract": "Umowa dla tego okresu już istnieje.",
    "invalidDates": "Data zakończenia musi być późniejsza niż data rozpoczęcia.",
    "notActive": "Ta umowa nie jest już aktywna.",
    "documentError": "Nie udało się przetworzyć dokumentu umowy.",
    "currencyMismatch": "Ta nieruchomość ma już umowy w innej walucie. Wszystkie umowy muszą być w tej samej walucie."
  },
  "income": {
    "label": "Miesięczny czynsz",
    "daily": "Stawka dzienna: {{ amount }}",
    "proRated": "Pro rata za {{ days }} dni: {{ amount }}"
  }
}
```

#### src/assets/i18n/pl/profitability.json

```json
{
  "title": "Rentowność",
  "subtitle": "Wyniki finansowe dla {{ property }}",
  "calculateButton": "Oblicz",
  "recalculateButton": "Przelicz",
  "exportPdf": "Eksportuj PDF",
  "exportCsv": "Eksportuj CSV",
  "comparison": "Porównaj okresy",
  "period": {
    "selectPeriod": "Wybierz okres",
    "from": "Od",
    "to": "Do",
    "lastMonth": "Ostatni miesiąc",
    "lastQuarter": "Ostatni kwartał",
    "lastYear": "Ostatni rok",
    "customRange": "Własny zakres",
    "apply": "Zastosuj"
  },
  "summary": {
    "title": "Podsumowanie",
    "grossProfit": "Zysk netto",
    "contractIncome": "Przychody z najmu",
    "utilityCosts": "Koszty mediów",
    "fixedCosts": "Koszty stałe",
    "totalCosts": "Koszty łącznie",
    "profitabilityRatio": "Wskaźnik rentowności",
    "profitPositive": "Zysk",
    "profitNegative": "Strata",
    "currency": "Waluta: {{ code }}"
  },
  "status": {
    "complete": "Obliczenia zakończone",
    "incompleteData": "Niekompletne dane — niektóre wartości mogą być niedostępne",
    "noReadings": "Brak odczytów liczników w tym okresie",
    "noContracts": "Brak aktywnych umów w tym okresie",
    "calculationError": "Błąd obliczeń",
    "tariffGap": "Ostrzeżenie: wykryto lukę taryfową dla {{ utilityType }} między {{ from }} a {{ to }}"
  },
  "stale": {
    "message": "Dane zmieniły się od ostatniego obliczenia. Wyniki mogą być nieaktualne.",
    "lastCalculated": "Ostatnie obliczenie: {{ date }}",
    "refreshButton": "Przelicz teraz"
  },
  "consumption": {
    "title": "Szczegółowe zużycie mediów",
    "utilityType": "Medium",
    "consumption": "Zużycie",
    "unit": "Jednostka",
    "unitPrice": "Cena jednostkowa",
    "totalCost": "Koszt łączny",
    "segments": "Segmenty",
    "noData": "Brak danych o zużyciu w tym okresie.",
    "tariffPeriod": "Okres taryfy: {{ from }} – {{ to }}",
    "interpolated": "Interpolowane"
  },
  "income": {
    "title": "Szczegółowe przychody",
    "contract": "Umowa",
    "tenant": "Najemca",
    "period": "Okres",
    "monthlyAmount": "Kwota miesięczna",
    "proRatedAmount": "Kwota pro rata",
    "days": "{{ days }} dni",
    "noContracts": "Brak przychodów z umów w tym okresie."
  },
  "fixedCosts": {
    "title": "Szczegółowe koszty stałe",
    "name": "Pozycja kosztowa",
    "period": "Okres",
    "monthly": "Kwota miesięczna",
    "proRated": "Kwota pro rata",
    "noData": "Brak kosztów stałych w tym okresie."
  },
  "noData": {
    "title": "Brak danych o rentowności",
    "description": "Do obliczenia rentowności potrzebny jest co najmniej jeden odczyt licznika, aktywna taryfa i umowa w wybranym okresie.",
    "addReadingsButton": "Dodaj odczyty",
    "addTariffButton": "Dodaj taryfę",
    "addContractButton": "Dodaj umowę"
  },
  "chart": {
    "title": "Rentowność miesięczna",
    "income": "Przychody",
    "costs": "Koszty",
    "profit": "Zysk netto",
    "monthly": "Widok miesięczny",
    "quarterly": "Widok kwartalny",
    "annual": "Widok roczny",
    "noChartData": "Niewystarczające dane do wyświetlenia wykresu.",
    "legend": {
      "income": "Przychody",
      "utilityCosts": "Koszty mediów",
      "fixedCosts": "Koszty stałe",
      "netProfit": "Zysk netto"
    }
  },
  "dataQuality": {
    "warnings": "Ostrzeżenia o jakości danych",
    "tariffGapDetected": "Luka taryfowa: brak taryfy dla {{ utilityType }} między {{ from }} a {{ to }}. Koszt w tym okresie wynosi zero.",
    "noReadings": "Brak odczytów dla {{ utilityType }} w tym okresie.",
    "interpolated": "Zużycie obliczone przez interpolację."
  },
  "snapshot": {
    "history": "Historia obliczeń",
    "calculatedAt": "Obliczono: {{ date }}",
    "period": "Okres: {{ from }} – {{ to }}",
    "delete": "Usuń snapshot",
    "deleteConfirm": "Usunąć ten snapshot? Następne żądanie wyzwoli nowe obliczenie.",
    "deleteSuccess": "Snapshot usunięty."
  }
}
```

#### src/assets/i18n/pl/notifications.json

```json
{
  "preferences": {
    "title": "Preferencje powiadomień",
    "subtitle": "Skonfiguruj sposób i czas otrzymywania powiadomień",
    "emailEnabled": "Włącz powiadomienia e-mail",
    "emailEnabledDescription": "Otrzymuj powiadomienia e-mail dla wszystkich włączonych typów",
    "leaseExpiryDays": "Ostrzeżenie o wygaśnięciu umowy (dni wcześniej)",
    "leaseExpiryDaysDescription": "Otrzymuj ostrzeżenie na tyle dni przed wygaśnięciem umowy",
    "meterReminderDay": "Dzień miesiąca — przypomnienie o odczycie",
    "meterReminderDayDescription": "Dzień miesiąca, w którym wysyłane jest przypomnienie o odczytach liczników (1–28)",
    "profitabilityReport": "Miesięczny raport rentowności",
    "profitabilityReportDescription": "Otrzymuj automatyczne miesięczne podsumowanie rentowności",
    "reportDay": "Dzień miesiąca — dostarczenie raportu",
    "reportDayDescription": "Dzień miesiąca, w którym wysyłany jest raport rentowności",
    "saveButton": "Zapisz preferencje",
    "saveSuccess": "Preferencje powiadomień zapisane."
  },
  "history": {
    "title": "Historia powiadomień",
    "subtitle": "Wszystkie powiadomienia wysłane na Twoje konto",
    "emptyStateTitle": "Brak powiadomień",
    "emptyStateDescription": "Powiadomienia, które otrzymasz, pojawią się tutaj.",
    "status": "Status",
    "sentAt": "Wysłano",
    "template": "Typ",
    "recipient": "Odbiorca",
    "subject": "Temat",
    "viewDetails": "Szczegóły"
  },
  "status": {
    "SENT": "Wysłane",
    "FAILED": "Nieudane",
    "PENDING": "Oczekujące",
    "SKIPPED": "Pominięte"
  },
  "templates": {
    "VERIFY_EMAIL": "Weryfikacja adresu e-mail",
    "PASSWORD_RESET": "Resetowanie hasła",
    "LEASE_EXPIRY_WARNING": "Ostrzeżenie o wygaśnięciu umowy",
    "METER_READING_REMINDER": "Przypomnienie o odczycie licznika",
    "PROFITABILITY_REPORT": "Miesięczny raport rentowności",
    "TOKEN_THEFT_DETECTED": "Alert bezpieczeństwa — podejrzane logowanie"
  },
  "languagePreference": {
    "title": "Język",
    "description": "Preferencja językowa jest zapisana na Twoim koncie i obowiązuje na wszystkich urządzeniach.",
    "changeSuccess": "Język zmieniony na {{ language }}.",
    "saving": "Zapisywanie preferencji..."
  }
}
```

#### src/assets/i18n/pl/admin.json

```json
{
  "title": "Administracja",
  "users": {
    "title": "Wszyscy użytkownicy",
    "searchPlaceholder": "Szukaj po nazwisku lub e-mailu...",
    "emailColumn": "E-mail",
    "nameColumn": "Imię i nazwisko",
    "rolesColumn": "Rola",
    "createdColumn": "Rejestracja",
    "propertiesColumn": "Nieruchomości",
    "statusColumn": "Status",
    "actionsColumn": "Akcje",
    "viewButton": "Szczegóły",
    "totalCount": "{{ count }} użytkowników",
    "detail": {
      "title": "Szczegóły użytkownika",
      "userId": "ID użytkownika",
      "email": "E-mail",
      "name": "Imię i nazwisko",
      "role": "Rola",
      "status": "Status",
      "createdAt": "Data rejestracji",
      "lastLogin": "Ostatnie logowanie",
      "properties": "Nieruchomości",
      "auditLog": "Dziennik zdarzeń"
    }
  },
  "properties": {
    "title": "Wszystkie nieruchomości",
    "ownerColumn": "Właściciel",
    "addressColumn": "Adres",
    "nameColumn": "Nazwa",
    "statusColumn": "Status",
    "createdColumn": "Utworzona",
    "metersColumn": "Liczniki",
    "totalCount": "{{ count }} nieruchomości"
  },
  "auditLog": {
    "title": "Dziennik zdarzeń",
    "subtitle": "Pełna historia wszystkich zdarzeń finansowych i bezpieczeństwa",
    "actionColumn": "Zdarzenie",
    "userColumn": "Użytkownik",
    "entityColumn": "Encja",
    "entityIdColumn": "ID encji",
    "dateColumn": "Data",
    "ipColumn": "Adres IP",
    "detailsColumn": "Szczegóły",
    "filterByAction": "Filtruj po zdarzeniu",
    "filterByUser": "Filtruj po użytkowniku",
    "filterByDate": "Zakres dat",
    "clearFilters": "Wyczyść filtry",
    "viewDetails": "Szczegóły",
    "beforeValues": "Przed",
    "afterValues": "Po",
    "noEntries": "Brak wpisów w dzienniku."
  },
  "actions": {
    "USER_REGISTERED": "Rejestracja użytkownika",
    "EMAIL_VERIFIED": "Weryfikacja e-maila",
    "LOGIN_SUCCESS": "Logowanie zakończone sukcesem",
    "LOGIN_FAILED": "Nieudane logowanie",
    "PASSWORD_RESET_REQUESTED": "Żądanie resetowania hasła",
    "PASSWORD_RESET_COMPLETED": "Resetowanie hasła zakończone",
    "REFRESH_TOKEN_ROTATED": "Token odświeżony",
    "TOKEN_FAMILY_REVOKED": "Rodzina tokenów unieważniona (wykryto kradzież)",
    "LOGOUT": "Wylogowanie",
    "LOGOUT_ALL": "Wylogowanie ze wszystkich urządzeń",
    "PROPERTY_CREATED": "Nieruchomość utworzona",
    "PROPERTY_UPDATED": "Nieruchomość zaktualizowana",
    "PROPERTY_DELETED": "Nieruchomość usunięta",
    "PROPERTY_ACCESSED_BY_ADMIN": "Nieruchomość przeglądana przez administratora",
    "METER_CREATED": "Licznik dodany",
    "METER_REPLACED": "Licznik wymieniony",
    "METER_READING_RECORDED": "Odczyt zarejestrowany",
    "TENANT_CREATED": "Najemca utworzony",
    "TENANT_ASSIGNED": "Najemca przypisany",
    "TENANT_REMOVED": "Najemca usunięty",
    "CONTRACT_CREATED": "Umowa utworzona",
    "CONTRACT_TERMINATED": "Umowa rozwiązana",
    "TARIFF_CREATED": "Taryfa utworzona",
    "FIXED_COST_CREATED": "Koszt stały utworzony",
    "FIXED_COST_CHANGED": "Koszt stały zmieniony",
    "PROFITABILITY_CALCULATED": "Rentowność obliczona",
    "ADMIN_USER_VIEWED": "Użytkownik przeglądany przez administratora",
    "ADMIN_PROPERTY_ACCESSED": "Nieruchomość przeglądana przez administratora",
    "ADMIN_RATE_LIMIT_RESET": "Limit żądań zresetowany przez administratora",
    "RATE_LIMIT_VIOLATED": "Przekroczenie limitu żądań",
    "UNAUTHORIZED_ACCESS_ATTEMPT": "Próba nieautoryzowanego dostępu"
  },
  "systemHealth": {
    "title": "Stan systemu",
    "database": "Baza danych",
    "redis": "Redis",
    "outbox": "Skrzynka nadawcza",
    "pendingEvents": "Zdarzenia oczekujące",
    "failedEvents": "Zdarzenia nieudane",
    "replayButton": "Odtwórz zdarzenie",
    "resetRateLimit": "Resetuj limit żądań",
    "bucketKeyLabel": "Klucz kubełka limitów",
    "status": {
      "UP": "Sprawny",
      "DOWN": "Niedostępny",
      "UNKNOWN": "Nieznany"
    },
    "replaySuccess": "Zdarzenie zostało dodane do kolejki odtwarzania.",
    "rateLimitResetSuccess": "Limit żądań zresetowany."
  },
  "outbox": {
    "title": "Zdarzenia skrzynki nadawczej",
    "eventId": "ID zdarzenia",
    "eventType": "Typ",
    "status": "Status",
    "createdAt": "Utworzone",
    "nextRetry": "Następna próba",
    "retryCount": "Próby",
    "replay": "Odtwórz"
  }
}
```

#### src/assets/i18n/pl/validation.json

```json
{
  "required": "To pole jest wymagane.",
  "email": "Podaj prawidłowy adres e-mail.",
  "minlength": "Wymagane minimum {{ requiredLength }} znaków.",
  "maxlength": "Dozwolone maksymalnie {{ requiredLength }} znaków.",
  "min": "Wartość musi wynosić co najmniej {{ min }}.",
  "max": "Wartość nie może przekraczać {{ max }}.",
  "pattern": "Wprowadzona wartość nie jest zgodna z wymaganym formatem.",
  "passwordMismatch": "Hasła nie są zgodne.",
  "passwordStrength": "Hasło musi mieć co najmniej 8 znaków i zawierać litery oraz cyfry.",
  "dateRange": "Data zakończenia musi być późniejsza niż data rozpoczęcia.",
  "futureDate": "Data musi być w przyszłości.",
  "pastOrToday": "Data nie może być w przyszłości.",
  "readingValue": "Wartość odczytu nie może być mniejsza niż poprzedni odczyt ({{ previousValue }}).",
  "maxPeriodDays": "Okres nie może przekraczać {{ maxDays }} dni.",
  "invalidDate": "Podaj prawidłową datę.",
  "positiveNumber": "Wartość musi być liczbą dodatnią.",
  "nonNegativeNumber": "Wartość musi być równa zero lub większa.",
  "currencyCode": "Podaj prawidłowy 3-literowy kod waluty (np. PLN, EUR, USD).",
  "serialNumberFormat": "Numer seryjny może zawierać tylko litery, cyfry i myślniki.",
  "dayOfMonth": "Dzień musi być liczbą od 1 do 28.",
  "fileSize": "Rozmiar pliku nie może przekraczać {{ maxSize }} MB.",
  "fileType": "Dozwolone są tylko następujące typy plików: {{ allowedTypes }}."
}
```

---

## Part 5 — Sprint Plan F1–F8 {#part-5}

Each sprint is 2 weeks. Sprints F1–F5 deliver the MVP milestone. F6–F8 complete reporting, admin, and quality.

---

### Sprint F1 — Project Setup + Auth Pages

**Goal:** Working Angular application with full i18n foundation, all auth pages functional in both PL and EN, Docker build passing.

**Pages/components:**
- LoginComponent, RegisterComponent, RegisterSuccessComponent
- VerifyEmailComponent, ForgotPasswordComponent, ResetPasswordComponent
- AuthLayoutComponent, LanguageSwitcherComponent (public placement)

**Angular services + files created:**
- `LanguageService` — complete implementation (signals, initLanguage, setLanguage, formatCurrency)
- `AuthService` — login, register, refresh, logout, logoutAll, forgotPassword, resetPassword, verifyEmail
- `TokenService` — accessToken/refreshToken storage (sessionStorage + localStorage separation)
- `ErrorTranslationService` — full error code map
- `TranslocoHttpLoader` — loads `/assets/i18n/{lang}/{scope}.json`
- `app.config.ts` — provideTransloco, provideAppInitializer (×2)
- `authInterceptor`, `tokenRefreshInterceptor`, `correlationIdInterceptor`, `errorInterceptor`, `loadingInterceptor`
- `authGuard`, `adminGuard`
- `TranslatedDatePipe`, `TranslatedCurrencyPipe`, `TranslatedNumberPipe`
- `TranslatedValidationErrorsPipe`

**Translation files created:** `en/common.json`, `en/auth.json`, `en/validation.json`, `pl/common.json`, `pl/auth.json`, `pl/validation.json`

**Unit tests (Jest):**
- `LanguageService`: initLanguage uses stored lang when unauthenticated; uses DEFAULT when nothing stored; setLanguage updates signal; setLanguage calls translocoService.setActiveLang; setLanguage saves to localStorage; setLanguage does NOT call PUT preferences when unauthenticated; unsupported code falls back to 'en'
- `AuthService`: login stores tokens; refresh retries with new token; logout clears storage
- `ErrorTranslationService`: maps all backend error codes; unknown code returns generic key
- `TranslatedDatePipe`: Polish date format; English date format; null returns empty string
- `TranslatedCurrencyPipe`: Polish format 1 234,56 zł; English format $1,234.56; zero formatted correctly

**Playwright E2E tests:**
- App loads with Polish text by default
- LanguageSwitcher visible on /auth/login
- Switch to English: all visible text changes
- Login with valid credentials → redirected to /dashboard
- Login with invalid credentials → error message in Polish
- Switch to English before login → error message in English
- Register → success page in correct language
- Verify email with valid token → success in correct language
- Forgot password → success message regardless of email existence

**i18n verification:**
- `ng build` passes for both configurations
- All transloco keys referenced in templates exist in both EN and PL files (lint script)
- No hardcoded strings found in any component (grep assertion in CI)

**Docker:**
- `Dockerfile` — multi-stage: `node:20-alpine` build + `nginx:alpine` serve
- `nginx.conf` — gzip, SPA fallback, `/api/` proxy to `backend:8080`
- `docker-compose.yml` updated with `frontend` service
- `env.js` template for runtime environment injection

**Definition of Done:**
- All auth pages render correctly in PL and EN
- Language switch works on login page without page reload
- `ng test --coverage` >= 80% for all core/i18n files
- Docker image builds and `docker-compose up` serves the frontend
- Zero TypeScript strict-mode errors

---

### Sprint F2 — Layout + Dashboard + Properties

**Goal:** Authenticated shell with navigation, dashboard summary, and complete property CRUD in both languages.

**Pages/components:**
- MainLayoutComponent (header + sidebar + router-outlet)
- HeaderComponent with LanguageSwitcherComponent (authenticated)
- SidebarComponent with NavItemComponent
- DashboardComponent — summary cards (property count, pending readings, last profit)
- PropertyListComponent — paginated + search
- PropertyCardComponent (dumb)
- PropertyFormComponent — create + edit
- PropertyDetailComponent — tabbed shell (meters/tenants/contracts/etc. tabs render empty-state placeholders)
- PropertyDeleteDialogComponent
- EmptyStateComponent (shared), PageHeaderComponent (shared), SkeletonLoaderComponent (shared)

**Services created:**
- `PropertyService` — list, get, create, update, softDelete
- `NotificationPreferencesService` — getPreferences, updatePreferences, updateLanguage
- `PropertyStore` (NgRx SignalStore)
- `SnackbarService`
- `LoadingService`

**Translation files:** `en/properties.json`, `pl/properties.json`

**Unit tests:**
- `PropertyService`: create calls POST /properties; list calls GET with pagination; softDelete sends DELETE; 409 response handled
- `PropertyStore`: selectedProperty signal updates correctly; isLoading resets after error
- `PropertyFormComponent`: form is invalid when name is empty; form submits correctly

**E2E tests:**
- Create property in Polish → verify name appears in list
- Switch to English → property list header in English, property name unchanged
- Edit property → success snackbar in current language
- Attempt delete with active meters → 409 error message displayed
- Dashboard shows zero-state for new user

**Definition of Done:**
- Dashboard loads in < 1s on localhost
- Property CRUD fully functional
- Pagination works (page, size params sent correctly)
- Language switcher in header switches entire page

---

### Sprint F3 — Meter Management + Tariffs

**Goal:** Complete meter lifecycle — add, read, replace, photo upload. Tariff management. All in both languages.

**Pages/components:**
- MeterListComponent — grouped by active/replaced
- MeterCardComponent (dumb)
- MeterFormComponent — utilityType, serialNumber, unitOfMeasure, installDate, initialReading
- MeterDetailComponent — tabbed: readings + replacements + tariffs
- ReadingFormComponent — value, date, notes + optional photo upload
- ReadingHistoryComponent — paginated table
- ReadingRowComponent (dumb)
- MeterReplacementFormComponent — dual-reading form
- TariffListComponent
- TariffFormComponent
- FileUploadComponent (shared) — drag-drop + pre-signed URL flow + S3 PUT + confirm
- StatusBadgeComponent (shared)

**Services created:**
- `MeterService` — list, get, add, replace
- `MeterReadingService` — list, record, getUploadUrl, confirmUpload
- `TariffService` — list, add
- `ReadingPhotoService` — getUploadUrl, upload to S3, confirm

**Translation files:** `en/meters.json`, `pl/meters.json`

**Unit tests:**
- `MeterService`: addMeter posts correct body; replaceMeter posts replacement request
- `MeterReadingService`: recordReading posts to correct endpoint; readingTooLow error mapped correctly
- `ReadingFormComponent`: form invalid when value < previous; photo upload flow completes; submitButton disabled during upload
- `LanguageService.setLanguage`: calls TranslocoService.setActiveLang with correct code (unit test)
- `FileUploadComponent`: fires presign request; uploads to S3 with PUT; sends confirm on success

**E2E tests:**
- Add meter in English → switch to Polish → meter type label shows Polish translation
- Record reading with photo → photo preview shown → confirm → success
- Record reading with value less than previous → error message in current language
- Replace meter → old meter shows REPLACED status; new meter shows ACTIVE
- Add tariff → appears in tariff history list

**Definition of Done:**
- Photo upload full flow tested (MinIO in local docker-compose)
- All utility type labels correct in PL (Energia elektryczna, Gaz, Woda, Ciepło)
- Reading value decrease shows correct translated error

---

### Sprint F4 — Tenant + Contract Management

**Goal:** Full tenant lifecycle and contract management with document upload. Both languages.

**Pages/components:**
- TenantListComponent — global list
- TenantFormComponent — firstName, lastName, email, phone
- TenantDetailComponent — current property + occupancy history
- OccupancyAssignComponent — assign tenant to property with startDate
- OccupancyRemoveDialogComponent — record endDate
- ContractListComponent — per-property
- ContractFormComponent — tenantIds[], monthlyAmount, currency, dates, optional document
- ContractDetailComponent — status, income, document download link
- ContractTerminateDialogComponent — terminationDate input
- ConfirmationDialogComponent (shared, reused)

**Services created:**
- `TenantService` — list, get, create, update, delete
- `OccupancyService` — assign, remove, listByProperty
- `ContractService` — list, get, create, terminate, getDocumentDownloadUrl

**Translation files:** `en/tenants.json`, `pl/tenants.json`, `en/contracts.json`, `pl/contracts.json`

**Unit tests:**
- `TenantService`: create sends correct body; alreadyAssigned error mapped to correct translation key
- `ContractService`: terminate sends terminationDate; currencyMismatch error shown correctly
- `ContractFormComponent`: endDate optional when noEndDate checked; currencyLabel shows PLN by default

**E2E tests:**
- Create tenant → assign to property → occupancy appears in property detail
- Create contract in Polish → contract list shows correct amount formatted (1 234,56 zł)
- Switch to English → contract amount reformatted ($1,234.56)
- Terminate contract → status changes to Terminated/Rozwiązana in respective language
- Upload contract document → download link appears → download succeeds

**Definition of Done:**
- Currency display correct in both languages (comma vs period decimal)
- Contract document upload and download works end-to-end
- 409 conflict on overlapping contract shown with translated message

---

### Sprint F5 — Fixed Costs + Profitability (MVP Milestone)

**Goal:** Fixed cost management + complete profitability dashboard. MVP feature-complete. Both languages.

**Pages/components:**
- FixedCostListComponent — per-property
- FixedCostFormComponent — name, category, amountPerMonth, currency, validFrom
- ProfitabilityDashboardComponent — date range picker, summary cards, chart, breakdown tables, stale banner
- ProfitabilityChartComponent (dumb — @Input() data, ECharts bar chart)
- ConsumptionBreakdownComponent (dumb)
- FixedCostBreakdownComponent (dumb)
- IncomeBreakdownComponent (dumb)
- StaleBannerComponent (dumb)
- DataQualityWarningsComponent (dumb)
- DateRangePickerComponent (shared)
- CurrencyDisplayComponent (shared — uses TranslatedCurrencyPipe)

**Services created:**
- `FixedCostService` — list, create, update, delete
- `ProfitabilityService` — calculate (GET /reports/profitability), getPdf, getComparison, deleteSnapshot

**Translation files:** `en/profitability.json`, `pl/profitability.json`

**Unit tests:**
- `TranslatedCurrencyPipe`: Polish 1 234,56 zł; English $1,234.56; zero correctly formatted in both
- `TranslatedDatePipe`: 2024-11-15 → "15.11.2024" in Polish; "11/15/2024" in English
- `ProfitabilityDashboardComponent`: stale banner visible when isStale=true; recalculate button triggers service call; no-data state shown when result is null
- `FixedCostService`: create sends correct body; update sends amended period

**E2E tests:**
- Navigate to profitability → select last month → summary cards display
- All monetary values formatted as 1 234,56 zł in Polish
- Switch to English → same values formatted as $1,234.56
- All dates in summary formatted as DD.MM.YYYY in Polish, MM/DD/YYYY in English
- Stale banner appears after recording a new reading → recalculate button works
- Export PDF → file downloads with correct filename
- Tariff gap warning displayed in profitability when tariff gap exists

**MVP Definition of Done:**
- All 8 core features functional (auth, properties, meters, readings, tenants, contracts, fixed costs, profitability)
- All text in application uses translation keys — zero hardcoded strings (automated check)
- Both PL and EN verified by manual QA on all pages
- `ng build --configuration=production` passes with zero errors
- Docker image built and pushed to registry
- All E2E tests from F1–F5 pass in CI

---

### Sprint F6 — Reports + Notifications

**Goal:** CSV/PDF report generation, async report polling, notification preferences and history.

**Pages/components:**
- ReportHubComponent — navigation to report types
- CsvDownloadFormComponent — propertyId, from, to date pickers
- AsyncReportStatusComponent — polling with status display, download link when complete
- NotificationPreferencesComponent — all preference fields with validation
- NotificationHistoryComponent — paginated list with status chips

**Services created:**
- `ReportService` — downloadCsv, downloadPdf, requestAsync, pollStatus (with interval polling)
- `NotificationHistoryService` — list

**Translation files:** `en/notifications.json`, `pl/notifications.json`

**Unit tests:**
- `ReportService`: downloadCsv sets correct Content-Type; async report returns requestId; pollStatus polls until COMPLETE
- `NotificationPreferencesComponent`: dayOfMonth validates 1–28; save triggers PUT request; success snackbar in current language

**E2E tests:**
- Download CSV → file saved with correct filename containing property ID and date range
- Async PDF report → status transitions from PENDING to COMPLETE → download link appears
- Update notification preferences → success message in current language
- Notification history shows correct template labels in both PL and EN

**Definition of Done:**
- CSV download works in both Chrome and Firefox (E2E)
- Async report polling terminates correctly on COMPLETE and FAILED
- Notification template names translated in both languages

---

### Sprint F7 — Settings + Admin Panel

**Goal:** Language settings page, profile settings, full admin panel with audit log.

**Pages/components:**
- ProfileSettingsComponent — display name (read-only; backend returns from JWT claims)
- LanguageSettingsComponent — language selection cards with flags, active highlight
- AdminUserListComponent — paginated, searchable
- AdminUserDetailComponent — user info + audit log sub-list
- AdminPropertyListComponent — all properties with owner column
- AdminAuditLogComponent — filterable by AuditAction, user, date range; paginated
- AdminSystemHealthComponent — health indicators + outbox events + replay button

**Services created:**
- `AdminService` — getUsers, getUserDetail, getUserAuditLog, getProperties, getAuditLog, replayEvent, resetRateLimit, getSystemHealth

**Translation files:** `en/admin.json`, `pl/admin.json`

**Unit tests:**
- `LanguageSettingsComponent`: clicking a language card calls setLanguage; active card highlighted; snackbar appears in NEW language after switch
- `AdminService`: getAuditLog passes action filter as query params; replayEvent sends POST to correct endpoint
- `AdminAuditLogComponent`: AuditAction filter chips render all 30 actions translated; clear filters resets list

**E2E tests:**
- Language settings page → select English → all page text changes to English → snackbar in English
- Language preference persists after logout and login (read from backend preferences)
- Admin views user list → pagination works
- Admin filters audit log by METER_READING_RECORDED → only matching entries shown
- Admin replays failed event → success snackbar

**Definition of Done:**
- Language preference saved to backend and restored after new login
- All 30 AuditAction enum values translated in both PL and EN
- Admin panel read-only (no write operations for ADMIN in V1)

---

### Sprint F8 — Polish + Performance + Accessibility

**Goal:** PWA, performance optimisation, accessibility, dark mode, skeleton states, error boundaries.

**Work items:**

**PWA:**
- `@angular/service-worker` configured with cache strategy: network-first for API, cache-first for assets
- `manifest.webmanifest` with PMS name, icons, theme colour
- Offline page component

**Bundle optimisation:**
- `ng build --stats-json` → `webpack-bundle-analyzer` analysis
- Lazy loading verified for all feature routes (each < 150 KB initial chunk)
- `@transloco/optimize` plugin for dead-key removal
- `date-fns` tree-shaking verified (only pl and en-US locales included)

**Accessibility:**
- All interactive elements keyboard-navigable (Tab order correct)
- All icon buttons have `aria-label` using translation key
- Color contrast meets WCAG AA (4.5:1 ratio) in both light and dark modes
- `aria-live` region announces language change: "Language changed to English"
- All form fields have associated `<label>` elements
- MatTable has `aria-label` on all columns
- Focus management on dialog open/close

**Dark mode:**
- Angular Material M3 system colors with CSS custom properties
- `prefers-color-scheme` media query supported
- User preference stored in localStorage `pms_theme`

**Skeleton loading:**
- SkeletonLoaderComponent used in: PropertyListComponent, MeterListComponent, ReadingHistoryComponent, ProfitabilityDashboardComponent, AdminAuditLogComponent
- No blank-screen flash on initial load

**Error boundaries:**
- Each feature module has an `ErrorStateComponent` fallback
- Route-level error handling: unhandled navigation errors show ErrorStateComponent with retry

**Performance targets (Core Web Vitals on localhost + docker):**
- LCP < 2.5s — achieved by preloading critical CSS + skeleton states
- FID < 100ms — achieved by lazy loading all feature routes
- CLS < 0.1 — achieved by skeleton placeholders preventing layout shift

**i18n accessibility test:**
- Screen reader (NVDA on Windows, VoiceOver on Mac) announces language change
- All error messages read aloud in correct language

**Definition of Done:**
- Lighthouse score >= 90 for Performance, Accessibility, Best Practices
- Zero WCAG AA violations (axe-core automated check in CI)
- PWA installable (Chrome "Add to Home Screen" works)
- All E2E tests from F1–F7 still pass

---

## Part 6 — Technical Diagrams {#part-6}

### Diagram 1 — Frontend Module Dependency Graph

```mermaid
graph TD
    AppComponent --> MainLayout
    AppComponent --> AuthLayout

    MainLayout --> Dashboard
    MainLayout --> Properties
    MainLayout --> Tenants
    MainLayout --> Contracts
    MainLayout --> Reports
    MainLayout --> Notifications
    MainLayout --> Settings
    MainLayout --> Admin

    Properties --> Meters
    Properties --> FixedCosts
    Properties --> Tariffs
    Properties --> Profitability

    Dashboard --> PropertyService
    Properties --> PropertyService
    Meters --> MeterService
    Meters --> MeterReadingService
    Tariffs --> TariffService
    FixedCosts --> FixedCostService
    Tenants --> TenantService
    Tenants --> OccupancyService
    Contracts --> ContractService
    Profitability --> ProfitabilityService
    Reports --> ReportService
    Notifications --> NotificationPreferencesService
    Admin --> AdminService

    PropertyService --> HttpClient
    MeterService --> HttpClient
    MeterReadingService --> HttpClient
    TariffService --> HttpClient
    FixedCostService --> HttpClient
    TenantService --> HttpClient
    OccupancyService --> HttpClient
    ContractService --> HttpClient
    ProfitabilityService --> HttpClient
    ReportService --> HttpClient
    NotificationPreferencesService --> HttpClient
    AdminService --> HttpClient

    HttpClient --> authInterceptor
    HttpClient --> tokenRefreshInterceptor
    HttpClient --> correlationIdInterceptor
    HttpClient --> errorInterceptor
    HttpClient --> loadingInterceptor

    correlationIdInterceptor --> LanguageService

    LanguageService --> TranslocoService
    LanguageService --> NotificationPreferencesService

    subgraph Core
        AuthService
        TokenService
        LanguageService
        ErrorTranslationService
    end

    subgraph Shared
        TranslatedDatePipe
        TranslatedCurrencyPipe
        TranslatedNumberPipe
        TranslatedValidationErrorsPipe
        LanguageSwitcherComponent
        FileUploadComponent
    end

    LanguageService --> TranslatedDatePipe
    LanguageService --> TranslatedCurrencyPipe
    LanguageService --> TranslatedNumberPipe
```

---

### Diagram 2 — Language Initialization Flow (APP_INITIALIZER)

```mermaid
sequenceDiagram
    participant Browser
    participant AppInitializer
    participant AuthService
    participant LanguageService
    participant NotificationPreferencesService
    participant TranslocoService
    participant LocalStorage

    Browser->>AppInitializer: Angular bootstrap
    AppInitializer->>AuthService: restoreSession()
    AuthService->>LocalStorage: read accessToken
    alt Token exists and not expired
        AuthService-->>AppInitializer: session restored, user authenticated
    else Token expired
        AuthService->>AuthService: POST /auth/refresh
        AuthService-->>AppInitializer: session restored or cleared
    end

    AppInitializer->>LanguageService: initLanguage()

    alt User is authenticated
        LanguageService->>NotificationPreferencesService: GET /api/v1/notifications/preferences
        NotificationPreferencesService-->>LanguageService: { language: "pl", ... }
        LanguageService->>LanguageService: resolved code = "pl"
    else Not authenticated
        LanguageService->>LocalStorage: read "pms_language"
        alt Key exists
            LocalStorage-->>LanguageService: "en"
            LanguageService->>LanguageService: resolved code = "en"
        else Key missing
            LanguageService->>LanguageService: resolved code = "pl" (DEFAULT)
        end
    end

    LanguageService->>TranslocoService: load("pl") — HTTP GET /assets/i18n/pl/common.json etc.
    TranslocoService-->>LanguageService: translations loaded
    LanguageService->>TranslocoService: setActiveLang("pl")
    LanguageService->>LanguageService: currentLanguage.set(pl)
    LanguageService->>Browser: document.documentElement.lang = "pl"
    LanguageService-->>AppInitializer: initLanguage() complete

    AppInitializer-->>Browser: App renders in correct language
```

---

### Diagram 3 — Language Switch Flow (Runtime)

```mermaid
sequenceDiagram
    participant User
    participant LanguageSwitcher
    participant LanguageService
    participant TranslocoService
    participant LocalStorage
    participant Backend
    participant AllComponents

    User->>LanguageSwitcher: clicks "English"
    LanguageSwitcher->>LanguageService: setLanguage("en")
    LanguageService->>LanguageService: isLoading.set(true)

    alt Translation file not cached
        LanguageService->>TranslocoService: load("en")
        TranslocoService->>TranslocoService: GET /assets/i18n/en/common.json
        TranslocoService->>TranslocoService: GET /assets/i18n/en/properties.json
        TranslocoService->>TranslocoService: (lazy scopes loaded on demand)
        TranslocoService-->>LanguageService: loaded
    else Already cached
        TranslocoService-->>LanguageService: from cache (instant)
    end

    LanguageService->>TranslocoService: setActiveLang("en")
    TranslocoService->>AllComponents: reRenderOnLangChange fires
    AllComponents->>AllComponents: all transloco pipes re-evaluate
    AllComponents-->>User: page text changes to English

    LanguageService->>LanguageService: currentLanguage.set(en)
    LanguageService->>LocalStorage: set "pms_language" = "en"
    LanguageService->>LanguageService: isLoading.set(false)
    LanguageService->>LanguageService: document.documentElement.lang = "en"

    alt User is authenticated
        LanguageService->>Backend: PUT /api/v1/notifications/preferences { language: "en" }
        Note over LanguageService,Backend: fire-and-forget — UI does not wait
        Backend-->>LanguageService: 200 OK (async)
    end

    LanguageService-->>LanguageSwitcher: Observable<void> completes
    LanguageSwitcher->>User: shows snackbar "Language changed to English" (in English)
```

---

### Diagram 4 — Auth Flow with Language

```mermaid
sequenceDiagram
    participant User
    participant LoginComponent
    participant AuthService
    participant LanguageService
    participant NotificationPreferencesService
    participant Router

    User->>LoginComponent: enters email + password
    LoginComponent->>AuthService: login(email, password)
    AuthService->>AuthService: POST /api/v1/auth/login
    AuthService-->>LoginComponent: { accessToken, refreshToken }
    AuthService->>AuthService: store tokens, populate AuthStore.user

    LoginComponent->>LanguageService: initLanguage() (re-run post-login)
    LanguageService->>NotificationPreferencesService: GET /api/v1/notifications/preferences
    NotificationPreferencesService-->>LanguageService: { language: "en", ... }

    alt User's preference differs from current language
        LanguageService->>LanguageService: setLanguage("en")
        LanguageService->>LanguageService: UI re-renders in English
    else Same language already active
        LanguageService->>LanguageService: no-op
    end

    LoginComponent->>Router: navigate to returnUrl or /dashboard
    Router-->>User: /dashboard rendered in user's preferred language
```

---

### Diagram 5 — File Upload Flow (Reading Photo)

```mermaid
sequenceDiagram
    participant User
    participant ReadingFormComponent
    participant FileUploadComponent
    participant ReadingPhotoService
    participant Backend
    participant S3

    User->>ReadingFormComponent: clicks "Upload photo"
    ReadingFormComponent->>FileUploadComponent: opens file picker
    User->>FileUploadComponent: selects image file (< 10 MB)
    FileUploadComponent->>FileUploadComponent: validates size and MIME type
    FileUploadComponent->>ReadingPhotoService: getUploadUrl(propertyId, meterId, readingId, mimeType, sizeBytes)
    ReadingPhotoService->>Backend: GET /api/v1/properties/{p}/meters/{m}/readings/{r}/photos/upload-url
    Backend-->>ReadingPhotoService: { photoId, presignedPutUrl, expiresAt }
    ReadingPhotoService-->>FileUploadComponent: { photoId, presignedPutUrl }

    FileUploadComponent->>FileUploadComponent: shows progress bar
    FileUploadComponent->>S3: PUT presignedPutUrl (file bytes, Content-Type header)
    Note over FileUploadComponent,S3: Direct upload — no backend involved
    S3-->>FileUploadComponent: 200 OK

    FileUploadComponent->>ReadingPhotoService: confirmUpload(propertyId, meterId, readingId, photoId)
    ReadingPhotoService->>Backend: POST /api/v1/properties/{p}/meters/{m}/readings/{r}/photos/confirm
    Backend-->>ReadingPhotoService: StoredFileSummary { photoId, status: CONFIRMED }
    ReadingPhotoService-->>FileUploadComponent: confirmed
    FileUploadComponent-->>ReadingFormComponent: photoId = "abc-123"
    ReadingFormComponent->>ReadingFormComponent: form value includes photoId for submission
```

---

### Diagram 6 — Profitability Page Data Flow

```mermaid
flowchart TD
    A[User navigates to /properties/:id/profitability] --> B[Route activated]
    B --> C[ProfitabilityDashboardComponent initializes]
    C --> D{Date range selected?}
    D -- No --> E[Show DateRangePicker\nDefault: last month]
    D -- Yes --> F[ProfitabilityService.calculate\nGET /reports/profitability?from=...&to=...]
    F --> G{HTTP response}
    G -- 200 with result --> H{isStale flag?}
    G -- 404 or empty --> I[Show NoDataComponent\nwith add readings/tariff/contract CTAs]
    G -- 500 --> J[Show ErrorStateComponent with retry button]
    H -- isStale = true --> K[Show StaleBannerComponent\n'Data changed — results may be outdated']
    H -- isStale = false --> L[Render ProfitabilityChartComponent\nRender ConsumptionBreakdownComponent\nRender IncomeBreakdownComponent\nRender FixedCostBreakdownComponent]
    K --> L
    L --> M{dataQuality.warnings?}
    M -- warnings exist --> N[Show DataQualityWarningsComponent\nwith tariff gap details]
    M -- no warnings --> O[Clean result displayed]
    N --> O
    O --> P[User clicks Recalculate]
    P --> Q[DELETE /profitability/snapshots/:id\nthen GET /reports/profitability again]
    Q --> F
```

---

### Diagram 7 — i18n Architecture Overview

```mermaid
graph TD
    subgraph Assets
        EN_COMMON[/assets/i18n/en/common.json/]
        EN_AUTH[/assets/i18n/en/auth.json/]
        EN_OTHERS[/assets/i18n/en/*.json/]
        PL_COMMON[/assets/i18n/pl/common.json/]
        PL_AUTH[/assets/i18n/pl/auth.json/]
        PL_OTHERS[/assets/i18n/pl/*.json/]
    end

    subgraph Core_i18n [Core i18n Layer]
        TranslocoHttpLoader
        TranslocoService
        LanguageService
        ErrorTranslationService
    end

    subgraph Pipes
        TranslatedDatePipe
        TranslatedCurrencyPipe
        TranslatedNumberPipe
        TranslatedValidationErrorsPipe
    end

    subgraph Components
        LanguageSwitcherComponent
        AllFeatureComponents[All Feature Components\nuse transloco pipe]
        FormComponents[Form Components\nuse TranslatedValidationErrorsPipe]
    end

    subgraph Interceptors
        correlationIdInterceptor
    end

    subgraph AppInit [APP_INITIALIZER]
        LangInit[LanguageService.initLanguage]
        AuthInit[AuthService.restoreSession]
    end

    EN_COMMON --> TranslocoHttpLoader
    EN_AUTH --> TranslocoHttpLoader
    EN_OTHERS --> TranslocoHttpLoader
    PL_COMMON --> TranslocoHttpLoader
    PL_AUTH --> TranslocoHttpLoader
    PL_OTHERS --> TranslocoHttpLoader

    TranslocoHttpLoader --> TranslocoService
    TranslocoService --> LanguageService
    LanguageService --> TranslatedDatePipe
    LanguageService --> TranslatedCurrencyPipe
    LanguageService --> TranslatedNumberPipe
    TranslocoService --> TranslatedValidationErrorsPipe
    TranslocoService --> ErrorTranslationService
    LanguageService --> LanguageSwitcherComponent
    TranslocoService --> AllFeatureComponents
    TranslatedValidationErrorsPipe --> FormComponents
    LanguageService --> correlationIdInterceptor
    LangInit --> LanguageService
    AuthInit --> LanguageService
```

---

## Part 7 — Docker + Backend Integration {#part-7}

### 7.1 Dockerfile (Multi-stage)

```dockerfile
# Stage 1 — Build
FROM node:20-alpine AS builder

WORKDIR /app

# Copy dependency manifests first for layer caching
COPY package.json package-lock.json ./
RUN npm ci --prefer-offline

# Copy source
COPY . .

# Generate runtime environment placeholder (replaced at container start)
RUN echo 'window.__env = {};' > src/assets/env.js

# Build production bundle
RUN npx ng build --configuration=production --output-path=dist/pms-frontend

# Stage 2 — Serve
FROM nginx:1.25-alpine

# Copy built assets
COPY --from=builder /app/dist/pms-frontend/browser /usr/share/nginx/html

# Copy nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy env.js template and startup script
COPY env.js.template /etc/nginx/env.js.template
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

EXPOSE 80

ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["nginx", "-g", "daemon off;"]
```

### 7.2 nginx.conf

```nginx
server {
    listen 80;
    server_name _;
    root /usr/share/nginx/html;
    index index.html;

    # Gzip compression
    gzip on;
    gzip_vary on;
    gzip_min_length 1000;
    gzip_types
        text/plain text/css text/javascript application/javascript
        application/json application/xml image/svg+xml;

    # Security headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; connect-src 'self' https:;" always;

    # Cache static assets aggressively (hashed filenames)
    location ~* \.(js|css|woff2?|ttf|eot|ico|png|jpg|jpeg|svg)$ {
        expires 1y;
        add_header Cache-Control "public, immutable";
    }

    # Never cache index.html or env.js
    location ~* (index\.html|env\.js)$ {
        expires -1;
        add_header Cache-Control "no-cache, no-store, must-revalidate";
    }

    # Never cache translation files (allow hot-swap)
    location /assets/i18n/ {
        expires -1;
        add_header Cache-Control "no-cache";
    }

    # Proxy API requests to backend
    location /api/ {
        proxy_pass http://backend:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 60s;
        proxy_connect_timeout 10s;
    }

    # SPA fallback — all non-asset routes serve index.html
    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

### 7.3 docker-entrypoint.sh (Runtime Environment Injection)

```bash
#!/bin/sh
set -e

# Inject runtime environment variables into env.js
envsubst < /etc/nginx/env.js.template > /usr/share/nginx/html/assets/env.js

echo "Environment injected:"
echo "  API_URL=${API_URL:-/api}"
echo "  DEFAULT_LANGUAGE=${DEFAULT_LANGUAGE:-pl}"

exec "$@"
```

### 7.4 env.js.template

```javascript
window.__env = {
  API_URL: "${API_URL:-/api}",
  DEFAULT_LANGUAGE: "${DEFAULT_LANGUAGE:-pl}",
  VERSION: "${APP_VERSION:-dev}"
};
```

### 7.5 src/assets/env.js (loaded in index.html before main bundle)

```html
<!-- In index.html <head> — loaded synchronously before Angular bootstraps -->
<script src="assets/env.js"></script>
```

### 7.6 environment.ts (reads from window.__env at runtime)

```typescript
// src/environments/environment.ts
declare global {
  interface Window {
    __env: { API_URL?: string; DEFAULT_LANGUAGE?: string; VERSION?: string };
  }
}

export const environment = {
  production: false,
  apiUrl: window.__env?.API_URL ?? '/api',
  defaultLanguage: window.__env?.DEFAULT_LANGUAGE ?? 'pl',
  version: window.__env?.VERSION ?? 'dev',
};
```

### 7.7 docker-compose.yml (frontend service added)

```yaml
services:
  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
    ports:
      - "4200:80"
    environment:
      API_URL: /api
      DEFAULT_LANGUAGE: pl
      APP_VERSION: "1.0.0"
    depends_on:
      - backend
    networks:
      - pms-network

  backend:
    build:
      context: ./PMS/backend
    ports:
      - "8080:8080"
    environment:
      SPRING_PROFILES_ACTIVE: dev
      SPRING_DATASOURCE_URL: jdbc:postgresql://postgres:5432/pms
      SPRING_DATA_REDIS_HOST: redis
    depends_on:
      - postgres
      - redis
    networks:
      - pms-network

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: pms
      POSTGRES_USER: pms
      POSTGRES_PASSWORD: pms_dev_password
    volumes:
      - postgres_data:/var/lib/postgresql/data
    networks:
      - pms-network

  redis:
    image: redis:7-alpine
    networks:
      - pms-network

  minio:
    image: minio/minio
    command: server /data --console-address ":9001"
    ports:
      - "9000:9000"
      - "9001:9001"
    environment:
      MINIO_ROOT_USER: minioadmin
      MINIO_ROOT_PASSWORD: minioadmin
    volumes:
      - minio_data:/data
    networks:
      - pms-network

volumes:
  postgres_data:
  minio_data:

networks:
  pms-network:
    driver: bridge
```

### 7.8 Backend Changes Required

#### V025 Migration — Add Language Column to notification_preferences

```sql
-- V025__add_language_preference.sql
ALTER TABLE notification_preferences
    ADD COLUMN language VARCHAR(10) NOT NULL DEFAULT 'pl'
        CHECK (language IN ('pl', 'en'));

COMMENT ON COLUMN notification_preferences.language IS
    'User interface language preference. Must be one of the supported language codes.';
```

#### UpdateNotificationPreferencesRequest — Add language field

The existing `UpdateNotificationPreferencesRequest` record must include `language`:

```java
// com/property/notification/api/dto/UpdateNotificationPreferencesRequest.java
public record UpdateNotificationPreferencesRequest(
    @Min(1) @Max(365) int leaseExpiryWarningDays,
    @Min(1) @Max(28) int meterReadingReminderDayOfMonth,
    boolean emailNotificationsEnabled,
    boolean profitabilityReportEnabled,
    @Min(1) @Max(28) int profitabilityReportDayOfMonth,
    @Pattern(regexp = "^(pl|en)$") String language  // ADD THIS FIELD
) {}
```

#### NotificationPreferencesResponse — Add language field

```java
// com/property/notification/api/dto/NotificationPreferencesResponse.java
public record NotificationPreferencesResponse(
    int leaseExpiryWarningDays,
    int meterReadingReminderDayOfMonth,
    boolean emailNotificationsEnabled,
    boolean profitabilityReportEnabled,
    int profitabilityReportDayOfMonth,
    String language  // ADD THIS FIELD
) {
    public static NotificationPreferencesResponse from(NotificationPreferences prefs) {
        return new NotificationPreferencesResponse(
            prefs.getLeaseExpiryWarningDays(),
            prefs.getMeterReadingReminderDayOfMonth(),
            prefs.isEmailNotificationsEnabled(),
            prefs.isProfitabilityReportEnabled(),
            prefs.getProfitabilityReportDayOfMonth(),
            prefs.getLanguage()  // ADD THIS
        );
    }
}
```

#### NotificationPreferences entity — Add language field

```java
@Column(name = "language", nullable = false, length = 10)
private String language = "pl";
```

The `update()` method must also accept the `language` parameter and set it.

#### Accept-Language email dispatch

The backend email service should use the `language` column from `notification_preferences` when selecting email templates, not the `Accept-Language` header. The header is a hint; the stored preference is the source of truth for async notifications (outbox-dispatched emails where no HTTP request exists).

---

## Part 8 — Testing Strategy for i18n {#part-8}

### 8.1 Unit Tests

#### LanguageService (Jest)

```typescript
describe('LanguageService', () => {
  describe('initLanguage', () => {
    it('uses user preference when authenticated', fakeAsync(() => {
      authService.isAuthenticated.mockReturnValue(true);
      preferencesService.getPreferences.mockReturnValue(of({ language: 'en' }));
      service.initLanguage().subscribe();
      tick();
      expect(service.currentLanguage().code).toBe('en');
    }));

    it('uses localStorage when not authenticated', fakeAsync(() => {
      authService.isAuthenticated.mockReturnValue(false);
      localStorage.setItem('pms_language', 'en');
      service.initLanguage().subscribe();
      tick();
      expect(service.currentLanguage().code).toBe('en');
    }));

    it('uses default pl when nothing is stored and not authenticated', fakeAsync(() => {
      authService.isAuthenticated.mockReturnValue(false);
      localStorage.removeItem('pms_language');
      service.initLanguage().subscribe();
      tick();
      expect(service.currentLanguage().code).toBe('pl');
    }));

    it('falls back gracefully when preferences endpoint fails', fakeAsync(() => {
      authService.isAuthenticated.mockReturnValue(true);
      preferencesService.getPreferences.mockReturnValue(throwError(() => new Error('500')));
      localStorage.setItem('pms_language', 'en');
      service.initLanguage().subscribe();
      tick();
      expect(service.currentLanguage().code).toBe('en');
    }));
  });

  describe('setLanguage', () => {
    it('updates currentLanguage signal', fakeAsync(() => {
      translocoService.load.mockReturnValue(of({}));
      service.setLanguage('en').subscribe();
      tick();
      expect(service.currentLanguage().code).toBe('en');
    }));

    it('calls TranslocoService.setActiveLang with correct code', fakeAsync(() => {
      translocoService.load.mockReturnValue(of({}));
      service.setLanguage('en').subscribe();
      tick();
      expect(translocoService.setActiveLang).toHaveBeenCalledWith('en');
    }));

    it('saves language to localStorage', fakeAsync(() => {
      translocoService.load.mockReturnValue(of({}));
      service.setLanguage('en').subscribe();
      tick();
      expect(localStorage.getItem('pms_language')).toBe('en');
    }));

    it('calls PUT preferences when authenticated', fakeAsync(() => {
      authService.isAuthenticated.mockReturnValue(true);
      translocoService.load.mockReturnValue(of({}));
      const putSpy = jest.spyOn(http, 'put').mockReturnValue(of(null));
      service.setLanguage('en').subscribe();
      tick();
      expect(putSpy).toHaveBeenCalledWith(
        expect.stringContaining('/notifications/preferences'),
        expect.objectContaining({ language: 'en' })
      );
    }));

    it('does NOT call PUT preferences when not authenticated', fakeAsync(() => {
      authService.isAuthenticated.mockReturnValue(false);
      translocoService.load.mockReturnValue(of({}));
      const putSpy = jest.spyOn(http, 'put');
      service.setLanguage('en').subscribe();
      tick();
      expect(putSpy).not.toHaveBeenCalled();
    }));

    it('unsupported language code falls back to en', fakeAsync(() => {
      translocoService.load.mockReturnValue(of({}));
      service.setLanguage('de').subscribe();
      tick();
      expect(service.currentLanguage().code).toBe('en');
    }));

    it('sets document.documentElement.lang', fakeAsync(() => {
      translocoService.load.mockReturnValue(of({}));
      service.setLanguage('en').subscribe();
      tick();
      expect(document.documentElement.lang).toBe('en');
    }));
  });

  describe('formatCurrency', () => {
    it('formats Polish: 1234.56 → "1 234,56 zł"', () => {
      translocoService.load.mockReturnValue(of({}));
      service.setLanguage('pl').subscribe();
      expect(service.formatCurrency(1234.56, 'PLN')).toBe('1\u00A0234,56\u00A0zł');
    });

    it('formats English: 1234.56 → "$1,234.56"', () => {
      translocoService.load.mockReturnValue(of({}));
      service.setLanguage('en').subscribe();
      expect(service.formatCurrency(1234.56, 'USD')).toBe('$1,234.56');
    });

    it('formats zero correctly in Polish: "0,00 zł"', () => {
      service.setLanguage('pl').subscribe();
      expect(service.formatCurrency(0, 'PLN')).toBe('0,00\u00A0zł');
    });
  });
});
```

#### TranslatedDatePipe (Jest)

```typescript
describe('TranslatedDatePipe', () => {
  it('formats Polish: 2024-11-15 → "15.11.2024"', () => {
    languageService.currentLanguage.mockReturnValue({ dateFormat: 'dd.MM.yyyy', dateFnsLocale: pl });
    expect(pipe.transform('2024-11-15')).toBe('15.11.2024');
  });

  it('formats English: 2024-11-15 → "11/15/2024"', () => {
    languageService.currentLanguage.mockReturnValue({ dateFormat: 'MM/dd/yyyy', dateFnsLocale: enUS });
    expect(pipe.transform('2024-11-15')).toBe('11/15/2024');
  });

  it('returns empty string for null', () => {
    expect(pipe.transform(null)).toBe('');
  });

  it('returns empty string for undefined', () => {
    expect(pipe.transform(undefined)).toBe('');
  });

  it('accepts Date object', () => {
    languageService.currentLanguage.mockReturnValue({ dateFormat: 'dd.MM.yyyy', dateFnsLocale: pl });
    expect(pipe.transform(new Date('2024-11-15'))).toBe('15.11.2024');
  });
});
```

#### TranslatedCurrencyPipe (Jest)

```typescript
describe('TranslatedCurrencyPipe', () => {
  it('Polish: 1234.56 PLN → "1 234,56 zł"', () => {
    languageService.formatCurrency.mockReturnValue('1\u00A0234,56\u00A0zł');
    expect(pipe.transform(1234.56, 'PLN')).toBe('1\u00A0234,56\u00A0zł');
  });

  it('English: 1234.56 PLN → "PLN 1,234.56"', () => {
    languageService.formatCurrency.mockReturnValue('$1,234.56');
    expect(pipe.transform(1234.56, 'PLN')).toBe('$1,234.56');
  });

  it('zero formatted correctly in Polish', () => {
    languageService.formatCurrency.mockReturnValue('0,00\u00A0zł');
    expect(pipe.transform(0, 'PLN')).toBe('0,00\u00A0zł');
  });

  it('returns empty string for null', () => {
    expect(pipe.transform(null)).toBe('');
  });

  it('returns empty string for undefined', () => {
    expect(pipe.transform(undefined)).toBe('');
  });
});
```

#### ErrorTranslationService (Jest)

```typescript
describe('ErrorTranslationService', () => {
  it('maps UNAUTHORIZED to auth.errors.invalidCredentials', () => {
    const key = service.getTranslationKey('UNAUTHORIZED');
    expect(key).toBe('auth.errors.invalidCredentials');
  });

  it('maps TOKEN_NOT_FOUND to auth.errors.tokenNotFound', () => {
    expect(service.getTranslationKey('TOKEN_NOT_FOUND')).toBe('auth.errors.tokenNotFound');
  });

  it('maps READING_VALUE_DECREASE to meters.errors.readingTooLow', () => {
    expect(service.getTranslationKey('READING_VALUE_DECREASE')).toBe('meters.errors.readingTooLow');
  });

  it('maps TENANT_ALREADY_ASSIGNED to tenants.errors.alreadyAssigned', () => {
    expect(service.getTranslationKey('TENANT_ALREADY_ASSIGNED')).toBe('tenants.errors.alreadyAssigned');
  });

  it('unknown error code returns common.errors.unknownError', () => {
    expect(service.getTranslationKey('SOME_MADE_UP_CODE')).toBe('common.errors.unknownError');
  });

  it('translate returns non-empty string for all known error codes', () => {
    const allCodes = [
      'UNAUTHORIZED', 'INVALID_TOKEN', 'TOKEN_NOT_FOUND', 'TOKEN_ALREADY_REVOKED',
      'NOT_FOUND', 'CONFLICT', 'FORBIDDEN', 'VALIDATION_ERROR',
      'READING_VALUE_DECREASE', 'METER_NOT_ACTIVE', 'METER_REPLACEMENT_ERROR',
      'DUPLICATE_READING', 'DUPLICATE_METER', 'TENANT_ALREADY_ASSIGNED',
      'OCCUPANCY_OVERLAP', 'CONTRACT_NOT_ACTIVE', 'CONTRACT_DOCUMENT_ERROR',
      'INTERNAL_SERVER_ERROR', 'RATE_LIMIT_EXCEEDED'
    ];
    allCodes.forEach(code => {
      const result = service.translate(code);
      expect(result).not.toBe('');
      expect(result).not.toBe(code); // Should not return the raw code
    });
  });
});
```

---

### 8.2 Playwright E2E i18n Tests

```typescript
// e2e/i18n.spec.ts
import { test, expect } from '@playwright/test';

test.describe('i18n — Default language', () => {
  test('app loads in Polish by default', async ({ page }) => {
    await page.goto('/auth/login');
    await expect(page.locator('h1')).toContainText('Zaloguj się do PMS');
    await expect(page.locator('html')).toHaveAttribute('lang', 'pl');
  });

  test('language switcher visible on login page', async ({ page }) => {
    await page.goto('/auth/login');
    await expect(page.locator('[data-testid="language-switcher"]')).toBeVisible();
    await expect(page.locator('[data-testid="language-switcher"]')).toContainText('Polski');
  });
});

test.describe('i18n — Language switching (public page)', () => {
  test('switch to English: all visible text changes to English', async ({ page }) => {
    await page.goto('/auth/login');
    await page.click('[data-testid="language-switcher"]');
    await page.click('[data-testid="lang-option-en"]');
    await expect(page.locator('h1')).toContainText('Sign in to PMS');
    await expect(page.locator('button[type=submit]')).toContainText('Sign in');
    await expect(page.locator('html')).toHaveAttribute('lang', 'en');
    await expect(page.locator('[data-testid="language-switcher"]')).toContainText('English');
  });

  test('switch back to Polish: all visible text changes to Polish', async ({ page }) => {
    await page.goto('/auth/login');
    await page.click('[data-testid="language-switcher"]');
    await page.click('[data-testid="lang-option-en"]');
    await page.click('[data-testid="language-switcher"]');
    await page.click('[data-testid="lang-option-pl"]');
    await expect(page.locator('h1')).toContainText('Zaloguj się do PMS');
  });

  test('language preference stored in localStorage', async ({ page }) => {
    await page.goto('/auth/login');
    await page.click('[data-testid="language-switcher"]');
    await page.click('[data-testid="lang-option-en"]');
    const lang = await page.evaluate(() => localStorage.getItem('pms_language'));
    expect(lang).toBe('en');
  });

  test('language persists after page refresh', async ({ page }) => {
    await page.goto('/auth/login');
    await page.click('[data-testid="language-switcher"]');
    await page.click('[data-testid="lang-option-en"]');
    await page.reload();
    await expect(page.locator('h1')).toContainText('Sign in to PMS');
  });
});

test.describe('i18n — Authenticated language behaviour', () => {
  test.beforeEach(async ({ page }) => {
    // Intercept login to return mock tokens
    await page.route('**/api/v1/auth/login', route => route.fulfill({
      status: 200,
      body: JSON.stringify({ accessToken: 'mock.jwt.token', refreshToken: 'mock-refresh' })
    }));
    await page.route('**/api/v1/notifications/preferences', route => route.fulfill({
      status: 200,
      body: JSON.stringify({ language: 'en', leaseExpiryWarningDays: 30,
        meterReadingReminderDayOfMonth: 25, emailNotificationsEnabled: true,
        profitabilityReportEnabled: false, profitabilityReportDayOfMonth: 1 })
    }));
  });

  test('after login: language from user preferences applied', async ({ page }) => {
    await page.goto('/auth/login');
    await page.fill('[data-testid="email-input"]', 'user@test.com');
    await page.fill('[data-testid="password-input"]', 'password123');
    await page.click('button[type=submit]');
    await page.waitForURL('**/dashboard');
    await expect(page.locator('[data-testid="nav-properties"]')).toContainText('Properties');
    await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  });
});

test.describe('i18n — Date and currency formatting', () => {
  test('date displayed in Polish format DD.MM.YYYY', async ({ page }) => {
    // Navigate to a page with a date — mock meter readings response
    await page.route('**/api/v1/properties/*/meters/*/readings', route => route.fulfill({
      status: 200,
      body: JSON.stringify([{ readingDate: '2024-11-15', readingValue: 12345.67 }])
    }));
    await page.evaluate(() => localStorage.setItem('pms_language', 'pl'));
    await page.goto('/properties/test-id/meters/meter-id');
    await expect(page.locator('[data-testid="reading-date"]').first()).toContainText('15.11.2024');
  });

  test('date displayed in English format MM/DD/YYYY', async ({ page }) => {
    await page.route('**/api/v1/properties/*/meters/*/readings', route => route.fulfill({
      status: 200,
      body: JSON.stringify([{ readingDate: '2024-11-15', readingValue: 12345.67 }])
    }));
    await page.evaluate(() => localStorage.setItem('pms_language', 'en'));
    await page.goto('/properties/test-id/meters/meter-id');
    await expect(page.locator('[data-testid="reading-date"]').first()).toContainText('11/15/2024');
  });

  test('currency displayed in Polish format: 1 234,56 zł', async ({ page }) => {
    await page.evaluate(() => localStorage.setItem('pms_language', 'pl'));
    await page.route('**/api/v1/properties/*/contracts', route => route.fulfill({
      status: 200,
      body: JSON.stringify({ content: [{ monthlyIncomeAmount: 1234.56, currency: 'PLN' }], totalElements: 1 })
    }));
    await page.goto('/properties/test-id/contracts');
    const amountText = await page.locator('[data-testid="contract-amount"]').first().textContent();
    expect(amountText).toMatch(/1[\u00A0\s]234,56[\u00A0\s]zł/);
  });

  test('currency displayed in English format: 1,234.56 zł', async ({ page }) => {
    await page.evaluate(() => localStorage.setItem('pms_language', 'en'));
    await page.route('**/api/v1/properties/*/contracts', route => route.fulfill({
      status: 200,
      body: JSON.stringify({ content: [{ monthlyIncomeAmount: 1234.56, currency: 'PLN' }], totalElements: 1 })
    }));
    await page.goto('/properties/test-id/contracts');
    const amountText = await page.locator('[data-testid="contract-amount"]').first().textContent();
    expect(amountText).toContain('1,234.56');
  });
});

test.describe('i18n — Error messages', () => {
  test('validation error displayed in Polish', async ({ page }) => {
    await page.evaluate(() => localStorage.setItem('pms_language', 'pl'));
    await page.goto('/auth/login');
    await page.click('button[type=submit]'); // Submit empty form
    await expect(page.locator('[data-testid="email-error"]')).toContainText('To pole jest wymagane');
  });

  test('validation error displayed in English after language switch', async ({ page }) => {
    await page.goto('/auth/login');
    await page.click('[data-testid="language-switcher"]');
    await page.click('[data-testid="lang-option-en"]');
    await page.click('button[type=submit]');
    await expect(page.locator('[data-testid="email-error"]')).toContainText('This field is required');
  });

  test('backend error code translated to Polish', async ({ page }) => {
    await page.evaluate(() => localStorage.setItem('pms_language', 'pl'));
    await page.route('**/api/v1/auth/login', route => route.fulfill({
      status: 401,
      body: JSON.stringify({ error: 'UNAUTHORIZED' })
    }));
    await page.goto('/auth/login');
    await page.fill('[data-testid="email-input"]', 'user@test.com');
    await page.fill('[data-testid="password-input"]', 'wrongpassword');
    await page.click('button[type=submit]');
    await expect(page.locator('[data-testid="snackbar"]')).toContainText('Nieprawidłowy adres e-mail lub hasło');
  });

  test('backend error code translated to English', async ({ page }) => {
    await page.evaluate(() => localStorage.setItem('pms_language', 'en'));
    await page.route('**/api/v1/auth/login', route => route.fulfill({
      status: 401,
      body: JSON.stringify({ error: 'UNAUTHORIZED' })
    }));
    await page.goto('/auth/login');
    await page.fill('[data-testid="email-input"]', 'user@test.com');
    await page.fill('[data-testid="password-input"]', 'wrongpassword');
    await page.click('button[type=submit]');
    await expect(page.locator('[data-testid="snackbar"]')).toContainText('Incorrect email address or password');
  });
});

test.describe('i18n — Language settings page', () => {
  test('selecting English on settings page changes language and saves preference', async ({ page }) => {
    // Setup authenticated session in Polish
    await page.evaluate(() => localStorage.setItem('pms_language', 'pl'));

    let preferencesPutCalled = false;
    await page.route('**/api/v1/notifications/preferences', async route => {
      if (route.request().method() === 'PUT') {
        preferencesPutCalled = true;
        const body = JSON.parse(route.request().postData() ?? '{}');
        expect(body.language).toBe('en');
        await route.fulfill({ status: 200, body: JSON.stringify({ language: 'en' }) });
      } else {
        await route.fulfill({ status: 200, body: JSON.stringify({ language: 'pl' }) });
      }
    });

    await page.goto('/settings/language');
    await page.click('[data-testid="lang-card-en"]');

    // Page should re-render in English
    await expect(page.locator('h1')).toContainText('Language');
    // Snackbar in English
    await expect(page.locator('[data-testid="snackbar"]')).toContainText('Language changed to English');
    // Backend called
    expect(preferencesPutCalled).toBe(true);
  });
});

test.describe('i18n — Language persists across logout/login cycle', () => {
  test('language preference restored from backend after new login', async ({ page }) => {
    // User set English as preference
    await page.route('**/api/v1/notifications/preferences', route => route.fulfill({
      status: 200,
      body: JSON.stringify({ language: 'en', leaseExpiryWarningDays: 30,
        meterReadingReminderDayOfMonth: 25, emailNotificationsEnabled: true,
        profitabilityReportEnabled: false, profitabilityReportDayOfMonth: 1 })
    }));
    await page.route('**/api/v1/auth/login', route => route.fulfill({
      status: 200,
      body: JSON.stringify({ accessToken: 'mock.jwt.token', refreshToken: 'refresh' })
    }));

    localStorage.removeItem('pms_language'); // Clear localStorage to ensure backend takes precedence
    await page.goto('/auth/login');
    await page.fill('[data-testid="email-input"]', 'user@test.com');
    await page.fill('[data-testid="password-input"]', 'password123');
    await page.click('button[type=submit]');
    await page.waitForURL('**/dashboard');

    // Should be English from backend preference
    await expect(page.locator('[data-testid="nav-properties"]')).toContainText('Properties');
  });
});
```

### 8.3 CI Pipeline i18n Assertions

Add to GitHub Actions workflow:

```yaml
# .github/workflows/frontend-ci.yml
- name: Check for hardcoded strings in templates
  run: |
    # Fail if any .html template contains text outside of transloco pipe or attribute binding
    # This is a heuristic check — catches obvious violations
    if grep -rn ">[A-Z][a-z]" src/app --include="*.html" | grep -v "transloco\|@\|{{\|<!--"; then
      echo "Potential hardcoded strings found in templates"
      exit 1
    fi

- name: Verify all EN translation keys exist in PL files
  run: node scripts/check-translation-parity.js

- name: Angular build (production)
  run: npx ng build --configuration=production

- name: Run Jest unit tests with coverage
  run: npx jest --coverage --coverageThreshold='{"global":{"lines":80}}'

- name: Run Playwright E2E tests
  run: npx playwright test --reporter=html
```

`check-translation-parity.js` script logic: recursively reads all keys from `en/` files, checks every key exists in corresponding `pl/` file, exits non-zero if any key missing.

---

*End of PMS Frontend Architecture Specification*

**Document summary:**
- Total pages/views: 40
- Total Angular services: 18
- Total translation keys (EN): ~620 across 10 files (×2 for PL = ~1,240 total)
- Total sprints: 8 (F1–F8)
- Mermaid diagrams: 7
- Complete translation files: 10 EN + 10 PL = 20 files
- Backend changes required: V025 migration (language column), UpdateNotificationPreferencesRequest updated, NotificationPreferencesResponse updated, NotificationPreferences entity updated
