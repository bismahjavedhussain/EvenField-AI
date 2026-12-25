# Interface redesign: QA log

Each round captures the interface with `npm run shots` (Playwright's Chromium, software WebGL) and critiques it against the acceptance checklist in the brief (section 12) and its list of things to avoid (section 11). The captures go to `outputs/ui/shots/latest/` (not committed), and `report.json` beside them records, for every shot, whether the 3D canvas is blank, whether the page scrolls, and any console error.

## Round 1: first build of the five tabs (quick set, 1440 × 900, English, light and dark, plus the four states)

**Capture problems**
- Every shot logged two console errors: MapLibre's worker failed to load. The screenshot server served `.mjs` as `application/octet-stream`, so the module worker was refused. The `.mjs` type was added; the deployed app was never affected (Next serves `.mjs` correctly).
- Accuracy never set the ready flag. The flag was set when the farm finished arriving, and Accuracy has no farm. The stage now reports arrival at once on a first visit to a tab without the farm.
- The "compare open" state clicked a control that no longer exists, because Compare always opens split. It now drags the divider instead, on another day.

**The 3D farm (checklist 6)**
- The farm was small and the satellite image's edges showed, worst in the compare split, where each pane showed the whole tilted image. There were three causes:
  1. **Stale fit.** The camera flight to a tab's view used the canvas size from before the stage moved, so the farm stayed fitted to the old frame. Flights now read the latest fit every frame.
  2. **Top-down fit.** The fit used `fitBounds`, which ignores the tilt, so the tilted farm came out smaller than the canvas allowed. A new fit projects the farm's real outline, with room for the columns, through the tilted camera, then refines zoom and centre. It holds for any canvas shape.
  3. **Wrong angle.** The farm's long axis ran almost straight away from the camera, so in a wide stage it was limited by height. The bearing is now computed from the farm's own long axis (looking across it, turned 22° into three-quarter view), and the light is set from the same bearing.
- **No edges, by construction.** The CSS mask could not hide the image edge in tall panes. The scene is now processed once in the browser: outside the farm it is desaturated and fades to transparent 380 m beyond the boundary, and always 120 m inside the image's own edge, so no camera angle can show an edge. MapLibre's image source does not load blob URLs, so the processed scene is passed as a data URL.
- **Soft pane edges.** Each pane's map (not the blocks) gets a soft fade towards the pane's sides, so the canvas rectangle never cuts the scene.
- **Legend against camera buttons.** In the narrow Season and Compare stages, the legend collided with the camera buttons. The buttons moved to the top corner; the legend drops its title in narrow stages and in Compare.

**Charts (checklist 8)**
- Top gridline labels were clipped ("80k", "150"). The top margins now leave room, and every linear chart draws exactly three gridlines (zero, middle, top).
- The frontier chart showed four decades of gridlines; it now shows three (0.01, 0.1, 1).
- The Overview end labels clipped at the right edge ("Flooding on demand 68,769 m…"). They are now two lines (name, then amount). The saving is shaded between the lines and labelled inside the gap.
- Two chart footers rendered inside the drawing and overlapped its top: the plan's key on This week (the stray "Tu…" next to U1) and the end values of the Season small charts. `ChartFrame` gained `sub` and `footer` slots.
- The monthly labels mixed "13k" with "9,679". They now all use full figures with the unit ("13,448 m³ saved", "12,837 m³ more").
- The plan timeline clipped its last day label ("Tue 1…"). Day names now sit in the middle of the part of each day the window shows, where there is room. The "now" line carries a "Now" label.
- Bars were full pills. They are now anchored to the baseline with 4 px corners at the data end only (skill and monthly charts).
- The Season small charts printed the EvenField total in the water colour. Text wears text colours, and a swatch carries the identity.

**Type and copy (checklist 4, section 11)**
- The hero's "Rabi 2025 - 26" showed wide gaps around the hyphen, as did "Root - zone" and "Sentinel - 1". Inter's tabular-figures feature also widens the hyphen. Prose now keeps proportional figures, and numbers (stats, chart labels, tooltip values, tables, tweening values) use tabular figures. The season name uses an en dash.
- The hero ran to six lines and repeated the stat row's figures. It is now one claim with two numbers, each naming its comparison ("used 20 % less water than flooding on demand and still secured 99.9 % of the expected wheat"). The stat row carries the amounts; its notes no longer repeat the hero.

**Layout (checklist 3)**
- This week's right column left a band of empty space, and the plan timeline was cramped. The timeline now spans the full width under the farm and the panel. "Farmer's message" moved into the panel's header, and the plan's key shows "Canal turn" only when the canal is in use.
- Accuracy's assumptions list scrolled inside its cell and hid half its rows. Each assumption is now named on its own row of the value-per-acre chart, with its value and tested range. That is one element instead of two (DECISIONS U03).
- The assumption line said "3 in the replay" for the canal turn, which the main replay does not have. It now reads "assumed 3, tested 1.5 to 12".

**Kept as they were:** Accuracy's calibration chart, the scenario panels, and dark mode overall.

## Round 2: the full set (64 captures: five tabs at three sizes, English and Urdu, light and dark, plus the four states)

The capture report is clean: no blank canvas, no console error, no page scroll at any size. The critique found what the report cannot see: overlaps inside the page, and right-to-left detail.

**Layout at 1366 × 768 (checklist 3)**
- This week's right column was taller than its row: the chance strip ran under the plan timeline, in English at 1366 × 768 and in Urdu at every size. The report caught neither, because the overflow stays inside the page. The right column now spans both rows: "Tonight" sits beside the farm, and the chance strip sits at the bottom beside the plan, both per unit and day.
- Urdu Overview at 1366 × 768 pushed "Next irrigation" into the stat row. Short screens (under 820 px tall) now take the large type roles one notch down: numeral 46, display 32 (Urdu 26), stat 26 (Urdu 22). The hierarchy and weights are the same.

**Urdu (checklist 5)**
- The Nastaliq sizes and line heights never applied. They sat in Tailwind's components layer, which the type utilities override, so Urdu display text ran at the Latin size and leading, and its lines collided. They now sit outside the cascade layers.
- Noto Nastaliq Urdu carries its own serif Latin letters and digits, so "2025–26", "20 %" and "99.9 %" set in a serif inside Urdu text. Its face is now limited to the Arabic script (`unicode-range`), so it can lead every font stack: Urdu always sets in Nastaliq, charts included, and Latin text and digits in SF Pro or Inter.
- Numbers flipped inside right-to-left text: "h 135", "m³ 13,652", "% 99.9", "kg 3,799".
  - Interpolated values with digits and no Arabic script are now wrapped in left-to-right isolates in `t()`.
  - Stats, tweening values, tooltip values, table cells and the few formatted numbers outside `t()` carry `dir="ltr"`.
- Urdu labels inside the left-to-right SVG charts reversed their mixed order ("9,679 m³ بچت"). They are now wrapped in a right-to-left isolate, so they keep their Urdu order and the chart still anchors them as one piece. Row labels in the Accuracy charts are right-aligned against their plots in Urdu.
- The farm legend's ramp did not mirror, which put "comfortable" beside the straw end in Urdu. It now follows the reading direction.
- The compare split mirrors in Urdu (EvenField left, flooding on demand right), with its corner labels (DECISIONS U05).
- In Urdu the wordmark sat about 5 px low, because the Urdu context changed the line metrics of its Latin text. The wordmark is marked `lang="en"`.
- The deployed model's label ("0.37 in use") mixed directions in one SVG text. The number and the words are now two texts.

**The 3D farm (checklist 6)**
- On a direct load of Season or Compare, the capture could fire before the satellite scene drew. The ready flag now waits until every pane's scene has loaded, as well as the arrival.

**Kept:** English layouts at 1440 × 900 and 1920 × 1080, dark mode, the Compare tab at every size, the state captures.

## Round 3: against the earlier interface, and one element fewer per tab

**Compared with `docs/ui/before/`.** The change is fundamental, in all four respects the brief names:

| | Before | After |
|---|---|---|
| Layout | One long page: a KPI band, then the map with a plan sidebar, then an analytics section below the fold; it scrolled at every size | Five tabs, each answering one question with one hero and at most five elements; none scrolls at 1440 × 900, 1920 × 1080 or 1366 × 768 |
| Type | Sofia Sans Condensed headings, 11–12 px labels above every heading, middle-dot meta strings | One family (SF Pro on Apple devices, Inter elsewhere) on a seven-role scale; sentence case; labels only where needed |
| Density | Six identical KPI cards with sparklines, an ⓘ on every title, legends boxed on the map, a warning banner | Figures set in type on one baseline; explanations on dotted terms; direct labels; what the plan achieves stated in a sentence |
| How value is shown | Headline tiles included −0.02 maunds/acre and −1.6 stress-days, read against usual practice without saying so | Every headline is positive and names its comparison; the non-wins stay in the full results table with their signs |

The 3D farm changed the most:
- **Before:** a small tilted chip with hard image edges, under a fixed camera, with a boxed legend.
- **After:** the farm fills its stage at a three-quarter angle chosen from its own shape, with its scene feathered into the page. It moves between tabs as one element, and on Compare it splits into two synchronised views.

**One element removed per tab**
- **Overview:** the range bar under value per acre. The sentence beneath states the same range ("ahead in all 12 assumption runs, from Rs 595 to Rs 5,626"), and the bar added no reading of its own.
- **This week:** the small "Now" label above the action, a section-11 tell. When the action is not today, its day joins the line itself ("U1 starts Wednesday 06:00"). "Farmer's message" sits beside the action's detail. The panel now fills its row: the plan's action and outcome at the top, the supply controls and their totals at the bottom. The chance strip sits beside the plan timeline, so both per-unit grids share a row.
- **Season:** the separate CO₂ chart. CO₂ on the diesel well is the fuel burned times its emission factor, so its curve was the cost curve at another scale (0.0085 kg per rupee for both plans). One chart, "Diesel cost and CO₂", draws the cost and carries both figures in its footer and tooltip. The monthly bars take the freed width.
- **Compare:** the three scenario boxes. The scenarios are now rows on the page separated by hairlines, like every other list.
- **Accuracy:** the icons on the data-freshness rows, which were decoration.

**Further fixes in this round**
- **Overview hero.** It now takes half the width (six columns), and short screens tighten the row gaps, so "Next irrigation" never meets the stat row.
- **Font fallback.** Next generates a metric-matched fallback face for each local font. Nastaliq's fallback carried no `unicode-range`, so, leading the stack, it set every Latin glyph in Arial. Nastaliq now has no generated fallback (`adjustFontFallback: false`).
- **Pane fade.** The fade never applied: deck.gl replaces the style of any child it recognises as a map. The fade now sits on a small wrapper that deck.gl still recognises as a map, and the real map fills it.
- **Ready flag.** The stage reported arrival on its first render, before the slot was measured, so a capture could fire before the scene drew. Only the one tab without a farm (Accuracy) now reports at once.
