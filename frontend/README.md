# Frontend: Spatial Intelligence Command Center (Phase 5)

The planned stack is Next.js + TypeScript + Tailwind, deck.gl for extruded zone polygons and the temporal stress scrubber, and MapLibre GL with open satellite basemaps, so no paid map token is needed.

The UI will consume the Phase 4 FastAPI service. It never sees signed Planetary Computer URLs: all imagery-derived products are served by the backend.
