# Research

This folder holds experiment notes and analysis notebooks that sit next to the production package in `src/evenfield`.

Conventions:

- Every experiment records the git commit, the `FetchConfig` / `EngineConfig` used, and the AOI file.
- Datasets are built only by `src/evenfield` code, never by notebooks, so results stay reproducible.
- Open research questions from Phase 1 are listed below. Each is an explicit hypothesis for Phases 2–3.

Open questions:

1. **Learnable Water Cloud Model.** Do site-calibrated A and B (learned jointly with the Phase 3 model) improve soil-moisture skill over the Baghdadi 2017 priors under dense wheat canopy?
   First result: learned end to end, they settled near the priors (A = 0.0922 vs 0.0950, B = 0.5274 vs 0.5513). Next step: compare against frozen priors in an ablation, and stratify skill by τ².
2. **Canopy versus soil confound.** Can VH/VV and RVI dynamics separate canopy senescence from true surface wetting when τ² < 0.4?
3. **Rotational irrigation.** Can per-zone SAR wetting recency recover warabandi turn schedules?
4. **Zone persistence.** First result at the pilot farm: zones on 10 Mar 2025 vs 10 Mar 2026 agree at ARI = 0.03, and
   NDMI-residual pixels correlate at r = 0.33. The two dates fall at different crop stages (rising canopy vs grain fill).
   Next step: compare at matched phenological stage across all 30 Phase 2 sites.
5. **Calendar mismatch.** Satellite Kcb peaks 3–4 weeks after the FAO-56 Table 11 curve (Pakistan stage lengths).
   Should the stage lengths be re-estimated regionally from Sentinel-2?

Phase 3 questions (from the ablation and calibration results):

6. **Irrigation anticipation.** With the irrigation plan unknown, every network beats the FAO-56 rollout on root-zone depletion only modestly. Quantile gradient boosting does better by blending the current state with the rollout, since refills can only lower depletion below it. Can farmer behaviour (warabandi turns, tube-well habits) be learned well enough to forecast refills? Can a mixture head, refill probability × refill depth, beat the blend?
7. **Conformal transfer across districts.** Split CQR calibrated on two districts moved 90 % coverage in two other districts away from target: SSM from 0.913 (raw heads) up to 0.928, and NDMI from 0.911 down to 0.838. Cross-conformal calibration pooled over 8 districts, with a 4-model ensemble, gives 0.919 (SSM), 0.885 (NDMI) and 0.914 (depletion), with sharper interval scores. NDMI in Sanghar (0.877) is still short. Next: weighted conformal under covariate shift (Tibshirani et al. 2019) and district-level hierarchical calibration.
8. **Why physics context transfers better.** Without FAO-56 inputs, 90 % CQR coverage in the unseen districts fell from 0.910 to 0.848 (SSM), from 0.846 to 0.751 (NDMI) and from 0.906 to 0.792 (depletion). Do physics features act as district-invariant covariates?
9. **Foundation embeddings at 40 m.** Frozen Clay v1.5 tokens (80 m, 32 PCA components) lowered SSM skill by 0.077 [0.051, 0.103] and raised NDMI skill by 0.017. Would fine-tuning, or tokens at the 40 m patch scale, change that?
10. **Capillary rise.** The L1-penalised capillary-rise flux collapsed to zero everywhere, including Sindh. Is that because the penalty is too strong, or because SAR surface moisture cannot see groundwater support?

Phase 3 design history (honest provenance). Each change was made after a diagnostic, before the reported runs:

- Fused-attention blocks with broadcast key masks replaced `nn.TransformerEncoder`, which expanded the padding mask per head: 1.4× throughput.
- Evaluation anchors are randomly subsampled. A stride of 4 days phase-locked with the 12-day Sentinel-1 repeat, so leads 3 and 7 never saw an acquisition and their CQR offsets were infinite. Groups missing from calibration now fall back to the pooled offset.
- Hard persistence anchors on the SSM and NDMI heads, `sigmoid(logit(last) + δ)`, pinned predictions near persistence. They were replaced by last-observation, age and history-mean features in the decoder.
- The depletion head moved from a logit anchor around the FAO-56 rollout, whose gradients saturate at empty and full buckets, to a gated mixture. It was then studied against a linear residual with a decoupled median; that decision was judged on the calibration fold, not the test districts.
- Early convergence checks looked at test-district metrics. The design-blind cross-validation on folds 0, 2 and 3 (districts never used to evaluate any choice) is the safeguard against that.
