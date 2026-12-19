# EvenField: physics-informed spatiotemporal fusion of Sentinel-1, Sentinel-2 and FAO-56 for sub-field irrigation advice

**Technical whitepaper · EvenField AI · December 2026**

## Abstract

Irrigated agriculture in Pakistan runs on rotational canal turns and 1.76 million tube wells (2024 census). Water is still applied by habit: a uniform flood of about 75 mm, whatever part of the field is dry. EvenField forecasts sub-field crop-water stress 7 days ahead, at 40 m, with no hardware in the field. Its inputs are:
- Sentinel-2 optical and Sentinel-1 C-band radar time series, which arrive irregularly;
- ECMWF weather forecasts as they were actually issued;
- a satellite-driven FAO-56 dual-crop-coefficient water balance.

The core model, ST-FusionNet (319,549 parameters), does four things:
1. It encodes irregular multi-sensor sequences in continuous time, with a learnable Water Cloud Model on the radar tokens.
2. It fuses the 7-day forecast in a causal decoder.
3. It is trained with a soil-water-balance residual loss (FAO-56 Eq. 85) and the FAO-56 flux laws.
4. It reports conformalised 90 % intervals.

On two districts never seen in training, calibration or model selection, the model reaches:
- surface soil-moisture skill of +0.366 against persistence (+0.399 for the deployed four-model ensemble);
- +0.277 skill points above an optical-only model and +0.082 above optical + SAR;
- a statistically indistinguishable +0.011 [−0.009, +0.030] above the same network without the physics loss. That network closes the water balance to 5.41 mm/day; the physics-informed model closes it to 0.15 mm/day.

Counterfactual irrigation scenarios conserve water to within 1.2 mm. Cross-conformal calibration over eight districts gives 90 % intervals that cover 0.919 (soil moisture), 0.885 (canopy water) and 0.914 (root-zone depletion) in the unseen districts. A prescription engine turns the calibrated depletion quantiles into per-zone timing, depth, litres per acre, tube-well hours and PKR for diesel, grid and solar wells. Urdu and English advisories are delivered over WhatsApp. On the Jaranwala pilot farm (44.4 acres of wheat, 10 March 2026), the forecast put all three zones past the stress threshold after a heat-and-drought spell at grain fill. The engine prescribed the recommended 75 mm per zone, which keeps even the 95th-percentile depletion below the threshold for the forecast week, and it ordered the 132 pumping hours by urgency. That depth equals the usual flood, so the week's value was timing, not savings.

## 1. Problem

Groundwater meets more than half of Punjab's irrigation requirement, with withdrawals of about 62 bcm a year ([World Bank 2021](https://documents1.worldbank.org/curated/en/501941611237298661/pdf/Groundwater-in-Pakistan-s-Indus-Basin-Present-and-Future-Prospects.pdf)). GRACE shows water-storage loss across the Indus Basin (which includes north-west India) accelerating from −0.65 cm/yr (2002–15) to −2.16 cm/yr (2015–23) ([Dharpure et al. 2025](https://doi.org/10.1029/2024WR038279)).

Pakistan's 2024 agricultural census counts 1,757,459 tube wells, and 52 % of them report solar power ([PBS 2024](https://www.pbs.gov.pk/wp-content/uploads/2020/07/p3_pak_tbl_3.pdf)). As recently as 2018, Punjab's wells were about 85 % diesel ([Qureshi 2020](https://doi.org/10.3390/w12113017)). Near-zero marginal pumping cost removes the price signal that used to limit over-application.

Water is lost on its way to the root zone:
- overall irrigation efficiency is about 39 % ([Economic Survey 2025-26](https://finance.gov.pk/survey/chapter_26/2_Agriculture.pdf));
- flood-basin irrigation in the Lower Chenab Canal command over-applies 57–102 mm per event on a fixed 7-day turn ([Sajid et al. 2022](https://doi.org/10.3390/w14030405));
- 2.0 Mha (12 % of the command area) had a water table within 1.5 m in 2018 ([Qureshi & Perry 2021](https://doi.org/10.3390/su13095303)).

Wheat, the staple crop (9.075 Mha and 28.40 Mt in 2024-25), receives on average 2.38 irrigations against 3 × 75 mm recommended ([Ahmad & Choi 2021](https://doi.org/10.3390/agronomy11102006)). The binding problem is therefore not total volume. It is *when* to irrigate, *how much per event* and *where in the field*, decided today by fixed turns and a uniform flood.

Three gaps separate the satellite record from a field decision:
1. **Irregular, partial sensing.** Optical scenes are lost to cloud and fog. Radar sees soil moisture but loses sensitivity under dense canopy.
2. **The decision needs the root zone 7 days ahead.** Satellites see the surface today.
3. **A farmer acting on a forecast needs its uncertainty**, and that uncertainty has to hold in places the model has never seen.

EvenField addresses each with physics-grounded learning, conformal calibration and leakage-free evaluation.

## 2. Data and study design

- **Sites.** 30 landscape chips of 1.28 km in 10 districts of Punjab and Sindh, placed automatically on ≥ 85 % cropland in ESA WorldCover 2021.
- **Time.** A calibration year (Oct 2023 – Sep 2024) is used only for SAR normalisation. The dataset window runs from Oct 2024 to Apr 2026, all from a single radar platform (Sentinel-1A).
- **Inputs:**
  - Sentinel-2 L2A: baseline-keyed BOA offset, plus SCL, haze and swath-edge QA.
  - Sentinel-1 RTC γ⁰ in three tracks: Quegan–Yu and Lee filtering, the Water Cloud Model, per-pixel incidence normalisation (with a prior slope where the tracks' angles coincide), and change-detection relative SSM.
  - ECMWF IFS forecasts as issued (Open-Meteo Previous Runs).
  - SoilGrids texture, converted to FAO-56 hydraulics.
- **Physics.** FAO-56 Penman–Monteith ET₀ reproduces Example 18 (3.880 mm/d) and matches Open-Meteo at r = 0.992. Satellite Kcb comes from the density-coefficient method (median r = 0.989 against a published Kcb–NDVI regression). The dual-Kc root-zone balance closes to 0.0 mm.
- **Leakage controls.**
  - Information cutoff at the end of day t0.
  - NDVI used as-of: the last value carried forward, never interpolated from future scenes.
  - Forecasts issued at or before t0.
  - Whole districts held out.
  - Test: Hafizabad (Punjab rice tract) and Sanghar (Sindh cotton). Calibration: Qambar Shahdadkot and Vihari. Training: the other 6 districts.
  - The nearest training site is 53 km from any test site, against a 17 km e-folding length of SSM anomalies.

## 3. Methods

### 3.1 ST-FusionNet

For each 40 m patch *k* of an 8 × 8 chip, three irregular token streams are merged on one continuous time axis: Sentinel-2 scenes, Sentinel-1 passes and daily FAO-56 states. Each token is embedded as

  e = W·x + φ(Δt, doy) + type,  φ(Δt) = W_φ [sin(ωΔt + ψ), cos(ωΔt + ψ), Δt/60, sin(2π·doy/365.25), cos(2π·doy/365.25)]

where Δt is the token's age before the cutoff in days, and ω (16 frequencies, initialised log-spaced over periods of 0.5–400 days) and ψ are learned (Time2Vec / mTAN).

Radar tokens include a differentiable Water Cloud Model, σ⁰_soil = (σ⁰ − A·V·cosθ·(1 − τ²)) / τ² with τ² = exp(−2BV/cosθ). A and B start at the Baghdadi et al. (2017) priors and are learned.

The network has three stages:
- **Temporal encoder:** a learned STATE query attends over each patch's tokens.
- **Spatial encoder:** self-attention over the 64 patch states of the chip.
- **Causal decoder:** seven lead-day tokens. Each carries the issued forecast, the cumulative forecast rain and ET₀, the last-observation features, an optional irrigation plan, and a parameter-free FAO-56 dual-Kc rollout from the t0 state (the physics prior).

The heads output seven non-crossing quantiles (5–95 %) of relative SSM, the NDMI residual and root-zone depletion Dr. They also output the fluxes ETa, deep percolation DP, capillary rise CR and the irrigation Î implied by the trajectory.

### 3.2 Physics-informed loss

With median depletion D_L (Dr₀ at L = 0), effective rain P_L, irrigation I_L (the plan when given, else Î_L), and the reference ET₀_L:

  r_L = D_L − D_{L−1} − (ETa_L + DP_L − P_L − I_L − CR_L)  (FAO-56 Eq. 85)

  ℒ_phys = E[(r_L/5)²] + E[(v_ET/5)²] + E[(DP_L − max(0, P_L + I_L + CR_L − ETa_L − D_{L−1}))²/100] + 0.05·E[CR_L]/5

Here v_ET is the violation of the ET envelope Ks·Kcb·ET₀ ≤ ETa ≤ min(Kc_max, Ks·Kcb + (1 − f_c)·Kc_max)·ET₀, with Kc_max = max(1.2, Kcb + 0.05) and Ks from Eq. 84 evaluated at D_{L−1}. The upper bound uses the exposed fraction 1 − f_c ≥ f_ew (FAO-56 Eqs. 71–77), so it never binds tighter than FAO-56 itself. The physics terms need no labels, so they constrain every sample.

The total loss is ℒ = pinball(SSM) + pinball(NDMI/0.05) + pinball(Dr/TAW) + 0.1·Huber(ETa, DP, Î against the FAO-56 reanalysis) + ℒ_phys.

In 35 % of training samples the realised (SAR-detected) irrigation is supplied as a plan. One network therefore serves both forecasting (irrigation unknown) and scenarios (plan known), and the residual forces counterfactuals to conserve mass.

### 3.3 Calibrated intervals

CQR (Romano et al. 2019) widens the 50, 80 and 90 % central intervals by the conformal quantile of the scores E = max(q_lo − y, y − q_hi). There is one offset per lead day and target: a Mondrian construction. Two calibration sets are compared:
1. **Single fold:** two separate districts.
2. **Cross-conformal:** four fold models, each predicting its own held-out fold. The out-of-fold scores from all 8 non-test districts are pooled, and the test intervals come from the four models' quantile-averaged ensemble.

Exchangeability across districts is not guaranteed (Barber et al. 2023), so empirical coverage is always reported next to the nominal level.

### 3.4 Evaluation

**Metrics.**
- MSE skill against persistence (last valid observation).
- Depletion skill against the FAO-56 rollout under the forecast.
- Coverage and the interval score (Gneiting & Raftery 2007).
- Physical consistency:
  - the mean |residual|;
  - "impossible depletion", meaning increases faster than Kc_max·ET₀;
  - the water-accounting error of a +75 mm counterfactual.

**Uncertainty.** The 95 % intervals on skill differences come from a paired cluster bootstrap over 467 site × week blocks.

**Protocol.** All variants share one fixed 3,000-step schedule, with no early stopping.

### 3.5 Prescription engine

1. **When.** The irrigation day is the first lead day on which P(Dr > RAW), read off the conformalised quantiles of the deployed ensemble, reaches the farmer's risk threshold (0.2 cautious, 0.5 balanced, 0.8 water-saving).
2. **How much.** The deficit is the median depletion on that day: the net depth that refills the root zone to field capacity.
   - A full refill needs a gross depth of deficit / 0.60, using the field application efficiency of surface irrigation ([FAO training manual 4](https://www.fao.org/4/t7202e/t7202e08.htm)).
   - FAO-56 requires the net depth to stay at or below the depletion (I ≤ Dr), not to equal it ([FAO-56 ch. 8](https://www.fao.org/4/x0490e/x0490e0e.htm)). One irrigation therefore applies at most the recommended Punjab depth of 75 mm (45 mm net), and a deeper deficit is refilled over later turns, each re-forecast.
   - Depths are stated in 5 mm steps.
3. **How long.** Pump hours = volume / discharge: 1 cusec by default, or Q = ηP/ρgH from engine power. The plan is checked against the hours left before each zone's stress day, earliest deadline first. When one well cannot keep up, the advice starts with the most urgent zone and puts the canal turn first.
4. **What it costs:**
   - diesel: about 2.0 L/h, from field measurements, priced at the OGRA rate;
   - grid: ρgQH / 0.35 wire-to-water efficiency, priced at the NEPRA tariff;
   - solar: zero marginal cost.

   CO₂ uses 2.68 kg/L for diesel and 0.278 kg/kWh for the grid. Every reported figure is computed from the rounded depth, hours, litres and kWh stated to the farmer, so the advice multiplies out exactly.
5. **Against what.** The baseline is the documented practice: a uniform 75 mm flood of the whole field once any part needs water.
6. **Scenarios.** The model is re-run with each zone's net depth as FAO-56's infiltrated irrigation I (Eq. 85). This gives the "following EvenField" trajectory.
7. **Guardrails:**
   - waterlogging: no advice when the root zone is near field capacity and the surface is wet;
   - canal turns first;
   - solar depths capped at the deficit;
   - pumping capacity.

### 3.6 Delivery

- **Service.** An asynchronous FastAPI service validates field GeoJSON and runs analyses as background jobs. It serves:
  - forecasts and raster-to-vector heatmaps;
  - prescriptions with scenario trajectories;
  - advisories as text and SSML 1.1 audio scripts;
  - PNG map cards and one snapshot document for the interface.
- **WhatsApp.** Advisories go out over the WhatsApp Cloud API, with HMAC-SHA256 webhook verification and a dry-run mode when no credentials are set. They are written in Urdu Nastaliq (Pillow with libraqm shaping) and English.
- **Command centre.** A Next.js, deck.gl and MapLibre interface renders the snapshot:
  - 3D-extruded 40 m depletion columns over the field's own Sentinel-2 scene;
  - a 7-day scrubber contrasting the un-irrigated and prescribed trajectories;
  - cards for the water balance, radar soil moisture and canopy transmissivity, calibrated confidence, and water and PKR returns;
  - a preview of the farmer's message.

![Command centre](assets/phase5_command_center.png)

## 4. Results

### 4.1 Ablation in never-seen districts

![Phase 3 diagnostic](assets/phase3_diagnostic.png)

All variants are scored on identical test cells: Hafizabad (Punjab rice tract) and Sanghar (Sindh cotton), Oct 2024 – Apr 2026. Square brackets give 95 % cluster-bootstrap intervals (467 site × week blocks).

| Model | SSM skill vs persistence | NDMI-residual skill | Depletion RMSE (mm) | Depletion skill vs FAO-56 rollout | +75 mm counterfactual accounting (mm) |
|---|---|---|---|---|---|
| Persistence | 0 (RMSE 0.267) | 0 (RMSE 0.0387) | 20.1 | – | – |
| FAO-56 rollout under the forecast | – | – | 20.3 | 0 | 0 (by construction) |
| Quantile gradient boosting (29 features) | +0.293 | +0.315 | 17.1 | +0.288 | – |
| Optical only (S2) | +0.088 [+0.026, +0.146] | +0.340 | 45.0 | −3.66 | 49.4 |
| Optical + SAR | +0.284 [+0.242, +0.327] | +0.354 | 42.1 | −3.32 | 34.0 |
| + FAO-56 inputs, no physics loss | +0.354 [+0.324, +0.386] | +0.337 | 19.5 | +0.076 | 6.0 |
| **Physics-informed fusion** | **+0.366 [+0.336, +0.395]** | +0.323 | 20.0 | +0.030 | **1.2** |
| PI fusion + Clay v1.5 (frozen) | +0.288 [+0.251, +0.326] | +0.340 | 20.0 | +0.028 | 0.9 |
| PI fusion, no weather forecast | +0.367 [+0.340, +0.395] | +0.307 | 21.2 | +0.038 | 0.8 |

Six findings:

1. **Each sensor stream adds skill.** Radar is decisive for surface moisture: optical + SAR beats optical only by +0.196 SSM skill. The FAO-56 physics inputs add a further +0.070. Without physics inputs, depletion cannot be forecast at all (RMSE 42–45 mm against 20 mm).
2. **The physics loss buys consistency, not raw skill.** Against the same network without it, SSM skill changes by +0.011 [−0.009, +0.030], which is not significant. Depletion and NDMI skill are similar. But the median trajectory closes the water balance to 0.15 mm/day instead of 5.41 mm/day. Depletion increases faster than the maximum crop ET drop from 2.38 mm/day to 0.000, and a +75 mm counterfactual conserves water to 1.2 mm instead of 6.0 mm. For a system whose purpose is to compare irrigation plans, that consistency is the requirement.
3. **Weather forecasts help the root zone, not the surface.** The as-issued ECMWF forecast lowers depletion RMSE from 21.2 mm (trailing-mean weather) to 20.0 mm; perfect weather reaches 19.3 mm. Surface SSM skill is unchanged (+0.367 vs +0.366). In these irrigated plains, surface wetting is driven by irrigation, not rain.
4. **Unknown irrigation limits depletion forecasts.** With the plan known, the model forecasts depletion with RMSE 10.9 mm (FAO-56 rollout with the same plan: 11.1 mm). With the plan unknown, every network beats the rollout only modestly (+0.03 to +0.08). Quantile gradient boosting does better (+0.29): it learns to blend the current state with the rollout, since refills can only lower depletion below it. Learning farmer irrigation behaviour is the main open problem.
5. **Frozen foundation embeddings did not help at 40 m.** Clay v1.5 tokens (80 m, 32 PCA components) lowered SSM skill by 0.077 [0.051, 0.103] and raised NDMI skill by 0.017.
6. **The Water Cloud parameters stay physical when learned.** A = 0.0922 (prior 0.0950) and B = 0.5274 (prior 0.5513).

### 4.2 Calibration across districts

| Calibration | SSM coverage at 50 / 80 / 90 % | NDMI coverage at 50 / 80 / 90 % | Depletion coverage at 50 / 80 / 90 % | 90 % interval score SSM / NDMI / depletion |
|---|---|---|---|---|
| Raw quantile heads (single model) | 0.491 / 0.810 / 0.913 | 0.536 / 0.823 / 0.911 | 0.578 / 0.826 / 0.908 | – |
| Single-fold CQR (2 calibration districts) | 0.526 / 0.843 / 0.928 | 0.425 / 0.720 / 0.838 | 0.496 / 0.826 / 0.908 | 0.818 / 0.1418 / 62.1 |
| **Cross-conformal, 4-model ensemble (8 districts)** | **0.504 / 0.826 / 0.919** | **0.474 / 0.777 / 0.885** | **0.596 / 0.842 / 0.914** | **0.778 / 0.1332 / 55.6** |

![Calibration on held-out districts](assets/phase3_calibration.png)

- **Split CQR on two districts moved coverage away from target.** In the test districts, NDMI 90 % coverage fell from 0.911 (raw heads) to 0.838, and SSM rose from 0.913 to 0.928. The mean absolute coverage error over three targets and three levels grew from 0.024 to 0.039. Two calibration districts are not exchangeable with two test districts, so the finite-sample guarantee does not carry over ([Barber et al. 2023](https://doi.org/10.1214/23-AOS2276)).
- **Pooling out-of-fold scores over eight districts fixes most of the shift.** The deployed configuration is four fold models with cross-conformal calibration. It brings 90 % coverage to 0.919 (SSM), 0.885 (NDMI) and 0.914 (depletion), with sharper interval scores for all three targets.
- **Per district** (Hafizabad / Sanghar), 90 % coverage is 0.918 / 0.920 (SSM), 0.897 / 0.877 (NDMI) and 0.933 / 0.894 (depletion). Canopy-water intervals in Sindh remain the weakest point. Advisories therefore read their thresholds from the depletion and SSM intervals.

### 4.3 Spatial generalisation

- **Distance from training data.** Hafizabad test sites, 53–60 km from the nearest training site, reach SSM skill 0.39–0.48. Sanghar test sites, 588–603 km away in Sindh, reach 0.22–0.29. The Qambar Shahdadkot calibration sites (527–574 km) reach 0.11–0.20.
- **Residual dependence.** SSM residuals decorrelate over 11 km once the shared regional signal is removed; the raw series give 183 km. The test districts lie beyond that range from all training data.
- **Design-blind cross-validation.** Each fold model predicts its own held-out district pair. Folds 0, 2 and 3 were never used to evaluate any modelling choice, so they are free of the selection bias that touches the test districts:
  - SSM skill is +0.253 (Okara + Sheikhpura), +0.341 (Bahawalnagar + Sahiwal) and +0.355 (Faisalabad + Sargodha), a mean of **+0.316 ± 0.055**;
  - NDMI skill is +0.280 ± 0.020;
  - depletion skill against FAO-56 is +0.052 ± 0.005.

  The same four fold models score +0.25 to +0.37 on the test districts, and their quantile-averaged ensemble +0.399. Transfer varies with the training districts, and ensembling averages that variation out.

### 4.4 Spatio-temporal holdout

A second model was trained and calibrated only on targets before 1 October 2025, with 6,444 training site-anchors against 9,990 under the spatial protocol. It was tested on Rabi 2025-26 in the test districts. To separate the cost of an unseen season from a harder test window, the spatial-protocol model was scored on exactly the same test cells.

| Model | Training data | SSM skill | NDMI skill | Depletion skill vs FAO-56 | 90 % coverage SSM / NDMI / depletion |
|---|---|---|---|---|---|
| Spatiotemporal model | other districts, before Oct 2025 | +0.228 | +0.299 | +0.026 | 0.886 / 0.824 / 0.892 |
| Spatial-protocol model, same cells | other districts, Oct 2024 – Apr 2026 | +0.328 | +0.319 | +0.035 | 0.912 / 0.835 / 0.915 |

- **Cost of an unseen season.** About 0.10 SSM skill on top of an unseen district, and part of that comes from the smaller training set. The Rabi window itself is also harder than the all-season average (+0.328 against +0.366), because dense wheat canopy lowers radar soil visibility.
- **Physical consistency holds out of time.** The water-balance residual was 0.14 mm/day, and depletion never rose faster than maximum crop ET. The +75 mm counterfactual conserved water to 0.77 mm, and depletion fell in 99.9 % of refillable patches.
- **Plan-known depletion.** With the plan known, RMSE is 6.4 mm, against 6.6 mm for the FAO-56 rollout with the same plan.

### 4.5 Pilot farm prescriptions

![Phase 4 diagnostic](assets/phase4_diagnostic.png)

The Jaranwala pilot farm (44.4 acres of wheat, Faisalabad) was analysed on 10 March 2026. That date closed a heat-and-drought spell during grain fill: maxima of 32.5–33.4 °C, no rain, and ET₀ rising from 3.4 to 4.5 mm/day. Sentinel-2 was 95 % cloudy that day, so the optical anchor is the clear 5 March scene. Sentinel-1 covers the analysis window.

| Zone | Area | P(Dr > RAW), day 1 | Deficit | Prescription | Diesel well |
|---|---|---|---|---|---|
| B | 21.65 ac | 0.95 | 102 mm | 75 mm now (45 mm net) | 64.5 h · 129 L · Rs 40,475 |
| A | 12.82 ac | 0.95 | 93 mm | 75 mm now (45 mm net) | 38.2 h · 76 L · Rs 23,958 |
| C | 9.93 ac | 0.85 | 90 mm | 75 mm now (45 mm net) | 29.6 h · 59 L · Rs 18,557 |

- **Stress and depth.** The ensemble puts every zone past the stress threshold (RAW ≈ 89 mm of a 161 mm TAW) by 11 March. A full refill would need 150–170 mm in one flood. Run through the model, the capped 75 mm irrigation keeps depletion below RAW for the whole forecast week, even at the 95th percentile. On day 7 the median is 68–79 mm and the 95th percentile 76–85 mm.
- **Capacity.** The plan needs 132 pump hours at 1 cusec, about 5.5 days, against a one-day deadline. The advice orders the zones (B first) and puts the canal turn first.
- **No saving this week.** The plan equals the usual whole-field flood, so no water or money is saved, and the engine says so. Its value here is timing, order and avoided stress at the most heat-sensitive stage. Savings arise in weeks when parts of the field need no water, or less than a full flood.
- **Cost of the week.** Diesel Rs 82,990 (264 L, 708 kg CO₂); grid Rs 36,373 (1,259 kWh, 350 kg CO₂); solar Rs 0 at the margin.
- **Two views of the field.** The Phase 1 zone labels and the Phase 3 deficits rank the zones differently. Zone A, labelled *severe stress* from its canopy water relative to biomass, has a smaller root-zone deficit than zone B. The labels read canopy water and surface wetness on the analysis date; the deficit is root-zone storage carried through the season's water balance. The advisory acts on the deficit.
- **Checks.** All nine Phase 4 checks pass:
  - forecast bounds and zone areas;
  - 15/15 arithmetic identities;
  - energy accounting by source;
  - the counterfactual refill;
  - heatmap coverage and Urdu shaping;
  - every HTTP endpoint, the WhatsApp dry-run and the snapshot export.

## 5. Limitations

1. **Depletion is scored against a reanalysis.** The reference is the FAO-56 balance driven by observed weather and SAR-detected irrigation at an assumed 75 mm per event, not soil-moisture probes.
2. **Unknown irrigation limits depletion forecasts.** With the plan unknown, depletion skill over the FAO-56 rollout is +0.03 to +0.05, while a quantile gradient-boosting baseline reaches +0.29. The prescription engine works in scenario mode, where the plan is known.
3. **Surface soil moisture is a relative index.** Change detection gives a 0–1 index, not volumetric water content. Radar sensitivity falls under dense canopy, which is carried as a τ² confidence.
4. **Coverage is empirical, not guaranteed.** Conformal coverage under spatial dependence and district shift is approximate. Canopy-water intervals in Sanghar cover 0.877 at the 90 % level.
5. **Geographic diversity is limited.** Two test districts (6 sites) and one Sindh calibration district stand behind every test number. Skill falls with distance from the training districts.
6. **Labels and assumptions are unvalidated.** Crop labels are rule-based and unvalidated against field surveys. Irrigation events are radar candidates.
7. **Savings are model estimates.** They are counterfactual, measured against a documented practice, and pump discharge, lift and fuel use default to published norms.
8. **Data terms and sensors limit deployment.** The Open-Meteo free tier and the EOX cloudless basemap are licensed for non-commercial use. The record ends before Sentinel-1D became operational, so the radar change-detection references must be re-anchored per platform.

## 6. Deployment roadmap: UAE arid agriculture

The UAE is a harder and more valuable test of the same idea. Farms pump fossil groundwater faster than it recharges, and every litre saved is a litre of strategic reserve.

| Fact | Value | Source |
|---|---|---|
| Agriculture's share of Abu Dhabi groundwater use | **84 %** (1,756 of ~2,100 Mm³/yr), pumped at about 20× natural recharge (2021) | [EAD 2021](https://www.ead.gov.ae/en/Media-Centre/News/022021-Groundwater-Feature) |
| Groundwater quality, Abu Dhabi | 79 % highly saline, 18 % brackish, 3 % fresh. Extraction is 24× recharge; the 2030 target is 16× | [EAD groundwater policy 2023](https://www.mediaoffice.abudhabi/en/environment/environment-agency-abu-dhabi-issues-policy-for-managing-and-protecting-groundwater-in-the-emirate/) |
| Fresh groundwater, UAE Quaternary aquifer | 238 km³ (1969) to about 10 km³ (2015) | [Sherif et al. 2021](https://doi.org/10.3390/w13060864) |
| Date palms | more than 40 million; current practice about 275 L per palm per day, regardless of salinity | [Water management of date palms, Agric. Water Manage. 2019](https://doi.org/10.1016/j.agwat.2018.09.042) |
| Irrigation methods, Abu Dhabi (2018) | drip 92.5 %, flood 5.5 %, bubbler 1.9 %, sprinkler < 0.1 % of 35,250 ha | [SCAD agriculture statistics 2018](https://www.scad.gov.ae/documents/20122/2310653/Agriculture%20Statistics%20-%20ENG_%202018.pdf/fc3a969f-8995-4d0c-1a03-5f6b392f26ba) |
| Climate demand | ET₀ above 2,000 mm/yr against about 50 mm of rain. Monthly mean 2.6 (Jan) to 7.2 mm/day (Jun–Jul); daily peaks around 12 mm | [Agric. Water Manage. 2018](https://doi.org/10.1016/j.agwat.2018.03.006) |
| Measured date-palm Kc | 0.14–0.34 at 8 × 8 m spacing, tracking canopy light interception, against the FAO-56 tabulated 0.95 | [Agric. Water Manage. 2019](https://doi.org/10.1016/j.agwat.2019.05.022) · [FAO-56 Table 12](https://www.fao.org/4/x0490e/x0490e0b.htm) |
| National targets | Water Security Strategy 2036: total demand −21 %, water productivity USD 110/m³. Food Security Strategy 2051: world's best Global Food Security Index | [UAE Water Security Strategy 2036](https://u.ae/en/about-the-uae/strategies-initiatives-and-awards/strategies-plans-and-visions/environment-and-energy/the-uae-water-security-strategy-2036) · [Food Security Strategy 2051](https://u.ae/en/about-the-uae/strategies-initiatives-and-awards/strategies-plans-and-visions/environment-and-energy/national-food-security-strategy-2051) |

What transfers unchanged, and what must change:

1. **Canopy-based crop water use is the main lever.** The measured palm Kc (0.14–0.34) is a third or less of the tabulated 0.95, because orchards are sparse. EvenField's density-coefficient Kcb is computed from observed fractional cover (Allen & Pereira 2009) rather than from a calendar, which is exactly what sparse orchards need. Converted to litres per palm, it puts a defensible number against the flat 275 L/palm/day habit.
2. **Drip, not flood.** Field application efficiency rises to about 90 % for drip ([FAO training manual 4, Table 8](https://www.fao.org/4/t7202e/t7202e08.htm)). The wetted fraction f_w falls, so the FAO-56 soil-evaporation term must be recomputed. Prescriptions become emitter run-times per block instead of flood depths.
3. **Salinity moves into the objective.** With 79 % of groundwater highly saline, the gross depth must include a leaching requirement, and the waterlogging guardrail becomes a salinity guardrail. Phase 1's bare-soil salinity indices and the canopy-water residual already provide the remote-sensing evidence.
4. **Sensing is easier, the physics is not.** Clear skies favour Sentinel-2, and sparse canopies give Sentinel-1 a clear view of the soil (high τ²). But change-detection references and Water Cloud parameters must be refitted on sandy soils, and dust and haze QA must replace fog QA.
5. **Energy and water accounting.** Deep and falling water tables raise the head term ρgQH. Savings are best reported in m³ of fossil groundwater left in the aquifer, the unit of the national targets.

Proposed sequence:
1. **Validation pilot** on research farms with ICBA ([biosaline.org](https://www.biosaline.org/about-icba/vision-and-mission)), checked against soil-moisture probes and sap flow.
2. **Retraining** on UAE date-palm and Rhodes-grass sites, with spatial block cross-validation across emirates and conformal recalibration per region.
3. **Advisories** in Arabic, Urdu and English, matching the farm workforce.
4. **Integration** with well metering, so that the counterfactual savings this paper reports as model estimates become measured ones.

## 7. Reproducibility

Every number in this paper is produced by the repository's verification scripts. Each writes its own metrics files, figures and PASS/FAIL checks:
- `scripts/verify_phase1.py` (sub-field engine);
- `scripts/verify_phase2.py` (dataset, 12 checks);
- `scripts/verify_phase3.py` (ablation, calibration and physics), with `python -m evenfield.models.train_and_ablate --cross-conformal` for the deployed ensemble and `scripts/compare_holdout_windows.py` for the holdout in space and time;
- `scripts/verify_phase4.py` (pilot prescriptions, API and snapshot);
- `frontend/` (`npm run build`), which renders the exported snapshot.

Sources and claims are listed with link-checked references in [PROBLEM_AND_CLAIMS.md](PROBLEM_AND_CLAIMS.md). The model is documented in [MODEL_CARD.md](MODEL_CARD.md) and the dataset in [DATASET_CARD.md](DATASET_CARD.md).

## References

Allen, R.G., Pereira, L.S., Raes, D., Smith, M. (1998). *Crop evapotranspiration*, FAO Irrigation and Drainage Paper 56. https://www.fao.org/4/x0490e/x0490e00.htm ·
Romano, Y., Patterson, E., Candès, E. (2019). Conformalized quantile regression. NeurIPS. https://arxiv.org/abs/1905.03222 ·
Barber, R.F., Candès, E., Ramdas, A., Tibshirani, R. (2023). Conformal prediction beyond exchangeability. *Ann. Stat.* 51(2). https://doi.org/10.1214/23-AOS2276 ·
Gneiting, T., Raftery, A. (2007). Strictly proper scoring rules. *JASA* 102. https://doi.org/10.1198/016214506000001437 ·
Baghdadi, N. et al. (2017). https://doi.org/10.3390/rs9090969 ·
Shukla, S., Marlin, B. (2021). Multi-time attention networks. ICLR. https://arxiv.org/abs/2101.10318 ·
Kazemi, S.M. et al. (2019). Time2Vec. https://arxiv.org/abs/1907.05321 ·
Sainte Fare Garnot, V. et al. (2020). PSE-TAE. CVPR. https://doi.org/10.1109/CVPR42600.2020.01234 ·
Lim, B. et al. (2021). Temporal Fusion Transformers. *IJF* 37(4). https://doi.org/10.1016/j.ijforecast.2021.03.012 ·
Karpatne, A. et al. (2017). Physics-guided neural networks. https://arxiv.org/abs/1710.11431v2 ·
Read, J.S. et al. (2019). Process-guided deep learning. *WRR* 55. https://doi.org/10.1029/2019WR024922 ·
Wagner, W. et al. (1999). https://doi.org/10.1016/S0034-4257(99)00036-X ·
Reinemann, D.J. et al. (1993). Irrigation pumpset efficiency in developing countries: field measurements in Pakistan. https://doi.org/10.13031/2013.25976 ·
Ahmad, I., Choi, M. (2021). https://doi.org/10.3390/agronomy11102006 ·
Mitchell, M. et al. (2019). Model cards for model reporting. https://doi.org/10.1145/3287560.3287596 ·
Brouwer, C., Prins, K., Heibloem, M. (1989). *Irrigation scheduling*, FAO training manual 4. https://www.fao.org/4/t7202e/t7202e08.htm
