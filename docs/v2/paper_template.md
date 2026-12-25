# EvenField v2: hour-by-hour irrigation plans from joint probabilities, tested over a whole season

**Technical paper · EvenField AI · December 2026** · companion to the v1 paper ([TECHNICAL_PAPER.md](TECHNICAL_PAPER.md))

## Abstract

v1 forecast sub-field crop-water stress and prescribed a depth per zone. v2 turns that forecast into a plan a farmer can follow and measures what the plan is worth. Four things are new:
- **Probabilities from one joint sample set.** Weather, the initial soil-water state and soil properties are sampled jointly, rolled through the FAO-56 water balance, and coupled to the calibrated network forecasts by ensemble copula coupling (ECC). Every named probability (unit average stressed, any patch stressed, share of the field stressed, days until first stress) is a frequency over the same samples, so the numbers agree with each other.
- **Irrigation units made of killas.** The farm's {{units.killas.n|int}} killas (the one-acre plots of the canal-colony grid) are grouped into four contiguous, balanced units.
- **An hour-by-hour plan.** A mixed-integer programme schedules one tube well and the weekly canal turn over 168 hours, in killas, hours per killa and clock times, for diesel, grid and solar wells. The full simulator then chooses between the MILP's plan and simpler queue plans.
- **A whole-season replay.** Rabi 2025-26 is replayed day by day ({{season.n_days|int}} decision days) for every policy, from usual practice to an oracle that knows the weather, with five scenarios and a sensitivity analysis.

On the pilot farm, over the season and on a diesel well, EvenField used {{season.b5_vs_b2.water_m3|int}} m³ ({{season.b5_vs_b2.water_pct|f1}} %) less water than usual practice, a rule that floods every unit when any part of the field nears its stress line. It saved {{season.b5_vs_b2.diesel_l|int}} L of diesel ({{season.b5_vs_b2.energy_pkr|pkr}}) and {{season.b5_vs_b2.co2_kg|int}} kg of CO₂. It did so by keeping the soil closer to the stress line: counting a unit as stressed when at least {{a:unit_stress_area_share|pct}} of its area is above that line, EvenField had no unit stressed on {{season.b5_vs_b2.days_all_units_served_b5|pct}} of days, against {{season.b5_vs_b2.days_all_units_served_b2|pct}} for usual practice. The wheat difference is within sampling noise: across four paired sampling seeds it ranges from {{season.seeds.b5_vs_b2.wheat_maunds_per_acre.min|f3}} to {{season.seeds.b5_vs_b2.wheat_maunds_per_acre.max|f3}} maunds per acre, and the net value from {{season.seeds.b5_vs_b2.rupees_per_acre.min|pkr}} to {{season.seeds.b5_vs_b2.rupees_per_acre.max|pkr}} per acre. The farmer's own radar-detected irrigation used less water but, in the simulation, left the crop stressed. Against it EvenField used {{season.b5_vs_f.water_m3|abs_int}} m³ more water and protected {{season.b5_vs_f.wheat_maunds_per_acre|f2}} maunds per acre, an upper bound because radar can miss waterings. Against usual practice the value stayed positive in all five scenarios and at both ends of the five assumptions varied. In the pilot week, the plan EvenField chose used the same water as usual practice: its value that week was the order of the units.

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

Four practical additions were needed, each recorded in [DECISIONS.md](v2/DECISIONS.md):
1. **Stress groups (D30).** A unit is not uniform. Each unit's patches are split into three groups by their initial depletion relative to the unit mean, and the stress term is charged per group. Without them, the unit-average surrogate's expected loss differed markedly from the full simulator's.
2. **Terminal value (D26) and the end of the season (M16).** Water left in the root zone at the end of the week is credited at {{a:terminal_value_fraction|pct}} of the cost of pumping it later, tapering to zero over the three weeks before maturity. Without it the first solve under-irrigated, because water stored for next week counted for nothing. Once the week reaches the irrigation cut-off, no later plan can water, so the water left must carry the crop to maturity: the days from the end of the week to maturity are then scored like the days inside it (with no rain and the last day's crop ET), and the replacement credit is dropped. Without this the planner could not see the dry days after its horizon, and on a fast-drying farm it went into the cut-off with the soil half empty ([docs/farms/DECISIONS.md](farms/DECISIONS.md), M16).
3. **The simulator chooses (D30).** The MILP's plan competes with three queue plans on the same supply: a full refill in order of urgency, a refill of only the units that need water, and lighter irrigation first. The full simulator scores each candidate over the optimiser samples (expected wheat loss, energy, switching, terminal value and, after the cut-off, the loss to maturity), and the cheapest is issued. The minimum basin depth of {{a:min_gross_mm_per_irrigation|f0}} mm applies per killa in the action layer, which pours each unit's water head to tail (D25).
4. **Agronomic rules (D35), added after the agronomy review.**
   - **Crown-root water.** Every planning policy gives a unit that has not been watered since emergence a light water of {{a:crown_root_gross_mm|f0}} mm at 20–25 days after sowing, the extension service's crown-root water given with the first urea. The FAO-56 stress line alone would skip it: at low winter ET the adjusted depletion fraction puts RAW near 0.7 TAW.
   - **Cutoff.** No policy irrigates in the last {{a:irrigation_cutoff_days_before_maturity|int}} days before maturity.
   - **From emergence.** Wheat loss and stress are counted from emergence.

## 3. Data

- **Pilot farm.** Jaranwala, Faisalabad: wheat, {{units.killas.total_acres|f2}} acres in two canal-colony squares with a hole in the middle. The daily FAO-56 reanalysis per 40 m patch comes from the v1 pipeline, driven by Sentinel-2 canopy, Sentinel-1 radar, SoilGrids soil and the actual and as-issued ECMWF weather (Open-Meteo).
- **Pilot week.** Issued Tuesday 10 March 2026 at 06:00, the v1 pilot date. {{pilot.weather.actual_rain_mm.d2|f1}} mm of rain fell on 12 March, against an issued forecast of {{pilot.weather.forecast_rain_mm.d2|f1}} mm; the joint samples gave a {{pilot.weather.p_rain_1mm.d2|pct}} chance of at least 1 mm that day.
- **Season.** Rabi 2025-26, decisions from 1 December 2025 to 8 April 2026. Sowing was dated 28 November 2025 and emergence 7 December from the Sentinel-2 green-up (D24, D35).
- **Observed irrigation.** The farmer's own irrigation dates, detected per patch from Sentinel-1 soil-moisture jumps by the v1 pipeline: about three events per patch over the season, the largest on 18 December (the crown-root water) and 24 March.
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
| B1 | the Punjab Agriculture Department calendar re-timed by crop stage for this sowing: 75 mm at 22, 78 and 106 days after sowing (crown root, booting, grain formation) |
| B2 | usual practice as a rule: when some patch's chance of depletion above RAW reaches 0.5, flood every unit with 75 mm head to tail |
| F | the farmer's observed practice: a 75 mm flood on each patch on each radar-detected irrigation date (D36) |
| B3 | the v1 rule (`prescribe_field`) on unit forecasts |
| B4 | the MILP on the forecast mean (one scenario) |
| B5 | EvenField: the stochastic MILP and the simulator's choice (section 2) |
| oracle | the MILP knowing the actual weather and the true state (a bound, not a plan) |

### 4.4 Accounting

Every plan is re-scored by the full simulator over the display samples, never by the surrogate. The scores are:
- wheat at risk: FAO-33, in maunds per acre and rupees;
- water applied, stored in the root zone, and lost;
- pump hours, diesel or kWh, energy cost and CO₂ ({{a:diesel_l_per_h|f1}} L/h at {{a:diesel_price_pkr_per_l|pkr}} per litre; {{a:diesel_kg_co2_per_l|f2}} kg CO₂ per litre);
- stress-days, the share of the farm above its stress line summed over days, counted only in units that are stressed;
- whether each unit was served before it stressed.

A unit is stressed on a day when at least {{a:unit_stress_area_share|pct}} of its area is above its stress line. That one flag drives stress-days, the days with no unit stressed, the chance of stress shown for each unit and whether a unit was served in time, so the four always agree. A unit counts as served when that is at least {{a:served_threshold|pct}} likely. Losses and stress-days are counted from emergence, so a policy is not charged for the bare soil before the crop is up.

### 4.5 The season replay

If every policy restarted each day from the satellite-estimated state, a policy that irrigated yesterday would look un-irrigated again today, because the satellites see what the farmer actually did. The replay is therefore an observation-anchored counterfactual (D05):
- **Truth.** Each policy keeps its own true soil state, simulated under the actual weather and the actual satellite canopy.
- **Planner's view.** Each morning the planner sees that truth plus the error the real network made that day, with the network's calibrated spread. It plans with the forecasts issued that day, and the first day of the plan is executed.
- **Check.** Driven by the farmer's radar-detected irrigation, the simulator reproduces the v1 reanalysis over the season to a mean absolute difference of {{replay.check.mean_abs_mm|f3}} mm (largest {{replay.check.max_abs_mm|f2}} mm) over {{replay.check.patch_days|int}} patch-days.

Main runs re-plan daily with {{a:scenarios_optimiser|int}} scenarios. The scenarios are:
- **S04:** the December–January Sentinel-2 scenes removed from the planner's record only (D32);
- **S08:** an 8-hour grid supply all season;
- **S10:** diesel 25 % dearer;
- **S11 and S12:** a weekly canal turn of 1.5 hours and of 12 hours. The main replay has no canal turn, so these add canal water rather than vary an assumption around its value.

The sensitivity runs use the main run's settings (daily re-planning, {{a:scenarios_optimiser|int}} scenarios) and are compared with the main run itself.

B2's trigger takes a maximum over about 112 patches of a sample frequency, so one sample can move a whole flood by a day. The comparison is therefore repeated at three more sampling seeds, with B2 and EvenField paired by seed, and B2 at ten more seeds (D37). The canal turn is off in the main replay; it enters only the pilot-week variants and scenarios S11 and S12.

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
- **Lighter or full.** In a forced comparison on the same supply, with the units ordered by their chance of stress, a full refill one unit at a time beat lighter irrigation first ({{pilot.full_refill.wheat_loss_maunds_per_acre|f3}} against {{pilot.lighter_first.wheat_loss_maunds_per_acre|f3}} maunds per acre for about the same water). This is a separate comparison, not the plan B5 issued.

The supply variants were each re-planned, with usual practice run on the same well:

{{table:pilot_variants}}

On the grid well (8 hours a day from 22:00) the MILP's plan won. It used {{pilot.grid.B5.water_applied_m3|int}} against {{pilot.grid.B2.water_applied_m3|int}} m³ and {{pilot.grid.B5.energy_cost_pkr|pkr}} against {{pilot.grid.B2.energy_cost_pkr|pkr}}, for {{pilot.grid.B5.wheat_loss_maunds_per_acre|f3}} against {{pilot.grid.B2.wheat_loss_maunds_per_acre|f3}} maunds per acre. With 8 pumping hours a day the well delivers well under half of a full flood ({{pilot.diesel.B2.water_applied_m3|int}} m³) in the week, whatever the plan.

**Decision value.**
- **EVPI, an upper bound.** {{pilot.evpi_pkr|pkr}} for the farm-week: the best plan evaluated on the optimiser's scenarios ({{pilot.rp_best_plan}}) minus the mean of the wait-and-see solutions, one per scenario knowing that scenario.
- **VSS, a lower bound.** {{pilot.vss_pkr|pkr}}: B4's deterministic plan against that best plan, on the same scenarios and objective.
- **Why bounds.** The stochastic MILP's solve ended with the status "{{pilot.milp_status}}", its plan {{pilot.milp_excess_pkr|pkr}} above the best evaluated plan on its own objective. That is one reason EvenField lets the full simulator choose among candidate plans (D29, D30).
- **In the simulator.** B4's expected loss is {{pilot.vss_wheat_maunds_per_acre|abs_f3}} maunds per acre {{pilot.vss_wheat_maunds_per_acre|lowerhigher}} than B5's. The surrogate {{pilot.surrogate_gap_maunds_per_acre|underover}}states the MILP plan's expected loss by {{pilot.surrogate_gap_maunds_per_acre|abs_f3}} maunds per acre.

![Pilot-week plans](assets/v2_fig_pilot_plan.png)

### 5.3 The season: a tenth less water, the soil kept closer to its stress line

{{table:policies}}

- **Against usual practice.** EvenField used {{season.b5_vs_b2.water_m3|int}} m³ ({{season.b5_vs_b2.water_pct|f1}} %) less water and {{season.b5_vs_b2.diesel_l|int}} L less diesel ({{season.b5_vs_b2.energy_pkr|pkr}}), and emitted {{season.b5_vs_b2.co2_kg|int}} kg less CO₂.
- **Where the water went.** Usual practice's drainage happens on its own flood days in December and January, when a 75 mm flood exceeds the small winter deficit: {{season.B2.deep_percolation_mm|f1}} mm of deep percolation over the season, against {{season.B5.deep_percolation_mm|f1}} mm for EvenField.
- **When the saving is made.** In December and January. In those months usual practice floods repeatedly, while EvenField gives the crown-root water and then waits for the stress line. EvenField waters more than usual practice in February and March, including a last watering before the irrigation cut-off (M16). The winter stress line sits deep because FAO-56 raises the depletion fraction at low crop ET (section 8).
- **Wheat.** EvenField keeps the soil closer to the stress line. No unit was stressed on {{season.b5_vs_b2.days_all_units_served_b5|pct}} of days, against {{season.b5_vs_b2.days_all_units_served_b2|pct}} for usual practice, and EvenField had {{season.b5_vs_b2.stress_days_avoided|abs_f1}} more stress-days ({{season.B5.stress_days|f1}} against {{season.B2.stress_days|f1}}, in field-days). The wheat difference in the main run ({{season.b5_vs_b2.wheat_maunds_per_acre|f3}} maunds per acre) is within sampling noise: {{season.seeds.b5_vs_b2.wheat_maunds_per_acre.min|f3}} to {{season.seeds.b5_vs_b2.wheat_maunds_per_acre.max|f3}} across four paired seeds. Usual practice alone ranges from {{season.seeds.B2.wheat_loss_maunds_per_acre.min|f3}} to {{season.seeds.B2.wheat_loss_maunds_per_acre.max|f3}} maunds per acre over {{season.seeds.n_b2|int}} seeds, because its trigger can move a flood by a day.
- **Net value.** {{season.b5_vs_b2.rupees_per_acre|pkr}} per acre in the main run (energy saved plus wheat value) and {{season.seeds.b5_vs_b2.rupees_per_acre.min|pkr}} to {{season.seeds.b5_vs_b2.rupees_per_acre.max|pkr}} across the paired seeds. The MILP's plan was issued on {{season.b5_chosen.milp|pct}} of days and the crown-root water on {{season.b5_chosen.crown_root|pct}}.
- **Against the farmer's observed practice (F).** On the farmer's radar-detected dates, each a 75 mm flood, F used {{season.F.water_m3|int}} m³, less than any planning policy. In the simulation it left the field above its stress line for {{season.F.stress_days|f1}} field-days and cost {{season.F.wheat_loss_maunds_per_acre|f2}} maunds per acre. Either radar missed waterings (one Sentinel-1 pass every six days) or the farmer applied more per watering. So F's water is a lower bound, and EvenField's margin over it ({{season.b5_vs_f.rupees_per_acre|pkr}} per acre, with {{season.b5_vs_f.water_m3|abs_int}} m³ {{season.b5_vs_f.water_m3|lessmore}} water) an upper bound.

Against the other policies, on the same value definition (positive favours EvenField):

| Against | Value (Rs/acre) | Water saved (m³) | Wheat protected (maunds/acre) |
|---|---:|---:|---:|
| F observed practice (upper bound) | {{season.b5_vs_f.rupees_per_acre|int}} | {{season.b5_vs_f.water_m3|int}} | {{season.b5_vs_f.wheat_maunds_per_acre|f3}} |
| B1 calendar | {{season.b5_vs_b1.rupees_per_acre|int}} | {{season.b5_vs_b1.water_m3|int}} | {{season.b5_vs_b1.wheat_maunds_per_acre|f3}} |
| B3 v1 rule | {{season.b5_vs_b3.rupees_per_acre|int}} | {{season.b5_vs_b3.water_m3|int}} | {{season.b5_vs_b3.wheat_maunds_per_acre|f3}} |
| B4 deterministic | {{season.b5_vs_b4.rupees_per_acre|int}} | {{season.b5_vs_b4.water_m3|int}} | {{season.b5_vs_b4.wheat_maunds_per_acre|f3}} |
| oracle | {{season.b5_vs_oracle.rupees_per_acre|int}} | {{season.b5_vs_oracle.water_m3|int}} | {{season.b5_vs_oracle.wheat_maunds_per_acre|f3}} |

The deterministic plan (B4) is {{season.b5_vs_b4.rupees_per_acre|abs_pkr}} per acre {{season.b5_vs_b4.rupees_per_acre|cheaperdearer}} than EvenField in total cost. EvenField protects {{season.b5_vs_b4.wheat_maunds_per_acre|f3}} maunds per acre more wheat and has {{season.b5_vs_b4.stress_days_avoided|f1}} fewer field stress-days, but uses {{season.b5_vs_b4.water_m3|abs_int}} m³ {{season.b5_vs_b4.water_m3|lessmore}} water. The two differ in two ways, though: B4 plans on the mean forecast and issues the MILP's plan as is, while EvenField plans against 100 scenarios and then lets the simulator choose among candidate plans. So this comparison does not isolate the value of planning against scenarios. The oracle's margin ({{season.b5_vs_oracle.rupees_per_acre|abs_pkr}} per acre) is what perfect knowledge of the weather and soil would add.

![Season replay](assets/v2_fig_season.png)

![Policy comparison](assets/v2_fig_policies.png)

### 5.4 Scenarios

{{table:scenarios}}

- **S04, no winter Sentinel-2.** Without the December–January scenes the planner's view of the soil is worse, so EvenField irrigates more ({{scenario.S04.b5_water_change_m3|int}} m³ more than in the main replay). Usual practice reads the field, not satellite images, so the outage leaves it as in the main replay, and EvenField's value against it falls to {{scenario.S04.b5_vs_b2.rupees_per_acre|pkr}} per acre, from {{season.b5_vs_b2.rupees_per_acre|pkr}}. Had usual practice planned from the same degraded view, it would have flooded {{scenario.S04.B2_blind.water_m3|int}} m³ instead of {{season.B2.water_m3|int}} m³; an earlier version of this table compared EvenField against that blind baseline, which credited EvenField with the baseline's extra water.
- **S08, 8-hour grid supply.** Neither policy can keep every unit's depletion below its stress line every day. EvenField protects {{scenario.S08.b5_vs_b2.wheat_maunds_per_acre|f3}} maunds per acre more wheat than usual practice by choosing which units to serve.
- **S10, dearer diesel.** Each litre saved is worth more, and the value rises to {{scenario.S10.b5_vs_b2.rupees_per_acre|pkr}} per acre.
- **S11 and S12, a weekly canal turn.** A 1.5-hour turn raises the value to {{scenario.S11.b5_vs_b2.rupees_per_acre|pkr}} per acre. With a 12-hour turn EvenField puts the free canal water where it is needed first: it uses {{scenario.S12.b5_water_change_m3|int}} m³ more water than in the main replay but pumps less, has no unit stressed on {{scenario.S12.b5_vs_b2.days_all_units_served_b5|pct}} of days (usual practice {{scenario.S12.b5_vs_b2.days_all_units_served_b2|pct}}), and its value rises to {{scenario.S12.b5_vs_b2.rupees_per_acre|pkr}} per acre.

### 5.5 Sensitivity

{{table:sensitivity}}

Each run is compared with the main run, {{sensitivity.base.rupees_per_acre|pkr}} per acre. The value stays positive at both ends of every range. It is most sensitive to the storage efficiency, then to the pump discharge:
- **Storage efficiency.** At a higher efficiency each of usual practice's fixed 75 mm floods exceeds the deficit more often, so more of it drains and the gap widens; at a lower efficiency every policy has to water more.
- **Pump discharge.** Diesel use is held at {{a:diesel_l_per_h|f1}} L/h for every discharge, so a smaller pump also burns more diesel per cubic metre. Most of this range is therefore energy cost, not the order of the units (D38).
- **Groundwater price.** The main run puts no price on the water itself, the bottom of the range, so both runs sit above it ({{sensitivity.groundwater_price_pkr_per_m3.low.rupees_per_acre|pkr}} and {{sensitivity.groundwater_price_pkr_per_m3.high.rupees_per_acre|pkr}}): a price on water makes EvenField pump less, and it saves diesel with the water.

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
- **Simulated truth.** The truth is the FAO-56 simulator driven by satellite canopy, validated against the reanalysis, not field measurements.
- **Yield response.** FAO-33's seasonal Ky weights every millimetre of deficit alike. The stage factors are lowest in the vegetative period and highest at flowering and yield formation, so the seasonal form overstates the cost of winter stress and understates it at heading and grain fill. A stage-weighted loss is the next refinement.
- **The winter stress line.** FAO-56 raises the depletion fraction when crop ET is low, which puts RAW near 0.7 TAW in December and January. The crown-root rule (D35) covers the most important consequence; capping p at crown root and booting would make every policy water earlier.
- **Field practice.**
  - The {{a:min_gross_mm_per_irrigation|f0}} mm minimum basin depth needs laser-levelled killas split into kiaras; unlevelled killas take 60–75 mm or more.
  - Short runs to the tail unit (one to five hours) barely wet the field channel, so a minimum run length would make plans easier to follow.
  - Storage efficiency is a fixed {{a:application_efficiency|f2}}, although light waterings below the deficit on levelled basins store more.
- **Supply.** The canal turn is an assumed weekly {{a:canal_turn_hours|f0}}-hour turn, off in the main replay; a warabandi share for 44 acres would be nearer 9–15 hours a week, with a winter closure. Scenarios S11 and S12 test turns of 1.5 and 12 hours. The grid window is a fixed 8 hours. Real schedules would replace both.
- **Observed practice.** F uses radar-detected irrigation dates; radar can miss events, so F's water is a lower bound and its stress an upper bound.
- **Stochastic against deterministic.** The value of planning against scenarios over the mean forecast was small over this season and is confounded with the simulator's choice among candidate plans. A test where forecast errors matter more (monsoon Kharif, sandy soils) would separate them.
- **Choosing k.** The number of irrigation units was fixed at four, not chosen by decision value.

## Appendix: registry keys in this paper

{{table:keys}}
