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
