# Many farms: report

EvenField used to run its v2 pipeline for one pilot farm and one issue date. Now the user chooses both. Pick a farm and a date in the top bar, and every tab shows that farm's own results:
- its patches on the satellite grid;
- its season, from its own NDVI;
- its irrigation units, sized to the farm;
- its season replay against every comparison;
- its hour-by-hour plan from the chosen date.

With the EvenField server, a user can also add a farm, drawing its real boundary on the satellite image, and run the model on it from the browser. The same work fixes the five backend inconsistencies found in the results review ([RESULTS_REVIEW.md](../ui/RESULTS_REVIEW.md), Part 3, items 1–3, 5 and 6; item 4, negative headline figures, was handled in the interface). It also answers how many farms the system can and should cover ([COVERAGE.md](COVERAGE.md)).

The plan is in [PLAN.md](PLAN.md), the progress record in [PROGRESS.md](PROGRESS.md) and every decision, M01 to M24, in [DECISIONS.md](DECISIONS.md). The farms then gained two Kharif crops, cotton and autumn maize ([Cotton and maize](#cotton-and-maize) below; [docs/crops](../crops/PLAN.md)).

| Pick a farm in the farm panel | Its own dashboard |
|---|---|
| ![The farm panel: every farm with its district, size, crop and status, filtered by crop and area](../assets/farms_list.png) | ![The Faisalabad demonstration farm's Overview: 29 % less water than flooding on demand, 99.0 % of the expected wheat secured](../assets/farms_faisalabad.png) |

## The five inconsistencies

| Inconsistency | Fix | Decision |
|---|---|---|
| Stress-days counted patches above the stress line, while "days with no unit stressed" tested each unit's average, so a farm could score no stressed day and still carry stress-days | One flag per unit and day: a unit is stressed when at least 10 % of its area (`unit_stress_area_share`) is past its readily available water. Both metrics come from this flag | M02 |
| The weekly canal turns (1.5 h and 12 h) were sensitivity ends, although the main run has no canal turn | They are scenarios S11 and S12; the sensitivity analysis covers five assumptions, ten runs | M03 |
| The sensitivity runs re-planned every second day with 50 scenarios, against their own base (Rs 1,692 per acre) | They use the main run's settings (daily, 100 scenarios) and are compared with the main run itself | M04 |
| "Watered before it stresses" meant a chance of at least 80 % in the earlier interface and 50 % in the redesign | One assumption, `served_threshold` (0.5, more likely than not), read by the plan summaries, the derived figures and the dashboard | M05 |
| By-lead skill was measured against persistence but labelled as skill against the FAO-56 forecast | Both are recorded, under keys that name their reference; the persistence values reproduce the recorded ones exactly | M06 |

The pilot season was re-run under these fixes, and the registry, snapshot, paper, README and model card were regenerated from it.

## Farms in the backend

- **Catalogue.** A farm is a boundary, a district, a data source (a site cube or a field download) and a well and canal profile (`configs/farms/demo_farms.geojson`, `src/evenfield/farms/catalogue.py`). A farm inside one of the 30 data sites reads that site's patches and needs no download. If a boundary moves, its earlier results are set aside, not mixed with the new ones.
- **Pipeline.** For each farm, the v2 pipeline now builds:
  - its season from its own NDVI (M08, M15);
  - its irrigation units, about one per 11 acres (M09);
  - the model's states through the season;
  - the season replay of every policy;
  - week plans for any issue date in its season (M11).
- **Results.** Each farm has its own registry (`results/farms/<id>/registry.jsonl`) and one dashboard document per issue date. A farm's document takes only model-accuracy and joint-probability evidence from the shared registry, so it can never show a pilot number for a figure the farm lacks (M10).
- **Interfaces.** The command-line tool (`python -m evenfield.farms list | add | run | export | report | demo`) and the API cover the same operations:
  - `GET /v1/farms` and `POST /v1/farms` list and add farms;
  - `POST /v1/farms/{id}/runs` starts a run, a background job whose stages `GET /v1/farm-jobs/{job_id}` reports;
  - `GET /v1/farms/{id}/snapshot` serves a farm's document for a date;
  - `GET /v1/sites` lists the data sites a new farm can be drawn on.

## Demonstration farms

There is one farm in each of the ten districts in the data, eight in Punjab and two in Sindh, beside the pilot. Each was placed on patches the crop map calls wheat and whose own NDVI looks like wheat (M07, M14). Each has a season replay and week plans from three issue dates across its own season. The boundaries are placed, not surveyed, and the dashboard says so; the satellite, weather and soil data under them are real.

Across the ten, EvenField used a median 13.4 % less water than usual practice (from 6.0 % more on Qambar Shahdadkot to 29.3 % less), for a median value of Rs 1,326 per acre (from Rs 339 to Rs 5,110). On five of the ten it gave up some wheat for the water it saved, by at most 0.45 maunds per acre. The full tables and what they show are in [COVERAGE.md](COVERAGE.md#results-on-the-demonstration-farms).

## Cotton and maize

At the owner's request, the farms now cover cotton and autumn maize in Kharif 2025, beside wheat in Rabi 2025-26. The plan and the decisions, C01 to C09, are in [docs/crops](../crops/DECISIONS.md).

| The farm panel, filtered to cotton | A cotton farm's own dashboard |
|---|---|
| ![The farm panel filtered to cotton: four farms in Bahawalnagar, Sahiwal, Vihari and Sanghar](../assets/farms_cotton_panel.png) | ![The Sahiwal cotton farm's Overview: 31 % less water than flooding on demand in Kharif 2025, 99.8 % of the expected seed cotton secured](../assets/farms_cotton.png) |
- **Crop profiles.** Each crop's numbers are in `configs/crops.yaml`, each with its source (C03):
  - its season, and where its NDVI peak is looked for;
  - the FAO-33 yield response and the expected yield by province;
  - the 2025 price (there is no support price);
  - the calendar policy and the first-watering window.

  The simulator already applied FAO-56 parameters per crop, patch and day from the crop map. Wheat overrides nothing, so the wheat results did not move.
- **A fair test (C02, C06).** The deployed holdout-in-time model was trained up to October 2025, so it saw Kharif 2025. The Kharif replays use the same network retrained on data before May 2025.
  - Its forecasts are as accurate as the wheat model's: 16.3 mm against 19.2 mm on their test windows.
  - Its 90 % ranges are too narrow in summer: they held 72 % of cotton measurements and 77 % of maize. Its plans are therefore more confident than they should be.
- **Six farms (C05).** Four cotton farms (Bahawalnagar, Sahiwal, Vihari and Sanghar) and two maize farms (Bahawalnagar and Vihari), one per district where the crop is common. Each is at least 78 % its crop and passes the crop's own NDVI shape test. Each has a season replay and three week plans.
- **Results.** EvenField's season value beat usual practice on all six farms, and came within Rs 750 an acre of perfect foresight.
  - *Cotton:* a median 21.8 % less water, from 6.9 % more on Sanghar (where it protected 0.56 maunds of seed cotton an acre) to 66.4 % less on Bahawalnagar. The median value was Rs 8,055 an acre.
  - *Maize:* 58.8 % and 29.3 % less water, worth Rs 14,391 and Rs 5,015 an acre.
  - *Bahawalnagar:* on its sandy soil, usual practice floods so often in the summer heat that 40 % of its water drains below the roots. Its savings therefore overstate a real farm's. There, EvenField also gave up some yield on both crops.

  The tables are in [COVERAGE.md](COVERAGE.md#results-on-the-demonstration-farms).
- **The dashboard.** Every figure is worded with the farm's crop and season: seed cotton (پھٹی in Urdu) for cotton, "Kharif 2025". The farm panel lists the crops, wheat first. A farm added in live mode can be wheat, cotton or maize.
- **Two faults found on the way.**
  - *C09, the site's UTM zone.* The sites file recorded each district's UTM zone, but each data cube was built in the zone of its own centre. The two differ only for VIHA-02, just west of 72° E. The Vihari farms placed there landed about 580 km east. Each site is now read in its cube's zone, and the two farms were placed and run again.
  - *M24, the inlet corner.* On a square farm, two corners tie for "north", and rounding chose the inlet, which orders the units. Re-running Vihari's cotton farm flipped its inlet and moved its value from Rs 5,933 to Rs 4,020 an acre. The westernmost tied corner is now taken. Three wheat farms that had the other corner were run again.

## The QA review of 25 December 2026

A QA pass of the deployed demo (1440, 1024, 768 and 390 px wide) listed what to fix. All of it was done, except what needs data that cannot be made here.

- **Phones and tablets (U10).** Every tab drew its figures on top of each other on a phone, and the farm and language controls were out of reach. Under 1024 px each tab is now one column that scrolls under a two-row top bar; phones get the smaller type roles and charts that move their labels above the bars. 1366 px and wider is unchanged.
- **What kind of result it is (M27, U11).** Every farm is a replay of a past season, and now says so before it shows a figure: pills on Overview ("Replay of Kharif 2025", "Simulated farm" or "Pilot farm", "Rain-fed", "Outside the tested districts"), the year on every date that stands alone, the week's window under the day strip. The data's age is counted from the plan's own date and coloured green, amber or red.
- **One comparison (M27).** Every farm's headline compares against flooding on demand, the pilot too; the pilot's radar-detected season is one labelled line in Compare.
- **The "No Sentinel-2" scenario (M25).** It compared EvenField against a usual practice that had also lost the images, which flooded 21,089 m³ more than it does with them. Compared against the farmer's own practice, the scenario is worth Rs 525 an acre and 3,464 m³, below the main replay, as an outage should be.
- **What drives a large saving.** Compare says how many days usual practice pumped, how deep, and how much drained below the roots (Bahawalnagar's cotton: 101 of 164 days, 1,889 mm, 746 mm drained).
- **Smaller fixes.** The day strip, the plan and the chance grid share one 7-day window; the chance grid has a scale; the This week sentences have verbs ("One of the four units gets water before it is stressed"); the pilot's name fits the top bar; "Plus clay" was the Clay satellite model, not clay soil (the Urdu label said clay soil), and the chart now says why it and the no-forecast model are not used; a favicon, a link-preview image and `robots.txt`.
- **New surfaces.** "About this data", a one-page report that prints or saves as a PDF, and the farmer's message shared to WhatsApp; on a phone, "Tonight" comes first on This week.
- **Ten new farms on real field outlines (M26).** Fields of The World's 2025 outlines (CC BY 4.0) are sparse in Pakistan, so the farms sit where they exist:

  | Farm | Acres | Pump | Value against usual practice | Water | Wheat protected |
  |---|---|---|---|---|---|
  | Hafizabad small | 5.1 | diesel | −Rs 139 an acre | 2.1 % more | 0.00 maunds |
  | Vihari small | 8.5 | diesel | +Rs 1,178 | 1.0 % less | +0.31 |
  | Bahawalnagar small | 10.8 | diesel | +Rs 824 | 2.5 % less | +0.13 |
  | Hafizabad solar | 11.8 | solar | −Rs 1,181 | 34.7 % less | −0.34 |
  | Sheikhupura grid | 19.5 | grid | −Rs 124 | 2.3 % more | −0.02 |
  | Qambar Shahdadkot small | 3.3 | diesel | +Rs 7,400 | 30.0 % more | +2.83 |
  | Qambar Shahdadkot solar | 3.4 | solar | +Rs 4,284 | 22.4 % more | +1.22 |
  | Dera Ismail Khan (KP) | 6.5 | diesel | −Rs 3,113 | 140 % more | 0.00 |
  | Nasirabad (Balochistan) | 12.5 | diesel | +Rs 7,888 | 29.8 % less | −0.01 |
  | Chakwal, barani (Potohar) | 4.1 | a well it does not have | +Rs 1,401 | 38.5 % less | −0.13 |

  Four of the ten are behind usual practice. They are kept and reported, at the owner's decision:
  - a solar pump that runs in daylight only saves a third of the water but cannot always reach the wheat in time (Hafizabad solar);
  - on Dera Ismail Khan, where late-sown wheat emerged in mid-January, usual practice's single watering happened to be enough: even perfect foresight used twice its water. The farm is outside the ten districts the model was tested in;
  - the two small losses (Hafizabad small, Sheikhupura grid) are within Rs 140 an acre of usual practice.

  The three outside farms are flagged as outside the tested area, and the Chakwal farm, which has no well or canal, shows what a tube well run by EvenField would change against rain alone: rain secured 95.4 % of the expected wheat in 2025-26, and the well would have raised it to 99.7 %.
- **Not done, and why.**
  - *Real pilot farms:* they need farmers, wells, boundaries and records on the ground; none can be made from here. Field-outline farms are the closest substitute, and are labelled simulated.
  - *Sugarcane:* it runs about 12 months across both seasons; recorded as its own project. Rice, which needed a ponded-water balance, was added afterwards (below).
  - *Canal-only and saline-groundwater farms:* both need new modelling (no tube well; leaching).
  - *Punjabi and Sindhi messages:* the advice is in Urdu and English; translations into Punjabi and Sindhi need a native speaker to check them.

## Rice (25 December 2026)

Rice stands under water, so it needed a balance of its own (docs/crops/DECISIONS.md C10-C13).

- **The paddy balance.** The state is counted from a full pond: the water the bunds hold (100 mm), then the soil's water above field capacity, then its TAW. FAO-56's rice stress line is relative to saturation (p = 0.20). Seepage and percolation run at FAO's 4-8 mm a day, by texture, under standing water. Once the water has gone they fall to zero as the 15 cm puddled layer above the plough pan drains, since seepage through the bunds needs standing water. Rain beyond the bunds spills. Only rice farms use it; every other patch is computed exactly as before.
- **The comparison.** Usual practice is continuous flooding: it floods every unit again (75 mm) as soon as the standing water has gone. EvenField plans safe alternate wetting and drying with the same forecast, well and optimiser as for the other crops:
  - the field stays flooded for two weeks after transplanting and from a week before to a week after flowering (the NDVI peak);
  - otherwise the water may fall to 15 cm below the surface, never past FAO-56's line;
  - its candidates add a safe-AWD refill, back to about 5 cm, and the full simulator chooses.
  - Both plans read the field's water level, as a farmer does, so the satellite model's error does not enter.
- **Three farms,** in the three rice districts among the ten, at 79-98 % rice. The crop map's rice class fires on more than half the patches of seven other Punjab sites, so the district is part of the test. Transplanting comes from the flooded field (radar or NDVI, the earlier).

  | Farm | Acres | Water, continuous flooding | EvenField | Value | Paddy |
  |---|---|---|---|---|---|
  | Hafizabad | 19.0 | 62,962 m³ | 9.4 % less | +Rs 2,008 an acre | 0.00 maunds |
  | Sheikhupura | 25.3 | 76,410 m³ | 13.2 % less | +Rs 2,579 | 0.00 |
  | Qambar Shahdadkot | 25.3 | 152,820 m³ | 6.9 % less | +Rs 2,724 | +0.01 |

  No rice farm came out behind usual practice. Usual practice's 1,510 mm in Qambar Shahdadkot is close to the 1,420 mm Sindh's farmers report.
- **Three faults found on the way, all fixed:**
  - *The plan never dried the field.* The optimiser takes seepage as given, and the end-of-week credit valued standing water as if it would keep. So even perfect foresight used as much water as continuous flooding. The fixes are the safe-AWD candidate and a credit only for the share of standing water the crop will use.
  - *The benchmarks.* On a paddy, the deterministic plan and perfect foresight now make EvenField's choice on their own information. Before, perfect foresight did worse than EvenField.
  - *The root zone* (C13). The planners started from the crop map's rice root zone (0.2 m all season) while the paddy's grew to 0.5-0.7 m. The record now follows the farm's own crop.
- **Limits.**
  - The seepage rates come from FAO's range, set by texture, and their stop once the field drains is an assumption that field trials support.
  - Rice's Ky (1) has no FAO value. The yield model counts a loss only past FAO-56's line, while field trials of severe drying lose about 23 %, so plans that let a paddy dry look better than they would be. On Qambar Shahdadkot the weekly calendar comes out ahead of EvenField for that reason, at 18 stress-days.
  - The optimiser's daily balance does not count the extra soil evaporation its own waterings cause. The full simulator, which chooses the plan, does. Counting it in the optimiser is the next step (docs/crops/PLAN.md).

## Farms on surveyed fields (27 December 2026)

No open source gives real farm boundaries for Pakistan. The closest open evidence of real fields is the ground-truthing survey that the provincial Crop Reporting Services ran in 2022-23 and that the Asian Development Bank published under CC BY 4.0: 136,822 GPS points where surveyors recorded the crop. Ten new demonstration farms each start from one of those fields, one per district ([M28](DECISIONS.md)).
- **How each farm was placed.** The survey point's field is outlined with the Fields of The World model, run on Sentinel-2 of 2025, since the published outline map holds only 14 % of these fields. Its 2025 satellite record must still look like the surveyed crop under the project's own crop rule. The farm grows from it through neighbouring fields of the same crop to 3-15 acres.
- **What is real.** The survey's record of the field and its crop (in 2023), the outlines (a model's prediction, not land records) and every satellite, weather and soil input. The well and its management are simulated, and the dashboard says so: a "Surveyed field" pill opens what the survey recorded and when.
- **Results against usual practice** (a replay of the season):

| Farm | Crop | Acres | Water saved | Value per acre | Crop difference (maunds/acre) |
|---|---|---|---|---|---|
| Sanghar | cotton | 4.6 | 33.1 % | Rs 24,230 | +0.41 |
| Okara | maize | 4.3 | 45.4 % | Rs 11,535 | +0.58 |
| Bahawalnagar | cotton | 5.7 | 40.8 % | Rs 10,126 | +0.16 |
| Vihari | cotton | 10.7 | 23.5 % | Rs 8,731 | +0.36 |
| Hafizabad | rice | 5.2 | 17.6 % | Rs 5,750 | 0.00 |
| Sargodha | rice | 5.5 | 12.7 % | Rs 5,688 | 0.00 |
| Sheikhupura | rice | 7.5 | 15.6 % | Rs 4,458 | −0.01 |
| Sahiwal | rice | 4.8 | 4.4 % | Rs 1,191 | 0.00 |
| Qambar Shahdadkot | wheat | 14.7 | 7.1 % | −Rs 804 | −0.57 |
| Faisalabad | wheat | 4.9 | −12.4 % | −Rs 2,050 | −0.07 |

- **The two wheat farms are behind,** and the owner decided to show them as they are. On Faisalabad the plan split the water into 22 light waterings against usual practice's 7 floods, and the optimiser does not count the extra evaporation that causes (the next fix). On both farms perfect foresight is also behind usual practice.
- **Caveats.** Sanghar's large value comes from usual practice draining 666 mm below the roots. Okara's maize is short of water under every plan (about 40 stress-days), so it is the least certain. Sahiwal's first farm, maize, was replaced after the pipeline found its season was not maize.
- **Fixed on the way.** Long Sentinel-2 downloads are signed afresh for each chunk: a search-time token expired after about 45 minutes and every later read was refused. Truncated blob reads are retried. A downloaded farm whose boundary moves loses its old record.

## What the farms changed in the method

Running many farms exposed four problems that one farm had hidden. Each is fixed for every farm, the pilot included:
- **M14. Wheat by its shape.** In 2025-26 the crop map cannot run its harvest test, since the data end on 15 April. Potato followed by spring maize therefore passed as wheat, in most of the Okara and Sahiwal sites. A wheat-like patch must now also have a full February canopy and no April green-up. Three demonstration farms were moved.
- **M15. Maturity from senescence.** The single NDVI peak sits on a four- to six-week plateau, so maturity set from it fell three weeks early on two farms. Maturity is now the date the farm's NDVI falls back through 20 % of its amplitude. On the pilot this gives 8 April, against its recorded 10 April.
- **M16. The last plan looks to maturity.** The planner sees one week and credited stored water less and less towards the end of the season. Yet the season counts every stressed day up to maturity, including the dry days after the irrigation cut-off. On Bahawalnagar this cost the whole season's value. Once a plan reaches the cut-off, the days to maturity are now scored as well, in every policy that uses the MILP.
- **M17. The radar season as a headline only on the pilot.** Radar with one pass every 6 to 12 days misses waterings, so on most demonstration farms "this farm's actual season" understates what the farm got. It stays a headline comparison only on the pilot, where its radar record was reviewed.

M16 changed the pilot's headline. Against usual practice, the water saved fell from 19.9 % to 9.8 % and the value from Rs 1,926 to Rs 951 per acre; the wheat difference stayed within sampling noise. The earlier figures depended on the planner's blind spot paying off in a wet April, so they are no longer reported. The sensitivity range is now Rs 773 to Rs 2,382 per acre (storage efficiency, the widest of the five), and the scenarios run from Rs 1,004 (S08) to Rs 5,178 (S12).

## How many farms

In short, from [COVERAGE.md](COVERAGE.md):
- **Today, with no new data:** about 150 to 300 wheat farms of 25 acres fit inside the 30 data sites already on disk.
- **One workstation:** it can plan weeks for a few thousand farms a day; satellite data, not the model, sets the limit.
- **Before scaling:** a validation cohort of about 60 farms over one Rabi season (30 following EvenField, 30 matched), in at least six districts.
- **Eligible population:** about 355,000 farms of 12.5 to 50 acres in Punjab and Sindh (Agricultural Census 2024).
- **Solar wells:** most tube wells in Punjab now report solar. A rollout on solar wells should report water and yield first, and diesel savings only for diesel wells.

## Checks

- `tests/test_farms.py` checks the catalogue, a farm's geometry on its site, the wheat-shape test and the setting aside of results after a boundary moves. It also checks every number in every exported farm document against that farm's registry, and that the coverage tables are current.
- For the crops, it checks:
  - the crop profiles: wheat overrides nothing, and every cotton and maize value has a source and lies in its range;
  - the cotton and maize NDVI shape tests, on synthetic series;
  - each crop farm's own season and its crop share;
  - that a crop farm's document names its crop and season;
  - that placing one crop keeps the other crops' farms;
  - the crop of a farm added in live mode;
  - that every site is read in its cube's own UTM zone (C09).
- The pilot's tests (`test_scheduler.py`, `test_uq_events.py`, `test_v2_snapshot.py`, `test_ui_derived.py`) cover the single stress flag, the look-ahead after the cut-off and the renamed keys.
- The full gate passes: pytest, ruff, the phase 1 to 4 and v2 verifiers, and the frontend typecheck and build. So do the design lint and the screenshots: every tab at three sizes, in English and Urdu, light and dark, plus all ten demonstration farms on every tab.
- The final screenshot review found and fixed three interface faults:
  - on the pilot's Compare chart, "v1 rule" and "Perfect foresight" had swapped places after the re-run; labels are now placed so each reads as its own point's (M18);
  - the This week tab used 0.5 directly instead of `served_threshold`, and listed the units that start late out of order;
  - month labels overlapped when a farm's season starts at the end of a month.
- Live mode was run end to end: a farm added through the dashboard's form, the model run from the browser (about 6 minutes for 25 acres) and its dashboard served by the API.
- A last run of live mode in a browser found that the pilot's own document was refused (`?schema=2` failed the API's validation). That is fixed and now tested, and a refused request reads as a sentence, not "[object Object]".
- A farm drawn in the browser was run end to end (M20): five corners on HAFI-01, 14.0 acres as drawn against 14.04 by the server, 36 patches and one irrigation unit. Its season replay and week plan took 141 s, and every tab then showed its own figures. The run found two sentences that assumed several units or an earlier unit; both now read correctly for any farm.

## Limits

- Two seasons, one per crop: wheat in Rabi 2025-26; cotton and autumn maize in Kharif 2025. The data end on 15 April 2026, before some wheat farms reached maturity.
- The Kharif model's 90 % ranges are too narrow in summer (C06).
- Each demonstration farm's replay uses one sampling seed. On the pilot, four paired seeds gave wheat differences from −0.02 to +0.02 maunds per acre.
- "Usual practice" is a rule, and each farm's own season is estimated from radar that can miss waterings. These are simulations: measured savings need the validation cohort.
- One tube well per farm, with or without a canal turn. Farms over about 100 acres need multi-well scheduling first.
- The static build shows the farms that have been run; adding a farm and running the model need the server.
