# Dataset card: EvenField Phase 2 sub-field water-stress dataset

This card follows the *Datasheets for Datasets* structure ([Gebru et al. 2021](https://doi.org/10.1145/3458723)). Run-specific counts are written by the builder to `data/phase2/manifest.json`.

## Motivation

The dataset trains and evaluates models that forecast sub-field crop water stress up to 7 days ahead, for irrigated agriculture in the Indus plains (Punjab and Sindh, Pakistan). Each sample pairs the satellite history of a 320 m × 320 m landscape chip with physics-based water-demand trajectories and the weather forecast *as actually issued*. The time and space splits stop a model from scoring well by memorising places or peeking at the future.

## Composition

- **Sites:** 30 landscape chips of 1.28 km × 1.28 km, three per district in 10 districts (8 in Punjab, 2 in Sindh). Each is ≥ 85% cropland in ESA WorldCover 2021, with ≤ 4% built-up and ≤ 2% water, ≥ 2 km inside its district and ≥ 6 km from the next site. Placement is automated (`configs/sites/phase2_sites.geojson`).
- **Crops:** Rabi wheat; Kharif basmati and coarse rice, cotton and maize; perennial and other land, which is labelled as such.
- **Time:**
  - **Calibration year**, 2023-10-01 to 2024-09-30: used only to fit SAR normalisation.
  - **Dataset window**, 2024-10-01 to 2026-04-15: Rabi 2024-25, Kharif 2025 and Rabi 2025-26.
  - The record stops before Sentinel-1D entered operations on 17 Apr 2026, so the radar comes from one platform throughout.
- **Samples:** one per (site, chip, anchor t0). Anchors are daily (one advisory per day), each with a 7-day horizon inside the window. Each 128 px chip interior holds 4 × 4 = 16 chips of 32 × 32 px.

### Per-site cube schema (`data/phase2/sites/<site>.nc`, NetCDF4 groups)

| Group | Dims | Variables |
|---|---|---|
| `optical` | t_opt, y, x (10 m) | `ndvi`, `ndmi`, `ndre`, `msavi2`, `ndmi_resid` (float16), `valid` (uint8); coord `clear_fraction` |
| `sar` | t_sar, y, x (10 m) | `vv_db`, `vh_db` (filtered σ⁰), `ssm` (relative 0–1), `tau2`, `soil40_db`; coords `track`, `incidence_deg` |
| `daily_patch` | day, py, px (40 m) | `ndvi_asof`, `fc`, `kcb`, `crop_code`; FAO-56 dual-Kc balance `dr_*`, `ks_*`, `etc_*` for scenarios `rain` (no irrigation) and `det` (SAR-detected irrigation); `dp_det`, `irr_det`, `taw`, `irr_event`, `ponded` |
| `daily_site` | day | `et0` (FAO-56, ours), `et0_open_meteo`, `vpd`, `precip`, `u2`, `rh_min`, `tmax`, `tmin` |
| `forecast` | day, lead (1–7) | `et0_fc`, `vpd_fc`, `precip_fc`, `tmax_fc`, `tmin_fc`: value for valid `day` from the ECMWF IFS run issued `lead` days earlier |
| `static` | season, y, x | `crop_map` (5 seasons), `chip_mask` |
| `anchors` | t_anchor | candidate t0 dates |
| `meta` | attributes | site properties, build summary, attribution |

### Targets (cut by the loader)

- Sentinel-1 relative SSM at acquisitions in (t0, t0 + 7 d].
- Sentinel-2 NDMI residual (canopy water beyond biomass) on clear dates in (t0, t0 + 7 d].
- FAO-56 Ks at t0 + 7 under the rain-only scenario.

## Collection and processing

| Source | Product | Licence |
|---|---|---|
| Sentinel-2 L2A | Microsoft Planetary Computer; baseline-keyed BOA offset; SCL + haze + swath-edge QA | Copernicus open licence |
| Sentinel-1 RTC | Planetary Computer / Catalyst γ⁰; per-track Quegan–Yu + Lee filtering; Water Cloud Model; incidence normalisation; change detection | CC BY 4.0 |
| Weather | Open-Meteo archive (ECMWF IFS / ERA5 best match) per site; Previous Runs API (ECMWF IFS 0.25°) per district | CC BY 4.0, non-commercial free tier |
| Soil | SoilGrids 2.0 sand/silt/clay, 0–100 cm → USDA class → FAO-56 Table 19 | CC BY 4.0 |
| Land cover | ESA WorldCover 2021 v200 | CC BY 4.0 |
| Districts | geoBoundaries Pakistan ADM2 (2019) | Public domain |

The physics follows Allen et al. (1998), FAO-56. Satellite Kcb uses the density-coefficient method (Allen & Pereira 2009; Pereira et al. 2020/2021). Every equation and parameter is cited in code and in [PROBLEM_AND_CLAIMS.md](PROBLEM_AND_CLAIMS.md).

## Splits and leakage controls

1. **Spatial:**
   - Two whole districts are held out as the test set: Hafizabad (Punjab rice tract) and Sanghar (Sindh cotton).
   - The other eight districts form four geographically coherent cross-validation folds (k-means on district centroids, then a Hungarian balance step).
2. **Temporal:** Rabi 2025-26 (anchors from 2025-10-01) can additionally be held out as a future-season test.
3. **Feature causality:**
   - NDVI inputs are as-of values: the last observation is carried forward, with no interpolation from future scenes.
   - SAR dry/wet references, the incidence slope β and the Quegan texture term are fitted on the calibration year only.
   - Forecast inputs for day t0 + L come from runs issued L days earlier.
   - The information cutoff is the end of local day t0.
4. **Audits:** `scripts/verify_phase2.py` checks causality on random samples, fold integrity, the minimum train-to-test distance, and the inter-site correlation length of SSM anomalies.

## Known limitations

- Crop labels come from phenology rules, the SAR flood signature and the optical flood signal. They are plausible but not validated against field surveys.
- The detected-irrigation scenario assumes 75 mm per event (the recommended Punjab application), so deep-percolation estimates depend on that assumption.
- Capillary rise is set to zero, which underestimates supply where the water table is shallow (parts of Sindh).
- The ponded-rice balance keeps the soil saturated and has no explicit percolation term.
- Weather is resolved at roughly 9–25 km, not sub-field; forecasts are taken at district level.
- The SAR soil-moisture index is relative and less reliable under dense canopy, which is why τ² is provided as a confidence channel.

## Intended use

Research and non-commercial prototyping of physics-informed crop-water forecasting (EvenField AI Phase 3), within the Open-Meteo free-tier terms. Commercial deployment needs an Open-Meteo subscription and keeps all other attribution requirements.
