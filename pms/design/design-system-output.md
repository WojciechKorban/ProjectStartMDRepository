# LokalManager Design System

**Version:** 1.0
**Date:** 2026-03-22
**Status:** Authoritative visual specification
**Stack:** Angular 18 + Angular Material 18 (M3), ECharts 5, Google Fonts (Inter)
**Based on:** ux-architecture-output.md, ux-research-output.md

---

## Table of Contents

1. [Brand Identity](#1-brand-identity)
2. [Angular Material 18 Theme Configuration](#2-angular-material-18-theme-configuration)
3. [Component Visual Specifications](#3-component-visual-specifications)
4. [Animation System](#4-animation-system)
5. [Figma Import Guide](#5-figma-import-guide)

---

## 1. Brand Identity

### 1.1 App Name

**LokalManager** — styled as a single compound word, capital L and capital M. Never abbreviated to "LM" in UI copy. In Polish, "lokal" means a residential or commercial unit.

### 1.2 Brand Positioning

B2B SaaS for Polish private landlords managing 1–10 residential units. Tone: professional, clear, trustworthy — not consumer-playful. Visual personality: structured data-first, calm blues, high contrast, accessibility-first.

### 1.3 Logo Concept

The LokalManager logo system has three tiers:

#### Logomark (icon only)
- Shape: 32×32px rounded rectangle (border-radius: 8px)
- Background: Solid `#2563EB` (primary-600) with `linear-gradient(135deg, #2563EB, #3B82F6)`
- Icon: Material Icon `apartment` at 18px, color `#FFFFFF`
- Usage: Sidebar header, app loading screen, favicon

#### Wordmark (text only)
- Font: Inter, weight 700, size 16px
- Color on dark (sidebar): `#FFFFFF`
- Color on light: `#0F172A`
- Letter spacing: `−0.01em`
- Subtitle below (optional): "Zarządzanie nieruchomościami" at 12px, weight 400, color `#94A3B8`

#### Full lockup (icon + text)
- Horizontal layout: logomark left, wordmark right, gap 12px
- Vertical clearspace: 8px minimum all sides
- Minimum size: logomark at 24px (never smaller — legibility threshold)

#### Color variations
| Context | Logomark fill | Wordmark color |
|---|---|---|
| Dark sidebar / dark bg | `#2563EB` gradient | `#FFFFFF` |
| Light bg / print | `#2563EB` gradient | `#0F172A` |
| Reversed on photo | `rgba(37,99,235,0.9)` | `#FFFFFF` |
| Monochrome | `#0F172A` solid | `#0F172A` |

#### Favicon
- 32×32 PNG: logomark on `#2563EB` background
- SVG version for modern browsers

---

## 2. Angular Material 18 Theme Configuration

### 2.1 Files

| File | Purpose |
|---|---|
| `theme.scss` | Primary Angular Material M3 theme file — import in `angular.json` styles array |
| `tokens.css` | Raw CSS custom properties — imported in `styles.scss` after theme |

### 2.2 Installation Steps

```bash
# 1. Install Angular Material 18 if not already present
ng add @angular/material

# 2. Choose "No" when asked to set up prebuilt theme
# (we use our own custom M3 theme)

# 3. Install Google Fonts Inter via package or HTML link
# Option A: HTML link (recommended for flexibility)
# Option B: npm i @fontsource/inter && import in styles.scss
```

### 2.3 angular.json Configuration

```json
{
  "projects": {
    "lokal-manager": {
      "architect": {
        "build": {
          "options": {
            "styles": [
              "src/styles/theme.scss",
              "src/styles/tokens.css",
              "src/styles/styles.scss"
            ]
          }
        }
      }
    }
  }
}
```

### 2.4 index.html Head Section

```html
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Roboto+Mono:wght@400;500&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/icon?family=Material+Icons" rel="stylesheet">
```

### 2.5 Key M3 Theme Decisions

| Decision | Value | Reasoning |
|---|---|---|
| Primary hue | `#2563EB` (Blue-600) | Professional, WCAG AA verified with white text (5.92:1) |
| Tertiary hue | `#D97706` (Amber-600) | Warning / attention state without aggression |
| Error hue | `#DC2626` (Red-600) | Standard semantic error — 5.11:1 on white |
| Component density | `0` | Default M3 sizing — touch-target compliant at 44px |
| Typography font | Inter | Covers Polish diacritics (ą ć ę ł ń ó ś ź ż) in loaded subsets |
| Shape strategy | Custom per component | Cards: 12px; Buttons: 6px; Inputs: 6px; Dialogs: 16px |

### 2.6 Theme Application in AppComponent

```typescript
// app.component.ts
import { Component, HostBinding } from '@angular/core';
import { ThemeService } from './core/services/theme.service';

@Component({
  selector: 'app-root',
  template: '<router-outlet></router-outlet>'
})
export class AppComponent {
  @HostBinding('class') get themeClass() {
    return this.themeService.isDark() ? 'dark-theme' : '';
  }

  constructor(public themeService: ThemeService) {}
}
```

```typescript
// core/services/theme.service.ts
@Injectable({ providedIn: 'root' })
export class ThemeService {
  private darkSignal = signal(
    localStorage.getItem('pms_theme') === 'dark' ||
    (!localStorage.getItem('pms_theme') && window.matchMedia('(prefers-color-scheme: dark)').matches)
  );

  isDark = this.darkSignal.asReadonly();

  toggle(): void {
    this.darkSignal.update(v => !v);
    localStorage.setItem('pms_theme', this.darkSignal() ? 'dark' : 'light');
    document.documentElement.setAttribute('data-theme', this.darkSignal() ? 'dark' : 'light');
  }
}
```

---

## 3. Component Visual Specifications

### 3.1 StatCard

The central data display unit on Dashboard and Profitability views.

#### Anatomy

```
┌──────────────────────────────────────────┐  ← border: 1px #E2E8F0
│                              ┌─────────┐ │  ← padding: 24px (--space-6)
│  PRZYCHÓD        (overline)  │  icon   │ │
│                              └─────────┘ │
│                                          │
│  4 500,00 zł     (stat-value, 48px 700) │
│                                          │
│  +8% vs. poprzedni miesiąc  (trend pill)│
└──────────────────────────────────────────┘
```

#### Measurements

| Property | Value | Token |
|---|---|---|
| Min-height | 140px | — |
| Width | Grid column width (fluid) | — |
| Padding | 24px all sides | `--space-6` |
| Background | `#FFFFFF` | `--color-bg-surface` |
| Border | 1px solid `#E2E8F0` | `--color-border-default` |
| Border radius | 12px | `--radius-xl` |
| Shadow (default) | `0 1px 3px rgba(15,23,42,.10)` | `--shadow-sm` |
| Shadow (hover) | `0 4px 6px rgba(15,23,42,.10)` | `--shadow-md` |
| Hover transform | `translateY(-2px)` | — |
| Transition | `200ms cubic-bezier(0.4,0,0.2,1)` | `--transition-normal` |

#### Label (overline style)

| Property | Value |
|---|---|
| Font size | 12px (`--font-size-xs`) |
| Font weight | 600 (`--font-weight-semibold`) |
| Letter spacing | 0.08em |
| Text transform | uppercase |
| Color | `#475569` (`--color-text-secondary`) |

#### Value (stat-value style)

| Property | Value |
|---|---|
| Font size | 48px (`--font-size-4xl`) or scaled to 32px on mobile |
| Font weight | 700 |
| Letter spacing | −0.025em |
| Line height | 1.15 |
| Color (default) | `#0F172A` |
| Color (profit) | `#16A34A` (`--color-status-profit`) |

#### Icon container

| Property | Value |
|---|---|
| Size | 40×40px |
| Border radius | 8px (`--radius-lg`) |
| Background | Tinted version of the card's semantic color (e.g., `#EFF6FF` for blue) |
| Icon size | 20px Material Icon |

#### Trend pill

| Property | Positive | Negative | Neutral |
|---|---|---|---|
| Background | `#DCFCE7` | `#FEE2E2` | `#EFF6FF` |
| Text color | `#15803D` | `#B91C1C` | `#1D4ED8` |
| Padding | 2px 8px | 2px 8px | 2px 8px |
| Border radius | 9999px | 9999px | 9999px |
| Font size | 12px | 12px | 12px |
| Font weight | 500 | 500 | 500 |
| Icon | `arrow_upward` 13px | `arrow_downward` 13px | `horizontal_rule` 13px |

#### Entrance animation

Staggered fade+slide on page load. Applied via CSS `@keyframes fadeSlideUp`:

```css
@keyframes fadeSlideUp {
  from { opacity: 0; transform: translateY(16px); }
  to   { opacity: 1; transform: translateY(0); }
}
```

| Card | Delay |
|---|---|
| 1st (Nieruchomości) | 50ms |
| 2nd (Przychód) | 120ms |
| 3rd (Koszty) | 190ms |
| 4th (Zysk) | 260ms |

Duration: 400ms, easing: `cubic-bezier(0, 0, 0.2, 1)` (Material decelerate).

---

### 3.2 MeterReadingForm

Mobile-optimised numeric entry for meter readings. Target: 375–430px viewport width.

#### Component hierarchy

```
MeterHeaderCard
  MeterTypeIcon (52×52px, rounded-xl)
  MeterInfo
    UtilityTypeLabel (overline, colored with utility token)
    SerialNumber (Roboto Mono, 14px, 600)
    InstallDate (caption, text-secondary)

PreviousReadingBlock (primary-50 bg, primary-100 border)
  PrevLabel (overline, primary-600)
  PrevValue (Roboto Mono, 22px, 700)
  PrevDate (caption, text-secondary)

ReadingInputSection (surface card)
  LargeNumberInput
    Height: 64px
    Font: Roboto Mono, 26px bold, centered
    Left icon: utility color 22px
    Right unit label: "kWh", text-secondary 14px
    Border: 2px solid, 8px radius
    Focus ring: --shadow-focus-primary
  LiveDeltaBlock (updates on input event)
    positive: success-50 bg, success-600 text
    negative: error-50 bg, error-600 text
    neutral: canvas bg, muted text
  DateInput (52px height, calendar icon suffix)

PhotoUploadArea
  Dashed border: 2px dashed --color-border-input
  Border radius: 12px (--radius-xl)
  Icon: photo_camera 28px, primary-600
  Touch target: full area clickable
  Hover: border-color → primary-600, bg → primary-50
  Input: type="file" accept="image/*" capture="environment"

SubmitArea (position: fixed, bottom: 0)
  Background: surface with top border
  Padding: 16px 20px
  SubmitButton
    Height: 56px
    Width: 100%
    Radius: 8px
    Background: #2563EB
    Box-shadow: 0 2px 8px rgba(37,99,235,0.35)
    Font: Inter 16px 600
```

#### Success State

Triggered on submit. Full-screen overlay replaces form content.

```
SuccessCircle (96×96px)
  Background: success-50
  Border: 3px solid success-500
  Icon: check, 48px, success-600
  Animation: scaleIn 400ms cubic-bezier(0.34, 1.56, 0.64, 1) — springy

SuccessTitle: "Odczyt zapisany!" — 24px 700
SuccessSubtitle: date confirmation — 14px text-secondary
DeltaCard (success-50 bg)
  Delta label: "Zużycie" overline success-700
  Delta value: "+450,50 kWh" Roboto Mono 32px 700 success-600
ActionButtons (stacked vertical)
  Primary: "Dodaj kolejny odczyt" — full-width 52px
  Secondary: "Wróć do pulpitu" — outlined full-width 52px
```

---

### 3.3 SidebarNav

#### Structure

```
┌──────────────────────────────────┐  ← width: 240px (expanded), 64px (collapsed)
│  ██ LokalManager    [brand]      │  ← height: 64px, border-bottom rgba(255,255,255,0.08)
│     Wersja 1.0                   │
├──────────────────────────────────┤
│  GŁÓWNE           (nav-label)    │  ← 10px, 600, uppercase, 0.1em tracking
│                                  │
│  [icon] Pulpit        (active)   │  ← bg: #2563EB, text: #fff, height: 44px
│  [icon] Nieruchomości            │  ← bg: transparent, text: #CBD5E1
│  [icon] Najemcy                  │
│                                  │
│  DANE                            │
│  [icon] Liczniki                 │
│  [icon] Raporty                  │
│                                  │
│  SYSTEM                          │
│  [icon] Ustawienia               │
├──────────────────────────────────┤
│  [avatar] Wojtek K.  USER        │  ← 32px avatar circle, user info
├──────────────────────────────────┤
│  [chevron_left] Zwiń menu        │  ← collapse toggle, rotates 180° when collapsed
└──────────────────────────────────┘
```

#### Background: `#0F172A` (neutral-900 in dark sidebar variant)

#### NavItem dimensions (expanded state)

| Property | Value | Token |
|---|---|---|
| Height | 44px | — |
| Horizontal padding | 12px | `--space-3` |
| Gap (icon→label) | 12px | `--space-3` |
| Border radius | 6px | `--radius-md` |
| Margin between items | 4px | `--space-1` |
| Icon size | 20px | — |
| Font size | 14px | `--font-size-sm` |
| Font weight | 500 | `--font-weight-medium` |

#### State table

| State | Icon + label color | Background |
|---|---|---|
| Default | `#94A3B8` | transparent |
| Hover | `#FFFFFF` | `#1E293B` |
| Active (current route) | `#FFFFFF` | `#2563EB` |
| Focus (keyboard) | `#FFFFFF` | `#1E293B` + `--shadow-focus-primary` |

#### Collapsed state

- Width: 64px
- Nav items: `justify-content: center`, padding: 0
- Labels hidden (`display: none`)
- Nav-labels hidden (opacity: 0)
- User info text hidden
- Toggle icon rotates 180°
- Tooltip shows label on hover (via HTML `title` attribute + `aria-label`)

#### Sidebar background note

The design uses `#0F172A` (secondary-900 / neutral-900) as the sidebar background — slightly darker than the dark surface token `#1E293B`. This creates a strong visual separation from the main content area in both light and dark themes.

---

### 3.4 DataTable

Used for: property list, meter readings, tenant list, audit log, consumption breakdown.

#### Anatomy

```
┌─────────────────────────────────────────────────────────────────┐
│  [Filter chips]  [Search input]             [+ Add]  [Download] │ ← Toolbar
├──────────┬──────────────────┬───────────┬──────────┬────────────┤
│  STATUS ▲│  NAJEMCA         │  LOKAL    │  KWOTA   │  DATA      │ ← Header
├──────────┼──────────────────┼───────────┼──────────┼────────────┤
│ [badge]  │  Jan Kowalski    │  m. 3     │  2500 zł │  01.02.26  │ ← Row
├──────────┼──────────────────┼───────────┼──────────┼────────────┤
│ [badge]  │  Anna Nowak      │  m. 8     │  1800 zł │  01.02.26  │
├──────────┴──────────────────┴───────────┴──────────┴────────────┤
│  Wiersze na stronę: [10 ▾]   1–2 z 47   [← Poprzednia] [Następna →] │ ← Paginator
└─────────────────────────────────────────────────────────────────┘
```

#### Measurements

| Element | Value |
|---|---|
| Column header height | 40px |
| Header font | 12px, 600, uppercase, 0.06em tracking |
| Header background | `--color-bg-canvas` |
| Header text color | `--color-text-secondary` |
| Row height | 52px |
| Row font | 14px, 400 |
| Row hover background | `--color-bg-canvas` |
| Selected row background | `--color-primary-50` |
| Border (rows) | 1px solid `--color-border-default` |
| Numeric cells | Roboto Mono, 500 weight, right-aligned |
| Sticky header | `position: sticky; top: 0; z-index: 10` |

#### Column types

| Column type | Alignment | Font | Notes |
|---|---|---|---|
| Text (name, address) | Left | Inter 400 | Truncate with ellipsis at column width |
| Number (amount, reading) | Right | Roboto Mono 500 | Polish locale formatting (space as thousands separator, comma as decimal) |
| Date | Left | Inter 400 | Format: DD.MM.YYYY |
| Badge/status | Left | — | Use StatusBadge component |
| Actions | Right | — | Icon buttons: edit, delete, view |

#### Empty state

```
┌──────────────────────────────────────────┐
│                                          │
│       [inbox icon — 48px, muted]        │
│    Brak danych do wyświetlenia           │
│    (body-sm, text-secondary)             │
│                                          │
│       [+ Dodaj nowy wpis]                │
│       (optional CTA button)              │
└──────────────────────────────────────────┘
```

---

### 3.5 ProfitabilityChart

ECharts 5 grouped bar chart. Used in both Dashboard and Profitability views.

#### Chart configuration

```javascript
{
  backgroundColor: 'transparent',
  tooltip: {
    trigger: 'axis',
    axisPointer: { type: 'shadow' },
    // Custom formatter: show all series values with color swatches
    // Currency format: Polish locale (toLocaleString('pl-PL', {minimumFractionDigits: 2}))
  },
  legend: {
    bottom: 0,
    itemHeight: 10,
    itemWidth: 16,
    icon: 'roundRect',
    // textStyle: Inter 11px, text-secondary color
  },
  grid: {
    left: 0, right: 0, top: 10, bottom: 45,
    containLabel: true
    // containLabel: true allows y-axis labels without fixed margin
  },
  xAxis: {
    type: 'category',
    data: ['Październik', 'Listopad', 'Grudzień', 'Styczeń', 'Luty', 'Marzec'],
    axisTick: { show: false },
    axisLabel: { color: '#475569', fontSize: 11, fontFamily: 'Inter' }
  },
  yAxis: {
    splitLine: { lineStyle: { color: '#E2E8F0', type: 'dashed' } },
    axisLabel: { formatter: v => v.toLocaleString('pl-PL') + ' zł' }
  },
  series: [
    { name: 'Przychód',  color: '#2563EB', barWidth: '22%', borderRadius: [4,4,0,0] },
    { name: 'Koszty',    color: '#EF4444', barWidth: '22%', borderRadius: [4,4,0,0] },
    { name: 'Zysk',      color: '#16A34A', barWidth: '22%', borderRadius: [4,4,0,0] }
  ]
}
```

#### Dark mode adaptation

When theme switches to dark, reinitialise with:
- `axisLabel.color`: `#94A3B8`
- `splitLine.lineStyle.color`: `#334155`
- `tooltip.backgroundColor`: `#0F172A`
- `tooltip.borderColor`: `#334155`
- `tooltip.textStyle.color`: `#F1F5F9`
- `legend.textStyle.color`: `#94A3B8`

```typescript
// Angular service pattern
themeService.isDark$.pipe(
  distinctUntilChanged()
).subscribe(() => {
  this.chart.dispose();
  this.chart = echarts.init(this.el.nativeElement);
  this.chart.setOption(this.buildOption(this.data));
});
```

#### Responsiveness

```typescript
// In component ngAfterViewInit / resize event:
private resizeObserver = new ResizeObserver(() => {
  this.chart?.resize();
});
this.resizeObserver.observe(this.el.nativeElement);
```

---

## 4. Animation System

All animations respect `prefers-reduced-motion: reduce`. When this media query matches, all durations are collapsed to `0.01ms`.

### 4.1 Standard Entrance Pattern

Used for cards, stat blocks, page sections entering the viewport:

```css
@keyframes fadeSlideUp {
  from { opacity: 0; transform: translateY(16px); }
  to   { opacity: 1; transform: translateY(0); }
}

/* Usage */
.card {
  opacity: 0;
  animation: fadeSlideUp 400ms cubic-bezier(0, 0, 0.2, 1) forwards;
}
```

### 4.2 Staggered Grid Animation

For groups of cards that should enter sequentially:

```css
.stat-card:nth-child(1) { animation-delay: 50ms; }
.stat-card:nth-child(2) { animation-delay: 120ms; }
.stat-card:nth-child(3) { animation-delay: 190ms; }
.stat-card:nth-child(4) { animation-delay: 260ms; }
```

Max stagger delay: 300ms (prevents layout feeling sluggish).

### 4.3 Success State Animation

```css
@keyframes scaleIn {
  from { transform: scale(0.4); opacity: 0; }
  to   { transform: scale(1);   opacity: 1; }
}
/* Applied to success circle icon: 400ms spring easing */
/* cubic-bezier(0.34, 1.56, 0.64, 1) — slight overshoot */
```

### 4.4 Profit Glow Animation

Applied to the "Zysk" StatCard on profitability pages to draw attention:

```css
@keyframes profitGlow {
  0%, 100% { box-shadow: var(--shadow-sm); }
  50%       { box-shadow: 0 0 0 3px rgba(22,163,74,0.25), var(--shadow-md); }
}
/* Plays 3× then stops */
animation: profitGlow 2s ease-in-out 0.8s 3;
```

### 4.5 Alert Slide-Down

For alert/warning banners appearing at the top of the page:

```css
@keyframes slideInDown {
  from { opacity: 0; transform: translateY(-8px); }
  to   { opacity: 1; transform: translateY(0); }
}
/* Duration: 400ms, delay: 800ms (after page content loads) */
```

### 4.6 Form Error Shake

When login fails or form is submitted with errors:

```css
@keyframes shakeError {
  0%, 100% { transform: translateX(0); }
  20%       { transform: translateX(-6px); }
  40%       { transform: translateX(6px); }
  60%       { transform: translateX(-4px); }
  80%       { transform: translateX(4px); }
}
/* Duration: 400ms, applied to error banner */
```

---

## 5. Figma Import Guide

This section describes a step-by-step process to bring the HTML mockups and design tokens into Figma for design handoff, iteration, and component documentation.

### 5.1 Required Figma Plugins

Install these plugins before starting:

| Plugin | Purpose | Figma Community Link |
|---|---|---|
| **Tokens Studio for Figma** (formerly Style Dictionary) | Import design tokens from `tokens.css` as Figma Styles and Variables | figma.com/community/plugin/843461159747178978 |
| **HTML to Figma** | Convert HTML mockups into editable Figma layers | figma.com/community/plugin/851183144238688547 |
| **Font Awesome / Material Symbols** | Sync Material Icons into Figma | (use Material Symbols plugin) |
| **Figma Autoname** | Auto-label layers from HTML class names (useful post-import cleanup) | Optional |

### 5.2 Step 1 — Import Design Tokens via Tokens Studio

#### Prepare token JSON

Tokens Studio imports JSON, not CSS. Convert `tokens.css` to the Tokens Studio JSON format:

```json
{
  "global": {
    "color": {
      "primary": {
        "50":  { "value": "#EFF6FF", "type": "color" },
        "100": { "value": "#DBEAFE", "type": "color" },
        "500": { "value": "#3B82F6", "type": "color" },
        "600": { "value": "#2563EB", "type": "color" },
        "700": { "value": "#1D4ED8", "type": "color" }
      },
      "secondary": {
        "900": { "value": "#0F172A", "type": "color" }
      },
      "success": {
        "50":  { "value": "#F0FDF4", "type": "color" },
        "600": { "value": "#16A34A", "type": "color" }
      },
      "warning": {
        "600": { "value": "#D97706", "type": "color" }
      },
      "error": {
        "600": { "value": "#DC2626", "type": "color" }
      },
      "bg": {
        "canvas":  { "value": "#F8FAFC", "type": "color" },
        "surface": { "value": "#FFFFFF", "type": "color" },
        "sidebar": { "value": "#0F172A", "type": "color" }
      },
      "text": {
        "primary":   { "value": "#0F172A", "type": "color" },
        "secondary": { "value": "#475569", "type": "color" },
        "muted":     { "value": "#94A3B8", "type": "color" }
      }
    },
    "space": {
      "1":  { "value": "4",  "type": "spacing" },
      "2":  { "value": "8",  "type": "spacing" },
      "4":  { "value": "16", "type": "spacing" },
      "6":  { "value": "24", "type": "spacing" }
    },
    "radius": {
      "md":   { "value": "6",    "type": "borderRadius" },
      "lg":   { "value": "8",    "type": "borderRadius" },
      "xl":   { "value": "12",   "type": "borderRadius" },
      "full": { "value": "9999", "type": "borderRadius" }
    },
    "shadow": {
      "sm": { "value": "{shadow.sm.x} {shadow.sm.y} {shadow.sm.blur} {shadow.sm.color}", "type": "boxShadow" }
    }
  }
}
```

Save as `tokens.json`.

#### Import process

1. Open Figma, install Tokens Studio plugin
2. Open Tokens Studio panel (Plugins > Tokens Studio)
3. Click **Import** > **Local JSON**
4. Select `tokens.json`
5. Click **Apply tokens to document**
6. Tokens will appear as Figma Variables under Collections: `color`, `spacing`, `radius`
7. In the Variables panel, create **Variable Modes**: `Light` and `Dark`
8. Map each semantic token to the correct mode value:
   - `color/bg/surface` Light = `#FFFFFF`, Dark = `#1E293B`
   - `color/text/primary` Light = `#0F172A`, Dark = `#F1F5F9`
   - (etc. — all semantic tokens from `tokens.css`)

### 5.3 Step 2 — Import HTML Mockups via HTML to Figma

#### Per-mockup steps

Repeat for each of the four HTML files:

1. Open the HTML file in a browser (Chrome recommended)
2. Open the **HTML to Figma** Figma plugin
3. In the browser, click the **HTML to Figma** browser extension icon
4. The plugin copies the rendered DOM structure
5. In Figma, run the plugin and paste
6. The frame appears at the HTML viewport size
7. Rename the frame to the page name: `Dashboard`, `Meter Reading`, `Profitability`, `Login`

#### Known limitations of HTML to Figma

| Limitation | Workaround |
|---|---|
| ECharts SVG renders as bitmap | Recreate chart bars as native Figma rectangles and use ECharts screenshots as reference |
| CSS animations not captured | Document animations separately in prototype view using Figma Smart Animate |
| CSS custom properties may not resolve | Run import after browser has fully resolved all variables |
| Google Fonts may not match exactly | Ensure Inter is installed as a local Figma font |

### 5.4 Step 3 — Post-Import Cleanup

After importing each mockup, perform these cleanup steps:

1. **Auto-name layers** using the Figma Autoname plugin — it reads class names from HTML
2. **Link colors to Variables** — select each colored element, change fill/stroke to use Figma Variables
3. **Create Components** — convert repeated elements (nav items, stat cards, buttons) to Figma components
4. **Add Variants** — for buttons: Default / Hover / Pressed / Disabled; for StatCards: Blue / Green / Red / Purple
5. **Set Auto Layout** — replace fixed frames with Auto Layout for responsive behavior
6. **Document interactions** — add Figma prototype links (tap areas → next frame) with Smart Animate transitions

### 5.5 Step 4 — Create Design Component Library

Organize the Figma file into sections:

```
Page 1: Design Tokens
  Section: Color Palette
  Section: Typography Scale
  Section: Spacing & Radius
  Section: Shadow System

Page 2: Component Library
  Section: Buttons (Primary / Secondary / Text / Danger)
  Section: Form Inputs (Text / Number / Date / Select)
  Section: StatCard Variants
  Section: Navigation (Sidebar expanded / collapsed)
  Section: Badges & Pills
  Section: Alert Cards
  Section: Data Tables

Page 3: Page Mockups
  Dashboard (desktop 1440px)
  Dashboard (mobile 375px)
  Meter Reading (mobile 375px)
  Profitability (desktop 1440px)
  Login (desktop 1440px + mobile 375px)

Page 4: Prototype
  Interactive prototype linking all pages
```

### 5.6 Step 5 — Developer Handoff Settings

1. Enable **Dev Mode** for the file (Figma Enterprise/Professional)
2. Ensure all units display in **px** (not rem — Angular Material uses px)
3. Add **Component Annotations** explaining interaction states
4. Export icons as SVG
5. Export illustrations as SVG or 2× PNG

---

## Appendix A — Accessibility Checklist

| Requirement | Target | Source |
|---|---|---|
| Text contrast (normal) | 4.5:1 minimum | WCAG AA 1.4.3 |
| Text contrast (large: 18px+ or 14px+ bold) | 3:1 minimum | WCAG AA 1.4.3 |
| UI component contrast | 3:1 against adjacent colors | WCAG AA 1.4.11 |
| Keyboard navigation | All interactive elements reachable via Tab | WCAG AA 2.1.1 |
| Focus indicator | Visible at 3px (`--shadow-focus-primary`) | WCAG AA 2.4.7 |
| Touch target size | 44×44px minimum | WCAG AA 2.5.5 (AAA: 44×44px) |
| Color not sole indicator | All status uses icon + color | WCAG AA 1.4.1 |
| Language attribute | `lang="pl"` on `<html>` | WCAG AA 3.1.1 |
| Reduced motion | All animations wrapped in `@media (prefers-reduced-motion: reduce)` | WCAG AAA 2.3.3 |
| ARIA labels | All icon-only buttons have `aria-label` | WCAG AA 4.1.2 |
| Error identification | Form errors identify the field and describe the issue | WCAG AA 3.3.1 |

---

## Appendix B — Design QA Process

Before each sprint release, validate:

1. Visual regression: Screenshot comparison against approved mockups (tool: Chromatic or Percy)
2. Contrast check: Run axe DevTools audit on each new page — must show 0 serious/critical issues
3. Keyboard audit: Tab through all interactive elements on the page, verify logical order
4. Mobile audit: Test on Chrome DevTools at 375px width and 428px width
5. Dark mode audit: Toggle dark mode, verify no hardcoded colors appear
6. Font loading audit: Network tab — verify Inter is loading with correct weights (400, 500, 600, 700)
7. Animation audit: Enable `prefers-reduced-motion: reduce` in OS, verify no animations play
