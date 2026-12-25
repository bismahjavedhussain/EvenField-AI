"""Farms as a first-class object: a catalogue of farms, each with its own data, units, plans and dashboard.

v2 ran its pipeline for one pilot farm. This package runs the same pipeline for any farm in the catalogue:

* :mod:`~evenfield.farms.catalogue`: the farms the software knows, with their boundary, data source and profile;
* :mod:`~evenfield.farms.context`: where a farm's data lives, its patches, phenology, units and assumptions;
* :mod:`~evenfield.farms.week`: the hourly plan for a farm and an issue date (usual practice and EvenField);
* :mod:`~evenfield.farms.season`: the season replay of a farm, every policy, with its outputs;
* :mod:`~evenfield.farms.export`: the dashboard document for a farm and a date;
* :mod:`~evenfield.farms.pipeline`: the stages above as one run, with progress, used by the API and the CLI.

A farm drawn inside one of the 30 Phase 2 sites reads that site's cube and tensors (no download); a farm anywhere
else is prepared through the v1 field pipeline (Planetary Computer, Open-Meteo, SoilGrids). The pilot farm keeps
its v2 outputs (``data/v2``, ``results/registry.jsonl``), which the paper is rendered from.
"""
