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
6. **Zones are in-season.** Multi-season stability is a separate test ([Fridgen et al. 2004](https://doi.org/10.2134/agronj2004.1000)).
7. **Over-irrigation of wheat by irrigation count is not established.** Farmers average 2.38 irrigations against 3 recommended ([Ahmad & Choi 2021](https://doi.org/10.3390/agronomy11102006)). We target per-event depth and timing.
8. **On solar wells, energy savings are close to zero.** The value there is water discipline and yield protection, not PKR on fuel.
9. **The SAR wetting-uniformity index is an analogue of DU_lq.** It is not benchmarked against catch-can or infiltration-depth DU values.
