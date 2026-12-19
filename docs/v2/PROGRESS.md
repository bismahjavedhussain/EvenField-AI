# v2 build progress
started: 2026-12-19 17:50 PKT
current_wp: WP5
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
- [ ] WP5 scheduler, policies B0 to B5 and oracle, pilot-week variants
- [ ] WP6 season replay, scenarios, sensitivity
- [ ] WP7 snapshot v2, API, advisories and cards
- [ ] WP8 interface: units, compare view, plan Gantt, timeline, KPI strip
- [ ] WP9 interface: cards, analytics, Urdu, polish, screenshots
- [ ] WP10 technical paper v2, README, model card
- [ ] WP11 verify_v2.py, full gate, report, push, draft pull request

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
## Cut from scope
