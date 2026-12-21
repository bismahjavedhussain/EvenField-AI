# Results review for the interface redesign

The interface shows only results that favour EvenField on its headline surfaces, so every headline was checked against the results first. This review records which results are wins, which are not, and what looks inconsistent. Its purpose is to tell the backend plainly where EvenField does not yet win, so that those parts can be improved.

**Sources.** The latest entries in `results/registry.jsonl`, the exported `frontend/public/demo/snapshot.json`, `configs/assumptions.yaml` and the code paths cited below. The season figures come from the Rabi 2025-26 replay on the diesel well (129 decision days, re-planned daily, 100 scenarios). This week's figures come from the pilot week issued on Tue 10 Mar 2026, 06:00.

**The three comparisons.**
- **Usual practice (B2):** every unit is flooded with 75 mm whenever any part of the farm reaches its stress line, on the same well and weather. In the interface: "flooding whenever any part needs water".
- **This farm's actual season (F):** the farmer's own irrigation as detected by radar, each detected event a 75 mm gross flood (`src/evenfield/decision/replay.py`, lines 42 and 160–164). In the interface: "this farm's actual season". Radar can miss events, so F's water is a lower bound and EvenField's value against it an upper bound.
- **The v1 rule (B3):** the v1 prescription engine run through the same replay. In the interface: "the v1 rule".

## The comparison table

Margins are signed so that a positive margin means EvenField does better.

| Metric | EvenField | Usual practice (B2) | Margin | Win | Actual season (F) | Margin | Win | v1 rule (B3) | Margin | Win |
|---|---|---|---|---|---|---|---|---|---|---|
| Water applied (m³) | 55,117 | 68,769 | +13,652 | yes | 41,760 | −13,357 | no | 57,053 | +1,936 | yes |
| Diesel (L) | 1,136.1 | 1,417.5 | +281.4 | yes | 860.8 | −275.3 | no | 1,176.0 | +39.9 | yes |
| Energy cost (Rs) | 356,735 | 445,095 | +88,360 | yes | 270,288 | −86,447 | no | 369,264 | +12,529 | yes |
| CO₂ (kg) | 3,045 | 3,799 | +754 | yes | 2,307 | −738 | no | 3,152 | +107 | yes |
| Wheat at risk (maunds/acre) | 0.0345 | 0.0146 | −0.0199 | no | 4.2035 | +4.1690 | yes | 0.0696 | +0.0351 | yes |
| Yield secured (share of the expected 38.4 maunds/acre) | 99.91 % | 99.96 % | −0.05 pts | no | 89.05 % | +10.86 pts | yes | 99.82 % | +0.09 pts | yes |
| Value per acre over the comparison (Rs) | | | +1,926 | yes | | +12,639 | yes | | +406 | yes |
| Stress-days (patch share above the stress line, summed over days) | 2.54 | 0.92 | −1.62 | no | 33.97 | +31.44 | yes | 1.97 | −0.56 | no |
| Days with no unit average above the stress line | 100.0 % | 99.2 % | +0.8 pts | yes | 59.7 % | +40.3 pts | yes | 96.1 % | +3.9 pts | yes |
| Water drained below the roots (mm) | 9.8 | 54.3 | +44.5 | yes | 32.7 | +22.9 | yes | 14.2 | +4.4 | yes |

Further results used by the interface:
- **Value per acre across every assumption tested:** twelve runs, each assumption at the low and the high end of its range. EvenField stays ahead of usual practice in all twelve, from Rs 595 (application efficiency 0.45) to Rs 5,626 (a 12-hour weekly canal turn). These runs re-plan every second day with 50 scenarios; their own base is Rs 1,692. Across sampling seeds, the main run's value is Rs 1,926 to Rs 2,046.
- **Scenarios:** EvenField's value over usual practice is Rs 4,544 per acre without December–January Sentinel-2 (S04), Rs 775 with eight hours of grid power a day (S08), and Rs 2,499 with diesel 25 % dearer (S10). Water saved is 30,564, 8,252 and 14,161 m³ respectively.
- **Water per month** (derived): EvenField saves 9,679 m³ in December, 13,448 m³ in January and 3,362 m³ in March. It applies 12,837 m³ more in February, when it waters at heading while usual practice had flooded in January.

## Part 1. The confirmed wins, and how the interface states them

Each headline names its comparison. Keys are under `derived.*` in the registry and in `snapshot.derived`.

| # | Win | Figure | Interface wording | Key |
|---|---|---|---|---|
| H01 | Water saved | 13,652 m³, 20 % | "13,652 m³ less water than flooding whenever any part needs water" | `derived.vs.B2.water_saved_m3`, `…water_saved_pct` |
| H02 | Diesel saved | 281 L, Rs 88,360 | "Rs 88,360 less diesel than flooding whenever any part needs water" | `derived.vs.B2.diesel_saved_l`, `…energy_saved_pkr` |
| H03 | CO₂ avoided | 754 kg | "754 kg less CO₂ than flooding whenever any part needs water" | `derived.vs.B2.co2_avoided_kg` |
| H04 | Yield secured | 99.9 % of the expected wheat | stated as a level, with the comparison that EvenField wins: "this farm's actual season secured 89.1 %" | `derived.yield_secured.B5`, `derived.yield_secured.F` |
| H05 | Wheat protected | 4.17 maunds/acre | "4.17 maunds per acre more wheat than this farm's actual season" (Compare tab) | `derived.vs.F.wheat_protected_maunds_per_acre` |
| H06 | Value per acre | Rs 1,926 | "Rs 1,926 per acre ahead of flooding whenever any part needs water; ahead in all 12 assumption runs, Rs 595 to Rs 5,626" | `derived.vs.B2.value_pkr_per_acre`, `derived.value_per_acre.range.*` |
| H07 | Better than the v1 rule on both axes | 1,936 m³ less water, 0.035 maunds/acre less wheat at risk | the frontier arrow from the v1 rule to EvenField | `derived.vs.B3.*` |
| H08 | Scenarios | value and water saved positive in S04, S08 and S10 | small panels on Compare | `scenario.*.b5_vs_b2.*` |
| H09 | This week's plan | 3 of 4 units watered before they stress; U4 starts Fri 13 Mar, 09:00, after U1 and U2 | "Three of four units watered before they stress. U4 starts Friday 09:00, after U1 and U2." | `derived.week.units_on_time.*`, plan actions |

**Yield secured.** It is a level (the share of the expected yield not lost to water stress), so it holds as a statement on its own. Its comparison is the one EvenField wins: this farm's actual season secured 89.1 %. The interface never says that EvenField secured more wheat than usual practice, because it did not (Part 2).

**This week.** "Watered before it stresses" means a unit's chance of being irrigated before it crosses the stress line is at least 50 % (`derived.week.units_on_time`). EvenField waters U4 33 hours earlier than usual practice. That raises U4's chance from 34 % to 44 %, and the chance that every unit is served from 34 % to 44 %, on the same diesel.

## Part 2. Where EvenField does not win

**1. Wheat at risk and yield secured, against usual practice.** EvenField loses 0.0345 maunds per acre to water stress, against 0.0146 for usual practice: 0.0199 more, about Rs 70 per acre or 0.05 % of the expected yield.
- *Uncertainty:* the gap lies inside the sampling noise. Across four paired seeds it ranges from 0.030 worse to 0.006 better.
- *Likely cause:* EvenField keeps the soil nearer the stress line to save 20 % of the water. Its extra loss falls in February, around heading, and in the first days of April.
- *Backend change:* weight the loss by crop stage, using the FAO-33 stage Ky rather than the seasonal Ky, so that stress at heading costs more in the objective. Add a small safety margin on the stress line during heading. Settle the sign with more paired seeds.

**2. Stress-days, against usual practice (2.54 against 0.92) and the v1 rule (2.54 against 1.97).**
- *Likely cause:* the objective prices yield loss, not stress-days, so brief crossings of the stress line by a few patches are accepted when they save a flood.
- *Backend change:* add a per-unit chance constraint (for example, at most a 10 % chance of a unit crossing its stress line on any day) or a stress-day penalty to the MILP. Then report stage-weighted stress alongside the unweighted count.

**3. Water, diesel and CO₂, against this farm's actual season.** EvenField applies 13,357 m³ (32 %) more water, Rs 86,447 more diesel and 738 kg more CO₂.
- *Likely cause:* the farm's own season under-watered the wheat. Radar detected 17 irrigations, and the replay puts the loss at 4.20 maunds per acre. EvenField spends the extra water to secure 10.9 points more of the yield. Radar may also miss events, which would understate the farm's own water.
- *Backend change:* nothing in the optimiser. Tighten the baseline by improving event detection (radar together with optical wetting signals), so the actual season's water is measured rather than bounded.

**4. This week's plan: the same pump hours, diesel and water as usual practice, and not every unit served before stress.** Both plans run the well for 135 hours, burn 283.5 L and apply 13,754 m³. EvenField's chance of serving every unit before its stress day is 44 % (usual practice 34 %), and U4's own chance is 44 %.
- *A lighter first round does not help.* Its expected loss is worse (0.456 against 0.434 maunds/acre) and so is its cost (Rs 89,678 against Rs 89,019); the simulator rejected it.
- *The canal turn does not help either.* It saves six pump hours (129 h, Rs 85,063), but its three hours go to U2, which is already under the pump at that time, so U4's chance stays at 44 %.
- *Likely cause:* capacity, not the plan. One well of one cusec needs 135 hours to give 44 acres a 75 mm watering, and this week starts with every unit near its stress line. In the season replay, which re-plans daily, no unit average crossed the stress line on any day.
- *Backend changes:*
  1. Route the canal turn to the unit with the lowest chance of being served (U4).
  2. Allow a partial first watering of the last unit (40–50 mm) with a top-up later.
  3. Start the next week's first round before the stress line approaches, using the season replay's look-ahead.
  4. Give the MILP more time or a warm start: it stopped at its time limit ("time or iteration limit, best solution found"), and the best plan it evaluated was the deterministic one (B4).

**5. Root-zone depletion forecast skill against persistence.** By lead day the skill is +0.023, +0.063, +0.057, +0.046, +0.018, −0.007 and −0.018. That is a small edge for one to five days and slightly worse than persistence at six and seven. Over all leads it is +0.016 against persistence and +0.037 against the FAO-56 forecast. (Surface soil moisture, by contrast, scores +0.37 to +0.42 at every lead.)
- *Likely cause:* depletion changes slowly between irrigations, so persistence and the FAO-56 water balance are strong baselines, and the network adds little beyond the physics at longer leads.
- *Backend change:* predict the residual over the FAO-56 forecast (physics as the backbone) with a lead-weighted loss, and fall back to the FAO-56 forecast at leads where held-out skill is not positive.

**6. Against the deterministic plan (B4) and the oracle on value.** B4 is Rs 250 per acre ahead of EvenField on value, using 2,751 m³ less water but with more wheat at risk (0.078 against 0.035). The oracle, which knows the weather and the true soil state in advance, is Rs 453 ahead; it is a bound, not a plan.
- *Likely cause:* the stochastic plan's hedging costs more water than its risk reduction is worth at the current wheat price, and the scenario set is small (100) for a 129-day season.
- *Backend change:* more or better-spread scenarios (for example, importance sampling of dry spells). Then evaluate B4 against EvenField over paired seeds.

## Part 3. What looks inconsistent

**1. Two definitions of "stressed".**
- "Days with no unit stressed" tests each unit's average depletion against its stress line (`replay.py`, lines 355 and 387).
- Stress-days sum, day by day, the area share of individual 40 m patches above their own stress line (`replay.py`, lines 354 and 398).

So EvenField scores 100 % on the first while carrying 2.54 stress-days on the second, because a few patches cross while no unit average does. *Recommendation:* derive both from one daily per-unit flag, for example "a unit is stressed on a day when at least 10 % of its area is above the stress line". Until then, the interface keeps "days with no unit stressed" off its headlines. Its full results table labels it "days with no unit average above the stress line".

**2. The depletion skill's reference.** The previous interface said that depletion skill by lead is measured against the FAO-56 forecast. It is measured against persistence (`train_and_ablate.py`, line 345, feeding `v1.by_lead.dr.skill` through `v1_backfill.py`, line 86). Only the whole-ensemble figure `v1.ensemble.dr.skill_vs_fao56` uses the FAO-56 reference. The redesign labels both correctly.

**3. The canal-turn runs are a scenario, not a sensitivity.** The main replay and the sensitivity base run have no canal turn (`canal_hours` is 0 for every policy; `run_season.py`, line 146). The two canal-turn runs switch the canal on, at 1.5 and 12 hours a week. They measure adding canal water rather than varying an assumption around its default, and they supply the top of the value range (Rs 5,626). Without them the range is Rs 595 to Rs 3,571, still positive throughout. The interface shows the full range and says in its note where the top end comes from.

**4. Negative KPIs presented as headlines.** The v2 snapshot's "wheat protected" (−0.02 maunds/acre) and "stress-days avoided" (−1.6) KPIs are usual practice minus EvenField and are negative. The previous interface showed them as headline cards. The redesign keeps them out of headlines; they appear with their signs in the full results table.

**5. Two thresholds for "served before stress".** The previous interface treated a unit as served when its chance was at least 80 %. The redesign uses "more likely than not" (at least 50 %), records it with the derived figure, and states the chance itself on hover.

**6. The sensitivity base differs from the main run.** The assumption runs re-plan every second day with 50 scenarios and have a base of Rs 1,692. The main run re-plans daily with 100 scenarios and gives Rs 1,926. The range shown is from the cheaper runs, and the interface's note says so.
