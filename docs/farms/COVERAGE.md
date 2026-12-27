# How many farms EvenField can, and should, cover

Short answer:
- **Today, with no new data:** about 150 to 300 wheat farms of 25 acres can be run inside the 30 data sites the model already has (see "With no download at all").
- **Technically:** one workstation like the development machine can plan weeks for a few thousand farms a day; downloading and checking satellite data, not the model, sets the limit.
- **Before scaling:** the results should be validated on about 60 farms over one Rabi season (30 following EvenField, 30 matched farms that do not), across at least six districts.
- **Eligible population:** about 355,000 farms of 12.5 to 50 acres with their own tube well in canal-irrigated Punjab and Sindh, by the Agricultural Census 2024.
- **What the ten wheat demonstration farms show (simulation):** EvenField's season value against usual practice was positive on every farm but varied about fifteenfold between them, and on five of the ten it gave up some wheat for the water it saved (see "Results on the demonstration farms").
- **Ten farms on surveyed fields (simulation, M28):** each starts from a field the Crop Reporting Service surveyed in 2022-23, one farm per district. EvenField was ahead of usual practice on the eight cotton, rice and maize farms, using 4 % to 45 % less water, for Rs 1,191 to Rs 24,230 an acre. It was behind on the two wheat farms: Faisalabad (−Rs 2,050 an acre, 12 % more water) and Qambar Shahdadkot (−Rs 804).
- **Cotton and maize (Kharif 2025, simulation):** on the first four cotton and two maize farms, EvenField's season value against usual practice was positive on every farm, and within Rs 750 an acre of perfect foresight. On sandy farms, usual practice floods so often in the summer heat that the largest savings overstate what a farmer would see.

The sections below give the basis for each figure; where a figure is an estimate rather than a measurement, it says so.

## Where the results hold

| Condition | Why it matters | Where it comes from |
|---|---|---|
| Wheat in Rabi 2025-26; cotton, autumn maize and rice in Kharif 2025 | The crop model (FAO-56 dual Kc, FAO-33 yield response) and the stress line are set per crop, with sourced values | `configs/assumptions.yaml`, `configs/crops.yaml`; `docs/crops/DECISIONS.md` C03, C10 |
| A paddy's seepage and percolation | They set what continuous flooding loses and so what safe alternate wetting and drying saves. FAO's 4-8 mm a day is set by soil texture, and the loss stops once the puddled layer above the plough pan has drained. Field trials support that, but these data cannot check it. Rice's yield response (Ky 1) is an assumption too | `docs/crops/DECISIONS.md` C10 |
| Canal-irrigated Indus plains of Punjab and Sindh | The model was trained on 8 districts and checked in 2 it never saw (Hafizabad and Sanghar): 89–92 % of measurements fell inside the 90 % ranges there | Accuracy tab; `docs/MODEL_CARD.md` |
| One tube well, with or without a canal turn | The scheduler plans one well's hours; two or more wells need an extension | `docs/v2/DECISIONS.md` D13 |
| A clear Sentinel-2 season of the crop | Sowing, emergence, the crop's peak and maturity come from the farm's own NDVI; without a clear season the crop's typical dates are used (the pilot's, for wheat) and the dashboard says so | `docs/farms/DECISIONS.md` M08; `docs/crops/DECISIONS.md` C05 |
| The crop by its NDVI shape, not only by the crop map | In 2025-26 the crop map cannot run its harvest test (the data end on 15 April), so potato followed by spring maize passes as wheat. A farm whose own NDVI lacks a full February canopy, or greens up again in April, is flagged. Cotton and maize have their own shape tests; NDVI alone does not separate autumn maize from rice, so maize also needs the crop map's radar flood test | `docs/farms/DECISIONS.md` M14; `docs/crops/DECISIONS.md` C05 |
| The Kharif model's ranges | The Kharif replays use a model trained on data before May 2025. Its forecasts are as accurate as the wheat model's, but its 90 % ranges held 72 % of cotton measurements and 77 % of maize, so its plans are more confident than they should be | `docs/crops/DECISIONS.md` C06 |

Districts outside the ten in the data are plausible but unchecked: before serving a new district, its calibration should be measured the way Hafizabad and Sanghar were.

## Farm size

The model sees a farm as 40 m patches, about 0.4 acre each, and plans in irrigation units of about 11 acres:

| Farm size | Patches | Units | What works |
|---|---|---|---|
| Under 5 acres | under 12 | 1 | The forecast and the "when" work, but there is no "which part first": the whole farm is one unit |
| 12.5–50 acres (half to two murabbas) | 30–125 | 1–5 | The full plan: which unit first, hours per killa, the canal turn. The sweet spot |
| 50–100 acres | 125–250 | 5–9 | Works, but one well of one cusec often cannot water every unit in a week; more wells need the extension above |
| Over 100 acres | — | — | Multi-well scheduling is needed first |

## What one machine can run

These are measured on the development machine: 12 logical cores, an RTX 4050 laptop GPU and 16 GB of RAM.

| Step | Measured cost | Notes |
|---|---|---|
| A new farm inside a data site | No download | Its patches come from the site's cube |
| A new farm elsewhere | About 5 minutes of downloads (the pilot farm: 66 MB in 304 s) | Planetary Computer, Open-Meteo, SoilGrids |
| Phenology and irrigation units | About 1 s per farm | From the farm's own NDVI and soil |
| Model states for a season | 15–23 s per farm (96–140 decision days) | The holdout-in-time network on the GPU, for the whole 32 × 32 site grid |
| The week plan for one issue date, six supply options | 15–115 s on a 25-acre farm (2 units); 27–600 s on a 50-acre farm (5 units) | The late-season weeks are the slowest, when the MILP uses its full time limit; measured while replays shared the CPU |
| The season replay of one farm, every policy | Rules 15–25 s; deterministic plan and perfect foresight 40–400 s; EvenField 6.5–35 min | One process each; needed to evaluate a farm, not to advise it |
| Memory | About 1 GB per farm replay worker, 2 GB per pilot worker, 3.7 GB for a week-planning process | On 16 GB with the usual desktop load, four or five replays run at once |

**Estimate.** Daily advice needs only the week plan on the farm's own well, about a sixth of the six-option cost: roughly 3–100 s of computing per farm. Four workers would then plan several thousand farms a day on this one machine. At that scale the limit is satellite data. Scenes should be processed per Sentinel-2 tile rather than per farm, and checked for clouds and errors. The model and the scheduler are not the limit.

## With no download at all

Each of the 30 data sites covers 1.28 km × 1.28 km, about 405 acres, of almost pure cropland (98–100 % in the land-cover screen). A farm needs one patch of margin inside its site, which leaves 900 patches per site. Counting only patches that are wheat on the crop map and also look like wheat in their own NDVI (M14):
- **By area:** the wheat-like land adds up to 303 farms of 25 acres (64 patches each) across the 30 sites. The crop map alone would say 363.
- **As compact farms:** a greedy search finds 146 non-overlapping square 25-acre farms that are at least 90 % wheat-like. Real holdings are not square, so this is a lower bound.

So about 150 to 300 wheat farms can be added and run today, with their data already on disk. Okara and Sahiwal contribute little: most of their Rabi land in these sites is potato followed by spring maize (no square 25-acre farm in Sahiwal's three sites is 90 % wheat-like; its demonstration farm is 88 %). The ten wheat demonstration farms are one per district, placed where the crop map shows wheat and the NDVI agrees.

For Kharif 2025, counted with each crop's own tests (the crop map's class in the crop's peak window, and the crop's NDVI shape; docs/crops/DECISIONS.md C05), the cotton-like land adds up to about 43 farms of 25 acres, four fifths of it in Sanghar, Sahiwal, Vihari and Bahawalnagar. The maize-like land in Punjab adds up to about 7. Far fewer cotton and maize farms than wheat farms can therefore be run without new data.

## Results on the demonstration farms

<!-- farms:results:start -->
### Wheat, Rabi 2025-26

Season replay of Rabi 2025-26 on a diesel well, EvenField against usual practice (a rule that floods every unit when any part of the farm nears its stress line). A positive difference means EvenField did better.

| Farm | Acres | Units | Days | Water, usual practice (m³) | Water, EvenField (m³) | Water saved | Diesel saved (L) | Wheat (maunds/acre) | Value (Rs/acre) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Jaranwala pilot farm (pilot) | 44.3 | 4 | 129 | 68,769 | 62,045 | +9.8 % | +139 | −0.01 | +951 |
| Nasirabad | 12.3 | 1 | 163 | 50,329 | 35,352 | +29.8 % | +309 | −0.01 | +7,888 |
| Dera Ismail Khan | 5.9 | 1 | 91 | 2,038 | 4,890 | −140.0 % | −59 | 0.00 | −3,113 |
| Bahawalnagar | 25.3 | 2 | 122 | 45,846 | 42,382 | +7.6 % | +71 | −0.08 | +620 |
| Bahawalnagar small | 8.7 | 1 | 128 | 20,172 | 19,663 | +2.5 % | +10 | +0.13 | +824 |
| Chakwal barani | 3.6 | 1 | 88 | 2,649 | 1,630 | +38.5 % | +21 | −0.13 | +1,401 |
| Faisalabad | 50.6 | 5 | 129 | 109,419 | 77,327 | +29.3 % | +662 | +0.29 | +5,110 |
| Faisalabad surveyed-field | 4.7 | 1 | 139 | 10,697 | 12,022 | −12.4 % | −27 | −0.07 | −2,050 |
| Hafizabad | 25.3 | 2 | 127 | 38,205 | 29,851 | +21.9 % | +172 | −0.11 | +1,760 |
| Hafizabad small | 4.7 | 1 | 121 | 4,890 | 4,992 | −2.1 % | −2 | 0.00 | −139 |
| Hafizabad solar-pump | 11.9 | 1 | 129 | 21,735 | 14,186 | +34.7 % | 0 | −0.34 | −1,181 |
| Okara | 50.6 | 5 | 123 | 61,128 | 52,061 | +14.8 % | +187 | +0.55 | +3,089 |
| Sahiwal | 25.3 | 2 | 140 | 61,128 | 57,257 | +6.3 % | +80 | +0.27 | +1,948 |
| Sargodha | 50.6 | 5 | 117 | 61,128 | 53,793 | +12.0 % | +151 | −0.06 | +722 |
| Sheikhupura | 25.3 | 2 | 120 | 38,205 | 30,768 | +19.5 % | +153 | −0.14 | +1,399 |
| Sheikhupura grid-pump | 19.8 | 2 | 77 | 18,033 | 18,440 | −2.3 % | 0 | −0.02 | −124 |
| Vihari | 50.6 | 5 | 123 | 114,309 | 92,303 | +19.2 % | +454 | −0.45 | +1,253 |
| Vihari small | 7.9 | 1 | 95 | 10,596 | 10,494 | +1.0 % | +2 | +0.31 | +1,178 |
| Qambar Shahdadkot | 25.3 | 2 | 96 | 40,650 | 43,095 | −6.0 % | −50 | +0.28 | +339 |
| Qambar Shahdadkot small | 3.2 | 1 | 97 | 4,075 | 5,298 | −30.0 % | −25 | +2.83 | +7,400 |
| Qambar Shahdadkot solar-pump | 3.2 | 1 | 85 | 6,298 | 7,709 | −22.4 % | 0 | +1.22 | +4,284 |
| Qambar Shahdadkot surveyed-field | 13.8 | 1 | 105 | 35,862 | 33,315 | +7.1 % | +52 | −0.57 | −804 |
| Sanghar | 50.6 | 5 | 123 | 147,318 | 141,308 | +4.1 % | +124 | +0.12 | +1,195 |

Days with no unit stressed, and stress-days (the farm's area above its stress line, counted in stressed units, summed over days):

| Farm | Days with no unit stressed: usual practice | EvenField | Stress-days: usual practice | EvenField |
|---|---:|---:|---:|---:|
| Jaranwala pilot farm (pilot) | 93 % | 84 % | 0.8 | 1.0 |
| Nasirabad | 98 % | 98 % | 1.2 | 0.5 |
| Dera Ismail Khan | 100 % | 100 % | 0.0 | 0.0 |
| Bahawalnagar | 100 % | 94 % | 0.0 | 0.5 |
| Bahawalnagar small | 94 % | 99 % | 3.8 | 0.1 |
| Chakwal barani | 100 % | 89 % | 0.0 | 2.1 |
| Faisalabad | 90 % | 56 % | 9.0 | 6.4 |
| Faisalabad surveyed-field | 99 % | 98 % | 0.2 | 0.5 |
| Hafizabad | 100 % | 95 % | 0.0 | 0.3 |
| Hafizabad small | 100 % | 100 % | 0.0 | 0.0 |
| Hafizabad solar-pump | 100 % | 99 % | 0.0 | 0.2 |
| Okara | 89 % | 86 % | 4.8 | 0.8 |
| Sahiwal | 89 % | 43 % | 9.4 | 10.6 |
| Sargodha | 99 % | 81 % | 0.2 | 0.9 |
| Sheikhupura | 100 % | 90 % | 0.0 | 1.1 |
| Sheikhupura grid-pump | 94 % | 83 % | 0.9 | 1.1 |
| Vihari | 89 % | 30 % | 3.5 | 7.4 |
| Vihari small | 89 % | 98 % | 5.0 | 0.2 |
| Qambar Shahdadkot | 88 % | 90 % | 4.3 | 1.0 |
| Qambar Shahdadkot small | 84 % | 94 % | 13.2 | 0.8 |
| Qambar Shahdadkot solar-pump | 87 % | 94 % | 6.9 | 1.9 |
| Qambar Shahdadkot surveyed-field | 97 % | 58 % | 0.9 | 7.1 |
| Sanghar | 76 % | 76 % | 10.1 | 6.0 |

Across the 22 wheat demonstration farms, EvenField used a median 6.7 % less water than usual practice (from 140.0 % more to 38.5 % less), for a median value of Rs 1,186 per acre (from Rs -3,113 to Rs 7,888). The wheat difference ranges from −0.57 to +2.83 maunds per acre. On the pilot, four paired sampling seeds gave from −0.02 to +0.02 maunds per acre; each farm's replay uses one seed.

Not wheat-like in their own NDVI (M14), so their figures assume wheat: Chakwal barani.

### Cotton, Kharif 2025

Season replay of Kharif 2025 on a diesel well, EvenField against usual practice (a rule that floods every unit when any part of the farm nears its stress line). A positive difference means EvenField did better.

| Farm | Acres | Units | Days | Water, usual practice (m³) | Water, EvenField (m³) | Water saved | Diesel saved (L) | Seed cotton (maunds/acre) | Value (Rs/acre) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Bahawalnagar | 25.3 | 2 | 164 | 193,470 | 64,999 | +66.4 % | +2,648 | −0.22 | +31,258 |
| Bahawalnagar surveyed-field | 7.1 | 1 | 153 | 24,247 | 14,365 | +40.8 % | +204 | +0.16 | +10,126 |
| Sahiwal | 19.0 | 2 | 181 | 108,400 | 74,270 | +31.5 % | +704 | +0.06 | +12,090 |
| Vihari | 19.0 | 2 | 153 | 92,915 | 81,708 | +12.1 % | +231 | +0.03 | +4,020 |
| Vihari surveyed-field | 12.3 | 1 | 134 | 48,902 | 37,390 | +23.5 % | +237 | +0.36 | +8,731 |
| Sanghar | 25.3 | 2 | 163 | 145,179 | 155,163 | −6.9 % | −206 | +0.56 | +1,521 |
| Sanghar surveyed-field | 4.7 | 1 | 157 | 47,069 | 31,481 | +33.1 % | +321 | +0.41 | +24,230 |

Days with no unit stressed, and stress-days (the farm's area above its stress line, counted in stressed units, summed over days):

| Farm | Days with no unit stressed: usual practice | EvenField | Stress-days: usual practice | EvenField |
|---|---:|---:|---:|---:|
| Bahawalnagar | 32 % | 16 % | 6.5 | 18.0 |
| Bahawalnagar surveyed-field | 70 % | 67 % | 23.2 | 15.6 |
| Sahiwal | 75 % | 71 % | 10.2 | 7.5 |
| Vihari | 82 % | 62 % | 10.5 | 8.4 |
| Vihari surveyed-field | 66 % | 37 % | 34.9 | 48.0 |
| Sanghar | 72 % | 75 % | 23.6 | 8.4 |
| Sanghar surveyed-field | 78 % | 71 % | 19.1 | 18.5 |

Across the 7 cotton demonstration farms, EvenField used a median 31.5 % less water than usual practice (from 6.9 % more to 66.4 % less), for a median value of Rs 10,126 per acre (from Rs 1,521 to Rs 31,258). The seed cotton difference ranges from −0.22 to +0.56 maunds per acre. Each farm's replay uses one sampling seed.

### Maize, Kharif 2025

Season replay of Kharif 2025 on a diesel well, EvenField against usual practice (a rule that floods every unit when any part of the farm nears its stress line). A positive difference means EvenField did better.

| Farm | Acres | Units | Days | Water, usual practice (m³) | Water, EvenField (m³) | Water saved | Diesel saved (L) | Maize (maunds/acre) | Value (Rs/acre) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Bahawalnagar | 25.3 | 2 | 100 | 104,223 | 42,993 | +58.8 % | +1,262 | −0.44 | +14,391 |
| Okara surveyed-field | 4.0 | 1 | 89 | 13,244 | 7,234 | +45.4 % | +124 | +0.58 | +11,535 |
| Vihari | 25.3 | 2 | 77 | 66,018 | 46,661 | +29.3 % | +399 | +0.02 | +5,015 |

Days with no unit stressed, and stress-days (the farm's area above its stress line, counted in stressed units, summed over days):

| Farm | Days with no unit stressed: usual practice | EvenField | Stress-days: usual practice | EvenField |
|---|---:|---:|---:|---:|
| Bahawalnagar | 33 % | 31 % | 8.7 | 10.0 |
| Okara surveyed-field | 43 % | 29 % | 41.4 | 40.2 |
| Vihari | 77 % | 83 % | 2.6 | 2.7 |

Across the 3 maize demonstration farms, EvenField used a median 45.4 % less water than usual practice (from 29.3 % to 58.8 %), for a median value of Rs 11,535 per acre (from Rs 5,015 to Rs 14,391). The maize difference ranges from −0.44 to +0.58 maunds per acre. Each farm's replay uses one sampling seed.

### Rice, Kharif 2025

Season replay of Kharif 2025 on a diesel well, EvenField against usual practice (continuous flooding: every unit is flooded again as soon as the standing water has gone anywhere; EvenField plans safe alternate wetting and drying, docs/crops/DECISIONS.md C10). A positive difference means EvenField did better.

| Farm | Acres | Units | Days | Water, usual practice (m³) | Water, EvenField (m³) | Water saved | Diesel saved (L) | Paddy (maunds/acre) | Value (Rs/acre) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Hafizabad | 19.0 | 2 | 114 | 62,962 | 57,053 | +9.4 % | +122 | 0.00 | +2,008 |
| Hafizabad surveyed-field | 5.1 | 1 | 142 | 26,081 | 21,497 | +17.6 % | +94 | 0.00 | +5,750 |
| Sahiwal surveyed-field | 5.5 | 1 | 102 | 22,923 | 21,904 | +4.4 % | +21 | 0.00 | +1,191 |
| Sargodha surveyed-field | 4.7 | 1 | 145 | 32,907 | 28,730 | +12.7 % | +86 | 0.00 | +5,688 |
| Sheikhupura | 25.3 | 2 | 116 | 76,410 | 66,324 | +13.2 % | +208 | 0.00 | +2,579 |
| Sheikhupura surveyed-field | 6.3 | 1 | 146 | 28,119 | 23,738 | +15.6 % | +90 | −0.01 | +4,458 |
| Qambar Shahdadkot | 25.3 | 2 | 110 | 152,820 | 142,224 | +6.9 % | +218 | +0.01 | +2,724 |

Days with no unit stressed, and stress-days (the farm's area above its stress line, counted in stressed units, summed over days):

| Farm | Days with no unit stressed: usual practice | EvenField | Stress-days: usual practice | EvenField |
|---|---:|---:|---:|---:|
| Hafizabad | 100 % | 97 % | 0.0 | 0.4 |
| Hafizabad surveyed-field | 100 % | 96 % | 0.0 | 1.8 |
| Sahiwal surveyed-field | 100 % | 97 % | 0.0 | 1.0 |
| Sargodha surveyed-field | 100 % | 95 % | 0.0 | 2.2 |
| Sheikhupura | 99 % | 97 % | 0.2 | 0.8 |
| Sheikhupura surveyed-field | 100 % | 95 % | 0.0 | 1.8 |
| Qambar Shahdadkot | 95 % | 97 % | 1.4 | 0.9 |

Across the 7 rice demonstration farms, EvenField used a median 12.7 % less water than usual practice (from 4.4 % to 17.6 %), for a median value of Rs 2,724 per acre (from Rs 1,191 to Rs 5,750). The paddy difference ranges from −0.01 to +0.01 maunds per acre. Each farm's replay uses one sampling seed.
<!-- farms:results:end -->

The tables are written from the farm registries by `python -m evenfield.farms report`; `tests/test_farms.py` checks they are current.

What the farms show:
- **Where EvenField helps most.** On the larger five-unit farms, where usual practice floods often (Faisalabad, Okara), it both protects more wheat and uses a seventh to nearly a third less water.
- **Where it trades wheat for water.** On Vihari, units mix fast- and slow-drying patches. The plan accepts part of a unit above its stress line rather than flooding the whole unit, and gives up some wheat for the diesel it saves. A farmer who wants no stress at all would choose the cautious setting (CVaR), which the season replay does not test.
- **Mixed cropping.** Sahiwal's farm is 88 % wheat-like (M14). Its other patches, potato followed by maize, trip the per-unit stress flag under any plan that does not flood the whole farm, so its days with no unit stressed understate how the wheat did: EvenField protected more of it.
- **The end of the season.** Before M16 the planner could reach the irrigation cut-off with the soil part-empty: on Bahawalnagar that cost all of the season's value. With the look-ahead it waters before the cut-off. In a wet finish that water is partly wasted (Hafizabad, where about 90 mm of rain fell after the cut-off in 2026), which is the price of not losing the crop in a dry one.
- **Sindh.** On the two Sindh farms EvenField saved the least water. On Sanghar, usual practice itself left the crop stressed on many days; EvenField reduced that and protected more wheat while using 4.1 % less water. On Qambar Shahdadkot it used 6.0 % more water than usual practice, cut the stress-days from 4.3 to 1.0 and protected 0.28 maunds of wheat an acre.
- **The field-outline farms (M26).** Ten wheat farms sit on Fields of The World's 2025 outlines: small farms, a solar and a grid pump, two more in Sindh and three outside the ten districts. Four are behind usual practice, and are reported as they are (the owner's decision):
  - *Hafizabad solar-pump:* 34.7 % less water, but a pump that runs in daylight only could not always reach the wheat in time (0.34 maunds less an acre, −Rs 1,181).
  - *Dera Ismail Khan:* the wheat was sown late (emergence in mid-January, after a crop that held the field until December), and usual practice's single watering happened to be enough: even perfect foresight used 4,279 m³ against usual practice's 2,038. EvenField used 4,890 m³, close to perfect foresight, for the same wheat (−Rs 3,113). The farm is outside the tested districts.
  - *Hafizabad small and Sheikhupura grid-pump:* within Rs 140 an acre of usual practice either way.
  - *Qambar Shahdadkot's small farms:* usual practice left the wheat short (2.8 and 1.2 maunds an acre protected by EvenField), at 30 % and 22 % more water.
  - *Chakwal barani:* the farm has no well or canal; rain alone secured 95.4 % of the expected wheat, and the replay shows what a well would add.
- **Cotton and maize.** On the first six Kharif farms EvenField's value came within Rs 750 an acre of perfect foresight, either side. On the four surveyed Kharif farms its water came within 10 % of perfect foresight's (Vihari +1.1 %, Bahawalnagar −9.0 %, Sanghar +1.0 %, Okara −2.7 %). Its savings therefore depend on how wasteful usual practice is.
  - *Bahawalnagar:* on its sandy soil the rule pumps water on 101 of the 164 days, and 746 mm of its 1,890 mm drains below the roots. EvenField used 635 mm, close to perfect foresight's 623 mm. No farmer pumps that often, so Bahawalnagar's Rs 31,258 an acre for cotton and Rs 14,391 for maize overstate what a real farm would gain.
  - *Yield given up:* on both Bahawalnagar farms EvenField gave up some yield (0.22 maunds of seed cotton and 0.44 of maize an acre); at these prices the diesel saved is worth more.
  - *Sanghar's cotton:* usual practice could not keep the crop out of stress (23.6 stress-days against EvenField's 8.4). EvenField used 6.9 % more water and protected 0.56 maunds of seed cotton an acre.
- **Rice.** Against continuous flooding, EvenField's safe alternate wetting and drying used 4.4 % to 17.6 % less water on the seven rice farms, for Rs 1,191 to Rs 5,750 an acre, with the same paddy. Most of the saving is seepage and percolation, which stop while the field is drained (C10). Usual practice's water in Qambar Shahdadkot, 1,510 mm over the field season, is close to the 1,420 mm Sindh's farmers report.
  - *Perfect foresight* follows the same safe-AWD rules. It did Rs 1,885 an acre better than EvenField on Hafizabad and Rs 491 better on Qambar Shahdadkot. On Sheikhupura it did Rs 59 worse: it chooses among the same plans, on one season.
  - *The weekly calendar on Qambar Shahdadkot* used 25 % less water than EvenField and stressed the crop on 18 days, for a modelled loss of only 0.15 maunds an acre, so it came out Rs 8,751 an acre ahead. The rice yield model is the reason: it counts a loss only once the soil passes FAO-56's line, linearly with an assumed Ky of 1. Field trials of severe drying (below −20 kPa) lost about 23 % of the yield, so plans that let a paddy dry look better here than they would in a field. EvenField's line stops well before that.
- **The surveyed-field farms (M28).** Each farm is a field that surveyors stood in, with its neighbours of the same crop. Its outlines come from the Fields of The World model, and its 2025 crop was checked twice: on the satellite record before the farm was placed, and again by the pipeline's own phenology.
  - *The two wheat farms behind usual practice:* Faisalabad's 4.9 acres took 22 light waterings where usual practice took 7 floods, so it used 12 % more water. The optimiser does not count the extra soil evaporation that light, frequent waterings cause, which is the weakness already recorded as the next fix. On Qambar Shahdadkot's single 14.7-acre unit EvenField used 7 % less water but gave up 0.57 maunds of wheat an acre. On both, perfect foresight also did worse than usual practice. The losses are kept and shown, as the owner decided.
  - *Sanghar's cotton:* the Rs 24,230 an acre comes mostly from usual practice draining 666 mm below the roots over the season. As on Bahawalnagar's sandy farm, that overstates what a real farm would gain.
  - *Okara's maize:* every plan leaves this crop short. Usual practice and EvenField each have about 40 stress-days, perfect foresight 33, and with no irrigation the model loses 44 maunds an acre. The soil drains fast (405 mm under usual practice). EvenField is ahead (45 % less water, 0.58 maunds an acre more), but this is the least certain of the ten.
  - *Sahiwal:* the first field placed passed as maize on the gap-filled satellite record, but the pipeline's phenology found a short season that does not look like maize (emergence 18 August, peak a month later). It was replaced by a field of rice, Sahiwal's most surveyed crop: 4.4 % less water and Rs 1,191 an acre, with the same paddy.
- **The inlet.** The corner the water enters from orders the units, and so which unit a queue of floods reaches first. On Vihari's cotton farm the other corner gave Rs 5,933 an acre rather than Rs 4,020 (M24). Three wheat farms moved to their north-west corner when the rule was made explicit. On Qambar Shahdadkot that turned 7.6 % less water and 0.09 maunds of wheat given up into 6.0 % more water and 0.28 maunds protected. A real farm's inlet should be recorded with its boundary.

These are simulations against a usual-practice rule, on one season and one sampling seed per farm. They show where the method works and where it needs care; measured savings need the cohort below.

## How many to validate, and why

The season replays are simulations: each farm's "usual practice" is a rule, and its own season comes from radar-detected waterings that may miss some. Real savings need real farms with tube-well hour meters or fuel logs.

**Estimate.** Detecting a 15 % cut in seasonal pumping takes about 63 farms in each group (two-sided 5 % test, 80 % power), if pumping varies by about 30 % between farms. That 30 % is an assumption, not a measurement. Matching farms on their previous season roughly halves the variance, to about 30 per group. A first cohort of about 60 farms is therefore enough to measure the effect: 30 following EvenField and 30 matched comparison farms, over one Rabi season and in at least six districts, including both never-seen ones.

## The eligible population

From the Agricultural Census 2024 (Pakistan Bureau of Statistics, Country Report, Table 1.1):

| | Farms of 12.5 acres or more | Their share of farm area | Farms of 25 acres or more | Farms of 12.5–50 acres |
|---|---:|---:|---:|---:|
| Punjab | 296,527 (5.9 % of farms) | 31.5 % | 90,468 | 270,173 |
| Sindh | 95,708 (5.2 %) | 37.4 % | 26,022 | 85,004 |

Farms of 12.5–50 acres, the sweet spot above, number about 355,000 across the two provinces. Treat the class counts as approximate: in some size classes of the census table the average farm is larger than the class ceiling.

Wheat covered 6.58 million hectares in Punjab and 1.25 million in Sindh in 2024-25 (Ministry of National Food Security and Research, *Crops Area and Production 2024-25*, Table 1).

## Diesel, grid and solar wells

The Agricultural Census 2024 counts 1,490,915 tube wells in Punjab. Of these, 862,238 report solar power, 350,213 electric and 331,059 diesel (a well can report more than one source). In Sindh, 36,246 of 63,578 report solar.

This changes where EvenField's value lies:
- **Diesel wells.** On the pilot farm most of the money value is diesel saved, so the rupee figures apply to these wells directly.
- **Solar wells.** The marginal energy cost of water is close to zero. The value is the water itself (groundwater kept in the aquifer), the wheat protected, and planning around daylight. EvenField already plans a solar well hour by hour from irradiance, and the "groundwater price" assumption can put a value on the water saved.

A rollout on solar farms should therefore report water and yield first, and diesel savings only for diesel wells.

## Sources

- Pakistan Bureau of Statistics, Agricultural Census 2024, Country Report, Table 1.1: https://www.pbs.gov.pk/wp-content/uploads/2020/07/IAC-Country-Report-02-06-2026-2.pdf
- Pakistan Bureau of Statistics, Agricultural Census 2024, Punjab and Sindh reports (tube wells by power source): https://www.pbs.gov.pk/wp-content/uploads/2020/07/IAC-Punjab-Report-25-05-2026-1-1.pdf and https://www.pbs.gov.pk/wp-content/uploads/2020/07/IAC-Sindh-Report-25-05-2026-1-1.pdf
- Ministry of National Food Security and Research, Crops Area and Production (District-wise) 2024-25, Table 1: https://mnfsr.gov.pk/SiteImage/Downloads/CAP2024-25.pdf
- Canal-colony land units (squares of 25 to 27.5 acres; killas of about one acre): Shafiq (2021), *Pakistan Journal of History and Culture* XLII(1): http://pjhc.nihcr.edu.pk/wp-content/uploads/2022/01/1-The-Contradictory-Colonial-Space-revised-Ayesha-Shafiq-21.12.2021.pdf
