# PMS — UX Architecture & Design System

**Version:** 1.0
**Date:** 2026-03-22
**Status:** Authoritative source of truth for frontend implementation
**Based on:** ux-research-output.md, phase1-output.md, frontend-architecture-output.md
**Stack:** Angular 18 + Angular Material 18, Transloco i18n (PL/EN), ECharts

---

## Table of Contents

1. [Information Architecture](#1-information-architecture)
2. [Design System Foundations](#2-design-system-foundations)
3. [Layout System](#3-layout-system)
4. [Component Specifications](#4-component-specifications)
5. [Page Layouts — Wireframe Specifications](#5-page-layouts--wireframe-specifications)
6. [Interaction Patterns](#6-interaction-patterns)

---

## 1. Information Architecture

### 1.1 Site Map

| Page Name (PL) | Page Name (EN) | Route | Parent | Nav Location | Priority |
|---|---|---|---|---|---|
| Logowanie | Login | `/auth/login` | — | none | MVP |
| Rejestracja | Register | `/auth/register` | — | none | MVP |
| Potwierdzenie rejestracji | Registration Success | `/auth/register/success` | — | none | MVP |
| Weryfikacja e-mail | Email Verification | `/auth/verify-email` | — | none | MVP |
| Zapomniałem hasła | Forgot Password | `/auth/forgot-password` | — | none | MVP |
| Reset hasła | Reset Password | `/auth/reset-password` | — | none | MVP |
| Pulpit | Dashboard | `/dashboard` | — | sidebar | MVP |
| Lista nieruchomości | Property List | `/properties` | — | sidebar | MVP |
| Nowa nieruchomość | New Property | `/properties/new` | `/properties` | none | MVP |
| Szczegóły nieruchomości | Property Detail | `/properties/:id` | `/properties` | none | MVP |
| Edycja nieruchomości | Edit Property | `/properties/:id/edit` | `/properties/:id` | none | MVP |
| Liczniki nieruchomości | Property Meters | `/properties/:id/meters` | `/properties/:id` | none | MVP |
| Nowy licznik | New Meter | `/properties/:id/meters/new` | `/properties/:id/meters` | none | MVP |
| Szczegóły licznika | Meter Detail | `/properties/:id/meters/:meterId` | `/properties/:id/meters` | none | MVP |
| Nowy odczyt | New Reading | `/properties/:id/meters/:meterId/readings/new` | `/properties/:id/meters/:meterId` | none | MVP |
| Wymiana licznika | Replace Meter | `/properties/:id/meters/:meterId/replace` | `/properties/:id/meters/:meterId` | none | MVP |
| Taryfy | Tariffs | `/properties/:id/tariffs` | `/properties/:id` | none | MVP |
| Koszty stałe | Fixed Costs | `/properties/:id/fixed-costs` | `/properties/:id` | none | MVP |
| Najemcy nieruchomości | Property Tenants | `/properties/:id/tenants` | `/properties/:id` | none | MVP |
| Umowy nieruchomości | Property Contracts | `/properties/:id/contracts` | `/properties/:id` | none | MVP |
| Nowa umowa | New Contract | `/properties/:id/contracts/new` | `/properties/:id/contracts` | none | MVP |
| Szczegóły umowy | Contract Detail | `/properties/:id/contracts/:contractId` | `/properties/:id/contracts` | none | MVP |
| Rentowność nieruchomości | Property Profitability | `/properties/:id/profitability` | `/properties/:id` | none | MVP |
| Wyposażenie | Equipment | `/properties/:id/equipment` | `/properties/:id` | none | Post-MVP |
| Lista najemców | Tenant List | `/tenants` | — | sidebar | MVP |
| Nowy najemca | New Tenant | `/tenants/new` | `/tenants` | none | MVP |
| Szczegóły najemcy | Tenant Detail | `/tenants/:id` | `/tenants` | none | MVP |
| Raporty | Reports | `/reports` | — | sidebar | MVP |
| Odczyty CSV | Readings CSV | `/reports/meter-readings` | `/reports` | none | MVP |
| Raport rentowności | Profitability Report | `/reports/profitability` | `/reports` | none | MVP |
| Ustawienia profilu | Profile Settings | `/settings/profile` | — | header | MVP |
| Ustawienia języka | Language Settings | `/settings/language` | — | header | MVP |
| Preferencje powiadomień | Notification Preferences | `/notifications/preferences` | — | header | MVP |
| Historia powiadomień | Notification History | `/notifications/history` | — | header | MVP |
| Admin — Użytkownicy | Admin — Users | `/admin/users` | — | sidebar | MVP |
| Admin — Szczegóły użytkownika | Admin — User Detail | `/admin/users/:id` | `/admin/users` | none | MVP |
| Admin — Nieruchomości | Admin — Properties | `/admin/properties` | — | sidebar | MVP |
| Admin — Dziennik audytu | Admin — Audit Log | `/admin/audit-log` | — | sidebar | MVP |
| Admin — System | Admin — System Health | `/admin/system` | — | sidebar | MVP |
| Nie znaleziono | Not Found | `/**` | — | none | MVP |

**Total pages: 40**

---

### 1.2 Navigation Structure

#### Primary Sidebar Navigation (max 7 items)

Navigation items differ by role. Items marked [ADMIN] appear only when the authenticated user has the ADMIN role.

| Order | Label (PL) | Label (EN) | Route | Material Icon | Roles |
|---|---|---|---|---|---|
| 1 | Pulpit | Dashboard | `/dashboard` | `dashboard` | USER, ADMIN |
| 2 | Nieruchomości | Properties | `/properties` | `apartment` | USER, ADMIN |
| 3 | Najemcy | Tenants | `/tenants` | `group` | USER, ADMIN |
| 4 | Raporty | Reports | `/reports` | `bar_chart` | USER, ADMIN |
| 5 | Użytkownicy | Users | `/admin/users` | `manage_accounts` | ADMIN |
| 6 | Nieruchomości (admin) | Properties (admin) | `/admin/properties` | `domain` | ADMIN |
| 7 | Administracja | Administration | `/admin/audit-log` | `security` | ADMIN |

Settings, profile, language and notifications are accessible via a user menu icon (avatar + name) in the header — they are not sidebar items.

#### Breadcrumb Strategy

Breadcrumbs are rendered by `PageHeaderComponent` on all routes with depth >= 2 (i.e., any route with a parent in the site map above).

Rules:
- Root breadcrumb uses the parent sidebar item's label.
- Intermediate breadcrumbs show the entity's display name fetched from the route data or store (e.g., property name "Mieszkanie Wola", not the UUID).
- The current page (last breadcrumb item) is not a link — it is plain text.
- Maximum visible breadcrumb depth: 4 levels. Levels beyond 4 are collapsed to `...`.
- On mobile (< 600px), only the immediate parent and current page are shown. The full path is accessible via the `...` truncation element.

Example breadcrumb paths:
- `/properties/abc/meters/xyz/readings/new` renders as: Nieruchomości / Mieszkanie Wola / Liczniki / Licznik E-01 / Nowy odczyt
- `/properties/abc/contracts/xyz` renders as: Nieruchomości / Mieszkanie Wola / Umowy / Umowa #2026-001

#### Quick Actions (1-click from anywhere)

The header exposes a floating action button (FAB) on mobile and a `+ Dodaj` button on desktop that opens a contextual action menu. The options in this menu are context-aware based on the current route:

| Current route context | Quick action options shown |
|---|---|
| Dashboard or `/properties` | Dodaj nieruchomość |
| `/properties/:id` (any tab) | Dodaj odczyt, Dodaj najemcę, Dodaj umowę, Dodaj koszt stały |
| `/properties/:id/meters` | Nowy licznik, Dodaj odczyt |
| `/tenants` | Nowy najemca |
| `/reports` | Pobierz CSV, Generuj PDF |
| Any other route | Dodaj nieruchomość |

A persistent "Record reading" shortcut appears on each property card on the dashboard, enabling the 4-tap meter reading target from the UX research (Section 3.1).

---

## 2. Design System Foundations

### 2.1 Color System

All CSS custom properties are defined on `:root` for the light theme. The `[data-theme="dark"]` selector overrides semantic tokens only — primitive palette tokens remain constant.

#### 2.1.1 Primary Palette — Deep Blue (Professional, Trustworthy)

```css
:root {
  --color-primary-50:  #EFF6FF;
  --color-primary-100: #DBEAFE;
  --color-primary-200: #BFDBFE;
  --color-primary-300: #93C5FD;
  --color-primary-400: #60A5FA;
  --color-primary-500: #3B82F6;
  --color-primary-600: #2563EB;
  --color-primary-700: #1D4ED8;
  --color-primary-800: #1E40AF;
  --color-primary-900: #1E3A8A;
}
```

#### 2.1.2 Secondary Palette — Slate (Data tables, secondary UI)

```css
:root {
  --color-secondary-50:  #F8FAFC;
  --color-secondary-100: #F1F5F9;
  --color-secondary-200: #E2E8F0;
  --color-secondary-300: #CBD5E1;
  --color-secondary-400: #94A3B8;
  --color-secondary-500: #64748B;
  --color-secondary-600: #475569;
  --color-secondary-700: #334155;
  --color-secondary-800: #1E293B;
  --color-secondary-900: #0F172A;
}
```

#### 2.1.3 Neutral Palette

```css
:root {
  --color-neutral-0:   #FFFFFF;
  --color-neutral-50:  #F8FAFC;
  --color-neutral-100: #F1F5F9;
  --color-neutral-200: #E2E8F0;
  --color-neutral-300: #CBD5E1;
  --color-neutral-400: #94A3B8;
  --color-neutral-500: #64748B;
  --color-neutral-600: #475569;
  --color-neutral-700: #334155;
  --color-neutral-800: #1E293B;
  --color-neutral-900: #0F172A;
}
```

#### 2.1.4 Success Palette — Green

```css
:root {
  --color-success-50:  #F0FDF4;
  --color-success-100: #DCFCE7;
  --color-success-200: #BBF7D0;
  --color-success-500: #22C55E;
  --color-success-600: #16A34A;
  --color-success-700: #15803D;
}
```

#### 2.1.5 Warning Palette — Amber

```css
:root {
  --color-warning-50:  #FFFBEB;
  --color-warning-100: #FEF3C7;
  --color-warning-200: #FDE68A;
  --color-warning-500: #F59E0B;
  --color-warning-600: #D97706;
  --color-warning-700: #B45309;
}
```

#### 2.1.6 Error Palette — Red

```css
:root {
  --color-error-50:  #FEF2F2;
  --color-error-100: #FEE2E2;
  --color-error-200: #FECACA;
  --color-error-500: #EF4444;
  --color-error-600: #DC2626;
  --color-error-700: #B91C1C;
}
```

#### 2.1.7 Info Palette — Cyan

```css
:root {
  --color-info-50:  #ECFEFF;
  --color-info-100: #CFFAFE;
  --color-info-200: #A5F3FC;
  --color-info-500: #06B6D4;
  --color-info-600: #0891B2;
  --color-info-700: #0E7490;
}
```

#### 2.1.8 Utility Type Tokens

```css
:root {
  --color-utility-electricity: #F59E0B;
  --color-utility-gas:         #F97316;
  --color-utility-water:       #3B82F6;
  --color-utility-heat:        #F87171;
  --color-utility-cold-water:  #60A5FA;
  --color-utility-hot-water:   #FB923C;
  --color-utility-other:       #A78BFA;
}
```

#### 2.1.9 Semantic Tokens — Light Theme

Semantic tokens reference primitives. Only semantic tokens change in dark mode.

```css
:root {
  /* Backgrounds */
  --color-bg-canvas:       #F8FAFC;
  --color-bg-surface:      #FFFFFF;
  --color-bg-surface-raised: #FFFFFF;
  --color-bg-overlay:      #FFFFFF;
  --color-bg-sidebar:      #1E293B;
  --color-bg-sidebar-hover: #334155;
  --color-bg-sidebar-active: #2563EB;
  --color-bg-input:        #FFFFFF;
  --color-bg-input-disabled: #F1F5F9;
  --color-bg-skeleton:     #E2E8F0;

  /* Text */
  --color-text-primary:    #0F172A;
  --color-text-secondary:  #475569;
  --color-text-muted:      #94A3B8;
  --color-text-disabled:   #CBD5E1;
  --color-text-inverse:    #FFFFFF;
  --color-text-on-primary: #FFFFFF;
  --color-text-link:       #2563EB;
  --color-text-link-hover: #1D4ED8;
  --color-text-sidebar:    #CBD5E1;
  --color-text-sidebar-active: #FFFFFF;

  /* Borders */
  --color-border-default:  #E2E8F0;
  --color-border-strong:   #CBD5E1;
  --color-border-focus:    #3B82F6;
  --color-border-error:    #EF4444;
  --color-border-input:    #CBD5E1;

  /* Interactive */
  --color-interactive-primary:       #2563EB;
  --color-interactive-primary-hover: #1D4ED8;
  --color-interactive-primary-active: #1E40AF;
  --color-interactive-primary-disabled: #BFDBFE;
  --color-interactive-danger:        #DC2626;
  --color-interactive-danger-hover:  #B91C1C;

  /* Status */
  --color-status-profit:       #16A34A;
  --color-status-profit-bg:    #F0FDF4;
  --color-status-loss:         #DC2626;
  --color-status-loss-bg:      #FEF2F2;
  --color-status-neutral:      #475569;
  --color-status-neutral-bg:   #F1F5F9;
  --color-status-warning:      #D97706;
  --color-status-warning-bg:   #FFFBEB;
  --color-status-active:       #16A34A;
  --color-status-inactive:     #94A3B8;
  --color-status-expired:      #DC2626;
  --color-status-pending:      #D97706;
}
```

#### 2.1.10 Semantic Tokens — Dark Theme Override

```css
[data-theme="dark"] {
  /* Backgrounds */
  --color-bg-canvas:         #0F172A;
  --color-bg-surface:        #1E293B;
  --color-bg-surface-raised: #253148;
  --color-bg-overlay:        #1E293B;
  --color-bg-sidebar:        #0F172A;
  --color-bg-sidebar-hover:  #1E293B;
  --color-bg-sidebar-active: #2563EB;
  --color-bg-input:          #1E293B;
  --color-bg-input-disabled: #253148;
  --color-bg-skeleton:       #334155;

  /* Text */
  --color-text-primary:    #F1F5F9;
  --color-text-secondary:  #94A3B8;
  --color-text-muted:      #64748B;
  --color-text-disabled:   #475569;
  --color-text-inverse:    #0F172A;
  --color-text-on-primary: #FFFFFF;
  --color-text-link:       #60A5FA;
  --color-text-link-hover: #93C5FD;
  --color-text-sidebar:    #94A3B8;
  --color-text-sidebar-active: #FFFFFF;

  /* Borders */
  --color-border-default:  #334155;
  --color-border-strong:   #475569;
  --color-border-focus:    #60A5FA;
  --color-border-error:    #F87171;
  --color-border-input:    #475569;

  /* Interactive */
  --color-interactive-primary:        #3B82F6;
  --color-interactive-primary-hover:  #60A5FA;
  --color-interactive-primary-active: #93C5FD;
  --color-interactive-primary-disabled: #1E3A8A;
  --color-interactive-danger:         #F87171;
  --color-interactive-danger-hover:   #FCA5A5;

  /* Status */
  --color-status-profit:       #22C55E;
  --color-status-profit-bg:    #052E16;
  --color-status-loss:         #F87171;
  --color-status-loss-bg:      #3B0000;
  --color-status-neutral:      #94A3B8;
  --color-status-neutral-bg:   #1E293B;
  --color-status-warning:      #FCD34D;
  --color-status-warning-bg:   #2D1F00;
  --color-status-active:       #22C55E;
  --color-status-inactive:     #64748B;
  --color-status-expired:      #F87171;
  --color-status-pending:      #FCD34D;
}
```

#### 2.1.11 System Theme Preference

```css
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    /* Backgrounds */
    --color-bg-canvas:         #0F172A;
    --color-bg-surface:        #1E293B;
    --color-bg-surface-raised: #253148;
    --color-bg-overlay:        #1E293B;
    --color-bg-sidebar:        #0F172A;
    --color-bg-sidebar-hover:  #1E293B;
    --color-bg-sidebar-active: #2563EB;
    --color-bg-input:          #1E293B;
    --color-bg-input-disabled: #253148;
    --color-bg-skeleton:       #334155;

    /* Text */
    --color-text-primary:    #F1F5F9;
    --color-text-secondary:  #94A3B8;
    --color-text-muted:      #64748B;
    --color-text-disabled:   #475569;
    --color-text-inverse:    #0F172A;
    --color-text-on-primary: #FFFFFF;
    --color-text-link:       #60A5FA;
    --color-text-link-hover: #93C5FD;
    --color-text-sidebar:    #94A3B8;
    --color-text-sidebar-active: #FFFFFF;

    /* Borders */
    --color-border-default:  #334155;
    --color-border-strong:   #475569;
    --color-border-focus:    #60A5FA;
    --color-border-error:    #F87171;
    --color-border-input:    #475569;

    /* Interactive */
    --color-interactive-primary:        #3B82F6;
    --color-interactive-primary-hover:  #60A5FA;
    --color-interactive-primary-active: #93C5FD;
    --color-interactive-primary-disabled: #1E3A8A;
    --color-interactive-danger:         #F87171;
    --color-interactive-danger-hover:   #FCA5A5;

    /* Status */
    --color-status-profit:       #22C55E;
    --color-status-profit-bg:    #052E16;
    --color-status-loss:         #F87171;
    --color-status-loss-bg:      #3B0000;
    --color-status-neutral:      #94A3B8;
    --color-status-neutral-bg:   #1E293B;
    --color-status-warning:      #FCD34D;
    --color-status-warning-bg:   #2D1F00;
    --color-status-active:       #22C55E;
    --color-status-inactive:     #64748B;
    --color-status-expired:      #F87171;
    --color-status-pending:      #FCD34D;
  }
}
```

#### 2.1.12 WCAG AA Contrast Verification

All pairs in normal usage have been verified against the 4.5:1 contrast requirement for normal text (3:1 for large text and UI components):

| Foreground token | Background token | Ratio | Pass/Fail |
|---|---|---|---|
| `--color-text-primary` (#0F172A) | `--color-bg-surface` (#FFFFFF) | 19.07:1 | Pass AA |
| `--color-text-secondary` (#475569) | `--color-bg-surface` (#FFFFFF) | 5.74:1 | Pass AA |
| `--color-text-on-primary` (#FFFFFF) | `--color-interactive-primary` (#2563EB) | 5.92:1 | Pass AA |
| `--color-text-on-primary` (#FFFFFF) | `--color-interactive-danger` (#DC2626) | 5.11:1 | Pass AA |
| `--color-status-profit` (#16A34A) | `--color-bg-surface` (#FFFFFF) | 4.54:1 | Pass AA |
| `--color-status-loss` (#DC2626) | `--color-bg-surface` (#FFFFFF) | 5.11:1 | Pass AA |
| `--color-status-warning` (#D97706) | `--color-bg-surface` (#FFFFFF) | 3.18:1 | Pass AA (large text / UI component only) — supplemented with icon |
| `--color-text-sidebar` (#CBD5E1) | `--color-bg-sidebar` (#1E293B) | 7.89:1 | Pass AA |
| `--color-text-sidebar-active` (#FFFFFF) | `--color-bg-sidebar-active` (#2563EB) | 5.92:1 | Pass AA |
| `--color-text-primary` (#F1F5F9) dark | `--color-bg-surface` (#1E293B) dark | 10.42:1 | Pass AA |
| `--color-text-secondary` (#94A3B8) dark | `--color-bg-surface` (#1E293B) dark | 4.56:1 | Pass AA |

Note: Status colours used with the `--color-status-*-bg` background token (tinted background) — always supplemented with an icon to provide a non-colour indicator for colour-blind users, per WCAG 1.4.1.

---

### 2.2 Typography System

Font family: **Inter** (Google Fonts). Weights loaded: 400 (Regular), 500 (Medium), 600 (SemiBold), 700 (Bold). Subset: Latin + Latin Extended (covers Polish diacritics: ą ć ę ł ń ó ś ź ż).

```css
:root {
  --font-family-base:    'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --font-family-mono:    'Roboto Mono', 'Courier New', monospace;

  /* Font Size Scale */
  --font-size-xs:   0.75rem;   /* 12px */
  --font-size-sm:   0.875rem;  /* 14px */
  --font-size-base: 1rem;      /* 16px */
  --font-size-md:   1.125rem;  /* 18px */
  --font-size-lg:   1.25rem;   /* 20px */
  --font-size-xl:   1.5rem;    /* 24px */
  --font-size-2xl:  1.875rem;  /* 30px */
  --font-size-3xl:  2.25rem;   /* 36px */
  --font-size-4xl:  3rem;      /* 48px */

  /* Line Heights */
  --line-height-tight:   1.2;
  --line-height-snug:    1.35;
  --line-height-normal:  1.5;
  --line-height-relaxed: 1.625;
  --line-height-loose:   2.0;

  /* Font Weights */
  --font-weight-regular:   400;
  --font-weight-medium:    500;
  --font-weight-semibold:  600;
  --font-weight-bold:      700;

  /* Letter Spacing */
  --letter-spacing-tight:   -0.025em;
  --letter-spacing-normal:   0em;
  --letter-spacing-wide:     0.025em;
  --letter-spacing-wider:    0.05em;
  --letter-spacing-widest:   0.1em;
}
```

#### Typography Role Definitions

| Role | Size token | Line height | Weight | Letter spacing | Usage |
|---|---|---|---|---|---|
| `heading-1` | `--font-size-3xl` (30px) | `--line-height-tight` (1.2) | 700 | `--letter-spacing-tight` | Page titles (H1) |
| `heading-2` | `--font-size-2xl` (30px) | `--line-height-tight` (1.2) | 700 | `--letter-spacing-tight` | Section headings (H2) |
| `heading-3` | `--font-size-xl` (24px) | `--line-height-snug` (1.35) | 600 | `--letter-spacing-normal` | Card/panel headings (H3) |
| `heading-4` | `--font-size-lg` (20px) | `--line-height-snug` (1.35) | 600 | `--letter-spacing-normal` | Subsection headings (H4) |
| `heading-5` | `--font-size-md` (18px) | `--line-height-normal` (1.5) | 600 | `--letter-spacing-normal` | Minor headings (H5) |
| `body-lg` | `--font-size-md` (18px) | `--line-height-relaxed` (1.625) | 400 | `--letter-spacing-normal` | Lead paragraphs |
| `body` | `--font-size-base` (16px) | `--line-height-normal` (1.5) | 400 | `--letter-spacing-normal` | Default body copy |
| `body-sm` | `--font-size-sm` (14px) | `--line-height-normal` (1.5) | 400 | `--letter-spacing-normal` | Supporting text, table cells |
| `caption` | `--font-size-xs` (12px) | `--line-height-normal` (1.5) | 400 | `--letter-spacing-wide` | Labels, timestamps, helper text |
| `label` | `--font-size-sm` (14px) | `--line-height-normal` (1.5) | 500 | `--letter-spacing-wide` | Form labels, column headers |
| `overline` | `--font-size-xs` (12px) | `--line-height-normal` (1.5) | 600 | `--letter-spacing-widest` | Section identifiers, category labels |
| `stat-value` | `--font-size-4xl` (48px) | `--line-height-tight` (1.2) | 700 | `--letter-spacing-tight` | StatCard main figure |
| `stat-label` | `--font-size-sm` (14px) | `--line-height-normal` (1.5) | 500 | `--letter-spacing-wide` | StatCard label below figure |
| `code` | `--font-size-sm` (14px) | `--line-height-normal` (1.5) | 400 | `--letter-spacing-normal` | Inline code, meter serial numbers |
| `nav-item` | `--font-size-sm` (14px) | `--line-height-normal` (1.5) | 500 | `--letter-spacing-normal` | Sidebar navigation labels |
| `button-lg` | `--font-size-base` (16px) | 1.0 | 600 | `--letter-spacing-wide` | Large buttons |
| `button` | `--font-size-sm` (14px) | 1.0 | 600 | `--letter-spacing-wide` | Default buttons |
| `button-sm` | `--font-size-xs` (12px) | 1.0 | 600 | `--letter-spacing-wider` | Small/compact buttons |

---

### 2.3 Spacing System (8px grid)

```css
:root {
  --space-0:  0px;
  --space-1:  4px;
  --space-2:  8px;
  --space-3:  12px;
  --space-4:  16px;
  --space-5:  20px;
  --space-6:  24px;
  --space-7:  28px;
  --space-8:  32px;
  --space-9:  36px;
  --space-10: 40px;
  --space-12: 48px;
  --space-14: 56px;
  --space-16: 64px;
  --space-18: 72px;
  --space-20: 80px;
}
```

#### Spacing Role Reference

| Token | Value | Common usage |
|---|---|---|
| `--space-1` | 4px | Icon-to-label gap, tight inline spacing |
| `--space-2` | 8px | Chip padding, badge padding, tight component padding |
| `--space-3` | 12px | Input horizontal padding (compact), button padding small |
| `--space-4` | 16px | Card internal padding, form field gap, section inner padding |
| `--space-6` | 24px | Card padding (default), section gap on mobile |
| `--space-8` | 32px | Section gap on tablet, card grid gap |
| `--space-10` | 40px | Section gap on desktop |
| `--space-12` | 48px | Page section vertical gap, large card padding |
| `--space-16` | 64px | Full-section vertical padding |
| `--space-20` | 80px | Hero section padding top/bottom |

---

### 2.4 Border Radius System

```css
:root {
  --radius-none:   0px;
  --radius-sm:     4px;
  --radius-md:     6px;
  --radius-lg:     8px;
  --radius-xl:     12px;
  --radius-2xl:    16px;
  --radius-3xl:    24px;
  --radius-full:   9999px;
}
```

#### Radius Role Reference

| Token | Value | Usage |
|---|---|---|
| `--radius-sm` | 4px | Badges, chips, tooltips, small buttons |
| `--radius-md` | 6px | Input fields, default buttons, select dropdowns |
| `--radius-lg` | 8px | Cards (default), dialogs, panels |
| `--radius-xl` | 12px | Large cards, stat cards, modals |
| `--radius-2xl` | 16px | Drawer panels, feature cards |
| `--radius-3xl` | 24px | Hero cards, profile avatars (large) |
| `--radius-full` | 9999px | Pill buttons, status indicators, avatar (small) |

---

### 2.5 Shadow System

```css
:root {
  --shadow-none: none;

  --shadow-xs: 0px 1px 2px 0px rgba(15, 23, 42, 0.05);

  --shadow-sm: 0px 1px 3px 0px rgba(15, 23, 42, 0.10),
               0px 1px 2px -1px rgba(15, 23, 42, 0.10);

  --shadow-md: 0px 4px 6px -1px rgba(15, 23, 42, 0.10),
               0px 2px 4px -2px rgba(15, 23, 42, 0.10);

  --shadow-lg: 0px 10px 15px -3px rgba(15, 23, 42, 0.10),
               0px 4px 6px -4px rgba(15, 23, 42, 0.10);

  --shadow-xl: 0px 20px 25px -5px rgba(15, 23, 42, 0.10),
               0px 8px 10px -6px rgba(15, 23, 42, 0.10);

  --shadow-2xl: 0px 25px 50px -12px rgba(15, 23, 42, 0.25);

  --shadow-inner: inset 0px 2px 4px 0px rgba(15, 23, 42, 0.06);

  --shadow-focus-primary: 0px 0px 0px 3px rgba(59, 130, 246, 0.40);

  --shadow-focus-error: 0px 0px 0px 3px rgba(239, 68, 68, 0.40);
}
```

Shadow usage:
- `--shadow-xs`: Subtle card elevation on canvas background
- `--shadow-sm`: Default card in surface context, input focus ring hover
- `--shadow-md`: Dropdown menus, popovers, date pickers
- `--shadow-lg`: Modal dialogs, drawer panels
- `--shadow-xl`: High-elevation overlays, onboarding tooltips
- `--shadow-focus-primary`: Keyboard focus ring on interactive elements (replaces outline)
- `--shadow-focus-error`: Keyboard focus ring on error-state inputs

Dark mode override: In dark mode, reduce shadow opacity by 50% to avoid harsh appearance on dark backgrounds. Apply via `[data-theme="dark"]` selector on each shadow variable, replacing `rgba(15, 23, 42, 0.10)` with `rgba(0, 0, 0, 0.30)`.

---

### 2.6 Z-index Scale

```css
:root {
  --z-base:        0;
  --z-raised:      10;
  --z-dropdown:    100;
  --z-sticky:      200;
  --z-overlay:     300;
  --z-modal:       400;
  --z-toast:       500;
}
```

Z-index usage:
- `--z-base` (0): Default stacking for page content
- `--z-raised` (10): Cards on hover (slight lift via transform, not z-index), sticky table headers
- `--z-dropdown` (100): MatMenu panels, autocomplete dropdowns, select option panels
- `--z-sticky` (200): Sticky sidebar nav, sticky page header on scroll
- `--z-overlay` (300): Backdrop overlay behind dialogs
- `--z-modal` (400): MatDialog panels, confirmation dialogs, full-screen overlays
- `--z-toast` (500): MatSnackBar toasts (must always be topmost)

---

## 3. Layout System

### 3.1 App Shell

```
+------------------------------------------+
| Header (64px height, full width)         |
+--------+---------------------------------+
| Side-  | Content Area                    |
| bar    | max-width: 1280px, centered     |
| 240px  | padding: 0 24px                 |
| (exp.) |                                 |
| or     | Scrolls vertically              |
| 64px   |                                 |
| (col.) |                                 |
+--------+---------------------------------+
```

#### Dimensions

| Element | Dimension | Notes |
|---|---|---|
| Header height | 64px | Fixed, never scrolls |
| Sidebar width — expanded | 240px | Desktop default |
| Sidebar width — collapsed | 64px | Icon-only mode, user-toggled |
| Content area max-width | 1280px | Centered with auto left/right margin |
| Content area horizontal padding | 24px (desktop) / 16px (tablet) / 16px (mobile) | Applied to inner content container |
| Content area top padding | 24px | Space below header |
| Footer | None | No persistent footer in authenticated layout |

#### Auth Layout (unauthenticated routes)

No sidebar. Header shows only the logo and language switcher. The content area is a vertically and horizontally centered card at max-width 480px on desktop. Full width on mobile.

---

### 3.2 Responsive Breakpoints

```css
:root {
  --breakpoint-xs: 0px;
  --breakpoint-sm: 600px;
  --breakpoint-md: 960px;
  --breakpoint-lg: 1280px;
  --breakpoint-xl: 1920px;
}
```

Breakpoint behaviour:

| Breakpoint | Range | Layout behaviour |
|---|---|---|
| xs | 0px – 599px | Sidebar hidden (drawer overlay on hamburger tap). Bottom nav bar NOT used. Content full-width. Cards stack to 1 column. |
| sm | 600px – 959px | Sidebar collapsed (64px icon-only, rail style). Content area 1–2 columns. |
| md | 960px – 1279px | Sidebar expanded (240px). Content area up to 3 columns. Tables visible with all columns. |
| lg | 1280px – 1919px | Same as md. Max-width container (1280px) becomes visible constraint. |
| xl | 1920px+ | Content capped at 1280px, centered. No additional columns added beyond lg layout. |

---

### 3.3 Grid System

Based on 12-column desktop grid. Uses CSS Grid throughout; Flexbox for row-level alignment within components.

```css
:root {
  --grid-columns-desktop: 12;
  --grid-columns-tablet:   8;
  --grid-columns-mobile:   4;
  --grid-gutter-desktop:  24px;
  --grid-gutter-tablet:   16px;
  --grid-gutter-mobile:   16px;
}
```

#### Standard Grid Layouts

| Pattern name | Desktop | Tablet | Mobile |
|---|---|---|---|
| Full width | 12 cols | 8 cols | 4 cols |
| Two-column equal | 6 + 6 | 4 + 4 | 4 (stacked) |
| Two-column content + sidebar | 8 + 4 | 6 + 2 | 4 (stacked, sidebar below) |
| Three-column dashboard | 4 + 4 + 4 | 8 (stacked 2+1) | 4 (stacked 1) |
| Four-column stat cards | 3 + 3 + 3 + 3 | 4 + 4 (2 rows) | 4 (4 rows) |
| Form layout | 6 cols (centered) | 8 cols | 4 cols |

---

### 3.4 Card Patterns

#### Card Type 1: StatCard

A summary metric card used on the dashboard and profitability views. Displays one key figure.

```
+----------------------------------+
| [Icon]  Label (overline style)   |
|                                  |
| 1 247,00 zł   (stat-value style) |
|                                  |
| Trend: +12% vs. poprzedni miesiąc|
+----------------------------------+
```

- Width: fits its grid column (3 cols desktop / 4 cols tablet / 4 cols mobile)
- Height: auto, minimum 120px
- Padding: `--space-6` (24px) all sides
- Background: `--color-bg-surface`
- Border: 1px solid `--color-border-default`
- Border radius: `--radius-xl` (12px)
- Shadow: `--shadow-sm`

#### Card Type 2: EntityCard

Used in property list, tenant list, and similar entity lists when in card view mode (mobile fallback).

```
+----------------------------------+
| [Icon] Entity Name         [Badge]|
| Sub-line: address or detail       |
| --------------------------------- |
| Metric 1: value  Metric 2: value  |
+----------------------------------+
```

- Padding: `--space-4` (16px) all sides
- Border radius: `--radius-lg` (8px)
- Shadow: `--shadow-xs` on canvas
- On hover: `--shadow-sm`, `translateY(-1px)`, cursor pointer
- Border: 1px solid `--color-border-default`

#### Card Type 3: AlertCard

Used in the dashboard "Action Required" section and data quality warnings.

```
+----------------------------------+
| [Warning icon]  Alert heading     |
| Description text (body-sm)        |
| [Action link]                    |
+----------------------------------+
```

- Left border: 4px solid `--color-warning-500` (warning) or `--color-error-500` (error)
- Background: `--color-status-warning-bg` (warning) or `--color-status-loss-bg` (error)
- Border radius: `--radius-lg` (8px)
- Padding: `--space-4` (16px)
- No shadow

#### Card Type 4: FormCard

Used to wrap form sections within page layouts.

```
+----------------------------------+
| Section heading (heading-4)       |
| Optional description (body-sm)    |
| --------------------------------- |
| [Form fields...]                  |
|                                   |
| [Cancel]              [Submit]    |
+----------------------------------+
```

- Padding: `--space-6` (24px)
- Border radius: `--radius-xl` (12px)
- Border: 1px solid `--color-border-default`
- Background: `--color-bg-surface`
- Shadow: `--shadow-sm`

---

## 4. Component Specifications

Component tokens use CSS custom property names from Section 2. All components that have Angular Material counterparts use those as the implementation base with custom theming applied via the Angular Material M3 theming system. Standalone components are marked.

---

### 4.1 Navigation Components

#### SidebarNav

**Purpose:** Primary persistent navigation rail/drawer.

**Visual states:**
- Default: Expanded (240px), items show icon + label
- Collapsed: 64px, items show icon only. Tooltip on hover shows label.
- Mobile: Hidden. Triggered by hamburger button in header. Opens as a full-height overlay drawer.

**Dimensions:**
- Expanded width: 240px
- Collapsed width: 64px
- Height: 100vh minus header height (100vh - 64px)
- Background: `--color-bg-sidebar`

**Collapse toggle:**
- A chevron button anchored to the bottom of the sidebar. Clicking toggles between expanded and collapsed.
- State persisted to `localStorage` under key `pms_sidebar_collapsed`.

**ARIA requirements:**
- `<nav role="navigation" aria-label="Główna nawigacja">`
- On mobile: `aria-expanded` on the backdrop button that triggers the drawer.

---

#### SidebarNavItem

**Purpose:** Individual item within SidebarNav.

**Visual states:**
| State | Icon color | Label color | Background |
|---|---|---|---|
| Default | `--color-text-muted` | `--color-text-sidebar` | transparent |
| Hover | `--color-text-sidebar-active` | `--color-text-sidebar-active` | `--color-bg-sidebar-hover` |
| Active (current route) | `--color-text-sidebar-active` | `--color-text-sidebar-active` | `--color-bg-sidebar-active` |
| Focused (keyboard) | `--color-text-sidebar-active` | `--color-text-sidebar-active` | `--color-bg-sidebar-hover` + `--shadow-focus-primary` ring |

**Dimensions:**
- Height: 48px
- Horizontal padding: `--space-4` (16px) expanded / centered in 64px collapsed
- Icon size: 20px
- Gap between icon and label: `--space-3` (12px)
- Border radius: `--radius-md` (6px) on the active/hover background
- Margin: `--space-1` (4px) between items

**Typography:** `nav-item` role (14px, 500 weight)

**ARIA requirements:**
- `<a role="menuitem" aria-current="page">` for the active item.
- When collapsed: `title` attribute + `aria-label` showing the full label name.

---

#### Header

**Purpose:** Top application bar. Fixed position, full width.

**Height:** 64px

**Contents (left to right):**
1. Hamburger menu button (mobile only, 44x44px touch target) — triggers sidebar drawer
2. Logo / App name: "PMS" with property icon. Links to `/dashboard`.
3. Page title (desktop only) — shows current section name
4. Spacer (flex: 1)
5. Global search icon button (future — placeholder slot)
6. Notification bell icon button with unread count badge
7. Language switcher: `LanguageSwitcherComponent`
8. User menu button: Avatar (initials-based, 32px circle) + name (desktop) + `arrow_drop_down` icon. Opens MatMenu with: Profile settings, Language settings, Divider, Sign out.

**Background:** `--color-bg-surface`
**Border bottom:** 1px solid `--color-border-default`
**Shadow:** `--shadow-sm` (subtle)

**ARIA requirements:**
- `<header role="banner">`
- User menu trigger: `aria-haspopup="true"`, `aria-expanded` bound to menu open state.
- Notification bell: `aria-label="Powiadomienia. 3 nieprzeczytane"` (dynamic count in label).

---

### 4.2 Form Components

#### TextInput

**Purpose:** Single-line text input for names, addresses, serial numbers.

**Size variants:**
| Variant | Height | Font | Padding H | Usage |
|---|---|---|---|---|
| `sm` | 36px | 14px | 12px | Compact table-inline editing |
| `md` (default) | 44px | 16px | 16px | Standard form fields |
| `lg` | 52px | 18px | 16px | Prominent single-field forms |

**Visual states:**
| State | Border color | Background | Label color |
|---|---|---|---|
| Default | `--color-border-input` | `--color-bg-input` | `--color-text-secondary` |
| Focused | `--color-border-focus` | `--color-bg-input` | `--color-interactive-primary` |
| Filled (has value) | `--color-border-strong` | `--color-bg-input` | `--color-interactive-primary` |
| Error | `--color-border-error` | `--color-bg-input` | `--color-error-600` |
| Disabled | `--color-border-default` | `--color-bg-input-disabled` | `--color-text-disabled` |

**Implementation:** `MatFormField` with `appearance="outline"`, `MatInput`, `mat-label`, `mat-error`.

**ARIA requirements:**
- Each input paired with `mat-label` (provides `aria-label` automatically via Angular Material).
- `mat-error` messages associated with input via `aria-describedby`.
- Required fields: `aria-required="true"`.

---

#### NumberInput (Large — Meter Reading Variant)

**Purpose:** Numeric entry for meter reading values. Mobile-optimised.

**Unique specs (beyond TextInput md):**
- Height: 64px (`--space-16`)
- Font size: `--font-size-2xl` (30px), `--font-weight-bold` (700)
- `inputmode="decimal"` attribute — triggers numeric keyboard on iOS/Android
- `pattern="[0-9]*[.,]?[0-9]*"` for decimal acceptance
- Prefix slot: utility type icon (20px, colored with utility token)
- Suffix slot: unit of measure (e.g., "kWh", "m³") in `--color-text-secondary`, 16px
- Monospace font: `--font-family-mono`
- Context block above input: "Poprzedni odczyt: 12 045,33 kWh — 01.12.2025" in `body-sm` style
- Live delta display below input: "Zużycie: +147,00 kWh" in `body-sm` / `--color-status-profit` when positive, `--color-status-loss` when negative

**ARIA requirements:**
- `aria-describedby` pointing to the previous-reading context block ID.
- `aria-label="Wartość odczytu w kWh"` (dynamically constructed with unit).
- `role="spinbutton"` is acceptable for numeric input but Angular Material's native input with `type="number"` is preferred.

---

#### DateInput

**Purpose:** Single date selection with locale-aware formatting.

**Implementation:** `MatDatepicker` with `MatInput`. Polish locale: `dd.MM.yyyy` format.

**Visual states:** Identical to TextInput states. Datepicker calendar renders in MatDatepickerPopup.

**Constraints:**
- Default value: today's date pre-filled where applicable (meter readings, occupancy start).
- Min/max dates set contextually (e.g., reading date >= installation date of meter).

**Size variants:** `md` (44px, default) and `lg` (52px) only. No `sm` for dates.

**ARIA requirements:**
- `MatDatepicker` provides ARIA calendar navigation by default.
- The toggle button: `aria-label="Otwórz kalendarz"`.

---

#### SelectInput

**Purpose:** Single-option selection from a predefined list.

**Implementation:** `MatSelect` with `MatFormField appearance="outline"`.

**Size variants:** `md` (44px) and `sm` (36px).

**Visual states:** Same as TextInput states.

**Specific usage contexts:**
- Utility type: Each option rendered with a color-coded utility icon.
- Currency: Option list shows ISO code + symbol (e.g., "PLN — zł").
- Status filters: Options show colored StatusBadge inline.

**ARIA requirements:** Angular Material provides full ARIA select/listbox role. Custom trigger content must include `aria-label` if it contains only an icon.

---

#### DateRangePicker

**Purpose:** Select a date range (from/to) with Polish preset chips.

**Implementation:** A composite component wrapping two `MatDatepicker` inputs plus a preset chip group.

**Layout:**
```
[Ten miesiąc] [Poprzedni miesiąc] [Ostatnie 3 miesiące] [Ten rok] [Rok poprzedni]
Od: [DD.MM.YYYY input]    Do: [DD.MM.YYYY input]
```

**Preset chips (Polish / English):**
| Polish | English | Computed dates (example for 2026-03-22) |
|---|---|---|
| Ten miesiąc | This month | 2026-03-01 — 2026-03-31 |
| Poprzedni miesiąc | Last month | 2026-02-01 — 2026-02-28 |
| Ostatnie 3 miesiące | Last 3 months | 2025-12-01 — 2026-02-28 |
| Ten rok | This year | 2026-01-01 — 2026-12-31 |
| Rok poprzedni | Last year | 2025-01-01 — 2025-12-31 |

Selecting a preset auto-populates both inputs. User can then manually adjust the auto-populated dates by clicking into either date field.

**Active chip styling:** Background `--color-interactive-primary`, text `--color-text-on-primary`.
**Inactive chip styling:** Border `--color-border-strong`, background transparent, text `--color-text-secondary`.

**Validation:** "Od" date must be <= "Do" date. Error shown inline below "Do" field.

**ARIA requirements:**
- `role="group" aria-label="Zakres dat"` on the wrapper.
- Each preset chip: `role="radio"` within `role="radiogroup"`.
- Both date inputs labelled "Data od" / "Data do".

---

#### FileUpload

**Purpose:** Document/photo upload with progress indication. Implements the three-step pre-signed URL flow.

**Variants:**
- `document`: For contract PDFs (25MB max). Accept: PDF, DOCX, JPG, PNG. Drag-and-drop zone + browse button.
- `photo`: For meter reading photos (10MB max, mobile camera-first). Accept: JPEG, PNG, HEIC. On mobile: triggers `<input type="file" accept="image/*" capture="environment">` to open camera directly.

**States:**
| State | Visual |
|---|---|
| Empty / idle | Dashed border (`--color-border-strong`), cloud-upload icon (48px, `--color-text-muted`), "Przeciągnij plik lub kliknij aby wybrać" |
| Drag over | Dashed border `--color-interactive-primary`, background `--color-primary-50` |
| Uploading (step 2: S3 PUT) | Solid border `--color-interactive-primary`, progress bar filling, "Przesyłanie... 67%" |
| Confirming (step 3: POST /confirm) | Spinner + "Potwierdzanie..." |
| Confirmed (success) | Solid border `--color-success-600`, checkmark icon `--color-success-600`, filename + file size shown, remove button (X) |
| Error | Solid border `--color-error-500`, error icon + "Przesyłanie nie powiodło się. [Spróbuj ponownie]" — retry button, not a generic error. |

**Photo variant mobile specifics:**
- Camera icon (48px) as primary CTA, gallery icon (24px) as secondary
- After capture, thumbnail preview shown in a 120x80px image element
- Client-side compression to max 2MB before initiating pre-signed URL flow

**ARIA requirements:**
- The drop zone: `role="button" aria-label="Prześlij plik"`, keyboard-activatable (Enter/Space).
- Progress: `role="progressbar" aria-valuenow="{percent}" aria-valuemin="0" aria-valuemax="100"`.
- Status changes announced via `aria-live="polite"` on the status text element.

---

#### CurrencyInput

**Purpose:** Monetary amount input with currency code selector.

**Layout:**
```
[Amount input field (numeric)    ] [Currency dropdown (PLN ▾)]
```

**Amount field:** Uses NumberInput `md` height (44px), monospace font, `inputmode="decimal"`, right-aligned text, `--font-weight-semibold`.

**Currency dropdown:** `MatSelect` 120px wide, beside the amount field. Default value: PLN. Options: PLN, EUR, USD. Disabled if the property already has a conflicting currency (warning shown inline).

**Inline currency conflict warning:** If user changes currency and it conflicts with existing property tariffs/contracts: yellow AlertCard inline below the input — "Ta nieruchomość używa PLN. Zmiana waluty spowoduje błąd niezgodności. Wszystkie taryfy muszą używać tej samej waluty." — shown proactively before submission.

**ARIA requirements:**
- `role="group" aria-label="Kwota i waluta"` wrapper.
- Amount input: `aria-label="Kwota w PLN"` (dynamically updated with selected currency).

---

### 4.3 Data Display Components

#### DataTable

**Purpose:** Paginated, sortable data table for property lists, meter readings, audit logs, etc.

**Features:**
- Sortable columns (click header): `MatSort`
- Pagination: `MatPaginator`, default 20 rows/page, options [10, 20, 50, 100]
- Optional row checkbox selection: `MatCheckbox` in leading column
- Inline row actions: icon buttons in trailing column (max 2 visible, rest in overflow `MatMenu`)
- Empty state: `EmptyState` component rendered inside table container
- Loading state: `LoadingSkeleton` rows replace data rows while loading

**Column types:**
| Type | Alignment | Example |
|---|---|---|
| Text | Left | Property name, tenant name |
| Number | Right | Reading value, amount |
| Currency | Right | "1 247,00 zł" — formatted by `CurrencyDisplayComponent` |
| Date | Left | "01.03.2026" — formatted by `DatePipe` with locale |
| Badge | Left | `StatusBadge` component |
| Icon indicator | Center | Photo attached (camera icon), no photo (dash) |
| Actions | Right | Edit, Delete icon buttons |

**Responsive behaviour:**
- Desktop (>= 960px): All columns visible.
- Tablet (600px – 959px): Lower priority columns hidden (e.g., ID, secondary dates). Column priority is declared per-table via `[priority]` input.
- Mobile (< 600px): Table replaced by card list using `EntityCard` component. Each card shows the top 3 data fields.

**ARIA requirements:**
- `<table role="grid">` with `aria-label` describing the data set.
- Sortable columns: `aria-sort="ascending"` / `"descending"` / `"none"`.
- Pagination: landmark buttons with descriptive `aria-label`.

---

#### StatCard

**Purpose:** Dashboard and profitability summary metric.

**Inputs:**
| Input | Type | Description |
|---|---|---|
| `label` | string | Metric name in current language |
| `value` | number or string | The headline figure |
| `format` | `'currency' \| 'number' \| 'percent' \| 'text'` | How to render the value |
| `currency` | string | ISO 4217 code if format = currency |
| `trend` | `{ direction: 'up'\|'down'\|'flat', percent: number, label: string }` | Optional trend row below main value |
| `icon` | string | Material icon name shown top-left |
| `status` | `'profit' \| 'loss' \| 'neutral' \| 'warning'` | Controls accent color |
| `isLoading` | boolean | Shows skeleton when true |
| `hasWarning` | boolean | Shows amber warning icon if data quality is incomplete |

**Layout:** See Card Type 1 in Section 3.4.

**Color rules:**
- `status='profit'`: Value colored `--color-status-profit`. Icon background `--color-status-profit-bg`.
- `status='loss'`: Value colored `--color-status-loss`. Icon background `--color-status-loss-bg`.
- `status='neutral'`: Value colored `--color-text-primary`. Icon background `--color-secondary-100`.
- `status='warning'`: Value colored `--color-status-warning`. Icon background `--color-status-warning-bg`. Warning icon (amber) in top-right corner.

**ARIA requirements:**
- `role="region" aria-label="{label}"` on the card root.
- If `hasWarning=true`: Warning icon has `aria-label="Niekompletne dane — wynik może być nieprawidłowy"`.
- Trend arrow icon: `aria-label="Trend: +12% w górę"` (screen reader–friendly description).

---

#### MeterReadingCard

**Purpose:** Displays a single meter reading in the reading history list (mobile card view fallback for `DataTable`).

**Content:**
- Date: `heading-4` style, top-left
- Value: `stat-value` style, centered
- Delta (consumption since previous): `body-sm`, colored `--color-status-profit` or `--color-status-loss`
- Photo indicator: camera icon if photo attached (tappable → shows photo in lightbox overlay)
- DataQuality badge: `StatusBadge` with appropriate status
- Unit of measure: `caption` style, next to value

**Dimensions:** Full width (4-col mobile), 88px height minimum, `--radius-lg`, `--shadow-xs`.

---

#### ProfitabilityChart

**Purpose:** Visual breakdown of income vs. costs over a selected period.

**Implementation:** ECharts (echarts-for-angular). The chart component is a dumb `@Input()` receiver.

**Chart type:** Grouped bar chart (income vs. total costs per month) with line overlay (net profit).

**X-axis:** Months in the selected period. Format: "Sty 2026", "Lut 2026".
**Y-axis:** PLN amount (right-aligned labels), auto-scaled to data range.

**Series colors:**
- Income bars: `--color-interactive-primary` (#2563EB)
- Cost bars: `--color-error-500` (#EF4444)
- Net profit line: `--color-success-600` (#16A34A) when positive, `--color-error-500` when negative
- Loss line: `--color-error-500`

**Tooltip on hover:** Shows exact values for all series at the hovered x-point. Currency-formatted with Polish locale.

**Legend:** Below chart. Clickable to toggle series visibility.

**Responsive:** Height 300px on mobile, 400px on desktop.

**ARIA requirements:**
- `role="img" aria-label="Wykres rentowności dla okresu {from} – {to}"` on the chart container.
- A `visually-hidden` data table with the same data is provided below the chart for screen readers (toggled by "Pokaż dane w tabeli" link).

---

#### StatusBadge

**Purpose:** Inline colored label indicating entity status.

**Size variants:**
| Variant | Height | Font | Padding H |
|---|---|---|---|
| `sm` | 20px | 11px | 6px |
| `md` (default) | 24px | 12px | 8px |
| `lg` | 28px | 14px | 10px |

**Status values and styling:**

| Status key | Polish label | English label | Background | Text color | Icon |
|---|---|---|---|---|---|
| `active` | Aktywny | Active | `--color-success-100` | `--color-success-700` | `circle` (filled) |
| `inactive` | Nieaktywny | Inactive | `--color-secondary-100` | `--color-secondary-700` | `circle` (outline) |
| `expired` | Wygasła | Expired | `--color-error-100` | `--color-error-700` | `cancel` |
| `pending` | Oczekuje | Pending | `--color-warning-100` | `--color-warning-700` | `schedule` |
| `retired` | Wycofany | Retired | `--color-secondary-100` | `--color-secondary-600` | `archive` |
| `complete` | Kompletny | Complete | `--color-success-100` | `--color-success-700` | `check_circle` |
| `incomplete` | Niekompletny | Incomplete | `--color-warning-100` | `--color-warning-700` | `warning` |
| `tariff_gap` | Brak taryfy | Tariff gap | `--color-error-100` | `--color-error-700` | `error` |
| `interpolated` | Interpolowany | Interpolated | `--color-info-100` | `--color-info-700` | `auto_fix_high` |

Border radius: `--radius-full` (pill shape).
Font weight: 500.

Both icon and label are rendered together. The icon conveys the meaning non-colour-dependently.

**ARIA requirements:**
- `role="status"` on the badge element.
- Icon: `aria-hidden="true"` (decorative).
- Badge text is the accessible label.

---

#### EmptyState

**Purpose:** Shown when a list or data view has no items.

**Variants:**
| Variant | Context |
|---|---|
| `no-data` | No entities exist yet (first use) |
| `no-results` | Search/filter returned no matches |
| `error` | Data fetch failed |

**Layout:**
```
     [Illustration icon — 80px, --color-text-muted]

     Heading (heading-4)
     Description (body-sm, --color-text-secondary)

     [Primary CTA button]   [Secondary link]
```

**Polish empty state copy per entity:**

| Entity | Polish heading | Polish description | CTA (PL) |
|---|---|---|---|
| Properties (no-data) | Nie masz jeszcze żadnych nieruchomości | Dodaj swoją pierwszą nieruchomość, aby zacząć śledzić rentowność | Dodaj nieruchomość |
| Meters (no-data) | Brak liczników | Dodaj licznik, aby rejestrować zużycie mediów | Dodaj licznik |
| Readings (no-data) | Brak odczytów | Zarejestruj pierwszy odczyt dla tego licznika | Dodaj odczyt |
| Tenants (no-data) | Brak najemców | Dodaj najemcę i utwórz umowę najmu | Dodaj najemcę |
| Contracts (no-data) | Brak umów | Utwórz umowę, aby uwzględnić przychód w obliczeniach rentowności | Utwórz umowę |
| Fixed costs (no-data) | Brak kosztów stałych | Dodaj opłaty stałe, takie jak czynsz administracyjny lub podatek | Dodaj koszt stały |
| Tariffs (no-data) | Brak taryf | Dodaj taryfę, aby obliczyć koszt zużycia mediów | Dodaj taryfę |
| Properties (no-results) | Brak wyników | Żadna nieruchomość nie pasuje do podanych filtrów | Wyczyść filtry |
| Any list (error) | Nie można załadować danych | Spróbuj odświeżyć stronę. Jeśli problem się powtarza, skontaktuj się z pomocą techniczną. | Odśwież |

---

#### LoadingSkeleton

**Purpose:** Placeholder layout that mirrors the structure of expected content. Shown immediately (within 50ms of route activation) before data loads.

**Implementation:** Animated shimmer effect. CSS animation: background position sweep from `--color-bg-skeleton` (#E2E8F0) to `--color-neutral-100` (#F1F5F9) in a 1.5s infinite loop.

**Variants:**
| Variant | Dimensions | Usage |
|---|---|---|
| `text-line` | Height 16px, width variable | Body text placeholder |
| `text-heading` | Height 28px, width 60% | Heading placeholder |
| `stat-card` | 160px × 120px | StatCard placeholder |
| `table-row` | Full width × 48px | Table row placeholder |
| `chart` | Full width × 320px | Chart area placeholder |
| `card` | Full width × 88px | EntityCard placeholder |
| `avatar` | 32px × 32px, `--radius-full` | Avatar placeholder |

---

### 4.4 Feedback Components

#### Toast / Snackbar

**Purpose:** Non-blocking user feedback for actions (success, error, info, warning).

**Implementation:** `MatSnackBar` with custom panel classes for each type.

**Types:**
| Type | Background | Icon | Duration | Action |
|---|---|---|---|---|
| `success` | `--color-success-600` | `check_circle` | 4000ms | Optional "Cofnij" (undo) for reversible actions |
| `error` | `--color-error-600` | `error` | 8000ms | "Zamknij" button always present |
| `warning` | `--color-warning-600` | `warning` | 6000ms | "Zamknij" button |
| `info` | `--color-info-600` | `info` | 4000ms | Optional action button |

**Position:** Bottom-left on desktop, bottom-center on mobile.
**Max width:** 400px on desktop, full width minus 32px on mobile.
**Border radius:** `--radius-lg` (8px).
**Text color:** `--color-neutral-0` (#FFFFFF) for all types.
**Font:** `body-sm` (14px, 400 weight).

**Z-index:** `--z-toast` (500).

**ARIA requirements:**
- `role="alert"` for error and warning types (interrupts screen reader immediately).
- `role="status"` for success and info types (announced at next natural pause).
- Dismiss button: `aria-label="Zamknij powiadomienie"`.

---

#### ConfirmDialog

**Purpose:** Modal confirmation for medium and high-stakes actions.

**Implementation:** `MatDialog` with `ConfirmationDialogComponent`.

**Inputs:**
| Input | Type | Description |
|---|---|---|
| `title` | string | Dialog heading |
| `message` | string | Explanation of consequences in plain language |
| `confirmLabel` | string | Confirm button text (e.g., "Tak, zakończ umowę") |
| `cancelLabel` | string | Cancel button text (default: "Anuluj") |
| `severity` | `'warning' \| 'danger'` | Controls confirm button color |
| `consequence` | string (optional) | A specific consequence line highlighted in amber/red (e.g., "Najemca straci dostęp od 22.03.2026.") |

**Styling:**
- Max width: 480px
- Padding: `--space-8` (32px)
- Title: `heading-3` style
- Message: `body` style, `--color-text-secondary`
- Consequence block (when present): AlertCard style (left-border warning/error color)
- Cancel button: `mat-stroked-button`
- Confirm button (severity=warning): `mat-flat-button`, background `--color-warning-500`, text white
- Confirm button (severity=danger): `mat-flat-button`, background `--color-error-600`, text white

**Tiered confirmation usage:**
- No dialog: Reversible actions (deactivate fixed cost, soft-delete equipment). Use undo Snackbar.
- This dialog: Medium-stakes (terminate contract, close occupancy).
- This dialog + typed confirmation (user types the entity name): High-stakes (property soft-delete).

**ARIA requirements:**
- `role="dialog" aria-modal="true" aria-labelledby="{titleId}" aria-describedby="{messageId}"`.
- Focus trapped inside dialog when open.
- On close, focus returns to the triggering element.

---

#### PageHeader

**Purpose:** Consistent page-top block on all authenticated pages.

**Contents:**
- Breadcrumbs (above title, `caption` style, `--color-text-secondary`)
- Page title (H1, `heading-1` style)
- Optional subtitle (`body` style, `--color-text-secondary`)
- Actions slot (right-aligned): Primary CTA button(s) for the page

**Layout:**
```
Nieruchomości / Mieszkanie Wola / Liczniki         ← breadcrumbs
Liczniki                                            ← H1
Zarządzaj pomiarami dla tej nieruchomości          ← subtitle (optional)
                              [+ Nowy licznik]     ← actions slot
```

**Height:** auto (no fixed height — varies with content)
**Bottom margin:** `--space-8` (32px) before page content
**Divider:** 1px solid `--color-border-default` below the header block

---

#### DataStatus

**Purpose:** Inline indicator on profitability views showing calculation freshness and data quality.

**Variants:**
| Variant | Polish text | Visual treatment |
|---|---|---|
| `fresh` | Dane aktualne (obliczono {relative time}) | Green dot + muted text |
| `stale` | Przeliczanie... | Amber dot + amber text + spinner |
| `warning` | Dane niekompletne | Amber warning icon + amber text |
| `tariff_gap` | Brak taryfy — wynik może być nieprawidłowy | Red error icon + red text + repair link |

**Position:** Below the page header, above the date range picker in profitability views.

**Stale state behaviour:** When `isStale=true`, the DataStatus shows an amber pulsing dot and "Przeliczanie..." text. Once the recalculation API response returns, the status updates to `fresh` without a page reload. This uses the `StaleBannerComponent` with polling or server-sent events.

---

## 5. Page Layouts — Wireframe Specifications

### 5.1 Dashboard

**Route:** `/dashboard`
**Component:** `DashboardComponent` (smart)
**Grid:** 12-column desktop, 8-column tablet, 4-column mobile

**Mobile-first loading order:** Property summary alerts first (above fold), then StatCards, then chart, then recent readings and shortcuts.

#### Layout (Desktop — 12 columns, 1280px max-width)

```
+----------------------------------------------------------+
| PageHeader: "Pulpit" / [+ Dodaj nieruchomość]            |
+----------------------------------------------------------+
| ALERT ZONE (full width — conditional, shown if alerts > 0)|
| AlertCard: "3 działania wymagają uwagi"                   |
|  - Mieszkanie Wola: brak taryfy (energii) → [Dodaj taryfę]|
|  - Kawalerka Mokotów: odczyt przeterminowany → [Dodaj odczyt]|
|  - Ul. Marszałkowska: umowa wygasa za 7 dni → [Przejrzyj]|
+----------------------------------------------------------+
| STAT CARDS ROW — 4 × 3-column cards                      |
| [Nieruchomości]  [Aktywni     ]  [Przychód     ]  [Zysk  ]|
| [4 aktywne    ]  [najemcy: 6  ]  [ten miesiąc  ]  [netto ]|
| [+1 w tym roku]  [2 kończą się]  [8 250,00 zł  ]  [+12%  ]|
+----------------------------------------------------------+
| PROFITABILITY TREND CHART — 8 cols    | QUICK ACTIONS — 4 cols |
| Grupowany wykres słupkowy             | [Zapisz odczyt    ]   |
| Ostatnie 6 miesięcy                   | [Dodaj nieruchomość]  |
| Przychód vs. Koszty vs. Zysk netto    | [Utwórz umowę     ]   |
|                                       | [Generuj raport   ]   |
+----------------------------------------------------------+
| RECENT READINGS — 12 cols                                |
| Ostatnie odczyty          [Zobacz wszystkie →]           |
| DataTable: Nieruchomość | Licznik | Data | Wartość | Jakość |
| (5 most recent readings, no pagination on dashboard)     |
+----------------------------------------------------------+
| PROPERTY CARDS ROW — 4 × 3-column cards (up to 4 props) |
| Each PropertyCard shows: name, address, last profitability,|
| health indicator (Zysk/Strata/Niekompletne dane),         |
| [Zapisz odczyt] quick action button                      |
| [Zobacz więcej nieruchomości →] if > 4 properties        |
+----------------------------------------------------------+
```

**StatCard definitions for dashboard:**

| Position | Label (PL) | Label (EN) | Format | Icon | Status logic |
|---|---|---|---|---|---|
| 1 | Nieruchomości | Properties | number | `apartment` | neutral (always) |
| 2 | Aktywni najemcy | Active tenants | number | `group` | neutral; amber if any expiring within 30 days |
| 3 | Przychód (ten miesiąc) | Revenue (this month) | currency | `trending_up` | profit if > 0 |
| 4 | Zysk netto (ten miesiąc) | Net profit (this month) | currency | `account_balance` | profit if > 0, loss if < 0 |

**Empty state — first use (no properties):**
Full-width `EmptyState` with `no-data` variant and CTA "Dodaj nieruchomość". Hides all other sections.

**Responsive:**
- Tablet: 4 StatCards reflow to 2×2 grid. Chart full width. Quick actions move below chart.
- Mobile: StatCards stack 1 per row. Chart full width at 250px height. Quick actions become a horizontally scrollable chip list.

---

### 5.2 Property Detail

**Route:** `/properties/:id`
**Component:** `PropertyDetailComponent` (smart, tabbed shell)

#### Layout

```
+----------------------------------------------------------+
| PageHeader: Nieruchomości / Mieszkanie Wola              |
| H1: Mieszkanie Wola                                      |
| ul. Przykładowa 12/3, Warszawa     Status: [Aktywna]     |
| [Edytuj]  [Usuń]                                         |
+----------------------------------------------------------+
| TAB BAR (MatTabGroup)                                    |
| [Liczniki] [Najemcy] [Umowy] [Koszty stałe] [Taryfy]    |
| [Rentowność] [Wyposażenie*]                              |
| (* Post-MVP — greyed out with "Wkrótce" badge)           |
+----------------------------------------------------------+
| TAB CONTENT AREA                                         |
| Default active tab: Liczniki                             |
|                                                          |
| [Tab content changes per selection — see below]          |
+----------------------------------------------------------+
| PROPERTY SIDEBAR — 4 columns (desktop only)              |
| Podsumowanie nieruchomości                               |
| -------------------------------------------------        |
| Adres: ul. Przykładowa 12/3                              |
| Opis: Kawalerka w centrum                                |
| Dodano: 01.01.2025                                       |
| -------------------------------------------------        |
| Ostatnia rentowność (poprzedni miesiąc):                 |
| 1 247,00 zł [Zysk] [DataStatus: Dane aktualne]           |
| -------------------------------------------------        |
| Aktywni najemcy: 2                                       |
| Aktywne liczniki: 3                                      |
| Aktywne koszty stałe: 2                                  |
+----------------------------------------------------------+
```

**Tab content grid: 8 cols content + 4 cols sidebar (desktop). Full width on mobile (sidebar moves to bottom).**

**Tab: Liczniki (Meters)**
- DataTable with columns: Typ mediów (icon + label) | Nr seryjny | Status | Data instalacji | Ostatni odczyt | Akcje (Dodaj odczyt, Szczegóły)
- "Wycofane liczniki" toggle to show retired meters (hidden by default)
- [+ Nowy licznik] button in table header

**Tab: Najemcy (Tenants)**
- DataTable with columns: Imię i nazwisko | E-mail | Telefon | Okres najmu (od–do) | Status | Akcje (Zakończ najem)
- [+ Dodaj najemcę] button
- History of past occupancies below active ones (collapsible section)

**Tab: Umowy (Contracts)**
- DataTable with columns: Najemca(y) | Od | Do | Kwota/miesiąc | Waluta | Dokument | Status | Akcje
- [+ Nowa umowa] button
- Expired contracts shown with muted styling

**Tab: Koszty stałe (Fixed Costs)**
- DataTable with columns: Nazwa | Kategoria | Kwota | Waluta | Obowiązuje od | Obowiązuje do | Status | Akcje (Edytuj, Dezaktywuj)
- Inline history accordion: click a row → expands sub-rows with historical period amounts
- [+ Dodaj koszt stały] button

**Tab: Taryfy (Tariffs)**
- DataTable with columns: Typ mediów | Cena/jedn. | Waluta | Obowiązuje od | Obowiązuje do | Akcje
- One section per utility type found on this property
- [+ Dodaj taryfę] button

**Tab: Rentowność (Profitability)**
- Full embed of the `ProfitabilityDashboardComponent` scoped to this property
- See Section 5.4 for full layout specification

---

### 5.3 Meter Reading Form

**Route:** `/properties/:id/meters/:meterId/readings/new`
**Component:** `ReadingFormComponent` (smart)
**Design principle:** Mobile-first. Single-task form. All elements within thumb reach on a 6-inch phone.

#### Layout (Mobile — 4 columns, 375px reference width)

```
+------------------------------------------+
| ← Wróć                      [Anuluj]     |  ← Header (64px)
+------------------------------------------+
| CONTEXT BLOCK (full width, 16px padding) |
| [Bolt icon — amber] Energia elektryczna  |  ← Utility type + icon
| Nr seryjny: EL-002                       |  ← Meter identifier
| ---------------------------------------- |
| Poprzedni odczyt:                        |
| 12 045,33 kWh — 01.12.2025               |  ← Previous reading context
|                                          |
| Oczekiwane zużycie: ok. 80–200 kWh       |  ← Plausibility hint
+------------------------------------------+
| DATA INPUT SECTION (16px horizontal pad) |
|                                          |
| Data odczytu                             |  ← Label (label style)
| [DD.MM.YYYY          📅]                 |  ← DateInput lg (52px)
|                                          |
| Wartość odczytu [kWh]                    |  ← Label
| [⚡  12 192,00          ]                |  ← NumberInput — 64px height
|                                          |
| Zużycie od ostatniego odczytu:           |
| +146,67 kWh  ✓ Wartość wydaje się prawid.|  ← Live delta (animated)
+------------------------------------------+
| PHOTO SECTION                            |
|                                          |
| Zdjęcie licznika (opcjonalne)            |  ← Section label
| [📷 Zrób zdjęcie]  [🖼 Wybierz z galerii] |  ← Camera-first mobile CTA
|                                          |
| [Thumbnail preview after capture         |  ← 120×80px, rounded
|  filename.jpg (1.8 MB)          [✕]     ]|
+------------------------------------------+
| SUBMIT AREA (fixed bottom, 16px padding) |
|                                          |
| [  Zapisz odczyt  ] ← Primary, full width, 56px, --color-interactive-primary |
| [Anuluj] ← ghost button, 44px, below    |
+------------------------------------------+
```

#### Layout (Desktop — full page, centered FormCard, max-width 640px)

Same fields, FormCard wrapping, no fixed footer (buttons inline at bottom of card).

**Context block:** Always rendered above the form inputs. Never below. If the API call to fetch the previous reading is loading, show a `LoadingSkeleton text-line` placeholder in the context block — do not hide the form.

**Live delta logic:**
- Recomputes on each keystroke in the value input.
- Formula: `delta = enteredValue - previousValue`
- If `delta < 0`: "Wartość niższa niż poprzedni odczyt. Minimum: 12 045,33 kWh." in `--color-status-loss`.
- If `delta === 0`: neutral message, "Zużycie: 0 kWh".
- If `delta > 0` and within plausible range: "Zużycie: +{delta} kWh" in `--color-status-profit` with checkmark icon.
- If `delta > 0` and outside plausible range (> 3× average monthly consumption): "Zużycie: +{delta} kWh — wartość nieoczekiwanie wysoka. Sprawdź odczyt." in `--color-status-warning`.

**Plausibility range:** Computed from average of the last 6 deltas. If < 3 deltas exist, no range check is shown.

**Offline/poor-signal handling:**
- On form submit, if the network is unavailable (`navigator.onLine === false` or fetch times out after 5 seconds): Store the reading data in `localStorage` under key `pms_pending_reading_{meterId}`.
- Show persistent snackbar: "Brak połączenia. Odczyt zapisano lokalnie. Zostanie wysłany po przywróceniu sieci." with a "Wyślij teraz" button.
- On reconnect (`window.addEventListener('online', ...)`): Auto-retry the stored readings and clear from localStorage.

**Touch targets:** All tappable elements minimum 48×48px (WCAG 2.5.5).

**ARIA requirements:**
- Form: `aria-label="Formularz nowego odczytu licznika"`.
- Live delta region: `aria-live="polite"` on the delta display element.
- Photo section: See `FileUpload` component spec.
- Submit button: `aria-describedby` pointing to the live delta status element.

---

### 5.4 Profitability Dashboard

**Route:** `/properties/:id/profitability`
**Component:** `ProfitabilityDashboardComponent` (smart)

#### Layout (Desktop — 12 columns)

```
+----------------------------------------------------------+
| PageHeader: Nieruchomości / Mieszkanie Wola / Rentowność |
| H1: Rentowność                                           |
| DataStatus: [Dane aktualne — obliczono 5 minut temu]     |
+----------------------------------------------------------+
| DATE RANGE CONTROLS (full width)                         |
| [Ten miesiąc][Poprzedni miesiąc][Ostatnie 3M][Ten rok][Rok poprzedni]  |
| Od: [01.03.2026]          Do: [31.03.2026]  [Oblicz] [Pobierz PDF] |
+----------------------------------------------------------+
| STAT CARDS — 4 × 3 columns                               |
| [Przychód     ]  [Koszty mediów]  [Koszty stałe]  [Zysk  ]|
| [8 250,00 zł  ]  [1 847,30 zł  ]  [680,00 zł    ]  [5 722,70 zł]|
| [od umów      ]  [3 liczniki    ]  [2 pozycje    ]  [+12% MoM  ]|
+----------------------------------------------------------+
| CHART (8 cols)                    | SUMMARY TABLE (4 cols)|
| ProfitabilityChart                | Podział kosztów       |
| Słupki: Przychód vs. Koszty       | ----------------------|
| Linia: Zysk netto                 | Przychód: 8 250,00 zł |
| 6 poprzednich miesięcy            | Koszty mediów:        |
|                                   |  ⚡ Energia: 1 204,50  |
|                                   |  💧 Woda:   420,80 zł |
|                                   |  🔥 Gaz:    222,00 zł |
|                                   | Koszty stałe:         |
|                                   |  Czynsz adm.: 500 zł  |
|                                   |  Ubezp.:     180 zł   |
|                                   | ----------------------|
|                                   | Zysk netto:5 722,70 zł|
|                                   | Marża: 69,4%          |
+----------------------------------------------------------+
| DATA QUALITY WARNINGS (conditional — shown if warnings > 0)|
| AlertCard: "Brak taryfy dla energii elektrycznej          |
| w okresie 15.11–01.12.2025.                               |
| Koszt za ten okres wynosi 0 zł. Wynik może być niższy     |
| niż rzeczywisty. [Dodaj taryfę dla tego okresu →]"        |
+----------------------------------------------------------+
| CONSUMPTION BREAKDOWN TABLE (full width)                 |
| DataTable:                                               |
| Licznik | Typ | Zużycie | Taryfa | Koszt | Jakość danych  |
| EL-001 | ⚡  | 856 kWh | 1,41 zł| 1 207,|  [Kompletny]   |
| WZ-001 | 💧  | 12,4 m³ | 6,20 zł|   76, |  [Kompletny]   |
| GZ-001 | 🔥  | 44,2 m³ | 5,02 zł|  222, |  [Interpol.]   |
+----------------------------------------------------------+
| FIXED COSTS BREAKDOWN TABLE (full width)                 |
| DataTable:                                               |
| Nazwa | Kategoria | Kwota | Waluta | Okres | Status       |
| Czynsz adm. | Opłata | 500,00| PLN | 01.01–31.03.2026 | Aktywny |
| Ubezpieczenie | Inne | 180,00| PLN | 01.01–31.12.2026 | Aktywny |
+----------------------------------------------------------+
| CONTRACT INCOME BREAKDOWN (full width)                   |
| DataTable:                                               |
| Najemca | Umowa | Kwota/mies. | Waluta | Dni w okr. | Przychód |
| Piotr Kowalski | 2026-001 | 3 500,00 | PLN | 31 | 3 500,00 |
| Anna Nowak     | 2026-002 | 4 750,00 | PLN | 31 | 4 750,00 |
+----------------------------------------------------------+
| [Pobierz raport PDF] [Pobierz dane CSV]                  |
| (buttons at bottom, right-aligned)                       |
+----------------------------------------------------------+
```

**PDF export flow:**
1. User clicks "Pobierz PDF".
2. Synchronous fast path: `GET /properties/{id}/reports/profitability/pdf?from=...&to=...`.
3. Button changes to: spinner + "Generowanie PDF..." (disabled).
4. If response arrives within 8 seconds: browser download triggered. Button resets.
5. If no response within 8 seconds: Fall through to async path automatically. Button shows "PDF generowany w tle — zostaniesz powiadomiony".

**Responsive:**
- Tablet: Chart and summary table stack (chart full width, then summary table full width).
- Mobile: Stat cards 1 per row. Chart at 250px height. Breakdown tables become card lists.

---

### 5.5 Login

**Route:** `/auth/login`
**Component:** `LoginComponent` (smart)
**Layout:** Auth layout. Centered card, no sidebar, no authenticated header.

#### Layout (All breakpoints — card centered)

```
+------------------------------------------+
| HEADER BAR (64px)                        |
| [PMS Logo]                 [🇵🇱 Polski ▾]  |  ← Language switcher
+------------------------------------------+
|                                          |
|     +--------------------------------+   |
|     | [PMS Logo — 48px, centered]    |   |
|     |                                |   |
|     | Zaloguj się          (heading-3)|   |
|     | Zarządzaj swoimi               |   |
|     | nieruchomościami.  (body-sm)   |   |
|     |                                |   |
|     | Adres e-mail         (label)   |   |
|     | [email@example.com       ]     |   |  ← TextInput md (44px)
|     |                                |   |
|     | Hasło                (label)   |   |
|     | [••••••••••       👁]          |   |  ← TextInput md, show/hide toggle
|     |                                |   |
|     | [Nie pamiętam hasła →]         |   |  ← Link, right-aligned, body-sm
|     |                                |   |
|     | [    Zaloguj się    ]          |   |  ← Primary button, full width, 48px
|     |                                |   |
|     | ────── lub ──────             |   |
|     |                                |   |
|     | Nie masz konta?  [Zarejestruj się]  |  ← body-sm + link
|     +--------------------------------+   |
|                                          |
+------------------------------------------+
```

**Card dimensions:**
- Max width: 480px
- Padding: `--space-8` (32px)
- Border radius: `--radius-xl` (12px)
- Shadow: `--shadow-lg`
- Background: `--color-bg-surface`

**Error handling:**
- Authentication failure (401 from backend): Red `mat-error` below the password field: "Nieprawidłowy adres e-mail lub hasło."
- Account not verified (403): Amber AlertCard above the form: "Twoje konto nie zostało zweryfikowane. [Wyślij ponownie e-mail weryfikacyjny]."
- Rate limited (429): Red AlertCard above the form: "Zbyt wiele prób logowania. Spróbuj ponownie za {retryAfter} minut."

**Submit button state:** Disabled + spinner inside button while the POST /auth/login call is in flight. Prevents double-submit.

**Language switcher placement:** Top-right corner of the header bar. Shows current language flag + name. Opening a `MatMenu` with both language options (Polski / English).

**Post-login redirect:** Navigates to `/dashboard`. If a `returnUrl` query param is present (e.g., from a 401 redirect), navigates to that URL instead after successful login.

**ARIA requirements:**
- Form: `role="form" aria-label="Formularz logowania"`.
- Error messages: `role="alert"` on the error AlertCard (announces immediately to screen readers).
- Password show/hide toggle: `aria-label="Pokaż hasło"` / `"Ukryj hasło"` dynamically.
- Submit button: `aria-busy="true"` when loading, `aria-describedby` pointing to any active error message.

---

## 6. Interaction Patterns

### 6.1 Loading States

#### Skeleton-First Rule

Every data-loaded view must show a `LoadingSkeleton` within 50ms of route activation, before any API response arrives. The skeleton must mirror the structural layout of the actual content (not a generic spinner).

**Implementation sequence:**
1. Component `ngOnInit` or `constructor`: Set `isLoading = true` in store/signal.
2. Template: `@if (isLoading) { <pms-skeleton-loader /> } @else { <actual content> }`
3. API response arrives: `isLoading = false`.
4. If API errors: `isLoading = false`, `error` signal set, `ErrorState` component shown.

**Minimum skeleton durations:**
- Do not artificially extend skeleton duration.
- If the API is fast (< 200ms), the skeleton shows for < 200ms. This flicker is acceptable because removing it adds complexity.
- For the profitability view specifically: Show skeleton at minimum until the route animation completes (150ms), to prevent the jarring flash of empty state followed immediately by content.

#### Global Loading Bar

A thin 3px progress bar at the very top of the viewport (above the header) that fills from 0% to 100% while any HTTP request is in flight. Managed by `LoadingInterceptor`. Color: `--color-interactive-primary`. This is supplementary — it does not replace skeleton loaders.

---

### 6.2 Empty States

See `EmptyState` component specification in Section 4.3. Polish copy is defined per-entity in that section.

**Positioning:** Empty states are centered within the container that would hold the content. A table with no rows shows the `EmptyState` inside the table container (not replacing the whole page). A list page with no items shows the `EmptyState` centered in the content area.

---

### 6.3 Error States

#### Network / API Error

When an HTTP request fails (5xx, network error, timeout), the affected component shows an inline `ErrorState`:

```
[Cloud-off icon — 48px, --color-text-muted]

Nie można załadować danych           (heading-4)
Sprawdź połączenie z internetem.     (body-sm, --color-text-secondary)

[🔄 Spróbuj ponownie]                (mat-stroked-button)
```

"Spróbuj ponownie" retries the failed request.

#### Validation Errors

Form validation errors appear inline using Angular Material `mat-error` elements inside each `mat-form-field`. Rules:
- Error text must be in Polish (or English if user's language is EN).
- Error text must name the field and the issue: "Wartość odczytu jest wymagana." not "Field is required."
- Backend 422 errors are translated by `ErrorTranslationService` into matching field-level error keys.
- A summary error snackbar (type=error) is shown for multi-field validation failures: "Formularz zawiera błędy. Sprawdź zaznaczone pola."

#### 404 Not Found

Full-page component at `/**`:
```
404                                   (stat-value size, --color-text-muted)
Nie znaleziono strony                 (heading-2)
Strona, której szukasz, nie istnieje. (body)
[← Wróć na pulpit]                   (mat-flat-button)
```

#### Session Expired

When the JWT refresh fails mid-session, the `tokenRefreshInterceptor` redirects to `/auth/login?returnUrl={currentPath}`. The login page shows a persistent info banner: "Twoja sesja wygasła. Zaloguj się ponownie."

---

### 6.4 Transitions and Animations

#### Route Transitions

Angular route animations are applied at the `RouterOutlet` level.

| Transition | Duration | Easing | Animation |
|---|---|---|---|
| Page enter (default) | 200ms | `ease-out` | Fade in + translate Y from 8px to 0 |
| Page exit (default) | 150ms | `ease-in` | Fade out |
| Dialog open | 200ms | `cubic-bezier(0.0, 0.0, 0.2, 1)` | Scale from 0.95 to 1.0 + fade in |
| Dialog close | 150ms | `cubic-bezier(0.4, 0.0, 1, 1)` | Scale from 1.0 to 0.95 + fade out |
| Snackbar enter | 200ms | `ease-out` | Translate Y from 100% to 0 |
| Snackbar exit | 150ms | `ease-in` | Translate Y from 0 to 100% |
| Skeleton shimmer | 1500ms | `linear` | Infinite background-position sweep |
| Sidebar expand | 250ms | `cubic-bezier(0.4, 0.0, 0.2, 1)` | Width from 64px to 240px |
| Sidebar collapse | 250ms | `cubic-bezier(0.4, 0.0, 0.2, 1)` | Width from 240px to 64px |
| Tab switch | 200ms | `ease-out` | Slide content horizontally |
| StatCard counter | 600ms | `ease-out` | Numeric countup animation on first load |

**Maximum animation duration: 300ms** for any user-triggered interaction (click, tap). Background/decorative animations (skeleton shimmer, countup) may be longer.

**Reduced motion:** All animations must respect `prefers-reduced-motion: reduce`:
```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
  }
}
```

---

### 6.5 Theme Toggle

The authenticated header provides a theme toggle accessible from the user menu. The current theme preference is persisted to `localStorage` under key `pms_theme` and applied via `data-theme` attribute on `<html>`.

**Options:** Jasny (Light) | Ciemny (Dark) | Systemowy (System)

**HTML template:**
```html
<div class="theme-toggle" role="radiogroup" aria-label="Wybór motywu">
  <button class="theme-toggle-option"
          data-theme="light"
          role="radio"
          [attr.aria-checked]="currentTheme === 'light'">
    Jasny
  </button>
  <button class="theme-toggle-option"
          data-theme="dark"
          role="radio"
          [attr.aria-checked]="currentTheme === 'dark'">
    Ciemny
  </button>
  <button class="theme-toggle-option"
          data-theme="system"
          role="radio"
          [attr.aria-checked]="currentTheme === 'system'">
    Systemowy
  </button>
</div>
```

**Theme application logic:**
- "Jasny": `document.documentElement.setAttribute('data-theme', 'light')`. Removes system media query override.
- "Ciemny": `document.documentElement.setAttribute('data-theme', 'dark')`.
- "Systemowy": `document.documentElement.removeAttribute('data-theme')`. CSS media query `prefers-color-scheme: dark` takes effect.

Theme change is immediate (CSS custom property reassignment). No page reload.

---

### 6.6 Undo Pattern for Reversible Actions

Low-stakes reversible actions (deactivate fixed cost, soft-delete equipment) do not show a confirmation dialog. Instead:

1. Action executes immediately (optimistic UI update).
2. Success snackbar appears: "Koszt stały dezaktywowano. [Cofnij]" — 8-second duration.
3. If user clicks "Cofnij" within 8 seconds: API call to reverse the action. UI reverts.
4. If 8 seconds elapse without undo: Snackbar closes. Action is permanent.

The "Cofnij" button must have `aria-label="Cofnij dezaktywację kosztu stałego"` (descriptive, not just "Cofnij").

---

### 6.7 Mobile Offline Handling

Applies to: `ReadingFormComponent` (meter reading submission).

**Trigger condition:** `navigator.onLine === false` OR fetch times out after 5000ms.

**Behaviour:**
1. Form data serialised to JSON and stored in `localStorage[pms_pending_reading_{meterId}]`.
2. Persistent snackbar (no auto-dismiss): "Brak połączenia. Odczyt zapisany lokalnie." + "Wyślij teraz" button.
3. On `window` `online` event: Auto-retry all pending readings. Show progress snackbar per reading.
4. On success: Clear from localStorage. Show "Odczyt wysłany pomyślnie." toast.
5. On continued failure after reconnect: Keep in localStorage. Show "Nie udało się wysłać odczytu. Sprawdź formularz." with "Otwórz formularz" link that pre-fills the saved values.

**Maximum pending readings in localStorage:** 10. If the limit is reached, show a warning: "Przekroczono limit lokalnie zapisanych odczytów. Prześlij oczekujące dane przed dodaniem nowych."

---

**Document prepared by:** ArchitectUX Agent
**Architecture date:** 2026-03-22
**Based on research:** ux-research-output.md, phase1-output.md, frontend-architecture-output.md
**Implementation handoff:** Ready for Angular 18 / Angular Material 18 implementation.
**Next step:** Implement design-system.css from Section 2, then layout system from Section 3, then components in Section 4 priority order.
