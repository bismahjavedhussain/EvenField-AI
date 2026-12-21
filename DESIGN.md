# EvenField AI: interface design system

The rules for the command centre in `frontend/`. Read this before changing any screen. The check `npm run lint` (in `frontend/`) enforces the mechanical parts.

## Principle

The command centre is a working instrument for one farm. The interface chrome stays quiet: a warm charcoal ground, hairlines, one accent and a strict type scale. The one expressive element is the 3D farm, with its camera move, rising columns and lighting. Every structural device carries information: rules separate data, the night shading in the plan marks real night hours, and colour always means something. Nothing is decorative.

## Where the tokens live

| What | File | Notes |
|---|---|---|
| Interface tokens (colour, type, radius, shadow, motion) | `frontend/app/globals.css` (`@theme`) | The source of truth. Tailwind's default palette, type scale, radii and shadows are switched off. |
| Literal values for WebGL and the PNG chart export | `frontend/lib/colors.ts` (`TOKENS`, `VIZ`, `CSS`) | Mirrors the CSS. `npm run lint` fails if the two drift apart. |
| Component classes (`.panel`, `.overlay`, `.btn`, `.seg`, `.check`, `.skeleton`) | `frontend/app/globals.css` (`@layer components`) | Each has hover, pressed, focus-visible and disabled states. |
| Icons | `frontend/components/ui/Icon.tsx` | A 16 px grid with 1.5 px strokes. No emoji and no text glyphs as icons. |

## Colour

All text pairs below are measured on `surface-1`.

| Token | Hex | Role |
|---|---|---|
| `bg` | `#110f0e` | Page ground: warm charcoal, never pure black |
| `surface-1` | `#191715` | Cards, panels, map overlays, the timeline |
| `surface-2` | `#22201d` | Raised controls, hovered rows, skeletons, night shading |
| `surface-3` | `#2e2b28` | Selected segment, tooltips and popovers |
| `line` | `#302d2b` | Hairlines between and inside surfaces |
| `line-strong` | `#47433f` | Control borders, popover borders |
| `ink` | `#ece9e4` | Primary text, 14.8 : 1 |
| `ink-2` | `#b6b0a9` | Secondary text, labels, axis ticks, 8.3 : 1 |
| `ink-3` | `#89847d` | Tertiary text, units, disabled, 4.7 : 1 |
| `accent` | `#4c8edf` | The one accent: pumped water, EvenField's plan, selection, focus rings, the primary button |
| `good` / `warning` / `critical` | `#62c37a` / `#efb146` / `#e86156` | Status only, always with an icon and a label |

**Data colours.** These are used in charts and on the map, never in chrome, and each has one meaning everywhere.

| Token | Hex | Meaning |
|---|---|---|
| `viz-pumped` | `#4c8edf` | Tube-well water, EvenField's plan, the irrigation glow (the same colour as the accent) |
| `viz-free` | `#3bb693` | Water the farm does not pump: rain and the canal turn |
| `viz-soil` | `#cf8f43` | The soil side: depletion, ET₀, the farmer's observed practice (F) |
| `viz-baseline` | `#b5b0aa` | Usual practice (B2), the comparison baseline |
| `viz-muted` | `#6c6863` | Every other policy, as context |
| `viz-threshold` | `#d66a1c` | The stress line (RAW), the stress ramp's colour at depletion = RAW |

- **Validation.** The three identity colours (pumped, free, soil) pass the dataviz validator against `surface-1` for every pair: worst colour-blind ΔE 10.4, normal vision 18.5, contrast ≥ 3 : 1. Greys are context, not identities.
- **Stress ramp.** The ramp (`stressColor` in `colors.ts`) is one warm hue family that grows lighter and more saturated with stress, and is validated for colour-blind readers. Don't change it without re-running the validator.
- **Units.** Irrigation units are identified by their labels (U1 to U4), never by hue, so that colour on the map always means stress (warm) or water (accent).
- **Text colour.** Text never takes a series colour. A mark beside the text carries the identity.
- **Single series.** A chart with one series uses one colour.
- **Bans.** No gradients, glows, blobs or glass.

## Typography

| Role | Face | Use |
|---|---|---|
| Display | Sofia Sans Condensed (variable, OFL) | Wordmark, card and section titles, KPI figures, the map readout, Gantt and day numbers |
| Body | Sofia Sans (variable, OFL) | Everything else |
| Urdu | Noto Nastaliq Urdu | Every Urdu string (class `urdu`: right to left, line height 2) |
| Fallback | Noto Sans | Only for glyphs Sofia lacks; the browser fetches it only if needed |

| Token | Size / line height | Use |
|---|---|---|
| `text-micro` | 11 / 16 px | Chart ticks and day-cell captions. The floor: no text is smaller. |
| `text-caption` | 12 / 16 px | Labels, legends, table cells, secondary lines |
| `text-body` | 14 / 20 px | Default body text |
| `text-title` | 16 / 20 px | Card and chart titles (display face) |
| `text-heading` | 20 / 24 px | Section titles, the wordmark, stat values (display face) |
| `text-metric` | 28 / 32 px | KPI figures and the desktop map readout (display face) |
| `text-hero` | 36 / 40 px | Reserved |

- **Weights.** Body 430 (`font-regular`, slightly heavier than 400 for light text on dark), labels 520 (`font-medium`), titles and figures 620 (`font-semibold`).
- **Tracking.** Display text uses `tracking-display` (−0.012 em). Never letter-space body text.
- **Figures.** The `body` element sets `font-variant-numeric: tabular-nums lining-nums`, so every metric, timestamp and table column lines up. Negative values use a true minus sign (`fmt` in `lib/format.ts`).
- **Measure.** Prose (notes, help, errors) stays within `max-w-prose` (about 65 characters).
- **No arbitrary sizes.** `text-[11px]` and the like are not allowed. Inside SVG, chart text is 11 px (`FS` in the chart kit).

## Spacing, layout, radius, elevation

- **Spacing.** 4, 8, 16, 24, 32 and 48 px only (Tailwind `1 2 4 6 8 12`, plus `px` for hairlines). Cards pad 16 px. Gaps between cards are 16 px. The page gutter is 16 px on phones and 24 px from 768 px up.
- **Layout.**
  - Header, then the KPI band (one ruled surface: 2, 3 or 6 columns).
  - Then the map stage and the right rail (420 px from 1280 px up). The stage is the map with the timeline docked under it, never overlaid.
  - Then the analytics, then the footer.
  - It works at 390, 768, 1366 × 768, 1680 × 1050 and 1920 × 1080, with no horizontal scroll at any width.
- **Map overlays.** Solid `overlay` surfaces, never translucent or blurred.
  - From 768 px up: the readout top-left, the controls top-right, the legend bottom-left, the credits bottom-right.
  - On phones: the readout sits compact at the bottom and the legend opens from a button.
  - In Urdu: the sides mirror.
- **Radius.** `rounded-control` 6 px (buttons, segments, chips, tooltips, inputs), `rounded-panel` 10 px (cards, panels, the stage), `rounded-mark` 2 px (data marks and swatches), `rounded-dot` (status dots only). 16 px controls such as the checkbox use 4 px (control minus 2). No pills.
- **Borders and elevation.** 1 px hairlines and tonal steps between surfaces do the separating. There is one shadow, `shadow-pop`, for popovers and tooltips over the map. Never nest a card inside a card: inside a card, use hairline-ruled stat rows (`Stats` in `Cards.tsx`) and tables.

## Components

- **`Card`.** A panel with a display title, an optional one-line description and header actions.
- **`Segmented`.** Every either/or switch (`aria-pressed`): language, plan, energy source, week/season, unit.
- **`.btn`** is 28 px tall, with `.btn-primary` (accent; Play and Try again), `.btn-quiet` (Table, Download PNG, disclosure) and `.btn-icon`. A button's label says what happens.
- **`ChartFrame`.** Title, ⓘ note, Table/Chart toggle, optional Download PNG, legend. Every chart has a data table.
- **`InfoTip`.** Opens on hover or focus and closes with Escape. It opens towards the side of the screen with more room.
- **Skeletons** keep the final layout's shape: `DashboardSkeleton` for the first load, `Bar` elsewhere.

## Motion

- **Interface.** 150–200 ms with `ease-out` (`cubic-bezier(0.2, 0.8, 0.2, 1)`): colour and border changes, tooltip fade-in, chevrons. No springs, no bounce, no looping decoration.
- **The 3D farm** is the one orchestrated moment:
  - **On first load:** the camera flies in over 2.6 s (ease in and out) while the columns rise in a 2 s sweep from north to south. The unit labels fade in last.
  - **Day changes:** blocks ease over 450 ms, or 240 ms during season playback and 700 ms during week playback. Hover dimming has its own 140 ms path.
  - **Camera presets and compare mode:** an eased 1.1 s move to a view fitted to the map's current size.
  - **Lighting:** a low warm sun and a cool sky fill give the columns lit tops and shaded sides.
  - **Implementation:** the camera is animated frame by frame in `FieldMap.tsx`, not with deck.gl's controlled-view transitions, which restart on every React re-render. A real gesture (drag, pan, rotate, zoom) cancels any move in flight.
- **Reduced motion.** With `prefers-reduced-motion: reduce`, everything above is skipped: the scene appears in its final state, and CSS transitions, animations and smooth scrolling are off.

## States

- **Loading.** Skeletons, never a bare "loading…" line.
- **Empty.** Say what is missing and why, in the interface's voice ("The season replay didn't load, so only this week is available").
- **Error.** Say what failed, show the technical message, and offer *Try again*. The demo-mode help sits below.
- **Disabled.** Controls that need missing data are disabled and give the reason in their title (for example Season before the replay loads). Disabled buttons show at 45 % opacity with a not-allowed cursor.
- **Focus.** Every interactive element shows a 2 px accent outline on `:focus-visible`, inset inside segmented groups.

## Copy

- **Voice.** Sentence case and plain verbs, naming what people control and recognise: killa, unit, tube well, canal turn, stress line. No marketing words ("intelligence", "command", "powerful").
- **Consistency.** An action keeps its name: *Compare* stays *Compare*, with its pressed state showing it's on.
- **Errors** don't apologise and are never vague.
- **Urdu.** Every new English string gets an Urdu counterpart in `lib/i18n.ts`. Digits stay Latin, and time axes run left to right in both languages.

## Checks before a change ships

```bash
cd frontend
npm run lint        # design-system rules and token parity
npm run typecheck
npm run build
```

Then look at the result. Headless Edge with software WebGL works, as in `frontend/README.md`. Capture at 1680 × 1050, 1366 × 768 and 390 × 844, in English and Urdu.
