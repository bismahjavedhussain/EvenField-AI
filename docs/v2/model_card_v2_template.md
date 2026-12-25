## Addendum: use in EvenField v2 (December 2026)

v2 does not retrain ST-FusionNet. It uses the network's calibrated quantiles in two new ways, and that use is evaluated here.

**Joint samples.** The calibrated per-patch quantiles are turned into joint samples:
- the initial depletion is drawn through a Gaussian copula with a shared factor per irrigation unit and one for the farm (ρ_unit = {{uq.rho_unit|f2}}, ρ_farm = {{uq.rho_farm|f2}}, estimated out of sample in the calibration districts);
- the samples are rolled through the FAO-56 balance under sampled weather;
- the network's quantile samples are reordered to follow the physics ranks (ensemble copula coupling).

On {{uq.heldout.n_chip_anchors|int}} chip-anchors in the never-seen test districts:

| Coupling | Energy score (mm) | Variogram score |
|---|---|---|
| ECC (used) | {{uq.heldout.es.ecc|f1}} {{ci:uq.heldout.es.ecc|f1}} | {{uq.heldout.vs.ecc|int}} |
| independent | {{uq.heldout.es.independent|f1}} {{ci:uq.heldout.es.independent|f1}} | {{uq.heldout.vs.independent|int}} |
| comonotone | {{uq.heldout.es.comonotone|f1}} {{ci:uq.heldout.es.comonotone|f1}} | {{uq.heldout.vs.comonotone|int}} |

Both paired differences favour ECC with bootstrap intervals that exclude zero. The marginal calibration is unchanged from v1: 90 % interval coverage {{v1.coverage.ssm|pct1}} (soil moisture), {{v1.coverage.ndmi|pct1}} (canopy water) and {{v1.coverage.dr|pct1}} (depletion).

**State estimates for the season replay.** The replay of Rabi 2025-26 estimates each decision day's state with the holdout-in-time network (trained before October 2025), so nothing from the replayed season leaks into the planner. The deployed four-model ensemble is used only for the pilot week, as in v1.

**What the decisions are sensitive to.** The network's errors enter the plans as the planner's view of the soil. When the December–January Sentinel-2 scenes were withheld from the planner (scenario S04), EvenField irrigated {{scenario.S04.b5_water_change_m3|int}} m³ more over the season than with full data. Usual practice reads the field rather than satellite images, so it is unchanged, and EvenField's value against it fell to {{scenario.S04.b5_vs_b2.rupees_per_acre|pkr}} per acre from {{season.b5_vs_b2.rupees_per_acre|pkr}}.

**Caveats for v2 use.**
- The truth in the replay is the FAO-56 simulator. Driven by the farmer's detected irrigation, it reproduces the reanalysis to a mean of {{replay.check.mean_abs_mm|f3}} mm, but it is not a field measurement.
- The probabilities are only as good as the weather-error library behind them, which is built from six training districts' as-issued forecasts.
