# EvenField AI

**Sub-field hydrological intelligence for arid and semi-arid agriculture.** EvenField AI fuses Sentinel-2 optical imagery, Sentinel-1 C-band radar and weather reanalysis. From these it splits a farm into management zones, reads canopy water, surface soil moisture and irrigation behaviour per zone, and tells a farmer *where* in the field water is short or wasted. No field hardware is needed.

The evidence behind every claim (problem statistics, sensor facts, methods, licences) is in [docs/PROBLEM_AND_CLAIMS.md](docs/PROBLEM_AND_CLAIMS.md), with link-checked sources.

> **Status:** Phase 1 of 5 is complete: multi-sensor ingestion plus the sub-field spatial engine. Phases 2–5 are listed in the [Roadmap](#roadmap).

![Phase 1 diagnostic](docs/assets/phase1_diagnostic.png)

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

## Repository layout

```
src/evenfield/
  core/        config (EVENFIELD_* env), geometry (FieldAOI), GDAL env, logging
  ingestion/   multisensor_fetcher, s1_grd_calibration (annotations + GRD fallback), weather (provider interface)
  physics/     spectral_indices, sar_physics, phenology, spatial_zoning, biophysical_engine
  viz/         phase1_figure
  models/ engine/ api/    Phases 3-4
configs/aoi/   farm polygons            docs/      evidence register, whitepaper (Phase 5)
scripts/       verify_phase1, check_claim_links         tests/     offline + @network suites
research/      experiment notes          frontend/  command centre (Phase 5)
```

## Configuration

All settings come from `EVENFIELD_*` environment variables or `.env`. They include `EVENFIELD_CACHE_DIR`, `EVENFIELD_OUTPUT_DIR`, `EVENFIELD_MAX_WORKERS` and `EVENFIELD_OPEN_METEO_API_KEY`. With a commercial Open-Meteo key, also point `EVENFIELD_OPEN_METEO_ARCHIVE_URL` / `..._FORECAST_URL` at the `customer-` hosts. Pipeline parameters are typed dataclasses: `FetchConfig` and `EngineConfig`.

## Data and licensing

- **Copernicus Sentinel data** is free, full and open; reproduction and modification are allowed for any lawful purpose. Required credit: *"Contains modified Copernicus Sentinel data [year]"*.
- **Sentinel-1 RTC** (Microsoft Planetary Computer / Catalyst) is CC BY 4.0. Planetary Computer is a no-SLA preview, so the GRD fallback provides resilience. Signed URLs never leave the backend.
- **Open-Meteo**: the free API is **non-commercial only**. Production use requires a subscription (API Professional includes the historical APIs). The weather client is a swappable provider interface. Data are CC BY 4.0.

See [ATTRIBUTION.md](ATTRIBUTION.md).

## Limitations (stated, not hidden)

- SAR soil moisture is a **relative** index (0–1), not volumetric percent. Under dense wheat canopy (NDVI > 0.7) soil visibility falls (τ² ≈ 0.3), and every SAR estimate carries that confidence.
- Wetting events are **candidates**. Each track revisits every 12 days (the optimum is 2–4 days), and detection weakens under dense canopy.
- WCM parameters are literature **priors**, fitted on Tunisian and French cereals using σ⁰. Phase 3 makes them learnable.
- Zones are **in-season**. Multi-season stability is assessed in Phase 2.

## Roadmap

| Phase | Deliverable |
|---|---|
| 1 ✅ | Multi-sensor ingestion and sub-field spatial engine (this release) |
| 2 | FAO-56 Penman–Monteith ET₀/VPD, Kc curves for wheat, cotton, basmati rice and maize, daily soil-water balance, and a leakage-free multi-district dataset with spatial block CV |
| 3 | Physics-informed spatiotemporal fusion transformer (water-balance residual loss, frozen Clay v1.5 embeddings), conformalised quantile regression, ablations |
| 4 | Prescription engine (per-zone depth and timing, tube-well hours, energy-source-specific PKR economics), FastAPI, WhatsApp Urdu/English advisories |
| 5 | Command-centre UI (Next.js + deck.gl + MapLibre) and a technical whitepaper |
