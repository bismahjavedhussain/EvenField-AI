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
4. **Zone persistence.** How stable are FCM_S1 zones across the 2024-25 and 2025-26 Rabi seasons?
