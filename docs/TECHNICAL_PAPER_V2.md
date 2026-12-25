<!-- Rendered by scripts/render_docs.py from docs/v2/paper_template.md and results/registry.jsonl; edit the template, not this file. -->

# EvenField v2: hour-by-hour irrigation plans from joint probabilities, tested over a whole season

**Technical paper · EvenField AI · December 2026** · companion to the v1 paper ([TECHNICAL_PAPER.md](TECHNICAL_PAPER.md))

## Abstract

v1 forecast sub-field crop-water stress and prescribed a depth per zone. v2 turns that forecast into a plan a farmer can follow and measures what the plan is worth. Four things are new:
- **Probabilities from one joint sample set.** Weather, the initial soil-water state and soil properties are sampled jointly, rolled through the FAO-56 water balance, and coupled to the calibrated network forecasts by ensemble copula coupling (ECC). Every named probability (unit average stressed, any patch stressed, share of the field stressed, days until first stress) is a frequency over the same samples, so the numbers agree with each other.
- **Irrigation units made of killas.** The farm's 48 killas (the one-acre plots of the canal-colony grid) are grouped into four contiguous, balanced units.
- **An hour-by-hour plan.** A mixed-integer programme schedules one tube well and the weekly canal turn over 168 hours, in killas, hours per killa and clock times, for diesel, grid and solar wells. The full simulator then chooses between the MILP's plan and simpler queue plans.
- **A whole-season replay.** Rabi 2025-26 is replayed day by day (129 decision days) for every policy, from usual practice to an oracle that knows the weather, with five scenarios and a sensitivity analysis.

On the pilot farm, over the season and on a diesel well, EvenField used 6,724 m³ (9.8 %) less water than usual practice, a rule that floods every unit when any part of the field nears its stress line. It saved 139 L of diesel (Rs 43,520) and 371 kg of CO₂. It did so by keeping the soil closer to the stress line: counting a unit as stressed when at least 10 % of its area is above that line, EvenField had no unit stressed on 84 % of days, against 93 % for usual practice. The wheat difference is within sampling noise: across four paired sampling seeds it ranges from −0.019 to 0.018 maunds per acre, and the net value from Rs 870 to Rs 992 per acre. The farmer's own radar-detected irrigation used less water but, in the simulation, left the crop stressed. Against it EvenField used 20,285 m³ more water and protected 4.18 maunds per acre, an upper bound because radar can miss waterings. Against usual practice the value stayed positive in all five scenarios and at both ends of the five assumptions varied. In the pilot week, the plan EvenField chose used the same water as usual practice: its value that week was the order of the units.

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

Four practical additions were needed, each recorded in [DECISIONS.md](v2/DECISIONS.md):
1. **Stress groups (D30).** A unit is not uniform. Each unit's patches are split into three groups by their initial depletion relative to the unit mean, and the stress term is charged per group. Without them, the unit-average surrogate's expected loss differed markedly from the full simulator's.
2. **Terminal value (D26) and the end of the season (M16).** Water left in the root zone at the end of the week is credited at 80 % of the cost of pumping it later, tapering to zero over the three weeks before maturity. Without it the first solve under-irrigated, because water stored for next week counted for nothing. Once the week reaches the irrigation cut-off, no later plan can water, so the water left must carry the crop to maturity: the days from the end of the week to maturity are then scored like the days inside it (with no rain and the last day's crop ET), and the replacement credit is dropped. Without this the planner could not see the dry days after its horizon, and on a fast-drying farm it went into the cut-off with the soil half empty ([docs/farms/DECISIONS.md](farms/DECISIONS.md), M16).
3. **The simulator chooses (D30).** The MILP's plan competes with three queue plans on the same supply: a full refill in order of urgency, a refill of only the units that need water, and lighter irrigation first. The full simulator scores each candidate over the optimiser samples (expected wheat loss, energy, switching, terminal value and, after the cut-off, the loss to maturity), and the cheapest is issued. The minimum basin depth of 40 mm applies per killa in the action layer, which pours each unit's water head to tail (D25).
4. **Agronomic rules (D35), added after the agronomy review.**
   - **Crown-root water.** Every planning policy gives a unit that has not been watered since emergence a light water of 50 mm at 20–25 days after sowing, the extension service's crown-root water given with the first urea. The FAO-56 stress line alone would skip it: at low winter ET the adjusted depletion fraction puts RAW near 0.7 TAW.
   - **Cutoff.** No policy irrigates in the last 14 days before maturity.
   - **From emergence.** Wheat loss and stress are counted from emergence.

## 3. Data

- **Pilot farm.** Jaranwala, Faisalabad: wheat, 44.39 acres in two canal-colony squares with a hole in the middle. The daily FAO-56 reanalysis per 40 m patch comes from the v1 pipeline, driven by Sentinel-2 canopy, Sentinel-1 radar, SoilGrids soil and the actual and as-issued ECMWF weather (Open-Meteo).
- **Pilot week.** Issued Tuesday 10 March 2026 at 06:00, the v1 pilot date. 24.6 mm of rain fell on 12 March, against an issued forecast of 8.3 mm; the joint samples gave a 77 % chance of at least 1 mm that day.
- **Season.** Rabi 2025-26, decisions from 1 December 2025 to 8 April 2026. Sowing was dated 28 November 2025 and emergence 7 December from the Sentinel-2 green-up (D24, D35).
- **Observed irrigation.** The farmer's own irrigation dates, detected per patch from Sentinel-1 soil-moisture jumps by the v1 pipeline: about three events per patch over the season, the largest on 18 December (the crown-root water) and 24 March.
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
- pump hours, diesel or kWh, energy cost and CO₂ (2.1 L/h at Rs 314 per litre; 2.68 kg CO₂ per litre);
- stress-days, the share of the farm above its stress line summed over days, counted only in units that are stressed;
- whether each unit was served before it stressed.

A unit is stressed on a day when at least 10 % of its area is above its stress line. That one flag drives stress-days, the days with no unit stressed, the chance of stress shown for each unit and whether a unit was served in time, so the four always agree. A unit counts as served when that is at least 50 % likely. Losses and stress-days are counted from emergence, so a policy is not charged for the bare soil before the crop is up.

### 4.5 The season replay

If every policy restarted each day from the satellite-estimated state, a policy that irrigated yesterday would look un-irrigated again today, because the satellites see what the farmer actually did. The replay is therefore an observation-anchored counterfactual (D05):
- **Truth.** Each policy keeps its own true soil state, simulated under the actual weather and the actual satellite canopy.
- **Planner's view.** Each morning the planner sees that truth plus the error the real network made that day, with the network's calibrated spread. It plans with the forecasts issued that day, and the first day of the plan is executed.
- **Check.** Driven by the farmer's radar-detected irrigation, the simulator reproduces the v1 reanalysis over the season to a mean absolute difference of 0.003 mm (largest 0.04 mm) over 14,336 patch-days.

Main runs re-plan daily with 100 scenarios. The scenarios are:
- **S04:** the December–January Sentinel-2 scenes removed from the planner's record only (D32);
- **S08:** an 8-hour grid supply all season;
- **S10:** diesel 25 % dearer;
- **S11 and S12:** a weekly canal turn of 1.5 hours and of 12 hours. The main replay has no canal turn, so these add canal water rather than vary an assumption around its value.

The sensitivity runs use the main run's settings (daily re-planning, 100 scenarios) and are compared with the main run itself.

B2's trigger takes a maximum over about 112 patches of a sample frequency, so one sample can move a whole flood by a day. The comparison is therefore repeated at three more sampling seeds, with B2 and EvenField paired by seed, and B2 at ten more seeds (D37). The canal turn is off in the main replay; it enters only the pilot-week variants and scenarios S11 and S12.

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
| B0 no irrigation | 1.103 | 0 | 0 | 3.90 | 0.602 |
| B1 calendar | 0.894 | 7,947 | 51,433 | 3.31 | 0.475 |
| B2 usual practice | 0.431 | 13,754 | 89,019 | 2.08 | 0.198 |
| B3 v1 rule | 0.434 | 13,754 | 89,019 | 2.00 | 0.216 |
| B4 deterministic plan | 0.413 | 16,301 | 105,504 | 1.87 | 0.204 |
| **B5 EvenField** | 0.422 | 13,754 | 89,019 | 2.03 | 0.198 |
| oracle (knows the weather and soil) | 0.491 | 10,290 | 66,599 | 2.58 | 0.195 |

- **Choice.** B5 issued a full refill in order of urgency (U1, U2, U4, U3) rather than head to tail. Its candidates' expected costs for the farm-week were: full refill Rs 252,909, refill of the units that need water Rs 252,909 (every unit needed it), lighter first Rs 257,302, the MILP without terminal value Rs 259,724, and the MILP Rs 255,271.
- **Expected.** The same water as usual practice, expected loss 0.422 against 0.431 maunds per acre, and 0.05 fewer field stress-days.
- **Realised.** Under the actual weather (24.6 mm on 12 March), both lose 0.198 maunds per acre.
- **Lighter or full.** In a forced comparison on the same supply, with the units ordered by their chance of stress, a full refill one unit at a time beat lighter irrigation first (0.431 against 0.444 maunds per acre for about the same water). This is a separate comparison, not the plan B5 issued.

The supply variants were each re-planned, with usual practice run on the same well:

| Well and canal | Usual practice: water (m³), energy (Rs), wheat at risk | EvenField: water (m³), energy (Rs), wheat at risk |
|---|---|---|
| diesel | 13,754 · Rs 89,019 · 0.431 | 13,754 · Rs 89,019 · 0.422 |
| diesel + canal turn | 13,754 · Rs 85,063 · 0.412 | 13,754 · Rs 85,063 · 0.406 |
| grid | 5,705 · Rs 15,401 · 0.840 | 5,094 · Rs 13,751 · 0.841 |
| grid + canal turn | 6,317 · Rs 15,401 · 0.792 | 6,317 · Rs 15,401 · 0.792 |
| solar | 4,798 · Rs 0 · 0.835 | 4,798 · Rs 0 · 0.832 |
| solar + canal turn | 5,409 · Rs 0 · 0.787 | 5,409 · Rs 0 · 0.787 |

On the grid well (8 hours a day from 22:00) the MILP's plan won. It used 5,094 against 5,705 m³ and Rs 13,751 against Rs 15,401, for 0.841 against 0.840 maunds per acre. With 8 pumping hours a day the well delivers well under half of a full flood (13,754 m³) in the week, whatever the plan.

**Decision value.**
- **EVPI, an upper bound.** Rs 6,054 for the farm-week: the best plan evaluated on the optimiser's scenarios (B4) minus the mean of the wait-and-see solutions, one per scenario knowing that scenario.
- **VSS, a lower bound.** Rs 0: B4's deterministic plan against that best plan, on the same scenarios and objective.
- **Why bounds.** The stochastic MILP's solve ended with the status "time or iteration limit (best solution found)", its plan Rs 570 above the best evaluated plan on its own objective. That is one reason EvenField lets the full simulator choose among candidate plans (D29, D30).
- **In the simulator.** B4's expected loss is 0.009 maunds per acre lower than B5's. The surrogate understates the MILP plan's expected loss by 0.043 maunds per acre.

![Pilot-week plans](assets/v2_fig_pilot_plan.png)

### 5.3 The season: a tenth less water, the soil kept closer to its stress line

| Policy | Water (m³) | Pump hours | Energy (Rs) | Wheat at risk (maunds/acre) | Field stress-days | Days with no unit stressed | Deep percolation (mm) |
|---|---:|---:|---:|---:|---:|---:|---:|
| B0 no irrigation | 0 | 0 | 0 | 12.439 | 65.0 | 18 % | 0.0 |
| B1 calendar | 41,261 | 405 | 267,057 | 1.164 | 20.9 | 60 % | 9.1 |
| B2 usual practice | 68,769 | 675 | 445,095 | 0.015 | 0.8 | 93 % | 54.3 |
| F observed practice (radar-detected dates) | 41,760 | 410 | 270,288 | 4.204 | 33.7 | 27 % | 32.7 |
| B3 v1 rule | 57,053 | 560 | 369,264 | 0.070 | 1.8 | 88 % | 14.2 |
| B4 deterministic plan | 60,517 | 594 | 391,684 | 0.031 | 1.3 | 84 % | 7.9 |
| **B5 EvenField** | 62,045 | 609 | 401,575 | 0.024 | 1.0 | 84 % | 9.8 |
| oracle (knows the weather and soil) | 62,045 | 609 | 401,575 | 0.061 | 2.0 | 81 % | 6.5 |

- **Against usual practice.** EvenField used 6,724 m³ (9.8 %) less water and 139 L less diesel (Rs 43,520), and emitted 371 kg less CO₂.
- **Where the water went.** Usual practice's drainage happens on its own flood days in December and January, when a 75 mm flood exceeds the small winter deficit: 54.3 mm of deep percolation over the season, against 9.8 mm for EvenField.
- **When the saving is made.** In December and January. In those months usual practice floods repeatedly, while EvenField gives the crown-root water and then waits for the stress line. EvenField waters more than usual practice in February and March, including a last watering before the irrigation cut-off (M16). The winter stress line sits deep because FAO-56 raises the depletion fraction at low crop ET (section 8).
- **Wheat.** EvenField keeps the soil closer to the stress line. No unit was stressed on 84 % of days, against 93 % for usual practice, and EvenField had 0.2 more stress-days (1.0 against 0.8, in field-days). The wheat difference in the main run (−0.009 maunds per acre) is within sampling noise: −0.019 to 0.018 across four paired seeds. Usual practice alone ranges from 0.013 to 0.039 maunds per acre over 11 seeds, because its trigger can move a flood by a day.
- **Net value.** Rs 951 per acre in the main run (energy saved plus wheat value) and Rs 870 to Rs 992 across the paired seeds. The MILP's plan was issued on 83 % of days and the crown-root water on 3 %.
- **Against the farmer's observed practice (F).** On the farmer's radar-detected dates, each a 75 mm flood, F used 41,760 m³, less than any planning policy. In the simulation it left the field above its stress line for 33.7 field-days and cost 4.20 maunds per acre. Either radar missed waterings (one Sentinel-1 pass every six days) or the farmer applied more per watering. So F's water is a lower bound, and EvenField's margin over it (Rs 11,664 per acre, with 20,285 m³ more water) an upper bound.

Against the other policies, on the same value definition (positive favours EvenField):

| Against | Value (Rs/acre) | Water saved (m³) | Wheat protected (maunds/acre) |
|---|---:|---:|---:|
| F observed practice (upper bound) | 11,664 | −20,285 | 4.180 |
| B1 calendar | 954 | −20,784 | 1.141 |
| B3 v1 rule | −569 | −4,992 | 0.046 |
| B4 deterministic | −198 | −1,528 | 0.007 |
| oracle | 131 | 0 | 0.037 |

The deterministic plan (B4) is Rs 198 per acre cheaper than EvenField in total cost. EvenField protects 0.007 maunds per acre more wheat and has 0.3 fewer field stress-days, but uses 1,528 m³ more water. The two differ in two ways, though: B4 plans on the mean forecast and issues the MILP's plan as is, while EvenField plans against 100 scenarios and then lets the simulator choose among candidate plans. So this comparison does not isolate the value of planning against scenarios. The oracle's margin (Rs 131 per acre) is what perfect knowledge of the weather and soil would add.

![Season replay](assets/v2_fig_season.png)

![Policy comparison](assets/v2_fig_policies.png)

### 5.4 Scenarios

| Scenario | Value (Rs/acre) | Water saved (m³) | Wheat protected (maunds/acre) | Days with no unit stressed: EvenField / usual practice |
|---|---:|---:|---:|---:|
| Main replay (diesel) | 951 | 6,724 | −0.009 | 84 % / 93 % |
| S04: No Sentinel-2 in December and January | 525 | 3,464 | 0.005 | 91 % / 93 % |
| S08: Grid supply 8 hours a day all season | 1,004 | 7,437 | 0.157 | 56 % / 68 % |
| S10: Diesel price up 25 % | 1,444 | 8,150 | −0.013 | 83 % / 93 % |
| S11: A weekly canal turn of 1.5 hours | 1,461 | 5,909 | −0.008 | 91 % / 93 % |
| S12: A weekly canal turn of 12 hours | 5,178 | 102 | 0.029 | 95 % / 93 % |

- **S04, no winter Sentinel-2.** Without the December–January scenes the planner's view of the soil is worse, so EvenField irrigates more (3,260 m³ more than in the main replay). Usual practice reads the field, not satellite images, so the outage leaves it as in the main replay, and EvenField's value against it falls to Rs 525 per acre, from Rs 951. Had usual practice planned from the same degraded view, it would have flooded 89,858 m³ instead of 68,769 m³; an earlier version of this table compared EvenField against that blind baseline, which credited EvenField with the baseline's extra water.
- **S08, 8-hour grid supply.** Neither policy can keep every unit's depletion below its stress line every day. EvenField protects 0.157 maunds per acre more wheat than usual practice by choosing which units to serve.
- **S10, dearer diesel.** Each litre saved is worth more, and the value rises to Rs 1,444 per acre.
- **S11 and S12, a weekly canal turn.** A 1.5-hour turn raises the value to Rs 1,461 per acre. With a 12-hour turn EvenField puts the free canal water where it is needed first: it uses 6,622 m³ more water than in the main replay but pumps less, has no unit stressed on 95 % of days (usual practice 93 %), and its value rises to Rs 5,178 per acre.

### 5.5 Sensitivity

| Assumption | Low end | High end | Value at low (Rs/acre) | Value at high (Rs/acre) |
|---|---:|---:|---:|---:|
| Pump discharge (L/s) | 15 | 40 | 1,536 | 341 |
| Storage efficiency | 0.45 | 0.75 | 773 | 2,382 |
| Within-unit correlation | 0.5 | 0.95 | 1,002 | 810 |
| Expected yield (maunds/acre) | 33.9 | 45 | 957 | 807 |
| Groundwater price (Rs/m³) | 2.5 | 10 | 1,386 | 1,975 |

Each run is compared with the main run, Rs 951 per acre. The value stays positive at both ends of every range. It is most sensitive to the storage efficiency, then to the pump discharge:
- **Storage efficiency.** At a higher efficiency each of usual practice's fixed 75 mm floods exceeds the deficit more often, so more of it drains and the gap widens; at a lower efficiency every policy has to water more.
- **Pump discharge.** Diesel use is held at 2.1 L/h for every discharge, so a smaller pump also burns more diesel per cubic metre. Most of this range is therefore energy cost, not the order of the units (D38).
- **Groundwater price.** The main run puts no price on the water itself, the bottom of the range, so both runs sit above it (Rs 1,386 and Rs 1,975): a price on water makes EvenField pump less, and it saves diesel with the water.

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
| `b1_irrigation_days_after_sowing` | 22, 78, 106 |  | Punjab Agriculture Department (Extension) fortnightly advice, as reported by pakera.pk (https://pakera.pk/wheat-first-irrigation-punjab-days-after-sowing-second-water-urea/); 3 x 75 mm recommended (docs/PROBLEM_AND_CLAIMS.md, Ahmad & Choi 2021) |
| `sowing_date` | 2025-11-28 |  | satellite phenology (outputs/phase1_report.json; configs/aoi/punjab_pilot_farm.geojson crop evidence) |
| `emergence_date` | 2025-12-07 |  | satellite phenology (outputs/phase1_report.json) |
| `crown_root_days_after_sowing` | 20, 25 | 18–30 | Punjab Agriculture Department (Extension) advice, as for b1_irrigation_days_after_sowing |
| `crown_root_gross_mm` | 50.0 | 40–75 | assumption (agronomy review) |
| `irrigation_cutoff_days_before_maturity` | 14 | 10–21 | agronomy review; common extension advice to stop irrigation at hard dough |
| `unit_stress_area_share` | 0.1 | 0.05–0.25 | assumption (docs/ui/RESULTS_REVIEW.md, Part 3, item 1; docs/farms/DECISIONS.md M02) |
| `served_threshold` | 0.5 | 0.5–0.8 | assumption (docs/ui/RESULTS_REVIEW.md, Part 3, item 5; docs/farms/DECISIONS.md M05) |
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
- **Simulated truth.** The truth is the FAO-56 simulator driven by satellite canopy, validated against the reanalysis, not field measurements.
- **Yield response.** FAO-33's seasonal Ky weights every millimetre of deficit alike. The stage factors are lowest in the vegetative period and highest at flowering and yield formation, so the seasonal form overstates the cost of winter stress and understates it at heading and grain fill. A stage-weighted loss is the next refinement.
- **The winter stress line.** FAO-56 raises the depletion fraction when crop ET is low, which puts RAW near 0.7 TAW in December and January. The crown-root rule (D35) covers the most important consequence; capping p at crown root and booting would make every policy water earlier.
- **Field practice.**
  - The 40 mm minimum basin depth needs laser-levelled killas split into kiaras; unlevelled killas take 60–75 mm or more.
  - Short runs to the tail unit (one to five hours) barely wet the field channel, so a minimum run length would make plans easier to follow.
  - Storage efficiency is a fixed 0.60, although light waterings below the deficit on levelled basins store more.
- **Supply.** The canal turn is an assumed weekly 3-hour turn, off in the main replay; a warabandi share for 44 acres would be nearer 9–15 hours a week, with a winter closure. Scenarios S11 and S12 test turns of 1.5 and 12 hours. The grid window is a fixed 8 hours. Real schedules would replace both.
- **Observed practice.** F uses radar-detected irrigation dates; radar can miss events, so F's water is a lower bound and its stress an upper bound.
- **Stochastic against deterministic.** The value of planning against scenarios over the mean forecast was small over this season and is confounded with the simulator's choice among candidate plans. A test where forecast errors matter more (monsoon Kharif, sandy soils) would separate them.
- **Choosing k.** The number of irrigation units was fixed at four, not chosen by decision value.

## Appendix: registry keys in this paper

| Registry key | Value | Unit | Run |
|---|---|---|---|
| `pilot.b5_candidates.diesel.full_refill` | 252,909 | PKR | pilot-week-20261219T234343 |
| `pilot.b5_candidates.diesel.lighter_first` | 257,302 | PKR | pilot-week-20261219T234343 |
| `pilot.b5_candidates.diesel.milp` | 255,271 | PKR | pilot-week-20261222T060925 |
| `pilot.b5_candidates.diesel.milp_no_terminal` | 259,724 | PKR | pilot-week-20261219T234343 |
| `pilot.b5_candidates.diesel.needed_units` | 252,909 | PKR | pilot-week-20261219T234343 |
| `pilot.b5_vs_b2.stress_days_avoided` | 0.0506 |  | pilot-week-20261222T060925 |
| `pilot.diesel.B0.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T185503 |
| `pilot.diesel.B0.realised.wheat_loss_maunds_per_acre` | 0.6021 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B0.stress_days` | 3.898 | d | pilot-week-20261222T060925 |
| `pilot.diesel.B0.water_applied_m3` | 0 | m3 | pilot-week-20261219T185503 |
| `pilot.diesel.B0.wheat_loss_maunds_per_acre` | 1.103 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B1.energy_cost_pkr` | 51,433 | PKR | pilot-week-20261219T234343 |
| `pilot.diesel.B1.realised.wheat_loss_maunds_per_acre` | 0.4746 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B1.stress_days` | 3.306 | d | pilot-week-20261222T060925 |
| `pilot.diesel.B1.water_applied_m3` | 7,947 | m3 | pilot-week-20261219T234343 |
| `pilot.diesel.B1.wheat_loss_maunds_per_acre` | 0.8936 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B2.energy_cost_pkr` | 89,019 | PKR | pilot-week-20261219T185503 |
| `pilot.diesel.B2.pump_hours` | 135 | h | pilot-week-20261219T185503 |
| `pilot.diesel.B2.realised.wheat_loss_maunds_per_acre` | 0.1979 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B2.stress_days` | 2.083 | d | pilot-week-20261222T060925 |
| `pilot.diesel.B2.water_applied_m3` | 13,754 | m3 | pilot-week-20261219T185503 |
| `pilot.diesel.B2.wheat_loss_maunds_per_acre` | 0.4307 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B3.energy_cost_pkr` | 89,019 | PKR | pilot-week-20261219T185503 |
| `pilot.diesel.B3.realised.wheat_loss_maunds_per_acre` | 0.2158 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B3.stress_days` | 2.002 | d | pilot-week-20261222T060925 |
| `pilot.diesel.B3.water_applied_m3` | 13,754 | m3 | pilot-week-20261219T185503 |
| `pilot.diesel.B3.wheat_loss_maunds_per_acre` | 0.4342 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B4.energy_cost_pkr` | 105,504 | PKR | pilot-week-20261219T234343 |
| `pilot.diesel.B4.realised.wheat_loss_maunds_per_acre` | 0.2035 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B4.stress_days` | 1.867 | d | pilot-week-20261222T060925 |
| `pilot.diesel.B4.water_applied_m3` | 16,301 | m3 | pilot-week-20261219T234343 |
| `pilot.diesel.B4.wheat_loss_maunds_per_acre` | 0.4135 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B5.energy_cost_pkr` | 89,019 | PKR | pilot-week-20261219T192018 |
| `pilot.diesel.B5.realised.wheat_loss_maunds_per_acre` | 0.1984 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.B5.stress_days` | 2.032 | d | pilot-week-20261222T060925 |
| `pilot.diesel.B5.water_applied_m3` | 13,754 | m3 | pilot-week-20261219T192018 |
| `pilot.diesel.B5.wheat_loss_maunds_per_acre` | 0.422 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.oracle.energy_cost_pkr` | 66,599 | PKR | pilot-week-20261219T234343 |
| `pilot.diesel.oracle.realised.wheat_loss_maunds_per_acre` | 0.1949 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel.oracle.stress_days` | 2.576 | d | pilot-week-20261222T060925 |
| `pilot.diesel.oracle.water_applied_m3` | 10,290 | m3 | pilot-week-20261219T234343 |
| `pilot.diesel.oracle.wheat_loss_maunds_per_acre` | 0.4907 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel_with_canal.B2.energy_cost_pkr` | 85,063 | PKR | pilot-week-20261219T185503 |
| `pilot.diesel_with_canal.B2.water_applied_m3` | 13,754 | m3 | pilot-week-20261219T185503 |
| `pilot.diesel_with_canal.B2.wheat_loss_maunds_per_acre` | 0.4123 | maund/acre | pilot-week-20261219T234343 |
| `pilot.diesel_with_canal.B5.energy_cost_pkr` | 85,063 | PKR | pilot-week-20261219T192018 |
| `pilot.diesel_with_canal.B5.water_applied_m3` | 13,754 | m3 | pilot-week-20261219T192018 |
| `pilot.diesel_with_canal.B5.wheat_loss_maunds_per_acre` | 0.4059 | maund/acre | pilot-week-20261219T234343 |
| `pilot.evpi_pkr` | 6,054 | PKR | pilot-week-20261219T234343 |
| `pilot.full_refill.wheat_loss_maunds_per_acre` | 0.4307 | maund/acre | pilot-week-20261222T060925 |
| `pilot.grid.B2.energy_cost_pkr` | 15,401 | PKR | pilot-week-20261219T185503 |
| `pilot.grid.B2.water_applied_m3` | 5,705 | m3 | pilot-week-20261219T185503 |
| `pilot.grid.B2.wheat_loss_maunds_per_acre` | 0.8402 | maund/acre | pilot-week-20261219T234343 |
| `pilot.grid.B5.energy_cost_pkr` | 13,751 | PKR | pilot-week-20261219T234343 |
| `pilot.grid.B5.water_applied_m3` | 5,094 | m3 | pilot-week-20261219T234343 |
| `pilot.grid.B5.wheat_loss_maunds_per_acre` | 0.8414 | maund/acre | pilot-week-20261219T234343 |
| `pilot.grid_with_canal.B2.energy_cost_pkr` | 15,401 | PKR | pilot-week-20261219T185503 |
| `pilot.grid_with_canal.B2.water_applied_m3` | 6,317 | m3 | pilot-week-20261219T185503 |
| `pilot.grid_with_canal.B2.wheat_loss_maunds_per_acre` | 0.7924 | maund/acre | pilot-week-20261219T234343 |
| `pilot.grid_with_canal.B5.energy_cost_pkr` | 15,401 | PKR | pilot-week-20261219T185503 |
| `pilot.grid_with_canal.B5.water_applied_m3` | 6,317 | m3 | pilot-week-20261219T185503 |
| `pilot.grid_with_canal.B5.wheat_loss_maunds_per_acre` | 0.7924 | maund/acre | pilot-week-20261219T234343 |
| `pilot.lighter_first.wheat_loss_maunds_per_acre` | 0.4437 | maund/acre | pilot-week-20261222T060925 |
| `pilot.milp_excess_pkr` | 570 | PKR | pilot-week-20261222T060925 |
| `pilot.milp_status` | time or iteration limit (best solution found) |  | pilot-week-20261219T234343 |
| `pilot.rp_best_plan` | B4 |  | pilot-week-20261219T234343 |
| `pilot.solar.B2.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T185503 |
| `pilot.solar.B2.water_applied_m3` | 4,798 | m3 | pilot-week-20261219T185503 |
| `pilot.solar.B2.wheat_loss_maunds_per_acre` | 0.8354 | maund/acre | pilot-week-20261219T234343 |
| `pilot.solar.B5.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T185503 |
| `pilot.solar.B5.water_applied_m3` | 4,798 | m3 | pilot-week-20261219T185503 |
| `pilot.solar.B5.wheat_loss_maunds_per_acre` | 0.8322 | maund/acre | pilot-week-20261219T234343 |
| `pilot.solar_with_canal.B2.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T185503 |
| `pilot.solar_with_canal.B2.water_applied_m3` | 5,409 | m3 | pilot-week-20261219T185503 |
| `pilot.solar_with_canal.B2.wheat_loss_maunds_per_acre` | 0.7871 | maund/acre | pilot-week-20261219T234343 |
| `pilot.solar_with_canal.B5.energy_cost_pkr` | 0 | PKR | pilot-week-20261219T185503 |
| `pilot.solar_with_canal.B5.water_applied_m3` | 5,409 | m3 | pilot-week-20261219T185503 |
| `pilot.solar_with_canal.B5.wheat_loss_maunds_per_acre` | 0.7868 | maund/acre | pilot-week-20261219T234343 |
| `pilot.surrogate_gap_maunds_per_acre` | -0.0429 | maund/acre | pilot-week-20261222T060925 |
| `pilot.vss_pkr` | 0 | PKR | pilot-week-20261219T234343 |
| `pilot.vss_wheat_maunds_per_acre` | -0.0085 | maund/acre | pilot-week-20261219T234343 |
| `pilot.weather.actual_rain_mm.d2` | 24.6 | mm | pilot-week-facts-20261219T225058 |
| `pilot.weather.forecast_rain_mm.d2` | 8.3 | mm | pilot-week-facts-20261219T225058 |
| `pilot.weather.p_rain_1mm.d2` | 0.77 |  | pilot-week-20261219T192018 |
| `replay.check.max_abs_mm` | 0.038 | mm | verify-v2-20261219T234635 |
| `replay.check.mean_abs_mm` | 0.0029 | mm | verify-v2-20261219T234635 |
| `replay.check.patch_days` | 14336 |  | verify-v2-20261219T234635 |
| `scenario.S04.B2_blind.water_m3` | 89,858 | m3 | season-outputs-20261225T034436 |
| `scenario.S04.b2_days_all_units_served` | 0.9302 |  | season-outputs-20261225T034436 |
| `scenario.S04.b5_days_all_units_served` | 0.9147 |  | season-outputs-20261222T082217 |
| `scenario.S04.b5_vs_b2.rupees_per_acre` | 525 | PKR/acre | season-outputs-20261225T034436 |
| `scenario.S04.b5_vs_b2.water_m3` | 3,464 | m3 | season-outputs-20261225T034436 |
| `scenario.S04.b5_vs_b2.wheat_maunds_per_acre` | 0.0052 | maund/acre | season-outputs-20261225T034436 |
| `scenario.S04.b5_water_change_m3` | 3,260 |  | season-outputs-20261222T082217 |
| `scenario.S08.b2_days_all_units_served` | 0.6822 |  | season-outputs-20261222T041351 |
| `scenario.S08.b5_days_all_units_served` | 0.5581 |  | season-outputs-20261222T082217 |
| `scenario.S08.b5_vs_b2.rupees_per_acre` | 1,004 | PKR/acre | season-outputs-20261222T082217 |
| `scenario.S08.b5_vs_b2.water_m3` | 7,437 | m3 | season-outputs-20261222T082217 |
| `scenario.S08.b5_vs_b2.wheat_maunds_per_acre` | 0.1573 | maund/acre | season-outputs-20261222T082217 |
| `scenario.S10.b2_days_all_units_served` | 0.9302 |  | season-outputs-20261222T041351 |
| `scenario.S10.b5_days_all_units_served` | 0.8295 |  | season-outputs-20261222T082217 |
| `scenario.S10.b5_vs_b2.rupees_per_acre` | 1,444 | PKR/acre | season-outputs-20261222T082217 |
| `scenario.S10.b5_vs_b2.water_m3` | 8,150 | m3 | season-outputs-20261222T082217 |
| `scenario.S10.b5_vs_b2.wheat_maunds_per_acre` | -0.0128 | maund/acre | season-outputs-20261222T082217 |
| `scenario.S11.b2_days_all_units_served` | 0.9302 |  | season-outputs-20261222T041351 |
| `scenario.S11.b5_days_all_units_served` | 0.907 |  | season-outputs-20261222T082217 |
| `scenario.S11.b5_vs_b2.rupees_per_acre` | 1,461 | PKR/acre | season-outputs-20261222T082217 |
| `scenario.S11.b5_vs_b2.water_m3` | 5,909 | m3 | season-outputs-20261222T082217 |
| `scenario.S11.b5_vs_b2.wheat_maunds_per_acre` | -0.008 | maund/acre | season-outputs-20261222T082217 |
| `scenario.S12.b2_days_all_units_served` | 0.9302 |  | season-outputs-20261222T041351 |
| `scenario.S12.b5_days_all_units_served` | 0.9535 |  | season-outputs-20261222T041351 |
| `scenario.S12.b5_vs_b2.days_all_units_served_b2` | 0.9302 |  | season-outputs-20261222T041351 |
| `scenario.S12.b5_vs_b2.days_all_units_served_b5` | 0.9535 |  | season-outputs-20261222T041351 |
| `scenario.S12.b5_vs_b2.rupees_per_acre` | 5,178 | PKR/acre | season-outputs-20261222T082217 |
| `scenario.S12.b5_vs_b2.water_m3` | 101.9 | m3 | season-outputs-20261222T082217 |
| `scenario.S12.b5_vs_b2.wheat_maunds_per_acre` | 0.0285 | maund/acre | season-outputs-20261222T041351 |
| `scenario.S12.b5_water_change_m3` | 6,622 |  | season-outputs-20261222T082217 |
| `season.B0.days_all_units_served` | 0.1783 |  | season-outputs-20261222T041351 |
| `season.B0.deep_percolation_mm` | 0 | mm | season-outputs-20261219T220726 |
| `season.B0.energy_cost_pkr` | 0 | PKR | season-outputs-20261219T220726 |
| `season.B0.pump_hours` | 0 | h | season-outputs-20261219T220726 |
| `season.B0.stress_days` | 65 | d | season-outputs-20261222T041351 |
| `season.B0.water_m3` | 0 | m3 | season-outputs-20261219T220726 |
| `season.B0.wheat_loss_maunds_per_acre` | 12.44 | maund/acre | season-outputs-20261220T002755 |
| `season.B1.days_all_units_served` | 0.6047 |  | season-outputs-20261222T041351 |
| `season.B1.deep_percolation_mm` | 9.1 | mm | season-outputs-20261219T220726 |
| `season.B1.energy_cost_pkr` | 267,057 | PKR | season-outputs-20261219T220726 |
| `season.B1.pump_hours` | 405 | h | season-outputs-20261219T220726 |
| `season.B1.stress_days` | 20.93 | d | season-outputs-20261222T041351 |
| `season.B1.water_m3` | 41,261 | m3 | season-outputs-20261219T220726 |
| `season.B1.wheat_loss_maunds_per_acre` | 1.164 | maund/acre | season-outputs-20261220T002755 |
| `season.B2.days_all_units_served` | 0.9302 |  | season-outputs-20261222T041351 |
| `season.B2.deep_percolation_mm` | 54.3 | mm | season-outputs-20261219T220726 |
| `season.B2.energy_cost_pkr` | 445,095 | PKR | season-outputs-20261219T220726 |
| `season.B2.pump_hours` | 675 | h | season-outputs-20261219T220726 |
| `season.B2.stress_days` | 0.821 | d | season-outputs-20261222T041351 |
| `season.B2.water_m3` | 68,769 | m3 | season-outputs-20261219T220726 |
| `season.B2.wheat_loss_maunds_per_acre` | 0.0146 | maund/acre | season-outputs-20261220T002755 |
| `season.B3.days_all_units_served` | 0.8837 |  | season-outputs-20261222T041351 |
| `season.B3.deep_percolation_mm` | 14.2 | mm | season-outputs-20261220T002755 |
| `season.B3.energy_cost_pkr` | 369,264 | PKR | season-outputs-20261220T002755 |
| `season.B3.pump_hours` | 560 | h | season-outputs-20261220T002755 |
| `season.B3.stress_days` | 1.795 | d | season-outputs-20261222T041351 |
| `season.B3.water_m3` | 57,053 | m3 | season-outputs-20261220T002755 |
| `season.B3.wheat_loss_maunds_per_acre` | 0.0696 | maund/acre | season-outputs-20261220T002755 |
| `season.B4.days_all_units_served` | 0.845 |  | season-outputs-20261222T082217 |
| `season.B4.deep_percolation_mm` | 7.9 | mm | season-outputs-20261220T002755 |
| `season.B4.energy_cost_pkr` | 391,684 | PKR | season-outputs-20261222T082217 |
| `season.B4.pump_hours` | 594 | h | season-outputs-20261222T082217 |
| `season.B4.stress_days` | 1.312 | d | season-outputs-20261222T082217 |
| `season.B4.water_m3` | 60,517 | m3 | season-outputs-20261222T082217 |
| `season.B4.wheat_loss_maunds_per_acre` | 0.0311 | maund/acre | season-outputs-20261222T082217 |
| `season.B5.days_all_units_served` | 0.845 |  | season-outputs-20261222T082217 |
| `season.B5.deep_percolation_mm` | 9.8 | mm | season-outputs-20261220T002755 |
| `season.B5.energy_cost_pkr` | 401,575 | PKR | season-outputs-20261222T082217 |
| `season.B5.pump_hours` | 609 | h | season-outputs-20261222T082217 |
| `season.B5.stress_days` | 1.027 | d | season-outputs-20261222T082217 |
| `season.B5.water_m3` | 62,045 | m3 | season-outputs-20261222T082217 |
| `season.B5.wheat_loss_maunds_per_acre` | 0.0238 | maund/acre | season-outputs-20261222T082217 |
| `season.F.days_all_units_served` | 0.2713 |  | season-outputs-20261222T041351 |
| `season.F.deep_percolation_mm` | 32.7 | mm | season-outputs-20261220T002755 |
| `season.F.energy_cost_pkr` | 270,288 | PKR | season-outputs-20261220T002755 |
| `season.F.pump_hours` | 409.9 | h | season-outputs-20261220T002755 |
| `season.F.stress_days` | 33.65 | d | season-outputs-20261222T041351 |
| `season.F.water_m3` | 41,760 | m3 | season-outputs-20261220T002755 |
| `season.F.wheat_loss_maunds_per_acre` | 4.204 | maund/acre | season-outputs-20261220T002755 |
| `season.b5_chosen.crown_root` | 0.031 |  | season-outputs-20261220T002755 |
| `season.b5_chosen.milp` | 0.8295 |  | season-outputs-20261222T082217 |
| `season.b5_vs_b1.rupees_per_acre` | 954 | PKR/acre | season-outputs-20261222T082217 |
| `season.b5_vs_b1.water_m3` | -20,784 | m3 | season-outputs-20261222T082217 |
| `season.b5_vs_b1.wheat_maunds_per_acre` | 1.141 | maund/acre | season-outputs-20261222T082217 |
| `season.b5_vs_b2.co2_kg` | 371.4 | kg | season-outputs-20261222T082217 |
| `season.b5_vs_b2.days_all_units_served_b2` | 0.9302 |  | season-outputs-20261222T041351 |
| `season.b5_vs_b2.days_all_units_served_b5` | 0.845 |  | season-outputs-20261222T082217 |
| `season.b5_vs_b2.diesel_l` | 138.6 | L | season-outputs-20261222T082217 |
| `season.b5_vs_b2.energy_pkr` | 43,520 | PKR | season-outputs-20261222T082217 |
| `season.b5_vs_b2.rupees_per_acre` | 951 | PKR/acre | season-outputs-20261222T082217 |
| `season.b5_vs_b2.stress_days_avoided` | -0.206 | d | season-outputs-20261222T082217 |
| `season.b5_vs_b2.water_m3` | 6,724 | m3 | season-outputs-20261222T082217 |
| `season.b5_vs_b2.water_pct` | 9.78 | % | season-outputs-20261222T082217 |
| `season.b5_vs_b2.wheat_maunds_per_acre` | -0.0092 | maund/acre | season-outputs-20261222T082217 |
| `season.b5_vs_b3.rupees_per_acre` | -569 | PKR/acre | season-outputs-20261222T082217 |
| `season.b5_vs_b3.water_m3` | -4,992 | m3 | season-outputs-20261222T082217 |
| `season.b5_vs_b3.wheat_maunds_per_acre` | 0.0458 | maund/acre | season-outputs-20261222T082217 |
| `season.b5_vs_b4.rupees_per_acre` | -198 | PKR/acre | season-outputs-20261222T082217 |
| `season.b5_vs_b4.stress_days_avoided` | 0.285 | d | season-outputs-20261222T082217 |
| `season.b5_vs_b4.water_m3` | -1,528 | m3 | season-outputs-20261222T082217 |
| `season.b5_vs_b4.wheat_maunds_per_acre` | 0.0073 | maund/acre | season-outputs-20261222T082217 |
| `season.b5_vs_f.rupees_per_acre` | 11,664 | PKR/acre | season-outputs-20261222T082217 |
| `season.b5_vs_f.water_m3` | -20,285 | m3 | season-outputs-20261222T082217 |
| `season.b5_vs_f.wheat_maunds_per_acre` | 4.18 | maund/acre | season-outputs-20261222T082217 |
| `season.b5_vs_oracle.rupees_per_acre` | 131 | PKR/acre | season-outputs-20261222T082217 |
| `season.b5_vs_oracle.water_m3` | 0 | m3 | season-outputs-20261222T082217 |
| `season.b5_vs_oracle.wheat_maunds_per_acre` | 0.0373 | maund/acre | season-outputs-20261222T082217 |
| `season.n_days` | 129 | d | season-outputs-20261219T220726 |
| `season.oracle.days_all_units_served` | 0.8062 |  | season-outputs-20261222T082217 |
| `season.oracle.deep_percolation_mm` | 6.5 | mm | season-outputs-20261220T002755 |
| `season.oracle.energy_cost_pkr` | 401,575 | PKR | season-outputs-20261222T082217 |
| `season.oracle.pump_hours` | 609 | h | season-outputs-20261222T082217 |
| `season.oracle.stress_days` | 1.982 | d | season-outputs-20261222T082217 |
| `season.oracle.water_m3` | 62,045 | m3 | season-outputs-20261222T082217 |
| `season.oracle.wheat_loss_maunds_per_acre` | 0.0611 | maund/acre | season-outputs-20261222T082217 |
| `season.seeds.B2.wheat_loss_maunds_per_acre.max` | 0.0387 | maund/acre | season-outputs-20261220T002755 |
| `season.seeds.B2.wheat_loss_maunds_per_acre.min` | 0.0132 | maund/acre | season-outputs-20261220T002755 |
| `season.seeds.b5_vs_b2.rupees_per_acre.max` | 992 | PKR/acre | season-outputs-20261222T082217 |
| `season.seeds.b5_vs_b2.rupees_per_acre.min` | 870 | PKR/acre | season-outputs-20261222T082217 |
| `season.seeds.b5_vs_b2.wheat_maunds_per_acre.max` | 0.0176 | maund/acre | season-outputs-20261222T082217 |
| `season.seeds.b5_vs_b2.wheat_maunds_per_acre.min` | -0.0186 | maund/acre | season-outputs-20261222T082217 |
| `season.seeds.n_b2` | 11 |  | season-outputs-20261220T002755 |
| `sensitivity.application_efficiency.high.rupees_per_acre` | 2,382 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.application_efficiency.high.setting` | 0.75 |  | season-outputs-20261219T231514 |
| `sensitivity.application_efficiency.low.rupees_per_acre` | 773 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.application_efficiency.low.setting` | 0.45 |  | season-outputs-20261219T231514 |
| `sensitivity.base.rupees_per_acre` | 951 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.expected_yield_maunds_per_acre.high.rupees_per_acre` | 807 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.expected_yield_maunds_per_acre.high.setting` | 45 |  | season-outputs-20261219T231514 |
| `sensitivity.expected_yield_maunds_per_acre.low.rupees_per_acre` | 957 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.expected_yield_maunds_per_acre.low.setting` | 33.9 |  | season-outputs-20261219T231514 |
| `sensitivity.groundwater_price_pkr_per_m3.high.rupees_per_acre` | 1,975 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.groundwater_price_pkr_per_m3.high.setting` | 10 |  | season-outputs-20261219T231514 |
| `sensitivity.groundwater_price_pkr_per_m3.low.rupees_per_acre` | 1,386 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.groundwater_price_pkr_per_m3.low.setting` | 2.5 |  | season-outputs-20261219T231514 |
| `sensitivity.pump_discharge_lps.high.rupees_per_acre` | 341 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.pump_discharge_lps.high.setting` | 40 |  | season-outputs-20261219T231514 |
| `sensitivity.pump_discharge_lps.low.rupees_per_acre` | 1,536 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.pump_discharge_lps.low.setting` | 15 |  | season-outputs-20261219T231514 |
| `sensitivity.within_unit_correlation.high.rupees_per_acre` | 810 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.within_unit_correlation.high.setting` | 0.95 |  | season-outputs-20261219T231514 |
| `sensitivity.within_unit_correlation.low.rupees_per_acre` | 1,002 | PKR/acre | season-outputs-20261222T082217 |
| `sensitivity.within_unit_correlation.low.setting` | 0.5 |  | season-outputs-20261219T231514 |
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
