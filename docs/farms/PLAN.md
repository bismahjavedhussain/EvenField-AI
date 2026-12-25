# Many farms: plan

EvenField so far ran its v2 pipeline (killas and units, joint probabilities, the hourly plan, the season replay, the dashboard snapshot) for one pilot farm and one issue date. This work makes the farm and the date choices of the user: pick a farm, run the model on it, and the dashboard shows that farm's own results for the chosen date. It also fixes the five backend inconsistencies found in the results review, and answers how many farms the system can and should cover.

Branch `farms`, started from `ui-redesign`; draft pull request into `ui-redesign`. `v2`, `main` and the pilot's published results are not rewritten except where a fix changes them, and every changed number is regenerated from the registry.

## What exists to build on

- **Data.** 30 sites of 1.28 km × 1.28 km in 10 districts (8 in Punjab, 2 in Sindh), each a full site cube (Sentinel-2, Sentinel-1, weather, soil) and patch tensors from 2 Aug 2024 to 15 Apr 2026. One site is exactly the model's 32 × 32 grid of 40 m patches. Any farm drawn inside a site needs no download.
- **New farms anywhere** go through the existing field preparation (`prepare_field`: Planetary Computer, Open-Meteo, SoilGrids). It took about 5 minutes for the pilot farm.
- **Cost of a farm**, measured on the pilot farm (44 acres, 129 decision days, one process):
  - the rule-based baselines replay in 16 s;
  - the deterministic plan and perfect foresight take 116 s;
  - EvenField's plan takes 1,408 s, solving a MILP every day over 100 scenarios.
- **Machine:** 12 logical cores and an RTX 4050.

## Work packages

**F1. The five inconsistencies (pilot farm).**
1. *One definition of "stressed".* A unit is stressed on a day when at least a set share of its area (assumption `unit_stress_area_share`, 10 %) has used up its readily available water. Both stress metrics come from this one flag: stress-days are the area-weighted days units spend stressed, and "days with no unit stressed" counts the days with no flag. The patch share stays as a diagnostic.
2. *Skill references.* By-lead depletion skill is recorded against both persistence and the FAO-56 forecast, under keys that name their reference.
3. *The canal turn is a scenario.* Weekly canal turns of 1.5 h (S11) and 12 h (S12) are scenarios, not sensitivity ends.
4. *One served threshold.* "Watered before stress" uses one assumption (`served_threshold`, more likely than not), read by everything that counts it.
5. *Sensitivity at full fidelity.* The assumption runs re-plan daily with 100 scenarios, like the main run, and are compared with the main run itself.

Then re-run the pilot season, regenerate the registry, snapshot and documents, and update tests and wording.

**F2. Farms in the backend.**
- **Catalogue:** a farm catalogue (boundary, district, data source, well and canal profile).
- **Geometry:** a farm's patches on a site chip's grid.
- **Pipeline:** the v2 pipeline made farm-aware (units sized to the farm, model states, season replay, week plans for a date).
- **Results:** a registry and an export for each farm.
- **Interfaces:** API endpoints for listing farms, adding one, running the model (a job with stages), and reading a farm's dashboard for a date. A command-line tool covers the same operations.

**F3. Demonstration farms.** One farm in each of the 10 districts, placed on wheat cropland inside a data site, plus the pilot. Each runs the season replay and week plans for a few dates. The boundaries are placed, not surveyed, and the documents say so. The satellite, weather and soil data under them are real.

**F4. The dashboard for any farm and date.**
- **Top bar:** a farm list with each farm's status, plus a date picker over Rabi 2025–26.
- **Running:** "Run the model" with live progress when a farm or date has no results yet.
- **Adding a farm:** place a rectangle or draw a polygon on a data site, or upload a boundary.
- **Tabs:** they adapt to each farm (number of units, what was run), and the screenshots cover several farms.

**F5. Coverage.** `docs/farms/COVERAGE.md` explains how many farms the system can serve and how many it should serve now, and why:
- the model's validity domain;
- farm-size limits;
- the measured compute cost per farm;
- the census numbers (Agricultural Census 2024);
- the shift from diesel to solar wells and what it does to the value;
- a recommended validation cohort.

**F6. Finish.** README and report, the full gate, push, and a draft pull request.
