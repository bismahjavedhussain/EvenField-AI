# EvenField v2: build report

**Status: complete.** Branch `v2`. `main` is unchanged at `f606397` (tag `v1-final`). Build record: [PROGRESS.md](PROGRESS.md) and [DECISIONS.md](DECISIONS.md); write-up: [TECHNICAL_PAPER_V2.md](../TECHNICAL_PAPER_V2.md).

## What changed

| Work package | Delivered |
|---|---|
| WP0 | v1 preserved: tag `v1-final`, verified bundle and full data backup, [RESTORE_V1.md](../RESTORE_V1.md), gate timings |
| WP1 | [code review](CODE_REVIEW.md): why the v1 zone cards and timeline disagreed, every displayed number traced |
| WP2 | results registry (`results/registry.jsonl`, append-only with run id, git SHA and config hash); `configs/assumptions.yaml` with {{table:assumption_count}} validated defaults |
| WP3 | joint samples (analog weather with Schaake shuffle, Gaussian copula, FAO-56 physics, ECC), named probabilities in English and Urdu, property tests, held-out comparison |
| WP4 | {{units.killas.n|int}} killas and contiguous irrigation units for k = 1 to 4 |
| WP5 | hourly supply, the MILP scheduler, policies B0 to B5 and the oracle, full-simulator accounting, the pilot week in six supply variants |
| WP6 | the Rabi 2025-26 replay ({{season.n_days|int}} days), scenarios S04, S08, S10, S11 and S12, sensitivity on five assumptions |
| WP7 | `evenfield.snapshot/2`, `GET /v1/fields/{id}/snapshot?schema=2`, advisories and map cards in hours per killa |
| WP8-WP9 | the command centre: units on the map, compare view, plan Gantt, season playback, KPI strip, cards, six analytics charts, Urdu |
| WP10 | this paper, README section and model-card addendum, all rendered from the registry (`scripts/render_docs.py`) |
| WP11 | `scripts/verify_v2.py`, the full gate, this report, the draft pull request |
| WP11 review | reviewer and agronomist agents; agronomic rules, an observed-practice baseline, sampling seeds, the S04 and decision-value fixes, and a full re-run (D35-D38) |

## Key results

| Result | Value | Registry key |
|---|---|---|
| Season water saved, EvenField against usual practice | {{season.b5_vs_b2.water_m3|int}} m³ ({{season.b5_vs_b2.water_pct|f1}} %) | `season.b5_vs_b2.water_m3`, `.water_pct` |
| Season diesel saved | {{season.b5_vs_b2.diesel_l|int}} L, {{season.b5_vs_b2.energy_pkr|pkr}} | `season.b5_vs_b2.diesel_l`, `.energy_pkr` |
| Season CO₂ avoided | {{season.b5_vs_b2.co2_kg|int}} kg | `season.b5_vs_b2.co2_kg` |
| Days with no unit stressed | {{season.b5_vs_b2.days_all_units_served_b5|pct}} (usual practice {{season.b5_vs_b2.days_all_units_served_b2|pct}}) | `season.b5_vs_b2.days_all_units_served_b5`, `_b2` |
| Wheat protected against usual practice | {{season.b5_vs_b2.wheat_maunds_per_acre|f3}} maunds/acre | `season.b5_vs_b2.wheat_maunds_per_acre` |
| Net season value against usual practice | {{season.b5_vs_b2.rupees_per_acre|pkr}} per acre | `season.b5_vs_b2.rupees_per_acre` |
| Net value over paired sampling seeds | {{season.seeds.b5_vs_b2.rupees_per_acre.min|pkr}} to {{season.seeds.b5_vs_b2.rupees_per_acre.max|pkr}} per acre | `season.seeds.b5_vs_b2.rupees_per_acre.*` |
| Against the farmer's observed practice (F) | {{season.b5_vs_f.water_m3|abs_int}} m³ {{season.b5_vs_f.water_m3|lessmore}} water, {{season.b5_vs_f.wheat_maunds_per_acre|f2}} maunds/acre protected, {{season.b5_vs_f.rupees_per_acre|pkr}} per acre (an upper bound: radar can miss events) | `season.b5_vs_f.*` |
| EvenField against the deterministic plan (B4) | {{season.b5_vs_b4.rupees_per_acre|pkr}} per acre | `season.b5_vs_b4.rupees_per_acre` |
| EvenField against the oracle bound | {{season.b5_vs_oracle.rupees_per_acre|pkr}} per acre | `season.b5_vs_oracle.rupees_per_acre` |
| Scenario value range | {{scenario.S08.b5_vs_b2.rupees_per_acre|pkr}} (S08) to {{scenario.S12.b5_vs_b2.rupees_per_acre|pkr}} (S12) per acre | `scenario.S*.b5_vs_b2.rupees_per_acre` |
| Sensitivity: main run and widest range | {{sensitivity.base.rupees_per_acre|pkr}}; storage efficiency {{sensitivity.application_efficiency.low.rupees_per_acre|pkr}} to {{sensitivity.application_efficiency.high.rupees_per_acre|pkr}} | `sensitivity.*` |
| Pilot week, diesel: expected wheat loss, EvenField and usual practice | {{pilot.diesel.B5.wheat_loss_maunds_per_acre|f3}} and {{pilot.diesel.B2.wheat_loss_maunds_per_acre|f3}} maunds/acre, same water | `pilot.diesel.B5.*`, `pilot.diesel.B2.*` |
| Pilot week, grid: water and energy | {{pilot.grid.B5.water_applied_m3|int}} against {{pilot.grid.B2.water_applied_m3|int}} m³; {{pilot.grid.B5.energy_cost_pkr|pkr}} against {{pilot.grid.B2.energy_cost_pkr|pkr}} | `pilot.grid.B5.*`, `pilot.grid.B2.*` |
| EVPI, pilot week (upper bound) | {{pilot.evpi_pkr|pkr}} for the farm-week | `pilot.evpi_pkr` |
| VSS, pilot week (lower bound) | {{pilot.vss_pkr|pkr}}; best evaluated plan: {{pilot.rp_best_plan}} | `pilot.vss_pkr`, `pilot.rp_best_plan` |
| Held-out energy score, ECC against independent | {{uq.heldout.es_diff.ecc_minus_independent|f1}} {{ci:uq.heldout.es_diff.ecc_minus_independent|f1}} | `uq.heldout.es_diff.ecc_minus_independent` |
| Simulator against the reanalysis | mean {{replay.check.mean_abs_mm|f3}} mm, largest {{replay.check.max_abs_mm|f2}} mm | `replay.check.*` |

## Screenshots

Captured at 1680 × 1050 with headless Edge (software WebGL):
- [default view](../assets/v2_default.png);
- [compare view, 2 March 2026](../assets/v2_compare.png);
- [season playback, 3 March](../assets/v2_season.png);
- [analytics](../assets/v2_analytics.png);
- [Urdu layout](../assets/v2_urdu.png);
- [full page](../assets/v2_full.png).

Layouts were also checked at 1366 × 768 and 1920 × 1080.

![Compare view](../assets/v2_compare.png)

## Decisions and why

The full log is [DECISIONS.md](DECISIONS.md). These changed the results most:
- **D05, the observation-anchored counterfactual.** Each policy keeps its own soil truth. Without it, usual practice would flood every day, because the satellites see the farmer's real irrigation.
- **D06, the holdout-in-time network for the replay.** Nothing from the replayed season leaks into the planner.
- **D15, rain samples binned by forecast size and Schaake-shuffled.** Additive errors gave a certain shower on 12 March.
- **D22, correlations estimated out of sample.** These replaced the brief's 0.8 fallback.
- **D25 and D26, the minimum depth per killa and the terminal value of stored water.** Without the terminal value the scheduler under-irrigated by half.
- **D30, the MILP proposes and the simulator chooses.** The surrogate alone sometimes starved a unit.
- **D33, no result arithmetic in the interface.** Derived series are written by the pipeline.
- **D35, agronomic rules (after the agronomy review).** A crown-root water for every planning policy, no water in the last two weeks before maturity, losses counted from emergence, and B1 re-timed by crop stage. The first replay had let EvenField skip the crown-root water, where all of its saving was made.
- **D36, the farmer's observed practice (F) as a second baseline.** B2 floods five times; the farmer's radar shows about three floods.
- **D37, sampling seeds.** B2's trigger is sensitive to single samples, so the comparison is repeated at more seeds.

## Weaker than hoped, blocked or cut

- **The pilot week shows no saving on diesel.** The simulator chose a full refill, the same water as usual practice; the gain was the order of the units. The season replay, not the week, carries the saving.
- **Stochastic against deterministic.** In the pilot week the deterministic plan (B4) had the lowest surrogate cost on the stochastic scenarios, and the time-limited stochastic MILP did not beat it. Over the season B4 and EvenField are close; the comparison is confounded with the simulator's choice among candidate plans.
- **Errors found in review and corrected.** The first pilot EVPI (Rs 39,336) was inflated by a time-limited MILP; the first S04 run measured the planner's error against the degraded record; the first replay skipped the crown-root water and charged losses before emergence. All were fixed and re-run (D29, D32, D35).
- **Simplified agronomy.** Seasonal Ky, the winter stress line, a fixed storage efficiency, the 40 mm minimum depth on levelled basins, and short runs to the tail unit are listed as limitations in the paper.
- **Cut stretch items.** The claims checker, choosing k by decision value, scenarios S03 and S09, synthetic farms in held-out chips, and the reviewer and agronomist agent reviews.

## Next steps

1. Replay more farms and seasons, including synthetic farms in the held-out chips, before claiming a general saving.
2. Replace the assumed canal turn and grid window with real warabandi and load-shedding schedules.
3. Test the cautious (CVaR) setting and stage-specific yield response at flowering and grain fill.
4. Choose the number of irrigation units by decision value.

## Restoring v1

v1 is the tag `v1-final` (`f606397`), and `main` still points at it. The bundle and the full data backup are in the backup folder recorded in [PROGRESS.md](PROGRESS.md). [RESTORE_V1.md](../RESTORE_V1.md) gives the commands: switch to `v1-final`, restore the data only if v1 caches were changed, rebuild the interface (it reads the v1 snapshot committed at the tag) and run the v1 checks. On `v2`, the v1 snapshot is kept as `frontend/public/demo/snapshot_v1.json`, and the API still answers schema 1 by default.
