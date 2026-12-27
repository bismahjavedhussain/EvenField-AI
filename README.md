# EvenField AI

**Sub-field hydrological intelligence for arid and semi-arid agriculture.** EvenField AI fuses Sentinel-2 optical imagery, Sentinel-1 C-band radar, weather forecasts and FAO-56 physics, and needs no field hardware. From these it:

- splits a farm into management zones and reads canopy water, surface soil moisture and irrigation behaviour per zone;
- forecasts root-zone water stress 7 days ahead at 40 m, with calibrated uncertainty;
- tells the farmer *when*, *how much* and *where* to irrigate, in Urdu or English over WhatsApp, with tube-well hours and the cost by well type.

**Try the dashboard:** [even-field-ai.vercel.app](https://even-field-ai.vercel.app), on a computer, a tablet or a phone. It shows the pilot farm and 39 simulated demonstration farms, each a replay of a past season, ten of them on fields that the government's crop survey visited. Adding a farm and running the model need the EvenField server, which runs locally ([live mode](#many-farms-pick-a-farm-run-the-model-read-its-dashboard)).

**Results so far (replays of the 2025-26 seasons on 40 farms, not field trials):** against flooding on demand, EvenField used a median 7 % less water on wheat (22 farms), 32 % on cotton (7), 45 % on maize (3) and 13 % on rice (7). On the pilot farm it saved 6,724 m³ of water (9.8 %) and 139 litres of diesel, and secured 99.9 % of the expected wheat. Some farms come out behind usual practice; [docs/farms/COVERAGE.md](docs/farms/COVERAGE.md) has every farm.

The evidence behind every claim (problem statistics, sensor facts, methods, licences) is in [docs/PROBLEM_AND_CLAIMS.md](docs/PROBLEM_AND_CLAIMS.md), with link-checked sources.

> **Status:** all 5 phases are complete.
> - Phase 1: multi-sensor ingestion and the sub-field spatial engine.
> - Phase 2: a physics-informed, leakage-free dataset of 30 sites in 10 districts, about 266k samples. See its [dataset card](docs/DATASET_CARD.md).
> - Phase 3: ST-FusionNet, a physics-informed spatiotemporal fusion transformer with conformally calibrated 7-day forecasts. See its [model card](docs/MODEL_CARD.md).
> - Phase 4: a prescription engine (per-zone timing, depth, litres per acre, tube-well hours and PKR), an async FastAPI service, and WhatsApp advisories in Urdu and English.
> - Phase 5: a dark command-centre interface (Next.js, deck.gl, MapLibre) and the [technical whitepaper](docs/TECHNICAL_PAPER.md).

![Phase 1 diagnostic](docs/assets/phase1_diagnostic.png)

## In brief: data, model, plans and evaluation

- **Data.** Sentinel-2 optical imagery reads canopy greenness and canopy water. Sentinel-1 C-band radar senses surface soil moisture, through cloud. ECMWF weather forecasts, SoilGrids soil texture and FAO-56 crop-water physics are fused with them on one 10 m grid. The training set has 30 sites of 1.28 km in 10 districts of Punjab and Sindh, about 266,000 samples. It is built leakage-free: every feature is taken as of its date, the radar references come from a separate calibration year, and the forecasts were issued before the day they forecast ([dataset card](docs/DATASET_CARD.md)).
- **Model.** ST-FusionNet (319,549 parameters) is a physics-informed spatiotemporal fusion transformer. For every 40 m patch and each of the next 7 days it forecasts seven quantiles of surface soil moisture, canopy water and root-zone depletion ([model card](docs/MODEL_CARD.md)).
- **Why physics-informed.** A model used to compare irrigation plans must not create or destroy water when asked what an extra flood would do. Physical consistency is therefore a requirement rather than a refinement. The FAO-56 water-balance term in the loss cuts the median forecast's imbalance from 5.41 to 0.15 mm a day, and a +75 mm counterfactual conserves water to 1.2 mm, against 6.0 mm without the term.
- **Calibrated uncertainty.** Conformalized quantile regression, cross-conformal over 8 districts with a 4-model ensemble. It is tested in Hafizabad and Sanghar, two districts never used for training, calibration or model selection, where the 90 % intervals cover 0.919 of surface-moisture outcomes, 0.885 of canopy-water outcomes and 0.914 of root-zone outcomes.
- **Plans.** A mixed-integer optimiser (HiGHS) turns the probabilities into an hour-by-hour pumping schedule within each farm's limits: one tube well watering one unit at a time, the weekly canal turn, a diesel, grid or solar pump, and at most 75 mm per watering. The full FAO-56 simulator chooses the plan to issue. The farmer gets the killas, the hours and the clock times, in Urdu or English.
- **Evaluation.** Season-long replays of 2025-26 on 40 farms compare every plan against flooding on demand (the usual practice), a fixed calendar, a deterministic plan and perfect foresight ([results by crop](#many-farms-pick-a-farm-run-the-model-read-its-dashboard), [every farm](docs/farms/COVERAGE.md)).
- **Where it falls short.** Two of the ten surveyed-field farms, both wheat, come out behind usual practice. On Faisalabad the plan split the water into 22 light waterings against 7 floods. The optimiser does not yet count the extra soil evaporation that its own light, frequent waterings cause, although the simulator that chooses the plan does. On Qambar Shahdadkot it used 7 % less water but gave up 0.57 maunds of wheat an acre. On both farms perfect foresight is behind usual practice too. Every result here is a simulation of a past season, not a measured saving.

---

## Quickstart

Requires Python ≥ 3.12. It is tested on 3.14 under Windows 11 with an RTX 4050.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
python -m pip install -U pip
pip install -r requirements-cuda.txt   # optional: CUDA 13.2 build of PyTorch (used from Phase 3); skip on CPU-only machines
pip install -r requirements.txt        # fully pinned, conflict-free lock (validated with `pip check`)
pip install -e . --no-deps

python scripts/verify_phase1.py        # full pipeline on the pilot farm; ends with a PASS/FAIL table
pytest                                 # offline test suite (synthetic, about 5 s)
pytest -m network                      # live ingestion test against Planetary Computer
python scripts/check_claim_links.py    # validates every source link in the evidence register
```

No API keys are required. Sentinel data comes from the Microsoft Planetary Computer STAC API with anonymous SAS signing. Weather comes from Open-Meteo (free tier, non-commercial use only; see [Licensing](#data-and-licensing)).

The first run fetches about 2 years of Sentinel-2 and Sentinel-1 data for the field. That takes roughly 4 minutes and the result is cached under `data/cache/`. Later runs take about 20 s.

```bash
python scripts/verify_phase1.py --date 2026-02-20          # any analysis date
python scripts/verify_phase1.py --aoi my_farm.geojson      # any farm polygon (WGS84 GeoJSON)
python scripts/verify_phase1.py --s1-source grd            # force the in-house Sentinel-1 GRD calibration chain
```

## Pilot farm

`configs/aoi/punjab_pilot_farm.geojson` is a **44.4-acre (17.96 ha) wheat farm in Jaranwala tehsil, Faisalabad**, in the Lower Chenab Canal command.

- **Boundary:** digitised from Sentinel-2 along two adjacent 25-acre *murabba* squares of the Lyallpur canal-colony grid. The grid orientation (35°) was measured with a structure tensor.
- **Crop:** confirmed as wheat phenologically. The land was bare at sowing (5 Dec 2025) and in dense canopy by 5 Mar 2026, with an NDVI gain above 0.45 on 91% of the block. A non-wheat parcel and the farmstead are excluded.
- **Sentinel-1 coverage:** every scene from all three tracks (100A, 107D, 173A) covers the whole farm.

## Phase 1 result: pilot farm, 10 March 2026

The analysis date fell inside a real heat-and-drought spell. Faisalabad saw maxima of 32.5–33.4 °C, no rain, and ET₀ rising from 3.4 to 4.5 mm/day. Sentinel-2 was **95% cloud** on the day, so the optical anchor is the clear 5 March scene and Sentinel-1 covers 10 March itself (latest pass 2.5 days earlier).

| Zone | Area | Diagnosis (evidence-gated) |
|---|---|---|
| **Z1 Severe Stress · High-ET Deficit** | 12.8 ac (29%) | Canopy water well below what its biomass predicts (NDMI-residual d = −3.3) and drying. NDVI peaked **22 days later** than the rest of the field, so this is a later-sown block that is still green but short of water, not early senescence. SAR wetness is ambiguous under the dense canopy (τ² 0.31), which is stated, not hidden. |
| Z2 Optimal | 21.6 ac (49%) | Canopy water and vigour above field level. SAR surface drier than the field. |
| Z3 Optimal | 9.9 ac (22%) | Canopy water at field level. SAR surface currently **wetter** than the field (d = +2.3), consistent with a recent rotation turn. |

- **Data:** 157 Sentinel-2 days (25 clear in-season scenes) and 172 Sentinel-1 RTC acquisitions on tracks 100A / 107D / 173A. Incidence angles from annotations are 33.2° / 36.0° / 44.7°; the merged revisit is 4.0 days.
- **Phenology:** green-up 7 Dec 2025, NDVI peak 16 Feb 2026, grain fill at analysis (1,481 °C·d since green-up). This matches the sourced Faisalabad calendar.
- **SAR physics:** incidence slope β = −0.11 dB/°.
  - **Physical validation:** ΔSSM rises with interval rainfall (Spearman ρ = +0.25, p = 9×10⁻⁴, n = 169 same-track pairs).
  - **Irrigation behaviour:** two candidate wetting events this season (18 Dec, 18 Jan). The season-integrated wetting uniformity has a DU_lq analogue of 0.53.
- **Zoning:** spatial regularisation cut fragmentation from 25 to 18 patches. Over c = 2–5, FPI favours more zones and NCE fewer; Fridgen's smaller-c rule gives k = 3. The silhouette is about 0.18, which is typical for continuous within-field variation.

## What Phase 1 does

```
FieldAOI ──► MultiSensorFetcher ──► MultiSensorStack ──► BiophysicalEngine ──► FieldDiagnosis ──► GeoTIFF / GeoJSON / JSON / figure
             S2 L2A + S1 RTC(GRD)    one 10 m UTM grid     indices · phenology    zones + evidence
             + Open-Meteo            masks + provenance    SAR physics · zoning
```

| Stage | Method | Source |
|---|---|---|
| Grid | 10 m UTM GeoBox snapped to the S2 pixel lattice, so 10 m bands load with zero resampling | ESA S2 MGRS tiling |
| S2 radiometry | Offset −1000 applied by **processing baseline** (≥ 04.00), not by date. Raw DNs forced (PC metadata is inconsistent) | ESA SentiWiki; PC issues #134, #513 |
| S2 QA | SCL valid {4, 5}. Cloud and shadow buffer, fog/haze test (AOT + blue temporal z-score), swath-edge trimming, per-field clear fraction | ESA SentiWiki; Baetens 2019; Zekoll 2021 |
| Indices | NDVI, NDMI/NDII (B8A/B11), NDRE (B8A/B05), SAVI, MSAVI2. Salinity SI and BI computed on an automatically selected **bare-soil date** | Rouse 1974; Hardisky 1983; Barnes 2000; Huete 1988; Qi 1994; Khan 2001/2005 |
| Canopy water | **NDMI residual**: NDMI beyond what biomass (MSAVI2) explains, plus its 45-day trend | Hunt & Rock 1989 caveat |
| Phenology | Whittaker smoother with upper-envelope reweighting. Green-up is the largest-rise trough, plus peak, stage and growing degree-days | McMaster & Wilhelm 1997 |
| SAR speckle | Quegan–Yu multi-temporal filter **per track**, then a Lee MMSE filter with estimated ENL | Quegan & Yu 2001; Lee 1980 |
| Geometry | Incidence angle per track from the **GRD annotation geolocation grid**, cross-checked with θ = asin((A_β/A_σ)²) | ESA S1 calibration note |
| Vegetation | Water Cloud Model (Baghdadi 2017 priors A = 0.0950, B = 0.5513), with a validity domain. **τ² kept as a per-pixel soil-visibility confidence** | Attema & Ulaby 1978; Baghdadi 2017 |
| Soil moisture | Per-pixel incidence normalisation to 40° (slope β estimated across 3 tracks), track merge (about 4-day revisit), change detection with 10th/90th percentiles and a 1.2 dB sensitivity mask | Wagner 1999; Bauer-Marschallinger 2019 |
| Irrigation | Bazzi-rule candidate wetting events (ΔVV ≥ +1 dB, no rain, no regional wetting), per-zone wetting recency, SAR wetting-uniformity map and a DU_lq analogue | Bazzi 2020/2022; Merriam & Keller 1978 |
| Zoning | Robust z-scores, PCA whitening (equivalent to the Mahalanobis metric), **FCM_S1** spatially regularised fuzzy c-means, k chosen by FPI/NCE, 0.25 ha minimum mapping unit | Chen & Zhang 2004; Fridgen 2004; Odeh 1992 |
| Semantics | Cohen's-d evidence gates. Waterlogging must be shown **while the soil was visible** (τ² ≥ 0.5). Per-zone phenology offsets. Honest "homogeneous" flag | Cohen 1992 |

### Outputs (`outputs/`)

| File | Content |
|---|---|
| `phase1_diagnostic.png` | 6000 px telemetry figure: 8 maps, zone map, zone signature, season trajectory, HUD sidebar |
| `phase1_indices.tif` | Multi-band float32 GeoTIFF of every pixel-level layer, with band descriptions |
| `phase1_zones.geojson` | WGS84 zone polygons clipped to the field, with label, diagnosis, acreage, means, effect sizes and context |
| `phase1_report.json` | Full provenance: scene IDs, baselines, tracks, incidence angles, model selection, QA, timings |
| `phase1_timeseries_*.csv` | Field-level optical and SAR time series (inputs for the Phase 2 dataset builder) |

## Phase 2: physics-informed, leakage-free dataset

![Phase 2 diagnostic](docs/assets/phase2_diagnostic.png)

```bash
python scripts/fetch_phase2_sites.py --workers 3   # ~2.5 years of S2 + S1 for 30 sites (resumable, cached)
python scripts/prewarm_weather.py                  # Open-Meteo archive + archived ECMWF forecasts (rate-limit aware)
python scripts/verify_phase2.py                    # build 30 site cubes + manifest, then run 11 checks and the figure
```

| Component | What it does | Verified result |
|---|---|---|
| Sites | 30 chips of 1.28 km sampled automatically from ESA WorldCover (≥ 85% cropland) in 10 districts across Punjab and Sindh | 30/30 built; 2.0 GB of NetCDF cubes |
| Time design | Calibration year (Oct 2023–Sep 2024) used *only* for SAR normalisation; dataset window Oct 2024–Apr 2026 (single-platform S1A) | — |
| FAO-56 | Penman–Monteith ET₀ and VPD, Tables 11/12/17/19/22 for Pakistani wheat, cotton, rice and maize, dual-Kc root-zone balance, ponded rice | Example 18 reproduced (3.880 mm/d); ET₀ vs Open-Meteo r = 0.992, bias −0.06, RMSE 0.30 mm/d over 18,660 site-days; mass balance closes exactly |
| Satellite Kcb | Density-coefficient method (Allen & Pereira 2009) with fc = 1.26·NDVI − 0.18 | Median r = 0.989 against the published wheat Kcb–NDVI regression. The observed canopy peaks 3–4 weeks after the FAO Table 11 calendar |
| Crop typing | Phenology rules + S1 transplanting flood + Xiao optical flood signal | Punjab Rabi median wheat share 83%. District patterns are coherent: Okara maize, Sanghar cotton, rice tract rice |
| Irrigation | Patch-level Bazzi-rule events feeding a "detected" irrigation scenario | FAIS-01 wheat: pre-sowing (Nov), crown-root irrigation (late Dec) and grain fill (Mar–Apr) recovered from radar alone |
| Forecasts | Archived ECMWF IFS runs at leads 1–7 (Open-Meteo Previous Runs API) | 100% coverage; ET₀ RMSE rises from 0.39 mm/d (lead 1) to 1.14 mm/d (lead 7) |
| Splits | Hafizabad + Sanghar held out as test; 4 geographically coherent CV folds; Rabi 2025-26 available as a temporal holdout | Min train–test distance 53 km vs a 17 km e-folding length of SSM anomalies with the regional signal removed |
| Leakage | As-of NDVI, calibration-year SAR references and texture, forecasts issued ≤ t0 | 40/40 random samples pass the causality audit |
| Samples | Daily anchors × 16 chips | 16,650 site-anchors ≈ 266,400 samples; median 98% have an S1 target within 7 days |

## Phase 3: physics-informed spatiotemporal fusion transformer

![Phase 3 diagnostic](docs/assets/phase3_diagnostic.png)

```bash
python scripts/extract_clay_embeddings.py        # frozen Clay v1.5 embeddings (checkpoint SHA-256 verified; cached)
python scripts/verify_phase3.py                  # tensor store, 6-variant ablation, baselines, conformal calibration, figures, checks
python -m evenfield.models.train_and_ablate --variants pi_fusion --cross-conformal      # 4 fold models, calibration over 8 districts
python -m evenfield.models.train_and_ablate --variants pi_fusion --protocol spatiotemporal --no-baselines
python scripts/compare_holdout_windows.py         # spatial-protocol model on the same Rabi 2025-26 test cells
```

ST-FusionNet ([src/evenfield/models/st_fusion_net.py](src/evenfield/models/st_fusion_net.py), 319,549 parameters) forecasts, for every 40 m patch and each of the next 7 days, seven quantiles (5–95 %) of three quantities:

- Sentinel-1 relative surface soil moisture (SSM);
- the Sentinel-2 NDMI residual (canopy water beyond what biomass explains);
- FAO-56 root-zone depletion.

It also outputs the fluxes behind that depletion: actual ET, drainage, capillary rise, and the irrigation implied by the trajectory.

- **Continuous-time multi-sensor encoder.** Irregular Sentinel-2, Sentinel-1 and daily FAO-56 tokens are merged per patch with learnable Fourier encodings of each observation's age, so there is no resampling or gap-filling. Radar tokens pass through a differentiable Water Cloud Model whose A and B start at the Baghdadi et al. priors and are learned.
- **Spatial attention** runs over the 8 × 8 patches of each 320 m chip.
- **Forecast-fusion decoder.** One causal token per lead day carries:
  - the ECMWF forecast as issued;
  - an optional irrigation plan;
  - a differentiable FAO-56 dual-Kc rollout, which is the physics prior for depletion.
- **Physics-informed loss.** Every sample, labelled or not, carries:
  - the FAO-56 root-zone balance residual (Eq. 85);
  - the ET envelope (Eqs. 71–84);
  - the drainage law (Eq. 88);
  - an L1-sparse capillary-rise term.
- **Calibrated intervals.** Conformalized quantile regression with one offset per lead day (Mondrian). Two calibrations are compared: a single fold (2 districts), and cross-conformal calibration that pools out-of-fold scores from all 8 non-test districts for a 4-model ensemble. The ensemble is the deployed configuration.

**Evaluation.** Training uses 18 sites in 6 districts. Single-fold calibration uses fold 1 (Qambar Shahdadkot, Sindh, and Vihari, Punjab). Testing uses **Hafizabad and Sanghar, never seen in training, calibration or model selection**. All variants share one fixed 3,000-step schedule with no early stopping. The 95 % intervals are a paired cluster bootstrap over 467 site × week blocks.

| Model | SSM skill vs persistence [95 % CI] | NDMI-residual skill | Root-zone depletion RMSE (mm) | Depletion skill vs FAO-56 rollout | 90 % coverage SSM / NDMI / depletion | Counterfactual water accounting (mm) |
|---|---|---|---|---|---|---|
| Persistence (last observation) | 0 (RMSE 0.267) | 0 (RMSE 0.0387) | 20.1 | – | 0.896 / 0.835 / 0.864 | – |
| FAO-56 rollout under the forecast | – | – | 20.3 | 0 | – / – / 0.882 | 0 |
| Quantile gradient boosting (29 features) | +0.293 | +0.315 | **17.1** | **+0.288** | 0.925 / 0.853 / 0.887 | – |
| Optical only (S2) | +0.088 [+0.026, +0.146] | +0.340 | 45.0 | −3.66 | 0.951 / 0.823 / 0.843 | 49.4 |
| Optical + SAR | +0.284 [+0.242, +0.327] | +0.354 | 42.1 | −3.32 | 0.848 / 0.751 / 0.792 | 34.0 |
| + FAO-56 inputs, no physics loss | +0.354 [+0.324, +0.386] | +0.337 | 19.5 | +0.076 | 0.910 / 0.846 / 0.906 | 6.0 |
| **Physics-informed fusion** | **+0.366 [+0.336, +0.395]** | +0.323 | 20.0 | +0.030 | 0.928 / 0.838 / 0.908 | **1.2** |
| PI fusion + Clay v1.5 (frozen) | +0.288 [+0.251, +0.326] | +0.340 | 20.0 | +0.028 | 0.917 / 0.872 / 0.916 | 0.9 |
| PI fusion, no weather forecast | +0.367 [+0.340, +0.395] | +0.307 | 21.2 | +0.038 | 0.916 / 0.841 / 0.868 | 0.8 |
| **Deployed: 4-model ensemble, cross-conformal** | **+0.399** | **+0.360** | 19.9 | +0.037 | **0.919 / 0.885 / 0.914** | – |

What the ablation shows:

- **Each sensor stream adds skill.** Radar is decisive for surface moisture: optical + SAR beats optical only by +0.196 SSM skill. FAO-56 inputs add a further +0.070. Without physics inputs, depletion cannot be forecast at all (RMSE 42–45 mm).
- **The physics loss buys physical consistency, not raw skill.** Against the same network without it, SSM skill changes by +0.011 [−0.009, +0.030], which is not significant. But the median trajectory closes the water balance to 0.15 mm/day instead of 5.41 mm/day. Depletion increases faster than the maximum crop ET drop from 2.38 mm/day to 0.000. A +75 mm counterfactual conserves water to 1.2 mm, against 6.0 mm without the loss and 34 mm for optical + SAR. In that counterfactual, depletion falls in 99.5 % of refillable patches and surface SSM rises in 87.9 %. For a system built to compare irrigation plans, consistency is the requirement.
- **Unknown irrigation limits depletion forecasts.** With the plan known, the Phase 4 prescription setting, depletion RMSE is 10.9 mm, against 11.1 mm for the FAO-56 rollout with the same plan. With the plan unknown, every network beats the rollout only modestly (+0.03 to +0.08). Gradient boosting does better (+0.29) by blending the current state with the rollout. This open problem is documented in [research/README.md](research/README.md).
- **Weather forecasts help the root zone, not the surface.** The ECMWF forecast as issued lowers depletion RMSE from 21.2 mm (trailing-mean weather) to 20.0 mm; perfect weather gives 19.3 mm. Surface SSM skill is unchanged (+0.367 vs +0.366), because surface wetting in these plains is driven by irrigation rather than rain.
- **Frozen foundation embeddings did not help at 40 m.** Clay v1.5 tokens lowered SSM skill by 0.077 [0.051, 0.103] and raised NDMI skill by 0.017.
- **Calibration across districts needs more than two calibration districts.** Single-fold CQR moved the raw NDMI coverage of 0.911 *down* to 0.838 (and SSM from 0.913 up to 0.928), because two calibration districts are not exchangeable with two test districts. Cross-conformal calibration over 8 districts, with the 4-model ensemble, gives coverage of 0.919 (SSM), 0.885 (NDMI) and 0.914 (depletion), with sharper interval scores. Per district, coverage is 0.918 / 0.920 (SSM) and 0.897 / 0.877 (NDMI) for Hafizabad / Sanghar.
- **Design-blind cross-validation.** Each of the three districts pairs below was never used to evaluate any modelling choice; each is predicted by a model trained on the other folds:
  - SSM skill +0.253 (Okara + Sheikhpura), +0.341 (Bahawalnagar + Sahiwal), +0.355 (Faisalabad + Sargodha): mean **+0.316 ± 0.055**;
  - NDMI skill +0.280 ± 0.020;
  - depletion skill against FAO-56 +0.052 ± 0.005.
  Single fold models score +0.25 to +0.37 on the test districts, so results vary with the training districts, and the ensemble averages that out.
- **Spatial transfer.** Hafizabad test sites, 53–60 km from the nearest training site, reach SSM skill 0.39–0.48. Sanghar test sites, 588–603 km away in Sindh, reach 0.22–0.29; the Qambar Shahdadkot calibration sites (527–574 km) reach 0.11–0.20. Once the regional signal is removed, SSM residuals decorrelate over 11 km (183 km raw).
- **Learned Water Cloud parameters.** A = 0.0922 (prior 0.0950) and B = 0.5274 (prior 0.5513).

**Holdout in space and time.** A second model was trained and calibrated only on targets before 1 October 2025, with 6,444 training site-anchors against 9,990 under the spatial protocol. It was then tested on Rabi 2025-26 in the two test districts:

- SSM skill +0.228, NDMI skill +0.299, and depletion skill +0.026 against the FAO-56 rollout;
- 90 % coverage of 0.886 / 0.824 / 0.892 with single-fold CQR.

On exactly the same test cells, the spatial-protocol model scores +0.328 / +0.319 / +0.035. That model trained on Rabi 2025-26 in other districts ([scripts/compare_holdout_windows.py](scripts/compare_holdout_windows.py)). An unseen season therefore costs about 0.10 SSM skill on top of an unseen district, and part of that comes from the smaller training set.

Physical consistency held in this run as well: the water-balance residual was 0.14 mm/day, the +75 mm counterfactual conserved water to 0.77 mm, and depletion fell in 99.9 % of refillable patches.

Model card: [docs/MODEL_CARD.md](docs/MODEL_CARD.md).

## Phase 4: decision engine, API and farmer advisories

![Phase 4 diagnostic](docs/assets/phase4_diagnostic.png)

<p align="center"><img src="docs/assets/phase4_card_ur.png" width="300" alt="Urdu WhatsApp map card"> <img src="docs/assets/phase4_card_en.png" width="300" alt="English WhatsApp map card"></p>

```bash
python scripts/verify_phase4.py --prepare-only   # build the pilot field's site cube and tensors (CPU + network)
python scripts/verify_phase4.py                  # analyse, prescribe, render, smoke-test the API, export the UI snapshot
uvicorn evenfield.api.main:app --port 8000        # interactive docs at http://localhost:8000/docs
```

**Prescription engine** ([src/evenfield/engine/prescription_engine.py](src/evenfield/engine/prescription_engine.py)). It turns the conformalised depletion quantiles of the deployed Phase 3 ensemble into four decisions per zone:

- **When:** the first day on which P(Dr > RAW) reaches the farmer's risk setting (cautious 0.2, balanced 0.5, water-saving 0.8).
- **How much:** the deficit to refill (FAO-56), divided by the 60 % application efficiency of surface irrigation, in 5 mm steps.
  - One irrigation applies at most the recommended 75 mm.
  - FAO-56 only requires the net depth to stay at or below the depletion, so a deeper deficit is refilled over later turns, each re-forecast.
- **How long:** tube-well hours from the pump discharge (1 cusec by default, or derived from engine power and lift). The total is checked against the time left before stress.
- **What it costs:** energy, PKR and CO₂ by well type:
  - diesel: fuel use measured in the field, priced at the OGRA rate;
  - grid: wire-to-water physics, priced at the NEPRA tariff;
  - solar: zero marginal cost.

  Every figure derives from the rounded depth, hours, litres and kWh the farmer is told, so the advice multiplies out exactly.

Savings are counted against the documented practice: a uniform 75 mm flood of the whole field once any part needs water. Guardrails cover waterlogging, canal turns first, solar depths capped at the deficit, and pumping capacity.

**API** ([src/evenfield/api/main.py](src/evenfield/api/main.py)). An async FastAPI service:
- strict GeoJSON validation and background analysis jobs;
- on-the-fly raster-to-vector heatmaps (`rasterio.features.shapes`, clipped and reprojected to WGS84);
- prescriptions with scenario trajectories;
- Urdu and English advisories, as text and as SSML audio scripts;
- PNG map cards and the command-centre snapshot;
- WhatsApp sending and webhooks.

**WhatsApp** ([src/evenfield/api/whatsapp.py](src/evenfield/api/whatsapp.py)). The Cloud API is called directly:
- text, reply buttons, uploaded map cards, and templates for use outside the 24-hour window;
- webhooks are verified with `X-Hub-Signature-256` (constant-time HMAC-SHA256);
- with no credentials, the client runs in dry-run mode and returns the exact Graph API payloads.

**Pilot result: Jaranwala, issued 10 March 2026.** After the heat-and-drought spell at grain fill, the ensemble puts every zone past the stress threshold by Wednesday 11 March. RAW is about 89 mm of a 161 mm TAW.

| Zone | Area | Stress risk, day 1 | Deficit | Prescription | Diesel well |
|---|---|---|---|---|---|
| B | 21.65 ac | 95 % | 102 mm | 75 mm now (45 mm net) | 64.5 h · 129 L · Rs 40,475 |
| A | 12.82 ac | 95 % | 93 mm | 75 mm now (45 mm net) | 38.2 h · 76 L · Rs 23,958 |
| C | 9.93 ac | 85 % | 90 mm | 75 mm now (45 mm net) | 29.6 h · 59 L · Rs 18,557 |

- **Depth.** A full refill would take 150–170 mm in a single flood. In scenario mode, the capped irrigation keeps depletion below RAW for the whole forecast week, even at the 95th percentile. On day 7 the median is 68–79 mm and the 95th percentile 76–85 mm.
- **Order.** The field needs 132 pump hours at 1 cusec, about 5.5 days. The advice therefore starts with zone B and puts the canal turn first.
- **Savings.** This week's plan matches the usual whole-field flood, so no water or PKR is saved. The value is the timing, the order and the stress avoided.
- **Cost of the week.** Diesel Rs 82,990 (264 L, 708 kg CO₂); grid Rs 36,373 (1,259 kWh, 350 kg CO₂); solar Rs 0.
- **Checks.** All 9 pass:
  - forecast bounds and zone areas;
  - 15/15 arithmetic identities;
  - energy accounting by source;
  - the counterfactual refill;
  - heatmap coverage and Urdu shaping;
  - every HTTP endpoint, the WhatsApp dry-run and the command-centre snapshot.

## Phase 5: spatial intelligence command centre and technical whitepaper

![Command centre](docs/assets/phase5_command_center.png)

```bash
cd frontend && npm install && npm run build && python -m http.server 3000 -d out
# reproducible views: http://localhost:3000/?lang=ur&lead=5&scenario=prescription&energy=solar
```

The command centre ([frontend/](frontend/README.md)) is built with Next.js 16, deck.gl 9 and MapLibre, and needs no paid map token. It shows:
- 3D-extruded 40 m depletion columns, coloured by depletion relative to the stress threshold, over the field's own Sentinel-2 scene and an EOX cloudless basemap;
- a 7-day scrubber contrasting *if un-irrigated* with *following EvenField*, the model re-run with the plan;
- HUD cards for the prescription (with the pumping-capacity warning), the ETc water balance, SAR soil moisture with canopy transmissivity, calibrated confidence, and water and PKR returns;
- a live preview of the farmer's WhatsApp advisory in Urdu Nastaliq or English.

It reads one snapshot document, either the bundled pilot export or `GET /v1/fields/{id}/snapshot` from the live API. Signed satellite URLs never reach the browser.

<p align="center"><img src="docs/assets/phase5_command_center_ur.png" width="720" alt="Command centre in Urdu, following the prescription"></p>

The Urdu view above follows the prescription on day 5. [The full-page capture](docs/assets/phase5_command_center_full.png) shows every card.

The technical whitepaper ([docs/TECHNICAL_PAPER.md](docs/TECHNICAL_PAPER.md)) covers:
- the problem and the leakage-free study design;
- ST-FusionNet and its physics-informed loss;
- the ablation in never-seen districts and the calibration across districts;
- spatial and temporal generalisation and the pilot prescriptions;
- limitations, and a deployment roadmap for UAE arid agriculture.

<!-- v2:start -->
## v2: hour-by-hour plans in killas, scored over a whole season

![The EvenField command centre: Overview](docs/assets/ui_overview.png)

<p align="center"><img src="docs/assets/ui_week.png" width="49%" alt="This week: the farm, tonight's action and the plan by unit"> <img src="docs/assets/ui_compare.png" width="49%" alt="Compare: water against wheat at risk, and the farm under both plans"></p>
<p align="center"><img src="docs/assets/ui_season.png" width="49%" alt="Season: soil water against the stress line, playing on the farm"> <img src="docs/assets/ui_urdu.png" width="49%" alt="This week in Urdu"></p>

The command centre has five tabs, each answering one question: what EvenField did for this farm (Overview), what to do and when (This week), how the season went (Season), why this is the better plan (Compare), and whether the numbers can be trusted (Accuracy). It works in English and Urdu, in light and dark themes. The design rules are in [DESIGN.md](DESIGN.md), and the redesign record is in [docs/ui/](docs/ui/REDESIGN_REPORT.md).

v2 turns the forecast into a plan a farmer can follow and measures what it is worth. The full write-up is [docs/TECHNICAL_PAPER_V2.md](docs/TECHNICAL_PAPER_V2.md), and the build record is in [docs/v2/](docs/v2/PROGRESS.md).

**What is new**
- **Joint probabilities.** Weather, soil state and soil properties are sampled together and coupled to the calibrated forecasts by ensemble copula coupling, so every named probability agrees with every other. In the two never-seen districts it beats independent and comonotone coupling on both proper scores.
- **Killas and irrigation units.** The farm's 48 killas (one-acre canal-colony plots) form four contiguous units of 11.9, 12.9, 10.8 and 8.7 acres.
- **An hour-by-hour plan.** A MILP (HiGHS) schedules one tube well and the weekly canal turn for diesel, grid and solar wells, and the full FAO-56 simulator picks the plan to issue. The farmer gets killas, hours per killa and clock times, in Urdu or English.
- **A season replay.** Rabi 2025-26 is replayed for every policy, against both a usual-practice rule and the farmer's own radar-detected irrigation, with five scenarios, sensitivity runs on five assumptions and repeated sampling seeds. Agronomic rules (a crown-root water, no water in the last two weeks) apply to every planning policy. Every number comes from `results/registry.jsonl`, and every default from `configs/assumptions.yaml`.

**Season result** (pilot farm, diesel well, against usual practice):

| Water saved | Diesel saved | CO₂ avoided | Days with no unit stressed | Wheat protected | Net value |
|---|---|---|---|---|---|
| 6,724 m³ (9.8 %) | 139 L (Rs 43,520) | 371 kg | 84 % (usual practice 93 %) | −0.009 maunds/acre | Rs 951 per acre |

Across paired sampling seeds the net value ranges from Rs 870 to Rs 992 per acre. Against the farmer's observed practice (radar-detected dates), EvenField uses 20,285 m³ more water and protects 4.18 maunds/acre, an upper bound because radar can miss events. Every scenario and both ends of the six assumptions varied are in the paper. In the pilot week (10 March 2026), EvenField's plan used the same water as usual practice; the gain was the order of the units.

**Run it**

```bash
python scripts/run_pilot_week.py        # pilot week, six supply variants (about 17 min)
python scripts/run_season.py            # season replay, scenarios, sensitivity (about 50 min on 6 processes)
python scripts/season_outputs.py        # season series, totals and registry entries
python scripts/export_snapshot_v2.py    # snapshot v2 and companion files for the interface
python scripts/render_docs.py           # paper, this section and the model-card addendum from the registry
python scripts/verify_v2.py             # end-to-end checks
cd frontend && npm install && npm run build && python -m http.server 3000 -d out
# views: /?tab=week  /?tab=season  /?tab=compare&cday=90  /?tab=accuracy  /?lang=ur
```

The API serves the same document at `GET /v1/fields/{id}/snapshot?schema=2`; schema 1 is still the default.

**Restore v1.** v1 is the tag `v1-final` on `main`. To rebuild its command centre, see [docs/RESTORE_V1.md](docs/RESTORE_V1.md).
<!-- v2:end -->

## Many farms: pick a farm, run the model, read its dashboard

The command centre is not tied to the pilot farm. Pick a farm in the farm panel (opened from the farm's name, with filters for crop and area) and an issue date in the top bar, and every tab shows that farm's own results:
- its patches on the satellite grid;
- its season, from its own NDVI;
- its irrigation units, sized to the farm;
- its season replay against every comparison;
- its hour-by-hour plan from the chosen date.

<p align="center"><img src="docs/assets/farms_list.png" width="49%" alt="The farm panel: every farm with its district, size, crop and status, filtered by crop and area"> <img src="docs/assets/farms_faisalabad.png" width="49%" alt="The Faisalabad demonstration farm's own Overview"></p>

The static build, deployed at [even-field-ai.vercel.app](https://even-field-ai.vercel.app), ships the pilot and 39 demonstration farms:
- ten wheat farms (Rabi 2025-26), one per district in the data;
- four cotton farms (Bahawalnagar, Sahiwal, Vihari, Sanghar) and two autumn maize farms (Bahawalnagar, Vihari), in Kharif 2025, where those crops are common;
- three rice farms (Hafizabad, Sheikhupura, Qambar Shahdadkot) in Kharif 2025, on a flooded-paddy water balance: usual practice keeps standing water, and EvenField plans safe alternate wetting and drying, which used 7 to 13 % less water with the same paddy ([C10](docs/crops/DECISIONS.md));
- ten wheat farms on real field outlines from Fields of The World (2025, CC BY 4.0): small farms of 3 to 11 acres, a solar-pump and a grid-pump farm, two more in Sindh, and three outside the ten districts the model was trained and tested in (Dera Ismail Khan in KP, Nasirabad in Balochistan, and a rain-fed barani farm in Chakwal), whose data are downloaded per farm ([M26](docs/farms/DECISIONS.md));
- ten farms on fields that the provincial Crop Reporting Services surveyed in 2022-23, one per district: wheat, cotton, rice and maize. Each starts from a field where surveyors recorded the crop (the ground-truthing survey published by the Asian Development Bank, CC BY 4.0), still grows that crop in 2025, and is outlined with the Fields of The World model from Sentinel-2. Their data are downloaded per farm. Against usual practice EvenField is ahead on the eight cotton, rice and maize farms and behind on the two wheat farms ([M28](docs/farms/DECISIONS.md)).

Results by crop, against flooding on demand (medians over the demonstration farms; the pilot is listed on its own):

| Crop and season | Farms | Water saved, median (range) | Value per acre, median (range) |
|---|---|---|---|
| Wheat, Rabi 2025-26 | 22 | 6.7 % (140 % more to 38.5 % less) | Rs 1,186 (−Rs 3,113 to Rs 7,888) |
| Cotton, Kharif 2025 | 7 | 31.5 % (6.9 % more to 66.4 % less) | Rs 10,126 (Rs 1,521 to Rs 31,258) |
| Maize, Kharif 2025 | 3 | 45.4 % (29.3 % to 58.8 %) | Rs 11,535 (Rs 5,015 to Rs 14,391) |
| Rice, Kharif 2025 | 7 | 12.7 % (4.4 % to 17.6 %) | Rs 2,724 (Rs 1,191 to Rs 5,750) |
| Pilot farm (wheat, 44 acres) | 1 | 9.8 % (6,724 m³) | Rs 951 |

Every demonstration farm is simulated: its satellite, weather and soil data are real, but its boundary is placed (or taken from a field outline, or grown from a surveyed field), and its well and management are simulated. The dashboard labels each farm and says that every result is a replay of a past season. Four of the ten field-outline farms come out behind usual practice, and the results say so ([docs/farms/COVERAGE.md](docs/farms/COVERAGE.md)).

Each farm is placed where the crop map shows its crop and the farm's own NDVI agrees. In 2025-26 the crop map alone lets potato followed by spring maize pass as wheat ([M14](docs/farms/DECISIONS.md)). Each crop's numbers (season, yield response, expected yield, price, calendar) are in `configs/crops.yaml`, each with its source. The Kharif replays use the network retrained on data before May 2025, so they are tested on a season the model never saw ([docs/crops](docs/crops/DECISIONS.md)).

<p align="center"><img src="docs/assets/farms_cotton_panel.png" width="49%" alt="The farm panel filtered to cotton: four farms in Bahawalnagar, Sahiwal, Vihari and Sanghar"> <img src="docs/assets/farms_cotton.png" width="49%" alt="The Sahiwal cotton farm's Overview: 31 % less water than flooding on demand in Kharif 2025, 99.8 % of the expected seed cotton secured"></p> With the EvenField server you can also add a farm from the browser, by drawing its boundary corner by corner (or placing a square) on one of the 30 data sites (squares whose satellite, weather and soil data are already prepared), choose its crop, and run the model on it there. A background job reports each stage as it runs. A farm anywhere else is added with its boundary through the API or `python -m evenfield.farms add`, giving its district and province; its data is then downloaded. A farm you added can be removed from the panel, with its local data and results.

```bash
python -m evenfield.farms list                        # the farm catalogue and what has been run
python -m evenfield.farms run hafizabad-demo --date auto           # season replay, and weeks from three dates in its season
python -m evenfield.farms run hafizabad-demo --date 2026-03-10     # or a week from a date of your choice
python -m evenfield.farms demo --crop cotton          # place the cotton demonstration farms (wheat, cotton, maize or rice)
python -m evenfield.farms run sanghar-cotton-demo --date auto      # a cotton farm's Kharif 2025 season and weeks
python -m evenfield.farms export                      # dashboard documents into frontend/public/farms
python -m evenfield.farms report                      # the results table in docs/farms/COVERAGE.md
uvicorn evenfield.api.main:app                        # live mode: /v1/farms, runs, documents
cd frontend && NEXT_PUBLIC_EVENFIELD_API=http://localhost:8000 npm run dev
```

How many farms the system can and should cover, and why, with the season results of every farm by crop, is in [docs/farms/COVERAGE.md](docs/farms/COVERAGE.md). What changed and why, including the five fixes, is in [docs/farms/REPORT.md](docs/farms/REPORT.md); the decisions are in [docs/farms/DECISIONS.md](docs/farms/DECISIONS.md).

## Repository layout

```
src/evenfield/
  core/        config (EVENFIELD_* env), geometry (FieldAOI), GDAL env, logging
  ingestion/   multisensor_fetcher, s1_grd_calibration, weather (archive + archived forecasts), soil (SoilGrids),
               site_sampler (WorldCover x geoBoundaries), spatial_cv, dataset_config, dataset_builder
  physics/     spectral_indices, sar_physics, feature_cubes (leakage-aware SAR chain), phenology, crop_typing,
               fao56_evapotranspiration, spatial_zoning, biophysical_engine
  models/      tensor_store (GPU tensors, causal history tables), st_fusion_net, conformal (CQR, cross-conformal),
               clay_encoder (Clay v1.5, strict checkpoint load), train_and_ablate (ablations, baselines, bootstrap)
  engine/      field_forecast (ensemble inference on any field), prescription_engine, advisory (Urdu/English, SSML), cards
  api/         main (FastAPI), schemas (GeoJSON validation), service, heatmap (raster to vector), snapshot, whatsapp
  viz/         phase1_figure, phase2_figure, phase3_figure, phase4_figure
configs/       aoi/ (pilot farm), sites/ (Phase 2 sites)
docs/          evidence register, dataset and model cards, technical whitepaper, figures
assets/fonts/  Noto Nastaliq Urdu and Noto Sans (SIL OFL 1.1) for the map cards
scripts/       verify_phase1, fetch_phase2_sites, prewarm_weather, verify_phase2, extract_clay_embeddings, verify_phase3,
               compare_holdout_windows, verify_phase4, check_claim_links
tests/         offline suite (132 tests) + @network ingestion test
frontend/      command centre: Next.js 16 static export, deck.gl 9, MapLibre GL 6, Tailwind 4 (reads the snapshot document)
research/      open research questions
```

## Configuration

All settings come from `EVENFIELD_*` environment variables or `.env`. They include `EVENFIELD_CACHE_DIR`, `EVENFIELD_OUTPUT_DIR`, `EVENFIELD_MAX_WORKERS` and `EVENFIELD_OPEN_METEO_API_KEY`. WhatsApp goes live when `EVENFIELD_WHATSAPP_TOKEN`, `..._PHONE_NUMBER_ID`, `..._APP_SECRET` and `..._VERIFY_TOKEN` are set; otherwise it stays in dry-run mode. `EVENFIELD_CORS_ORIGINS` (comma-separated, default `http://localhost:3000,http://127.0.0.1:3000`) lists the browser origins allowed to call the API, such as the command centre in live mode. With a commercial Open-Meteo key, also point `EVENFIELD_OPEN_METEO_ARCHIVE_URL` / `..._FORECAST_URL` at the `customer-` hosts. Pipeline parameters are typed dataclasses: `FetchConfig` and `EngineConfig`.

## Data and licensing

- **Copernicus Sentinel data** is free, full and open; reproduction and modification are allowed for any lawful purpose. Required credit: *"Contains modified Copernicus Sentinel data [year]"*.
- **Sentinel-1 RTC** (Microsoft Planetary Computer / Catalyst) is CC BY 4.0. Planetary Computer is a no-SLA preview, so the GRD fallback provides resilience. Signed URLs never leave the backend.
- **Open-Meteo**: the free API is **non-commercial only**. Production use requires a subscription (API Professional includes the historical APIs). The weather client is a swappable provider interface. Data are CC BY 4.0.
- **EOX Sentinel-2 cloudless basemap** (command centre) is CC BY-NC-SA 4.0, so **non-commercial only**. A commercial deployment needs a licensed imagery basemap; the field's own Sentinel-2 scene stays open.
- **Field outlines** for ten demonstration farms: Fields of The World, Global Data 2nd Edition, 2025 (Taylor Geospatial and the Microsoft AI for Good Research Lab), CC BY 4.0. They are model predictions of field units, not cadastral parcels.
- **Fonts**: Noto Nastaliq Urdu and Noto Sans, SIL Open Font License 1.1, bundled with their licences.

See [ATTRIBUTION.md](ATTRIBUTION.md).

## Limitations (stated, not hidden)

- SAR soil moisture is a **relative** index (0–1), not volumetric percent. Under dense wheat canopy (NDVI > 0.7) soil visibility falls (τ² ≈ 0.3), and every SAR estimate carries that confidence.
- Wetting events are **candidates**. Each track revisits every 12 days (the optimum is 2–4 days), and detection weakens under dense canopy.
- WCM parameters start from literature **priors** fitted on Tunisian and French cereals using σ⁰. Phase 3 learns them end to end (A = 0.0922, B = 0.5274, against priors 0.0950 / 0.5513); they have not been checked against in-situ probes.
- Phase 2 crop labels are **rule-based** (phenology, S1 flood signature, Xiao optical flood signal) and have not been validated against field surveys.
- The "detected" water-balance scenario **assumes 75 mm per event**, so deep-percolation estimates depend on that value. Capillary rise is set to zero.
- Zones are **in-season** and showed **little persistence across seasons** at the pilot farm. Zones from 10 Mar 2025 and 10 Mar 2026 agree at ARI = 0.03, and NDMI-residual pixels correlate at only r = 0.33. Part of the gap is the crop stage on each date (rising canopy vs grain fill). Zoning is therefore recomputed each season; a static variable-rate map would mislead.
- With the irrigation plan **unknown**, the Phase 3 networks beat the FAO-56 rollout of depletion only modestly (+0.03 to +0.05 skill), while gradient boosting reaches +0.29. Prescriptions therefore use scenario mode, where the plan is known (10.9 mm RMSE).
- Deployed 90 % intervals cover 0.919 (SSM) and 0.914 (depletion), but canopy-water (NDMI) intervals cover 0.885, and 0.877 in Sanghar. They are treated as indicative.
- Skill falls with distance from the training districts: SSM skill is 0.39–0.48 at Hafizabad (53–60 km) but 0.22–0.29 at Sanghar (about 600 km). New regions need local calibration data.
- Prescriptions are model advice, not measured savings. Pump discharge, lift and fuel use default to published norms, and the 75 mm cap per irrigation is a policy that farms can change.

## Roadmap

| Phase | Deliverable |
|---|---|
| 1 ✅ | Multi-sensor ingestion and sub-field spatial engine |
| 2 ✅ | FAO-56 Penman–Monteith ET₀/VPD, Kc curves for wheat, cotton, basmati rice and maize, daily soil-water balance, and a leakage-free multi-district dataset with spatial block CV |
| 3 ✅ | Physics-informed spatiotemporal fusion transformer (water-balance residual loss, frozen Clay v1.5 embeddings), conformalised quantile regression, ablations |
| 4 ✅ | Prescription engine (per-zone depth and timing, tube-well hours, energy-source-specific PKR economics), FastAPI, WhatsApp Urdu/English advisories |
| 5 ✅ | Command-centre UI (Next.js + deck.gl + MapLibre) and a technical whitepaper |
| Next | Count the extra soil evaporation a watering causes in the optimiser, then rerun every farm |
| Next | A field season with instruments: a few farmers who follow the plan, hour meters on their pumps, comparison farms nearby, and measured crop water use from eddy-covariance flux towers |
| Next | Weekly plans on smallholders' phones: voice notes in Urdu and Punjabi and WhatsApp messages, through advisory channels farmers already use |
| Next | Rice fields that dry safely between floods (alternate wetting and drying) on more farms, with the paddy model planning the drying and radar checking it |
