# Research

This folder holds experiment notes and analysis notebooks that sit next to the production package in `src/evenfield`.

Conventions:

- Every experiment records the git commit, the `FetchConfig` / `EngineConfig` used, and the AOI file.
- Datasets are built only by `src/evenfield` code, never by notebooks, so results stay reproducible.
- Open research questions from Phase 1 are listed below. Each is an explicit hypothesis for Phases 2–3.

Open questions:

1. **Learnable Water Cloud Model.** Do site-calibrated A and B (learned jointly with the Phase 3 model) improve soil-moisture skill over the Baghdadi 2017 priors under dense wheat canopy?
2. **Canopy versus soil confound.** Can VH/VV and RVI dynamics separate canopy senescence from true surface wetting when τ² < 0.4?
3. **Rotational irrigation.** Can per-zone SAR wetting recency recover warabandi turn schedules?
4. **Zone persistence.** First result at the pilot farm: zones on 10 Mar 2025 vs 10 Mar 2026 agree at ARI = 0.03, and
   NDMI-residual pixels correlate at r = 0.33. The two dates fall at different crop stages (rising canopy vs grain fill).
   Next step: compare at matched phenological stage across all 30 Phase 2 sites.
5. **Calendar mismatch.** Satellite Kcb peaks 3–4 weeks after the FAO-56 Table 11 curve (Pakistan stage lengths).
   Should the stage lengths be re-estimated regionally from Sentinel-2?
