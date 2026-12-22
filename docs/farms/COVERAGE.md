# How many farms EvenField can, and should, cover

Short answer:
- **Today, with no new data:** about 150 to 300 wheat farms of 25 acres can be run inside the 30 data sites the model already has (see "With no download at all").
- **Technically:** one workstation like the development machine can plan weeks for a few thousand farms a day; downloading and checking satellite data, not the model, sets the limit.
- **Before scaling:** the results should be validated on about 60 farms over one Rabi season (30 following EvenField, 30 matched farms that do not), across at least six districts.
- **Eligible population:** about 355,000 farms of 12.5 to 50 acres with their own tube well in canal-irrigated Punjab and Sindh, by the Agricultural Census 2024.
- **What the ten demonstration farms show (simulation):** EvenField's season value against usual practice was positive on every farm but varied about tenfold between them, and on six of the ten it gave up some wheat for the water it saved (see "Results on the demonstration farms").

The sections below give the basis for each figure; where a figure is an estimate rather than a measurement, it says so.

## Where the results hold

| Condition | Why it matters | Where it comes from |
|---|---|---|
| Wheat in Rabi | The crop model (FAO-56 dual Kc, FAO-33 yield response) and the stress line are for wheat | `configs/assumptions.yaml` |
| Canal-irrigated Indus plains of Punjab and Sindh | The model was trained on 8 districts and checked in 2 it never saw (Hafizabad and Sanghar): 89–92 % of measurements fell inside the 90 % ranges there | Accuracy tab; `docs/MODEL_CARD.md` |
| One tube well, with or without a canal turn | The scheduler plans one well's hours; two or more wells need an extension | `docs/v2/DECISIONS.md` D13 |
| A clear Sentinel-2 wheat season | Sowing, emergence, heading and maturity come from the farm's own NDVI; without a clear season the pilot's dates are used and the dashboard says so | `docs/farms/DECISIONS.md` M08 |
| Wheat by its NDVI shape, not only by the crop map | In 2025-26 the crop map cannot run its harvest test (the data end on 15 April), so potato followed by spring maize passes as wheat. A farm whose own NDVI lacks a full February canopy, or greens up again in April, is flagged | `docs/farms/DECISIONS.md` M14 |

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

So about 150 to 300 wheat farms can be added and run today, with their data already on disk. Okara and Sahiwal contribute little: most of their Rabi land in these sites is potato followed by spring maize (no square 25-acre farm in Sahiwal's three sites is 90 % wheat-like; its demonstration farm is 88 %). The ten demonstration farms are one per district, placed where the crop map shows wheat and the NDVI agrees.

## Results on the demonstration farms

<!-- farms:results:start -->
Season replay of Rabi 2025-26 on a diesel well, EvenField against usual practice (a rule that floods every unit when any part of the farm nears its stress line). A positive difference means EvenField did better.

| Farm | Acres | Units | Days | Water, usual practice (m³) | Water, EvenField (m³) | Water saved | Diesel saved (L) | Wheat (maunds/acre) | Value (Rs/acre) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Jaranwala pilot farm (pilot) | 44.3 | 4 | 129 | 68,769 | 62,045 | +9.8 % | +139 | −0.01 | +951 |
| Bahawalnagar | 25.3 | 2 | 122 | 45,846 | 41,771 | +8.9 % | +84 | −0.13 | +587 |
| Faisalabad | 50.6 | 5 | 129 | 109,419 | 77,327 | +29.3 % | +662 | +0.29 | +5,110 |
| Hafizabad | 25.3 | 2 | 127 | 38,205 | 29,851 | +21.9 % | +172 | −0.11 | +1,760 |
| Okara | 50.6 | 5 | 123 | 63,573 | 51,042 | +19.7 % | +258 | +0.45 | +3,191 |
| Sahiwal | 25.3 | 2 | 140 | 61,128 | 57,257 | +6.3 % | +80 | +0.27 | +1,948 |
| Sargodha | 50.6 | 5 | 117 | 61,128 | 53,793 | +12.0 % | +151 | −0.06 | +722 |
| Sheikhupura | 25.3 | 2 | 120 | 38,205 | 30,768 | +19.5 % | +153 | −0.14 | +1,399 |
| Vihari | 50.6 | 5 | 123 | 114,309 | 92,303 | +19.2 % | +454 | −0.45 | +1,253 |
| Qambar Shahdadkot | 25.3 | 2 | 96 | 45,540 | 42,076 | +7.6 % | +71 | −0.09 | +584 |
| Sanghar | 50.6 | 5 | 123 | 147,318 | 141,308 | +4.1 % | +124 | +0.12 | +1,195 |

Days with no unit stressed, and stress-days (the farm's area above its stress line, counted in stressed units, summed over days):

| Farm | Days with no unit stressed: usual practice | EvenField | Stress-days: usual practice | EvenField |
|---|---:|---:|---:|---:|
| Jaranwala pilot farm (pilot) | 93 % | 84 % | 0.8 | 1.0 |
| Bahawalnagar | 100 % | 93 % | 0.0 | 1.5 |
| Faisalabad | 90 % | 56 % | 9.0 | 6.4 |
| Hafizabad | 100 % | 95 % | 0.0 | 0.3 |
| Okara | 89 % | 91 % | 4.4 | 0.4 |
| Sahiwal | 89 % | 43 % | 9.4 | 10.6 |
| Sargodha | 99 % | 81 % | 0.2 | 0.9 |
| Sheikhupura | 100 % | 90 % | 0.0 | 1.1 |
| Vihari | 89 % | 30 % | 3.5 | 7.4 |
| Qambar Shahdadkot | 99 % | 83 % | 0.1 | 1.8 |
| Sanghar | 76 % | 76 % | 10.1 | 6.0 |

Across the 10 demonstration farms, EvenField used a median 15.6 % less water than usual practice (from 4.1 % to 29.3 %), for a median value of Rs 1,326 per acre (from Rs 584 to Rs 5,110). The wheat difference ranges from -0.45 to 0.45 maunds per acre. On the pilot, four paired sampling seeds gave from -0.02 to 0.02 maunds per acre; each farm's replay uses one seed.
<!-- farms:results:end -->

The tables are written from the farm registries by `python -m evenfield.farms report`; `tests/test_farms.py` checks they are current.

What the farms show:
- **Where EvenField helps most.** On the larger five-unit farms, where usual practice floods often (Faisalabad, Okara), it both protects more wheat and uses a fifth to nearly a third less water.
- **Where it trades wheat for water.** On Vihari, units mix fast- and slow-drying patches. The plan accepts part of a unit above its stress line rather than flooding the whole unit, and gives up some wheat for the diesel it saves. A farmer who wants no stress at all would choose the cautious setting (CVaR), which the season replay does not test.
- **Mixed cropping.** Sahiwal's farm is 88 % wheat-like (M14). Its other patches, potato followed by maize, trip the per-unit stress flag under any plan that does not flood the whole farm, so its days with no unit stressed understate how the wheat did: EvenField protected more of it.
- **The end of the season.** Before M16 the planner could reach the irrigation cut-off with the soil part-empty: on Bahawalnagar that cost all of the season's value. With the look-ahead it waters before the cut-off. In a wet finish that water is partly wasted (Hafizabad, where about 90 mm of rain fell after the cut-off in 2026), which is the price of not losing the crop in a dry one.
- **Sindh.** On Sanghar usual practice itself left the crop stressed on many days; EvenField reduced that and protected more wheat while using a little less water. Water savings on the two Sindh farms were among the smallest of the ten.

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
