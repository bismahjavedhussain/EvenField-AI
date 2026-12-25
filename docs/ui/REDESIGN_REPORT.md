# EvenField command centre: redesign report

This replaces the command centre in `frontend/` with a new interface in five tabs. Each tab answers one question, and one 3D farm moves between them. The work is presentation only: the models, the scheduler and the season replay are unchanged. The interface reads the snapshot, the season files, the results registry and the assumptions file. The figures it needed that were not yet exported (differences against each comparison, yield secured, monthly water, the value range, units watered on time) were added to `scripts/export_snapshot_v2.py` under `derived.*` registry keys and tested in `tests/test_ui_derived.py`.

The earlier interface is preserved at tag `ui-before-redesign`; [RESTORE.md](RESTORE.md) explains how to bring it back.

The figures quoted below are those at the time of the redesign. The pilot farm was later re-run (docs/farms/DECISIONS.md, M02 and M16); its current results are in the README and [docs/farms/REPORT.md](../farms/REPORT.md), and the dashboard always reads them from the registry.

## Before and after

![After: Overview](../assets/ui_overview.png)

| Before | After |
|---|---|
| ![Before: the single page](before/default.png) | ![After: This week](../assets/ui_week.png) |
| ![Before: compare](before/compare.png) | ![After: Compare](../assets/ui_compare.png) |
| ![Before: Urdu](before/urdu.png) | ![After: This week in Urdu](../assets/ui_urdu.png) |

The change is fundamental rather than cosmetic:
- **Layout.** One long page, which scrolled at every size, became five tabs. Each has one hero and at most five elements, and none scrolls at 1440 × 900, 1920 × 1080 or 1366 × 768.
- **Type.** A condensed display face with small labels above every heading became one family on a seven-role scale: SF Pro on Apple devices, Inter elsewhere, and Noto Nastaliq for Urdu.
- **Density.** Six identical KPI cards with sparklines, an ⓘ on every title and a warning banner became figures set in type on one baseline. Explanations now open from dotted terms, and what the plan achieves is stated in a sentence.
- **How value is shown.** Every headline is now positive and names its comparison. The two negative headline tiles of the earlier interface (wheat protected and stress-days, against usual practice) now appear only in the full results table, with their signs.

The QA rounds, with every finding and fix, are in [QA_LOG.md](QA_LOG.md).

## The design in brief

The full plan is in [DESIGN_PLAN.md](DESIGN_PLAN.md) and the rules are in [DESIGN.md](../../DESIGN.md).
- **Colour.**
  - Light is the default; dark follows the system setting.
  - The page is a warm grey (`#f5f4f1`).
  - Colour means one of two things: canal blue for EvenField and its water, and a crop-green-to-wheat-gold ramp for soil drying out. Every comparison is in a neutral grey.
- **Type.** Seven roles, from a 56 px numeral to a 12 px caption. Numbers use tabular figures and prose uses proportional figures. A compact step applies on screens under 820 px tall.
- **Charts.** d3 on SVG. Each chart has two or three gridlines, direct labels and at most two emphasised series. Lines get a crosshair tooltip, and the data table and PNG export sit in one overflow menu per chart.
- **The farm.** One extruded block per 40 m patch over the farm's own Sentinel-2 scene:
  - **Camera:** it looks across the farm's long axis at a three-quarter angle, fitted to the stage by projecting the farm through the tilted camera.
  - **Scene:** the image is desaturated outside the farm and feathered so that no image edge is ever visible.
  - **One instance:** a single deck.gl instance moves between tabs as a shared element and splits into two synchronised views on Compare.
- **Motion.** All of it responds to an action, apart from the farm's single arrival:
  - the farm rises from the centre in under a second;
  - days ease over 350 ms;
  - irrigation runs as a water-blue wave from the side water enters;
  - the camera eases over 900 ms;
  - tabs crossfade.

  Nothing loops, and reduced motion makes every change instant.
- **Urdu.**
  - The layout mirrors, including the compare split; chart time axes stay left to right.
  - Nastaliq is limited to the Arabic script, so Latin text and digits keep the interface's face.
  - Numbers with units stay one left-to-right piece.

## The five tabs

| Tab | Question | Hero | Around it |
|---|---|---|---|
| Overview | What did EvenField do for this farm? | "Over Rabi 2025–26, EvenField used 20 % less water than flooding on demand and still secured 99.9 % of the expected wheat", beside the farm | Water saved 13,652 m³, diesel saved Rs 88,360, CO₂ avoided 754 kg, yield secured 99.9 %; water through the season with the saving shaded; value per acre Rs 1,926, ahead in all 12 assumption runs (Rs 595 to Rs 5,626); the next irrigation |
| This week | What should the farmer do, and when? | The farm with the 7-day scrubber and Play | "Tonight": U1 starts 06:00, 3 hours per killa; three of four units watered before they stress, with U4 starting Friday 09:00 after U1 and U2; diesel, grid or solar and the canal turn, with pump hours, fuel and cost. Also the plan by unit with night shading and a "now" line, each unit's chance of stress, and the WhatsApp message in a sheet |
| Season | How did the whole season go? | Soil water against the stress line, with both plans' waterings | The farm playing the season; water per month with each month's saving; diesel cost and CO₂ |
| Compare | Why is this the better plan? | Water used against wheat at risk for every plan, with EvenField highlighted, the better corner marked and an arrow from the v1 rule | Against flooding on demand: 20 % less water, Rs 88,360 less diesel. Against this farm's actual season: 99.9 % yield secured, 4.17 maunds more wheat per acre. The three scenarios; flooding on demand and EvenField side by side on the farm, with a draggable divider |
| Accuracy | Can these numbers be trusted? | Interval coverage against the 90 % target in the two districts the model never saw | Forecast skill by model variant, with the deployed model highlighted; value per acre across each assumption, each row naming the assumption's value and range; data freshness; every result in a sheet |

## Decisions

All decisions are in [DECISIONS.md](DECISIONS.md):
- **Preservation and process:** R01–R03.
- **Dependencies, screenshots and the MapLibre worker:** R04–R07.
- **Derived figures:** R08.
- **The headline set:** R09.
- **The comparisons' names:** R10 ("flooding on demand", "this farm's actual season", "the v1 rule").
- **Design decisions:** U01–U09. These cover Inter over Geist, the palette, the assumptions folded into the value chart, the farm's composition, the mirrored split, tabular figures on numbers only, Nastaliq for the Arabic script only, This week's columns, and the compact step for short screens.

## What the results review found

[RESULTS_REVIEW.md](RESULTS_REVIEW.md) compares EvenField with usual practice, with this farm's actual season and with the v1 rule before any design work.

**The wins the interface states**, each against its named comparison:
- **Against flooding on demand:**
  - 13,652 m³ (20 %) less water;
  - Rs 88,360 (281 L) less diesel;
  - 754 kg less CO₂;
  - Rs 1,926 per acre of value, ahead in all twelve assumption runs.
- **Against this farm's actual season:** 99.9 % of the expected wheat secured (the actual season secured 89.1 %), or 4.17 maunds more per acre.
- **Against the v1 rule:** less water and less wheat at risk.
- **In all three scenarios:** a positive value and water saved.

**Where EvenField does not yet win**, and the backend change recommended for each:

| Result | Backend change |
|---|---|
| Wheat at risk against usual practice: 0.0345 against 0.0146 maunds/acre, about Rs 70 per acre and inside the seed noise | Weight yield loss by crop stage (FAO-33 stage Ky); add a safety margin on the stress line at heading; settle the sign with more paired seeds |
| Stress-days against usual practice (2.54 against 0.92) and the v1 rule (1.97) | Add a per-unit chance constraint or a stress-day penalty to the MILP |
| Water, diesel and CO₂ against this farm's actual season (13,357 m³ more), where the farm under-watered and lost 4.20 maunds/acre | Better irrigation-event detection (radar with optical wetting), so the actual season's water is measured rather than bounded |
| This week: the same 135 pump hours and 283.5 L as usual practice, and U4 only 44 % likely to be watered before it stresses | Route the canal turn to the least-served unit; allow a partial first watering; start the first round earlier; give the MILP more time or a warm start (it stopped at its time limit) |
| Root-zone depletion skill against persistence: small at one to five days, slightly negative at six and seven | Predict the residual over the FAO-56 forecast with a lead-weighted loss, and fall back to FAO-56 where held-out skill is not positive |
| The deterministic plan is Rs 250 per acre ahead on value (with more wheat at risk); the oracle Rs 453 (a bound) | More or better-spread scenarios (importance sampling of dry spells), then compare over paired seeds |

The review also lists inconsistencies to resolve in the backend:
- two definitions of "stressed" (unit averages against patch shares);
- the depletion-skill reference, labelled FAO-56 where it is persistence;
- the canal-turn runs, which act as a scenario rather than a sensitivity;
- two thresholds for "served";
- a sensitivity base that differs from the main run.

## Not done, or not verified here

- **Frame rate.** The 60 fps target is not measured. The screenshots run on software WebGL (SwiftShader), which cannot show the hardware frame rate. The farm animates from one animation-frame loop and updates only the changed attributes, but a check on a real GPU is still to do.
- **The WhatsApp map card.** The backend's card renderer draws missing-glyph boxes where the card's text uses "→", because its font has no such glyph. The fix belongs in `src/evenfield/api/cards.py` (a font with the glyph, or another character), followed by a re-export. This run changed no backend output.
- **Urdu chart labels.** They are set at the 12 px caption size. Nastaliq is small at that size, so a 13 px floor for Urdu inside charts is worth trying.

## How to check it

In `frontend/`:
1. `npm run lint`: design rules and token parity.
2. `npm run typecheck`.
3. `npm run build`.
4. `npm run shots`: 64 captures, at three sizes, in English and Urdu, light and dark, plus four interaction states. Each capture's 3D canvas is checked for blankness, and the console must be clean.

From the repository root, `python scripts/run_gate.py --full` runs the Python tests (including the snapshot consistency test, which checks every displayed number against the registry), ruff, every verify script, the typecheck and the build.
