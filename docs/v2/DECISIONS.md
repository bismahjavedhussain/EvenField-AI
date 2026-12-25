# v2 decisions log

Each entry records a choice made during the v2 build, the reason for it, and where it applies. Entries are numbered in the order they were made. Later entries may refine earlier ones but never silently replace them.

## WP0

**D01. No archive branch.** On 19 Dec 2026 `git status` showed no uncommitted or untracked changes outside the ignore and exclude lists. `main` already equalled `origin/main` at `f606397`. So `v1-final` tags `main` directly, as the brief's rule for this case says.

**D02. Full data backup.** D: had 89.1 GB free against 12.84 GB for `data/` and `outputs/`, more than twice their size. So the whole of both was copied, not only the checkpoints and field analyses. Byte totals and file counts were checked against the source.

**D03. Local-only files.** At the owner's request, the verbatim build brief (`docs/v2/BUILD_PROMPT.md`), the session resume notes and the local reviewer definitions stay out of git, like `PRODUCT_CONTEXT.md`. They are listed in `.git/info/exclude` and copied into the backup folder. Everything needed to follow the build is committed: `PROGRESS.md`, `DECISIONS.md` and the other v2 documents.

**D04. Diesel engine size.** v2 follows the brief's pump default of 1 cusec, diesel and 16 hp. Fuel use is therefore 2.1 L/h, the World Bank survey value at 16 hp. v1 used 2.0 L/h when the engine size was unknown, and v1's registered numbers keep that value. Every v2 policy, including B3 (the v1 rule run inside v2), uses the v2 assumptions, so the policies are compared on equal terms.

## Plan-level interpretations (set before WP1)

**D05. Season replay design: an observation-anchored counterfactual.** The brief asks that each decision day start from the state estimated from the real observations. But those observations reflect what the farmer actually did. If every policy restarted from them each day, a policy that irrigated yesterday would look un-irrigated again today. B2 would then flood the whole farm every day and the season totals would be meaningless. So:
- On the first replay day, every policy starts from the satellite-estimated state.
- From then on, each policy has its own truth trajectory: the FAO-56 dual-Kc simulator under the actual weather, the real satellite canopy (Kcb, which is assumed independent of the policy), the SoilGrids TAW, and that policy's own irrigation.
- On every decision day, the planner sees that truth plus the error the real model made that day against the reanalysis, with the real model's calibrated spread for that day. So each decision does start from what the observations support, while each policy's own history is kept.
- Plans use only forecasts issued by that day, and the weather-error library is causal.
- A replay driven by the farmer's radar-detected irrigation must reproduce the reanalysis `dr_det`, which checks the truth simulator.

**D06. Holdout-in-time model for the replay.** The deployed ensemble was trained on data up to April 2026, including Rabi 2025-26 at nearby training sites in the same district. The replay therefore estimates states with the holdout-in-time model (`spatiotemporal_seed0`, trained before October 2025), so no information from the replayed season leaks into the planner. The pilot week keeps the deployed four-model ensemble, consistent with v1.

**D07. Lead-0 quantiles.** v1 calibrates leads 1 to 7 only. The calibrated lead-0 distribution is taken as the conformalised no-irrigation lead-1 quantiles, shifted so that their median equals the model's state estimate `dr0`. One day of crop water use adds little uncertainty compared with the uncertainty in the initial state.

**D08. A RAW for stress events that does not depend on the plan.** The v1 balance adjusts p by ETc, which includes soil evaporation Ke. A wetter surface after irrigation therefore lowers RAW, and that can break the identity "adding irrigation never raises a stress probability". Stress events in `uq/events.py` use each patch's RAW from the no-plan rollout (p0 × TAW, as v1 displays it). The property tests check the identity.

**D09. Two scheduler additions beyond the brief's formulation:**
- **A minimum gross depth per basin irrigation**, recorded as an assumption with a range. Without it the optimiser may schedule floods of a few millimetres, which a basin cannot apply evenly.
- **Calendar days.** Plan days are calendar days in local time: d = 0 is issue day (18 h left), d = 1 to 6 are full days, and d = 7 holds the last 6 h. Together they make the brief's 168 hours.

The minimum depth was not among the six sensitivity runs (correction after the WP11 review); it is listed as a limitation.

**D10. Initial-depletion copula.** A shared factor per irrigation unit (the brief) plus an optional farm-wide factor, both estimated from normal-score PIT correlations in the calibration districts. If the estimate is not usable, the farm factor is 0 and the unit correlation 0.8, with 0.5 and 0.95 in the sensitivity runs.

**D11. Gate cadence.**
- At every commit: the fast gate (pytest, `ruff check`, `ruff format --check`), plus `npm run typecheck` and `npm run build` when the frontend changed.
- At every work-package boundary and before every push: the full gate, adding `verify_phase1.py` to `verify_phase4.py` (phase 3 with `--reuse`) and, from WP11, `verify_v2.py`.
- The WP0 timings may tighten this.

**D12. Interface strings.** v1 keeps its strings inline. v2 adds `frontend/lib/i18n.ts` for every new string, and v1 strings move into it as their components are rewritten.

**D13. Number of irrigation units.** The default is k = 4 (about 11 acres each). It is replaced by the k chosen by decision value if that stretch item runs. The v1 zones A, B and C are kept as a mapping for comparison.

## WP2 and WP3

**D14. Registry behaviour.** The registry is append-only JSON Lines. When a key is recorded again, the latest entry wins. An entry whose value, interval, unit and description equal the key's latest one is not appended again, so re-running the v1 checks does not bloat the history. `verify_phase3.py` (spatial protocol) and `verify_phase4.py` append the v1 headline numbers at the end of a passing run; both still pass. The first backfill wrote 156 `v1.*` entries.

**D15. Rain samples: binned by forecast size, then Schaake-shuffled.** The brief asks for whole seven-day error trajectories binned by forecast size. Applied to rain, purely additive errors fail on timing. For the pilot forecast of 10 Mar 2026 (8.3 mm forecast for 12 Mar), additive errors from the analogs, even the nearest ones, gave P(rain ≥ 1 mm on 12 Mar) = 1.00. In the training districts, forecasts of at least 5 mm verified with at least 1 mm on the same day only 70-81 % of the time. (In fact 24.6 mm fell on 12 Mar.) So:
- **ET0** keeps the brief's whole-trajectory additive errors.
- **Rain** draws, lead by lead, what actually fell after past forecasts in the same forecast-size bin. These draws are reordered to follow the rank order of the same whole trajectories (the Schaake shuffle, Clark et al. 2004). Day-to-day dependence and the pairing of rain with ET0 come from real trajectories.
- **Results.** For the pilot, P(rain ≥ 1 mm on 12 Mar) is now 0.76. Held out in Hafizabad and Sanghar, the predicted against observed frequency of rain ≥ 1 mm is 0.04 against 0.03 (dry forecasts), 0.35 against 0.44 (0.2-5 mm) and 0.69 against 0.80 (≥ 5 mm). The ET0 spread matches its errors at every lead.
- **Causality.** Only trajectories verified before the issue day are used.

**D16. Crop-value inputs, all cited** (see `configs/assumptions.yaml`):
- **Yield.** The Faisalabad 2024-25 district average, 38.4 maunds/acre (Punjab Crop Reporting Service). It is the expected yield Ym. It is an average under farmers' practice, so it understates Ym, and the value of avoided stress is understated with it.
- **Price.** Rs 3,500 per maund, the 2025-26 procurement price (Wheat Policy 2025-26, October 2025). That is the season being replayed.
- **Ky.** The FAO-33 seasonal value for spring wheat, 1.15 (FAO Paper 66, Table 1). FAO-33 also gives stage factors, lowest in the vegetative period and highest at flowering and yield formation. The seasonal value weights every millimetre of deficit alike, so it overstates the cost of winter stress and understates it at heading and grain fill. The stage form is left for a later refinement and noted in the limitations.

**D17. The B1 calendar.** The Punjab Agriculture Department's advice is irrigation at 20-25, 80-90 and 125-130 days after sowing (after cotton, maize or sugarcane), each 75 mm. B1 first used the midpoints (22, 85 and 127 days); after the agronomy review it is re-timed by crop stage for the late-November sowing (D35).

**D18. Canal turn and the minimum basin depth.**
- **Canal turn.** It follows the brief's illustrative weekly three-hour turn (Wednesday 22:00-01:00) at 2 cusecs. Warabandi turn time is proportional to the holding, so real turns can be longer; the range extends to 12 h. The 1-4 cusec outlet range could not be read from the primary IIMI text and is labelled as such.
- **Minimum depth.** Each basin irrigation applies at least 40 mm gross (FAO Training Manual 5: basins usually get 40-70 mm).

**D19. Supply windows.**
- The grid variant has one 8-hour window, 22:00-06:00.
- The solar variant scales rated discharge by min(1, irradiance / 700 W/m²) above 100 W/m², from the hourly archive shortwave radiation.
- These windows are assumptions, and the S08 scenario and the sensitivity runs vary them.

**D20. The irrigation identity holds for water the root zone keeps.** The property tests found two counterexamples to the literal "adding irrigation never raises a stress probability".
- **First case.** Water applied to a root zone near field capacity drains but re-wets the soil surface. FAO-56's dual-Kc balance draws the extra soil evaporation that follows from the root zone.
- **Second case.** Water that fitted when applied drains after later rain, with the same evaporation effect.
- **Size.** In both cases depletion can end slightly higher than without the water. The bound is the exposed fraction times TEW, a few millimetres; the cases found added 0.09 mm and about 6 mm. They occur only near field capacity, far from the stress line.
- **What holds.** For water the root zone keeps (no extra deep percolation over the horizon), depletion and every stress probability are monotone, and the tests check exactly that domain. A separate test documents the drainage case and its bound.
- **Third case, found later (2026-12-23).** Even water the root zone keeps can raise later depletion a little. The added water lowers both the surface layer's depletion (so it evaporates more) and the root zone's (so the crop transpires more), and the balance draws both from the root zone.
  - *How rare:* over 392,378 random comparisons (60,000 rollouts from the property test's generator), later depletion rose in 14, by at most 44 % of the water added (1.6 mm at worst).
  - *The test now:* it checks that a storable watering never raises later depletion by more than half its depth, and that stress can flip only within that margin. The earlier, stricter version failed by chance about once in seven runs of 400 cases.
  - *The scheduler:* a rise this rare and small leaves the plans unchanged.
- **The scheduler.** It keeps planned storage within each day's deficit (r <= D).

**D21. RAW convention in v2.** v2 reports the FAO-56 stress line with p adjusted for the day's crop ET (Table 22 footnote), taken from each sample's no-plan rollout. That is the threshold at which the simulator's Ks falls below 1. v1 displayed p0 x TAW without the adjustment. On 10 Mar 2026 the adjusted line averages about 93 mm, against v1's 89 mm.

**D22. Copula correlations estimated, not assumed.** The normal-score PIT correlation of the primary model's lead-1 quantiles in the calibration districts (out of sample) falls from 0.67 at 40 m to 0.35 at 800 m. So rho_unit = 0.54 (pairs up to 160 m, inside one unit) and rho_farm = 0.38 (pairs 280-560 m). The brief's 0.8 fallback is not needed, and the sensitivity runs still use 0.5 and 0.95.
- **Held-out comparison.** With these correlations, the ECC coupling beat both references on Hafizabad and Sanghar on both scores (10,656 chip-anchors; registry `uq.heldout.*`):
  - energy score: ECC minus independent -3.3 [-5.2, -1.4]; ECC minus comonotone -13.8 [-16.5, -11.3];
  - variogram score: ECC minus independent -13,843 [-17,900, -10,290]; ECC minus comonotone -9,225 [-12,890, -5,326].
- **Speed.** The variogram score over all component pairs runs on the GPU (3 ms per outcome), so the pre-committed "all pairs" definition was kept.

**D23. Irrigation units: property-driven, then balanced and compact.**
- **Features.** Connectivity-constrained Ward clustering uses TAW in physical units (a 10 mm difference counts as one; TAW varies only 158-162 mm across the killas), the two correlated salinity indices weighted as one feature, the radar wetting uniformity and the v1 zone shares.
- **Balancing.** Raw Ward units were too unequal to schedule (3 to 24 acres at k = 4). A local search then moves boundary killas until every unit is within 25 % of the mean area. It prefers killas more attached to the receiving unit, and a smoothing pass removes protrusions.
- **Result.** At k = 4: 11.9, 12.9, 10.8 and 8.7 acres, all contiguous and compact, numbered head to tail from the inlet.

**D24. B1 sowing date from the satellite record.** The calendar policy needs a sowing date. Sentinel-2 shows the block bare on 30 Nov and 5 Dec 2025, green-up on 7 Dec and the NDVI peak on 16 Feb 2026, so sowing is put at 28 Nov 2025, replacing the mid-window default of 10 Nov.

## WP5

**D25. The minimum basin depth applies per killa, in the action layer.** A unit's water reaches it killa by killa. Taken as a unit-day constraint, the 40 mm minimum would wrongly forbid finishing a unit's last killas the next morning. So the MILP keeps the brief's linear unit-level form. The action layer then pours each unit's water head to tail at one depth per killa per round: the unit's planned volume over its area, clipped to [40, 75] mm. A light plan therefore floods the head killas at the minimum depth instead of spreading a few millimetres everywhere. The full simulator scores exactly these killa-level applications.

**D26. Terminal value of stored water.** A 7-day objective ignores the water left in the root zone at the end of the week. Without a terminal value, the first pilot-week solve under-irrigated: 63 pump hours against 132 for a full flood, because the stored water's use the following week counted for nothing. The MILP therefore charges the depletion left on the last day at the cost of pumping that water later: the pumping cost of 4.05 m3 net per mm-acre divided by the application efficiency, plus any groundwater price. On diesel that is about Rs 44 per mm-acre. Stored water is credited at 80 % of that cost (`TERMINAL_FRACTION`), so water pumped only to bank it costs more than it is worth; at the full cost, ties between pumping now and pumping next week tipped towards refilling in the replay smoke test. The charge tapers to zero over the three weeks before maturity (10 Apr 2026). With it, deferring a refill pays only when rain is likely to replace it. The season replay carries consequences forward on its own.

**D27. How the rule-based policies run.**
- **B2 (usual practice)** triggers when some patch has P(Dr > RAW) >= 0.5 by the next day. It then floods every unit with 75 mm, head to tail, on the same pump; canal water goes to the unit being flooded. In the replay a flood that has started is finished over the following days before B2 re-checks.
- **B1** floods all units on the calendar days.
- **B3** is v1's `prescribe_field` on unit forecasts, re-planned daily.

**D28. Water applied on the pilot's issue day.** The pilot week follows the brief's 06:00 issue time, so plan day 0 is the rest of 10 Mar. The model's state is the end of that day. Issue-day water lowers that state in the physics rollouts, and any part beyond the deficit drains. For the network re-forecasts, which take a plan only for leads 1-7, it is added to lead 1. The season replay issues at 00:00 after each cutoff, so its plan days coincide with lead days.

**D29. EVPI and VSS.**
- **EVPI** is the stochastic problem's value minus the mean of wait-and-see solutions (one MILP per scenario, knowing that scenario), on B5's surrogate objective (expected loss, energy, switching and terminal value).
- **VSS** is B4's plan evaluated over the same scenarios minus the stochastic problem's value.
- **The stochastic value is the best surrogate cost among every plan evaluated on those scenarios** (the MILP's plan, the queue candidates and B4's plan). The stochastic MILP can stop at its 60 s limit with a worse incumbent: in the first pilot run its plan was Rs 31,973 worse on its own objective than B4's, which made the reported VSS negative and inflated EVPI (WP11 review). With the best evaluated plan, the reported EVPI is an upper bound and VSS a lower bound.
- Both are also reported through the full simulator, as the wheat-loss difference between B4 and B5.

**D30. EvenField's plan: the MILP proposes, the simulator chooses.** The section-8 MILP works on a linear surrogate: unit-average depletion, three stress groups per unit with fixed offsets from the unit mean, and the terminal value. Checked against the full simulator, the surrogate's choice was not always the best plan. In the first pilot runs the solve hit its time limit and starved unit U4, and the surrogate's loss differed from the simulator's by up to 0.4 maunds per acre before the stress groups were added. So B5 is a small decision procedure, not a single solve:
- **Candidates.** The MILP's plan, the MILP without the terminal value (pilot only), and three queue plans on the same pump and canal: a full refill of every unit at 75 mm in order of urgency, a refill of only the units that need water, and "lighter first" (40 mm to every unit, then top-ups to 75 mm). Urgency is, per unit, the mean over its patches of the share of samples whose week-mean depletion without irrigation exceeds the week-mean stress line; a unit needs water when that share is at least 0.25.
- **Choice.** Each candidate is scored by the full simulator over the optimiser samples. The score is the expected wheat loss at Rs 3,500 per maund, plus energy, groundwater price, switching and the terminal value. The cheapest plan is executed.
- **Pilot week, diesel.** Expected costs were Rs 252,021 for the full refill (tied with the needed-units plan, which chose every unit), Rs 256,368 for lighter first, Rs 259,529 for the MILP without the terminal value and Rs 273,797 for the MILP. So B5 issued the full refill in urgency order. Against usual practice it uses the same water and energy and lowers the expected loss from 0.424 to 0.416 maunds per acre. Realised under the actual weather (24.6 mm on 12 Mar), both lose 0.195. In the grid variant, with only 8 pump hours a day, the MILP's plan won: 815 m3 less water and Rs 2,202 less energy for 0.002 maunds per acre more expected loss.
- **Reporting.** The candidate costs and the chosen plan are recorded per variant (`pilot.*`) and per replay day (`season.b5_chosen.*`), so the interface can say which plan was chosen and why.

## WP6

**D31. Replay cadence and costs.** One replay day of B5 (state, 100-scenario joint samples, candidate MILP and four queue plans, simulator scoring) takes about 10 s, so the main replay and the scenarios re-plan daily from 1 Dec 2025 to 8 Apr 2026 (129 decision days, the brief's preferred cadence). The rule policies and the oracle share one process; B5 and each scenario run in separate processes. The twelve sensitivity runs re-plan every second day with 50 scenarios and are compared against a base run at the same settings (`sens_base`), never against the daily main replay.

**D32. Scenario S04 (no Sentinel-2 in December and January).** The scenario degrades only what the planner sees. A copy of the farm's tensors under `data/v2/scenarios/S04/` has the optical clear-sky mask zeroed from 1 Dec 2025 to 31 Jan 2026, the as-of optical channels recomputed from that mask (values carried forward from the last clear scene), and the model states re-estimated from the modified record. The soil truth, the canopy used by the truth simulator and the weather are unchanged. The planner's error is measured against the reanalysis of the real record, so the extra error from the missing scenes stays in the planner's view. (The first S04 run measured it against the scenario's own degraded reanalysis, which the degraded model tracks, and so cancelled most of the degradation; found in the WP11 review and re-run.) S08 sets the grid supply (8 hours from 22:00) for the whole season, and S10 multiplies the diesel price by 1.25; both use the base model states. *Changed on 25 Dec 2026 (docs/farms/DECISIONS.md, M25):* S04 is compared against the main replay's usual practice, which reads the field rather than satellite images; the scenario's own usual practice, planned from the degraded view, is kept apart as `scenario.S04.B2_blind.*`.

## WP7

**D33. The interface does no result arithmetic.** Everything the v2 interface shows is a value in the snapshot or its companion files, and every displayed result carries its registry key. Where a chart needed a derived series, the pipeline writes it: the farm-average irrigation depth per day (`irrigation_mm`) in the season series, today's depletion over the stress line per patch (`dr0_over_raw`), and the season value block (`season.value`, from `season.b5_vs_b2.*`). The only computations in the browser are layout, colour scales, date labels and which action overlaps which day.

**D34. Snapshot file names.** `verify_phase4.py` now writes the schema-1 demo snapshot to `frontend/public/demo/snapshot_v1.json`; `scripts/export_snapshot_v2.py` writes the schema-2 `snapshot.json` that the interface loads, with its companion files. The API keeps schema 1 as the default; `?schema=2` builds v2 from the pipeline outputs and answers 409 if they are missing.

## WP11 review

The reviewer and agronomist agents read the finished build at the end of WP11. Their findings led to the following changes, and the pilot week and the whole season were re-run with them.

**D35. Agronomic rules in the replay.** The first replay let EvenField skip the crown-root water. In December and January low crop ET raises FAO-56's adjusted depletion fraction, so the stress line sits near 0.7 TAW, and every saving came from those two months. Extension advice gives the crown-root water with the first urea whatever the water balance says. So, for every policy:
- **Crown-root water.** Planning policies (B3, B4, B5 and the oracle) give a unit that has had less than the minimum basin depth since emergence a light water (`crown_root_gross_mm`, 50 mm) at 20-25 days after sowing (`crown_root_days_after_sowing`). B1 and B2 water early by construction.
- **Cutoff.** No policy irrigates in the last 14 days before maturity (`irrigation_cutoff_days_before_maturity`): water then brings no grain benefit and a flood risks lodging. The supply is zero from the cutoff on.
- **From emergence.** Wheat loss and stress are counted from emergence (`emergence_date`, 7 Dec 2025), not sowing, and the seasonal ETc in the yield response runs from emergence.
- **B1 by stage.** The calendar is re-timed for the late-November sowing: crown root at 22 days, booting at 78 days (two days before the Sentinel-2 NDVI peak on 16 Feb, taken as heading) and grain formation at 106 days. The published 125-130 days would fall six days before maturity.
The stage-specific yield response (D16), a cap on the adjusted depletion fraction at crown root and booting, a minimum run length for short runs to the tail unit, and higher storage efficiency for light waterings on levelled basins are left as limitations.

**D36. The farmer's observed practice as a baseline (F).** B2 is a rule: flood every unit when any patch is likely to cross its stress line. It floods five times over the season, while the project's own sources put Punjab wheat at about 2.4 irrigations and this farm's radar shows about 3. F replays the farmer's radar-detected irrigation dates per patch, each a 75 mm gross flood as in B2, with energy as if all of it was pumped by the same well. Radar can miss events, so F's water is a lower bound and its stress an upper bound. EvenField is reported against both B2 and F.

**D37. Sampling seeds.** B2's trigger takes a maximum over about 112 patches of a sample frequency, so one sample can move a whole flood by a day. Over the sensitivity runs, B2's wheat loss changed by much more than EvenField's. The season comparison is therefore also run at three more sampling seeds, with B2 and B5 paired by seed (common random numbers), and B2 at ten more. The paper reports the range.

**D38. Smaller corrections.**
- The pump-discharge sensitivity keeps diesel at 2.1 L/h, so a smaller pump also burns more diesel per cubic metre. Most of its range is energy, not the order of the units.
- The "days every unit served" metric counts days on which no unit's average depletion is above its stress line. It is renamed "days with no unit stressed", because B0 scores on it without irrigating.
- The canal turn is off in the main replay (every main-run policy has zero canal hours). The canal appears only in the pilot variants and two sensitivity runs.
- The advisory gives hours for a full killa, marks night runs, adds the depth in inches and a stop rule for heavy rain or strong wind, and gives each unit's chance of stress over the week instead of on one day.
- The simulator check now runs the replay's own daily truth step from its starting state.


**D39. Later changes, made on the `farms` branch.** Recorded in [docs/farms/DECISIONS.md](../farms/DECISIONS.md), and every pilot result was re-run after them:
- One definition of a stressed unit (M02): at least 10 % of its area above its stress line. Stress-days, days with no unit stressed, each unit's chance of stress and served-before-stress all come from it. This supersedes D38's first item, which counted a unit's average.
- Canal turns are scenarios S11 and S12, not sensitivity ends. Sensitivity runs use the main run's settings and are compared with the main run.
- The end of the season (M16): once a plan reaches the irrigation cut-off, the days from its last day to maturity are scored like the days inside it, and the terminal value (D26) is zero. Before this, every MILP policy (B4, B5 and the oracle) could enter the cut-off with the soil part-depleted.
