# EvenField AI: Problem and Claims

**Evidence register, as of 19 December 2026.**

This document states the problem EvenField AI addresses and the claims the solution rests on, with a source for each. Every figure carries its year. Items marked *(EvenField query)* come from our own reproducible queries against the Microsoft Planetary Computer STAC API or the Open-Meteo API on 19 Dec 2026. All links are checked by `scripts/check_claim_links.py`.

---

## 1. The problem

### 1.1 Groundwater carries Punjab's irrigation, and it is under stress

| Statement | Figure | Source |
|---|---|---|
| Groundwater meets **more than half** of Punjab's irrigation requirement. | Withdrawals ≈ **62 bcm/yr** (2021) | [World Bank 2021](https://documents1.worldbank.org/curated/en/501941611237298661/pdf/Groundwater-in-Pakistan-s-Indus-Basin-Present-and-Future-Prospects.pdf) |
| Indus Basin water-storage loss **accelerated** (GRACE; basin includes NW India). | **−0.65 cm/yr** (2002–15) → **−2.16 cm/yr** (2015–23) | [Dharpure et al. 2025, *Water Resour. Res.*](https://doi.org/10.1029/2024WR038279) · [OSU summary](https://byrd.osu.edu/news/study-highlights-decline-water-storage-indus-basin) |
| Water tables fell significantly in **14 of 25** Punjab canal commands. | Worst: LPC Multan **−0.35 m/yr** (2007–19) | [ADB TA-49048 report for Punjab Irrigation Dept, 2021](https://www.adb.org/sites/default/files/project-documents/49048/49048-001-tacr-en.pdf) |
| Fresh-groundwater hotspots are falling faster. | ≈ **1.0 m/yr**, up to 1.5 m/yr (2021) | [Qureshi & Perry 2021](https://doi.org/10.3390/su13095303) |

### 1.2 1.76 million tube wells, and pumping is getting cheaper

| Statement | Figure | Source |
|---|---|---|
| Tube wells in Pakistan (7th Agricultural Census). | **1,757,459** (2024). Power source, multi-select: solar 52%, diesel 29%, electric 23% | [PBS Census 2024, Table 3](https://www.pbs.gov.pk/wp-content/uploads/2020/07/p3_pak_tbl_3.pdf) |
| Tube wells in Punjab, and in our pilot district. | Punjab **1,490,915**; Faisalabad **48,257** (solar 72%, electric 21%, diesel 8%) | [PBS Punjab Table 8.11](https://www.pbs.gov.pk/wp-content/uploads/2026/08/PunjabtablesPDF/Table8.11.pdf) |
| Punjab's tube wells were mostly diesel only recently. | ≈ **85% diesel** (2018) | [Qureshi 2020](https://doi.org/10.3390/w12113017) |

Near-zero marginal pumping cost on solar wells removes the price signal that used to limit over-application. The economic problem is moving from *fuel cost* to *water discipline*.

### 1.3 Water is lost between the canal head and the root zone

| Statement | Figure | Source |
|---|---|---|
| Overall irrigation efficiency, Pakistan. | **39%** | [Pakistan Economic Survey 2025-26, ch. 2](https://finance.gov.pk/survey/chapter_26/2_Agriculture.pdf) |
| Losses in community watercourses. | ≈ **40%** | [Punjab On-Farm Water Management](https://agripunjab.gov.pk/ofwm-services-detail) |
| Flood-basin irrigation in the Lower Chenab Canal command (cotton). | Field efficiency ≈ **35%**; over-irrigation of **57–102 mm per event** on a fixed 7-day turn | [Sajid et al. 2022](https://doi.org/10.3390/w14030405) |

### 1.4 Salinity and waterlogging

| Statement | Figure | Source |
|---|---|---|
| Salt-affected land, Pakistan. | ≈ **4.5 Mha** | [Qureshi 2020](https://doi.org/10.3390/w12113017) · [FAO](https://www.fao.org/4/v4360e/v4360e06.htm) |
| Severely waterlogged land (water table < 1.5 m). | **2.0 Mha**, 12% of command area (June 2018) | [Qureshi & Perry 2021](https://doi.org/10.3390/su13095303) |

### 1.5 Wheat is the staple crop, and its most sensitive weeks are hot

| Statement | Figure | Source |
|---|---|---|
| National wheat area and production. | **9.075 Mha, 28.40 Mt** (2024-25) | [Economic Survey 2025-26](https://finance.gov.pk/survey/chapter_26/2_Agriculture.pdf) |
| Punjab's share. | **72.5%** of area, **77.7%** of output (2024-25) | [MNFSR Crops Area & Production 2024-25](https://mnfsr.gov.pk/SiteImage/Downloads/CAP2024-25.pdf) |
| Recommended sowing window, Punjab. | **1–20 November** | [AARI / Punjab Agriculture Dept](https://agripunjab.gov.pk/aari-cvwheat) |
| Phenology at Faisalabad. | Flowering ≈ **107 days** after a 10-Nov sowing (≈ late February); maturity ≈ 145 days | [Tahir et al. 2019](https://doi.org/10.17957/IJAB/15.1033) |
| Seasonal crop water use (Faisalabad lysimeter). | **362–380 mm** | [Hussain et al. 2023](https://doi.org/10.3390/ECWS-7-14226) |
| Irrigations: recommended vs applied. | Recommended **3 × 75 mm**; farmers apply **2.38** on average | [Ahmad & Choi 2021](https://doi.org/10.3390/agronomy11102006) |
| March 2022 heatwave, national output. | **26.394 Mt vs 27.464 Mt (−3.9%)**, with several stressors at once | [Economic Survey 2021-22, ch. 2](https://www.finance.gov.pk/survey/chapter_22/PES02-AGRICULTURE.pdf) |
| Climate attribution of that heatwave. | ≈ **30× more likely**, ≈ **1 °C hotter** | [Zachariah et al. 2023](https://doi.org/10.1088/2752-5295/acf4b6) |
| Faisalabad, 5–10 March 2026 *(EvenField query)*. | Tmax **32.5–33.4 °C**, **0 mm** rain, ET₀ **3.4 → 4.5 mm/d** | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) |

The binding problem for wheat is **when** and **how much per event**, at **which part of the field**. It is not simply total volume.

### 1.6 Why satellite monitoring has to handle cloud, fog and canopy

| Statement | Figure | Source |
|---|---|---|
| Sentinel-2's scene classification can label low cloud or fog as "not vegetated" (a class usually treated as clear). | Known limitation, processing baseline ≥ 04.00 | [ESA SentiWiki: S2 products](https://sentiwiki.copernicus.eu/web/s2-products) |
| The demo snapshot date itself is clouded out. *(EvenField query)* | Tile 43RCQ on 2026-03-10: **95.3% cloud**; 2026-03-05: 0.2% | [Planetary Computer: Sentinel-2 L2A](https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a) |
| Cloud-mask validation of Sen2Cor (older versions). | Overall accuracy **84%** vs 90–91% for FMask/MAJA; cloud-shadow recognition **27.7%** | [Baetens et al. 2019](https://doi.org/10.3390/rs11040433) · [Zekoll et al. 2021](https://doi.org/10.3390/rs13010137) · [Skakun et al. 2022 (CMIX)](https://doi.org/10.1016/j.rse.2022.112990) |

### 1.7 Energy prices: live inputs to the economics, not savings claims

| Input | Value | Source |
|---|---|---|
| High-speed diesel. | **Rs 314.00/L**, effective 19 Dec 2026 (repriced daily since July 2026) | [OGRA notification](https://ogra.org.pk/download/19402?lang=en) |
| Agricultural tube-well tariff (all DISCOs). | **Rs 28.90/kWh + Rs 400/kW/month** (CY2026; excludes adjustments and taxes) | [NEPRA decision, 11 Feb 2026](https://nepra.org.pk/tariff/Tariff/Ex-WAPDA%20DISCOS/2026/TRF-100%20XWDISCOS%20AND%20KE%20RATIONALIZATION%20OF%20TARIFF%2011-02-2026%202935-57.pdf) |
| Pump hydraulics (unit conversion). | 1 cusec for 1 hour ≈ **102 m³ ≈ 1 acre-inch** | 0.028317 m³/s × 3600 s = 101.9 m³; 4046.86 m² × 0.0254 m = 102.8 m³ |
| Pilot canal command. | **Lower Chenab Canal**: 3.031 M acres culturable command area | [Punjab Irrigation Dept](https://irrigation.punjab.gov.pk/page/1034) |

---

## 2. Claims the solution is built on

| # | Claim | Evidence | How EvenField uses it |
|---|---|---|---|
| **C1** | Sentinel-2 L2A has the bands needed for within-field crop condition: 10 m VIS/NIR, a 20 m red-edge band (B05 ≈ 705 nm), narrow NIR (B8A ≈ 865 nm) and SWIR (B11 ≈ 1610 nm, B12 ≈ 2190 nm). | [ESA SentiWiki: S2 mission](https://sentiwiki.copernicus.eu/web/s2-mission) | Fetches B02–B05, B08, B8A, B11, B12, SCL and AOT on one snapped 10 m UTM grid. |
| **C2** | Since processing baseline 04.00, reflectance = (DN − 1000) / 10000 (BOA_ADD_OFFSET = −1000). Planetary Computer serves the original DNs. | [ESA SentiWiki: S2 products](https://sentiwiki.copernicus.eu/web/s2-products) · [PC issue #134](https://github.com/microsoft/PlanetaryComputer/issues/134) · [PC issue #513](https://github.com/microsoft/PlanetaryComputer/issues/513) | The offset is applied per scene from `s2:processing_baseline`, not from the date. Raw DNs and nodata = 0 are forced. |
| **C3** | Each index has a specific physical meaning. NDRE stays sensitive where NDVI plateaus (around 90% cover). NDMI tracks canopy water, which is mostly biomass, not physiological stress. SAVI/MSAVI2 suppress the soil background. | NDVI [Rouse 1974](https://ntrs.nasa.gov/citations/19740022614) · NDRE [Barnes et al. 2000](https://tucson.ars.ag.gov/unit/publications/PDFfiles/1356.pdf) · SAVI [Huete 1988](https://doi.org/10.1016/0034-4257(88)90106-X) · MSAVI2 [Qi et al. 1994](https://doi.org/10.1016/0034-4257(94)90134-1) · NDMI caveat [Hunt & Rock 1989](https://doi.org/10.1016/0034-4257(89)90046-1) | Uses an **NDMI residual relative to biomass** as canopy-water-deficit evidence, rather than raw NDMI. |
| **C4** | Sentinel-1 C-band SAR images day and night through cloud. It senses roughly the top 5 cm of soil, and VV is more soil-sensitive than VH. | [ESA SentiWiki: S1 mission](https://sentiwiki.copernicus.eu/web/s1-mission) · [Bauer-Marschallinger et al. 2019](https://doi.org/10.1109/TGRS.2018.2858004) · [El Hajj et al. 2017](https://doi.org/10.3390/rs9121292) · [Nolan & Fatland 2003](https://doi.org/10.1109/TGRS.2003.809931) | Carries the soil-moisture signal through cloudy and foggy optical gaps. |
| **C5** | Terrain-flattened Sentinel-1 γ⁰ (RTC) is freely available under CC BY 4.0 with anonymous access. | [PC Sentinel-1 RTC dataset](https://planetarycomputer.microsoft.com/dataset/sentinel-1-rtc) · [Small 2011](https://doi.org/10.1109/TGRS.2011.2120616) · [PC discussion #351](https://github.com/microsoft/PlanetaryComputer/discussions/351) | Primary SAR source, with our own calibrated GRD chain as a fallback. |
| **C6** | The pilot is seen by **three S1 tracks** (100A, 107D, 173A), each on a 12-day repeat. Merging them gives about a **4-day** effective revisit. Annotation-derived incidence angles at the pilot are **33.3° / 35.9° / 44.9°** *(EvenField query)*. | [ESA SentiWiki: S1 products](https://sentiwiki.copernicus.eu/web/s1-products) · [PC Sentinel-1 GRD](https://planetarycomputer.microsoft.com/dataset/sentinel-1-grd) | Per-track speckle filtering, per-pixel incidence normalization to 40°, then a single merged series. |
| **C7** | Multi-temporal speckle filtering reduces speckle while keeping spatial resolution. | [Quegan & Yu 2001](https://doi.org/10.1109/36.964973) · [Lee 1980](https://doi.org/10.1109/TPAMI.1980.4766994) | Quegan–Yu per track, followed by Lee MMSE. |
| **C8** | The Water Cloud Model separates canopy and soil backscatter using NDVI. Published S1 VV parameters: **A = 0.0950, B = 0.5513** (valid for θ 18–40°, NDVI < 0.8). | [Attema & Ulaby 1978](https://doi.org/10.1029/RS013i002p00357) · [Baghdadi et al. 2017](https://doi.org/10.3390/rs9090969) · [Bousbih et al. 2017](https://doi.org/10.3390/s17112617) | Vegetation correction. The two-way attenuation τ² becomes a per-pixel **soil-visibility confidence** map. |
| **C9** | Change detection gives a relative surface-soil-moisture index from per-pixel dry/wet references (10th/90th percentiles) normalized to a reference incidence angle. | [Wagner et al. 1999](https://doi.org/10.1016/S0034-4257(99)00036-X) · [Bauer-Marschallinger et al. 2019](https://doi.org/10.1109/TGRS.2018.2858004) | A 0–1 relative SSM over a 730-day history, with pixels below 1.2 dB sensitivity masked. |
| **C10** | Irrigation events show up as VV increases without rain: candidate if ΔVV ≥ +1 dB, 84.4% detection on summer crops. Skill drops below 40% at NDVI > 0.7, and the optimal revisit is 2–4 days. | [Bazzi et al. 2020](https://doi.org/10.3390/rs12091456) · [Bazzi et al. 2022](https://doi.org/10.3390/agronomy12112725) · [Le Page et al. 2020](https://doi.org/10.3390/rs12101621) · [Bazzi et al. 2024](https://doi.org/10.3390/w16010040) | Flags **candidate wetting events**, with confidence decaying as NDVI rises. |
| **C11** | Low-quarter distribution uniformity (DU_lq = low-quarter mean ÷ field mean) is the standard measure of how evenly irrigation water is applied. | [FAO irrigation manual](https://www.fao.org/4/t0231e/t0231e06.htm) | A **SAR wetting-uniformity index** (a DU_lq *analogue*) that maps uneven water distribution within a farm. |
| **C12** | Spatially constrained fuzzy c-means (FCM_S1), with zone count chosen by FPI and NCE, is an established way to delineate management zones. Sentinel-2 is used for within-field zoning in peer-reviewed work, typically with 3–4 zones. | [Chen & Zhang 2004](https://doi.org/10.1109/TSMCB.2004.831165) · [Ahmed et al. 2002](https://doi.org/10.1109/42.996338) · [Fridgen et al. 2004](https://doi.org/10.2134/agronj2004.1000) · [Javadi et al. 2022](https://doi.org/10.3390/s22020645) · [Kaya et al. 2025](https://doi.org/10.3390/agriengineering7040092) · [Jovanović et al. 2025](https://doi.org/10.3390/su17156931) | 3–4 in-season sub-field zones, using PCA whitening (equivalent to the Mahalanobis metric) and a 0.25 ha minimum mapping unit. |
| **C13** | Remote-sensing salinity indices SI = √(B·R) and BI = √(R² + NIR²) were developed on **Faisalabad** imagery. They work on bare-soil, dry-season dates. | [Khan et al. 2001 (ACRS)](https://acrs-aars.org/proceeding/ACRS2001/Papers/AGS-05.pdf) · [Khan et al. 2005](https://doi.org/10.1016/j.agwat.2004.09.038) | A salinity-risk layer from an automatically selected pre-sowing bare-soil date. |
| **C14** | Zone distinctiveness can be expressed as Cohen's d, with conventional thresholds of 0.2 / 0.5 / 0.8. | [Cohen 1992](https://doi.org/10.1037/0033-2909.112.1.155) | Evidence gates for zone labels. A field is reported as homogeneous when the gates fail. |
| **C15** | FAO-56 Penman–Monteith reference ET₀ is available daily, without a key, from ECMWF IFS / ERA5 "best match". | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) | Rain screening and ET₀ demand now. The full FAO-56 water balance follows in Phase 2. |
| **C16** | Sentinel data may be reproduced and modified for any lawful purpose, with attribution. Open-Meteo's free tier is non-commercial only; commercial use requires a subscription (CC BY 4.0 data). | [Copernicus Sentinel data legal notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice) · [Open-Meteo terms](https://open-meteo.com/en/terms) · [Open-Meteo pricing](https://open-meteo.com/en/pricing) | Attribution on every output. The weather provider is a swappable interface for the commercial endpoint. |
| **C17** | A geospatial foundation model (Clay v1.5, Apache-2.0) natively ingests Sentinel-2 L2A and Sentinel-1 RTC VV/VH at 10 m. | [Clay v1.5 specification](https://clay-foundation.github.io/model/release-notes/specification.html) | Frozen embedding stream in the Phase 3 model. |

---

## 3. Boundaries: what we explicitly do *not* claim

1. **The pilot is not a groundwater-depletion hotspot.** Bores in the Lower Chenab Canal command at Faisalabad show **+0.03 m/yr, not significant** (2007–19; [ADB 2021](https://www.adb.org/sites/default/files/project-documents/49048/49048-001-tacr-en.pdf)). Depletion is a basin-scale and hotspot story. The value at the pilot is timing, depth, uniformity, avoiding waterlogging and salinity, and energy cost for diesel and grid wells.
2. **GRACE trends are basin-scale**, including NW India. They are not attributed to any district or farm.
3. **SAR soil moisture is a relative index (0–1), not volumetric %.** The method was developed at about 1 km and is extrapolated to field scale. Its errors grow under dense wheat canopy (NDVI > 0.7; [Bazzi et al. 2024](https://doi.org/10.3390/w16010040)), which is why every SAR estimate carries a τ² confidence value.
4. **Wetting events are candidates, not confirmed irrigations.** The rule has not been validated on wheat, and each track revisits every 12 days, against a 2–4 day optimum ([Le Page et al. 2020](https://doi.org/10.3390/rs12101621)).
5. **WCM parameters are literature priors.** They were fitted on Tunisian and French cereals using σ⁰, not Punjab RTC γ⁰. They are reported as priors and made learnable in Phase 3.
6. **Zones are in-season and must be refreshed each season.** Multi-season stability is a separate test ([Fridgen et al. 2004](https://doi.org/10.2134/agronj2004.1000)). We ran it at the pilot farm: zones on 10 Mar 2025 and 10 Mar 2026 agree at only ARI = 0.03, and NDMI-residual pixels correlate at r = 0.33. Phenology puts the two dates at different stages (rising canopy vs grain fill), so this is not yet a stage-matched comparison.
7. **Over-irrigation of wheat by irrigation count is not established.** Farmers average 2.38 irrigations against 3 recommended ([Ahmad & Choi 2021](https://doi.org/10.3390/agronomy11102006)). We target per-event depth and timing.
8. **On solar wells, energy savings are close to zero.** The value there is water discipline and yield protection, not PKR on fuel.
9. **The SAR wetting-uniformity index is an analogue of DU_lq.** It is not benchmarked against catch-can or infiltration-depth DU values.

---

## 4. Phase 2 claims: physics-informed, leakage-free dataset

| # | Claim | Evidence | How EvenField uses it |
|---|---|---|---|
| **C18** | FAO-56 Penman–Monteith gives daily reference ET from temperature, humidity, wind and radiation. Our implementation reproduces the worked examples, e.g. Example 18 gives **ET₀ = 3.88 mm/d**. | [FAO-56 ch. 3](https://www.fao.org/4/x0490e/x0490e07.htm) · [ch. 4](https://www.fao.org/4/x0490e/x0490e08.htm) | Daily ET₀ and VPD per site. Unit tests use Examples 2, 3, 5, 8, 11, 14, 18 and 27. |
| **C19** | FAO-56 tabulates crop coefficients and stage lengths. Table 11 has rows that name Pakistan: cotton 30/50/60/55 days ("Egypt; Pakistan; Calif.") and small grains 25/35/65/40 ("Pakistan; Arid Reg."). | [FAO-56 ch. 6 (Tables 11, 12)](https://www.fao.org/4/x0490e/x0490e0b.htm) · [ch. 7 (Tables 17, 19)](https://www.fao.org/4/x0490e/x0490e0c.htm) · [ch. 8 (Table 22)](https://www.fao.org/4/x0490e/x0490e0e.htm) | Parameters for wheat (spring type), cotton, rice and maize, plus the dual-Kc root-zone balance (Eqs. 71–88). |
| **C20** | Basal Kcb can be derived from observed canopy cover with the density-coefficient method: Kd = min(1, ML·fc, fc^(1/(1+h))), ML = 2.0 for wheat, maize and cotton. Fraction cover is fc = 1.26·NDVI − 0.18. | [Pereira et al. 2020](https://doi.org/10.1016/j.agwat.2020.106197) · [Pereira et al. 2021](https://doi.org/10.1016/j.agwat.2020.106663) · [Allen & Pereira 2009](https://doi.org/10.1007/s00271-009-0182-z) | Satellite-driven Kcb at 40 m patches, which follows the actual canopy rather than a calendar. |
| **C21** | Published Kcb–NDVI regressions provide an independent cross-check (e.g. wheat 1.64·NDVI − 0.12). | [Calera et al. 2017](https://doi.org/10.3390/s17051104) | QA: our density-coefficient Kcb vs the regression (median r = 0.989 over 30 sites). |
| **C22** | Flooded rice in Punjab shows Sentinel-1 VH of about **−18 to −21 dB** at transplanting, followed by a VH rise of **at least 2.5 dB**. Clear optical scenes show the paddy flood signal LSWI + 0.05 ≥ vegetation index. | [Waleed et al. 2022](https://doi.org/10.1038/s41598-022-17454-y) · [Nguyen & Wagner 2017](https://doi.org/10.3390/w9060392) · [Tian et al. 2023](https://doi.org/10.3390/rs15112785) · [Xiao et al. 2005](https://doi.org/10.1016/j.rse.2004.12.009) | Rice typing requires SAR flood evidence, a VH rise and optical flood confirmation whenever a clear scene exists. This rejects bare fallow soil, which also has low VH. |
| **C23** | Punjab and Sindh calendars: cotton sown Apr–May in Punjab and Mar–Jun in Sindh; basmati transplanted in the first half of July; spring maize sown 21 Jan–28 Feb; autumn maize sown 15 Jul–15 Aug. | [AARI cotton](https://agripunjab.gov.pk/aari-cvcotton) · [AARI rice](https://agripunjab.gov.pk/aari-cvrice) · [TDAP basmati specification](https://tdap.gov.pk/wp-content/uploads/2025/02/Final-Book-of-sepecification-of-Basmati-Rice.pdf) · [API cotton policy](https://api.gov.pk/SiteImage/Policy/Cotton%20Policy%20Analysis%20For%202022-23%20Crop.pdf) · [spring maize](https://www.urdupoint.com/en/pakistan/spring-maize-sowing-must-be-completed-by-feb-2121265.html) · [autumn maize](https://www.app.com.pk/punjab/advisory-issued-for-autumn-maize-sowing/) | Season windows in the phenology rules for crop typing. |
| **C24** | Random cross-validation on spatially autocorrelated data understates error. Spatial blocks should be at least as large as the autocorrelation range, but no larger than necessary. | [Roberts et al. 2017](https://doi.org/10.1111/ecog.02881) · [Valavi et al. 2019](https://doi.org/10.1111/2041-210X.13107) · [Ploton et al. 2020](https://doi.org/10.1038/s41467-020-18321-y) | Whole districts held out as test blocks; K geographically coherent folds; correlation-length diagnostics; a season-wise temporal holdout. |
| **C25** | Open-Meteo archives past forecasts at lead days 1–7 (Previous Runs API; most models from January 2024). | [Open-Meteo Previous Runs API](https://open-meteo.com/en/docs/previous-runs-api) | Future 7-day weather inputs as actually issued (ECMWF IFS), not "perfect" reanalysis. |
| **C26** | ESA WorldCover 2021 maps cropland at 10 m. geoBoundaries provides Pakistan ADM2 district polygons. | [PC ESA WorldCover](https://planetarycomputer.microsoft.com/dataset/esa-worldcover) · [geoBoundaries](https://www.geoboundaries.org) | Automated, unbiased site sampling: ≥ 85% cropland chips, ≥ 6 km apart, in 10 districts. |
| **C27** | SoilGrids 2.0 provides sand, silt and clay at 250 m for 0–100 cm. | [ISRIC SoilGrids](https://www.isric.org/explore/soilgrids) | USDA texture class mapped to FAO-56 Table 19 hydraulic properties (TAW, REW, TEW). |
| **C28** | Pakistani lysimeter crop coefficients exist for validation: wheat Kc 0.79–1.19 and 0.27–1.27 (Faisalabad); seasonal Kc for rice, maize and wheat (Lahore). | [Hussain et al. 2023](https://doi.org/10.3390/ECWS-7-14226) · [PCRWR lysimeters](https://pecongress.org.pk/wp-content/uploads/2025/04/Paper-No.-199.pdf) | Validation references only. They do not replace FAO-56 values. |

### Phase 2 boundaries (what the dataset does *not* claim)

1. **Crop labels are rule-based and unvalidated against field surveys.** They are retrospective season attributes, never prediction targets. Only plausibility checks are reported.
2. **Irrigation depth is an assumption: 75 mm per SAR-detected event,** the recommended Punjab application ([Ahmad & Choi 2021](https://doi.org/10.3390/agronomy11102006)). Deep-percolation estimates depend on it.
3. **Capillary rise is set to zero.** Where the water table is shallow it can supply up to 20% of cotton water use (Tandojam lysimeters, [Ashraf et al. 2018](https://doi.org/10.21162/PAKJAS/18.3544)), so supply is underestimated in waterlogged areas.
4. **The ponded-rice balance is simplified:** saturation is maintained, with no explicit percolation term.
5. **The archived-forecast record starts in 2024,** which limits the dataset to roughly 1.5 years (Oct 2024–Apr 2026).
6. **The inter-site correlation length (17 km) is a proxy.** It is computed on SSM anomalies after removing the shared regional signal; the raw series give 2160 km, which is the common seasonal cycle. Model-residual autocorrelation ranges and skill-vs-distance curves follow in Phase 3 ([Valavi et al. 2019](https://doi.org/10.1111/2041-210X.13107)).

---

## 5. Phase 3 claims: physics-informed fusion model with calibrated intervals

| # | Claim | Evidence | How EvenField uses it |
|---|---|---|---|
| **C29** | Irregular, multi-rate time series can be modelled without resampling. Continuous-time embeddings with attention handle irregular sampling, and time can be encoded with learnable periodic features. Satellite image time series encoders use the acquisition day (days since the first observation), not the sequence index, for positional encoding, and pool over time with a learned master query. | [Shukla & Marlin 2021](https://arxiv.org/abs/2101.10318) · [Kazemi et al. 2019](https://arxiv.org/abs/1907.05321) · [Sainte Fare Garnot et al. 2020](https://doi.org/10.1109/CVPR42600.2020.01234) · [Sainte Fare Garnot & Landrieu 2020](https://doi.org/10.1007/978-3-030-65742-0_12) | Sentinel-2, Sentinel-1 and daily FAO-56 tokens are merged per 40 m patch in continuous time. Each token carries a learnable Fourier encoding of its age, and a learned STATE query reads the sequence. |
| **C30** | Multi-horizon forecasters feed known future inputs to the decoder and train their quantile outputs jointly with the quantile (pinball) loss. | [Lim et al. 2021](https://doi.org/10.1016/j.ijforecast.2021.03.012) · [Koenker & Bassett 1978](https://doi.org/10.2307/1913643) | Seven lead-day tokens carry the ECMWF forecast as issued and an optional irrigation plan. Seven non-crossing quantiles are trained with the pinball loss. |
| **C31** | Physics-guided learning penalises violations of known physics. Such penalties can be evaluated on unlabelled data, e.g. energy conservation in lake-temperature models. PINNs embed differential-equation residuals, and mass conservation can also be built into the architecture. | [Karpatne et al. 2017 (v2)](https://arxiv.org/abs/1710.11431v2) · [Read et al. 2019](https://doi.org/10.1029/2019WR024922) · [Raissi et al. 2019](https://doi.org/10.1016/j.jcp.2018.10.045) · [Hoedt et al. 2021](https://arxiv.org/abs/2101.05186) · [Willard et al. 2022](https://doi.org/10.1145/3514228) | Every sample carries three soft constraints from FAO-56 ([ch. 8](https://www.fao.org/4/x0490e/x0490e0e.htm)): the root-zone balance residual (Eq. 85), the ET envelope (Eqs. 71–84) and the drainage law (Eq. 88). The depletion head is a learned correction of a differentiable FAO-56 rollout. |
| **C32** | Conformalized Quantile Regression gives finite-sample marginal coverage ≥ 1 − α under exchangeability. Scores are E = max(q_lo − Y, Y − q_hi) on a held-out calibration set, and Q is their (1 − α)(1 + 1/n₂) empirical quantile. | [Romano et al. 2019](https://arxiv.org/abs/1905.03222) | Intervals at 50, 80 and 90 % for SSM, the NDMI residual and root-zone depletion, calibrated on districts separate from both training and test. |
| **C33** | Group-conditional (Mondrian) conformal prediction gives coverage within each group. | [Vovk et al. 2005, ch. 4](https://doi.org/10.1007/b106715) · [Angelopoulos & Bates 2023, §4.1](https://doi.org/10.1561/2200000101) | One conformal offset per lead day and target. A group missing from calibration falls back to the pooled offset. |
| **C34** | Without exchangeability, the coverage gap is bounded by total-variation terms that measure the shift. | [Barber et al. 2023](https://doi.org/10.1214/23-AOS2276) | Empirical coverage on test districts is always reported next to the nominal level, by lead, district and crop. |
| **C35** | The (negatively oriented) interval score is a proper scoring rule for central prediction intervals. | [Gneiting & Raftery 2007, Eq. 43](https://doi.org/10.1198/016214506000001437) | Sharpness and coverage are compared jointly across ablations. |
| **C36** | Clay v1.5 is an open (Apache-2.0) Earth-observation foundation model. It is a self-supervised masked-autoencoder ViT with wavelength-conditioned dynamic patch embeddings (from DOFA). Its normalisation metadata covers Sentinel-2 L2A and Sentinel-1 RTC. | [Clay repository](https://github.com/Clay-foundation/model) · [Hugging Face model card](https://huggingface.co/made-with-clay/Clay) · [Xiong et al. 2024 (DOFA)](https://arxiv.org/abs/2403.15356) | A frozen encoder (311.4 M parameters, loaded strictly, checkpoint SHA-256 verified) embeds every Sentinel-2 date at 80 m. A 32-D PCA is fitted on non-test sites only. |
| **C37** | Deep networks can forecast satellite soil moisture days ahead. | [Fang & Shen 2020](https://doi.org/10.1175/JHM-D-19-0169.1) | Precedent for forecasting satellite SSM. EvenField forecasts relative SSM at 40 m with calibrated intervals. |
| **C38** | Model cards document intended use, evaluation conditions and limitations. | [Mitchell et al. 2019](https://doi.org/10.1145/3287560.3287596) | [docs/MODEL_CARD.md](MODEL_CARD.md). |

### Phase 3 boundaries (what the model does *not* claim)

1. **Root-zone depletion is scored against the FAO-56 reanalysis, not measured soil water.** The reference is the Phase 2 balance driven by observed weather and SAR-detected irrigation at 75 mm per event. Depletion skill is skill at forecasting that reference.
2. **Conformal coverage is marginal within each lead group and approximate.** Samples are spatially and temporally dependent. Coverage by crop and district is reported, not guaranteed.
3. **Two test districts (6 sites) and one Sindh calibration district** limit the geographic diversity behind every test number.
4. **The learned Water Cloud parameters are weakly identified.** A and B shape one input feature among many, so their learned values are reported as fitted values, not as calibrated physical constants.
5. **Counterfactual irrigation scenarios are model-internal.** They obey the FAO-56 balance through the physics loss, but they have not been validated against controlled irrigation trials.
6. **Clay embeddings use the 8 Sentinel-2 bands EvenField fetches.** That is a subset of Clay's 10 training bands. Reflectance is scaled ×10 000 after removing the BOA offset; that Clay's training data used the same convention is an assumption.

---

## 6. Phase 4 claims: prescription engine, API and farmer advisories

| # | Claim | Evidence | How EvenField uses it |
|---|---|---|---|
| **C39** | FAO-56 scheduling: irrigation is applied before or when the readily available water is depleted (Dr ≤ RAW = p·TAW; beyond it Ks < 1). To avoid deep percolation, the net depth should not exceed the root-zone depletion (I ≤ Dr). In the root-zone balance (Eq. 85), I is the net irrigation depth that infiltrates the soil. | [FAO-56 ch. 8](https://www.fao.org/4/x0490e/x0490e0e.htm) | Irrigation day = first lead day on which P(Dr > RAW), read off the conformalised Phase 3 quantiles, reaches the farmer's risk threshold. The deficit is the median depletion that day. The net depth stored never exceeds it, and scenarios feed the model the net depth as I. |
| **C40** | The field application efficiency of surface irrigation (border, furrow, basin) is about 60 % (sprinkler 75 %, drip 90 %). The recommended depth of one wheat irrigation in Punjab is 75 mm. | [FAO Irrigation Scheduling manual, Annex I, Table 8](https://www.fao.org/4/t7202e/t7202e08.htm) · [Ahmad & Choi 2021](https://doi.org/10.3390/agronomy11102006) | Gross depth of a full refill = deficit / 0.60, in 5 mm steps, then litres per acre (1 mm over 1 acre = 4,047 L). One irrigation applies at most 75 mm (45 mm net); a deeper deficit is refilled over later, re-forecast turns. |
| **C41** | Private tube wells in Punjab typically deliver about 1 cusec (28.3 L/s). Diesel engines are mostly 12–16 hp; electric motors are commonly 5–15 hp; the Punjab solar programme installs 10, 15 and 20 kW systems. | [World Bank appraisal report](https://documents1.worldbank.org/curated/en/521171468758361628/pdf/multi0page.pdf) · [IWMI study](https://cgspace.cgiar.org/server/api/core/bitstreams/b1bd8e5c-c8d9-4b34-876a-9ca58ba320d1/content) · [Qureshi 2020](https://doi.org/10.3390/w12113017) · [Punjab tube-well solarisation](https://punjab.gov.pk/solarization-of-agri-tubewells) | Default discharge 1 cusec. When engine power and lift are known, Q = ηP/(ρgH). Pump hours = volume / discharge. |
| **C42** | Measured efficiency of 132 Pakistani pumpsets: about 66 % of the Nebraska performance criteria for electric sets and 48 % for diesel. That corresponds to roughly 35 % wire-to-water and 12 % fuel-to-water. | [Reinemann et al. 1993](https://doi.org/10.13031/2013.25976) | Electrical input = ρgQH / 0.35 for grid and solar wells. Diesel discharge is estimated from engine power. |
| **C43** | Local tube-well diesel engines burn 1.5–2.5 L/h. A World Bank survey measured 1.6 L/h at 12 hp and 2.1 L/h at 16 hp. | [IWMI study](https://cgspace.cgiar.org/server/api/core/bitstreams/b1bd8e5c-c8d9-4b34-876a-9ca58ba320d1/content) · [World Bank appraisal report, Annex 10](https://documents1.worldbank.org/curated/en/521171468758361628/pdf/multi0page.pdf) | Default 2.0 L/h, interpolated from engine size when known. Fuel × OGRA price gives the per-event cost. |
| **C44** | The water table in central Punjab lies mostly 5–15 m below ground (Faisalabad 6–15 m), so the pumping lift is roughly 10–20 m. | [PCRWR central Punjab case study](https://pcrwr.gov.pk/wp-content/uploads/2023/09/From-Groundwater-Monitoring-to-Management-A-Case-Study-from-Central-Punjab-Pakistan.pdf) · [Water 2024](https://doi.org/10.3390/w16010034) | Default total head 12 m, which farmers can override. |
| **C45** | Diesel emits 2.68 kg CO₂ per litre (IPCC 2006 defaults). Pakistan's grid emits 0.278 kg CO₂ per kWh generated (FY2024-25 base case). | [IPCC 2006 Guidelines, Vol. 2 Ch. 1](https://www.ipcc-nggip.iges.or.jp/public/2006gl/pdf/2_Volume2/V2_1_Ch1_Introduction.pdf) · [NEPRA IGCEP 2025–35](https://nepra.org.pk/Admission%20Notices/2025/08%20Aug/IGCEP_2025-35_R2.pdf) | CO₂ per event and CO₂ avoided against the uniform-flood baseline. |
| **C46** | Warabandi is a fixed weekly (168 h) canal rotation, with each farm's turn time proportional to its area. | [Bandaragoda 1998, IWMI Research Report 17](https://cgspace.cgiar.org/items/885bc544-b265-4d63-93f6-1e330dce3797) | When the farmer's canal turn falls before the stress day, the advice is to irrigate on the turn and pump only if it is missed. |
| **C47** | WhatsApp Cloud API. The 24-hour customer-service window is opened by the user's message; outside it only approved templates may be sent. Media: PNG up to 5 MB; voice as OGG/Opus. Webhooks are signed with `X-Hub-Signature-256` (HMAC-SHA256 with the app secret). Reply-button messages allow at most 3 buttons with 20-character titles. | [Send messages](https://developers.facebook.com/docs/whatsapp/cloud-api/guides/send-messages) · [Media](https://developers.facebook.com/docs/whatsapp/cloud-api/reference/media) · [Webhooks](https://developers.facebook.com/docs/whatsapp/webhooks/create-webhook-endpoint) · [Reply buttons](https://developers.facebook.com/docs/whatsapp/cloud-api/messages/interactive-reply-buttons-messages) | Advisory text, map cards and buttons. Constant-time signature checks. Template path for proactive alerts. Dry-run mode without credentials. |
| **C48** | Noto Nastaliq Urdu is released under the SIL Open Font License 1.1. Correct Arabic-script shaping in Pillow requires the libraqm layout engine. | [OFL licence](https://github.com/google/fonts/blob/main/ofl/notonastaliqurdu/OFL.txt) · [Pillow ImageFont](https://pillow.readthedocs.io/en/stable/reference/ImageFont.html) | Urdu cards are set in Nastaliq with right-to-left raqm layout; the font is bundled with its licence. |
| **C49** | SSML 1.1 is the W3C standard markup for text-to-speech prosody and pauses. | [W3C SSML 1.1](https://www.w3.org/TR/speech-synthesis11/) | Audio-ready Urdu (`ur-PK`) and English (`en-PK`) advisory scripts. |

### Phase 4 boundaries (what the engine does *not* claim)

1. **Savings are counterfactual.** They are measured against a documented practice: a uniform 75 mm flood of the whole field whenever any part needs water. Savings are not measured on farms.
2. **Pump defaults are norms, not measurements.** Discharge, lift and fuel use default to documented Punjab values. Advice improves when the farmer enters the measured discharge or fuel use.
3. **Solar wells have no marginal energy saving.** The value there is water discipline: a depth capped at the deficit and a waterlogging warning.
4. **Canal supply is advisory.** The engine knows the turn day only if the farmer provides it, and it does not model canal discharge.
5. **Grid CO₂ is per kWh generated.** Delivered energy carries transmission and distribution losses on top.
6. **The 75 mm cap per irrigation is a policy, not a measurement.** It is the recommended Punjab depth. Farms whose basins hold deeper floods can raise it through the API, and their savings can then turn negative.
7. **Scenario refills use the net depth (gross × 0.60), FAO-56's I.** The Phase 2 reanalysis entered 75 mm per detected event directly as I. Its training labels therefore refill more per event than this convention assumes.
8. **The pumping-capacity check assumes one well** at the stated discharge, pumping around the clock (solar: 7 daylight hours a day). Canal turns and additional wells relax it.
