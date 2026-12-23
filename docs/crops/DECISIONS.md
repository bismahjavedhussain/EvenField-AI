# More crops: decisions

Each decision records a choice, its reason and its source. Sources are numbered as in the research notes at the end.
"FAO default" marks a generic value, not one specific to Pakistan.

**C01. The crops and the season.**
- *Choice:* cotton and maize, chosen by the owner. Both are Kharif crops in Kharif 2025, the only Kharif season the data
  cover end to end (2 August 2024 to 15 April 2026).
- *Maize:* only autumn maize, sown 15 July to 15 August [20]. Spring maize 2025 falls inside the new model's training
  data (C02), and spring maize 2026 is cut off by the data's end.
- *Where:* maize is negligible in Sindh (about 3,800 ha [8]), so its farms are in Punjab.

**C02. A model that has not seen Kharif 2025.**
- *Choice:* the deployed variant (`pi_fusion`) is retrained with the spatiotemporal protocol and a split on 1 May
  2025, so every training and calibration target precedes it. The Kharif replays use this model.
- *Reason:* the deployed holdout-in-time model was trained up to 1 October 2025, so it saw Kharif 2025. The owner
  chose this fair test over labelling in-sample results.
- *Scope:* wheat keeps its own holdout model. Week plans keep the deployed ensemble, as for wheat: they are advice,
  not an evaluation.

**C03. Crop profiles.** The crop's water use comes from FAO-56 parameters already in
`physics/fao56_evapotranspiration.py`. The simulator applies them per patch and day from the crop map. Those values
match the FAO tables the research checked [1, 2, 3]:

| | Cotton | Autumn maize |
|---|---|---|
| Stages (FAO-56 Table 11), days | 30/50/60/55, the row naming Pakistan [1] | 20/35/40/30, no Pakistan row; the closest analogue [1] |
| Kcb ini/mid/end | 0.15 / 1.13 / 0.45 [2] | 0.15 / 1.15 / 0.50 [2] |
| Rooting depth, p | 1.35 m (Table 22 midpoint), p 0.65 [3] | 1.35 m, p 0.55 [3] |

The planning layer adds what wheat had in `configs/assumptions.yaml`. The values below are set in
`configs/crops.yaml`:

| | Cotton | Autumn maize |
|---|---|---|
| Yield response Ky (seasonal, FAO-33) | 0.85 [4]; IAEA trials in Pakistan 0.71 [5] | 1.25 [4] |
| Expected yield | Seed cotton: Punjab 14.3 maunds/acre (2024-25) and 17.4 (2023-24) [9]; Sindh about 23.5 and 30 (derived from bales with Punjab's 35.4 % ginning outturn [7, 8]). By province: Punjab 15.9, Sindh 26.8 (the two-year means) | Punjab autumn maize 74.9 maunds/acre (2021-22 [11]); Punjab all maize 74.4 (2024-25 [8]). 75 |
| Price, Rs per 40 kg | No support price: the IMF programme bars support prices from Kharif 2024 to June 2026 [27]. Market seed cotton in Kharif 2025: Punjab 6,800-7,400 (July), 6,800-8,000 (October), 6,000-7,800 (November) [28, 29, 30]. 7,300, the middle of those ranges | No support price [33]. 2,200 at the season's start, rising to 3,600 by September 2025 [32]. 2,900, the middle |
| One irrigation | 75 mm [22] | 75 mm [22] |
| First watering after sowing | 21-35 days. In Sindh, one grower's first canal water came 21 days after sowing [18]; no standard dry-sowing schedule was found, so the window is an assumption | 12-25 days (assumption: after emergence, before knee-high) |
| No water from (days before maturity) | 25: the last irrigation in the second week of October for a long-season variety [24], against NDVI senescence in early November [34] | 14, as for wheat (assumption: grain fill complete) |
| Calendar policy (B1), days after sowing | 30, 50, 70, 90, 110, 130: six waterings, as in the deficit plots of a Multan trial (nine under full irrigation) [23], timed at the stages | 15, 30, 45, 55, 65, 75, 85: seven waterings by stage, with tasseling to silking most sensitive [4]. The Maize and Millets Research Institute recommends 10-11 irrigations [20] |

Wheat's values move to `configs/crops.yaml` unchanged, so the wheat results do not move.

**C04. Result keys keep their names.**
- *Choice:* registry and document keys such as `wheat_loss_maunds_per_acre` and the assumption
  `ky_wheat_seasonal` keep their v2 names. On a cotton or maize farm they hold that crop's values.
- *How it applies:* each crop profile sets the assumptions the planner reads. Every farm's document records its crop,
  and the dashboard words every figure with the farm's crop.
- *Reason:* renaming would rewrite the pilot's and the demonstration farms' registries and documents for no change in
  meaning. Since the planner already reads Ky, the expected yield and the price from the farm's assumptions, nothing
  else changes.

**C05. Recognising the crop, and placing the farms.**
- *Shape tests* (`farms/crops.py`), from the crop map's Kharif 2025 patches. Median NDVI in early July is 0.56 for
  cotton, against 0.09 for rice and 0.14 for maize; cotton peaks near 0.82 around 1 October, maize near 0.85.
  - *Cotton:* the May median at most 0.40 (sown in April or May, not a perennial); the 1-20 July median at least 0.35
    (established before rice is transplanted or autumn maize sown); the September median at least 0.45 (a long
    season); a July-October peak of at least 0.6.
  - *Autumn maize:* the 1-20 July median at most 0.30 (bare before sowing); a peak of at least 0.6 between 15 August
    and 15 November; the 15-30 November median at most 0.45 (harvested).
  - *Limit:* NDVI shape alone does not separate autumn maize from rice. The crop map's radar flood test does that, so a
    maize patch must pass both.
- *Placement* (`farms/demo.py --crop`). A patch counts when the crop map's most frequent class in the crop's peak
  window is the crop and its NDVI passes the shape test. Each district gets the largest window that is at least 75 %
  crop, clear of the farms already placed: one murabba (8 x 8 patches, 25 acres), else three quarters of one (6 x 8,
  19 acres). Maize is placed in Punjab only (C01).
- *Result:*
  - Cotton, four farms: Bahawalnagar (84 % cotton), Sahiwal (81 %), Vihari (81 %) and Sanghar (100 %).
  - Maize, two farms: Bahawalnagar (78 %) and Vihari (83 %).
  - No window reached 75 % elsewhere. The best were cotton in Sargodha (73 %), Faisalabad (56 %) and Okara (27 %),
    and maize in Faisalabad (60 %) and Sargodha (46 %).
- *Each farm's season* comes from its own NDVI, as for wheat (M08), searched in the crop's window:
  - cotton is sown in late May, peaks between 22 August and 1 October and matures between 31 October and 17 November;
  - maize is sown on 17 July and 3 August and matures on 26 and 20 October.
  Vihari's maize matures 78 days after sowing, early for grain maize (100-110 days), so it may have been cut for
  fodder. The replay uses the farm's own dates.

**C06. The Kharif model's accuracy, and what it means for the replays.**
- *Metrics* (`data/phase3/runs/spatiotemporal_seed0_kharif2025`). These are on the test sites (Hafizabad and Sanghar)
  from 1 May 2025, against the wheat holdout model on its own test window:

  | | Kharif model (split 1 May 2025) | Wheat holdout model (split 1 October 2025) |
  |---|---|---|
  | Depletion error (RMSE) | 16.3 mm | 19.2 mm |
  | Skill over the FAO-56 baseline | +3.9 % | +2.7 % |
  | Skill over persistence | +12.5 % | −8.6 % |
  | Coverage of the 90 % range, all patches | 82 % | 89 % |
  | Coverage on cotton patches | 72 % | 88 % |
  | Coverage on maize patches | 77 % | 84 % |
  | Coverage in Hafizabad / Sanghar | 93 % / 72 % | 89 % / 89 % |

- *Reading:* the point forecast is as good as the wheat model's. Its ranges, though, are too narrow in summer,
  most of all on Sanghar's cotton. The conformal offsets were calibrated on data before May 2025, and Kharif 2024 is
  only partly in that window (the data start on 2 August 2024).
- *Consequence:* the replay's scenarios start from ranges narrower than the model's errors, so the planner is more
  confident than it should be. Refitting the offsets on Kharif 2025 would remove the problem, but it would also break
  the fair test, so it is not done. The results are read with this in mind.

**C07. The planner for any crop.**
- *Depletion fraction.* Each joint sample draws FAO-56 p from a range. The range moves with the crop's own value
  (`plan_inputs.p_range`): wheat and maize keep 0.50-0.60, and cotton gets 0.60-0.70 around its 0.65. Without this,
  a cotton farm's samples would use wheat's p while the simulator used cotton's, and the plans would water too early.
- *Assumption records.* A farm's assumptions file gives each crop value its own range, rationale and source
  (`configs/crops.yaml`), not wheat's.
- *Inputs follow the season.* The solar well's hourly irradiance covers the crop's season. The holdout model's states
  are cached under the model's name, so a Kharif farm never reuses wheat's.
- *Live mode.* A farm added in live mode carries a crop (the API's `crop`, the command line's `--crop`; wheat by
  default).

**C08. The dashboard's words.**
- *Crop and harvest.* Strings take `{crop}` (the plant) and `{harvest}` (what is weighed in maunds): wheat; cotton
  and seed cotton (پھٹی); maize. The season name comes from the document.
- *Peak.* The crop peak reads "heading" only for wheat; for cotton and maize it reads "greenest canopy".
- *Unchanged for wheat.* Every wheat farm's wording is as before.

**C09. Each site is read in its own UTM zone.**
- *Problem:* the site sampler (`ingestion/site_sampler.py`) recorded each district's UTM zone in the sites file, but
  each cube was built in the zone of its own centre. The two differ only for VIHA-02, at 71.99° E, just west of the
  zone boundary at 72° E: district zone 43, cube zone 42.
- *Effect:* the Vihari cotton and maize farms, the first farms on VIHA-02, were placed about 580 km east, in India.
  Their patches were still the right ones, because the same wrong zone was applied both ways. But their map position,
  imagery bounds and solar irradiance were wrong, and so would have been any farm drawn on VIHA-02 in live mode. No
  wheat farm was on VIHA-02.
- *Fix:* `farms.catalogue.sites()` takes each site's zone from its own centre (`core.geometry.utm_epsg_for`). The two
  farms were placed again (the same windows) and run again. A test checks that every site's centre falls on its
  cube's grid in that zone.

## Research notes

The sources, gathered for this work (2026-12-23):

1. FAO-56, Ch. 6 (Tables 11-12): https://www.fao.org/4/x0490e/x0490e0b.htm
2. FAO-56, Ch. 7 (Table 17, Eq. 70): https://www.fao.org/4/x0490e/x0490e0c.htm
3. FAO-56, Ch. 8 (Table 22): https://www.fao.org/4/x0490e/x0490e0e.htm
4. FAO-66, Ch. 2 (yield response factors): https://www.fao.org/4/i2800e/i2800e02.pdf
5. FAO Water Reports 22, Deficit irrigation practices: https://www.fao.org/4/y3655e/y3655e04.htm
7. Pakistan Economic Survey 2024-25, Ch. 2 (bales, the last intervention price): https://www.finance.gov.pk/survey/chapter_25/2_Agriculture.pdf
8. MNFSR, Crops Area and Production 2024-25: https://mnfsr.gov.pk/SiteImage/Downloads/CAP2024-25.pdf
9. The News, 19 January 2026 (Punjab seed-cotton yields): https://www.thenews.pk/print/1393882-cotton-output-stagnates-as-punjab-s-yield-crisis-drags-national-production
11. TDAP, Maize production and exports (Crop Reporting Service Punjab 2021-22): https://tdap.gov.pk/wp-content/uploads/2024/06/Maize-Updated-V5-.pptx
18. Dawn, 5 May 2025: https://www.dawn.com/news/1908539
20. AARI, Maize and Millets Research Institute FAQs: https://aari.punjab.gov.pk/faqs_mmri
22. Kahlown et al. 2003, PCRWR Research Report 2: https://pcrwr.gov.pk/wp-content/uploads/2020/Water-Management-Reports/Determination%20of%20Crop%20Water%20Requirment%20of%20Major%20Crops%20Under%20Shallow%20Water-Table%20Condition.pdf
23. Shahzad et al. 2019, Scientific Reports 9:7378: https://pmc.ncbi.nlm.nih.gov/articles/PMC6517391/
24. Yar et al. 2003, Asian J. Plant Sci. 2:365-367: https://scialert.net/fulltext/?doi=ajps.2003.365.367
27. Express Tribune, 5 September 2024: https://tribune.com.pk/story/2493607/govt-barred-from-setting-crop-prices
28. The News, 20 July 2025: https://www.thenews.com.pk/print/1329618-domestic-cotton-prices-drop-rs200-400-maund
29. Profit, 30 November 2025: https://profit.pakistantoday.com.pk/2025/11/30/cotton-market-steady-sindh-punjab-balochistan-rates-hold/
30. Business Recorder, Weekly Cotton Review, late October 2025: https://www.brecorder.com/news/amp/40389356
32. PakBiz, 8 September 2025: https://pakbiz.com/corn-shortage-in-punjab-triggers-poultry-feed-cost-surge/
33. USDA FAS GAIN PK2025-0003, Grain and Feed Annual: https://apps.fas.usda.gov/newgainapi/api/Report/DownloadReportByFileName?fileName=Grain+and+Feed+Annual_Islamabad_Pakistan_PK2025-0003.pdf
34. Shoaib et al. 2023, Pak. J. Agri. Sci. 60:419-428 (Sentinel-2 NDVI, Sahiwal): https://api.pakjas.com.pk/downloadPaper/Paper-5278710939-2023-09-30.pdf

Least certain: the Sindh seed-cotton yields (an assumed ginning outturn), the 2025 prices (press reports, one series
for maize), the maize stage lengths (FAO analogue rows), and the first-watering windows (no standard schedule found).
