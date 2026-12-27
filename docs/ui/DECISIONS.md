# Interface redesign: decisions

Each entry records a choice made during the redesign, why, and what it affects. Numbers on screen always come from the snapshot or the results registry.

## Process

**R01. Preservation.** The uncommitted restyle was committed to `archive/ui-before-redesign` (a52c191) and tagged `ui-before-redesign`. `ui-redesign` starts from that tag. The branch the run started from, `v2`, receives no commits; the draft pull request targets it.

**R02. The prompt file stays local.** `docs/ui/REDESIGN_PROMPT.md` holds the brief verbatim and is listed in `.git/info/exclude`, like `docs/v2/BUILD_PROMPT.md` in the v2 run, because it names local session files that the repository's conventions keep out of committed files. `PROGRESS.md`, `DECISIONS.md` and every other document in `docs/ui/` are committed.

**R04. Dependencies.** Each pinned exactly, at the newest release at least two weeks old on 21 Dec 2026, and checked against React 19.3 and Next 16.4 before use (peer ranges, and an import test of every export the interface uses):
- `motion` 15.0.1 (peer `react ^18 || ^19`): React transitions, presence and number tweens;
- `lucide-react` 1.88.0 (peer `react` up to 19): the one icon set;
- `@playwright/test` 1.65.2, dev only, with its Chromium download (build 1255): screenshots.

**R05. Screenshots.** `npm run shots` (`frontend/scripts/shots.mjs`) uses Playwright's library API rather than test specs: it serves `frontend/out` itself, launches Chromium with SwiftShader WebGL (`--use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist`), and decodes each screenshot to check that every visible canvas has real variety (at least 5 % of pixels away from the dominant colour). It also records console errors and page overflow. Output goes to `outputs/ui/shots/` (ignored by git); the before set and the final set are committed under `docs/ui/`.

**R06. The before set.** `docs/ui/before/` holds six 1440 × 900 captures of the previous interface (default, compare, season, analytics, Urdu, and a 390 px phone view). Its canvases are non-blank (variety 0.73–0.97). Each page logs MapLibre's "Worker failed to load", which the redesign fixes (R07).

**R07. MapLibre's worker.** MapLibre 6 resolves its module worker as `new URL("./maplibre-gl-worker.mjs", import.meta.url)`, which after bundling points into `_next/static/chunks/`, where no such file exists. The worker file is self-contained, so the build copies it to `public/maplibre/` (a `prebuild` step) and the map calls `setWorkerUrl` before it starts.

## Results and headlines (step 2)

**R08. Derived figures.** `scripts/export_snapshot_v2.py` derives the interface's extra figures from existing results before it builds the snapshot. It records them in the registry under `derived.*` (run id `derived-ui`, unchanged values skipped), and the snapshot carries them, nested by key path, in `snapshot.derived`.
- **Yield secured** (`derived.yield_secured.<policy>`) is one minus wheat at risk over the expected yield (38.4 maunds/acre).
- **Margins** (`derived.vs.<B2|F|B3>.<metric>`) are the comparison minus EvenField, or EvenField minus the comparison for shares, so that positive always means EvenField does better.
- **Value range** (`derived.value_per_acre.range.*`) is the minimum and maximum over the twelve assumption runs.
- **Water per month** (`derived.season.monthly.*`) sums the replay's daily water by calendar month.
- **This week's units watered before they stress** (`derived.week.units_on_time.<variant>.<B5|B2>`) counts the units whose chance of being watered before they cross the stress line is at least 50 %, i.e. more likely than not.

`tests/test_ui_derived.py` checks each figure against the results it comes from, and fails if any headline claim below stops holding.

**R09. The headline set** (from `RESULTS_REVIEW.md`). Only these appear on headline surfaces, each with its comparison:
- H01 water saved (13,652 m³, 20 %), H02 diesel saved (Rs 88,360, 281 L) and H03 CO₂ avoided (754 kg), each against flooding whenever any part needs water;
- H04 yield secured, 99.9 % of the expected wheat, a level whose comparison is this farm's actual season at 89.1 %;
- H05 wheat protected, 4.17 maunds/acre against this farm's actual season;
- H06 value per acre, Rs 1,926 against flooding on demand, ahead in all twelve assumption runs (Rs 595 to Rs 5,626);
- H07 the step from the v1 rule to EvenField (less water and less wheat at risk);
- H08 the scenarios (value and water saved positive in all three);
- H09 this week's plan, stated as what it achieves (three of four units watered before they stress; U4 starts Friday 09:00).

The figures in brackets are those of the redesign. After the farms work (docs/farms/DECISIONS.md, M02 and M16) the pilot farm's results were re-run, and the dashboard shows the current values from the registry. Two statements changed: H06's assumption runs are now ten, each compared with the main run; and H07 is now a trade, not a step on both axes: since the planner waters before the irrigation cut-off, EvenField uses more water than the v1 rule, for much less wheat at risk. The frontier arrow still runs from the v1 rule to EvenField, and `tests/test_ui_derived.py` checks only that EvenField has less wheat at risk.

Stress-days, wheat at risk against usual practice, and anything against the deterministic plan or the oracle stay off the headlines. They appear with their signs in the full results table on the Accuracy tab.

**R10. The comparisons' names.** B2 is "flooding whenever any part needs water" (short form: "flooding on demand"). F is "this farm's actual season" (the season as estimated from radar-detected irrigation; its note says radar may miss events). B3 is "the v1 rule". Policy codes such as B2 and B5 appear only in the full results table.

## Design (step 3)

**U01. Inter, not Geist.** Both were set in Chromium at hero (44 px), numeral (64 px) and label (13 px) sizes with the interface's real headline content (`docs/ui/type_specimen.png`).
- **Inter wins on likeness.** With its optical-size axis and `font-optical-sizing: auto`, Inter uses its display cut at large sizes. Its numerals are tighter and finer, and its rhythm is closest to SF Pro, which Apple devices render natively, so the interface reads the same on every platform.
- **Geist diverges.** It is wider and more geometric, a developer-tool voice that would make Apple and non-Apple devices look different.

The stack is `-apple-system, BlinkMacSystemFont, Inter, sans-serif`. `system-ui` and Segoe UI are left out, so that Windows gets Inter rather than its own system face. Inter is self-hosted with `next/font/local`, so the build needs no network. The source is the OFL file in the Google Fonts repository (`Inter[opsz,wght].ttf`), subset to Latin and the interface's symbols with both axes kept, as a 120 KB WOFF file.

**U02. Palette and ramp.** As in `DESIGN_PLAN.md`; every token was computed in OKLCH and checked:
- ink, muted and water text all clear 4.5 : 1 on paper and on the page in both themes;
- the stress line (gold) clears 3 : 1 as a graphic;
- the block ramp's lightness rises in even steps (0.43 to 0.88), so it reads without colour vision.

**R03. Gate cadence.** The full gate (`scripts/run_gate.py --full`: pytest with the snapshot consistency test, ruff check and format, `verify_phase1.py` to `verify_v2.py`, typecheck and build) runs whenever Python or exported data change (step 2) and before the final push. Commits that change only `frontend/` or `docs/ui/` run `run_gate.py --frontend` (pytest, including the snapshot consistency test, ruff, typecheck, build): the verify scripts read no file those commits touch, so their last green run still holds for them.

## Build (steps 4 to 8)

**U03. The assumptions live in the value-per-acre chart.** Accuracy's separate assumptions list did not fit beside data freshness at 1440 × 900 and scrolled inside its cell. Each assumption is now named on its own row of the value-per-acre chart, with its value and the range tested ("assumed 0.6, tested 0.45 to 0.75"). The list and the chart showed the same six assumptions, so merging them lets each appear once, beside its effect, and keeps the tab at four elements.

**U04. The farm's composition.**
- *Camera.* The camera looks across the farm's long axis (from the patch centroids), turned 22° into three-quarter view, at a 50° pitch. A long farm then fills a wide stage instead of being limited by height. The fit projects the farm's real outline, and columns 40 m tall, through the tilted camera, then refines zoom and centre, so it holds from the wide Overview stage to one pane of the compare split.
- *Light.* A warm sun from behind the viewer's left and a cool sky fill from the right, both set from the camera's bearing, so the blocks' left and front faces are lit and their right faces fall into shade.
- *Scene.* The Sentinel-2 scene is processed once in the browser. Outside the farm it is desaturated (30 % of its saturation) and fades to transparent between 40 m and 380 m beyond the boundary, and always 120 m inside the image's own edge, so no camera angle can show an image edge. Each pane's map also fades towards the pane's sides; the blocks are never masked.
- *Ready flag.* The farm counts as arrived once its blocks have risen and its scene's image source has loaded, so the ready flag the screenshots wait for means the farm is complete on screen.

**U05. The compare split mirrors in Urdu.** In English, flooding on demand is on the left and EvenField on the right. In Urdu, which reads right to left, the panes and their corner labels swap. Chart time axes stay left to right in both languages.

**U06. Tabular figures on numbers only.** Inter's tabular feature also widens the hyphen, which opened gaps in prose ("Rabi 2025 - 26", "Root - zone"). Body text therefore keeps proportional figures. Every number shown as data uses tabular figures through the `tabular-nums` class: stats, chart labels and gridline values, tooltip values, table cells, values that tween, and the dates beside sliders.

**U07. Nastaliq for the Arabic script only.** Noto Nastaliq Urdu includes its own serif Latin letters and digits. Its `@font-face` is therefore limited to the Arabic-script ranges (`unicode-range`), and the face leads both font stacks. Urdu always sets in Nastaliq, including in SVG chart labels and on Apple devices, whose system font would otherwise supply a Naskh face. Latin text and digits always come from SF Pro or Inter. The file still loads only when Urdu text appears.

**U08. This week's columns.** The right column spans both rows. "Tonight" sits beside the farm, and the chance-of-stress strip sits at the bottom beside the plan timeline, where both read per unit and day. Two earlier arrangements failed:
- A full-width timeline under both columns made the right column taller than its row, in English at 1366 × 768 and in Urdu at every size.
- Stacking both panels at the top left a band of empty space at 1440 × 900.

**U09. A compact step for short screens.** Below 820 px of height, the numeral, display and stat roles step down one notch, Urdu included, so the five tabs fit 1366 × 768 without scrolling. The roles, weights and hierarchy do not change, and no component sets its own size.

**U10. Phones and tablets.** The deployed demo opened on a phone drew the headline, the four figures and the charts on top of one another. The tab bar also covered the farm's name, so a phone could not change the farm. A tablet upright (768 px) failed the same way, and at 1024 px the date sat under the tabs. Each change below applies only under its width, so the designed sizes (1366 × 768, 1440 × 900, 1920 × 1080) do not change:
- **Under 1024 px:** each tab is one column that scrolls under the top bar, in the desktop's reading order. The farm stage stays one shared element: it is positioned inside the scrolling area, so it scrolls with its slot, and the slot is measured again when the column above it changes height. The top bar takes two rows, the tabs below sharing the width.
- **Under 768 px:** the large type roles step down. Charts narrower than 480 px put their row labels above the bars and shorten their end-label column. The farm panel puts each farm's badges under its name.
- **1024–1365 px:** the top bar gives up the wordmark's name, the long date and the freshness label, and the numeral steps down to 40 px.

Phone and tablet captures (every tab at 390 × 844, 768 × 1024 and 1024 × 768) are now part of `npm run shots`.

**U11. Saying what a result is (QA of 25 Dec 2026).**
- *Replays:* every farm shows a past season, so Overview opens with pills ("Replay of Kharif 2025", "Simulated farm" or "Pilot farm", and where they apply "Rain-fed: no well or canal" and "Outside the tested districts"), each opening its reason. Dates that stand alone carry their year (`dateYear`, `whenFull`); chips, axes and sliders keep the short form under a caption that names the window.
- *The week's window:* the plan runs 168 hours from its issue time and the chance of stress covers the 7 days after it, so the day strip starts at "Now" and then shows those same 7 dates, the chance grid labels them the same way and carries a 0–100 % scale, and a caption names the window ("Replay of the plan issued Tuesday 10 Mar 2026, 06:00, for the 7 days to Tuesday 17 Mar 2026, 06:00").
- *Freshness:* the top bar's dot is green up to 5 days between the last clear Sentinel-2 view and the plan, amber to 10, red beyond (`lib/freshness.ts`); the label says the age; Accuracy gives each date's age.
- *Explanations:* "Plus Clay embeddings" (it read "Plus clay", and the Urdu said clay soil) and why the clay and no-forecast models are not used, from the snapshot's own figures; what drives a large saving (usual practice's days of pumping, its depth and its drainage, from `season.totals.*.water_mm`, derived at export); the value range in the value-per-acre figure where assumption runs exist.
- *New surfaces:* "About this data" (the replay, the comparison, the data and their licences, the model, the assumptions, the limits, the export date) and a one-page report that prints or saves as a PDF in its own window; the farmer's message can be shared to WhatsApp (`wa.me`), and on screens under 1024 px "Tonight" comes first on This week.
- *Web basics:* a favicon and touch icon drawn from the wordmark's glyph, a link-preview image from a real capture (`app/opengraph-image.png`), `robots.txt`.

**U12. Rice (docs/crops/DECISIONS.md C12).**
- *Words:* rice and paddy (دھان).
- *Pill:* a rice farm has "Paddy: safe wetting and drying", which opens what EvenField does on a paddy and what usual practice does.
- *Season dates (Accuracy):* "Transplanting (flooded field)" on rice, and its peak reads "heading", as on wheat.
- *Paddy charts:* on a rice farm the soil-water chart counts from a full pond, and its stress line opens FAO-56's rice line, of saturation. The drivers line names the paddy's losses: seepage through the bunds and percolation below the roots.
- *Lists:* the farm panel orders crops wheat, cotton, maize, rice, and adding a farm offers all four.

**U13. A tab that needs more room scrolls (26 Dec 2026).** U08 and U09 aimed for every tab to fit 1366 × 768 without scrolling, but each tab split the window's height into fixed shares (`minmax(0, fr)` rows) whatever its content. Where the content was taller than its share, it spilled out of it. On the pilot farm at 1366 × 768, This week drew the chance-of-stress grid over "Tonight"'s pump hours, diesel and cost. Compare pushed "Against flooding on demand" up against the top bar and cut off its fifth scenario ("A weekly canal turn of 12 hours") entirely. In a laptop's browser, which is shorter than its screen (1920 × 870 under the tabs, toolbar and taskbar), Compare cut off its last two scenarios.
- *The rule:* each tab is a column of rows that share the window's height in the old proportions (`flex: <share> 1 0px`). Each row is at least as tall as its content: the farm and the charts have desktop minimum heights, and nothing has `min-height: 0`. Its rows are 12-column grids that dissolve into one column under 1024 px (`display: contents`), so the phone order is unchanged. A row that cannot shrink to its share keeps its content height and gives up the difference to the others. A single grid with `fr` rows grows every row in proportion when one row's content needs more room. Flex rows do not, so Compare fits 1440 × 900 and 1920 × 870 with all five scenarios. The tab is at least the window's height (`--tab-h`), and when its rows need more, `main` scrolls under the top bar, as under 1024 px since U10.
- *The cue:* the content fades into the page at an edge that it runs on past (`ScrollEdges`, `.scroll-edge`): 72 px at the bottom, 24 px at the top once scrolled, shown only while there is more. The fold then falls through the next section, with its heading showing, so the window reads as a view onto a longer page. The fades are the one gradient on the page besides the 3D scene's feathering, and they serve as the cue to scroll, not decoration.
- *The farm while scrolling:* the wheel over the farm scrolls the tab when the tab scrolls; ctrl and the wheel, or a trackpad's pinch, still zoom the farm. On touch the scene allows vertical panning (`touchAction: pan-y`), so a swipe over the farm scrolls a phone's column instead of trapping it.
- *Where tabs scroll now (the pilot, English):* none at 1920 × 1080 or 1440 × 900. At 1920 × 870, none. At 1366 × 768, This week (90 px) and Compare (127 px). At 1536 × 730, This week (42 px) and Compare (147 px). At 1366 × 650, Overview (75 px), This week (208 px) and Compare (245 px).

- *"Tonight" from 1024 to about 1300 px:* where the panel is too narrow, the message buttons go under the hours and the week's three figures wrap two to a row. A tablet held sideways had set "3 hours per killa" one word to a line beside the buttons, and the energy cost ran past the panel's edge.

`npm run shots` now also captures every tab in those three laptop windows, at the first screen and at the end, and logs how far each tab scrolls.

**U14. Farms on surveyed fields (docs/farms/DECISIONS.md M28).** A farm that starts from a field the government's crop survey visited carries the survey's record in its document (`farm.survey`: source, record, season, month, crop, stage, point). Overview adds a "Surveyed field" pill (سروے شدہ کھیت) beside "Simulated farm". It opens what the surveyors recorded and when ("visited this field in Aug 2023 and recorded cotton"), how the farm was grown from that field, where the outlines come from, and that the well and its management are simulated. The farm panel's second line reads "surveyed field, simulated". About this data credits the survey (Asian Development Bank, CC BY 4.0) and the outline model. The "Simulated farm" pill stays: the survey makes the field real, not the farm's management.
