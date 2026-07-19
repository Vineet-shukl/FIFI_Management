---
name: stadiumpulse-design
description: Design system & UI rules for all StadiumPulse AI screens — follow for every page, component, and animation in this project.
---

# StadiumPulse Design Skill

Follow this on EVERY UI task in this project. If a change violates a rule here, fix the change, not the rule (unless the user overrides).

## 1. Brand & Visual Language
- **Theme:** Dark "night-match" — deep navy field (`#060913` → `#0b1226`), glassmorphism cards.
- **Palette (CSS vars, never hardcode):**
  - `--pitch #22c55e` (green — success, fan actions)
  - `--accent #38bdf8` (sky — primary interactive)
  - `--accent2 #a855f7` (purple — secondary/gradient end)
  - `--gold #fbbf24` (highlights, live indicators)
  - `--text #e6edf7`, `--muted #8b98b8`, `--border rgba(255,255,255,.09)`
- **Gradients:** always `pitch → accent → accent2` left-to-right for headings/CTAs.
- **Radii:** cards 20–24px, buttons 14px or pill (999px). **Glass:** `backdrop-filter: blur(14px+)` + translucent bg + 1px border.

## 2. Typography
- System stack (`Segoe UI, system-ui`). Headings 800–900 weight, tight letter-spacing (−1px+ on hero).
- Fluid sizes only: `clamp(min, vw-based, max)`. Never fixed px on headings.
- Body line-height ≥ 1.6. Muted color for secondary text.

## 3. Animation Rules
- **Purposeful, not decorative-only**: every animation communicates state (live data pulses, entrance = hierarchy order, hover = affordance).
- Entrance: `fadeUp` staggered 0.1–0.15s apart, 0.6–0.8s ease. Use IntersectionObserver for below-fold reveals.
- Hover: `translateY(-4~6px)` + glow shadow in the element's accent color, 0.2–0.25s.
- Ambient: slow (20s+) rotations/floats; pulse dots for "live" things; gradient shine on brand text.
- Canvas particle background allowed on hero only; cap particles ≤ 90 and pause off-screen.
- **ALWAYS honor `prefers-reduced-motion`** — kill all animation in one media query.
- Never animate `width/height/top/left`; only `transform` and `opacity` (compositor-friendly).

## 4. Responsiveness (mobile-first, every device)
- Breakpoints: **≤480 phone, ≤768 tablet, ≤1024 small laptop, >1024 desktop.**
- Grids: `repeat(auto-fit, minmax(240–280px, 1fr))` — never fixed column counts.
- Nav: hamburger drawer ≤768px; sticky glass bar on all sizes.
- Touch targets ≥ 44×44px. No hover-only functionality — everything tappable.
- Test at 360px width mentally before shipping; no horizontal scroll ever (`overflow-x:hidden` guard).
- Use `dvh` not `vh` for full-height sections (mobile URL-bar safe).

## 5. Ease of Operation (UX)
- Max 2 primary CTAs visible at once; primary = filled gradient, secondary = ghost.
- Every section reachable from nav; smooth-scroll; back-to-top after 1 screen.
- Interactive demos > static text (e.g., clickable language chips, live typewriter).
- Loading/skeleton states for anything async. Feedback within 100ms of any tap.
- Labels + emoji icons for instant scanning; short copy (≤ 2 lines per card).

## 6. Accessibility (WCAG 2.1 AA)
- Contrast ≥ 4.5:1 body, 3:1 large text. Focus-visible rings on all interactive elements.
- `aria-label` on icon-only buttons, `aria-hidden` on decorative SVG/canvas.
- Semantic landmarks: `nav, header, main, section, footer`. Alt text everywhere.
- RTL-safe layouts (logical properties where cheap: `margin-inline`, etc.).

## 7. Performance
- Single-file pages OK for demo; zero external JS libs; system fonts (no font downloads).
- Defer canvas/observer setup to after first paint. `requestAnimationFrame` for all JS animation; stop rAF loops when tab hidden (`visibilitychange`).

## 8. Component Inventory (reuse, don't reinvent)
- **Glass card** (hover-lift), **pill badge** (pulse dot), **gradient CTA**, **stat counter**, **typewriter line**, **heatmap zone** (opacity-pulse), **chat bubble** (fan=right/accent, AI=left/glass).

## Checklist before "done"
- [ ] 360px, 768px, 1280px layouts sane, no h-scroll
- [ ] reduced-motion works
- [ ] focus states visible
- [ ] all animation transform/opacity only
- [ ] CTAs ≤ 2, obvious primary
