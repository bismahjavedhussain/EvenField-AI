# Attribution

EvenField AI outputs (figures, rasters, zone files, reports, UI) must carry these credits:

- **Copernicus Sentinel-2 and Sentinel-1:** "Contains modified Copernicus Sentinel data 2024–2026."
  Licence: [Copernicus Sentinel data legal notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice).
- **Sentinel-1 Radiometrically Terrain Corrected (RTC):** "Sentinel-1 RTC: Microsoft Planetary Computer / Catalyst, CC BY 4.0."
  Source: [Planetary Computer, sentinel-1-rtc](https://planetarycomputer.microsoft.com/dataset/sentinel-1-rtc).
- **Weather:** "Weather data by Open-Meteo.com (CC BY 4.0); ECMWF IFS, Copernicus C3S ERA5 / ERA5-Land."
  Terms: [open-meteo.com/en/terms](https://open-meteo.com/en/terms). The free API is licensed for non-commercial use only.

- **Soil and land cover (Phase 2 dataset):** SoilGrids 2.0 (ISRIC, CC BY 4.0) and ESA WorldCover 2021 v200 (CC BY 4.0); district boundaries from geoBoundaries (public domain).
- **Clay Foundation Model v1.5 (Phase 3 embedding stream):** code and weights under Apache-2.0 ([github.com/Clay-foundation/model](https://github.com/Clay-foundation/model), [huggingface.co/made-with-clay/Clay](https://huggingface.co/made-with-clay/Clay)). `src/evenfield/models/clay_encoder.py` re-implements the encoder for inference and keeps the original module names, so the published checkpoint loads unchanged.
- **Fonts (Phase 4 cards, Phase 5 interface):** Noto Nastaliq Urdu and Noto Sans, © The Noto Project Authors, under the SIL Open Font License 1.1. The licence texts ship next to the fonts in `assets/fonts/`.
- **Field outlines (ten demonstration farms):** "Fields of The World, Global Data 2nd Edition, field boundaries 2025, Taylor Geospatial and the Microsoft AI for Good Research Lab, CC BY 4.0", [source.coop/ftw/global-data-2e](https://source.coop/ftw/global-data-2e). Model predictions of field units from Sentinel-2, not cadastral parcels; kept in `configs/farms/ftw_fields_2025.geojson`.
- **Basemap (Phase 5 interface):** "EOxCloudless 2024 by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2024)", [cloudless.eox.at](https://cloudless.eox.at), CC BY-NC-SA 4.0, so non-commercial use only. Rendering uses deck.gl and MapLibre GL JS (both open source); no map token is needed.

Methods and parameters taken from the literature are cited in code docstrings and in [docs/PROBLEM_AND_CLAIMS.md](docs/PROBLEM_AND_CLAIMS.md).
