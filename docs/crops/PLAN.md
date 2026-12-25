# More crops: plan

EvenField's planning layer was built for wheat in Rabi 2025-26: the hour-by-hour plan, the season replay, and the
figures for wheat protected and rupees per acre (docs/v2, docs/farms). The forecasting layer underneath already covers
several crops and both seasons. This work adds **cotton** and **(autumn) maize** in **Kharif 2025**, with
demonstration farms for each. The dashboard shows each farm's crop, and the farm panel filters by crop and area (M22).

The owner chose the crops (cotton and maize) and the fair test. A model trained on data before May 2025 drives the
Kharif replays, because the deployed holdout-in-time model was trained up to October 2025 and so saw Kharif 2025.

Branch `farms`, the same draft pull request (#3). Every number comes from a registry, every default from
`configs/assumptions.yaml` or the crop profiles, and every crop value has a source.

## What exists to build on

- **Physics.** `physics/fao56_evapotranspiration.py` already holds FAO-56 parameter sets for wheat, cotton, maize and
  rice (Kc, Kcb, rooting depth, p, stage lengths). The satellite Kcb, from fraction cover, is crop-generic.
- **Crop maps.** The site data carry a crop map for each season (Kharif 2024, Kharif 2025, Rabi 2024-25, Rabi
  2025-26) from `physics/crop_typing.py`. The classes are wheat, cotton, rice, maize, perennial and other, using
  NDVI phenology and, for rice, the SAR flood signature.
- **Data.** 2 August 2024 to 15 April 2026 at all 30 sites, so Kharif 2025 (April to December 2025) is complete.
- **Training.** `models/train_and_ablate.py` has a spatiotemporal protocol with a split date. The deployed variant
  trained in 11 minutes on the RTX 4050.

## Work packages

**C1. Crop profiles, with sources.** For each crop:
- the season window and its intervals (sowing to emergence, peak to maturity), from the farm's own NDVI as for
  wheat;
- the FAO-33 yield response Ky, the expected yield by province, the price, the depth of one irrigation;
- the agronomic rules: when the first irrigation comes, when water stops before picking or harvest, and the calendar
  policy's waterings.

The profiles live in one configuration file. Wheat's values move there unchanged, so the wheat results do not move.

**C2. Recognising the crop.** The crop map's Kharif 2025 classes, checked against each crop's own NDVI shape (as M14
does for wheat):
- cotton emerges May to early July, has a long season (at least 140 days) and peaks August to mid-October;
- autumn maize emerges mid-July to early September, has a short season (70 to 130 days) and peaks September to
  mid-November.

The result is a count of crop-like patches by site, to place the farms.

**C3. A crop-aware season for each farm.** `farm_phenology` takes the farm's crop and searches that crop's window. The
replay window, the planning window (`season_dates`) and the three issue dates follow from it.

**C4. A model that has not seen Kharif 2025.** Retrain the deployed variant (`pi_fusion`) with the spatiotemporal
protocol and a 1 May 2025 split: every training and calibration target precedes it. Record its skill on Kharif 2025
in the two never-seen districts. The Kharif replays use it; wheat keeps its own holdout model.

**C5. The planner for any crop.** Crop parameters flow through:
- the plan inputs and the simulator;
- the accounting (yield loss with the crop's Ky, its price and expected yield);
- the policies (the calendar, the agronomic rules);
- the season replay, the week plans and the registry keys.

The farm's crop is recorded in its catalogue entry and its document.

**C6. Demonstration farms.** One cotton farm and one maize farm in each district where the crop is common enough in
the data sites, placed on crop-like patches. Each gets a season replay and three issue dates. As before, the boundaries
are placed, not surveyed.

**C7. The dashboard for any crop.**
- *Wording:* every wheat-specific string takes the farm's crop and season: "of the expected cotton", the season name,
  the yield units (seed cotton for cotton).
- *Panel:* it lists the crops.
- *Charts:* months follow the farm's season.
- *Screenshots:* they cover a cotton farm and a maize farm.

**C8. Coverage, report, gate.**
- *Coverage:* COVERAGE.md gains the crops: where the results hold, and a results table by crop.
- *Report:* REPORT.md and the README.
- *Checks:* tests, the full gate, then commit and push.

## Status

- [x] C1. Crop profiles with sources: `configs/crops.yaml`, `farms/crops.py` (C03); each value carries its range, rationale and source into the farm's assumptions file (C07)
- [x] C2. Recognising the crop: the cotton and maize NDVI shape tests, checked against the crop map (C05)
- [x] C3. A crop-aware season for each farm: `farm_phenology` searches the crop's window; the replay window, the planning window and the issue dates follow
- [x] C4. The Kharif model: `pi_fusion` retrained with a 1 May 2025 split (`--temporal-split`), its accuracy recorded (C06)
- [x] C5. The planner for any crop: crop values through the assumptions; the sampled depletion fraction follows the crop (C07); the farm's crop in its catalogue entry and document
- [x] C6. Demonstration farms: four cotton and two maize, each with a season replay and three week plans (C05); the Vihari farms placed again after the UTM zone fix (C09)
- [x] C7. The dashboard for any crop: crop and harvest words in English and Urdu, the season name, the peak label, the panel's crop order, a crop choice when adding a farm (C08)
- [x] C8. Coverage by crop (`python -m evenfield.farms report`), report and README, tests, screenshots (151 captures and the re-taken screens), the full gate (all ten steps, pytest 197 passed), commit and push to pull request #3

## Rice (25 December 2026)

The owner asked for rice after the QA review. Rice stands under water, so it needs more than a crop profile: a paddy
balance in which usual practice keeps the field flooded and EvenField plans safe alternate wetting and drying (C10).
The owner's rule holds: a crop whose results are negative against usual practice is reported before it is committed.

**R1. A paddy balance** in the FAO-56 simulator. It is used only on rice farms, so every other farm's results stay as
they were (C10).

**R2. The rice profile** with sources in `configs/crops.yaml`. A new FAO-56 parameter set (`CROPS["rice_paddy"]`)
applies to the whole farm from its transplanting, with the root zone it grows (C10, C13).

**R3. Recognising rice and placing the farms:** the crop map's rice class, the NDVI shape and the three rice districts
among the ten (C11).

**R4. Each farm's season:** transplanting from the flooded field, flowering from the NDVI peak (C11).

**R5. The plans:**
- usual practice on a paddy is continuous flooding;
- EvenField's line follows safe AWD, with a safe-AWD refill among its candidates;
- the deterministic plan and perfect foresight make the same choice on their own information;
- the week plans start from the replayed field's water level (C10).

**R6. The dashboard:** words, a pill, the panel and the add-farm form (C12).

**R7. Runs, coverage, report, tests, screenshots, the full gate,** then commit and push to pull request #3.

### Status

- [x] R1. The paddy balance (paddy keys of `dual_kc_water_balance`), tested (`tests/test_paddy.py`)
- [x] R2. The rice profile with sources; the whole-farm crop and its root zone (C13)
- [x] R3. Shape test and placement: three rice farms (Hafizabad, Sheikhupura, Qambar Shahdadkot)
- [x] R4. Seasons from each farm's own record
- [x] R5. Replay and week plans for a paddy
- [x] R6. The dashboard's words and pill
- [ ] R7. Runs, coverage, report, screenshots, the full gate, commit and push

### Next

- *The evaporation from frequent watering.* The optimiser's daily balance takes crop ET from the no-irrigation
  rollout, so it does not count the extra soil evaporation that its own waterings cause. Its light, frequent rounds
  can therefore lose more water to evaporation than full floods lose to drainage, most of all on a farm with one unit,
  in hot weather, under an open canopy. The full simulator, which scores the candidates, counts it; the proposals do
  not. Counting it in the optimiser changes every crop's plans, so every farm would be run again.
