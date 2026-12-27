# Many farms: decisions

**M01. Branch.** The work sits on `farms`, started from `ui-redesign`, with a draft pull request into `ui-redesign`. `main`, `v2` and `ui-redesign` receive no commits from this work.

**M02. One definition of "stressed".** A unit is stressed on a day when at least `unit_stress_area_share` of its area (10 %) has depletion above its readily available water. Both season metrics come from that flag:
- **stress-days** add, day by day, the share of the farm above its stress line, counted only in units that are stressed;
- **days with no unit stressed** are the days when no unit is flagged.

A day with no stressed unit therefore adds nothing to stress-days, and the two metrics can no longer disagree. Counting whole units once a tenth of them crossed was tried first: it tripled stress-days in a three-day test (1.6 against 0.47 patch-days), so the figure stopped meaning area above the stress line, and it was dropped.

Before, the first counted every patch above its stress line, and the second tested each unit's average depletion, so a farm could score "no unit stressed on any day" while carrying stress-days. The patch share is still recorded each day as a diagnostic. Wheat loss does not depend on the flag: it comes from each patch's transpiration deficit, as before.

**M03. The canal turn is a scenario.** The main replay runs the diesel well without a canal turn. The two canal-turn runs switched a weekly turn on (1.5 h and 12 h), so they measured adding canal water, not varying an assumption around the value the main run uses. They are now scenarios S11 and S12, numbered after the brief's S01–S10. The sensitivity analysis covers five assumptions (ten runs).

**M04. Sensitivity at full fidelity.** The assumption runs used to re-plan every second day with 50 scenarios, against a matching base (Rs 1,692 per acre), while the main run re-plans daily with 100 (Rs 1,926). They now use the main run's settings, and each end is compared with the main run itself, so the range is measured at the headline's own fidelity.

**M05. One served threshold.** "Watered before it stresses" means a chance of at least `served_threshold` (0.5, more likely than not). The plan summaries, the derived figures and the dashboard read this one assumption. The This week tab's list of units that start late used 0.5 directly until the final review; it now reads the assumption too.

**M06. Skill named by its reference.** The deployed ensemble's by-lead skill was recorded as `v1.by_lead.<target>.skill` and measured against persistence (tomorrow equals today), while the earlier interface called it skill against the FAO-56 forecast. `scripts/eval_skill_by_lead.py` re-creates the cross-fitted test predictions exactly (the four fold models, their normalisers, the test rows) and checks that the persistence skill reproduces the recorded values. It then records:
- `v1.by_lead.<target>.skill_vs_persistence`;
- `v1.by_lead.dr.skill_vs_fao56`, which is new.

The snapshot carries both under those names.

**M07. Demonstration farms.** One farm per district (ten), each a rectangle of whole 40 m patches inside a data site where the crop map classes the patches as wheat through Rabi 2025-26. Sizes alternate between one murabba (8 × 8 patches, about 25 acres) and two (8 × 16, about 50 acres) (`python -m evenfield.farms demo`). The boundaries are placed, not surveyed, and the dashboard says so; the satellite, weather and soil data under them are real.

**M08. Each farm's season from its own satellite record.**
- *Emergence* is the NDVI green-up at 20 % of the season's amplitude, and the NDVI peak is taken as heading, as on the pilot farm.
- *Sowing, maturity and the replay window* follow from the pilot's intervals: sowing 9 days before emergence, maturity 53 days after the peak, and the replay starting 6 days before emergence.
- *Calendar policy:* its waterings are re-timed by stage.
- *Where the data end:* maturity is clamped to 14 April, the day before the data end, and the farm's phenology records the clamp.
- *Without a clear season:* with an amplitude below 0.15 or no green-up crossing, the pilot's dates are used and flagged.

**M09. Units for any farm.**
- *Killa grid:* it follows the farm's minimum rotated rectangle, with as many 36 × 40 karam killas as fit along each side.
- *Clustering:* units are contiguous Ward clusters on soil water capacity (TAW at the peak) and crop vigour (NDVI over the four weeks before the peak). The pilot's Phase 1 salinity indices and v1 zones exist only there.
- *Count:* about one unit per 11 acres, as on the pilot (44.4 acres, four units), from one to six.

**M10. A farm's registry and its document.**
- *Registry:* each farm has its own, `results/farms/<id>/registry.jsonl`.
- *Shared keys:* its dashboard document takes only model-accuracy and joint-probability evidence from the shared registry (`v1.*`, `uq.*`), so a key the farm lacks can never show the pilot's number.
- *Dated keys:* derived figures that depend on the issue date (units watered before they stress) are recorded under dated keys, `week.<t0>.derived.*`.
- *Checks:* `tests/test_farms.py` checks every number in every exported farm document against the farm's registry.

**M11. A farm's week.** For any issue date in a farm's season, usual practice (B2) and EvenField (B5) are planned and scored for the six supply options:
- the deployed ensemble's forecast;
- 400 joint samples, of which 100 drive the optimiser;
- coupled re-forecasts under each plan.

The pilot week's further analyses (the other policies, the value of information, lighter-first) stay with the pilot.

**M12. The dashboard follows each farm's own results.**
- *Hero:* the Overview headline is chosen from the farm's results. It leads with the water saved, else the yield secured, else the value, else it says that usual practice did as well.
- *Signs:* a margin against EvenField is stated as "more water" or "more diesel", never as a negative number, and always with its comparison.
- *Optional blocks:* scenarios and the value-per-acre range appear only where they were run (the pilot). On other farms, Accuracy lists the farm's own inputs instead.

**M13. Live and static.**
- *Live:* with the EvenField server (`NEXT_PUBLIC_EVENFIELD_API`), the dashboard lists every farm in the catalogue. It can add a farm on a data site, run the model on it as a background job with stages, and plan a week from any date in the farm's season.
- *Static:* the static build ships the farms that have been run (`frontend/public/farms/`), and running the model needs the server.

**M14. Wheat by its shape, not only by the crop map.**
- *Finding:* the v1 crop rule calls a patch wheat when it is bare at sowing, reaches a full canopy between late January and March, and is senescent at harvest. The harvest test needs at least ten days of mid-April to mid-May data, so for Rabi 2025-26, whose data end on 15 April 2026, the test cannot run and is passed by default (`physics/crop_typing.py`). Potato followed by spring maize, common in Okara and Sahiwal, then passes as wheat: its NDVI peaks in December or January, falls to bare soil by March and greens up again in April.
- *Size:* of the patches the crop map calls wheat, the share that also look like wheat is 10–41 % in the Okara sites, 33–69 % in Sahiwal, 42 % in one Vihari site, and 82–100 % in the other 21 sites.
- *Test:* a wheat-like patch has a median clear-sky NDVI of at least 0.5 in February and does not green up again in April: its 1–15 April maximum is at most 0.2 above its March minimum (`farms/context.py`, `wheat_shape`).
- *Use:* demonstration farms are placed on patches that pass both the crop map and this test. Okara moved to OKAR-02 (93 % wheat-like), Sahiwal to SAHI-01 (88 %) and Sanghar within SANG-02. Every farm's phenology records `wheat_like`; a farm that fails is flagged in the run log and on the dashboard, since its results assume wheat.
- *Scope:* the v1 and v2 pilot results are unaffected (the pilot farm passes). The site-level crop map and the reanalysis that uses it are unchanged; a later season with data through mid-May lets the crop rule's own harvest test run.

**M15. Maturity from the farm's own senescence.**
- *Finding:* wheat's NDVI holds a plateau for four to six weeks (booting to grain filling), so its single highest value is the least stable point of the season. Maturity set at that peak plus the pilot's 53 days (M08) fell three weeks early on two farms (Okara 13 March, Faisalabad 28 March), while their NDVI was still above 0.5 in mid-March.
- *Rule:* maturity is the date the farm's NDVI falls back to the same 20 % of the season's amplitude used for emergence, provided the next clear observation stays below 35 % of the amplitude. On the pilot farm this gives 8 April against its recorded maturity of 10 April (D35). A farm not yet back to that level when the data end (Hafizabad and Sheikhupura in 2025-26) keeps the peak plus 53 days, clamped to 14 April; the phenology records which rule applied (`maturity_from`).
- *Effect:* maturity now falls from 1 to 7 April on the Punjab farms whose NDVI has fallen back, and on 16 and 27 March for the two Sindh farms, where wheat ripens earlier. The planning window ends 21 days before maturity (the 14-day cut-off plus the week of the plan).

**M16. The last plan before the cut-off looks to maturity.**
- *Finding:* on the Bahawalnagar demonstration farm, EvenField's season replay lost 0.58 maunds of wheat per acre against usual practice, and its value fell to zero. The loss came almost entirely in the last 11 days before maturity (24 March to 3 April), after the irrigation cut-off, when no policy may water. Usual practice reached the cut-off with a full profile; EvenField reached it with the soil part-depleted (about 70 mm against a stress line near 90 mm), and the crop then ran dry.
- *Cause:* the planner sees one week. Its terminal value (D26) credits water left at the end of the week at the cost of pumping it later, tapering to zero over the three weeks before maturity, on the reasoning that stored water stops helping then. The season accounting, however, counts every stressed day up to maturity. So in its last plans the planner saw no reason to fill the soil, and the dry days after its horizon were charged to it anyway.
- *Change:* once the plan's last day reaches the irrigation cut-off, the days from the end of the plan to maturity are scored like the days inside it: in blocks of up to four days, depletion grows by the last day's crop ET with no rain, against the last day's stress line, at the last day's loss weight. The terminal value is zero then, since the water cannot be replaced. The same term enters the full-simulator choice between candidate plans (per patch), the surrogate check, and every policy that uses the MILP (B4, B5 and the oracle). Before the cut-off nothing changes. `tests/test_scheduler.py` checks the blocks and that the term alone can justify a last watering.
- *Assumptions:* constant crop ET after the horizon is fair: in the reanalysis, crop ET over the last two weeks averaged 0.87 to 1.25 times its value on the cut-off day across six farms, because rising April heat offsets the ripening canopy. No rain after the horizon is conservative: the planner cannot see beyond its 7-day forecast, so in a wet finish the water it stores is partly wasted (Hafizabad, where about 90 mm fell after the cut-off in 2026), and in a dry finish it saves the crop (Bahawalnagar). The seasonal Ky still counts ripening-stage stress as much as earlier stress, a limitation already stated in the paper.
- *Effect (re-run of every MILP replay):* on the seven farms that ran under both planners, EvenField's wheat loss over the season fell on all seven (Faisalabad 1.06 to 0.39 maunds per acre, Sahiwal 0.88 to 0.46, Bahawalnagar 0.58 to 0.13, Okara 0.18 to 0.01) and its water saving against usual practice fell on all seven. Its value rose where the finish was dry (Bahawalnagar, Faisalabad, Sahiwal) and fell where rain after the cut-off made the stored water unnecessary (Hafizabad, Okara, Sargodha, Sheikhupura); the median value of the seven went from Rs 2,701 to Rs 1,760 per acre. On the pilot farm, the water saving went from 19.9 % to 9.8 % and the value from Rs 1,926 to Rs 951 per acre, with the wheat difference within sampling noise both times. The earlier, larger figures relied on the planner's blind spot paying off in a wet April; they are kept for comparison under `pre_m16/` folders and are not reported.

**M17. The radar-detected season is a headline comparison only on the pilot.**
- *Finding:* each farm's "actual season" (F) replays the waterings Sentinel-1 detected, each a 75 mm flood. On the demonstration farms the record is often far from complete: on Vihari it implies the crop secured 53 % of its expected wheat, while the farm's NDVI shows a healthy canopy through February. Radar with one pass every 6 to 12 days misses waterings, so the comparison overstates EvenField's gain (17 maunds per acre on Vihari).
- *Rule:* the comparison with the farm's actual season stays a headline on the pilot farm, where its radar record was reviewed (docs/v2/DECISIONS.md, D36). On other farms the Overview's yield figure is compared with flooding on demand, and Compare's second block is the wheat against flooding on demand, which can be negative; the actual season stays in the full results table with its note that radar can miss waterings.

**M18. Compare's labels for any farm.**
- *Finding:* the frontier chart placed each plan's label at a hand-set offset and stepped it up or down until it overlapped nothing. On the pilot's re-run (M16), the v1 rule and perfect foresight sit 46 px apart at nearly the same height on a 1440 px screen. "Perfect foresight" was pushed above the v1 rule's point and "v1 rule" above perfect foresight's, so the arrow seemed to start from perfect foresight. On the demonstration farms, labels in tight clusters landed far from their points, and once flipped to the other side they could run off the chart.
- *Rule (`placeLabels` in `frontend/components/charts/place.ts`):* each label takes the best of three kinds of position: beside its point (the hand placement first), beside it on the other side, or above or below it.
  - *Clear:* a position must stay inside the chart and off the points, the arrow, the axis title, the corner note and the other labels.
  - *Its own:* it should read as its own point's label: its attached end within 20 px of its point and clearly nearer it than any other point, and no other point just above or below the text.
  - *Leader:* where no position does, the label takes the nearest open one and a thin leader runs to its point.
  - *Arrangement:* EvenField's label is tried at its six best positions; for each, the others are placed (those with the least room first) and re-placed until none moves, and the arrangement with the lowest total cost is drawn.
- *Effect:* checked on the pilot at three sizes, in English and Urdu, light and dark, and on all ten demonstration farms. Leaders appear only in the tightest clusters (Hafizabad, Okara, Sahiwal, Sanghar, Sheikhupura).

**M19. A light/dark switch in the top bar.**
- *Request:* the owner asked for a switch. Until now the interface followed the system setting only (DESIGN.md).
- *Rule:* the page follows the system setting until the viewer picks a theme with the switch beside the language switch. It shows the theme it leads to: a moon in light, a sun in dark.
  - *Where the choice lives:* `data-theme` on `<html>`, remembered in the browser's local storage. A small script in `<head>` applies it before the first paint, so the page never flashes the other theme.
  - *What follows it:* the CSS tokens (the dark values appear twice in `globals.css`, for the system setting and for the switch, and `npm run lint` checks both against `lib/colors.ts`) and the 3D farm, through `useTheme()` in `lib/theme.ts`.
- *Checks:* a screenshot state clicks the switch in a light browser and shows the page and the farm in dark. Every capture carries the switch, in English and Urdu, at three sizes.

**M20. A farm's real boundary, drawn in the browser.**
- *Request:* the owner asked to mark a farm by its real boundary. The add-farm sheet could only place a square of 12.5, 25 or 50 acres.
- *Rule:* drawing is the default; placing a square remains the alternative.
  - *Drawing:* the viewer clicks the field's corners in turn inside the site's dashed square, then clicks the first corner again to close the boundary. A dashed line follows the pointer to the next corner, Undo removes the last corner (or reopens a closed boundary) and Clear starts again.
  - *Area:* the sheet shows it as the corners are placed. It is computed on a flat projection around the farm, within a fraction of a percent of the server's UTM figure: 14.0 against 14.04 acres on the test farm.
  - *Limits:* a boundary that crosses itself, or one outside the API's 2 to 500 acres, cannot be added. Above 100 acres the sheet notes that one tube well often cannot water every unit within a week (COVERAGE.md).
- *Live runs leave the demo build alone:* a run started from the browser no longer writes the static export. It had written the farm's documents into `frontend/public/farms/` and rewritten the tracked `index.json`, so a farm added in live mode would have shipped with the demo. The API serves a run's documents from the farm's registry, and the results of farms added in live mode stay local (`.gitignore`); only the demonstration farms' results belong to the repository. The coverage table and the static export (`python -m evenfield.farms export`) skip such farms too; the gate found the table listing a farm added locally. `tests/test_farms.py` checks that a browser run asks for no export.
- *Check:* end to end in a browser: a five-cornered farm drawn on HAFI-01, added, run from the browser and read on every tab.

**M21. Removing a farm added in live mode.**
- *Request:* the owner asked how to take a farm they had added out of the list; nothing could.
- *Rule:* `DELETE /v1/farms/{id}`, `python -m evenfield.farms remove`, and a trash button in the farm panel remove a farm added in live mode, with its local data (`data/farms/<id>/`) and results (`results/farms/<id>/`).
  - *Confirmation:* the first click asks (Remove or Keep); only the second removes.
  - *Refusals:* the pilot and the demonstration farms cannot be removed, since their results are part of the repository (403). A farm cannot be removed while the model runs on it (409).
  - *Browser:* the API's CORS settings now allow DELETE.
  - *Test:* `tests/test_farms.py`.

**M22. A farm panel with crop and area filters.**
- *Request:* the owner asked that farms show their crop and be separated by area and crop, whatever filter the user picks, in a side panel.
- *Rule:* the farm's name in the top bar opens a sheet listing every farm.
  - *Filters:* by crop (with counts), then by area: province, then district.
  - *Layout:* farms are grouped by district, and each shows its crop and a status badge (planned, running, not run yet).
  - *Actions:* the sheet also holds the remove button (M21) and "Add a farm". It replaces the farm popover.
  - *Crops:* wheat, cotton and maize (docs/crops), wheat first.

**M23. The owner's palette.**
- *Request:* a livelier, more scannable palette, earthy with clear water, given as design tokens for light. It was applied with judgment where the brief stopped, and screenshots were reviewed before any commit.
- *Rule:* the tokens and their roles are in DESIGN.md (Colour).
  - *Values I derived:* the dark values; `fill` (between the page and the hairline); `irrigating` (sky-500 in the water family).
  - *A deeper amber, `#b45309`, for the thin threshold lines,* because marigold is 2 : 1 on the page.
  - *`water-text` for small water-coloured text,* because cobalt is 4.1 : 1 on white.
  - *The stress ramp* now runs from deep crop green through marigold to terracotta. It keeps comfortable soil dark and stressed soil bright, and the blocks' height carries the same reading.
  - *Lint:* `npm run lint` checks all 25 colour tokens in all three blocks (light, system dark, chosen dark).

**M24. The inlet corner of a square farm.**
- *Problem:* a farm's killas are numbered, and its units ordered head to tail, from the inlet corner: the corner of the farm's rectangle furthest towards `inlet_corner` (north). On a demonstration farm, whose rectangle follows the satellite grid, two corners tie for north to within a nanometre. Rounding in the reprojection decided which one won: the north-west on 13 farms, the north-east on three wheat farms (Bahawalnagar, Okara and Qambar Shahdadkot).
- *Effect:* the unit order decides which unit a queue of floods reaches first when the well is short of water. When the zone fix (docs/crops/DECISIONS.md C09) flipped the Vihari cotton farm's inlet, its value against usual practice moved from Rs 5,933 to Rs 4,020 an acre. The rules reproduce exactly given the same boundary, but another PROJ version could flip a corner.
- *Rule:* corners within 0.5 m of the furthest are tied, and the westernmost of them (inlet north or south) or the northernmost (east or west) is taken (`decision.killas.grid_frame`). A farm with one clear northern corner is unchanged, the pilot included (its next corner is 192 m lower). The three wheat farms were run again with their north-west inlet.
- *Test:* `tests/test_killas.py`.

**M25. A satellite outage is compared with the farmer's own practice (QA of 25 Dec 2026).**
- *Found:* the QA review noticed that scenario S04 (no Sentinel-2 in December and January) showed Rs 3,682 an acre and 24,553 m³ saved, about four times the main replay (Rs 951, 6,724 m³), although losing satellite data should not make EvenField look better.
- *Cause:* the scenario's usual practice (B2) planned from the same degraded estimate as EvenField, because B2 triggers on the planner's perceived state (`decision/replay.py`). Reading the canopy as bare soil with shallow roots, it flooded 89,858 m³ instead of 68,769 m³, while EvenField used 3,260 m³ more than in the main replay.
- *Rule:* a farmer flooding on demand looks at the field, not at satellite images, so S04 now compares EvenField without the images against the main replay's B2 (`scripts/season_outputs.py`). The blind B2 is kept in the registry as `scenario.S04.B2_blind.*`. S04 is now worth Rs 525 an acre and 3,464 m³ (5.0 %), below the main replay, as an outage should be. The other scenarios change the well, the price or the canal, which usual practice does see, so they keep their own B2.

**M26. Demonstration farms on real field outlines (QA of 25 Dec 2026).**
- *Asked for:* small farms (most Pakistani farms are under 12.5 acres), solar and grid pumps, more of Sindh, and farms in KP, Balochistan and barani Potohar. Real pilot farms need farmers, wells and records on the ground, so none can be added from here.
- *Choice:* the ten new farms sit on field outlines predicted from Sentinel-2 by Fields of The World (Global Data, 2nd Edition, 2025; CC BY 4.0), read once with a bounding-box query of the per-UTM-zone GeoParquet and kept in `configs/farms/ftw_fields_2025.geojson` (1,339 outlines in the 30 data sites and six boxes outside them). A farm is a holding of adjacent outlines, closed over gaps of 12 to 40 m (`evenfield.farms.fields`). On a data site at least 75 % of its patches must be the crop on the crop map and in their own NDVI, clear of the other farms and two patches inside the site's edge.
- *Coverage:* the outlines are sparse in Pakistan and not validated there: none in some sites, none over 4 acres in Sindh, mostly potato and maize in Okara. Sahiwal's only wheat holding overlaps the cotton farm and Sanghar's outlines are neither wheat nor cotton, so neither district has a new farm. Outside the data sites there is no crop map: the largest holding in the size range is taken and the farm's own NDVI is checked by the pipeline.
- *Farms:* Hafizabad small (5.1 acres), Vihari small (8.5), Bahawalnagar small (10.8), Hafizabad solar pump (11.8), Sheikhupura grid pump (19.5), Qambar Shahdadkot small and solar (3.3 and 3.4); Dera Ismail Khan (KP), Nasirabad (Balochistan) and Chakwal (barani Potohar), whose data are downloaded per farm and which are flagged as outside the ten districts the model was trained and tested in. All are wheat in Rabi 2025-26.
- *Results, kept as they are (the owner's decision):* three are behind usual practice, Hafizabad small (−Rs 139 an acre, 2 % more water), Hafizabad solar (−Rs 1,181: 35 % less water but 0.34 maunds less wheat, its pump running in daylight only) and Sheikhupura grid (−Rs 124). The others gain Rs 824 to Rs 7,400. The losses are reported, not hidden.
- *Rain-fed:* the Chakwal farm has no well or canal (`profile.water: rain-fed`). Its own season is the no-irrigation line; its plans assume a tube well, to show what one would change, and the dashboard says so.

**M27. Every page says what kind of result it shows (QA of 25 Dec 2026).**
- Each farm is a replay of a past season, and the dashboard now says so: a "Replay of …" pill on Overview, the year on every date that stands alone, the week's window named under the day strip, and "Next irrigation in this replay".
- The data's age is counted from the plan's own issue date: green up to 5 days (one Sentinel-2 revisit), amber to 10, red beyond, in the top bar and on Accuracy.
- One comparison on every farm: flooding on demand. The pilot's radar-detected season stays in Compare as one labelled line (M17).
- A demonstration farm is labelled "Simulated" in the farm panel and on Overview; a farm outside the ten districts and a rain-fed farm say so too.

**M28. Farms on fields the government's crop survey visited (26 Dec 2026).**
- *Why:* no open source gives real farm boundaries for Pakistan. Land records (PLRA, Sindh LARMIS) can only be viewed one parcel at a time, the Punjab parcel map (PULSE) is not public, and company maps (Better Cotton's Sindh farms, Farmdar) need permission. The best open evidence of real fields is the *Ground Truthing Survey Data of Crop Type in Pakistan* (Rabi 2022-23 and Kharif 2023; Asian Development Bank, CC BY 4.0, doi:10.5281/zenodo.11047562). It holds 136,822 GPS points where surveyors of the provincial Crop Reporting Services recorded the crop, with no personal data. All ten districts are covered, but no point falls inside the 30 data sites: the nearest is 0.8 to 6.1 km from a site's centre.
- *Which crop where:* in each district, one of the four modelled crops that the survey recorded there often, chosen so that all four appear. Wheat in Faisalabad (472 points) and Qambar Shahdadkot (613), in Rabi 2022-23. In Kharif 2023: cotton in Vihari (290), Bahawalnagar (435) and Sanghar (676); rice in Hafizabad (919), Sheikhupura (881) and Sargodha (395); maize in Okara (101) and Sahiwal (231). Sugarcane is left out. A farm's crop is the one its survey point recorded.
- *Crops change:* many fields surveyed in 2023 grew something else in 2025. Around the rejected Vihari points only 30-46 % of the fields still looked like cotton, and around the Okara points 6-20 % looked like maize.
- *Outlines:* the published Fields of The World map holds the surveyed field (an outline containing the point, or within 20 m) for only 64 of 300 sampled points in any year from 2023 to 2025, and 43 in 2025. So each farm's outlines come from the same model, run for that farm (`ftw detect`, prue-ccby-b7, CC BY 4.0) on two Sentinel-2 scenes of 2025 (June and November, chosen from the crop calendar), in a 1.4 km box around the point. The model needs at least 128 pixels a side.
- *Placement:* candidate points in random order. The seed is the outline holding the point, or the nearest within 20 m, since surveyors stand on a ridge or a path. A seed over 15 acres is rejected: in Sindh the model once merged 110 acres into one outline. Every outline's median NDVI through the replay season, from Sentinel-2 L2A with clear pixels only, must pass the project's own crop rule (`crops.crop_like`), so the surveyed field still grows the surveyed crop in 2025. For Okara and Sahiwal the series was first interpolated to a daily one across cloudy gaps of up to 40 days, as the project's cubes are, because the monsoon had left the 1-20 July window without a clear scene. The raw series failed every field there. The other eight farms passed on the raw series, which is the stricter test. The farm grows from the seed through adjacent outlines (within 12 m) that also pass, nearest first, to 4-15 acres (at least 3), and is closed over the gaps into one polygon. Where fields meet only at a corner, the farm is the piece holding the surveyed field. The tool runs outside the repository, like the outline extraction of M26. `configs/farms/survey_fields.geojson` keeps each farm's polygon, its outlines, the survey point and the facts, and `python -m evenfield.farms demo --survey` (`evenfield.farms.surveyed`) writes the farms into the config.
- *What is real, and what the page says:* the survey's record that the field grew the crop in 2023, the outlines (a model's prediction from real images, not land records) and every input. The well and its management are simulated. Overview shows "Surveyed field" next to "Simulated farm", with what the survey recorded and when (U14). The farms are inside the ten tested districts, so no "outside" flag applies.
- *The farms:* Faisalabad wheat 4.9 acres (3 fields), Qambar Shahdadkot wheat 14.7 (1 outline), Vihari cotton 10.7 (1), Bahawalnagar cotton 5.7 (3), Sanghar cotton 4.6 (4), Hafizabad rice 5.2 (3), Sheikhupura rice 7.5 (2), Sargodha rice 5.5 (6), Okara maize 4.3 (2) and Sahiwal rice 4.8 (1). In every one the survey point lies inside the surveyed outline. Districts needed 1 to 10 candidates: in Vihari, Bahawalnagar, Okara and Sahiwal most of the fields surveyed in 2023 grew something else in 2025.
- *Sahiwal replaced:* its first farm, maize, passed on the gap-filled record, but the pipeline's own phenology on the downloaded data found a short season that is not maize (emergence 18 August, peak 21 September). It was replaced by the first surveyed rice field that passed on the raw series. The downloaded record of a farm whose boundary moves is now cleared with its results (`FarmContext.ensure_fresh`), since it belongs to the old place.
- *Results against usual practice (B5 against B2, a replay of the season):* eight ahead and two behind. Ahead: Sanghar cotton +Rs 24,230 an acre (33.1 % less water), Okara maize +Rs 11,535 (45.4 %), Bahawalnagar cotton +Rs 10,126 (40.8 %), Vihari cotton +Rs 8,731 (23.5 %), Hafizabad rice +Rs 5,750 (17.6 %), Sargodha rice +Rs 5,688 (12.7 %), Sheikhupura rice +Rs 4,458 (15.6 %) and Sahiwal rice +Rs 1,191 (4.4 %). Behind: Faisalabad wheat −Rs 2,050 (12.4 % more water, 22 light waterings against 7 floods: the optimiser's evaporation blind spot) and Qambar Shahdadkot wheat −Rs 804 (7.1 % less water, 0.57 maunds of wheat given up). On both wheat farms perfect foresight is also behind usual practice. The owner decided to keep all ten and show the losses (27 Dec 2026). Okara's maize is short of water under every plan (about 40 stress-days under usual practice and EvenField), so it is the least certain of the ten.
- *The crop map disagrees:* the rule-based crop map often classes a surveyed field as another crop. It classes as the farm's crop 7 % of Vihari's patches, 0 % of Okara's, 39 % of Hafizabad's and 58 % of Faisalabad's, against 75 % or more for a farm placed on the map. The surveyed farms rest on the survey and the NDVI test instead. Accuracy's note says so beside the crop-map row, and the test of crop farms asks the 75 % only of farms placed on the map.
- *Fixes found on the way (ingestion):* each chunk of a long Sentinel-2 load is now signed afresh. `planetary_computer.sign` keeps a URL's search-time token, which lasts about 45 minutes, so downloads sharing the connection were refused with HTTP 403 once it expired. A truncated blob read ("Read failed", TIFFFillTile) is now retried.

