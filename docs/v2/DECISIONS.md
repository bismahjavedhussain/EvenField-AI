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
