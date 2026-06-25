# LokalManager — Micro-Interactions & Delight Specification

**Version:** 1.0
**Date:** 2026-03-22
**Status:** Implementation-ready specification
**Scope:** Purposeful, B2B-appropriate micro-interactions for LokalManager
**Principle:** Every delightful detail reduces friction or increases confidence. No decoration for decoration's sake.

---

## Table of Contents

1. [Micro-Interactions](#1-micro-interactions)
2. [Empty States with Personality](#2-empty-states-with-personality)
3. [Language Switch Animation](#3-language-switch-animation)
4. [Utility Type Visual Identity](#4-utility-type-visual-identity)
5. [Data Visualization Personality](#5-data-visualization-personality)
6. [Onboarding Flow](#6-onboarding-flow)

---

## 1. Micro-Interactions

### 1.1 Meter Reading Submission Success

The success moment is the payoff for the user completing a task. It should feel satisfying without being theatrical. Total animation sequence: ~900ms from submit tap to fully settled state.

#### Reading value counts up to new value

When the success overlay appears, the delta value in `.success-delta-value` animates from 0 to the actual consumption figure. This communicates "your data is real and precise" — not just a generic confirmation.

**Duration:** 300ms, ease-out (decelerates into final value, mimicking a physical counter settling)

```javascript
/**
 * Animates a numeric counter from 0 to a target value.
 * @param {HTMLElement} el - Target element to update
 * @param {number} target - Final numeric value
 * @param {number} duration - Animation duration in ms
 * @param {string} prefix - Prefix string (e.g. "+")
 * @param {string} suffix - Suffix string (e.g. " kWh")
 */
function animateCounter(el, target, duration, prefix, suffix) {
  const start = performance.now();
  const absTarget = Math.abs(target);

  function step(now) {
    const elapsed = now - start;
    const progress = Math.min(elapsed / duration, 1);
    // ease-out: decelerates toward end
    const eased = 1 - Math.pow(1 - progress, 3);
    const current = eased * absTarget;
    el.textContent = prefix + current.toLocaleString('pl-PL', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    }) + suffix;
    if (progress < 1) requestAnimationFrame(step);
  }

  requestAnimationFrame(step);
}

// Usage: call after success overlay becomes visible
// animateCounter(document.getElementById('successDelta'), 450.0, 300, '+', ' kWh');
```

#### Green checkmark animates in

The success circle uses a springy scale-in to communicate "solid confirmation" rather than a flat fade. The slight overshoot (scale > 1 momentarily) makes it feel physical and satisfying.

```css
@keyframes scaleIn {
  from {
    transform: scale(0.4);
    opacity: 0;
  }
  to {
    transform: scale(1);
    opacity: 1;
  }
}

.success-circle {
  animation: scaleIn 400ms cubic-bezier(0.34, 1.56, 0.64, 1) both;
  /* cubic-bezier(0.34, 1.56, 0.64, 1) = springy overshoot — feels tactile */
}
```

#### "Odczyt zapisany!" toast

A toast notification slides in from the right edge after successful submission. It auto-dismisses after 3 seconds. This redundantly confirms the save at page level — useful if the user navigates back immediately.

```css
@keyframes toastSlideIn {
  from {
    transform: translateX(calc(100% + 24px));
    opacity: 0;
  }
  to {
    transform: translateX(0);
    opacity: 1;
  }
}

@keyframes toastSlideOut {
  from {
    transform: translateX(0);
    opacity: 1;
  }
  to {
    transform: translateX(calc(100% + 24px));
    opacity: 0;
  }
}

.toast {
  position: fixed;
  bottom: 80px; /* above sticky submit bar */
  right: 16px;
  padding: 12px 16px;
  background: var(--color-bg-surface);
  border: 1px solid var(--color-border-default);
  border-left: 4px solid var(--color-success-600);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-md);
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--color-text-primary);
  display: flex;
  align-items: center;
  gap: 8px;
  max-width: 280px;
  z-index: 600;
  animation: toastSlideIn 250ms cubic-bezier(0, 0, 0.2, 1) both;
}

.toast.dismissing {
  animation: toastSlideOut 200ms cubic-bezier(0.4, 0, 1, 1) both;
}

.toast-icon {
  color: var(--color-success-600);
  font-size: 18px;
  flex-shrink: 0;
}
```

```javascript
function showToast(message, icon = 'check_circle', duration = 3000) {
  const toast = document.createElement('div');
  toast.className = 'toast';
  toast.innerHTML = `<span class="material-icons toast-icon">${icon}</span><span>${message}</span>`;
  document.body.appendChild(toast);

  setTimeout(() => {
    toast.classList.add('dismissing');
    toast.addEventListener('animationend', () => toast.remove(), { once: true });
  }, duration);
}

// Usage after successful submit:
// showToast('Odczyt zapisany! ✓');
```

#### Consumption delta line

The delta block below the reading input already updates live. On the success overlay, the delta card appears with a staggered fade+slide (delay 400ms after overlay shows) and its value counter animates upward.

```css
/* Consumption delta appears after success circle settles */
.success-delta-card {
  animation: fadeSlideUp 400ms cubic-bezier(0, 0, 0.2, 1) 400ms both;
}

/* Delta label: small, overline style */
.success-delta-label {
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--color-success-700);
  margin-bottom: 8px;
}

/* Delta value: large monospace number, counts up via JS */
.success-delta-value {
  font-size: 2rem;
  font-weight: 700;
  font-family: var(--font-family-mono);
  color: var(--color-success-600);
  letter-spacing: -0.02em;
}
```

The label text reads: "+450 kWh od ostatniego odczytu" — explicitly stating what the number means.

---

### 1.2 Profitability Positive Result

The profit number appearing on the Profitability view and the Dashboard "Zysk netto" StatCard gets special treatment — but only when positive. A loss should never be celebrated.

#### Profit number counter animation

When the profitability page loads and `grossProfit > 0`, the stat value counts up from 0.

```javascript
/**
 * Animate the profit StatCard value from 0 to target.
 * Only called when grossProfit > 0.
 */
function animateProfitCounter(elementId, targetValue, currencySymbol = 'zł') {
  const el = document.getElementById(elementId);
  if (!el) return;

  const duration = 400; // ms, ease-out
  const start = performance.now();

  function step(now) {
    const elapsed = now - start;
    const progress = Math.min(elapsed / duration, 1);
    // cubic ease-out
    const eased = 1 - Math.pow(1 - progress, 3);
    const current = Math.round(eased * targetValue);
    el.textContent = current.toLocaleString('pl-PL') + ' ' + currencySymbol;
    if (progress < 1) requestAnimationFrame(step);
  }

  requestAnimationFrame(step);
}

// Usage on page load (only when grossProfit > 0):
// window.addEventListener('DOMContentLoaded', () => {
//   if (grossProfit > 0) {
//     animateProfitCounter('profitStatValue', 2400);
//   }
// });
```

#### Subtle green glow pulse (profit StatCard)

A single box-shadow pulse draws the eye to the positive result without distracting from the data. It plays once, 600ms after page load (after content has settled).

```css
@keyframes profitGlowPulse {
  0%   { box-shadow: var(--shadow-sm); }
  40%  { box-shadow: 0 0 0 4px rgba(22, 163, 74, 0.18), var(--shadow-md); }
  100% { box-shadow: var(--shadow-sm); }
}

/* Applied to the Zysk/Profit StatCard when grossProfit > 0 */
.stat-card.profit-positive {
  animation: profitGlowPulse 600ms ease-out 600ms 1 both;
}
```

```javascript
// Apply profit-positive class only when value is positive
function applyProfitState(cardElement, grossProfit) {
  if (grossProfit > 0) {
    cardElement.classList.add('profit-positive');
  }
  // If grossProfit <= 0: no animation, no glow, no celebration.
  // The loss data speaks for itself.
}
```

**Rationale:** A landlord seeing a loss does not need animation noise. The absence of celebration is itself communicative.

---

### 1.3 Dashboard Load — StatCard Stagger

StatCards animate in sequentially on page load. The stagger creates a sense of information arriving in order (count, then revenue, then costs, then profit) — a natural narrative arc.

```css
@keyframes fadeSlideUp {
  from {
    opacity: 0;
    transform: translateY(8px);
    /* 8px not 16px — subtle, B2B appropriate */
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

/* Cards start hidden */
.stat-card {
  opacity: 0;
}

/* JS adds .animate-in class after DOM ready */
.stat-card.animate-in {
  animation: fadeSlideUp 400ms cubic-bezier(0, 0, 0.2, 1) forwards;
}

/* Stagger delays — max 260ms total spread */
.stat-card:nth-child(1).animate-in { animation-delay: 50ms; }
.stat-card:nth-child(2).animate-in { animation-delay: 120ms; }
.stat-card:nth-child(3).animate-in { animation-delay: 190ms; }
.stat-card:nth-child(4).animate-in { animation-delay: 260ms; }

/* Reduced motion: respect the user */
@media (prefers-reduced-motion: reduce) {
  .stat-card.animate-in {
    animation: none;
    opacity: 1;
    transform: none;
  }
}
```

```javascript
// Trigger stagger after DOM is ready
window.addEventListener('DOMContentLoaded', () => {
  // Small rAF delay ensures browser has painted the initial state
  requestAnimationFrame(() => {
    document.querySelectorAll('.stat-card').forEach(card => {
      card.classList.add('animate-in');
    });
  });
});
```

**Why 8px not 16px:** The design system uses 16px for page-level section entries. StatCards are data units — a more conservative 8px slide keeps the entrance professional and avoids the "marketing landing page" feel inappropriate for a B2B tool.

---

## 2. Empty States with Personality

Empty states are the first thing new users see. They should reduce anxiety ("this is normal") and provide a clear next step. Emoji are used sparingly — one per state maximum.

### 2.1 No Properties

```html
<div class="empty-state">
  <div class="empty-state-icon">
    <span class="material-icons">add_home_work</span>
  </div>
  <h3 class="empty-state-title">
    Twój pierwszy krok do lepszego zarządzania
  </h3>
  <p class="empty-state-body">
    Dodaj nieruchomość i zacznij śledzić rentowność,
    koszty i odczyty liczników w jednym miejscu.
  </p>
  <button class="btn-primary">
    <span class="material-icons">add</span>
    Dodaj nieruchomość
  </button>
</div>
```

**Copy note:** The house emoji (🏠) from the brief is replaced with a Material Icon to maintain visual system consistency. If a product decision is made to allow emoji in empty states, use: "Twój pierwszy krok do lepszego zarządzania 🏠"

---

### 2.2 No Readings This Month

```html
<div class="empty-state">
  <div class="empty-state-icon">
    <span class="material-icons">electric_meter</span>
  </div>
  <h3 class="empty-state-title">
    Liczniki czekają na odczyt
  </h3>
  <p class="empty-state-body">
    Brak odczytów w tym miesiącu. Zwykle zajmuje to
    mniej niż minutę — zrób to teraz, zanim zapomnisz.
  </p>
  <button class="btn-primary">
    <span class="material-icons">add_chart</span>
    Dodaj odczyt
  </button>
</div>
```

**Friction-reduction note:** The phrase "mniej niż minutę" (less than a minute) is a concrete time commitment that overcomes the psychological barrier of starting a task. This is purposeful, not decorative.

---

### 2.3 Lease Expiring Alert

This is not an empty state but an alert state. It uses a pulsing bell icon in amber (not red) to signal urgency without alarm. Red is reserved for errors.

```css
@keyframes bellPulse {
  0%, 100% {
    transform: rotate(0deg);
    color: var(--color-warning-500);
  }
  20% { transform: rotate(-8deg); }
  40% { transform: rotate(8deg); }
  60% { transform: rotate(-6deg); }
  80% { transform: rotate(6deg); }
}

/* Applies to the bell icon inside the lease-expiry alert */
.lease-alert-icon {
  animation: bellPulse 2s ease-in-out 1s 1;
  /* Plays once, 1 second after page load — does not loop */
  color: var(--color-warning-500); /* amber, not red */
  font-size: 20px;
}

/* The alert container itself */
.lease-alert {
  background: var(--color-status-warning-bg); /* #FFFBEB */
  border: 1px solid rgba(217, 119, 6, 0.25);
  border-left: 4px solid var(--color-warning-500);
  border-radius: var(--radius-lg);
  padding: 12px 16px;
  display: flex;
  align-items: center;
  gap: 12px;
}
```

```html
<div class="lease-alert" role="alert">
  <span class="material-icons lease-alert-icon">notifications_active</span>
  <div class="lease-alert-text">
    <strong>Umowa wygasa za 25 dni</strong> —
    ul. Marszałkowska 15, m. 3
  </div>
  <a href="#" class="lease-alert-action">Szczegóły</a>
</div>
```

---

### 2.4 No Tenants

```html
<div class="empty-state">
  <div class="empty-state-icon">
    <span class="material-icons">group_add</span>
  </div>
  <h3 class="empty-state-title">
    Brak najemców
  </h3>
  <p class="empty-state-body">
    Dodaj pierwszego najemcę, aby móc przypisywać umowy
    i śledzić historię wynajmu tej nieruchomości.
  </p>
  <button class="btn-primary">
    <span class="material-icons">person_add</span>
    Dodaj najemcę
  </button>
</div>
```

---

### 2.5 No Contracts

```html
<div class="empty-state">
  <div class="empty-state-icon">
    <span class="material-icons">contract_edit</span>
  </div>
  <h3 class="empty-state-title">
    Brak umów
  </h3>
  <p class="empty-state-body">
    Tutaj będą wyświetlane umowy najmu. Każda umowa
    pozwala śledzić czynsze, kaucje i okresy najmu.
  </p>
  <button class="btn-primary">
    <span class="material-icons">add</span>
    Utwórz umowę
  </button>
</div>
```

### Empty State CSS

```css
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 48px 32px;
  gap: 12px;
}

.empty-state-icon {
  width: 64px;
  height: 64px;
  border-radius: var(--radius-xl);
  background: var(--color-bg-canvas);
  border: 1px solid var(--color-border-default);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 4px;
}

.empty-state-icon .material-icons {
  font-size: 28px;
  color: var(--color-text-muted);
}

.empty-state-title {
  font-size: 1rem;
  font-weight: 600;
  color: var(--color-text-primary);
  line-height: 1.4;
  max-width: 280px;
}

.empty-state-body {
  font-size: 0.875rem;
  color: var(--color-text-secondary);
  line-height: 1.6;
  max-width: 320px;
  margin-top: -4px;
}
```

---

## 3. Language Switch Animation

Language switching is a rare but memorable interaction. The content fade signals to the user that the UI is actively changing — preventing the disorientation of text suddenly jumping from Polish to English.

### CSS

```css
/* Applied to the main content area during language transition */
.lang-transitioning {
  animation: langFade 200ms ease-in-out;
}

@keyframes langFade {
  0%   { opacity: 1; }
  50%  { opacity: 0; }
  100% { opacity: 1; }
}

/* Reduced motion: instant swap, no fade */
@media (prefers-reduced-motion: reduce) {
  .lang-transitioning {
    animation: none;
  }
}
```

### JavaScript

```javascript
/**
 * Switches UI language with a content fade transition.
 * @param {string} newLang - 'pl' or 'en'
 * @param {function} applyTranslations - Callback that swaps text content
 */
function switchLanguage(newLang, applyTranslations) {
  const contentRoot = document.getElementById('main-content');
  const langSwitcherBtn = document.querySelector('.lang-switcher');

  // Phase 1: fade out (100ms)
  contentRoot.classList.add('lang-transitioning');

  setTimeout(() => {
    // Phase 2: swap translations at opacity 0
    applyTranslations(newLang);

    // Update lang switcher button label
    if (newLang === 'pl') {
      langSwitcherBtn.innerHTML =
        '<span class="flag">🇵🇱</span> <span>PL</span>' +
        '<span class="material-icons" style="font-size:14px">expand_more</span>';
    } else {
      langSwitcherBtn.innerHTML =
        '<span class="flag">🇬🇧</span> <span>EN</span>' +
        '<span class="material-icons" style="font-size:14px">expand_more</span>';
    }

    // Persist preference
    localStorage.setItem('pms_lang', newLang);

    // Phase 3: fade back in (100ms)
    // The animation CSS handles this: opacity goes 1→0→1 in 200ms total
  }, 100);

  // Show confirmation toast
  const toastMsg = newLang === 'pl'
    ? '🇵🇱 Język zmieniony na Polski'
    : '🇬🇧 Language changed to English';

  setTimeout(() => showToast(toastMsg, 'translate', 2500), 150);
}
```

**Toast messages:**

- Polish: `🇵🇱 Język zmieniony na Polski`
- English: `🇬🇧 Language changed to English`

The toast uses the flag emoji as the icon (replacing the Material Icon `translate` pattern) because the flag is the most immediately legible confirmation of which language was selected.

---

## 4. Utility Type Visual Identity

Each utility type has a consistent color, icon, and background token. These are used in StatCards, reading list rows, meter header cards, and chart legends.

### 4.1 Token Definitions

```css
/* Utility color tokens — add to tokens.css */
:root {
  /* Electricity */
  --color-utility-electricity:        #F59E0B; /* Amber-500 */
  --color-utility-electricity-bg:     #FEF3C7; /* Amber-100 */
  --color-utility-electricity-border: #FDE68A; /* Amber-200 */

  /* Gas */
  --color-utility-gas:                #F97316; /* Orange-500 */
  --color-utility-gas-bg:             #FFEDD5; /* Orange-100 */
  --color-utility-gas-border:         #FED7AA; /* Orange-200 */

  /* Water (cold or hot) */
  --color-utility-water:              #3B82F6; /* Blue-500 */
  --color-utility-water-bg:           #EFF6FF; /* Blue-50 */
  --color-utility-water-border:       #BFDBFE; /* Blue-200 */

  /* Heat / district heating */
  --color-utility-heat:               #F87171; /* Red-400 */
  --color-utility-heat-bg:            #FEF2F2; /* Red-50 */
  --color-utility-heat-border:        #FECACA; /* Red-200 */
}
```

### 4.2 Utility Identity Table

| Utility | Polish label | Color | Icon | Background | Usage |
|---|---|---|---|---|---|
| Electricity | Energia elektryczna | `#F59E0B` Amber-500 | `bolt` | `#FEF3C7` Amber-100 | Amber-toned everything |
| Gas | Gaz ziemny | `#F97316` Orange-500 | `local_fire_department` | `#FFEDD5` Orange-100 | Orange-toned everything |
| Water | Woda / Zimna woda | `#3B82F6` Blue-500 | `water_drop` | `#EFF6FF` Blue-50 | Blue-toned everything |
| Heat | Ciepłomierz / CO | `#F87171` Red-400 | `thermostat` | `#FEF2F2` Red-50 | Red-toned, lighter than error |

**Differentiation from error red:** Heat uses `#F87171` (Red-400), while error uses `#DC2626` (Red-600). They are visually distinct at a glance, but always use icon+color together (never color alone) per WCAG 1.4.1.

### 4.3 Utility Icon Component CSS

```css
/* Base utility icon container */
.utility-icon {
  width: 52px;
  height: 52px;
  border-radius: var(--radius-xl);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.utility-icon .material-icons { font-size: 26px; }

/* Electricity */
.utility-icon--electricity {
  background: var(--color-utility-electricity-bg);
}
.utility-icon--electricity .material-icons {
  color: var(--color-utility-electricity);
}

/* Gas */
.utility-icon--gas {
  background: var(--color-utility-gas-bg);
}
.utility-icon--gas .material-icons {
  color: var(--color-utility-gas);
}

/* Water */
.utility-icon--water {
  background: var(--color-utility-water-bg);
}
.utility-icon--water .material-icons {
  color: var(--color-utility-water);
}

/* Heat */
.utility-icon--heat {
  background: var(--color-utility-heat-bg);
}
.utility-icon--heat .material-icons {
  color: var(--color-utility-heat);
}

/* Overline label above serial number */
.utility-type-label {
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.utility-type-label--electricity { color: var(--color-utility-electricity); }
.utility-type-label--gas         { color: var(--color-utility-gas); }
.utility-type-label--water       { color: var(--color-utility-water); }
.utility-type-label--heat        { color: var(--color-utility-heat); }
```

### 4.4 Usage Guidelines

- Use utility color consistently: icon container background, overline label, and live delta border all use the same utility's palette.
- Never use utility colors for status (profit/loss). Status colors are separate tokens (`--color-status-profit`, `--color-status-loss`).
- In dark mode, utility colors remain the same (they are primitive tokens, not semantic ones). Background tints become slightly more saturated automatically.
- In the readings list on Dashboard, the 36px reading icon uses the utility `_bg` background with the utility icon and color.

---

## 5. Data Visualization Personality

### 5.1 Chart Color Rules

The profitability bar chart uses three series. Color communicates semantic meaning:

| Series | Color | Token | Rule |
|---|---|---|---|
| Przychód (Revenue) | `#2563EB` Blue-600 | `--color-primary-600` | Always blue — primary brand color, neutral/positive |
| Koszty (Costs) | `#EF4444` Red-500 | `--color-error-500` | Always red — signals expenditure, but not failure |
| Zysk (Profit) | Conditional | See below | Green if positive, red if negative, gray if zero |

#### Conditional Profit Bar Color

```javascript
/**
 * Returns the correct color for a profit data point.
 * @param {number} value
 * @returns {string} CSS color
 */
function profitBarColor(value) {
  if (value > 0)  return '#16A34A'; // Green-600 — profit
  if (value < 0)  return '#DC2626'; // Red-600 — loss
  return '#94A3B8';                  // Slate-400 — breakeven
}

// Usage in ECharts itemStyle:
// itemStyle: { color: (params) => profitBarColor(params.data) }
```

### 5.2 Monthly Trend Indicators

Used in StatCard trend pills and inline table cells:

| Direction | Symbol | Color | Token |
|---|---|---|---|
| Positive trend | `↑` or `arrow_upward` icon | `#15803D` | `--color-trend-up-text` |
| Positive background | — | `#DCFCE7` | `--color-trend-up-bg` |
| Negative trend | `↓` or `arrow_downward` icon | `#B91C1C` | `--color-trend-down-text` |
| Negative background | — | `#FEE2E2` | `--color-trend-down-bg` |
| Flat / no change | `→` or `horizontal_rule` icon | `#1D4ED8` | `--color-trend-neutral-text` |
| Neutral background | — | `#EFF6FF` | `--color-trend-neutral-bg` |

```css
/* Add to tokens.css */
:root {
  --color-trend-up-text:      #15803D; /* Green-700 — 4.7:1 on #DCFCE7 */
  --color-trend-up-bg:        #DCFCE7; /* Green-100 */
  --color-trend-down-text:    #B91C1C; /* Red-700 — 4.5:1 on #FEE2E2 */
  --color-trend-down-bg:      #FEE2E2; /* Red-100 */
  --color-trend-neutral-text: #1D4ED8; /* Blue-700 */
  --color-trend-neutral-bg:   #EFF6FF; /* Blue-50 */
}
```

### 5.3 Zero Line Style

The Y-axis zero line in profitability charts should be visually distinct from regular grid lines, making profit/loss split immediately legible.

```javascript
// In ECharts yAxis config:
yAxis: {
  type: 'value',
  splitLine: {
    lineStyle: {
      color: function(params) {
        // Zero line gets a stronger color and solid style
        if (params === 0) return '#94A3B8'; // Slate-400 — more visible
        return '#E2E8F0'; // default dashed grid
      },
      type: function(params) {
        return params === 0 ? 'solid' : 'dashed';
      },
      width: function(params) {
        return params === 0 ? 1.5 : 1;
      }
    }
  }
}

// Simpler alternative using markLine:
// Add a markLine at y=0 with solid slate-400 style
series[profitSeriesIndex].markLine = {
  silent: true,
  symbol: 'none',
  lineStyle: { color: '#94A3B8', type: 'solid', width: 1.5 },
  data: [{ yAxis: 0 }],
  label: { show: false }
};
```

### 5.4 Chart Tooltip Personality

The tooltip formatter uses Polish number formatting and clear labels. No extra decoration — data clarity is the personality here.

```javascript
tooltip: {
  formatter: function(params) {
    let html = `<div style="font-weight:600;margin-bottom:8px;font-family:Inter,sans-serif">
      ${params[0].axisValue}
    </div>`;
    params.forEach(p => {
      const isProfit = p.seriesName === 'Zysk';
      const color = isProfit ? profitBarColor(p.value) : p.color;
      html += `
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px">
          <span style="width:10px;height:10px;border-radius:2px;background:${color};display:inline-block"></span>
          <span style="color:#475569">${p.seriesName}:</span>
          <strong>${p.value.toLocaleString('pl-PL', {minimumFractionDigits:2})} zł</strong>
        </div>`;
    });
    return html;
  }
}
```

---

## 6. Onboarding Flow

A 4-step overlay shown once after first successful login. Conditions for display:

- `localStorage.getItem('pms_onboarding_complete')` is null or 'false'
- User has the USER role (not ADMIN — admins know the system)

**Design principle:** The overlay is informative, not mandatory. "Pomiń" (Skip) is always visible and never hidden or de-emphasized.

### 6.1 Step Content

| Step | Icon | Title | Body | CTA |
|---|---|---|---|---|
| 1 | `apartment` (blue-600) | Witaj w LokalManager! | Zarządzaj nieruchomościami, licznikami i najemcami w jednym miejscu. Zacznijmy od krótkiego przeglądu. | Dalej |
| 2 | `add_home` (green-600) | Dodaj swoją pierwszą nieruchomość | Kliknij "Nieruchomości" w menu bocznym lub użyj przycisku poniżej. Każda nieruchomość może mieć wiele liczników, najemców i umów. | Dalej |
| 3 | `electric_meter` (amber-500) | Rejestruj odczyty liczników | Odczyty to podstawa rozliczeń. Zarejestruj odczyt w 4 krokach — zajmie to mniej niż minutę. | Dalej |
| 4 | `trending_up` (purple-600) | Śledź rentowność | LokalManager automatycznie liczy zyski, koszty i trendy. Twój pulpit zawsze pokazuje aktualny stan finansów. | Zacznij korzystać |

### 6.2 Progress Indicator

Four dots. Filled = completed or current, hollow = upcoming.

```css
.onboarding-progress {
  display: flex;
  gap: 8px;
  justify-content: center;
  margin-top: 24px;
}

.onboarding-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-border-input); /* hollow/upcoming */
  transition: background 200ms ease, transform 200ms ease;
}

.onboarding-dot.active {
  background: var(--color-primary-600);
  transform: scale(1.25);
}

.onboarding-dot.completed {
  background: var(--color-primary-400);
}
```

### 6.3 Step 4 Confetti

A one-shot CSS confetti animation plays when the user reaches Step 4. It uses purely CSS (no canvas, no JS library). Duration: 1 second, does not loop.

```css
/* Container for confetti pieces */
.onboarding-confetti {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
  border-radius: var(--radius-2xl);
}

/* Each confetti piece */
.confetti-piece {
  position: absolute;
  top: -10px;
  width: 8px;
  height: 8px;
  border-radius: 2px;
  animation: confettiFall 1s ease-in forwards;
  animation-play-state: paused; /* activated by JS */
}

/* Activate confetti when Step 4 is shown */
.onboarding-step-4-active .confetti-piece {
  animation-play-state: running;
}

@keyframes confettiFall {
  0% {
    transform: translateY(0) rotate(0deg) scale(1);
    opacity: 1;
  }
  100% {
    transform: translateY(300px) rotate(720deg) scale(0.5);
    opacity: 0;
  }
}

/* 12 confetti pieces at varied positions, colors, delays */
.confetti-piece:nth-child(1)  { left: 10%; background: #2563EB; animation-delay: 0ms;   animation-duration: 0.9s; }
.confetti-piece:nth-child(2)  { left: 20%; background: #16A34A; animation-delay: 80ms;  animation-duration: 1.0s; width: 6px; height: 10px; }
.confetti-piece:nth-child(3)  { left: 30%; background: #F59E0B; animation-delay: 40ms;  animation-duration: 0.85s; }
.confetti-piece:nth-child(4)  { left: 42%; background: #7C3AED; animation-delay: 120ms; animation-duration: 1.1s; width: 10px; height: 6px; }
.confetti-piece:nth-child(5)  { left: 55%; background: #EC4899; animation-delay: 20ms;  animation-duration: 0.95s; }
.confetti-piece:nth-child(6)  { left: 65%; background: #2563EB; animation-delay: 100ms; animation-duration: 0.8s; width: 6px; height: 6px; }
.confetti-piece:nth-child(7)  { left: 75%; background: #16A34A; animation-delay: 60ms;  animation-duration: 1.05s; }
.confetti-piece:nth-child(8)  { left: 85%; background: #F59E0B; animation-delay: 150ms; animation-duration: 0.9s; width: 10px; height: 8px; }
.confetti-piece:nth-child(9)  { left: 15%; background: #7C3AED; animation-delay: 200ms; animation-duration: 0.88s; }
.confetti-piece:nth-child(10) { left: 50%; background: #EC4899; animation-delay: 30ms;  animation-duration: 1.0s; border-radius: 50%; }
.confetti-piece:nth-child(11) { left: 38%; background: #2563EB; animation-delay: 90ms;  animation-duration: 0.92s; width: 6px; height: 12px; }
.confetti-piece:nth-child(12) { left: 70%; background: #16A34A; animation-delay: 170ms; animation-duration: 1.02s; }

/* Reduced motion: no confetti */
@media (prefers-reduced-motion: reduce) {
  .confetti-piece {
    animation: none;
    display: none;
  }
}
```

### 6.4 Complete Onboarding HTML/CSS/JS

```html
<!-- ======================================================
     ONBOARDING OVERLAY
     Add before </body> tag. Hidden by default.
     ====================================================== -->
<div class="onboarding-overlay" id="onboardingOverlay" role="dialog" aria-modal="true" aria-labelledby="onboardingTitle">

  <div class="onboarding-backdrop"></div>

  <div class="onboarding-modal" id="onboardingModal">

    <!-- Confetti (visible only on step 4) -->
    <div class="onboarding-confetti" id="onboardingConfetti">
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
      <div class="confetti-piece"></div>
    </div>

    <!-- Skip button — always visible -->
    <button class="onboarding-skip" onclick="completeOnboarding()" aria-label="Pomiń wprowadzenie">
      Pomiń
    </button>

    <!-- Step content -->
    <div class="onboarding-step" id="onboardingStep">

      <!-- Step icon -->
      <div class="onboarding-icon" id="onboardingIcon">
        <span class="material-icons" id="onboardingIconGlyph">apartment</span>
      </div>

      <!-- Step text -->
      <h2 class="onboarding-title" id="onboardingTitle">Witaj w LokalManager!</h2>
      <p class="onboarding-body" id="onboardingBody">
        Zarządzaj nieruchomościami, licznikami i najemcami
        w jednym miejscu. Zacznijmy od krótkiego przeglądu.
      </p>

    </div>

    <!-- Progress dots -->
    <div class="onboarding-progress" id="onboardingProgress" role="progressbar" aria-valuemin="1" aria-valuemax="4" aria-valuenow="1">
      <div class="onboarding-dot active" data-step="1"></div>
      <div class="onboarding-dot" data-step="2"></div>
      <div class="onboarding-dot" data-step="3"></div>
      <div class="onboarding-dot" data-step="4"></div>
    </div>

    <!-- Navigation -->
    <div class="onboarding-actions">
      <button class="onboarding-btn-primary" id="onboardingNext" onclick="nextOnboardingStep()">
        Dalej
        <span class="material-icons">arrow_forward</span>
      </button>
    </div>

  </div>
</div>
```

```css
/* =========================================================
   ONBOARDING OVERLAY STYLES
   ========================================================= */
.onboarding-overlay {
  display: none;
  position: fixed;
  inset: 0;
  z-index: 900;
  align-items: center;
  justify-content: center;
}

.onboarding-overlay.visible {
  display: flex;
}

.onboarding-backdrop {
  position: absolute;
  inset: 0;
  background: rgba(15, 23, 42, 0.6);
  backdrop-filter: blur(4px);
}

.onboarding-modal {
  position: relative;
  background: var(--color-bg-surface);
  border-radius: var(--radius-2xl);
  padding: 40px 32px 32px;
  width: 100%;
  max-width: 420px;
  text-align: center;
  box-shadow: 0 25px 50px rgba(15, 23, 42, 0.3);
  animation: onboardingIn 350ms cubic-bezier(0.34, 1.56, 0.64, 1) both;
  overflow: hidden; /* contain confetti */
}

@keyframes onboardingIn {
  from { transform: scale(0.92) translateY(16px); opacity: 0; }
  to   { transform: scale(1) translateY(0); opacity: 1; }
}

.onboarding-skip {
  position: absolute;
  top: 16px;
  right: 16px;
  background: none;
  border: none;
  font-size: 0.875rem;
  font-weight: 500;
  color: var(--color-text-muted);
  cursor: pointer;
  padding: 4px 8px;
  border-radius: var(--radius-md);
  transition: color var(--transition-normal), background var(--transition-normal);
  font-family: var(--font-family-base);
}

.onboarding-skip:hover {
  color: var(--color-text-secondary);
  background: var(--color-bg-canvas);
}

.onboarding-step {
  animation: onboardingStepIn 200ms ease-out both;
}

@keyframes onboardingStepIn {
  from { opacity: 0; transform: translateY(8px); }
  to   { opacity: 1; transform: translateY(0); }
}

.onboarding-icon {
  width: 72px;
  height: 72px;
  border-radius: var(--radius-xl);
  background: var(--color-primary-50);
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 auto 20px;
}

.onboarding-icon .material-icons {
  font-size: 32px;
  color: var(--color-primary-600);
}

.onboarding-title {
  font-size: 1.25rem;
  font-weight: 700;
  color: var(--color-text-primary);
  letter-spacing: -0.02em;
  margin-bottom: 10px;
  line-height: 1.3;
}

.onboarding-body {
  font-size: 0.9375rem;
  color: var(--color-text-secondary);
  line-height: 1.6;
  margin-bottom: 0;
}

.onboarding-progress {
  display: flex;
  gap: 8px;
  justify-content: center;
  margin: 24px 0 20px;
}

.onboarding-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-border-input);
  transition: background 200ms ease, transform 200ms ease;
}

.onboarding-dot.active {
  background: var(--color-primary-600);
  transform: scale(1.25);
}

.onboarding-dot.completed {
  background: var(--color-primary-300);
}

.onboarding-actions {
  display: flex;
  justify-content: center;
}

.onboarding-btn-primary {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 44px;
  padding: 0 24px;
  background: var(--color-primary-600);
  color: #FFFFFF;
  border: none;
  border-radius: var(--radius-lg);
  font-family: var(--font-family-base);
  font-size: 0.9375rem;
  font-weight: 600;
  cursor: pointer;
  transition: background var(--transition-normal), transform 0.1s ease;
}

.onboarding-btn-primary:hover {
  background: var(--color-primary-700);
}

.onboarding-btn-primary:active {
  transform: scale(0.98);
}

.onboarding-btn-primary .material-icons {
  font-size: 18px;
}

/* Step 4 final button: no arrow icon */
.onboarding-btn-primary.final .material-icons {
  display: none;
}

/* =========================================================
   CONFETTI
   ========================================================= */
.onboarding-confetti {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
  border-radius: var(--radius-2xl);
}

.confetti-piece {
  position: absolute;
  top: -10px;
  width: 8px;
  height: 8px;
  border-radius: 2px;
  animation: confettiFall 1s ease-in forwards;
  animation-play-state: paused;
}

.onboarding-confetti.active .confetti-piece {
  animation-play-state: running;
}

@keyframes confettiFall {
  0%   { transform: translateY(0) rotate(0deg) scale(1); opacity: 1; }
  100% { transform: translateY(300px) rotate(720deg) scale(0.5); opacity: 0; }
}

.confetti-piece:nth-child(1)  { left: 10%; background: #2563EB; animation-delay: 0ms;   animation-duration: 0.90s; }
.confetti-piece:nth-child(2)  { left: 20%; background: #16A34A; animation-delay: 80ms;  animation-duration: 1.00s; width: 6px;  height: 10px; }
.confetti-piece:nth-child(3)  { left: 30%; background: #F59E0B; animation-delay: 40ms;  animation-duration: 0.85s; }
.confetti-piece:nth-child(4)  { left: 42%; background: #7C3AED; animation-delay: 120ms; animation-duration: 1.10s; width: 10px; height: 6px; }
.confetti-piece:nth-child(5)  { left: 55%; background: #EC4899; animation-delay: 20ms;  animation-duration: 0.95s; }
.confetti-piece:nth-child(6)  { left: 65%; background: #2563EB; animation-delay: 100ms; animation-duration: 0.80s; width: 6px;  height: 6px; }
.confetti-piece:nth-child(7)  { left: 75%; background: #16A34A; animation-delay: 60ms;  animation-duration: 1.05s; }
.confetti-piece:nth-child(8)  { left: 85%; background: #F59E0B; animation-delay: 150ms; animation-duration: 0.90s; width: 10px; height: 8px; }
.confetti-piece:nth-child(9)  { left: 15%; background: #7C3AED; animation-delay: 200ms; animation-duration: 0.88s; }
.confetti-piece:nth-child(10) { left: 50%; background: #EC4899; animation-delay: 30ms;  animation-duration: 1.00s; border-radius: 50%; }
.confetti-piece:nth-child(11) { left: 38%; background: #2563EB; animation-delay: 90ms;  animation-duration: 0.92s; width: 6px;  height: 12px; }
.confetti-piece:nth-child(12) { left: 70%; background: #16A34A; animation-delay: 170ms; animation-duration: 1.02s; }

@media (prefers-reduced-motion: reduce) {
  .confetti-piece { animation: none; display: none; }
  .onboarding-modal { animation: none; }
  .onboarding-step { animation: none; }
}
```

```javascript
/* =========================================================
   ONBOARDING FLOW CONTROLLER
   ========================================================= */
const ONBOARDING_STEPS = [
  {
    icon: 'apartment',
    iconBg: '#EFF6FF',
    iconColor: '#2563EB',
    title: 'Witaj w LokalManager!',
    body: 'Zarządzaj nieruchomościami, licznikami i najemcami w jednym miejscu. Zacznijmy od krótkiego przeglądu.',
    cta: 'Dalej',
    final: false
  },
  {
    icon: 'add_home',
    iconBg: '#F0FDF4',
    iconColor: '#16A34A',
    title: 'Dodaj swoją pierwszą nieruchomość',
    body: 'Kliknij "Nieruchomości" w menu bocznym lub użyj przycisku poniżej. Każda nieruchomość może mieć wiele liczników, najemców i umów.',
    cta: 'Dalej',
    final: false
  },
  {
    icon: 'electric_meter',
    iconBg: '#FEF3C7',
    iconColor: '#F59E0B',
    title: 'Rejestruj odczyty liczników',
    body: 'Odczyty to podstawa rozliczeń. Zarejestruj odczyt w 4 krokach — zajmie to mniej niż minutę.',
    cta: 'Dalej',
    final: false
  },
  {
    icon: 'trending_up',
    iconBg: '#F5F3FF',
    iconColor: '#7C3AED',
    title: 'Śledź rentowność w czasie rzeczywistym',
    body: 'LokalManager automatycznie liczy zyski, koszty i trendy. Twój pulpit zawsze pokazuje aktualny stan finansów.',
    cta: 'Zacznij korzystać',
    final: true
  }
];

let currentOnboardingStep = 0;

function initOnboarding() {
  // Only show for new users
  if (localStorage.getItem('pms_onboarding_complete') === 'true') return;

  const overlay = document.getElementById('onboardingOverlay');
  if (!overlay) return;

  overlay.classList.add('visible');
  renderOnboardingStep(0);
}

function renderOnboardingStep(stepIndex) {
  const step = ONBOARDING_STEPS[stepIndex];
  const iconEl = document.getElementById('onboardingIconGlyph');
  const iconContainer = document.getElementById('onboardingIcon');
  const titleEl = document.getElementById('onboardingTitle');
  const bodyEl = document.getElementById('onboardingBody');
  const nextBtn = document.getElementById('onboardingNext');
  const stepEl = document.getElementById('onboardingStep');
  const confetti = document.getElementById('onboardingConfetti');

  // Animate step transition
  stepEl.style.animation = 'none';
  stepEl.offsetHeight; // reflow to reset animation
  stepEl.style.animation = '';

  // Update content
  iconEl.textContent = step.icon;
  iconContainer.style.background = step.iconBg;
  iconEl.style.color = step.iconColor;
  titleEl.textContent = step.title;
  bodyEl.textContent = step.body;
  nextBtn.childNodes[0].textContent = step.cta + ' ';

  // Final step: remove arrow, change button style slightly
  if (step.final) {
    nextBtn.classList.add('final');
    // Trigger confetti
    confetti.classList.add('active');
    // Remove confetti class after 1.3s (animation completes at ~1.2s)
    setTimeout(() => confetti.classList.remove('active'), 1300);
  } else {
    nextBtn.classList.remove('final');
    confetti.classList.remove('active');
  }

  // Update progress dots
  const dots = document.querySelectorAll('.onboarding-dot');
  dots.forEach((dot, i) => {
    dot.classList.remove('active', 'completed');
    if (i < stepIndex) dot.classList.add('completed');
    if (i === stepIndex) dot.classList.add('active');
  });

  // Update ARIA
  const progress = document.getElementById('onboardingProgress');
  if (progress) progress.setAttribute('aria-valuenow', stepIndex + 1);

  currentOnboardingStep = stepIndex;
}

function nextOnboardingStep() {
  if (currentOnboardingStep < ONBOARDING_STEPS.length - 1) {
    renderOnboardingStep(currentOnboardingStep + 1);
  } else {
    completeOnboarding();
  }
}

function completeOnboarding() {
  const overlay = document.getElementById('onboardingOverlay');
  if (!overlay) return;

  // Fade out modal
  const modal = document.getElementById('onboardingModal');
  modal.style.transition = 'transform 200ms ease-in, opacity 200ms ease-in';
  modal.style.transform = 'scale(0.95)';
  modal.style.opacity = '0';

  setTimeout(() => {
    overlay.classList.remove('visible');
    modal.style.transform = '';
    modal.style.opacity = '';
  }, 200);

  localStorage.setItem('pms_onboarding_complete', 'true');
}

// Auto-init on DOMContentLoaded
window.addEventListener('DOMContentLoaded', () => {
  // Small delay to let the main UI render first
  setTimeout(initOnboarding, 500);
});
```

---

## Appendix: Accessibility Checklist for Whimsy

| Element | Requirement | Implementation |
|---|---|---|
| All animations | `prefers-reduced-motion: reduce` disables all animations | `@media (prefers-reduced-motion: reduce)` wrapper on every keyframe usage |
| Toast notifications | Screen reader announcement | Use `role="status"` and `aria-live="polite"` on toast container |
| Success overlay | Immediate screen reader announcement | `role="status"` and `aria-live="assertive"` (blocking task completion) |
| Onboarding modal | Focus trap | JS focus management — Tab stays within `.onboarding-modal` while open |
| Onboarding modal | Escape key closes | `document.addEventListener('keydown', e => e.key === 'Escape' && completeOnboarding())` |
| Empty state CTAs | Keyboard accessible | Native `<button>` elements, no `div[onclick]` |
| Lease alert bell pulse | Plays once, not looping | `animation-iteration-count: 1` — looping motion is a WCAG 2.3.3 AAA violation |
| Confetti | Does not loop, disabled in reduced-motion | `animation-play-state: paused` by default, one-shot via `.active` class |
| Utility color coding | Color not sole differentiator | Icon always present alongside color — satisfies WCAG 1.4.1 |
| Counter animations | Starts at zero (not mid-value) | Counter starts at 0 regardless of target — no jarring jumps |
