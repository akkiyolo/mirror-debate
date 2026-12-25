---
name: "Mirror Debate — Broadcast Stage"
description: "High-contrast dark broadcast stage design system for Mirror Debate, pitting saffron-amber (You) against electric-cyan (Mirror You) in Hindi, English, and Hinglish."
---

## Overview

Mirror Debate is a debate-practice app built around a **"You vs You"** broadcast stage metaphor. The interface feels like a live televised debate arena rather than a SaaS dashboard: deep near-black stage surfaces (`#0E0B12`) with a faint spotlight vignette and subtle film grain, split down the center between the user's warm saffron-amber (`#FFB347`) and the AI opponent's cool electric cyan (`#5CE1E6`).

- **Brand Personality:** Sharp, competitive, theatrical, encouraging.
- **Target Audience:** Indian learners practicing structured debate in Hindi, English, and Hinglish.
- **Design Style:** High-Contrast Broadcast Stage — bold condensed display headlines, crisp tabular timers, 16px rounded dark containers, zero decorative gradients, zero emojis, and zero stock illustrations.

## Colors

The palette anchors on the near-black stage ground (`#0E0B12`) and off-white stage ink (`#F5F0E8`), splitting semantic identity into warm **Saffron Amber** (`#FFB347`) for the user and cool **Electric Cyan** (`#5CE1E6`) for Mirror You.

- **Saffron Amber (`saffron-amber`):** Represents the user's side, mic controls, "FOR" stance, and user waveform/transcript bubbles. Paired with deep amber-black (`#2A1800`) for text on amber fills.
- **Electric Cyan (`electric-cyan`):** Represents Mirror You's reflected side, "AGAINST" stance, and AI waveform/transcript bubbles. Paired with deep cyan-black (`#002021`) for text on cyan fills.
- **Stage Surfaces:** Near-black `#0E0B12` base stepping outward to `#17131D`, `#1E1A22`, and `#29242E` for elevated cards and interactive controls.

```yaml
colors:
  saffron-amber: "#FFB347"
  on-saffron-amber: "#2A1800"
  electric-cyan: "#5CE1E6"
  on-electric-cyan: "#002021"
  stage-dark: "#0E0B12"
  on-stage-dark: "#F5F0E8"
  stage-text: "#F5F0E8"
  user-container: "#2A1800"
  on-user-container: "#FFDDB6"
  user-border: "#845400"
  mirror-container: "#002021"
  on-mirror-container: "#BAFDFF"
  mirror-border: "#00696C"
  surface: "#0E0B12"
  surface-container-low: "#17131D"
  surface-container: "#1E1A22"
  surface-container-high: "#29242E"
  on-surface: "#F5F0E8"
  on-surface-variant: "#CAC6BE"
  outline: "#4A454E"
  outline-variant: "#332F37"
  success: "#45DFA4"
  on-success: "#002114"
  success-container: "#003825"
  on-success-container: "#BEFFDC"
  error: "#FF8887"
  on-error: "#410006"
  error-container: "#670211"
  on-error-container: "#FFDAD8"
```

## Typography

A four-role broadcast typography system: **Anton** for bold condensed stage headlines, **Inter** for crisp UI controls and English copy, **Mukta** for Devanagari/Hindi script and Hinglish clarity, and **JetBrains Mono** with `tabular-nums` for countdown timers, round counters, and audio durations.

```yaml
typography:
  display-xl:
    fontFamily: "Anton"
    fontSize: 64px
    fontWeight: 400
    lineHeight: 68px
    letterSpacing: 0.5px
  display-xl-mobile:
    fontFamily: "Anton"
    fontSize: 32px
    fontWeight: 400
    lineHeight: 36px
    letterSpacing: 0.25px
  display-lg:
    fontFamily: "Anton"
    fontSize: 48px
    fontWeight: 400
    lineHeight: 52px
    letterSpacing: 0.5px
  display-lg-mobile:
    fontFamily: "Anton"
    fontSize: 30px
    fontWeight: 400
    lineHeight: 34px
    letterSpacing: 0.25px
  headline-lg:
    fontFamily: "Anton"
    fontSize: 36px
    fontWeight: 400
    lineHeight: 40px
    letterSpacing: 0.4px
  headline-lg-mobile:
    fontFamily: "Anton"
    fontSize: 26px
    fontWeight: 400
    lineHeight: 30px
    letterSpacing: 0.25px
  headline-md:
    fontFamily: "Anton"
    fontSize: 28px
    fontWeight: 400
    lineHeight: 32px
    letterSpacing: 0.25px
  title-lg:
    fontFamily: "Inter"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.2px
  title-md:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: -0.1px
  body-lg:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0.2px
  label-md:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.3px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 14px
    letterSpacing: 0.4px
  hindi-lg:
    fontFamily: "Mukta"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 30px
    letterSpacing: 0px
  hindi-md:
    fontFamily: "Mukta"
    fontSize: 16px
    fontWeight: 500
    lineHeight: 24px
    letterSpacing: 0px
  hindi-sm:
    fontFamily: "Mukta"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  mono-xl:
    fontFamily: "JetBrains Mono"
    fontSize: 44px
    fontWeight: 700
    lineHeight: 48px
    letterSpacing: -0.5px
  mono-xl-mobile:
    fontFamily: "JetBrains Mono"
    fontSize: 30px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.25px
  mono-lg:
    fontFamily: "JetBrains Mono"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 30px
    letterSpacing: -0.2px
  mono-md:
    fontFamily: "JetBrains Mono"
    fontSize: 16px
    fontWeight: 500
    lineHeight: 22px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "JetBrains Mono"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop screens target **1440px** width with a centered stage container (`max-w-[1360px]`) and a strict 8px spacing rhythm. Mobile layouts (`380px`) stack the mirror split vertically (top = Mirror You, bottom = You) while preserving generous 48px+ touch targets.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 32px
```

## Elevation & Depth

Depth is achieved through **tonal surface stepping** (`#0E0B12` → `#17131D` → `#1E1A22` → `#29242E`) and crisp 1px structural borders (`outline-variant: #332F37`). The stage uses a faint radial spotlight vignette and subtle film grain overlay. Do not use heavy drop shadows, glassmorphism blurs, or decorative multi-color gradients.

## Shapes

Cards and stage panels use a signature **16px (`lg`)** corner radius, while pills, toggles, and circular mic triggers use `full` (`9999px`).

```yaml
rounded:
  sm: 6px
  DEFAULT: 10px
  md: 12px
  lg: 16px
  xl: 24px
  full: 9999px
```

## Motion & Micro-interaction

Broadcast-crisp transitions: immediate button and toggle feedback at 100ms, panel and drawer reveals at 220ms. Waveform bars animate smoothly on `transform` (`scaleY`) and `opacity` only. Respect `prefers-reduced-motion`.

```yaml
motion:
  state-change:
    duration: 100ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 220ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone:** Direct, athletic, encouraging—like a sharp debate coach at ringside.
- **Bilingual Support:** English UI chrome paired naturally with Hindi (Devanagari in Mukta) topics and Hinglish transcript examples.
- **Constraints:** No emojis anywhere in UI or copy. No stock illustrations. No "gradients-everywhere" fills. Placeholder numbers and quotes are clearly marked.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
