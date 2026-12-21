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

Stress-days, wheat at risk against usual practice, and anything against the deterministic plan or the oracle stay off the headlines. They appear with their signs in the full results table on the Accuracy tab.

**R10. The comparisons' names.** B2 is "flooding whenever any part needs water" (short form: "flooding on demand"). F is "this farm's actual season" (the season as estimated from radar-detected irrigation; its note says radar may miss events). B3 is "the v1 rule". Policy codes such as B2 and B5 appear only in the full results table.

## Design (step 3)

**U01. Inter, not Geist.** Both were set in Chromium at hero (44 px), numeral (64 px) and label (13 px) sizes with the interface's real headline content (`docs/ui/type_specimen.png`).
- **Inter wins on likeness.** With its optical-size axis and `font-optical-sizing: auto`, Inter uses its display cut at large sizes. Its numerals are tighter and finer, and its rhythm is closest to SF Pro, which Apple devices render natively, so the interface reads the same on every platform.
- **Geist diverges.** It is wider and more geometric, a developer-tool voice that would make Apple and non-Apple devices look different.

The stack is `-apple-system, BlinkMacSystemFont, Inter, "Noto Sans", sans-serif`. `system-ui` and Segoe UI are left out, so that Windows gets Inter rather than its own system face. Inter is self-hosted with `next/font/local` from the OFL file in the Google Fonts repository (`Inter[opsz,wght].ttf`), so the build needs no network.

**U02. Palette and ramp.** As in `DESIGN_PLAN.md`; every token was computed in OKLCH and checked:
- ink, muted and water text all clear 4.5 : 1 on paper and on the page in both themes;
- the stress line (gold) clears 3 : 1 as a graphic;
- the block ramp's lightness rises in even steps (0.43 to 0.88), so it reads without colour vision.

**R03. Gate cadence.** The full gate (`scripts/run_gate.py --full`: pytest with the snapshot consistency test, ruff check and format, `verify_phase1.py` to `verify_v2.py`, typecheck and build) runs whenever Python or exported data change (step 2) and before the final push. Commits that change only `frontend/` or `docs/ui/` run `run_gate.py --frontend` (pytest, including the snapshot consistency test, ruff, typecheck, build): the verify scripts read no file those commits touch, so their last green run still holds for them.
