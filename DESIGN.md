# EvenField AI: interface design system

The rules for the command centre in `frontend/`. Read them before changing any screen. `npm run lint` (in `frontend/`) enforces the mechanical parts. The reasoning, the wireframes and the review against generic defaults are in [docs/ui/DESIGN_PLAN.md](docs/ui/DESIGN_PLAN.md); decisions taken since are in [docs/ui/DECISIONS.md](docs/ui/DECISIONS.md).

## Principle

The farm is the one bold object: blocks rising out of the farm's own satellite image, the only deep, saturated surface on the page. Everything around it is set in type, not boxed. Each tab answers one question, in the order a farmer or an adviser would ask it:
- **Overview:** what did EvenField do for this farm?
- **This week:** what should the farmer do, and when?
- **Season:** how did the whole season go?
- **Compare:** why is this the better plan?
- **Accuracy:** can these numbers be trusted?

Colour means one of two things: water the farm keeps, or the crop at risk of drying. Nothing is coloured for decoration. Motion only shows the farm or its numbers changing.

## Where the tokens live

| What | File | Notes |
|---|---|---|
| Colour, type, radius, shadow and motion tokens | `frontend/app/globals.css` (`:root` and `@theme inline`) | The source of truth. Tailwind's default palette, type scale, radii and shadows are switched off. |
| Literal colours for WebGL and the chart PNG export | `frontend/lib/colors.ts` (`THEMES`, `RAMP`) | Mirrors the CSS; `npm run lint` fails if they drift. |
| Durations and easings for JavaScript | `frontend/lib/motion.ts` (`DUR`, `EASE_*`, `T`) | Mirrors the `--dur-*` and `--ease-*` variables; checked by the same lint. |
| Every visible string, English and Urdu | `frontend/lib/i18n.ts` | Comparisons use the names fixed in DECISIONS R10. |

## Colour

Light is the default. Dark follows the system setting until the viewer picks a theme with the switch in the top bar; the choice is remembered in that browser (`data-theme` on `<html>`, `lib/theme.ts`). Dark has its own values, each chosen for contrast on its own surfaces rather than inverted. They appear twice in `globals.css`, for the system setting and for the switch, and `npm run lint` checks both against `lib/colors.ts`.

The palette (the owner's tokens, 2026-12-23) is earthy and agricultural with clear water: a soft green-white page, green-black ink, cobalt water, cool slate for comparisons, and crop green through marigold to terracotta for soil drying out. Status uses soft badges. The owner gave light values; the dark ones are derived for contrast on dark surfaces. The brief's names (`--bg-page`, `--bg-card`, `--border-subtle`, `--text-primary`, `--text-muted`) are aliases of `page`, `surface`, `hairline`, `ink` and `muted`.

| Token | Light | Dark | Role |
|---|---|---|---|
| `page` | `#f6f7f2` | `#111611` | The page: a soft green-white, never pure white or black |
| `surface` | `#ffffff` | `#1a201b` | Floating and grouping surfaces only: "Tonight", popovers, sheets |
| `fill` | `#edf0ea` | `#242b25` | Control tracks and inner groups (derived between page and hairline) |
| `hairline` | `#e2e8e2` | `#313a33` | Gridlines and dividers |
| `ink` | `#14231c` | `#edf2ee` | Text and numbers |
| `muted` | `#526058` | `#9aa8a0` | Labels (6.1 : 1 on the page) |
| `water` | `#0284c7` | `#38bdf8` | EvenField: its lines, bars and tube-well water; large figures |
| `water-soft` | `#e0f2fe` | `#0c3a52` | Soft water: the selected tab, the water saved between two curves, the running badge |
| `water-text` | `#0369a1` | `#7dd3fc` | Water-coloured text at small sizes (cobalt is 4.1 : 1 on white, below the 4.5 : 1 small text needs) |
| `neutral` (= `slate-muted`) | `#94a3b8` | `#64748b` | Every comparison: usual practice and the other plans |
| `gold` | `#b45309` | `#fbbf24` | Threshold lines: the stress line, the 90 % target. A deeper amber than marigold, which is only 2 : 1 on the page |
| `stress-mild` | `#f59e0b` | `#fbbf24` | Marigold: the stress line reached; the chance-of-stress cells |
| `stress-severe` | `#ea580c` | `#fb923c` | Terracotta: well past the stress line |
| `crop-healthy` | `#16a34a` | `#22c55e` | Healthy crop; the data-freshness dot |
| `badge-ok-bg` / `-text` | `#dcfce7` / `#166534` | `#143a24` / `#86efac` | A farm whose weeks are planned |
| `badge-warn-bg` / `-text` | `#ffedd5` / `#c2410c` | `#432612` / `#fdba74` | A farm not run yet; a farm that does not look like its crop (4.5 : 1, the minimum for small text) |
| `night-idle` | `#cbd5e1` | `#334155` | Night hours in the week plan (at half opacity) |
| `energy-diesel` | `#475569` | `#94a3b8` | Diesel, in the energy switch |
| `energy-grid` | `#0d9488` | `#2dd4bf` | Grid |
| `energy-solar` | `#d97706` | `#f59e0b` | Solar |
| `canal` | `#2f9380` | `#5cb4a1` | The canal turn |
| `irrigating` | `#0ea5e9` | `#38bdf8` | Blocks being watered (derived from the water family) |

**The stress ramp** colours the blocks by soil water used relative to the stress line: deep crop green through lime to marigold at the stress line, then orange to terracotta. Comfortable soil is dark and stressed soil bright, so the two read apart without colour vision; the blocks' height carries the same reading.

| Used ÷ stress line | 0 | 0.5 | 0.8 | 1.0 | 1.25 | 1.6 + |
|---|---|---|---|---|---|---|
| Colour | `#166534` | `#16a34a` | `#65a30d` | `#f59e0b` | `#f97316` | `#ea580c` |

**Text rules.** Text wears `ink`, `muted` or, at small sizes in water, `water-text`; status text sits on its own badge colour. A swatch beside the text carries identity. No text below 4.5 : 1.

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
- **Height:** a 64 px top bar; each tab fills the window under it. Its rows share the height in set proportions, and each row is at least as tall as its content: the farm and the charts have minimum heights, and text is never squeezed. Every tab composes without scrolling at 1920 × 1080 and 1440 × 900, and Compare fits a 1080p laptop's browser window (1920 × 870). In a shorter window (1366 × 768, a laptop at 125 % scaling) a tab that needs more room scrolls under the top bar rather than drawing one element over another.
- **Scrolling:** a tab that runs on past the window's bottom edge fades into the page there, and at its top edge once scrolled, so the cut reads as a page that continues: the next section's heading and first lines show above the fold, and no label says "scroll". The fades show only while there is more beyond the edge. When the tab scrolls, the wheel over the 3D farm scrolls the tab; ctrl and the wheel, or a pinch, zoom the farm; on touch, a vertical swipe scrolls and a sideways drag pans. A new tab starts at its top.
- **Smaller screens:** each change applies only below its width, so 1366 px and wider is untouched.
  - **Under 1024 px** (a tablet upright, a phone): each tab becomes one column that scrolls under the top bar, in the desktop's reading order, with the farm and the charts at fixed heights (`max-lg:` classes). The top bar takes two rows: the tabs go below and share the width, scrolling sideways only when they do not fit. Side margins are 32 px.
  - **Under 768 px** (a phone): side margins are 16 px. The large type roles step down (numeral 30, display 28, stat 24), so the four figures sit two to a row. The top bar shows the date without "Week from" and the wordmark's glyph without its name, and leaves the freshness label to the Accuracy tab. A chart narrower than 480 px puts its row labels above the bars and keeps only the end labels' width at the right (`max-md:` classes).
  - **1024–1365 px** (a tablet sideways, a small laptop): the top bar stays one row but gives up the wordmark's name, the long date and the freshness label, and its tabs are no longer centred. The numeral steps down to 40 px.
- **Hierarchy:** one hero per tab, at most five elements, about 60 words of body copy. Size and space carry the hierarchy; surfaces appear only where grouping helps.
- **Radii:** they follow nesting, and the tokens are the only radii: `rounded-sheet` 20, `-panel` 16, `-group` 12, `-control` 10, `-chip` 8, `-pill`.
- **Elevation:** two shadows, both for floating things: `shadow-float` (popovers, tooltips, the selected segment, map controls) and `shadow-sheet`.

## Components

All in `frontend/components/`:
- **Shell:** `TopBar` (wordmark, the farm's name that opens the farm panel, tab bar with the chosen tab in soft water, freshness popover, language, theme switch) and `App` (tabs, playback, arrow keys, the farm's shared stage).
- **Farms:** `FarmPanel` (a sheet: every farm filtered by crop and by area, province then district, grouped by district, each with its crop and a status badge; farms added in live mode can be removed after a confirming second click) and `AddFarm` (draw the farm's boundary corner by corner on a data site, or place a square).
- **Primitives:** `ui/Segmented` (the tab bar and every segmented control; arrow keys move between options; `accent` for the tab bar, an optional colour dot per option for the energy switch), `ui/Bits` (`Stat`, `Tween`, `Toggle`), `ui/Overlay` (`Popover`, `Sheet`, `Term`).
- **Explanations:** a term with an explanation behind it has a dotted underline (`Term`) and opens a popover. A fact about the farm or its figures (a replay, a simulated farm) is a pill (`PillTerm`, in `FarmFacts`) that opens its reason. There is never an ⓘ icon.
- **About and report:** `About` (what the page shows, the comparison, the data and licences, the model, the assumptions, the limits, the export date) and `Report` (one page of the farm that prints or saves as a PDF in its own window, light theme), both sheets (`components/AboutReport.tsx`).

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
- **Comparisons:** "flooding on demand" (flooding whenever any part needs water), "this farm's actual season" and "the v1 rule". Headline figures on every farm, the pilot too, compare against flooding on demand; the pilot's actual season appears as one labelled line in Compare. Plan codes (B2, B5) appear only in the full results table.
- **Replays and dates:** every farm is a replay of a past season, and the page says so before it shows a result (the pills on Overview, "in this replay", the window's caption on This week). A date that stands alone carries its year ("10 Mar 2026"); chips, axes and sliders keep the short form under a caption that has the year. A farm's kind is named: "Simulated farm", "Pilot farm", "Surveyed field" (a field the provincial Crop Reporting Service visited, with what it recorded and when), "Rain-fed: no well or canal", "Outside the tested districts", and on rice what is particular to it ("Paddy: safe wetting and drying").
- **Terms:** use "stress line" and "evaporation" on primary surfaces; RAW and ET₀ appear only inside an explanation.
- **The crop:** name the farm's crop, never "wheat" by default. Strings take `{crop}` for the plant and `{harvest}` for what is weighed in maunds (seed cotton, پھٹی, for cotton), from `lib/crop.ts`; the season's name comes from the document.
- **When the plan can't do everything:** say what it achieves, in a sentence with a verb ("One of the four units gets water before it is stressed. The well waters one unit at a time: U2 starts Wednesday 11 Mar, 18:00, after U1."), with no warning banner.
- **Never:** arrows on buttons, middle-dot strings, spaced em dashes in labels, all-caps, or numbered markers on things that are not sequences.

## Checks before a change ships

In `frontend/`:
1. `npm run lint`: design rules, and token parity between the CSS and the JavaScript mirrors.
2. `npm run typecheck`.
3. `npm run build`.
4. `npm run shots`: every tab at 1440 × 900, 1920 × 1080 and 1366 × 768, in English and Urdu, light and dark; in three laptop browser windows (1920 × 870, 1536 × 730, 1366 × 650), at the first screen and scrolled to the end; plus eight interaction states (the farm panel and the theme switch among them) and, with `--farms`, demonstration farms on every tab. Look at the captures: the script also fails on a blank 3D canvas or a console error, and its log says which tabs scroll, and by how much.

Then, from the repository root, `python scripts/run_gate.py --frontend`. It runs the snapshot consistency test, which checks every displayed number against the results registry.
