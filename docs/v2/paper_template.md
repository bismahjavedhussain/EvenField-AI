# EvenField v2: hour-by-hour irrigation plans from joint probabilities, tested over a whole season

**Technical paper · EvenField AI · December 2026** · companion to the v1 paper ([TECHNICAL_PAPER.md](TECHNICAL_PAPER.md))

## Abstract

v1 forecast sub-field crop-water stress and prescribed a depth per zone. v2 turns that forecast into a plan a farmer can follow and measures what the plan is worth. Four things are new:
- **Probabilities from one joint sample set.** Weather, the initial soil-water state and soil properties are sampled jointly, rolled through the FAO-56 water balance, and coupled to the calibrated network forecasts by ensemble copula coupling (ECC). Every named probability (unit average stressed, any patch stressed, share of the field stressed, days until first stress) is a frequency over the same samples, so the numbers agree with each other.
- **Irrigation units made of killas.** The farm's {{units.killas.n|int}} killas (the one-acre plots of the canal-colony grid) are grouped into four contiguous, balanced units.
- **An hour-by-hour plan.** A mixed-integer programme schedules one tube well and the weekly canal turn over 168 hours, in killas, hours per killa and clock times, for diesel, grid and solar wells. The full simulator then chooses between the MILP's plan and simpler queue plans.
- **A whole-season replay.** Rabi 2025-26 is replayed day by day ({{season.n_days|int}} decision days) for every policy, from usual practice to an oracle that knows the weather, with three scenarios and a sensitivity analysis.

On the pilot farm, over the season and on a diesel well, EvenField used {{season.b5_vs_b2.water_m3|int}} m³ ({{season.b5_vs_b2.water_pct|f1}} %) less water than usual practice. It saved {{season.b5_vs_b2.diesel_l|int}} L of diesel ({{season.b5_vs_b2.energy_pkr|pkr}}) and {{season.b5_vs_b2.co2_kg|int}} kg of CO₂. It served every unit before its stress line on {{season.b5_vs_b2.days_all_units_served_b5|pct}} of days, against {{season.b5_vs_b2.days_all_units_served_b2|pct}}. It ran the soil closer to the stress line, at a cost of {{season.b5_vs_b2.wheat_maunds_per_acre|abs_f3}} maunds per acre of wheat ({{season.b5_vs_b2.wheat_pkr_per_acre|abs_pkr}} per acre). The net value was {{season.b5_vs_b2.rupees_per_acre|pkr}} per acre. The value stayed positive in every scenario and at both ends of every assumption's range. In the pilot week itself, the plan EvenField chose used the same water as usual practice: its value that week was the order of the units, not savings.

## 1. What changed from v1

| | v1 | v2 |
|---|---|---|
| Decision unit | three zones from clustering | {{units.killas.n|int}} killas in four contiguous irrigation units |
| Advice | depth and pump hours per zone | hour-by-hour plan per unit: killas, hours per killa, local clock times, canal turn |
| Probabilities | patch quantiles averaged per zone (perfect correlation assumed) | one joint sample set; every probability a frequency over it |
| Supply | daily capacity check | hourly supply for diesel, grid and solar wells and the canal turn |
| Evaluation | one pilot week | the pilot week plus a {{season.n_days|int}}-day season replay, scenarios and sensitivity |
| Numbers | computed in scripts and the interface | every displayed number read from a results registry |

v1 is preserved unchanged at the tag `v1-final` ([RESTORE_V1.md](RESTORE_V1.md)).

## 2. Problem formulation

For each issue time the plan covers hours h = 0…167 (local time, UTC+5), plan days d = 0…7 and units u. Inputs are:
- the hourly pump discharge Q_h and canal flow C_h, which are zero outside the supply windows;
- unit areas A_u, the gross-depth cap d_max = {{a:max_gross_mm_per_day|f0}} mm per unit per day, and the storage efficiency η = {{a:application_efficiency|f2}};
- per scenario s, the unit's daily crop ET, effective rain and initial depletion from the joint samples.

The binary variables x[u,h] and y[u,h] say whether the pump or the canal serves unit u in hour h; at most one unit takes each source in a given hour. The gross depth is g[u,d] = 1000 Σ_h∈d (x Q_h + y C_h) / A_u. The stored depth is r ≤ η g and r ≤ D, since water beyond the deficit is lost. The depletion follows D[u,d+1,s] ≥ D[u,d,s] + ETc − Peff − r.

Under FAO-56 the water-stress coefficient falls linearly from 1 at RAW to 0 at TAW. So with FAO-33's seasonal yield response (Ky = {{a:ky_wheat_seasonal|f2}}, Ym = {{a:expected_yield_maunds_per_acre|f1}} maunds per acre), the expected wheat loss is a weighted sum of the depletion above RAW, z ≥ D − RAW. The objective is that expected loss, priced at {{a:wheat_price_pkr_per_maund|pkr}} per maund, plus energy, an optional groundwater price and a switching cost of {{a:switch_cost_pkr|pkr}} per pump start. It is solved with HiGHS through `scipy.optimize.milp`, with a {{a:solver_time_limit_s|int}} s limit and a {{a:mip_rel_gap|pct}} gap.

Three practical additions were needed, each recorded in [DECISIONS.md](v2/DECISIONS.md):
1. **Stress groups (D30).** A unit is not uniform. Each unit's patches are split into three groups by their initial depletion relative to the unit mean, and the stress term is charged per group. Without them, the unit-average surrogate misjudged losses badly enough to leave a unit unserved.
2. **Terminal value (D26).** Water left in the root zone at the end of the week is credited at {{a:terminal_value_fraction|pct}} of the cost of pumping it later, tapering to zero over the three weeks before maturity. Without it the first solve under-irrigated, because water stored for next week counted for nothing.
3. **The simulator chooses (D30).** The MILP's plan competes with three queue plans on the same supply: a full refill in order of urgency, a refill of only the units that need water, and lighter irrigation first. The full simulator scores each candidate over the optimiser samples (expected wheat loss, energy, switching and terminal value), and the cheapest is issued. The minimum basin depth of {{a:min_gross_mm_per_irrigation|f0}} mm applies per killa in the action layer, which pours each unit's water head to tail (D25).

## 3. Data

- **Pilot farm.** Jaranwala, Faisalabad: wheat, {{units.killas.total_acres|f2}} acres in two canal-colony squares with a hole in the middle. The daily FAO-56 reanalysis per 40 m patch comes from the v1 pipeline, driven by Sentinel-2 canopy, Sentinel-1 radar, SoilGrids soil and the actual and as-issued ECMWF weather (Open-Meteo).
- **Pilot week.** Issued Tuesday 10 March 2026 at 06:00, the v1 pilot date. {{pilot.weather.actual_rain_mm.d2|f1}} mm of rain fell on 12 March, against an issued forecast of {{pilot.weather.forecast_rain_mm.d2|f1}} mm; the joint samples gave a {{pilot.weather.p_rain_1mm.d2|pct}} chance of at least 1 mm that day.
- **Season.** Rabi 2025-26, decisions from 1 December 2025 to 8 April 2026. Sowing was dated 28 November 2025 from the Sentinel-2 green-up (D24).
- **Calibration and evaluation of the joint samples.** Training districts for the weather-error library, calibration districts for the copula correlations, and the two test districts never used in v1 training (Hafizabad, Sanghar) for the held-out comparison.
- **State estimates.** The replay uses the holdout-in-time network, trained before October 2025, so nothing from the replayed season leaks into the planner (D06). The pilot week uses the deployed four-model ensemble, as in v1.

## 4. Methods

### 4.1 Joint probabilities

Each joint sample combines four parts:
1. **Weather.** A seven-day trajectory drawn from a causal library of past (forecast, actual) pairs. ET₀ errors come as whole trajectories from the 40 nearest analogs. Rain is drawn per lead from analogs binned by forecast size, then reordered by the Schaake shuffle so that wet days cluster as they did in the analogs (D15). Purely additive rain errors gave a 100 % chance of rain on 12 March and were rejected.
2. **Initial depletion.** A Gaussian copula with a shared factor per unit and one for the farm, mapped through each patch's calibrated quantiles. The correlations were estimated out of sample in the calibration districts: ρ_unit = {{uq.rho_unit|f2}} and ρ_farm = {{uq.rho_farm|f2}} (D22).
3. **Soil.** TAW and the depletion fraction p drawn from their FAO-56 priors.
4. **Physics.** The FAO-56 dual-Kc balance rolled forward with and without each candidate plan. ECC then reorders the network's calibrated quantile samples at each patch and lead to follow the physics ranks, so the samples keep the network's calibration and the physics' dependence.

The display set has {{a:samples_display|int}} samples and the optimiser uses {{a:scenarios_optimiser|int}}. Property tests (`hypothesis`) check the identities that one sample set guarantees:
- a stressed patch is at least as likely as a stressed unit average;
- the expected stressed share equals the mean of the patch probabilities;
- the days-until-first-stress distribution is monotone;
- water the root zone keeps never raises a stress probability (D20).

### 4.2 Killas and irrigation units

The killa grid follows the canal-colony layout: {{a:killa_length_m|f2}} m × {{a:killa_width_m|f2}} m (40 × 36 karam), clipped to the farm, giving {{units.killas.n|int}} killas ({{units.killas.partial|int}} of them cut by the boundary). Units are built in three steps (D23):
1. connectivity-constrained Ward clustering on physical TAW, salinity indices, radar wetting uniformity and the v1 zone shares;
2. a balancing search that keeps every unit within 25 % of the mean area;
3. a smoothing pass.

At k = 4 the units are {{units.k4.U1.acres|f2}}, {{units.k4.U2.acres|f2}}, {{units.k4.U3.acres|f2}} and {{units.k4.U4.acres|f2}} acres, numbered head to tail from the inlet.

![Killa grid and irrigation units for k = 1 to 4](assets/v2_units.png)

### 4.3 Policies

| Policy | Rule |
|---|---|
| B0 | no irrigation |
| B1 | the Punjab Agriculture Department calendar: 75 mm at 22, 85 and 127 days after sowing |
| B2 | usual practice: when some patch's chance of depletion above RAW reaches 0.5, flood every unit with 75 mm head to tail |
| B3 | the v1 rule (`prescribe_field`) on unit forecasts |
| B4 | the MILP on the forecast mean (one scenario) |
| B5 | EvenField: the stochastic MILP and the simulator's choice (section 2) |
| oracle | the MILP knowing the actual weather and the true state (a bound, not a plan) |

### 4.4 Accounting

Every plan is re-scored by the full simulator over the display samples, never by the surrogate. The scores are:
- wheat at risk: FAO-33, in maunds per acre and rupees;
- water applied, stored in the root zone, and lost;
- pump hours, diesel or kWh, energy cost and CO₂ ({{a:diesel_l_per_h|f1}} L/h at {{a:diesel_price_pkr_per_l|pkr}} per litre; {{a:diesel_kg_co2_per_l|f2}} kg CO₂ per litre);
- field stress-days, the share of the field above its stress line summed over days;
- whether each unit was served before its stress day.

### 4.5 The season replay

If every policy restarted each day from the satellite-estimated state, a policy that irrigated yesterday would look un-irrigated again today, because the satellites see what the farmer actually did. The replay is therefore an observation-anchored counterfactual (D05):
- **Truth.** Each policy keeps its own true soil state, simulated under the actual weather and the actual satellite canopy.
- **Planner's view.** Each morning the planner sees that truth plus the error the real network made that day, with the network's calibrated spread. It plans with the forecasts issued that day, and the first day of the plan is executed.
- **Check.** Driven by the farmer's radar-detected irrigation, the simulator reproduces the v1 reanalysis over the season to a mean absolute difference of {{replay.check.mean_abs_mm|f3}} mm (largest {{replay.check.max_abs_mm|f2}} mm) over {{replay.check.patch_days|int}} patch-days.

Main runs re-plan daily with {{a:scenarios_optimiser|int}} scenarios. The scenarios are:
- **S04:** the December–January Sentinel-2 scenes removed from the planner's record only (D32);
- **S08:** an 8-hour grid supply all season;
- **S10:** diesel 25 % dearer.

The sensitivity runs re-plan every second day with 50 scenarios, against a base run at the same settings (D31).

## 5. Results

### 5.1 Joint samples beat both simple couplings in unseen districts

On {{uq.heldout.n_chip_anchors|int}} chip-anchors in Hafizabad and Sanghar, scored against the FAO-56 reanalysis, ECC had the lowest energy score: {{uq.heldout.es.ecc|f1}} mm {{ci:uq.heldout.es.ecc|f1}}, against {{uq.heldout.es.independent|f1}} for independent patches and {{uq.heldout.es.comonotone|f1}} for comonotone patches. It also had the lowest variogram score (p = 0.5). Paired differences, with 95 % bootstrap intervals:

| | Energy score | Variogram score |
|---|---|---|
| ECC − independent | {{uq.heldout.es_diff.ecc_minus_independent|f1}} {{ci:uq.heldout.es_diff.ecc_minus_independent|f1}} | {{uq.heldout.vs_diff.ecc_minus_independent|int}} {{ci:uq.heldout.vs_diff.ecc_minus_independent|int}} |
| ECC − comonotone | {{uq.heldout.es_diff.ecc_minus_comonotone|f1}} {{ci:uq.heldout.es_diff.ecc_minus_comonotone|f1}} | {{uq.heldout.vs_diff.ecc_minus_comonotone|int}} {{ci:uq.heldout.vs_diff.ecc_minus_comonotone|int}} |

The evaluation design was committed before scoring (`configs/v2/eval_coupling.yaml`).

![Held-out coupling comparison](assets/v2_fig_coupling.png)

### 5.2 The pilot week: the order of the units

On 10 March 2026 the forecast put most of the farm at or past its stress line before the rain on 12 March. Every irrigating policy floods some units late, because one 1-cusec well needs {{pilot.diesel.B2.pump_hours|int}} hours to give the whole farm {{a:max_gross_mm_per_day|f0}} mm. On the diesel well:

{{table:pilot_policies}}

- **Choice.** B5 issued a full refill in order of urgency (U1, U2, U4, U3) rather than head to tail. Its candidates' expected costs for the farm-week were: full refill {{pilot.b5_candidates.diesel.full_refill|pkr}}, refill of the units that need water {{pilot.b5_candidates.diesel.needed_units|pkr}} (every unit needed it), lighter first {{pilot.b5_candidates.diesel.lighter_first|pkr}}, the MILP without terminal value {{pilot.b5_candidates.diesel.milp_no_terminal|pkr}}, and the MILP {{pilot.b5_candidates.diesel.milp|pkr}}.
- **Expected.** The same water as usual practice, expected loss {{pilot.diesel.B5.wheat_loss_maunds_per_acre|f3}} against {{pilot.diesel.B2.wheat_loss_maunds_per_acre|f3}} maunds per acre, and {{pilot.b5_vs_b2.stress_days_avoided|f2}} fewer field stress-days.
- **Realised.** Under the actual weather ({{pilot.weather.actual_rain_mm.d2|f1}} mm on 12 March), both lose {{pilot.diesel.B5.realised.wheat_loss_maunds_per_acre|f3}} maunds per acre.
- **Lighter or full.** A full refill one unit at a time beat lighter irrigation first ({{pilot.full_refill.wheat_loss_maunds_per_acre|f3}} against {{pilot.lighter_first.wheat_loss_maunds_per_acre|f3}} maunds per acre for about the same water).

The supply variants were each re-planned, with usual practice run on the same well:

{{table:pilot_variants}}

On the grid well (8 hours a day from 22:00) the MILP's plan won. It used {{pilot.grid.B5.water_applied_m3|int}} against {{pilot.grid.B2.water_applied_m3|int}} m³ and {{pilot.grid.B5.energy_cost_pkr|pkr}} against {{pilot.grid.B2.energy_cost_pkr|pkr}}, for {{pilot.grid.B5.wheat_loss_maunds_per_acre|f3}} against {{pilot.grid.B2.wheat_loss_maunds_per_acre|f3}} maunds per acre. With 8 pumping hours a day the well delivers well under half of a full flood ({{pilot.diesel.B2.water_applied_m3|int}} m³) in the week, whatever the plan.

**Decision value.**
- **EVPI.** {{pilot.evpi_pkr|pkr}} for the farm-week: knowing the week's weather and soil in advance would be worth that much on B5's objective.
- **VSS.** On the MILP's surrogate objective, VSS is {{pilot.vss_pkr|pkr}}, negative because the issued plan was chosen by the simulator, not by the surrogate. Measured by the simulator, the deterministic and stochastic plans differ by {{pilot.vss_wheat_maunds_per_acre|f3}} maunds per acre.
- **Surrogate accuracy.** The surrogate's expected loss differs from the simulator's by {{pilot.surrogate_gap_maunds_per_acre|f3}} maunds per acre.

![Pilot-week plans](assets/v2_fig_pilot_plan.png)

### 5.3 The season: a fifth less water, every unit served in time, a little more wheat at risk

{{table:policies}}

- **Against usual practice.** EvenField used {{season.b5_vs_b2.water_m3|int}} m³ ({{season.b5_vs_b2.water_pct|f1}} %) less water, {{season.b5_vs_b2.diesel_l|int}} L less diesel ({{season.b5_vs_b2.energy_pkr|pkr}}) and emitted {{season.b5_vs_b2.co2_kg|int}} kg less CO₂.
- **Where the water went.** Usual practice refills every unit to field capacity, so later rain drains: {{season.B2.deep_percolation_mm|f1}} mm of deep percolation over the season, against {{season.B5.deep_percolation_mm|f1}} mm for EvenField.
- **The trade-off.** EvenField keeps the soil closer to the stress line. Its wheat at risk is {{season.b5_vs_b2.wheat_maunds_per_acre|abs_f3}} maunds per acre higher and it has {{season.b5_vs_b2.stress_days_avoided|abs_f1}} more field stress-days, though no unit's average crossed its stress line on any day ({{season.b5_vs_b2.days_all_units_served_b5|pct}} against {{season.b5_vs_b2.days_all_units_served_b2|pct}}).
- **Net value.** {{season.b5_vs_b2.rupees_per_acre|pkr}} per acre (energy saved plus wheat value), and the MILP's plan was issued on {{season.b5_chosen.milp|pct}} of days.

Against the other policies, on the same value definition (positive favours EvenField):

| Against | Value (Rs/acre) | Water saved (m³) | Wheat protected (maunds/acre) |
|---|---:|---:|---:|
| B1 calendar | {{season.b5_vs_b1.rupees_per_acre|int}} | {{season.b5_vs_b1.water_m3|int}} | {{season.b5_vs_b1.wheat_maunds_per_acre|f3}} |
| B3 v1 rule | {{season.b5_vs_b3.rupees_per_acre|int}} | {{season.b5_vs_b3.water_m3|int}} | {{season.b5_vs_b3.wheat_maunds_per_acre|f3}} |
| B4 deterministic | {{season.b5_vs_b4.rupees_per_acre|int}} | {{season.b5_vs_b4.water_m3|int}} | {{season.b5_vs_b4.wheat_maunds_per_acre|f3}} |
| oracle | {{season.b5_vs_oracle.rupees_per_acre|int}} | {{season.b5_vs_oracle.water_m3|int}} | {{season.b5_vs_oracle.wheat_maunds_per_acre|f3}} |

The deterministic plan (B4) is {{season.b5_vs_b4.rupees_per_acre|abs_pkr}} per acre cheaper than EvenField in total cost: EvenField protects {{season.b5_vs_b4.wheat_maunds_per_acre|f3}} maunds per acre more wheat and has {{season.b5_vs_b4.stress_days_avoided|f1}} fewer field stress-days, while B4 spends less on diesel. Over this season, then, planning against 100 scenarios rather than the mean forecast did not raise the value; its benefit shows in wheat and stress-days. The oracle's margin ({{season.b5_vs_oracle.rupees_per_acre|abs_pkr}} per acre) is what perfect knowledge of the weather and soil would add.

![Season replay](assets/v2_fig_season.png)

![Policy comparison](assets/v2_fig_policies.png)

### 5.4 Scenarios

{{table:scenarios}}

- **S04, no winter Sentinel-2.** Without the December–January scenes the planner is less certain, so EvenField irrigates more ({{scenario.S04.b5_water_change_m3|int}} m³ more than in the main replay). Usual practice, which triggers on the same uncertain state, floods far more. EvenField's value rises to {{scenario.S04.b5_vs_b2.rupees_per_acre|pkr}} per acre.
- **S08, 8-hour grid supply.** Neither policy can keep every unit above its stress line every day. EvenField protects {{scenario.S08.b5_vs_b2.wheat_maunds_per_acre|f3}} maunds per acre more wheat than usual practice by choosing which units to serve.
- **S10, dearer diesel.** Each litre saved is worth more, and the value rises to {{scenario.S10.b5_vs_b2.rupees_per_acre|pkr}} per acre.

### 5.5 Sensitivity

{{table:sensitivity}}

The base run at the same settings gives {{sensitivity.base.rupees_per_acre|pkr}} per acre. The value stays positive at both ends of every range. It is most sensitive to the canal turn (more free canal water widens the gap, because usual practice floods anyway) and to the pump discharge (a smaller pump makes the order of the units matter more).

![Sensitivity and scenarios](assets/v2_fig_sensitivity.png)

## 6. Assumptions

Every default lives in `configs/assumptions.yaml`, with its range, rationale and source; the sensitivity runs write their results back next to each assumption.

{{table:assumptions}}

## 7. The interface

The command centre reads one snapshot document (`evenfield.snapshot/2`). Every displayed result carries its registry key, and the interface does no arithmetic on results (D33). The views are:
- the season results against usual practice, along the top;
- the farm in 3D with its killa grid, unit outlines and an irrigation glow;
- a compare view of usual practice and EvenField side by side;
- a timeline for the week or the whole season;
- the plan as a Gantt chart;
- cards for the week's value, the water balance, the stress outlook, radar soil moisture, model confidence, the assumptions and the farmer's WhatsApp message;
- six analytics charts, each with a data table.

Everything is available in English and Urdu.

![Default view](assets/v2_default.png)

![Compare view, 2 March 2026](assets/v2_compare.png)

![Season playback](assets/v2_season.png)

![Analytics](assets/v2_analytics.png)

![Urdu layout](assets/v2_urdu.png)

The farmer receives the same plan as text and a map card, in hours per killa and local clock times:

<p align="center"><img src="assets/v2_card_en.png" width="420" alt="Map card"> <img src="assets/v2_card_ur.png" width="420" alt="Urdu map card"></p>

## 8. Limitations and next steps

- **One farm, one season.** The replay is a counterfactual on one farm and one Rabi season, in which rain came late. Other farms and seasons are needed before claiming a general saving. Synthetic farms in held-out chips are the next step.
- **Simulated truth.** The truth is the FAO-56 simulator driven by satellite canopy, validated against the reanalysis, not field measurements. Yield response uses FAO-33's seasonal Ky, which ignores stage-specific sensitivity at flowering and grain fill.
- **The wheat cost of saving water is real but small.** It comes from running closer to the stress line. A cautious risk setting (CVaR) or a higher wheat price would trade some of the saving back.
- **Stochastic against deterministic.** Over this season the stochastic plan's value over the deterministic plan was small. Its advantage should be tested where forecast errors matter more (monsoon Kharif, sandy soils).
- **Supply.** The canal turn is an assumed weekly three-hour turn and the grid window a fixed 8 hours. Real warabandi schedules and load-shedding calendars would replace both.
- **Choosing k.** The number of irrigation units was fixed at four, not chosen by decision value.

## Appendix: registry keys in this paper

{{table:keys}}
