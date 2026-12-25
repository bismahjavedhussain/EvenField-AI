# Many farms: progress

Branch `farms` (from `ui-redesign`). Plan: [PLAN.md](PLAN.md). Decisions: [DECISIONS.md](DECISIONS.md).

current_step: complete; draft pull request #3 awaits the owner's review (not to be merged before then)

## F1. The five inconsistencies (pilot farm)
- [x] One stress flag per unit and day (`unit_stress_area_share`); both stress metrics derived from it (replay, week accounting, named event `unit_stressed`, tests)
- [x] By-lead depletion skill against persistence and against FAO-56, keys naming their reference (reproduces the recorded values)
- [x] Canal turns as scenarios S11 and S12, not sensitivity ends
- [x] One served threshold (`served_threshold`)
- [x] Sensitivity runs at the main run's settings, against the main run
- [x] Pilot season re-run under the single stress flag (13 jobs that had failed for memory, re-run on 5 workers)
- [x] Pilot re-run of every MILP replay after M16 (20 jobs); registry, snapshot, documents, tests and wording regenerated

## F2. Farms in the backend
- [x] Farm catalogue and store; farm geometry on a site chip
- [x] Farm-aware v2 pipeline: phenology, units, model states, season replay, week plans
- [x] Registry and export per farm; one document per farm and date, farm-level companion files
- [x] API endpoints and a command-line tool; run jobs with stages

## F3. Demonstration farms
- [x] One farm per district on wheat cropland inside a data site, plus the pilot
- [x] Wheat checked by its own NDVI shape, not only the crop map (M14); Okara, Sahiwal and Sanghar re-placed; a moved boundary sets earlier results aside
- [x] Three issue dates per farm across its own season (`--date auto`)
- [x] Maturity from each farm's own NDVI senescence (M15)
- [x] End-of-season look-ahead in the planner (M16), found on the Bahawalnagar replay: the last plan before the irrigation cut-off scores the days to maturity
- [x] Season replays and week plans run (with M16) and exported: 10 farms, 3 issue dates each

## F4. Dashboard for any farm and date
- [x] Farm list and date picker in the top bar; URL parameters
- [x] "Run the model" flow with progress; adding a farm
- [x] Tabs adapt to each farm; screenshots across farms (77 captures clean; six farms checked on every tab)
- [x] The radar-detected season is a headline only on the pilot (M17); frontier labels avoid each other; the log axis follows each farm's smallest loss
- [x] Live mode verified end to end: a farm added through the dashboard's form and the API, the model run from the browser (about 6 minutes for 25 acres), its dashboard served by the API; the farm scene loads across origins (CORS); site images cached

## F5. Coverage
- [x] `docs/farms/COVERAGE.md`: conditions, farm size, compute, farms in the data sites (wheat-like), validation cohort, census population, well types
- [x] Results table from the farm registries (`python -m evenfield.farms report`, checked by a test)

## F6. Finish
- [x] Report ([REPORT.md](REPORT.md)); the README's farms section; README screenshots re-taken after the pilot's re-run (they still showed the pre-M16 figures); a note in the redesign report that its figures predate the re-run
- [x] Final screenshot review (every tab at three sizes, English and Urdu, light and dark, the states, and all ten demonstration farms), with the fixes it found:
  - Compare's frontier labels, placed so that each reads as its own point's label, with leaders in tight clusters (M18). On the pilot, "v1 rule" and "Perfect foresight" had swapped places after M16
  - This week reads `served_threshold` (M05) and lists the units that start late in the order they start ("after U1, U2 and U4")
  - month labels on Overview and Season no longer overlap when a farm's season starts at the end of a month (Faisalabad: "Nov" over "Dec")
- [x] Pushed; draft pull request #3 (`farms` into `ui-redesign`): https://github.com/bismahjavedhussain/EvenField-AI/pull/3
- [x] Live mode run in a browser (the API, and a production build pointed at it), with the fixes it found:
  - the pilot's document was refused (HTTP 422): `?schema=2` arrives as the string "2", which a `Literal[1, 2]` of ints rejects. The parameter is now an integer from 1 to 2; a field without v2 outputs gets 409 rather than a server error; `tests/test_phase4.py` asks for it as the browser does
  - an API error showed as "[object Object]"; it now reads as the API's message
  - a number and its unit symbol (%, Rs, m³, kg, mm) are joined by a no-break space, so no line ends on "4" with "%" on the next (Sanghar's headline)
  - the README's farms section claimed a boundary could be uploaded from the browser; only the API and `python -m evenfield.farms add` take one
- [x] Screenshots again (117 captures, all ten farms) and the full gate: `scripts/run_gate.py --full` passes all ten steps (pytest: 187 passed), in 895 s; pushed to pull request #3
- [x] A light/dark switch in the top bar, at the owner's request (M19): it follows the system until the viewer picks a theme, and the browser remembers it. 118 screenshots (a new state clicks the switch) and the full gate (all ten steps, pytest 187 passed, 949 s) pass; pushed to pull request #3
- [x] At the owner's request: a farm's real boundary drawn in the browser (M20); browser runs leave the demo build alone (M20); removing a farm added in live mode (M21); a farm panel with crop and area filters (M22); the owner's palette (M23). Screenshots reviewed by the owner; the full screenshot set (119 captures) and the full gate (all ten steps, pytest 189 passed, 841 s) passed after fixing two problems the gate found: the coverage table listed a farm added locally (M20), and a property test claimed more than the physics guarantees (docs/v2/DECISIONS.md D20); pushed to pull request #3
- [x] At the owner's request: cotton and autumn maize in Kharif 2025 ([docs/crops](../crops/PLAN.md), C01-C09). The work covered:
  - crop profiles with sources;
  - the deployed network retrained on data before May 2025;
  - four cotton and two maize demonstration farms, each with a season replay and three week plans;
  - the dashboard worded for each farm's crop and season, in English and Urdu;
  - a crop choice when adding a farm.

  No crop came out negative against usual practice. Two faults found on the way were fixed: the VIHA-02 UTM zone (C09) and a square farm's inlet corner (M24), and three wheat farms were run again. The screenshots were reviewed: 151 captures with all 16 demonstration farms, and the screens re-taken after three text fixes ("Both units", "in energy and", the Kharif model's line). The full gate passed all ten steps (pytest 197 passed, 806 s).
- [x] Phones and tablets (docs/ui/DECISIONS.md U10): one scrolling column per tab under 1024 px; pushed as d3b94f3.
- [x] At the owner's request, every fix in the QA review of 25 Dec 2026 (REPORT.md, "The QA review of 25 December 2026"):
  - replays labelled, dates with their year, the data's age coloured from the plan's own date (M27, U11);
  - one comparison on every farm (flooding on demand), the pilot's radar season one labelled line;
  - the "No Sentinel-2" scenario compared against the farmer's own practice (M25);
  - what drives a large saving, the week's one window, the chance scale, wording with verbs, the farm's name in the top bar, the Clay label and the skill chart's reasons, a favicon, a link-preview image and robots.txt;
  - "About this data", a printable report and WhatsApp sharing;
  - ten wheat farms on real field outlines (M26): small, solar and grid pumps, two more in Sindh, and three outside the tested districts (KP, Balochistan, barani Potohar). Four are behind usual practice and are reported as they are, at the owner's decision.

  Not done, and why: real pilots need farmers on the ground; rice and sugarcane are their own project; canal-only and saline farms need new modelling; Punjabi and Sindhi need a native speaker.
