# v1 code review (WP1)

A short, factual review of v1 as tagged `v1-final` (`f606397`), written to guide the v2 build. Line references are to that commit.

## What works well

- **One document drives the interface.** The snapshot builder ([snapshot.py](../../src/evenfield/api/snapshot.py)) serves both the live API and the bundled demo, so the interface renders identically in both modes.
- **The arithmetic is exact.** Every reported cost, fuel and CO₂ figure is derived from the rounded depth, area and hours the farmer sees (`reported_energy`, `prescribe_zone`, [prescription_engine.py:249-350](../../src/evenfield/engine/prescription_engine.py#L249-L350)). `verify_phase4.py` checks 15 identities on that basis.
- **Physics-consistent scenarios.** Re-forecasts take the plan as the *net* infiltrated depth (`plan_to_patches`, [field_forecast.py:325-339](../../src/evenfield/engine/field_forecast.py#L325-L339)), as FAO-56 Eq. 85 defines I. They come from the same network that forecasts.
- **A clean simulator.** `dual_kc_water_balance` ([fao56_evapotranspiration.py:476](../../src/evenfield/physics/fao56_evapotranspiration.py#L476)) is vectorised over N elements and closes its mass balance exactly. v2 reuses it for every rollout.
- **Honest economics.** Zero savings are reported as zero. Solar is framed as water discipline. Every source of a constant is in `docs/PROBLEM_AND_CLAIMS.md`.

## Why the zone cards show 95 % and the timeline 52 % for the same day

Both figures are for Wed 11 Mar 2026 (lead 1, no irrigation) in the pilot snapshot.

| Where | What is computed | Code |
|---|---|---|
| Zone card "stress risk by day 1" | Patch quantiles are **averaged** over the zone's patches. That is quantile averaging, so the zone quantile function is the average of the patch quantile functions. `exceedance_probability(zone quantiles, zone-mean RAW)` then interpolates the 7 quantiles and **censors** the result at 0.05 and 0.95. | `zone_forecasts` [field_forecast.py:308](../../src/evenfield/engine/field_forecast.py#L308), `prescribe_zone` [prescription_engine.py:276](../../src/evenfield/engine/prescription_engine.py#L276), `exceedance_probability` [prescription_engine.py:207-220](../../src/evenfield/engine/prescription_engine.py#L207-L220), displayed at [PrescriptionCard.tsx:116,126](../../frontend/components/hud/PrescriptionCard.tsx#L116) |
| Timeline "field-mean chance of stress" | `exceedance_probability(patch quantiles, patch RAW)` for each in-field patch, averaged over all 112 patches with no area weighting (all patches are equal 40 m squares). | [snapshot.py:187](../../src/evenfield/api/snapshot.py#L187), [CommandCenter.tsx:81-90](../../frontend/components/CommandCenter.tsx#L81-L90), [TimeScrubber.tsx:90](../../frontend/components/TimeScrubber.tsx#L90) |

**What the numbers show.** These figures were recomputed from the v1 snapshot.

- **Zone cards:** B 95 %, A 95 %, C 85 %.
- **Timeline:** 52 % for the field.
- **Every patch is at a censoring bound.** Each patch's probability is either 0.95 or 0.05. At the pilot, the conformalised lead-1 interval of a patch is only a few millimetres wide (the zone-average 5–95 % band is 90–94 mm for A, 97–103 mm for B and 85–91 mm for C). All seven quantiles therefore fall on one side of RAW.
- **So the timeline is really a share.** It is the share of patches whose median depletion exceeds their own RAW: A 47 %, B 59 %, C 50 %, field 52 %.
- **The zone averages still exceed RAW.** A is at 92.8 mm against 88.5, B at 101.9 against 89.4, and C at 90.4 against 89.3. The patches above RAW are far above it, so the zone *average* is above RAW with high confidence even though only about half of the patches are.

**Three separate causes:**
1. **Different events.** The card asks whether the zone's average exceeds RAW. The timeline asks what share of patches exceeds RAW. The average can exceed RAW while half of the patches do not.
2. **An implicit dependence assumption.** Averaging quantiles is exact only if the patches are perfectly correlated (comonotone). That gives the narrowest possible zone interval, so the zone probability is pushed towards the censoring bound.
3. **Censoring.** The 0.95 and 0.05 bounds hide everything between 95 % and 100 %. That is why A and B both show 95 %.

**What v2 does instead (WP3).** One joint sample set covers weather, initial depletion through a copula, TAW and p, all coupled to the calibrated model by ECC. Every probability is a frequency over those same samples and has a stable name: `unit_average_stressed`, `any_patch_stressed`, `share_of_field_stressed`, `days_until_first_stress` and `expected_stress_days`. The identities between them (any ≥ average; E[share] = mean of the patch probabilities) then hold by construction and are tested. Probabilities are not censored. A value below 1/N or above 1 − 1/N, where N is the sample size, is shown as "< 1 %" or "> 99 %".

## Where every displayed number comes from

All values reach the browser through `build_snapshot` ([snapshot.py:128](../../src/evenfield/api/snapshot.py#L128)).

| Interface element | Value | Produced by |
|---|---|---|
| Map column height and colour | depletion / RAW per patch and lead | `snapshot.py:184-186` (median of the conformalised quantiles divided by RAW); lead 0 uses `dr0 / raw` ([FieldMap.tsx:15-19](../../frontend/components/FieldMap.tsx#L15-L19)) |
| Map colour classes | five classes cut at 0.5, 0.8, 1.0, 1.25 | `STRESS_CLASSES`, `stressColor` ([colors.ts](../../frontend/lib/colors.ts)) |
| Tooltip | zone, class, depletion and RAW in mm, chance of stress | patch `dr`, `raw` and `p` from the snapshot ([FieldMap.tsx:141-157](../../frontend/components/FieldMap.tsx#L141-L157)) |
| Timeline per day | field-mean chance of stress | the mean of patch `p` ([CommandCenter.tsx:81-90](../../frontend/components/CommandCenter.tsx#L81-L90)) |
| Prescription card, per zone | area, irrigate-by date, gross mm, L/acre, pump h, PKR, stress risk, refill note | `prescribe_zone` ([prescription_engine.py:264-350](../../src/evenfield/engine/prescription_engine.py#L264-L350)) through `FieldService.prescription` ([service.py:219](../../src/evenfield/api/service.py#L219)) |
| Prescription card, totals and capacity | m³, h, PKR; "one well needs about 5.5 days" | `prescribe_field` totals and `pumping_capacity` ([prescription_engine.py:356-436](../../src/evenfield/engine/prescription_engine.py#L356-L436)) |
| Water-balance card | zone median and 5–95 % band (no irrigation, prescription), RAW, ET₀ and rain bars | `FieldService.scenarios` ([service.py:240](../../src/evenfield/api/service.py#L240)), with zone quantile averaging; `weather` from the field tensors' as-issued forecast ([snapshot.py:197-206](../../src/evenfield/api/snapshot.py#L197-L206)) |
| SAR card | last pass date, relative SSM, τ², VV, 7-day SSM forecast band | the field tensors' latest SAR record, and the SSM quantiles averaged over the field ([snapshot.py:207-221](../../src/evenfield/api/snapshot.py#L207-L221)) |
| Confidence card | coverage meters, SSM skill, water-balance gap, zone interval on the selected day, parameter count, WCM A and B | `model_credentials` ([snapshot.py:99-125](../../src/evenfield/api/snapshot.py#L99-L125)) from the Phase 3 metrics files; the zone band from `scenarios` |
| Water and PKR card | water, PKR and CO₂ saved against the 75 mm flood; cost by well type | `FieldPlan.totals` for each energy ([RoiCard.tsx](../../frontend/components/hud/RoiCard.tsx)) |
| WhatsApp preview and map cards | advisory text; zone map labelled "B · 75 mm" | `advisory_text` and `advisory_ssml` ([advisory.py](../../src/evenfield/engine/advisory.py)); `render_card` ([cards.py](../../src/evenfield/engine/cards.py)) from the same `FieldPlan` |

**Two consequences for v2:**
- Some numbers are computed in the browser: the timeline mean and the RoiCard percentage. v2 moves every result into the exporter with a registry key, and the interface only formats.
- The v1 per-zone band uses quantile averaging. v2 bands come from the joint samples.

## Prescription engine constants and their sources

| Constant | Value | Source |
|---|---|---|
| `CUSEC_LPS`, default discharge | 28.317 L/s (1 cusec) | C41 (World Bank appraisal; IWMI) |
| `EVENT_DEPTH_BASELINE_MM`, `Policy.max_gross_mm` | 75 mm | C40 (Ahmad & Choi 2021) |
| `Policy.application_efficiency` | 0.60 | C40 (FAO Irrigation Scheduling manual, Annex I, Table 8) |
| `Policy.min_net_mm`, `round_mm` | 10 mm, 5 mm | v1 design |
| `RISK_THRESHOLD` | 0.2 / 0.5 / 0.8 | v1 design on FAO-56 RAW (C39) |
| `PumpProfile.diesel_l_per_h` | 2.0 L/h (1.6 L/h at 12 hp, 2.1 L/h at 16 hp) | C43 (IWMI; World Bank survey) |
| `PumpProfile.lift_m` | 12 m | C44 (PCRWR; Water 2024) |
| wire-to-water and fuel-to-water efficiency | 0.35 and 0.12 | C42 (Reinemann et al. 1993) |
| `Prices` | Rs 314/L diesel; Rs 28.90/kWh plus Rs 400/kW/month | OGRA (19 Dec 2026); NEPRA (11 Feb 2026) |
| `EmissionFactors` | 2.68 kg CO₂/L; 0.278 kg CO₂/kWh | C45 (IPCC 2006; NEPRA IGCEP 2025-35) |
| `DIESEL_KWH_PER_L` | 10.0 kWh/L | lower heating value: 43.0 MJ/kg × 0.84 kg/L |
| `Policy.solar_hours_per_day` | 7 h | v1 design (clear winter day) |
| `waterlog_ssm`, `waterlog_dr_fraction` | 0.80, 0.2 | v1 guardrail design |

These values seed `configs/assumptions.yaml`, which also gives each one a range.

## Observations carried into v2

- **The capacity check is not a schedule.** `pumping_capacity` tests cumulative hours against 24 h × lead, but it does not schedule anything. With 132 h of pumping and every zone due on day 1, it can only say "start with B". The WP5 MILP replaces it with an hourly plan.
- **The baseline only trades depth.** The v1 baseline (a uniform 75 mm flood once any zone needs water) differs from the plan only in depth. When every zone needs water it equals the plan, hence zero savings. B2 in v2 keeps that rule, but it runs on the same pump in head-to-tail order inside a simulator, so timing and order now count.
- **Conformal offsets are essentially zero** for depletion: the raw ensemble intervals already cover 0.914 at 90 %, so the CQR offsets are near 0 mm (`crossfit/metrics.json`). The narrow patch intervals at the pilot reflect the model's fit to the FAO-56 reanalysis, not field truth. The v2 joint samples add the TAW and p prior uncertainty that the v1 intervals leave out.
