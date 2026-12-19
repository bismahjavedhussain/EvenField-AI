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
| WP6 | the Rabi 2025-26 replay ({{season.n_days|int}} days), scenarios S04, S08 and S10, six-way sensitivity |
| WP7 | `evenfield.snapshot/2`, `GET /v1/fields/{id}/snapshot?schema=2`, advisories and map cards in hours per killa |
| WP8-WP9 | the command centre: units on the map, compare view, plan Gantt, season playback, KPI strip, cards, six analytics charts, Urdu |
| WP10 | this paper, README section and model-card addendum, all rendered from the registry (`scripts/render_docs.py`) |
| WP11 | `scripts/verify_v2.py`, the full gate, this report, the draft pull request |

## Key results

| Result | Value | Registry key |
|---|---|---|
| Season water saved, EvenField against usual practice | {{season.b5_vs_b2.water_m3|int}} m³ ({{season.b5_vs_b2.water_pct|f1}} %) | `season.b5_vs_b2.water_m3`, `.water_pct` |
| Season diesel saved | {{season.b5_vs_b2.diesel_l|int}} L, {{season.b5_vs_b2.energy_pkr|pkr}} | `season.b5_vs_b2.diesel_l`, `.energy_pkr` |
| Season CO₂ avoided | {{season.b5_vs_b2.co2_kg|int}} kg | `season.b5_vs_b2.co2_kg` |
| Days every unit was served in time | {{season.b5_vs_b2.days_all_units_served_b5|pct}} (usual practice {{season.b5_vs_b2.days_all_units_served_b2|pct}}) | `season.b5_vs_b2.days_all_units_served_b5`, `_b2` |
| Wheat at risk, EvenField minus usual practice | {{season.b5_vs_b2.wheat_maunds_per_acre|abs_f3}} maunds/acre more | `season.b5_vs_b2.wheat_maunds_per_acre` |
| Net season value | {{season.b5_vs_b2.rupees_per_acre|pkr}} per acre | `season.b5_vs_b2.rupees_per_acre` |
| EvenField against the deterministic plan (B4) | {{season.b5_vs_b4.rupees_per_acre|pkr}} per acre | `season.b5_vs_b4.rupees_per_acre` |
| EvenField against the oracle bound | {{season.b5_vs_oracle.rupees_per_acre|pkr}} per acre | `season.b5_vs_oracle.rupees_per_acre` |
| Scenario value range | {{scenario.S08.b5_vs_b2.rupees_per_acre|pkr}} (S08) to {{scenario.S04.b5_vs_b2.rupees_per_acre|pkr}} (S04) per acre | `scenario.S0x.b5_vs_b2.rupees_per_acre` |
| Sensitivity base and widest range | {{sensitivity.base.rupees_per_acre|pkr}}; canal turn {{sensitivity.canal_turn_hours.low.rupees_per_acre|pkr}} to {{sensitivity.canal_turn_hours.high.rupees_per_acre|pkr}} | `sensitivity.*` |
| Pilot week, diesel: expected wheat loss, EvenField and usual practice | {{pilot.diesel.B5.wheat_loss_maunds_per_acre|f3}} and {{pilot.diesel.B2.wheat_loss_maunds_per_acre|f3}} maunds/acre, same water | `pilot.diesel.B5.*`, `pilot.diesel.B2.*` |
| Pilot week, grid: water and energy | {{pilot.grid.B5.water_applied_m3|int}} against {{pilot.grid.B2.water_applied_m3|int}} m³; {{pilot.grid.B5.energy_cost_pkr|pkr}} against {{pilot.grid.B2.energy_cost_pkr|pkr}} | `pilot.grid.B5.*`, `pilot.grid.B2.*` |
| EVPI, pilot week | {{pilot.evpi_pkr|pkr}} for the farm-week | `pilot.evpi_pkr` |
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

## Weaker than hoped, blocked or cut

- **The pilot week shows no saving on diesel.** The simulator chose a full refill, the same water as usual practice; the gain was the order of the units. The season replay, not the week, carries the saving.
- **Stochastic against deterministic.** Over the season, the deterministic plan (B4) was slightly cheaper than EvenField in total cost. The stochastic plan protected more wheat but did not raise the value.
- **The saving costs a little wheat.** EvenField runs the soil closer to the stress line; a cautious risk setting would trade some water back.
- **Cut stretch items.** The claims checker, choosing k by decision value, scenarios S03 and S09, synthetic farms in held-out chips, and the reviewer and agronomist agent reviews.

## Next steps

1. Replay more farms and seasons, including synthetic farms in the held-out chips, before claiming a general saving.
2. Replace the assumed canal turn and grid window with real warabandi and load-shedding schedules.
3. Test the cautious (CVaR) setting and stage-specific yield response at flowering and grain fill.
4. Choose the number of irrigation units by decision value.

## Restoring v1

v1 is the tag `v1-final` (`f606397`), and `main` still points at it. The bundle and the full data backup are in the backup folder recorded in [PROGRESS.md](PROGRESS.md). [RESTORE_V1.md](../RESTORE_V1.md) gives the commands: switch to `v1-final`, restore the data only if v1 caches were changed, rebuild the interface (it reads the v1 snapshot committed at the tag) and run the v1 checks. On `v2`, the v1 snapshot is kept as `frontend/public/demo/snapshot_v1.json`, and the API still answers schema 1 by default.
