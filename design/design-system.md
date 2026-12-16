# autozapchast.uz — Design System

Version 1.0 · 2026-12-17 · Source of truth for the visual layer of the website, PWA and manager panel.

**For the implementing agent.** This file defines visual design only. Do NOT add or remove form fields, wizard steps, statuses or business rules. Stack assumption: server-rendered HTML + plain CSS + small vanilla JS + HTMX; no React, no animation libraries. Reference mockups (27 artboards) live in the design canvas "autozapchast.uz — sayt dizayni"; artboard names are given in section 5.

Open items the owner must supply (never invent them): logo files, product photos, catalog prices, payment card and recipient, phone, address, working hours, Telegram handle, legal texts, cancellation and return deduction rules, real currency rates.

---

## 1. Design tokens

Dark is the default. Follow `prefers-color-scheme` on first visit, then persist the user's toggle in `localStorage` and set `data-theme` on `<html>` before first paint.

```css
:root {
  /* Typography */
  --font-sans: "Inter", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --font-size-xs: 12px;   /* badges, nav labels */
  --font-size-sm: 13px;   /* field labels, captions */
  --font-size-md: 15px;   /* body */
  --font-size-input: 16px;/* all inputs, never smaller (prevents iOS zoom) */
  --font-size-lg: 17px;   /* card titles, section h2 */
  --font-size-xl: 22px;   /* page h1 on phone */
  --font-size-2xl: 30px;  /* hero on phone, KPI numbers */
  --font-size-3xl: 40px;  /* hero on tablet; desktop uses clamp(34px, 5vw, 56px) */
  --line-height: 1.45;

  /* Radius */
  --radius-sm: 12px;  /* inputs, buttons, small tiles */
  --radius: 16px;     /* cards, option cards */
  --radius-lg: 20px;  /* bottom sheet, FAB, large panels */
  --radius-pill: 999px;

  /* Spacing — 8pt grid with 4pt half-step */
  --space-1: 4px;  --space-2: 8px;  --space-3: 12px; --space-4: 16px;
  --space-5: 24px; --space-6: 32px; --space-7: 40px; --space-8: 64px;

  /* Motion */
  --duration-fast: 120ms;
  --duration-base: 200ms;
  --duration-slow: 320ms;
  --stagger: 35ms;
  --ease-standard: cubic-bezier(0.2, 0.8, 0.2, 1);
  --ease-exit: cubic-bezier(0.4, 0, 1, 1);

  /* Layout */
  --content-max: 1200px;
  --tap-min: 44px;
  --safe-top: env(safe-area-inset-top, 0px);
  --safe-bottom: env(safe-area-inset-bottom, 0px);
}

[data-theme="dark"] {
  --color-bg: #0B1426;
  --color-surface: #14213D;
  --color-surface-2: #1B2B4D;
  --color-surface-3: #24375E;            /* neutral badge, disabled fill */
  --color-glass: rgba(27, 43, 77, 0.72); /* card fill */
  --color-text: #EAF0FA;
  --color-text-muted: #9AA8C2;
  --color-border: rgba(255, 255, 255, 0.08);
  --color-border-strong: rgba(255, 255, 255, 0.14); /* inputs, chips */

  --color-primary: #FF6B35;
  --color-primary-hover: #F2551A;
  --color-primary-pressed: #D9480F;
  --color-primary-contrast: #0B1426;     /* text on orange — see 1.1 */
  --color-primary-soft: rgba(255, 107, 53, 0.12);
  --color-price: #FF6B35;                /* price highlight text */

  --color-accent: #3B82F6;
  --color-accent-contrast: #0B1426;
  --color-accent-text: #93C5FD;          /* blue text on dark surfaces */
  --color-link: #60A5FA;

  --color-success: #22C55E;  --color-success-text: #4ADE80;  --color-success-soft: rgba(34, 197, 94, 0.14);
  --color-warning: #F59E0B;  --color-warning-text: #FBBF24;  --color-warning-soft: rgba(245, 158, 11, 0.14);
  --color-danger:  #EF4444;  --color-danger-text:  #F87171;  --color-danger-soft:  rgba(239, 68, 68, 0.14);
  --color-info:    #3B82F6;  --color-info-text:    #93C5FD;  --color-info-soft:    rgba(59, 130, 246, 0.14);

  --color-telegram: #2AABEE;
  --color-header-bg: #14213D;  --color-header-text: #EAF0FA;
  --color-footer-bg: #070E1C;  --color-footer-text: #9AA8C2;
  --color-focus: #3B82F6;

  --shadow-bar: 0 -12px 32px rgba(5, 10, 22, 0.5);   /* sticky bars, bottom sheet */
  --shadow-toast: 0 12px 32px rgba(5, 10, 22, 0.5);
  --blur-glass: 8px;
}

[data-theme="light"] {
  --color-bg: #F4F6FA;
  --color-surface: #FFFFFF;
  --color-surface-2: #E8ECF3;
  --color-surface-3: #E1E6EF;
  --color-glass: #FFFFFF;
  --color-text: #14213D;
  --color-text-muted: #55627A;
  --color-border: rgba(20, 33, 61, 0.12);
  --color-border-strong: rgba(20, 33, 61, 0.24);

  --color-primary: #FF6B35;
  --color-primary-hover: #F2551A;
  --color-primary-pressed: #D9480F;
  --color-primary-contrast: #0B1426;
  --color-primary-soft: rgba(255, 107, 53, 0.12);
  --color-price: #C2410C;

  --color-accent: #2563EB;
  --color-accent-contrast: #FFFFFF;
  --color-accent-text: #1D4ED8;
  --color-link: #2563EB;

  --color-success: #15803D;  --color-success-text: #15803D;  --color-success-soft: #DCFCE7;
  --color-warning: #92400E;  --color-warning-text: #92400E;  --color-warning-soft: #FEF3C7;
  --color-danger:  #B91C1C;  --color-danger-text:  #B91C1C;  --color-danger-soft:  #FEE2E2;
  --color-info:    #1D4ED8;  --color-info-text:    #1D4ED8;  --color-info-soft:    #DBEAFE;

  --color-telegram: #2AABEE;
  --color-header-bg: #14213D;  --color-header-text: #EAF0FA;   /* header stays navy in both themes */
  --color-footer-bg: #14213D;  --color-footer-text: #9AA8C2;
  --color-focus: #2563EB;

  --shadow-bar: 0 -8px 24px rgba(20, 33, 61, 0.12);
  --shadow-toast: 0 12px 32px rgba(20, 33, 61, 0.16);
  --blur-glass: 0px;
}

@media (prefers-reduced-motion: reduce) {
  :root { --duration-base: 1ms; --duration-slow: 1ms; --stagger: 0ms; }
}
```

### 1.1 Colour roles and contrast decisions

| Role | Rule |
|---|---|
| Orange | ONLY primary CTA fill, price highlights, advance/due amount, logo dot. Never for statuses, links or decoration. |
| Blue | Everything interactive or in progress: selected states, steppers, timeline, links, focus ring, charts, "new" badge. |
| Green / amber / red | Status meaning only, always together with a text label. |
| Navy scale | All surfaces. Depth comes from the surface step + 1px hairline, not from shadows. |

Contrast ratios below were calculated by hand with the WCAG formula; re-verify with an automated checker in CI.

- White on `#FF6B35` is about 2.9:1 and white on `#E8551F` about 3.7:1 — both fail AA for normal text. **Final: primary button = `#FF6B35` fill + `#0B1426` text (about 6.5:1) in both themes.** On pressed (`#D9480F`) in the light theme, white text may be used (large bold label only).
- Light theme price text uses `#C2410C` (about 5.2:1 on white), never `#FF6B35`.
- On dark surfaces use the `*-text` tints for coloured text (`#93C5FD`, `#4ADE80`, `#FBBF24`, `#F87171`); the base hues are for fills, icons and borders.
- Telegram button: `#2AABEE` fill + `#0B1426` text.

---

## 2. Foundations

### 2.1 Typography

Font: **Inter** (weights 400, 500, 600, 700; subsets latin, latin-ext, cyrillic, cyrillic-ext), self-hosted WOFF2 with `font-display: swap`. Chosen over Manrope because it stays legible at 12–13px on low-density budget screens, ships tabular figures, and its narrower numerals and Cyrillic keep long Russian strings shorter. Verify Uzbek glyph coverage (o‘ g‘ ʼ ў қ ғ ҳ) in the built font files.

| Style | Size / line | Weight | Use |
|---|---|---|---|
| Display | clamp(34px, 5vw, 56px) / 1.08, tracking -0.025em | 700 | Desktop hero |
| H1 hero (phone) | 30 / 1.15, tracking -0.02em | 700 | Home hero |
| H1 page | 22 / 1.3 (26 on info pages) | 700 | Page titles |
| H2 | 17 / 1.4 (28 on desktop sections) | 700 | Section and card titles |
| Body | 15 / 1.45 (16 / 1.5 desktop) | 400 | Default |
| Input | 16 | 400–500 | All form controls |
| Label | 13 | 500 | Field labels |
| Caption | 13 / 12 | 400 | Meta, hints |
| Badge | 12 | 600 | Status and type badges |
| Overline | 12, uppercase, tracking 0.06em | 600 | Group labels |
| Price | 16–20 | 700 | `font-variant-numeric: tabular-nums` |

Rules: all prices, quantities, dates, order numbers, VIN and part numbers use `tabular-nums`. Thousands separator is a thin non-breaking space (`3 550 000 so‘m`). Four UI languages (uz-Latn, uz-Cyrl, ru, en): every flex/grid child holding text gets `min-width: 0`; labels use `overflow-wrap: anywhere`; buttons may wrap to two lines (min-height, never fixed height); never truncate a status or price.

### 2.2 Grid and breakpoints

| Breakpoint | Columns | Side margin | Gutter | Notes |
|---|---|---|---|---|
| 320 | 1 | 16 | 12 | Tiles 2-up, OTP boxes shrink with `minmax(0,1fr)` |
| 375 / 430 | 1 | 16 | 12 | Reference phone width 390 |
| 768 (tablet portrait) | 2 | 24 | 24 | Content + 300px sticky summary; manager list + detail |
| 1024 (tablet landscape) | 2–3 | 24 | 24 | Manager: 76px rail + 348px list + detail |
| 1280+ | 3–4 | 24 | 16–24 | Content max-width 1200px, centred |

Mobile-first CSS; use `repeat(auto-fit, minmax(min(240px, 100%), 1fr))` for card grids so they collapse without media queries. Fixed elements respect `--safe-top` / `--safe-bottom`.

### 2.3 Elevation and glass

| Level | Fill | Border | Shadow / blur | Use |
|---|---|---|---|---|
| 0 | `--color-bg` | — | — | Page |
| 1 | `--color-surface` | hairline | — | Header, bottom nav, sticky bars, info panels |
| 2 (glass card) | `--color-glass` | 1px `--color-border` | `backdrop-filter: blur(var(--blur-glass))` only where content sits behind it | Cards, option cards, KPI tiles |
| 3 | `--color-surface` | hairline | `--shadow-bar` | Sticky totals bar, bottom sheet, toast |

Blur is static only: never animate an element that has `backdrop-filter`, and drop the blur entirely under `@supports not (backdrop-filter: blur(1px))` and on the light theme. Glow is allowed only as the focus/selected halo: `box-shadow: 0 0 0 4px var(--color-info-soft)`. No gradients on text, no neon, no decorative blobs.

### 2.4 Icons and imagery

Icons: **Lucide**, outline, stroke 1.8, `currentColor`; 20px inline, 24px in tiles and nav FAB, 16px inside badges. Inline SVG sprite, no icon font. Names used: `arrow-left, arrow-right, chevron-right, chevron-down, plus, check, x, search, car, truck, package, map-pin, layout-grid, layout-dashboard, home, user, users, camera, calendar, clock, shield, rotate-ccw, send, bell, clipboard-list, menu, arrow-left-right, trash-2, phone, pencil, wifi-off, settings, log-out, plane, sun, moon`. No emoji anywhere in the UI.

Imagery: real product photos on a neutral light background (`#EAF0FA` tile behind transparent or white-background photos), 4:3 on detail and desktop grid, 96×96 square in phone lists, radius 12. No AI-generated renders, no illustrations. Logo slot: 28–40px high (36 in phone header, 40 on desktop and login), `object-fit: contain`.

---

## 3. Components

All interactive elements: minimum hit area 44×44; visible focus ring `outline: 2px solid var(--color-focus); outline-offset: 2px` on `:focus-visible`; disabled = `--color-surface-3` fill + muted text, no opacity on text below AA.

### 3.1 Buttons

| Size | Height | Padding-x | Font | Radius |
|---|---|---|---|---|
| sm | 40 (hit area 44) | 14 | 14/600 | 12 |
| md | 44 | 18 | 15/600 | 12 |
| lg | 52 | 22 | 16/600 | 12 |

| Variant | Default | Hover | Pressed | Disabled | Loading |
|---|---|---|---|---|---|
| Primary | `--color-primary` fill, `--color-primary-contrast` text | `--color-primary-hover` | `--color-primary-pressed`, `scale(.98)` | `--color-surface-3` fill, muted text | Label stays, 16px spinner left, `aria-busy`, pointer-events none |
| Secondary | transparent, 1px `rgba(255,255,255,.18)` (light: white fill, 1px `--color-border-strong`), text colour | border one step stronger | `scale(.98)` | 50% border, muted text | as above |
| Ghost | no border, `--color-accent-text` | `--color-info-soft` fill | `scale(.98)` | muted text | as above |
| Danger | transparent, 1px danger at 50%, `--color-danger-text` | `--color-danger-soft` fill | `scale(.98)` | muted | as above |
| Telegram | `--color-telegram` fill, `#0B1426` text | 6% darker | `scale(.98)` | — | — |
| "Add" (dashed) | secondary with `border-style: dashed` | — | — | — | — |

One primary button per screen. Full-width on phone; sticky bottom bars hold at most two buttons (secondary 112–120px + primary flexible).

### 3.2 Form controls

- **Input / select / textarea:** height 52 (textarea auto, min 2 rows), radius 12, 1px `--color-border-strong`, fill `--color-bg` (light: white), padding 0 14, font 16. Label above (13/500, gap 6). Placeholder in muted colour. Focus: 1.5px `--color-accent` border + 4px `--color-info-soft` halo. Error: 1.5px `--color-danger` border, message 13px `--color-danger-text` under the field, `aria-invalid`. Disabled: 55% opacity on the whole field group.
- **VIN / part number / phone / amounts:** `tabular-nums`; VIN and card numbers get `letter-spacing: .04em`.
- **Quantity stepper:** 52px high group, two 52×52 buttons with a 44px value between.
- **OTP input:** 6 boxes in `repeat(6, minmax(0,1fr))`, gap 8, height 60, radius 12, 24/600 tabular; active box uses the focus style; `inputmode="numeric"`, `autocomplete="one-time-code"`; resend timer below in muted 14px.
- **File upload with preview:** 88×88 thumbnails, radius 12, remove button 28px circle at top-right (hit area 44); "add" tile is the same size with 1.5px dashed border, camera icon and label.
- **Checkbox (consent):** 24×24, `accent-color: var(--color-accent)`, label 13px, whole row min-height 44.
- **Segmented control:** track = `--color-bg` + hairline, padding 4, radius 12; segments min-height 44, radius 8, 13/600; selected = `rgba(59,130,246,.22)` fill + `--color-accent-text`; `aria-pressed`. Max 5 segments on phone (12px font at 5).
- **Chips (filters):** height 44, pill, 1px `--color-border-strong`, 14/500; selected = `--color-accent` fill + `--color-accent-contrast` text, 600. Rows scroll horizontally with hidden scrollbar or wrap.
- **Garage chip:** pill 44 high, `--color-info-soft` fill, 1px blue at 40%, car icon + model + chevron-down; empty variant = plain chip with plus icon "Avtomobil tanlang".
- **Language switcher:** 44px outlined button showing the current code (O‘Z / ЎЗ / РУ / EN) opening a bottom sheet on phone / menu on desktop; in the cabinet it is a 4-segment control with full names.
- **Theme toggle:** 44×44 outlined icon button (sun / moon); in the cabinet a 3-segment control: To‘q / Yorug‘ / Tizim.

### 3.3 Radio / option card (price option)

Whole card is one `button[aria-pressed]` (or a radio in a `fieldset`), padding 14, radius 16, gap 10.
Rows: (1) type badge + brand (600) + radio dot right; (2) part number, muted tabular 13px; (3) "Tovar narxi" — goods price; (4) truck icon 16px + shipping method + "· N–M ish kuni" muted — shipping price; (5) hairline, then "Jami" — line total 17/700.

| State | Border | Fill | Extra |
|---|---|---|---|
| Default | 1.5px `--color-border` | `--color-glass` | radio ring `rgba(255,255,255,.3)` |
| Hover (desktop) | `--color-border-strong` | same | — |
| Pressed | same | same | `scale(.98)` 120ms |
| Selected | 1.5px `--color-accent` | `--color-info-soft` | halo `0 0 0 4px rgba(59,130,246,.10)`; radio dot scales 0→1 in 200ms |
| Disabled | hairline | 50% opacity | — |

Type badges: Original = success, Analog = info, Ishlatilgan (used) = warning.

### 3.4 Stepper (request wizard)

Horizontal on phone and tablet, 4 equal columns; vertical variant on desktop left rail uses the same tokens. Dot 28px. Done: `--color-accent` fill + check 16px (stroke 2.6), connector `--color-accent`. Current: `--color-bg` fill, 2px accent border, number in `--color-accent-text`, 4px soft halo, label 700 in text colour. Next: `--color-surface-2` fill, hairline border, muted number and label. Connector 2px, sits at the dot's vertical centre. Header shows "N / 4" at the right.

### 3.5 Timeline (order tracking)

Vertical list, row min-height 60, dot 28px left with a 2px connector that fills the row height. Done: accent dot + check, accent connector, title 600 + muted timestamp. Current: hollow dot with accent ring and halo, title in `--color-accent-text`, sub-line with latest event. Upcoming: `--color-surface-2` dot, muted title, neutral connector. Eight steps in the fixed order from the brief; "Bekor qilindi" / "Qaytarildi" replace the tail with a danger / neutral terminal dot.

### 3.6 Status badges

Pill, padding 2×8 (2×9 on desktop), 12/600, `white-space: nowrap`. Three treatments so that state never relies on hue alone: **filled** (needs action now), **soft** (in progress / informational), **outline** (terminal or inactive).

| Request status | Treatment | Dark: bg / text | Light: bg / text |
|---|---|---|---|
| Yangi (new) | filled info | `#3B82F6` / `#0B1426` | `#2563EB` / `#FFFFFF` |
| Ko‘rib chiqilmoqda (reviewing) | neutral | `#24375E` / `#EAF0FA` | `#E1E6EF` / `#3B4A66` |
| Aniqlik kerak (clarification needed) | soft warning | `rgba(245,158,11,.14)` / `#FBBF24` | `#FEF3C7` / `#92400E` |
| Narxlar yuborildi (prices sent) | soft info | `rgba(59,130,246,.14)` / `#93C5FD` | `#DBEAFE` / `#1D4ED8` |
| Qabul qilindi (accepted) | soft success | `rgba(34,197,94,.14)` / `#4ADE80` | `#DCFCE7` / `#15803D` |
| Topilmadi (not found) | outline neutral | 1px `rgba(255,255,255,.28)` / `#9AA8C2` | 1px `rgba(20,33,61,.3)` / `#55627A` |
| Rad etildi (declined) | soft danger | `rgba(239,68,68,.14)` / `#F87171` | `#FEE2E2` / `#B91C1C` |

| Order status | Treatment | Dark: bg / text | Light: bg / text |
|---|---|---|---|
| Avans kutilmoqda (awaiting advance) | soft warning | `rgba(245,158,11,.14)` / `#FBBF24` | `#FEF3C7` / `#92400E` |
| Avans qabul qilindi (advance received) | soft success | `rgba(34,197,94,.14)` / `#4ADE80` | `#DCFCE7` / `#15803D` |
| Xorijda buyurtma qilindi (ordered abroad) | neutral | `#24375E` / `#EAF0FA` | `#E1E6EF` / `#3B4A66` |
| Yo‘lda (on the way) | soft info | `rgba(59,130,246,.14)` / `#93C5FD` | `#DBEAFE` / `#1D4ED8` |
| Bojxonada (at customs) | soft warning | `rgba(245,158,11,.14)` / `#FBBF24` | `#FEF3C7` / `#92400E` |
| Yetib keldi (arrived) | soft success | `rgba(34,197,94,.14)` / `#4ADE80` | `#DCFCE7` / `#15803D` |
| Viloyatga jo‘natildi / olib ketishga tayyor (sent to region / ready for pickup) | filled info | `#3B82F6` / `#0B1426` | `#2563EB` / `#FFFFFF` |
| Yakunlandi (completed) | outline success | 1px `rgba(74,222,128,.5)` / `#4ADE80` | 1px `#15803D` / `#15803D` |
| Bekor qilindi (cancelled) | soft danger | `rgba(239,68,68,.14)` / `#F87171` | `#FEE2E2` / `#B91C1C` |
| Qaytarildi (returned) | outline neutral | 1px `rgba(255,255,255,.28)` / `#9AA8C2` | 1px `rgba(20,33,61,.3)` / `#55627A` |

Channel badges (Sayt / Telegram / Telefon / Instagram): neutral treatment for all four, distinguished by label only.

### 3.7 Cards, tiles, lists

- **Card:** glass fill, hairline, radius 16, padding 16 (12 for list cards, 20–24 on desktop). Clickable cards are `<a>`; hover lifts `translateY(-2px)` + stronger border (desktop only), press `scale(.98)`.
- **Part card (list, phone):** photo 96×96 left, right column: type badge, name 600, "brand · number" muted tabular 13, price in `--color-price` 16/700 pinned to bottom. **Grid (desktop/tablet):** photo 4:3 on top, same text stack, padding 14.
- **Quick-action tile:** radius 16, min-height 96, icon 24 in accent tint, label 14/600. The "Qism so‘rash" tile is full-width with `--color-primary-soft` fill, 1px orange at 35%, 48px orange icon square.
- **KPI tile:** label 13 muted, value 30/700 tabular, sub-line 12 muted; the tile needing attention gets a 1px blue border and the value in `--color-accent-text`.
- **Amount rows:** label muted left, value tabular right, 8px row gap; total row separated by a hairline, 600; the highlighted row (advance, due, customer total) is a `--color-primary-soft` box, radius 12, padding 10×12, value in `--color-price` 17–18/700.
- **Settings list row:** min-height 56, icon 20 accent tint, label, optional value/badge, chevron; rows separated by hairlines inside one card.
- **Tables (manager, desktop):** real `<table>`, header 12/600 muted, cell padding 8×10, bottom hairline per row; on phone wrap in `overflow-x: auto` with the first column sticky, or convert to cards.

### 3.8 Navigation and bars

- **Customer header (phone):** 60–64px, `--color-header-bg`, logo slot left, language button + theme toggle right. Inner pages: back button 44, title 17/600, optional right meta or badge.
- **Customer bottom nav:** 5 slots — Bosh sahifa, Katalog, centre FAB (56×56, radius 20, orange, plus icon, raised 20px), Buyurtmalar, Kabinet. Labels 11/500, icons 20, active = `--color-link`, inactive = muted. Padding-bottom `14px + var(--safe-bottom)`. Hidden on wizard steps and pages with a sticky action bar.
- **Manager top bar:** sticky, title 18/600 + date line, notification button with 8px blue dot.
- **Manager bottom nav:** Boshqaruv, So‘rovlar, centre "+" (60×60, raised 24px, quick add), Buyurtmalar, Yana. At 1024+ it becomes a 76px left rail with the "+" on top and settings at the bottom.
- **Sticky action / totals bar:** `--color-surface`, top hairline, `--shadow-bar`, padding `12px 16px calc(20px + var(--safe-bottom))`. Totals variant lists Tovar / Xorijdan yetkazish / Jami / Avans (N%) above the primary button. At 768+ it becomes a 300px sticky right column card (radius 20).
- **Desktop header:** 72px, logo, text nav (15/500), language, theme, "Kirish" secondary button; wraps on narrow widths.
- **Footer:** `--color-footer-bg`, 14px muted links, wraps.

### 3.9 Overlays and feedback

- **Bottom sheet:** radius 20 top corners, `--color-surface`, 4×36 grabber, max-height 85vh, scrim `rgba(5,10,22,.6)`; closes on scrim tap, Esc, swipe down. Desktop: centred dialog max 480px.
- **Toast:** top on phone (below header), bottom-right on desktop; `--color-surface-2`, 1px status border at 40%, radius 12, icon + text, auto-dismiss 4s, `role="status"`.
- **Banner:** full-width inline strip, soft status fill, icon + text 13/600; offline banner is persistent at the very top.
- **Empty state:** 56px icon tile (radius 16, soft blue), title 17/700, one muted sentence, one primary action. "Nothing found" in catalog always offers "So‘rov yuborish".
- **Skeleton:** blocks in `--color-surface-2` with radius 8 (12 for image), matching the final layout line for line; shimmer per motion spec.
- **Charts (manager):** single hue `--color-accent`; horizontal bars 8px high with value labels at the right; weekly columns with 4px top radius, non-working days in `--color-surface-3`; axis hairline only, no grid, no legend for single series; every chart has a text alternative (`role="img"` + `aria-label` with the values).

---

## 4. Motion

Principles: animate only `transform` and `opacity`; nothing with `backdrop-filter` moves; every animation has a finished static state so nothing depends on motion to become visible; all durations come from tokens. HTMX: use `.htmx-added` for entry (start state) and `.htmx-swapping` for exit; set `hx-swap="innerHTML swap:120ms settle:200ms"`. Page transitions: `@view-transition { navigation: auto; }` with a fallback of plain navigation where unsupported.

| Interaction | Property | Duration · easing | Reduced-motion fallback |
|---|---|---|---|
| Button press | `transform: scale(.98)`; fill → pressed colour | fast 120ms · standard | Colour change only |
| Card hover / press | hover `translateY(-2px)` + border; press `scale(.98)` | base 200ms · standard (press 120ms) | Border colour only |
| Input focus ring | halo pseudo-element `opacity 0→1` (border colour switches instantly) | fast 120ms · standard | Appears instantly |
| Search | 250ms debounce on input; results `opacity 0→1` + `translateY(8px→0)`, stagger 35ms, cap at 8 items | base 200ms · standard | `opacity` 120ms, no shift, no stagger |
| Skeleton shimmer | highlight pseudo-element `translateX(-100%→100%)` | 1200ms · linear · infinite | Static block |
| Nothing found → send a request | previous list `opacity 1→0` (120ms exit), empty state `opacity` + `translateY(12px→0)` | slow 320ms · standard | `opacity` 120ms |
| Stepper progress | connector `scaleX(0→1)`, origin left; then check `opacity 0→1` + `scale(.6→1)` | slow 320ms, then base 200ms · standard | Final state instantly |
| Order timeline | per step: connector `scaleY(0→1)`, origin top; dot `opacity 0→1`; stagger 40ms, done steps only | slow 320ms · standard | Fully drawn |
| Bottom sheet | sheet `translateY(100%→0)`; scrim `opacity 0→1` | open slow 320ms · standard; close base 200ms · exit | `opacity` 120ms |
| Toast | `translateY(-16px→0)` + `opacity` (desktop: from +16px) | in base 200ms · standard; out fast 120ms · exit | `opacity` only |
| Tab / chip / segment indicator | one shared indicator element `translateX` + `scaleX` to the new item | base 200ms · standard | Jumps instantly |
| Dashboard counters | text count-up via `requestAnimationFrame`, 0 → value, once per load | 640ms (2× slow) · ease-out | Final number instantly |
| Sticky totals price tick | changed value: `translateY(6px→0)` + `opacity 0→1` (re-trigger by toggling a class) | fast 120ms · standard | Value swaps instantly |
| Radio dot (option card) | `transform: scale(0→1)`; card border colour | base 200ms · standard | Instant |
| Page transition | View Transitions cross-fade: old `opacity 1→0` (120ms exit), new `opacity 0→1` + `translateX(8px→0)`; header and bottom nav get their own `view-transition-name` and stay still | base 200ms · standard | No animation; unsupported browsers navigate normally |
| Pull-to-refresh hint | icon `translateY` follows finger (max 64px) + `rotate` proportional; on release spins while loading, then returns | return base 200ms · standard | Icon appears without rotation |
| Chart bars | `scaleX` / `scaleY(0→1)`, stagger 40ms | slow 320ms · standard | Final state |

Performance budget: no more than ~12 elements animating at once on phone; `will-change` only for the duration of sheet/toast animations; no scroll-linked JS animation.

---

## 5. Page layouts

Block order is top to bottom. "Canvas" names the reference artboard.

### 5.1 Customer

**Home** — canvas: `Main` (phone), `HomeDesktop` (desktop)
- Phone: header → hero (eyebrow badge, H1 "Zapchastni siz uchun topamiz", lead, quick-form card: VIN + part name + primary CTA) → part-number search → quick-action tiles (wide "Qism so‘rash" + 2×2: Buyurtmani kuzatish, Katalog, Mening garajim, Yuk mashinalari) → how it works (4-step vertical list with connectors) → trust blocks 2×2 → catalog highlights (2 list cards + "Hammasi") → Telegram contact card → bottom nav. Section gap 28, side margin 16.
- Tablet: hero two columns (text left, form card right, max 460px), tiles 5-up, steps 2×2, trust 4-up, catalog 3-up.
- Desktop: 72px header; hero padding 64/56 with text + part-number search left and the form card right; tiles 5-up; steps as 4 columns with a 2px blue top rule and "01–04" numerals; trust band on `--color-surface` full width; catalog 4-up grid; Telegram band (radius 20); footer.

**Request wizard** — canvas: `Wizard1`, `Wizard` (step 2), `Wizard3`, `Wizard4`
- Phone: header with back + "N / 4" → horizontal stepper → page title + one-line hint → form cards → sticky bar (step 1: single primary; steps 2–4: "Orqaga" 112px + primary). No bottom nav.
  1. Vehicle: VIN / frame number card with inline format check; "yoki qo‘lda tanlang" divider; card with type (segmented) → make → model → year → engine (each select enables the next); optional registration-certificate photo upload.
  2. Parts: garage chip summarising the vehicle; repeatable part cards (name, part number, quantity stepper, comment, photo of the old part) with delete; dashed "Yana qism qo‘shish".
  3. Contact: name, phone, region select, contact method (segmented), driver / workshop (segmented).
  4. Review & consent: three summary cards (vehicle, parts, contact) each with "O‘zgartirish"; consent checkbox; info note; primary "So‘rovni yuborish".
- Tablet: same single column, max-width 560px centred, stepper full width.
- Desktop: two columns — left 280px sticky vertical stepper with the vehicle summary, right the form (max 640px); action buttons inline at the form's bottom right.

**Request page with price options** — canvas: `Options` (phone, interactive), `TabOptions` (tablet)
- Phone: header (request number + status badge) → title + hint → per part: name + quantity, then option cards stacked (gap 10) → sticky totals bar (Tovar / Xorijdan yetkazish / Jami / Avans N% + "Tanlovni tasdiqlash"). Reserve bottom padding equal to the bar height.
- Tablet: grid `minmax(0,1fr) 300px`, gap 24; options left, sticky summary card right.
- Desktop: options in 2 columns per part (3 if three options), summary card 340px sticky right.

**Order tracking** — canvas: `Tracking`
- Phone: header (order number + status badge) → expected date-range card (blue border, calendar icon, 20/700 range) → status timeline card → amounts card (goods, shipping from abroad, regional delivery, total, advance, paid, due highlighted) → payment instructions card (copyable card number) → shipment details card → return request button (danger outline) + note.
- Tablet / desktop: two columns — left: date card + timeline; right: amounts, payment, shipment, return. Desktop max 1200 with a 420px right column.

**Catalog and part detail** — canvas: `Catalog`, `Part`
- Catalog phone: title + search → "Showing parts for <my car> · All parts" two-segment bar → filter chips → result count → list cards → bottom nav. States shown on the artboard: results, skeleton, nothing found.
- Catalog tablet: 2–3 column grid cards, chips wrap. Desktop: left filter column 260px (chips become a checklist), 3–4 column grid, garage bar above the grid.
- Part detail phone: back header → 4:3 photo full-bleed → type badge, name, brand · number → garage-fit note → price card → properties card → order terms card → sticky "Shu qismni so‘rash". Tablet/desktop: photo left (50%), info column right, button inline.

**Login, cabinet, My garage** — canvas: `Login`, `Cabinet`, `Garage`
- Login: logo, title, Telegram button, divider, phone summary row with "O‘zgartirish", 6-digit OTP, resend timer, disabled/enabled primary, terms line pinned to bottom. Tablet/desktop: the same card centred, max 420px.
- Cabinet: header → profile card → active order card (8-segment progress, expected range) → requests (cards; the one with prices sent carries its own primary "Variantni tanlash") → settings card (garage link, language, theme, logout) → bottom nav. Desktop: left menu 240px + content in 2 columns.
- My garage: hint → vehicle cards (selected one has blue border and "Tanlangan" badge; actions: Qism so‘rash / Katalog; others: Tanlash, edit, delete) → dashed "Avtomobil qo‘shish" → empty state.

**Info pages, 404, offline** — canvas: `Info`, `NotFound`, `Offline`
- Info (delivery, payment & cancellation, returns, contacts, legal): back header → page-switch chips → article: H1 26, lead in muted, H2 17 sections, body 15/1.45 (legal text 14/1.6, numbered clauses, max line length ~70 characters) → contact card. Desktop: left sticky list of the five pages (240px) + article max 720px.
- 404: centred numeral, title, one sentence, primary "Qism so‘rash" + secondary "Bosh sahifaga".
- Offline: persistent warning banner, centred icon tile, title, sentence, "Qayta urinish", list of cached orders.

### 5.2 Manager panel

Dark by default, phone-first; identical tokens and components.

| Screen | Canvas | Phone layout | Tablet (768 / 1024) |
|---|---|---|---|
| Dashboard | `Manager` | sticky top bar → KPI 2×2 (new requests, awaiting advance, in transit, returns) → 3 quick actions → "requests by channel" bars → weekly activity columns → latest requests → bottom nav | KPI 4-up, charts side by side, requests list in the right column |
| Request list | `MReq` | title + search → status chips (scroll) → channel segmented filter → request cards (number · vehicle, status badge, parts line, channel badge + time · region) | Becomes the 348px list column |
| Request detail + quote form | `Quote` (interactive) | header with channel + status → customer card → part being quoted (photo, n / total) → "Qism" card: cost, currency, markup → "Yetkazish" card: method, price → live calculation card (blue border) → "Yana variant qo‘shish" → sticky bar: Topilmadi + Narxlarni yuborish | `TabManager`: rail + list + detail; detail is a 2-column grid, live calculation spans both columns with the actions inline |
| Order detail | `MOrder` | header + status → customer → status action card (primary = next status, secondary: other status / message customer) → payments + amounts → shipment → cancellation calculation → return calculation | Two columns: status + payments left, shipment + calculations right |
| Staff (owner only) | `MStaff` | list rows: avatar, name, phone, role badge, edit; dashed "Xodim qo‘shish"; "Faqat egasi" badge in the header | Table |
| Business settings | `MSettings` | link list (staff, holidays, currency rates) → business rules card → payment details card → contacts card → sticky "Saqlash" | Two columns of cards |
| Holidays | `MHolidays` | hint → year segmented → date rows with delete → "add day" card | List left, add form right |
| Currency rates | `MRates` | hint → one input per currency (label "1 USD · …", suffix "so‘m") → last-updated note → sticky "Saqlash"; save confirms with a toast | Same, max 560px |

---

## 6. Accessibility and quality checklist

- All text/background pairs meet WCAG AA (4.5:1; 3:1 for text ≥ 24px or ≥ 18.66px bold). Re-check both themes after any token change.
- Colour is never the only signal: statuses have labels, selected option cards have the radio dot and halo, errors have text.
- Real elements: `<button>`, `<a href>`, `<input>` with `<label>`; icon-only buttons have `aria-label`; decorative SVG is `aria-hidden`.
- Focus order follows the visual order; focus is trapped in bottom sheets and returned on close.
- `prefers-reduced-motion` honoured everywhere (section 4); no auto-playing carousels.
- Inputs ≥ 16px; touch targets ≥ 44px; nothing essential within the safe-area insets.
- Test at 320px width with Russian and Uzbek Cyrillic strings; no horizontal page scroll, no clipped labels.
- Budget-device target: first load usable on slow 3G — critical CSS inline, one font family in WOFF2 (subset per script), images lazy-loaded with fixed aspect ratios, no layout shift when skeletons are replaced.

## 7. Notes on the mockups

- All amounts, order numbers, brands, part numbers, currency rates and holiday rows in the mockups are sample data.
- Bracketed text such as `[NARX]`, `[KARTA RAQAMI]`, `[QOIDA BO‘YICHA]` marks facts that must come from the owner.
- One mockup detail is a proposal, not a requirement: in wizard step 2 a new empty part card shows only name and part number until a name is typed. If the owner prefers, show all five fields immediately — the field set itself is unchanged.
- The light theme is specified through tokens and shown on the design-system artboard (`System`); individual pages were drawn in dark only.
