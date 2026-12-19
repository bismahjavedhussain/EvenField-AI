<!-- Rendered by scripts/render_docs.py from docs/v2/paper_template.md and results/registry.jsonl; edit the template, not this file. -->

# EvenField v2: hour-by-hour irrigation plans from joint probabilities, tested over a whole season

**Technical paper · EvenField AI · December 2026** · companion to the v1 paper ([TECHNICAL_PAPER.md](TECHNICAL_PAPER.md))

## Abstract

v1 forecast sub-field crop-water stress and prescribed a depth per zone. v2 turns that forecast into a plan a farmer can follow and measures what the plan is worth. Four things are new:
- **Probabilities from one joint sample set.** Weather, the initial soil-water state and soil properties are sampled jointly, rolled through the FAO-56 water balance, and coupled to the calibrated network forecasts by ensemble copula coupling (ECC). Every named probability (unit average stressed, any patch stressed, share of the field stressed, days until first stress) is a frequency over the same samples, so the numbers agree with each other.
- **Irrigation units made of killas.** The farm's 48 killas (the one-acre plots of the canal-colony grid) are grouped into four contiguous, balanced units.
- **An hour-by-hour plan.** A mixed-integer programme schedules one tube well and the weekly canal turn over 168 hours, in killas, hours per killa and clock times, for diesel, grid and solar wells. The full simulator then chooses between the MILP's plan and simpler queue plans.
- **A whole-season replay.** Rabi 2025-26 is replayed day by day (129 decision days) for every policy, from usual practice to an oracle that knows the weather, with three scenarios and a sensitivity analysis.

On the pilot farm, over the season and on a diesel well, EvenField used 14,976 m³ (21.8 %) less water than usual practice. It saved 309 L of diesel (Rs 96,932) and 827 kg of CO₂. It served every unit before its stress line on 100 % of days, against 96 %. It ran the soil closer to the stress line, at a cost of 0.046 maunds per acre of wheat (Rs 162 per acre). The net value was Rs 2,027 per acre. The value stayed positive in every scenario and at both ends of every assumption's range. In the pilot week itself, the plan EvenField chose used the same water as usual practice: its value that week was the order of the units, not savings.

## 1. What changed from v1

| | v1 | v2 |
|---|---|---|
| Decision unit | three zones from clustering | 48 killas in four contiguous irrigation units |
| Advice | depth and pump hours per zone | hour-by-hour plan per unit: killas, hours per killa, local clock times, canal turn |
| Probabilities | patch quantiles averaged per zone (perfect correlation assumed) | one joint sample set; every probability a frequency over it |
| Supply | daily capacity check | hourly supply for diesel, grid and solar wells and the canal turn |
| Evaluation | one pilot week | the pilot week plus a 129-day season replay, scenarios and sensitivity |
| Numbers | computed in scripts and the interface | every displayed number read from a results registry |

v1 is preserved unchanged at the tag `v1-final` ([RESTORE_V1.md](RESTORE_V1.md)).

## 2. Problem formulation

For each issue time the plan covers hours h = 0…167 (local time, UTC+5), plan days d = 0…7 and units u. Inputs are:
- the hourly pump discharge Q_h and canal flow C_h, which are zero outside the supply windows;
- unit areas A_u, the gross-depth cap d_max = 75 mm per unit per day, and the storage efficiency η = 0.60;
- per scenario s, the unit's daily crop ET, effective rain and initial depletion from the joint samples.

The binary variables x[u,h] and y[u,h] say whether the pump or the canal serves unit u in hour h; at most one unit takes each source in a given hour. The gross depth is g[u,d] = 1000 Σ_h∈d (x Q_h + y C_h) / A_u. The stored depth is r ≤ η g and r ≤ D, since water beyond the deficit is lost. The depletion follows D[u,d+1,s] ≥ D[u,d,s] + ETc − Peff − r.

Under FAO-56 the water-stress coefficient falls linearly from 1 at RAW to 0 at TAW. So with FAO-33's seasonal yield response (Ky = 1.15, Ym = 38.4 maunds per acre), the expected wheat loss is a weighted sum of the depletion above RAW, z ≥ D − RAW. The objective is that expected loss, priced at Rs 3,500 per maund, plus energy, an optional groundwater price and a switching cost of Rs 200 per pump start. It is solved with HiGHS through `scipy.optimize.milp`, with a 60 s limit and a 1 % gap.

Three practical additions were needed, each recorded in [DECISIONS.md](v2/DECISIONS.md):
1. **Stress groups (D30).** A unit is not uniform. Each unit's patches are split into three groups by their initial depletion relative to the unit mean, and the stress term is charged per group. Without them, the unit-average surrogate misjudged losses badly enough to leave a unit unserved.
2. **Terminal value (D26).** Water left in the root zone at the end of the week is credited at 80 % of the cost of pumping it later, tapering to zero over the three weeks before maturity. Without it the first solve under-irrigated, because water stored for next week counted for nothing.
3. **The simulator chooses (D30).** The MILP's plan competes with three queue plans on the same supply: a full refill in order of urgency, a refill of only the units that need water, and lighter irrigation first. The full simulator scores each candidate over the optimiser samples (expected wheat loss, energy, switching and terminal value), and the cheapest is issued. The minimum basin depth of 40 mm applies per killa in the action layer, which pours each unit's water head to tail (D25).

## 3. Data

- **Pilot farm.** Jaranwala, Faisalabad: wheat, 44.39 acres in two canal-colony squares with a hole in the middle. The daily FAO-56 reanalysis per 40 m patch comes from the v1 pipeline, driven by Sentinel-2 canopy, Sentinel-1 radar, SoilGrids soil and the actual and as-issued ECMWF weather (Open-Meteo).
- **Pilot week.** Issued Tuesday 10 March 2026 at 06:00, the v1 pilot date. 24.6 mm of rain fell on 12 March, against an issued forecast of 8.3 mm; the joint samples gave a 77 % chance of at least 1 mm that day.
- **Season.** Rabi 2025-26, decisions from 1 December 2025 to 8 April 2026. Sowing was dated 28 November 2025 from the Sentinel-2 green-up (D24).
- **Calibration and evaluation of the joint samples.** Training districts for the weather-error library, calibration districts for the copula correlations, and the two test districts never used in v1 training (Hafizabad, Sanghar) for the held-out comparison.
- **State estimates.** The replay uses the holdout-in-time network, trained before October 2025, so nothing from the replayed season leaks into the planner (D06). The pilot week uses the deployed four-model ensemble, as in v1.

## 4. Methods

### 4.1 Joint probabilities

Each joint sample combines four parts:
1. **Weather.** A seven-day trajectory drawn from a causal library of past (forecast, actual) pairs. ET₀ errors come as whole trajectories from the 40 nearest analogs. Rain is drawn per lead from analogs binned by forecast size, then reordered by the Schaake shuffle so that wet days cluster as they did in the analogs (D15). Purely additive rain errors gave a 100 % chance of rain on 12 March and were rejected.
2. **Initial depletion.** A Gaussian copula with a shared factor per unit and one for the farm, mapped through each patch's calibrated quantiles. The correlations were estimated out of sample in the calibration districts: ρ_unit = 0.54 and ρ_farm = 0.38 (D22).
3. **Soil.** TAW and the depletion fraction p drawn from their FAO-56 priors.
4. **Physics.** The FAO-56 dual-Kc balance rolled forward with and without each candidate plan. ECC then reorders the network's calibrated quantile samples at each patch and lead to follow the physics ranks, so the samples keep the network's calibration and the physics' dependence.

The display set has 400 samples and the optimiser uses 100. Property tests (`hypothesis`) check the identities that one sample set guarantees:
- a stressed patch is at least as likely as a stressed unit average;
- the expected stressed share equals the mean of the patch probabilities;
- the days-until-first-stress distribution is monotone;
- water the root zone keeps never raises a stress probability (D20).

### 4.2 Killas and irrigation units

The killa grid follows the canal-colony layout: 67.06 m × 60.35 m (40 × 36 karam), clipped to the farm, giving 48 killas (7 of them cut by the boundary). Units are built in three steps (D23):
1. connectivity-constrained Ward clustering on physical TAW, salinity indices, radar wetting uniformity and the v1 zone shares;
2. a balancing search that keeps every unit within 25 % of the mean area;
3. a smoothing pass.

At k = 4 the units are 11.92, 12.92, 10.82 and 8.74 acres, numbered head to tail from the inlet.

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
- pump hours, diesel or kWh, energy cost and CO₂ (2.1 L/h at Rs 314 per litre; 2.68 kg CO₂ per litre);
- field stress-days, the share of the field above its stress line summed over days;
- whether each unit was served before its stress day.

### 4.5 The season replay

If every policy restarted each day from the satellite-estimated state, a policy that irrigated yesterday would look un-irrigated again today, because the satellites see what the farmer actually did. The replay is therefore an observation-anchored counterfactual (D05):
- **Truth.** Each policy keeps its own true soil state, simulated under the actual weather and the actual satellite canopy.
- **Planner's view.** Each morning the planner sees that truth plus the error the real network made that day, with the network's calibrated spread. It plans with the forecasts issued that day, and the first day of the plan is executed.
- **Check.** Driven by the farmer's radar-detected irrigation, the simulator reproduces the v1 reanalysis over the season to a mean absolute difference of 0.003 mm (largest 0.08 mm) over 14,448 patch-days.

Main runs re-plan daily with 100 scenarios. The scenarios are:
- **S04:** the December–January Sentinel-2 scenes removed from the planner's record only (D32);
- **S08:** an 8-hour grid supply all season;
- **S10:** diesel 25 % dearer.

The sensitivity runs re-plan every second day with 50 scenarios, against a base run at the same settings (D31).

## 5. Results

### 5.1 Joint samples beat both simple couplings in unseen districts

On 10,656 chip-anchors in Hafizabad and Sanghar, scored against the FAO-56 reanalysis, ECC had the lowest energy score: 211.7 mm [189.0, 234.7], against 214.9 for independent patches and 225.5 for comonotone patches. It also had the lowest variogram score (p = 0.5). Paired differences, with 95 % bootstrap intervals:

| | Energy score | Variogram score |
|---|---|---|
| ECC − independent | −3.3 [−5.2, −1.4] | −13,843 [−17,900, −10,290] |
| ECC − comonotone | −13.8 [−16.5, −11.3] | −9,225 [−12,890, −5,326] |

The evaluation design was committed before scoring (`configs/v2/eval_coupling.yaml`).

![Held-out coupling comparison](assets/v2_fig_coupling.png)

### 5.2 The pilot week: the order of the units

On 10 March 2026 the forecast put most of the farm at or past its stress line before the rain on 12 March. Every irrigating policy floods some units late, because one 1-cusec well needs 135 hours to give the whole farm 75 mm. On the diesel well:

| Policy | Expected wheat loss (maunds/acre) | Water (m³) | Energy (Rs) | Field stress-days | Realised wheat loss (maunds/acre) |
|---|---:|---:|---:|---:|---:|
| B0 no irrigation | 1.086 | 0 | 0 | 3.90 | 0.593 |
| B1 calendar | 1.086 | 0 | 0 | 3.90 | 0.593 |
| B2 usual practice | 0.424 | 13,754 | 89,019 | 2.12 | 0.195 |
| B3 v1 rule | 0.428 | 13,754 | 89,019 | 2.05 | 0.213 |
| B4 deterministic plan | 0.415 | 16,606 | 107,482 | 1.74 | 0.219 |
| **B5 EvenField** | 0.416 | 13,754 | 89,019 | 2.08 | 0.195 |
| oracle (knows the weather and soil) | 0.479 | 10,392 | 67,259 | 2.54 | 0.201 |

- **Choice.** B5 issued a full refill in order of urgency (U1, U2, U4, U3) rather than head to tail. Its candidates' expected costs for the farm-week were: full refill Rs 252,021, refill of the units that need water Rs 252,021 (every unit needed it), lighter first Rs 256,368, the MILP without terminal value Rs 259,529, and the MILP Rs 273,797.
- **Expected.** The same water as usual practice, expected loss 0.416 against 0.424 maunds per acre, and 0.05 fewer field stress-days.
- **Realised.** Under the actual weather (24.6 mm on 12 March), both lose 0.195 maunds per acre.
- **Lighter or full.** A full refill one unit at a time beat lighter irrigation first (0.428 against 0.449 maunds per acre for about the same water).

The supply variants were each re-planned, with usual practice run on the same well:

| Well and canal | Usual practice: water (m³), energy (Rs), wheat at risk | EvenField: water (m³), energy (Rs), wheat at risk |
|---|---|---|
| diesel | 13,754 · Rs 89,019 · 0.424 | 13,754 · Rs 89,019 · 0.416 |
| diesel + canal turn | 13,754 · Rs 85,063 · 0.406 | 13,754 · Rs 85,063 · 0.400 |
| grid | 5,705 · Rs 15,401 · 0.828 | 4,890 · Rs 13,199 · 0.830 |
| grid + canal turn | 6,317 · Rs 15,401 · 0.781 | 6,317 · Rs 15,401 · 0.781 |
| solar | 4,798 · Rs 0 · 0.823 | 4,798 · Rs 0 · 0.820 |
| solar + canal turn | 5,409 · Rs 0 · 0.776 | 5,409 · Rs 0 · 0.775 |

On the grid well (8 hours a day from 22:00) the MILP's plan won. It used 4,890 against 5,705 m³ and Rs 13,199 against Rs 15,401, for 0.830 against 0.828 maunds per acre. With 8 pumping hours a day the well delivers well under half of a full flood (13,754 m³) in the week, whatever the plan.

**Decision value.**
- **EVPI.** Rs 39,336 for the farm-week: knowing the week's weather and soil in advance would be worth that much on B5's objective.
- **VSS.** On the MILP's surrogate objective, VSS is −Rs 31,973, negative because the issued plan was chosen by the simulator, not by the surrogate. Measured by the simulator, the deterministic and stochastic plans differ by −0.001 maunds per acre.
- **Surrogate accuracy.** The surrogate's expected loss differs from the simulator's by 0.011 maunds per acre.

![Pilot-week plans](assets/v2_fig_pilot_plan.png)

### 5.3 The season: a fifth less water, every unit served in time, a little more wheat at risk

| Policy | Water (m³) | Pump hours | Energy (Rs) | Wheat at risk (maunds/acre) | Field stress-days | Days every unit served | Deep percolation (mm) |
|---|---:|---:|---:|---:|---:|---:|---:|
| B0 no irrigation | 0 | 0 | 0 | 12.329 | 68.5 | 25 % | 0.0 |
| B1 calendar | 41,261 | 405 | 267,057 | 3.955 | 36.8 | 59 % | 9.1 |
| B2 usual practice | 68,769 | 675 | 445,095 | 0.058 | 2.1 | 96 % | 54.3 |
| B3 v1 rule | 61,637 | 605 | 398,937 | 0.061 | 1.5 | 98 % | 12.3 |
| B4 deterministic plan | 52,978 | 520 | 342,888 | 0.120 | 5.1 | 100 % | 4.1 |
| **B5 EvenField** | 53,793 | 528 | 348,163 | 0.104 | 4.4 | 100 % | 4.1 |
| oracle (knows the weather and soil) | 50,227 | 493 | 325,084 | 0.162 | 7.3 | 99 % | 2.8 |

- **Against usual practice.** EvenField used 14,976 m³ (21.8 %) less water, 309 L less diesel (Rs 96,932) and emitted 827 kg less CO₂.
- **Where the water went.** Usual practice refills every unit to field capacity, so later rain drains: 54.3 mm of deep percolation over the season, against 4.1 mm for EvenField.
- **The trade-off.** EvenField keeps the soil closer to the stress line. Its wheat at risk is 0.046 maunds per acre higher and it has 2.4 more field stress-days, though no unit's average crossed its stress line on any day (100 % against 96 %).
- **Net value.** Rs 2,027 per acre (energy saved plus wheat value), and the MILP's plan was issued on 80 % of days.

Against the other policies, on the same value definition (positive favours EvenField):

| Against | Value (Rs/acre) | Water saved (m³) | Wheat protected (maunds/acre) |
|---|---:|---:|---:|
| B1 calendar | 11,648 | −12,531 | 3.851 |
| B3 v1 rule | 997 | 7,845 | −0.043 |
| B4 deterministic | −62 | −815 | 0.016 |
| oracle | −318 | −3,566 | 0.058 |

The deterministic plan (B4) is Rs 62 per acre cheaper than EvenField in total cost: EvenField protects 0.016 maunds per acre more wheat and has 0.7 fewer field stress-days, while B4 spends less on diesel. Over this season, then, planning against 100 scenarios rather than the mean forecast did not raise the value; its benefit shows in wheat and stress-days. The oracle's margin (Rs 318 per acre) is what perfect knowledge of the weather and soil would add.

![Season replay](assets/v2_fig_season.png)

![Policy comparison](assets/v2_fig_policies.png)

### 5.4 Scenarios

| Scenario | Value (Rs/acre) | Water saved (m³) | Wheat protected (maunds/acre) | Every unit served: EvenField / usual practice |
|---|---:|---:|---:|---:|
| Main replay (diesel) | 2,027 | 14,976 | −0.046 | 100 % / 96 % |
| S04: No Sentinel-2 in December and January | 4,988 | 33,213 | 0.038 | 100 % / 95 % |
| S08: Grid supply 8 hours a day all season | 1,226 | 13,244 | 0.119 | 89 % / 79 % |
| S10: Diesel price up 25 % | 2,672 | 15,893 | −0.066 | 100 % / 96 % |

- **S04, no winter Sentinel-2.** Without the December–January scenes the planner is less certain, so EvenField irrigates more (9,271 m³ more than in the main replay). Usual practice, which triggers on the same uncertain state, floods far more. EvenField's value rises to Rs 4,988 per acre.
- **S08, 8-hour grid supply.** Neither policy can keep every unit above its stress line every day. EvenField protects 0.119 maunds per acre more wheat than usual practice by choosing which units to serve.
- **S10, dearer diesel.** Each litre saved is worth more, and the value rises to Rs 2,672 per acre.

### 5.5 Sensitivity

| Assumption | Low end | High end | Value at low (Rs/acre) | Value at high (Rs/acre) |
|---|---:|---:|---:|---:|
| Pump discharge (L/s) | 15 | 40 | 4,995 | 2,611 |
| Storage efficiency | 0.45 | 0.75 | 2,013 | 3,866 |
| Within-unit correlation | 0.5 | 0.95 | 2,446 | 2,276 |
| Expected yield (maunds/acre) | 33.9 | 45 | 2,090 | 1,906 |
| Canal turn (hours a week) | 1.5 | 12 | 2,647 | 6,619 |
| Groundwater price (Rs/m³) | 0 | 10 | 2,130 | 2,433 |

The base run at the same settings gives Rs 1,943 per acre. The value stays positive at both ends of every range. It is most sensitive to the canal turn (more free canal water widens the gap, because usual practice floods anyway) and to the pump discharge (a smaller pump makes the order of the units matter more).

![Sensitivity and scenarios](assets/v2_fig_sensitivity.png)

## 6. Assumptions

Every default lives in `configs/assumptions.yaml`, with its range, rationale and source; the sensitivity runs write their results back next to each assumption.

| Assumption | Value | Range | Source |
|---|---|---|---|
| `pump_discharge_lps` | 28.3 | 15–40 | docs/PROBLEM_AND_CLAIMS.md C41 (World Bank appraisal report; IWMI study) |
| `pump_engine_hp` | 16 | 12–20 | docs/PROBLEM_AND_CLAIMS.md C41, C43 |
| `diesel_l_per_h` | 2.1 | 1.5–2.5 | docs/PROBLEM_AND_CLAIMS.md C43 (IWMI study; World Bank appraisal report, Annex 10) |
| `lift_m` | 12.0 | 10–20 | docs/PROBLEM_AND_CLAIMS.md C44 |
| `wire_to_water_efficiency` | 0.35 | 0.25–0.5 | docs/PROBLEM_AND_CLAIMS.md C42 (Reinemann et al. 1993) |
| `fuel_to_water_efficiency` | 0.12 | 0.08–0.16 | docs/PROBLEM_AND_CLAIMS.md C42 (Reinemann et al. 1993) |
| `diesel_price_pkr_per_l` | 314.0 | 280–400 | docs/PROBLEM_AND_CLAIMS.md (OGRA notification) |
| `grid_tariff_pkr_per_kwh` | 28.9 | 25–45 | docs/PROBLEM_AND_CLAIMS.md (NEPRA decision, 11 Feb 2026) |
| `grid_fixed_pkr_per_kw_month` | 400.0 | 400–400 | docs/PROBLEM_AND_CLAIMS.md (NEPRA decision, 11 Feb 2026) |
| `diesel_kg_co2_per_l` | 2.68 | 2.6–2.75 | docs/PROBLEM_AND_CLAIMS.md C45 (IPCC 2006 Guidelines, Vol. 2 Ch. 1) |
| `grid_kg_co2_per_kwh` | 0.278 | 0.2–0.45 | docs/PROBLEM_AND_CLAIMS.md C45 (NEPRA IGCEP 2025-35) |
| `application_efficiency` | 0.6 | 0.45–0.75 | docs/PROBLEM_AND_CLAIMS.md C40 (FAO Irrigation Scheduling manual, Annex I, Table 8) |
| `max_gross_mm_per_day` | 75.0 | 60–100 | docs/PROBLEM_AND_CLAIMS.md C40 (Ahmad & Choi 2021) |
| `min_net_mm` | 10.0 | 5–20 | v1 design (src/evenfield/engine/prescription_engine.py, Policy) |
| `risk_threshold_cautious` | 0.2 | 0.1–0.3 | v1 design; RAW = p TAW from FAO-56 ch. 8 (docs/PROBLEM_AND_CLAIMS.md C39) |
| `risk_threshold_balanced` | 0.5 | 0.4–0.6 | v1 design; FAO-56 ch. 8 (docs/PROBLEM_AND_CLAIMS.md C39) |
| `risk_threshold_water_saving` | 0.8 | 0.7–0.9 | v1 design; FAO-56 ch. 8 (docs/PROBLEM_AND_CLAIMS.md C39) |
| `waterlog_ssm` | 0.8 | 0.7–0.9 | v1 design (src/evenfield/engine/prescription_engine.py, Policy) |
| `waterlog_dr_fraction` | 0.2 | 0.1–0.3 | v1 design (src/evenfield/engine/prescription_engine.py, Policy) |
| `grid_supply_hours_per_day` | 8 | 6–12 | assumption (v2 brief default) |
| `grid_window_start_hour` | 22 | 0–23 | assumption |
| `solar_reference_irradiance_w_m2` | 700 | 500–1000 | assumption |
| `solar_min_irradiance_w_m2` | 100 | 50–200 | assumption |
| `canal_turn_weekday` | Wednesday |  | assumption (v2 brief default); warabandi is a fixed 7-day rotation (docs/PROBLEM_AND_CLAIMS.md C46) |
| `canal_turn_start_hour` | 22 | 0–23 | assumption (v2 brief default) |
| `canal_turn_hours` | 3.0 | 1.5–12 | assumption (v2 brief default); docs/PROBLEM_AND_CLAIMS.md C46 (Bandaragoda 1998) |
| `canal_discharge_lps` | 56.6 | 28.3–113.3 | assumption; range as reported in the IIMI warabandi literature (quote not verified from the primary text) |
| `min_gross_mm_per_irrigation` | 40.0 | 30–60 | FAO Irrigation Water Management Training Manual 5, ch. 7 (https://www.fao.org/4/s8684e/s8684e08.htm) |
| `terminal_value_fraction` | 0.8 | 0.5–1 | assumption (v2 scheduler design, D26) |
| `switch_cost_pkr` | 200.0 | 0–1000 | assumption |
| `groundwater_price_pkr_per_m3` | 0.0 | 0–10 | assumption (v2 brief default) |
| `cvar_alpha` | 0.9 | 0.8–0.95 | assumption (v2 brief default) |
| `mip_rel_gap` | 0.01 | 0.001–0.05 | assumption |
| `solver_time_limit_s` | 60 | 10–300 | assumption (v2 brief default) |
| `expected_yield_maunds_per_acre` | 38.4 | 33.9–45 | Punjab Crop Reporting Service, district-wise wheat 2022-25 (https://agripunjab.gov.pk/system/files/Historical%20Data%20Wheat%20(Districtwise)%202022-25_0.pdf) |
| `wheat_price_pkr_per_maund` | 3500.0 | 3000–4500 | Profit by Pakistan Today, 20 Oct 2025 (https://profit.pakistantoday.com.pk/2025/10/20/federal-govt-approves-wheat-policy-2025-26-fixes-support-price-at-rs3500-per-40kg); Geo (https://www.geo.tv/latest/629497-govt-approves-wheat-policy-2025-26-sets-price-at-rs3500-per-40kg) |
| `ky_wheat_seasonal` | 1.15 | 1–1.32 | FAO Irrigation and Drainage Paper 66 (2012), ch. 2, Tables 1-2 (https://www.fao.org/4/i2800e/i2800e02.pdf) |
| `b1_irrigation_days_after_sowing` | 22, 85, 127 |  | Punjab Agriculture Department (Extension) fortnightly advice, as reported by pakera.pk (https://pakera.pk/wheat-first-irrigation-punjab-days-after-sowing-second-water-urea/); 3 x 75 mm recommended (docs/PROBLEM_AND_CLAIMS.md, Ahmad & Choi 2021) |
| `sowing_date` | 2025-11-28 |  | satellite phenology (outputs/phase1_report.json; configs/aoi/punjab_pilot_farm.geojson crop evidence) |
| `within_unit_correlation` | 0.54 | 0.5–0.95 | estimate, registry uq.rho_unit (scripts/eval_coupling.py) |
| `farm_correlation` | 0.38 | 0–0.8 | estimate, registry uq.rho_farm (scripts/eval_coupling.py) |
| `taw_prior` | fao56_table19 |  | FAO-56 Table 19 (src/evenfield/ingestion/soil.py); SoilGrids 2.0 texture |
| `taw_patch_noise_sd` | 0.05 | 0–0.15 | assumption |
| `p_table_wheat` | 0.55 | 0.5–0.6 | FAO-56 Table 22 (https://www.fao.org/4/x0490e/x0490e0e.htm) |
| `samples_display` | 400 | 200–1000 | assumption (v2 brief default) |
| `scenarios_optimiser` | 100 | 50–200 | assumption (v2 brief default) |
| `replay_cadence_days` | 1 | 1–2 | assumption (v2 brief default) |
| `killa_width_m` | 60.35 | 55–65 | Measurement of land in Punjab (https://en.wikipedia.org/wiki/Measurement_of_land_in_Punjab) |
| `killa_length_m` | 67.06 | 60–72 | Measurement of land in Punjab (https://en.wikipedia.org/wiki/Measurement_of_land_in_Punjab) |
| `irrigation_units_k` | 4 | 1–4 | assumption (docs/v2/DECISIONS.md D13) |
| `inlet_corner` | north |  | assumption |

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

| Registry key | Value | Unit | Run |
|---|---|---|---|
| `pilot.b5_candidates.diesel.full_refill` | 252,021 | PKR | pilot-week-facts-20261219T225058 |
| `pilot.b5_candidates.diesel.lighter_first` | 256,368 | PKR | pilot-week-facts-20261219T225058 |
| `pilot.b5_candidates.diesel.milp` | 273,797 | PKR | pilot-week-facts-20261219T225058 |
| `pilot.b5_candidates.diesel.milp_no_terminal` | 259,529 | PKR | pilot-week-facts-20261219T225058 |
| `pilot.b5_candidates.diesel.needed_units` | 252,021 | PKR | pilot-week-facts-20261219T225058 |
| `pilot.b5_vs_b2.stress_days_avoided` | 0.0452 |  | pilot-week-20261219T192018 |
| `pilot.diesel.B0.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T185503 |
| `pilot.diesel.B0.realised.wheat_loss_maunds_per_acre` | 0.5933 | maund/acre | pilot-week-20261219T185503 |
| `pilot.diesel.B0.stress_days` | 3.902 | d | pilot-week-20261219T185503 |
| `pilot.diesel.B0.water_applied_m3` | 0 | m3 | pilot-week-20261219T185503 |
| `pilot.diesel.B0.wheat_loss_maunds_per_acre` | 1.086 | maund/acre | pilot-week-20261219T185503 |
| `pilot.diesel.B1.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T192018 |
| `pilot.diesel.B1.realised.wheat_loss_maunds_per_acre` | 0.5933 | maund/acre | pilot-week-20261219T192018 |
| `pilot.diesel.B1.stress_days` | 3.902 | d | pilot-week-20261219T192018 |
| `pilot.diesel.B1.water_applied_m3` | 0 | m3 | pilot-week-20261219T192018 |
| `pilot.diesel.B1.wheat_loss_maunds_per_acre` | 1.086 | maund/acre | pilot-week-20261219T192018 |
| `pilot.diesel.B2.energy_cost_pkr` | 89,019 | PKR | pilot-week-20261219T185503 |
| `pilot.diesel.B2.pump_hours` | 135 | h | pilot-week-20261219T185503 |
| `pilot.diesel.B2.realised.wheat_loss_maunds_per_acre` | 0.195 | maund/acre | pilot-week-20261219T185503 |
| `pilot.diesel.B2.stress_days` | 2.123 | d | pilot-week-20261219T185503 |
| `pilot.diesel.B2.water_applied_m3` | 13,754 | m3 | pilot-week-20261219T185503 |
| `pilot.diesel.B2.wheat_loss_maunds_per_acre` | 0.4243 | maund/acre | pilot-week-20261219T185503 |
| `pilot.diesel.B3.energy_cost_pkr` | 89,019 | PKR | pilot-week-20261219T185503 |
| `pilot.diesel.B3.realised.wheat_loss_maunds_per_acre` | 0.2127 | maund/acre | pilot-week-20261219T185503 |
| `pilot.diesel.B3.stress_days` | 2.051 | d | pilot-week-20261219T185503 |
| `pilot.diesel.B3.water_applied_m3` | 13,754 | m3 | pilot-week-20261219T185503 |
| `pilot.diesel.B3.wheat_loss_maunds_per_acre` | 0.4278 | maund/acre | pilot-week-20261219T185503 |
| `pilot.diesel.B4.energy_cost_pkr` | 107,482 | PKR | pilot-week-20261219T192018 |
| `pilot.diesel.B4.realised.wheat_loss_maunds_per_acre` | 0.2193 | maund/acre | pilot-week-20261219T192018 |
| `pilot.diesel.B4.stress_days` | 1.74 | d | pilot-week-20261219T192018 |
| `pilot.diesel.B4.water_applied_m3` | 16,606 | m3 | pilot-week-20261219T192018 |
| `pilot.diesel.B4.wheat_loss_maunds_per_acre` | 0.4147 | maund/acre | pilot-week-20261219T192018 |
| `pilot.diesel.B5.energy_cost_pkr` | 89,019 | PKR | pilot-week-20261219T192018 |
| `pilot.diesel.B5.realised.wheat_loss_maunds_per_acre` | 0.1955 | maund/acre | pilot-week-20261219T192018 |
| `pilot.diesel.B5.stress_days` | 2.078 | d | pilot-week-20261219T192018 |
| `pilot.diesel.B5.water_applied_m3` | 13,754 | m3 | pilot-week-20261219T192018 |
| `pilot.diesel.B5.wheat_loss_maunds_per_acre` | 0.4158 | maund/acre | pilot-week-20261219T192018 |
| `pilot.diesel.oracle.energy_cost_pkr` | 67,259 | PKR | pilot-week-20261219T192018 |
| `pilot.diesel.oracle.realised.wheat_loss_maunds_per_acre` | 0.2006 | maund/acre | pilot-week-20261219T192018 |
| `pilot.diesel.oracle.stress_days` | 2.536 | d | pilot-week-20261219T192018 |
| `pilot.diesel.oracle.water_applied_m3` | 10,392 | m3 | pilot-week-20261219T192018 |
| `pilot.diesel.oracle.wheat_loss_maunds_per_acre` | 0.4786 | maund/acre | pilot-week-20261219T192018 |
| `pilot.diesel_with_canal.B2.energy_cost_pkr` | 85,063 | PKR | pilot-week-20261219T185503 |
| `pilot.diesel_with_canal.B2.water_applied_m3` | 13,754 | m3 | pilot-week-20261219T185503 |
| `pilot.diesel_with_canal.B2.wheat_loss_maunds_per_acre` | 0.4063 | maund/acre | pilot-week-20261219T185503 |
| `pilot.diesel_with_canal.B5.energy_cost_pkr` | 85,063 | PKR | pilot-week-20261219T192018 |
| `pilot.diesel_with_canal.B5.water_applied_m3` | 13,754 | m3 | pilot-week-20261219T192018 |
| `pilot.diesel_with_canal.B5.wheat_loss_maunds_per_acre` | 0.3999 | maund/acre | pilot-week-20261219T192018 |
| `pilot.evpi_pkr` | 39,336 | PKR | pilot-week-20261219T192018 |
| `pilot.full_refill.wheat_loss_maunds_per_acre` | 0.4278 | maund/acre | pilot-week-20261219T185503 |
| `pilot.grid.B2.energy_cost_pkr` | 15,401 | PKR | pilot-week-20261219T185503 |
| `pilot.grid.B2.water_applied_m3` | 5,705 | m3 | pilot-week-20261219T185503 |
| `pilot.grid.B2.wheat_loss_maunds_per_acre` | 0.8278 | maund/acre | pilot-week-20261219T185503 |
| `pilot.grid.B5.energy_cost_pkr` | 13,199 | PKR | pilot-week-20261219T192018 |
| `pilot.grid.B5.water_applied_m3` | 4,890 | m3 | pilot-week-20261219T192018 |
| `pilot.grid.B5.wheat_loss_maunds_per_acre` | 0.8303 | maund/acre | pilot-week-20261219T192018 |
| `pilot.grid_with_canal.B2.energy_cost_pkr` | 15,401 | PKR | pilot-week-20261219T185503 |
| `pilot.grid_with_canal.B2.water_applied_m3` | 6,317 | m3 | pilot-week-20261219T185503 |
| `pilot.grid_with_canal.B2.wheat_loss_maunds_per_acre` | 0.7808 | maund/acre | pilot-week-20261219T185503 |
| `pilot.grid_with_canal.B5.energy_cost_pkr` | 15,401 | PKR | pilot-week-20261219T185503 |
| `pilot.grid_with_canal.B5.water_applied_m3` | 6,317 | m3 | pilot-week-20261219T185503 |
| `pilot.grid_with_canal.B5.wheat_loss_maunds_per_acre` | 0.7808 | maund/acre | pilot-week-20261219T192018 |
| `pilot.lighter_first.wheat_loss_maunds_per_acre` | 0.4489 | maund/acre | pilot-week-20261219T185503 |
| `pilot.solar.B2.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T185503 |
| `pilot.solar.B2.water_applied_m3` | 4,798 | m3 | pilot-week-20261219T185503 |
| `pilot.solar.B2.wheat_loss_maunds_per_acre` | 0.8231 | maund/acre | pilot-week-20261219T185503 |
| `pilot.solar.B5.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T185503 |
| `pilot.solar.B5.water_applied_m3` | 4,798 | m3 | pilot-week-20261219T185503 |
| `pilot.solar.B5.wheat_loss_maunds_per_acre` | 0.82 | maund/acre | pilot-week-20261219T192018 |
| `pilot.solar_with_canal.B2.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T185503 |
| `pilot.solar_with_canal.B2.water_applied_m3` | 5,409 | m3 | pilot-week-20261219T185503 |
| `pilot.solar_with_canal.B2.wheat_loss_maunds_per_acre` | 0.7755 | maund/acre | pilot-week-20261219T185503 |
| `pilot.solar_with_canal.B5.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T185503 |
| `pilot.solar_with_canal.B5.water_applied_m3` | 5,409 | m3 | pilot-week-20261219T185503 |
| `pilot.solar_with_canal.B5.wheat_loss_maunds_per_acre` | 0.7752 | maund/acre | pilot-week-20261219T192018 |
| `pilot.surrogate_gap_maunds_per_acre` | 0.0108 | maund/acre | pilot-week-20261219T192018 |
| `pilot.vss_pkr` | -31,973 | PKR | pilot-week-20261219T192018 |
| `pilot.vss_wheat_maunds_per_acre` | -0.001 | maund/acre | pilot-week-20261219T192018 |
| `pilot.weather.actual_rain_mm.d2` | 24.6 | mm | pilot-week-facts-20261219T225058 |
| `pilot.weather.forecast_rain_mm.d2` | 8.3 | mm | pilot-week-facts-20261219T225058 |
| `pilot.weather.p_rain_1mm.d2` | 0.77 |  | pilot-week-20261219T192018 |
| `replay.check.max_abs_mm` | 0.084 | mm | verify-v2-20261219T225250 |
| `replay.check.mean_abs_mm` | 0.003 | mm | verify-v2-20261219T225250 |
| `replay.check.patch_days` | 14448 |  | verify-v2-20261219T225250 |
| `scenario.S04.b2_days_all_units_served` | 0.9535 |  | season-outputs-20261219T220726 |
| `scenario.S04.b5_days_all_units_served` | 1 |  | season-outputs-20261219T220726 |
| `scenario.S04.b5_vs_b2.rupees_per_acre` | 4,988 | PKR/acre | season-outputs-20261219T220726 |
| `scenario.S04.b5_vs_b2.water_m3` | 33,213 | m3 | season-outputs-20261219T220726 |
| `scenario.S04.b5_vs_b2.wheat_maunds_per_acre` | 0.0381 | maund/acre | season-outputs-20261219T220726 |
| `scenario.S04.b5_water_change_m3` | 9,271 |  | season-outputs-20261219T220726 |
| `scenario.S08.b2_days_all_units_served` | 0.7907 |  | season-outputs-20261219T220726 |
| `scenario.S08.b5_days_all_units_served` | 0.8915 |  | season-outputs-20261219T220726 |
| `scenario.S08.b5_vs_b2.rupees_per_acre` | 1,226 | PKR/acre | season-outputs-20261219T220726 |
| `scenario.S08.b5_vs_b2.water_m3` | 13,244 | m3 | season-outputs-20261219T220726 |
| `scenario.S08.b5_vs_b2.wheat_maunds_per_acre` | 0.1195 | maund/acre | season-outputs-20261219T220726 |
| `scenario.S10.b2_days_all_units_served` | 0.9612 |  | season-outputs-20261219T220726 |
| `scenario.S10.b5_days_all_units_served` | 1 |  | season-outputs-20261219T220726 |
| `scenario.S10.b5_vs_b2.rupees_per_acre` | 2,672 | PKR/acre | season-outputs-20261219T220726 |
| `scenario.S10.b5_vs_b2.water_m3` | 15,893 | m3 | season-outputs-20261219T220726 |
| `scenario.S10.b5_vs_b2.wheat_maunds_per_acre` | -0.0662 | maund/acre | season-outputs-20261219T220726 |
| `season.B0.days_all_units_served` | 0.2481 |  | season-outputs-20261219T220726 |
| `season.B0.deep_percolation_mm` | 0 | mm | season-outputs-20261219T220726 |
| `season.B0.energy_cost_pkr` | 0 | PKR | season-outputs-20261219T220726 |
| `season.B0.pump_hours` | 0 | h | season-outputs-20261219T220726 |
| `season.B0.stress_days` | 68.49 | d | season-outputs-20261219T220726 |
| `season.B0.water_m3` | 0 | m3 | season-outputs-20261219T220726 |
| `season.B0.wheat_loss_maunds_per_acre` | 12.33 | maund/acre | season-outputs-20261219T220726 |
| `season.B1.days_all_units_served` | 0.5891 |  | season-outputs-20261219T220726 |
| `season.B1.deep_percolation_mm` | 9.1 | mm | season-outputs-20261219T220726 |
| `season.B1.energy_cost_pkr` | 267,057 | PKR | season-outputs-20261219T220726 |
| `season.B1.pump_hours` | 405 | h | season-outputs-20261219T220726 |
| `season.B1.stress_days` | 36.78 | d | season-outputs-20261219T220726 |
| `season.B1.water_m3` | 41,261 | m3 | season-outputs-20261219T220726 |
| `season.B1.wheat_loss_maunds_per_acre` | 3.955 | maund/acre | season-outputs-20261219T220726 |
| `season.B2.days_all_units_served` | 0.9612 |  | season-outputs-20261219T220726 |
| `season.B2.deep_percolation_mm` | 54.3 | mm | season-outputs-20261219T220726 |
| `season.B2.energy_cost_pkr` | 445,095 | PKR | season-outputs-20261219T220726 |
| `season.B2.pump_hours` | 675 | h | season-outputs-20261219T220726 |
| `season.B2.stress_days` | 2.08 | d | season-outputs-20261219T220726 |
| `season.B2.water_m3` | 68,769 | m3 | season-outputs-20261219T220726 |
| `season.B2.wheat_loss_maunds_per_acre` | 0.0575 | maund/acre | season-outputs-20261219T220726 |
| `season.B3.days_all_units_served` | 0.9845 |  | season-outputs-20261219T220726 |
| `season.B3.deep_percolation_mm` | 12.3 | mm | season-outputs-20261219T220726 |
| `season.B3.energy_cost_pkr` | 398,937 | PKR | season-outputs-20261219T220726 |
| `season.B3.pump_hours` | 605 | h | season-outputs-20261219T220726 |
| `season.B3.stress_days` | 1.5 | d | season-outputs-20261219T220726 |
| `season.B3.water_m3` | 61,637 | m3 | season-outputs-20261219T220726 |
| `season.B3.wheat_loss_maunds_per_acre` | 0.0612 | maund/acre | season-outputs-20261219T220726 |
| `season.B4.days_all_units_served` | 1 |  | season-outputs-20261219T220726 |
| `season.B4.deep_percolation_mm` | 4.1 | mm | season-outputs-20261219T220726 |
| `season.B4.energy_cost_pkr` | 342,888 | PKR | season-outputs-20261219T220726 |
| `season.B4.pump_hours` | 520 | h | season-outputs-20261219T220726 |
| `season.B4.stress_days` | 5.143 | d | season-outputs-20261219T220726 |
| `season.B4.water_m3` | 52,978 | m3 | season-outputs-20261219T220726 |
| `season.B4.wheat_loss_maunds_per_acre` | 0.1202 | maund/acre | season-outputs-20261219T220726 |
| `season.B5.days_all_units_served` | 1 |  | season-outputs-20261219T220726 |
| `season.B5.deep_percolation_mm` | 4.1 | mm | season-outputs-20261219T220726 |
| `season.B5.energy_cost_pkr` | 348,163 | PKR | season-outputs-20261219T220726 |
| `season.B5.pump_hours` | 528 | h | season-outputs-20261219T220726 |
| `season.B5.stress_days` | 4.438 | d | season-outputs-20261219T220726 |
| `season.B5.water_m3` | 53,793 | m3 | season-outputs-20261219T220726 |
| `season.B5.wheat_loss_maunds_per_acre` | 0.1039 | maund/acre | season-outputs-20261219T220726 |
| `season.b5_chosen.milp` | 0.7984 |  | season-outputs-20261219T220726 |
| `season.b5_vs_b1.rupees_per_acre` | 11,648 | PKR/acre | season-outputs-20261219T223942 |
| `season.b5_vs_b1.water_m3` | -12,531 | m3 | season-outputs-20261219T223942 |
| `season.b5_vs_b1.wheat_maunds_per_acre` | 3.851 | maund/acre | season-outputs-20261219T223942 |
| `season.b5_vs_b2.co2_kg` | 827.3 | kg | season-outputs-20261219T220726 |
| `season.b5_vs_b2.days_all_units_served_b2` | 0.9612 |  | season-outputs-20261219T220726 |
| `season.b5_vs_b2.days_all_units_served_b5` | 1 |  | season-outputs-20261219T220726 |
| `season.b5_vs_b2.diesel_l` | 308.7 | L | season-outputs-20261219T220726 |
| `season.b5_vs_b2.energy_pkr` | 96,932 | PKR | season-outputs-20261219T220726 |
| `season.b5_vs_b2.rupees_per_acre` | 2,027 | PKR/acre | season-outputs-20261219T220726 |
| `season.b5_vs_b2.stress_days_avoided` | -2.358 | d | season-outputs-20261219T220726 |
| `season.b5_vs_b2.water_m3` | 14,976 | m3 | season-outputs-20261219T220726 |
| `season.b5_vs_b2.water_pct` | 21.78 | % | season-outputs-20261219T220726 |
| `season.b5_vs_b2.wheat_maunds_per_acre` | -0.0464 | maund/acre | season-outputs-20261219T220726 |
| `season.b5_vs_b2.wheat_pkr_per_acre` | -162 | PKR/acre | season-outputs-20261219T220726 |
| `season.b5_vs_b3.rupees_per_acre` | 997 | PKR/acre | season-outputs-20261219T223942 |
| `season.b5_vs_b3.water_m3` | 7,845 | m3 | season-outputs-20261219T223942 |
| `season.b5_vs_b3.wheat_maunds_per_acre` | -0.0427 | maund/acre | season-outputs-20261219T223942 |
| `season.b5_vs_b4.rupees_per_acre` | -62 | PKR/acre | season-outputs-20261219T223942 |
| `season.b5_vs_b4.stress_days_avoided` | 0.705 | d | season-outputs-20261219T223942 |
| `season.b5_vs_b4.water_m3` | -815 | m3 | season-outputs-20261219T223942 |
| `season.b5_vs_b4.wheat_maunds_per_acre` | 0.0163 | maund/acre | season-outputs-20261219T223942 |
| `season.b5_vs_oracle.rupees_per_acre` | -318 | PKR/acre | season-outputs-20261219T223942 |
| `season.b5_vs_oracle.water_m3` | -3,566 | m3 | season-outputs-20261219T223942 |
| `season.b5_vs_oracle.wheat_maunds_per_acre` | 0.058 | maund/acre | season-outputs-20261219T223942 |
| `season.n_days` | 129 | d | season-outputs-20261219T220726 |
| `season.oracle.days_all_units_served` | 0.9922 |  | season-outputs-20261219T220726 |
| `season.oracle.deep_percolation_mm` | 2.8 | mm | season-outputs-20261219T220726 |
| `season.oracle.energy_cost_pkr` | 325,084 | PKR | season-outputs-20261219T220726 |
| `season.oracle.pump_hours` | 493 | h | season-outputs-20261219T220726 |
| `season.oracle.stress_days` | 7.312 | d | season-outputs-20261219T220726 |
| `season.oracle.water_m3` | 50,227 | m3 | season-outputs-20261219T220726 |
| `season.oracle.wheat_loss_maunds_per_acre` | 0.1619 | maund/acre | season-outputs-20261219T220726 |
| `sensitivity.application_efficiency.high.rupees_per_acre` | 3,866 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.application_efficiency.low.rupees_per_acre` | 2,013 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.base.rupees_per_acre` | 1,943 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.canal_turn_hours.high.rupees_per_acre` | 6,619 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.canal_turn_hours.low.rupees_per_acre` | 2,647 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.expected_yield_maunds_per_acre.high.rupees_per_acre` | 1,906 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.expected_yield_maunds_per_acre.low.rupees_per_acre` | 2,090 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.groundwater_price_pkr_per_m3.high.rupees_per_acre` | 2,433 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.groundwater_price_pkr_per_m3.low.rupees_per_acre` | 2,130 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.pump_discharge_lps.high.rupees_per_acre` | 2,611 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.pump_discharge_lps.low.rupees_per_acre` | 4,995 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.within_unit_correlation.high.rupees_per_acre` | 2,276 | PKR/acre | season-outputs-20261219T220726 |
| `sensitivity.within_unit_correlation.low.rupees_per_acre` | 2,446 | PKR/acre | season-outputs-20261219T220726 |
| `units.k4.U1.acres` | 11.92 | acre | build-units |
| `units.k4.U2.acres` | 12.92 | acre | build-units |
| `units.k4.U3.acres` | 10.82 | acre | build-units |
| `units.k4.U4.acres` | 8.74 | acre | build-units |
| `units.killas.n` | 48 |  | build-units |
| `units.killas.partial` | 7 |  | build-units |
| `units.killas.total_acres` | 44.39 | acre | build-units |
| `uq.heldout.es.comonotone` | 225.5 | mm | eval-coupling-20261219T183131 |
| `uq.heldout.es.ecc` | 211.7 | mm | eval-coupling-20261219T183131 |
| `uq.heldout.es.independent` | 214.9 | mm | eval-coupling-20261219T183131 |
| `uq.heldout.es_diff.ecc_minus_comonotone` | -13.78 |  | eval-coupling-20261219T183131 |
| `uq.heldout.es_diff.ecc_minus_independent` | -3.263 |  | eval-coupling-20261219T183131 |
| `uq.heldout.n_chip_anchors` | 10656 |  | eval-coupling-20261219T183131 |
| `uq.heldout.vs_diff.ecc_minus_comonotone` | -9,225 |  | eval-coupling-20261219T183131 |
| `uq.heldout.vs_diff.ecc_minus_independent` | -13,843 |  | eval-coupling-20261219T183131 |
| `uq.rho_farm` | 0.3825 |  | eval-coupling-20261219T183131 |
| `uq.rho_unit` | 0.5355 |  | eval-coupling-20261219T183131 |
