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

Both are covered by the sensitivity analysis.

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
- **Ky.** The FAO-33 seasonal value for spring wheat, 1.15 (FAO Paper 66, Table 1). Stage-specific values (0.20 initial, 0.65 development, 0.55 mid-season, 0.25 late) are left for a later refinement and noted in the limitations.

**D17. The B1 calendar.** The Punjab Agriculture Department's advice is irrigation at 20-25, 80-90 and 125-130 days after sowing (after cotton, maize or sugarcane), each 75 mm. B1 uses the midpoints: 22, 85 and 127 days. The sowing date (10 Nov 2025, mid-window) is checked against the satellite green-up.

**D18. Canal turn and the minimum basin depth.**
- **Canal turn.** It follows the brief's illustrative weekly three-hour turn (Wednesday 22:00-01:00) at 2 cusecs. Warabandi turn time is proportional to the holding, so real turns can be longer; the range extends to 12 h. The 1-4 cusec outlet range could not be read from the primary IIMI text and is labelled as such.
- **Minimum depth.** Each basin irrigation applies at least 40 mm gross (FAO Training Manual 5: basins usually get 40-70 mm).

**D19. Supply windows.**
- The grid variant has one 8-hour window, 22:00-06:00.
- The solar variant scales rated discharge by min(1, irradiance / 700 W/m²) above 100 W/m², from the hourly archive shortwave radiation.
- These windows are assumptions, and the S08 scenario and the sensitivity runs vary them.

**D20. The irrigation identity holds for storable water.** The property tests found a counterexample to the strongest form of "adding irrigation never raises a stress probability":
- On a root zone already near field capacity, the added water drains (deep percolation) but re-wets the soil surface. FAO-56's dual-Kc balance draws the extra soil evaporation that follows from the root zone, so depletion can briefly end higher than without irrigation. The extra is bounded by the exposed fraction times TEW, a few millimetres, and arises only far from the stress line.
- For water the root zone can store (at most the deficit, which is the scheduler's r <= D bound), depletion and every stress probability are monotone. The tests check exactly that.
- A separate test documents the field-capacity case and its bound.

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
