# v2 build progress
started: 2026-12-19 17:50 PKT
current_wp: done (v2 complete; draft pull request #1, v2 -> main: https://github.com/bismahjavedhussain/EvenField-AI/pull/1)
v1_tag: f606397956a931a355f85ea2a53567799b2aa624 (tag object e0e294928a6758d1777e788344d1107dd1f87135)    backup_path: D:\EvenField-backups\v1-2026-12-19\

## Tasks
- [x] WP0 preserve v1 (tag, archive, bundle, data backup, RESTORE_V1.md), resume files, timings
  - [x] `git status` was clean (only excluded local files were untracked), so no archive branch was needed. `PRODUCT_CONTEXT.md` is not staged.
  - [x] `main` equals `origin/main` at `f606397`, so nothing needed pushing. The annotated tag `v1-final` was created on `f606397` and pushed.
  - [x] Backup in `D:\EvenField-backups\v1-2026-12-19\`:
    - the bundle (`git bundle verify`: complete history);
    - `PRODUCT_CONTEXT.md`;
    - `data\` (1,043 files, 13,775,390,760 bytes) and `outputs\` (60 files, 12,199,827 bytes), both identical to the source.
  - [x] `git ls-remote` shows `refs/tags/v1-final`. Branch `v2` was created from `v1-final` and pushed.
  - [x] `docs/RESTORE_V1.md` written.
  - [x] Resume files written. The verbatim brief and the session files are local only. `docs/v2/DECISIONS.md` and the seeded `configs/assumptions.yaml` are committed.
  - [x] Full gate run once with timings (below). Every v1 step passed, and the v1 verify scripts regenerated their outputs byte-identically. The one failure was `ruff format` on the new gate runner, which was since formatted.
- [x] WP1 code review (stress figures explained): `docs/v2/CODE_REVIEW.md`. Zone cards show P(zone average > RAW) after quantile averaging, censored at 0.95. The timeline shows the expected share of patches above RAW. Every patch's probability sits at the 0.05 or 0.95 bound because the lead-1 intervals are a few mm wide.
- [x] WP2 registry, v1 backfill, assumptions file:
  - `src/evenfield/registry/` with 9 tests;
  - 156 `v1.*` entries, written by `verify_phase3.py --reuse` and `verify_phase4.py` (both pass);
  - `configs/assumptions.yaml` with 50 validated entries, sourced or labelled as assumptions (yield, price, Ky, calendar and killa size cited).
  - The claims checker (stretch) is still open.
- [x] WP3 joint samples, events.py, property tests, held-out comparison:
  - **Code.** `uq/weather_samples.py` (analog plus Schaake shuffle, calibrated on held-out districts), `uq/joint.py` (copula, physics, ECC), `uq/events.py` and `uq/names.py`, with 8 property tests.
  - **Simulator.** `decision/simulator.py` reproduces the reanalysis to a mean of 0.008 mm on the farm.
  - **Comparison.** ECC beats the independent and comonotone couplings on both the energy and variogram scores (`uq.heldout.*`).
  - **Copula.** rho_unit 0.54 and rho_farm 0.38 were estimated out of sample.
  - **Pilot.** Unit and field probabilities for the pilot come from one sample set, and they are recorded under `pilot.prob.*` in WP5.
- [x] WP4 killa grid and irrigation units:
  - **Grid.** 48 killas covering 44.39 acres; the uncut killa is 0.993 acre.
  - **Units.** Contiguous, balanced and compact units for k = 1 to 4 in `configs/aoi/pilot_units_k*.geojson`, plus `pilot_killas.geojson`.
  - **Weights.** Patch-to-killa weights in `data/v2/pilot/`.
  - **Figure.** `docs/assets/v2_units.png`.
  - **Stretch.** Choosing k by decision value is still open.
- [x] WP5 scheduler, policies B0 to B5 and oracle, pilot-week variants
  - **Code.** `decision/capacity.py` (hourly supply for diesel, grid, solar and the canal turn), `decision/scheduler.py` (section-8 MILP on `scipy.optimize.milp`, 60 s limit, 1 % gap, greedy fallback), `decision/plan_inputs.py` (stress groups, terminal value), `decision/actions.py` (killa-level head-to-tail actions), `decision/policies.py` (B0 to B5 and the oracle), `decision/accounting.py` (full-simulator scoring), with 6 scheduler tests.
  - **B5.** The MILP proposes and the full simulator chooses among five candidate plans (D30).
  - **Pilot week (10 Mar 2026).** Six variants (diesel, grid, solar, each with and without the canal turn), 2,169 `pilot.*` registry entries, 17 minutes. On diesel B5 issued a full refill in urgency order: the same water as usual practice, expected loss 0.416 against 0.424 maunds per acre, realised loss 0.195 for both. On grid the MILP plan won: 815 m3 and Rs 2,202 less for 0.002 maunds per acre more.
  - **Decision value.** EVPI Rs 39,336 for the farm-week. VSS on the surrogate is -Rs 31,973, because the executed plan was chosen by the simulator; by the simulator B4 and B5 differ by 0.001 maunds per acre. Full refill beat lighter-first (0.428 against 0.449 maunds per acre).
  - **Stretch.** The reviewer and agronomist agent reviews were not run.
- [x] WP6 season replay, scenarios, sensitivity
  - **Replay.** 1 Dec 2025 to 8 Apr 2026, 129 decision days, re-planned daily with 100 scenarios; 19 jobs in 51 minutes on 6 processes (`scripts/run_season.py`, `scripts/season_outputs.py`).
  - **EvenField (B5) against usual practice (B2), diesel.** 14,976 m3 (21.8 %) less water, 309 L less diesel, Rs 96,932 and 827 kg CO2 saved; 0.046 maunds per acre more wheat loss (Rs 162 per acre) and 2.4 more field stress-days; every unit served in time on 100 % of days against 96 %; net value Rs 2,027 per acre. B5 chose the MILP plan on 80 % of days.
  - **Other policies.** The deterministic plan (B4) is within about Rs 62 per acre of B5 in total cost, with more wheat loss (0.120 against 0.104) and stress-days (5.1 against 4.4). The v1 rule (B3) uses 10 % less water than usual practice with nearly the same wheat loss (0.061 against 0.058 maunds per acre) and fewer stress-days (1.5 against 2.1). The oracle bounds the achievable cost.
  - **Scenarios.** S04 (no Sentinel-2 in December and January) Rs 4,988 per acre; S08 (8-hour grid supply) Rs 1,226 per acre, with B5 protecting 0.12 maunds per acre; S10 (diesel +25 %) Rs 2,672 per acre.
  - **Sensitivity** (every second day, 50 scenarios, base Rs 1,943 per acre). The value stays positive across every range: canal turn Rs 2,647 to 6,619, pump discharge Rs 2,611 to 4,995, storage efficiency Rs 2,013 to 3,866, groundwater price Rs 2,130 to 2,433, yield Rs 1,906 to 2,090, within-unit correlation Rs 2,276 to 2,446. Written to `sensitivity.*` and to the assumptions file.
- [x] WP7 snapshot v2, API, advisories and cards
  - `evenfield.snapshot/2` as pydantic models (`api/schemas.py`, extra fields forbidden) built by `api/snapshot_v2.py` from the registry and the `data/v2` outputs; every displayed result carries its registry key.
  - `scripts/export_snapshot_v2.py` writes the demo snapshot and its companion files (units, killas, season series and patches, assumptions) and the v2 map cards; `verify_phase4.py` now writes `snapshot_v1.json` (D34).
  - `GET /v1/fields/{id}/snapshot?schema=2` (409 when the v2 outputs are missing) and `GET /v1/fields/{id}/v2/{name}` for the companion files.
  - Advisories and cards in hours per killa, English and Urdu, text and SSML. 8 v2 tests: schema, registry consistency, probability identities, non-overlapping pump runs, advisory content.
- [x] WP8 interface: units, compare view, plan Gantt, timeline, KPI strip
  - Season KPI strip ordered by benefit, with running totals in season mode; the map with killa grid, unit outlines and labels, the irrigation glow, a richer tooltip and camera presets; the compare view (two synchronised scenes and a panel of the day's differences); the timeline with usual-practice and EvenField bars, droplets and the Season switch; the plan Gantt card with energy and canal switches, the served badge and totals.
- [x] WP9 interface: cards, analytics, Urdu, polish, screenshots
  - Cards: this week's value, water balance, stress outlook, radar soil moisture, model confidence, assumptions (with tornado), farmer message.
  - The lazily loaded analytics section with six charts, each with an info note, a data table and (where useful) PNG download; charts draw at their measured width.
  - Urdu for every new string; layouts checked at 1366 x 768, 1680 x 1050 and 1920 x 1080; reduced motion respected; no result arithmetic in the browser (D33).
  - Screenshots `docs/assets/v2_default.png`, `v2_compare.png`, `v2_season.png`, `v2_analytics.png`, `v2_urdu.png` and the full page `v2_full.png` (headless Edge, software WebGL).
- [x] WP10 technical paper v2, README, model card
  - `docs/TECHNICAL_PAPER_V2.md`, the README v2 section and the `docs/MODEL_CARD.md` addendum are rendered by `scripts/render_docs.py` from templates in `docs/v2/`: every result is a registry placeholder (205 keys in the paper, listed in its appendix), every default comes from `configs/assumptions.yaml`, and an unresolved key stops the render. `--check` catches a stale document.
  - Figures from scripts in `docs/v2/figures/`: season replay, policy comparison, sensitivity and scenarios, pilot-week Gantt, held-out coupling (`docs/assets/v2_fig_*.png`).
  - Facts the paper cites are now recorded by code: B5's candidate costs and the pilot rain by day (`run_pilot_week.py`, also `--record-saved`), B5 against every policy (`season_outputs.py`), and the simulator check against the reanalysis (`verify_v2.py`, `replay.check.*`).
  - The terminal-value fraction moved into the assumptions file (51 entries); actions of one unit and source are joined across sources (the canal turn is one step in the advisory); the registry lock retries on Windows `PermissionError` (a concurrency test had lost appends under load).
- [x] WP11 verify_v2.py, full gate, report, push, draft pull request
  - `scripts/verify_v2.py` checks eight things end to end: the units regenerate byte for byte; the replay's daily truth step reproduces the reanalysis (`replay.check.*`); the snapshot and companion files rebuild and match the demo copy; every pilot action sits within its hourly supply; the season outputs match the registry; the v2 tests pass; the rendered documents are current; and the interface builds. It is part of `run_gate.py --full`.
  - **Review.** The reviewer and agronomist agents read the build. Their findings led to D35-D38 and a full re-run of the pilot week and the season (32 jobs, 47 minutes):
    - EVPI and VSS are now bounds over the best evaluated plan (EVPI was inflated by a time-limited MILP);
    - S04 measures the planner's error against the real record;
    - every planning policy gives the crown-root water, no policy waters in the last 14 days, and losses count from emergence;
    - B1 is re-timed by crop stage;
    - the farmer's radar-detected practice (F) is a second baseline;
    - the comparison is repeated over paired sampling seeds;
    - the advisory gives full-killa hours, night and day-and-night runs, inches and a rain stop rule.
  - **Results after the re-run (diesel, against usual practice).** 13,652 m³ (19.9 %) less water and Rs 88,360 less energy, no unit stressed on any day, a wheat difference within sampling noise (-0.030 to 0.006 maunds/acre over four paired seeds), and a net Rs 1,926-2,046 per acre. Against the farmer's observed practice, EvenField uses 13,357 m³ more water and protects 4.17 maunds per acre (an upper bound).
  - `docs/v2/REPORT.md` is rendered from the registry, like the paper.

## Gate timings (WP0 baseline)

These come from `scripts/run_gate.py --full` on 19 Dec 2026, with logs in `outputs/v2/gate/20261219T125533Z/`.

| Step | Result | Seconds |
|---|---|---|
| pytest (132 tests, 1 network test deselected) | pass | 65.5 |
| ruff check | pass | 1.0 |
| ruff format --check | fail (new file, since formatted) | 0.2 |
| verify_phase1 | pass | 25.7 |
| verify_phase2 (rebuilds 30 site cubes) | pass | 637.8 |
| verify_phase3 --reuse | pass | 25.3 |
| verify_phase4 (one pilot analysis, plans, cards, API smoke test) | pass | 63.5 |
| npm run typecheck | pass | 6.5 |
| npm run build | pass | 12.4 |
| **total** | | **837.9** |

**What the timings imply:**
- **Gate cadence.** The full gate takes about 14 minutes, three-quarters of it in `verify_phase2`. Per D11, the fast gate (about 45 s) runs at every commit and the full gate at every work-package boundary.
- **Replay cadence.** One pilot analysis day costs about 64 s, but that includes building the cards, running the API and loading the models. A replay day only needs one batched model state and the MILP solves, so the cadence is set from the measured cost per replay day in WP5 and WP6.

## Blocked
Nothing blocked.

## Cut from scope
Stretch items, dropped in the brief's order:
- the claims checker (WP2);
- choosing k by decision value (WP4);
- scenarios S03 and S09 and synthetic farms in held-out chips (WP6).

The reviewer and agronomist reviews were run once, at the end of WP11, rather than also at WP5 and WP9.
