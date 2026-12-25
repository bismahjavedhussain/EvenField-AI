# Model card: ST-FusionNet (EvenField AI, Phase 3)

This card follows *Model Cards for Model Reporting* ([Mitchell et al. 2019](https://doi.org/10.1145/3287560.3287596)). Every number comes from files written by [scripts/verify_phase3.py](../scripts/verify_phase3.py) and [src/evenfield/models/train_and_ablate.py](../src/evenfield/models/train_and_ablate.py):

- `outputs/phase3/metrics_spatial_seed0.json`: single-fold ablation;
- `data/phase3/runs/spatial_seed0/crossfit/metrics.json`: deployed cross-conformal ensemble;
- `outputs/phase3/metrics_spatiotemporal_seed0.json`: holdout in space and time.

## Model details

- **Architecture.** A physics-informed spatiotemporal fusion transformer with 319,549 parameters and d = 64. It has:
  - a continuous-time multi-sensor temporal encoder (2 layers) over irregular Sentinel-2, Sentinel-1 and daily FAO-56 tokens, using learnable Fourier encodings of observation age;
  - a spatial encoder over 8 × 8 patches of 40 m (2 layers);
  - a causal 7-day forecast-fusion decoder (2 layers), whose lead tokens carry the ECMWF forecast as issued, an optional irrigation plan and a differentiable FAO-56 dual-Kc rollout;
  - non-crossing quantile heads at 5, 10, 25, 50, 75, 90 and 95 %;
  - a gated depletion head that mixes the FAO-56 prior with a learned state correction;
  - a learnable Water Cloud Model on the SAR tokens.

  Code: [src/evenfield/models/st_fusion_net.py](../src/evenfield/models/st_fusion_net.py).
- **Training.**
  - Optimisation: AdamW (lr 2 × 10⁻³, weight decay 0.02), a cosine schedule with 150 warm-up steps, 3,000 steps × 96 chips, bf16 autocast and gradient clipping at 1.0. There is no early stopping.
  - In 35 % of samples the realised (SAR-detected) irrigation is supplied as a plan, so one network serves both forecasting and scenarios.
  - One run takes 12 min on an RTX 4050 Laptop GPU (6 GB).
- **Loss.**
  - Pinball loss on SSM, the NDMI residual and depletion.
  - Small Huber terms tie ET, drainage and implied irrigation to the FAO-56 reanalysis.
  - Physics terms: the root-zone balance residual (FAO-56 Eq. 85), the ET envelope (Eqs. 71–84), the drainage law (Eq. 88) and an L1 penalty on capillary rise.
- **Deployed configuration.** Four fold models trained by cross-fitting (each fold of 2 districts is held out once), averaged quantile by quantile. Their CQR offsets are calibrated on the pooled out-of-fold scores of all 8 non-test districts, one offset per lead day.
- **Optional stream.** Frozen Clay v1.5 embeddings: a 311.4 M-parameter encoder whose checkpoint SHA-256 is verified against the Hugging Face LFS record, reduced by a 32-component PCA fitted on non-test sites. This stream is evaluated but not deployed (see below).
- **Licences of inputs.**
  - Copernicus Sentinel data (open licence).
  - Sentinel-1 RTC from Planetary Computer / Catalyst (CC BY 4.0).
  - Open-Meteo weather (CC BY 4.0; the free tier is non-commercial).
  - SoilGrids and ESA WorldCover (CC BY 4.0); Clay (Apache-2.0).

  See [ATTRIBUTION.md](../ATTRIBUTION.md).

## Intended use

- **Primary use.** Seven-day sub-field forecasts, with calibrated intervals, of surface soil moisture, canopy water and root-zone depletion for irrigated fields in the Indus plains (Punjab and Sindh). These feed EvenField's irrigation advisories: per-zone depth and timing, tube-well hours, and the Phase 4 energy and water accounting.
- **Scenario use.** Comparing irrigation plans for the same field, for example no irrigation against a prescription. The physics loss enforces the water balance, so counterfactuals conserve water.
- **Out of scope:**
  - automatic control of pumps or canal gates without a person in the loop;
  - crops, climates or irrigation systems outside the training distribution (drip, sprinklers, rainfed or hill agriculture);
  - absolute volumetric soil moisture, because the SSM index is relative;
  - commercial deployment on the Open-Meteo free tier.

## Factors

- **Crop:** wheat, rice, cotton, maize, other, perennial.
- **Region:** Punjab or Sindh, and district.
- **Lead day:** 1–7.
- **Canopy density:** the SAR soil-visibility term τ² falls under dense canopy.
- **Season:** Rabi or Kharif.
- **Irrigation knowledge:** forecast mode (irrigation unknown) or scenario mode (plan known).

## Evaluation data and protocol

- **Test.** 6 sites in Hafizabad (Punjab rice tract) and Sanghar (Sindh cotton). They were never used for training, calibration or model selection.
- **Calibration.** Fold 1 (Qambar Shahdadkot and Vihari, 6 sites) for the single-fold models. Cross-conformal calibration uses out-of-fold scores from all 8 non-test districts.
- **Training.** 18 sites in Okara, Sheikhpura, Bahawalnagar, Sahiwal, Faisalabad and Sargodha, with daily anchors from October 2024 to April 2026.
- **Leakage controls.**
  - Histories end at t0, forecasts were issued at or before t0, and targets fall after t0. A batch audit passed 50/50.
  - Train, calibration and test sites are disjoint.
  - SAR references and normalisation use the 2023-24 calibration year only.
  - Input-normalisation statistics come from training-site inputs over the whole period. The incidence-angle centring constant comes from all sites' acquisition geometry. Neither carries target information.
- **Uncertainty.** A paired cluster bootstrap over 467 site × week blocks gives the 95 % intervals.
- **Holdout in space and time.** Training and calibration targets end before 2025-10-01. Testing is on Rabi 2025-26 in the test districts.

## Metrics (test districts)

### Single fold (physics-informed fusion, calibration on fold 1)

| Target | RMSE | Skill | 90 % interval: raw → CQR coverage | 90 % interval score (CQR) |
|---|---|---|---|---|
| S1 relative SSM (0–1) | 0.213 | +0.366 vs persistence [+0.336, +0.395] | 0.913 → 0.928 | 0.818 |
| S2 NDMI residual | 0.0318 | +0.323 vs persistence | 0.911 → 0.838 | 0.1418 |
| Root-zone depletion (mm) | 20.0 | +0.030 vs FAO-56 rollout | 0.908 → 0.908 | 62.1 |

### Deployed: 4-model ensemble with cross-conformal calibration

| Target | RMSE | Skill | Coverage at 50 / 80 / 90 % | 90 % interval score | 90 % coverage, Hafizabad / Sanghar |
|---|---|---|---|---|---|
| S1 relative SSM (0–1) | 0.207 | +0.399 vs persistence | 0.504 / 0.826 / 0.919 | 0.778 | 0.918 / 0.920 |
| S2 NDMI residual | 0.0310 | +0.360 vs persistence | 0.474 / 0.777 / 0.885 | 0.1332 | 0.897 / 0.877 |
| Root-zone depletion (mm) | 19.9 | +0.037 vs FAO-56 rollout | 0.596 / 0.842 / 0.914 | 55.6 | 0.933 / 0.894 |

### Design-blind cross-validation

Each fold model is scored on its own held-out district pair. Folds 0, 2 and 3 were never used to evaluate any modelling choice.

| Held-out districts | SSM skill | NDMI skill | Depletion skill vs FAO-56 | Same model on the test districts (SSM skill) |
|---|---|---|---|---|
| Okara + Sheikhpura | +0.253 | +0.272 | +0.051 | +0.251 |
| Bahawalnagar + Sahiwal | +0.341 | +0.266 | +0.057 | +0.370 |
| Faisalabad + Sargodha | +0.355 | +0.304 | +0.047 | +0.300 |
| **Mean ± sd (design-blind folds)** | **+0.316 ± 0.055** | **+0.280 ± 0.020** | **+0.052 ± 0.005** | |
| Qambar Shahdadkot + Vihari (used for single-fold calibration) | +0.245 | +0.208 | +0.033 | +0.366 |

### Physical consistency of the median trajectory

| Quantity | Physics-informed | Same network without physics loss |
|---|---|---|
| Mean absolute water-balance residual (mm/day) | 0.15 | 5.41 |
| Depletion rising faster than maximum crop ET (mm/day) | 0.000 | 2.38 |
| +75 mm counterfactual water accounting (mm) | 1.20 | 6.02 |

In the +75 mm counterfactual, depletion falls in 99.5 % of refillable patches and surface SSM rises in 87.9 %. With the realised irrigation supplied as the plan, depletion RMSE is 10.9 mm, against 11.1 mm for the FAO-56 rollout with the same plan.

Learned Water Cloud parameters: A = 0.0922 (prior 0.0950) and B = 0.5274 (prior 0.5513). Its L1 penalty drove capillary rise to about zero: the data gave no evidence for an upward flux at these sites.

### Holdout in space and time

Every training and calibration target precedes 1 October 2025. Testing is on Rabi 2025-26 in the test districts: 570 site-anchors and the same cells for both rows. Calibration is single-fold CQR on fold 1.

| Model | Training data | SSM skill | NDMI skill | Depletion skill vs FAO-56 | 90 % coverage SSM / NDMI / depletion |
|---|---|---|---|---|---|
| Spatiotemporal model | other districts, before Oct 2025 (6,444 site-anchors) | +0.228 | +0.299 | +0.026 | 0.886 / 0.824 / 0.892 |
| Spatial-protocol model, same test cells | other districts, Oct 2024 – Apr 2026 (9,990 site-anchors) | +0.328 | +0.319 | +0.035 | 0.912 / 0.835 / 0.915 |

- **Cost of an unseen season.** About 0.10 SSM skill on top of an unseen district. Part of it comes from the smaller training set.
- **Physical consistency is unchanged:**
  - water-balance residual 0.14 mm/day;
  - depletion never rose faster than maximum crop ET (0.000 mm/day);
  - +75 mm counterfactual accounting 0.77 mm, with depletion falling in 99.9 % of refillable patches.
- **Plan-known depletion.** With the realised irrigation supplied as the plan, RMSE is 6.4 mm, against 6.6 mm for the FAO-56 rollout.
- **Water Cloud parameters** settled at A = 0.0963 and B = 0.5238, again near the priors.

Reproduce with `python scripts/compare_holdout_windows.py` after the two runs.

## Ethical considerations

- **Uncertainty is part of the advice.** The intervals are conformalised and their empirical coverage is reported per district. Where coverage falls short (see below), advisories should widen their safety margin rather than hide the shortfall.
- **Water equity.** Advice that saves pumping on one farm must not be read as permission to divert canal water from tail-end farmers. Advisories work within the existing warabandi turns.
- **Solar pumping.** On solar wells the saving is mostly water rather than money. Without per-event discipline, free pumping invites over-application and waterlogging, so Phase 4 caps solar prescriptions at the root-zone deficit.

## Caveats and recommendations

- **Depletion reference.** Depletion is scored against the FAO-56 reanalysis (observed weather plus SAR-detected irrigation at 75 mm per event), not against soil-moisture probes.
- **Unknown irrigation.** With the irrigation plan unknown, depletion skill over the FAO-56 rollout is small (+0.03 to +0.05). Quantile gradient boosting on 29 features reaches +0.29 by blending the current state with the rollout, and closing that gap is an open research question. Prescriptions use scenario mode, where the plan is known.
- **Conformal coverage** is approximate under spatial and temporal dependence and district shift.
  - Single-fold calibration on two districts lowered NDMI coverage to 0.838.
  - The deployed ensemble restores it to 0.885, with Sanghar at 0.877, still slightly below the 90 % target.
  - Depletion in Sanghar reaches 0.894.
  - Advisories therefore read thresholds from the depletion and SSM intervals, which cover at or near target, and treat canopy-water intervals as indicative.
- **Spatial transfer.**
  - Hafizabad test sites, 53–60 km from the nearest training site, reach SSM skill 0.39–0.48.
  - Sanghar test sites, 588–603 km away, reach 0.22–0.29. Qambar Shahdadkot calibration sites, 527–574 km away, reach 0.11–0.20.
  - New regions need local calibration data before advice is trusted.
- **Limited test diversity.** Two test districts and one Sindh calibration district limit generalisation claims. The design-blind cross-validation adds three more held-out district pairs, and its spread (± 0.055 SSM skill) is the honest uncertainty on transfer.
- **Clay.** The embeddings use 8 of Clay's 10 Sentinel-2 bands, and the reflectance scaling is assumed to match Clay's training data. Frozen tokens at 40 m lowered SSM skill (−0.077 [−0.103, −0.051]), so the stream is not deployed.

<!-- v2:start -->
## Addendum: use in EvenField v2 (December 2026)

v2 does not retrain ST-FusionNet. It uses the network's calibrated quantiles in two new ways, and that use is evaluated here.

**Joint samples.** The calibrated per-patch quantiles are turned into joint samples:
- the initial depletion is drawn through a Gaussian copula with a shared factor per irrigation unit and one for the farm (ρ_unit = 0.54, ρ_farm = 0.38, estimated out of sample in the calibration districts);
- the samples are rolled through the FAO-56 balance under sampled weather;
- the network's quantile samples are reordered to follow the physics ranks (ensemble copula coupling).

On 10,656 chip-anchors in the never-seen test districts:

| Coupling | Energy score (mm) | Variogram score |
|---|---|---|
| ECC (used) | 211.7 [189.0, 234.7] | 239,922 |
| independent | 214.9 [192.7, 237.0] | 253,765 |
| comonotone | 225.5 [200.7, 251.4] | 249,147 |

Both paired differences favour ECC with bootstrap intervals that exclude zero. The marginal calibration is unchanged from v1: 90 % interval coverage 91.9 % (soil moisture), 88.5 % (canopy water) and 91.4 % (depletion).

**State estimates for the season replay.** The replay of Rabi 2025-26 estimates each decision day's state with the holdout-in-time network (trained before October 2025), so nothing from the replayed season leaks into the planner. The deployed four-model ensemble is used only for the pilot week, as in v1.

**What the decisions are sensitive to.** The network's errors enter the plans as the planner's view of the soil. When the December–January Sentinel-2 scenes were withheld from the planner (scenario S04), EvenField irrigated 3,260 m³ more over the season than with full data. Usual practice reads the field rather than satellite images, so it is unchanged, and EvenField's value against it fell to Rs 525 per acre from Rs 951.

**Caveats for v2 use.**
- The truth in the replay is the FAO-56 simulator. Driven by the farmer's detected irrigation, it reproduces the reanalysis to a mean of 0.003 mm, but it is not a field measurement.
- The probabilities are only as good as the weather-error library behind them, which is built from six training districts' as-issued forecasts.
<!-- v2:end -->
