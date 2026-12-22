# EvenField AI: interface design system

The rules for the command centre in `frontend/`. Read them before changing any screen. `npm run lint` (in `frontend/`) enforces the mechanical parts. The reasoning, the wireframes and the review against generic defaults are in [docs/ui/DESIGN_PLAN.md](docs/ui/DESIGN_PLAN.md); decisions taken since are in [docs/ui/DECISIONS.md](docs/ui/DECISIONS.md).

## Principle

The farm is the one bold object: blocks rising out of the farm's own satellite image, the only deep, saturated surface on the page. Everything around it is set in type, not boxed. Each tab answers one question, in the order a farmer or an adviser would ask it:
- **Overview:** what did EvenField do for this farm?
- **This week:** what should the farmer do, and when?
- **Season:** how did the whole season go?
- **Compare:** why is this the better plan?
- **Accuracy:** can these numbers be trusted?

Colour means one of two things: water the farm keeps, or wheat at risk of drying. Nothing is coloured for decoration. Motion only shows the farm or its numbers changing.

## Where the tokens live

| What | File | Notes |
|---|---|---|
| Colour, type, radius, shadow and motion tokens | `frontend/app/globals.css` (`:root` and `@theme inline`) | The source of truth. Tailwind's default palette, type scale, radii and shadows are switched off. |
| Literal colours for WebGL and the chart PNG export | `frontend/lib/colors.ts` (`THEMES`, `RAMP`) | Mirrors the CSS; `npm run lint` fails if they drift. |
| Durations and easings for JavaScript | `frontend/lib/motion.ts` (`DUR`, `EASE_*`, `T`) | Mirrors the `--dur-*` and `--ease-*` variables; checked by the same lint. |
| Every visible string, English and Urdu | `frontend/lib/i18n.ts` | Comparisons use the names fixed in DECISIONS R10. |

## Colour

Light is the default. Dark follows the system setting until the viewer picks a theme with the switch in the top bar; the choice is remembered in that browser (`data-theme` on `<html>`, `lib/theme.ts`). Dark has its own values, each chosen for contrast on its own surfaces rather than inverted. They appear twice in `globals.css`, for the system setting and for the switch, and `npm run lint` checks both against `lib/colors.ts`.

| Token | Light | Dark | Role |
|---|---|---|---|
| `page` | `#f5f4f1` | `#141411` | The page: a soft warm grey, never pure white or black |
| `surface` | `#ffffff` | `#1f1e1b` | Floating and grouping surfaces only: the tab bar, "Tonight", popovers, sheets, scenario panels |
| `fill` | `#ededea` | `#2a2926` | Control tracks and inner groups |
| `hairline` | `#e0e0dd` | `#373734` | Gridlines and dividers |
| `ink` | `#1a1916` | `#f1f0ed` | Text and numbers |
| `muted` | `#666560` | `#a7a6a2` | Labels and comparison lines (at least 4.5 : 1 on page and surface) |
| `water` | `#146ec3` | `#50a0ee` | EvenField: its lines, bars and tube-well water |
| `neutral` | `#a4a39e` | `#76746f` | Every comparison: usual practice and the other plans |
| `gold` | `#aa7e1a` | `#d7ae52` | The stress line, and the chance-of-stress strip; a graphic, never text |
| `canal` | `#2f9380` | `#5cb4a1` | The canal turn |
| `irrigating` | `#2193e0` | `#46a6ef` | Blocks being watered |

**The stress ramp** colours the blocks by soil water used relative to the stress line. Its lightness rises steadily (OKLCH L 0.43 to 0.88), so it reads without colour vision, and a drying field looks paler, the way drying wheat looks from orbit.

| Used ÷ stress line | 0 | 0.5 | 0.8 | 1.0 | 1.25 | 1.6 + |
|---|---|---|---|---|---|---|
| Colour | `#345b35` | `#58773e` | `#8b8f3e` | `#c1a23a` | `#ddb966` | `#ebd69f` |

**Text rules.** Text wears `ink` or `muted`, never a series colour. A swatch beside the text carries identity. No grey-on-grey below 4.5 : 1.

## Type

- **Latin:** one family. The stack is `-apple-system, BlinkMacSystemFont, Inter, sans-serif`, so Apple devices render SF Pro and every other platform gets Inter. Inter is self-hosted, with its optical-size axis and `font-optical-sizing: auto`.
- **Urdu:** Noto Nastaliq Urdu, with its own line heights. It loads only when Urdu text appears.

| Role | Size / line | Weight | Use |
|---|---|---|---|
| `text-numeral` | 56 / 56 | 700 | The season's key figures on Overview, value per acre |
| `text-display` | 40 / 46 | 600 | The Overview sentence, the next action in "Tonight" |
| `text-stat` | 30 / 34 | 600 | Supporting numbers (the two ways EvenField wins) |
| `text-title` | 19 / 24 | 600 | An element's name, only where it needs one |
| `text-body` | 15 / 22 | 400 | Sentences |
| `text-label` | 13 / 18 | 400 or 600 | Labels, comparison lines, controls |
| `text-caption` | 12 / 16 | 400 | Ticks and direct labels: the smallest size anywhere |

In Urdu, display is 32 / 64, stat 26 / 52, title 18 / 36, body 15 / 32, label 13 / 28 and caption 12 / 24. Apply `.urdu` to Urdu text. These Urdu rules sit outside the cascade layers so that they win over the type utilities.

On short screens (under 820 px tall, such as 1366 × 768) the large roles step down one notch, so every tab still fits: numeral 46 / 48, display 32 / 38 (Urdu 26 / 52), stat 26 / 30 (Urdu 22 / 44).

**Urdu fonts and direction**
- The Nastaliq face is limited to the Arabic script (`unicode-range`), so it leads every font stack. Urdu always sets in Nastaliq, chart labels included, and Latin text and digits in SF Pro or Inter.
- A number with its unit stays one left-to-right piece inside Urdu:
  - `t()` isolates interpolated values that have digits and no Arabic script;
  - elsewhere, numbers carry `dir="ltr"`.
- Urdu text inside an SVG chart (which runs left to right) goes through `rtl()`, so mixed labels keep their Urdu order.
- The layout mirrors in Urdu, including the compare split. Chart time axes stay left to right.

- **Figures:** numbers shown as data use tabular figures (`tabular-nums`): stats, chart labels, tooltip values, table cells, values that tween, slider dates. Prose keeps proportional figures, because Inter's tabular feature also widens the hyphen.
- **Case and units:** sentence case everywhere. Units sit a size smaller than their number, in `muted`.

## Layout

- **Grid:** 56 px side margins, 12 columns, 24 px gutters, an 8 px rhythm (4 px for small insets).
- **Height:** a 64 px top bar; every tab composes into the rest without scrolling at 1440 × 900 and 1366 × 768.
- **Hierarchy:** one hero per tab, at most five elements, about 60 words of body copy. Size and space carry the hierarchy; surfaces appear only where grouping helps.
- **Radii:** they follow nesting, and the tokens are the only radii: `rounded-sheet` 20, `-panel` 16, `-group` 12, `-control` 10, `-chip` 8, `-pill`.
- **Elevation:** two shadows, both for floating things: `shadow-float` (popovers, tooltips, the selected segment, map controls) and `shadow-sheet`.

## Components

All in `frontend/components/`:
- **Shell:** `TopBar` (wordmark, farm popover, tab bar, freshness popover, language, theme switch) and `App` (tabs, playback, arrow keys, the farm's shared stage).
- **Primitives:** `ui/Segmented` (the tab bar and every segmented control; arrow keys move between options), `ui/Bits` (`Stat`, `Tween`, `Toggle`), `ui/Overlay` (`Popover`, `Sheet`, `Term`).
- **Explanations:** a term with an explanation behind it has a dotted underline (`Term`) and opens a popover. There is never an ⓘ icon.

## Charts

All charts use the kit in `components/charts/kit.tsx` (d3-scale and d3-shape on SVG):
- **Comparison:** EvenField in `water`, comparisons in `neutral`, at most two emphasised series.
- **Gridlines:** two or three light gridlines (`ticks3`), labelled just above the line.
- **Labels:** direct labels at line ends (`Label`, `spread`), never a legend where a label would do. A key appears only for bars, as a chart footer.
- **Hover:** a crosshair and a compact tooltip (`Hover`, `Tip`) on lines; a per-mark tooltip on bars and dots.
- **Motion:** paths morph and numbers tween when the data changes (`MorphPath`, `Tween`), instantly with reduced motion.
- **Bars:** anchored to the baseline, with 4 px corners at the data end only (`barUp`, `barRight`).
- **Menu:** one overflow menu per chart (`ChartMenu`) holds the data table (in a sheet) and the PNG export.
- **Direction:** time axes run left to right in both languages.

## The 3D farm

`components/farm/FarmStage.tsx` and `FarmScene.tsx`:
- **One instance.** One deck.gl instance lives in the shell. Each tab reserves a `FarmSlot`, and the stage animates its frame to the active slot. On Compare the same instance draws two synchronised views.
- **Blocks.** One extruded block per 40 m patch, inset to show the ground between blocks. Height and colour show soil water used relative to the stress line; blocks being watered turn `irrigating`.
- **Camera.** It looks across the farm's long axis at a 50° pitch, turned 22° into three-quarter view, and is fitted by projecting the farm's outline through the tilted camera (DECISIONS U04). The light is set from the same bearing.
- **Scene.** The farm's Sentinel-2 scene is desaturated outside the farm and fades out inside the image's edge, so no edge is ever visible. Each pane's map also fades towards the pane's sides.
- **Motion:**
  - the farm rises once, from the centre, in under a second;
  - a change of day eases over 350 ms;
  - irrigation passes as a water-blue wave from the side water enters, then the heights settle;
  - presets and unit focus ease over 900 ms;
  - nothing rotates on its own.

## Motion

| Where | What moves | Token |
|---|---|---|
| Changing tab | The content crossfades with an 8 px shift; the farm moves to its slot | `--dur-tab` 250 ms, `--dur-frame` 450 ms |
| Sheets, popovers, tooltips | Scale from their origin with a fade | `--dur-pop` 180 ms |
| A toggle that changes data | Lines morph, numbers tween | `--dur-data` 500 ms |
| A day passing | Blocks ease; chart cursors follow | `--dur-day` 350 ms |
| Camera presets, unit focus | An eased move | `--dur-camera` 900 ms |

The easings are `--ease-out` `cubic-bezier(0.22, 1, 0.36, 1)` and `--ease-in-out` `cubic-bezier(0.65, 0, 0.35, 1)`. Nothing loops or plays by itself. With reduced motion every change is instant or a plain fade.

## States

- **Focus:** every control shows a 2 px `water` focus ring on keyboard focus.
- **Hover:** a quiet colour change (140 ms), with no movement.
- **Pressed:** shown by the segment or toggle state, never by colour alone.
- **Loading:** a static skeleton with the shell's shape, with no shimmer.
- **Error:** the error view says what failed and offers "Try again".
- **Missing data:** a missing season file hides the elements that need it. The rest of the tab still works.

## Copy

- **Headlines:** each is positive and names its comparison. No headline number is negative or needs an explanation to read as good.
- **Comparisons:** "flooding on demand" (flooding whenever any part needs water), "this farm's actual season" and "the v1 rule". Plan codes (B2, B5) appear only in the full results table.
- **Terms:** use "stress line" and "evaporation" on primary surfaces; RAW and ET₀ appear only inside an explanation.
- **When the plan can't do everything:** say what it achieves ("Three of four units watered before they stress. U4 starts Friday 09:00, after U1 and U2."), with no warning banner.
- **Never:** arrows on buttons, middle-dot strings, spaced em dashes in labels, all-caps, or numbered markers on things that are not sequences.

## Checks before a change ships

In `frontend/`:
1. `npm run lint`: design rules, and token parity between the CSS and the JavaScript mirrors.
2. `npm run typecheck`.
3. `npm run build`.
4. `npm run shots`: every tab at 1440 × 900, 1920 × 1080 and 1366 × 768, in English and Urdu, light and dark, plus seven interaction states (the theme switch among them) and, with `--farms`, demonstration farms on every tab. Look at the captures: the script also fails on a blank 3D canvas or a console error.

Then, from the repository root, `python scripts/run_gate.py --frontend`. It runs the snapshot consistency test, which checks every displayed number against the results registry.
