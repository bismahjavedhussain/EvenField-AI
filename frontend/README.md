# EvenField AI · Spatial Intelligence Command Centre (Phase 5)

A dark-mode command centre for one field and one issue date. Stack: Next.js 16 static export, React 19, Tailwind 4, deck.gl 9 and MapLibre GL 6. No paid map token is needed. The visual rules (tokens, type, spacing, motion, states) are in [DESIGN.md](../DESIGN.md), and `npm run lint` checks them.

| Feature | Where | What it shows |
|---|---|---|
| **3D sub-field stress** | `components/FieldMap.tsx` | One extruded column per 40 m patch. Height and colour show root-zone depletion relative to the stress threshold (Dr / RAW), from the Phase 3 forecast. Columns sit over the field's own Sentinel-2 true-colour scene on the last clear date before the issue date, on an EOX Sentinel-2 cloudless basemap. |
| **7-day time scrubber** | `components/TimeScrubber.tsx` | Today plus 7 forecast days. Play/pause. Switch between *if un-irrigated* and *following EvenField*: the prescription scenario is the Phase 3 model re-run with the per-zone plan as input. Columns ease between days. The field-mean chance of stress appears under each day. |
| **Telemetry HUD** | `components/hud/*` | **Prescription:** per-zone depth, L/acre, pump hours and PKR for diesel, grid or solar, the deficit left for a later turn, and a warning when one well cannot finish before the stress day. **ETc water balance:** zone trajectories with 5–95 % bands, RAW, and ET₀ and rain as issued. **SAR soil moisture:** relative SSM with τ², the share of the radar signal reaching the soil through the canopy. **Calibrated confidence:** conformal coverage in never-seen districts. **Water & PKR return:** savings against the usual 75 mm flood. |
| **WhatsApp preview** | `components/WhatsAppPreview.tsx` | The farmer's advisory as it arrives: Urdu Nastaliq or English text, the annotated map card and the reply buttons. |

## Run

```bash
npm install                          # exact versions pinned in package.json
npm run lint && npm run typecheck    # design-system rules, then types
npm run build                        # static export to out/
python -m http.server 3000 -d out    # or: npx serve out
```

The UI has two modes:

- **Demo mode (default).** It reads `public/demo/snapshot.json`, which `python scripts/verify_phase4.py` exports from a real Phase 4 analysis of the Jaranwala pilot farm.
- **Live mode.** Set `NEXT_PUBLIC_EVENFIELD_API=http://localhost:8000` and `NEXT_PUBLIC_EVENFIELD_FIELD=<field id>` before building. It then reads `GET /v1/fields/{id}/snapshot` from the FastAPI service (`uvicorn evenfield.api.main:app`). The API allows `http://localhost:3000` by default; serve the UI from another origin and add it to `EVENFIELD_CORS_ORIGINS`.

Both modes use the same document (schema `evenfield.snapshot/1`, [lib/types.ts](lib/types.ts)).

URL parameters make views reproducible: `?lang=ur&lead=5&scenario=prescription&energy=solar`.

Visual check without a desktop browser (headless Edge or Chrome, software WebGL):

```bash
msedge --headless=new --use-angle=swiftshader --enable-unsafe-swiftshader --window-size=1680,1000 \
       --virtual-time-budget=15000 --screenshot=shot.png "http://localhost:3000/?lang=ur&lead=3"
```

## Data, licences and security

- **Basemap:** [EOxCloudless](https://cloudless.eox.at) 2024 by EOX IT Services GmbH (contains modified Copernicus Sentinel data 2024), **CC BY-NC-SA 4.0**, so non-commercial use only. A commercial deployment needs a licensed imagery provider.
- **Field imagery and all products:** contain modified Copernicus Sentinel data. Sentinel-1 RTC comes from Microsoft Planetary Computer / Catalyst (CC BY 4.0); weather from Open-Meteo.com (CC BY 4.0). Attribution appears in the page footer and behind the map's credits button.
- **Fonts:** Sofia Sans and Sofia Sans Condensed (display), Noto Nastaliq Urdu, and Noto Sans as a glyph fallback, all bundled under the SIL Open Font License 1.1 (`public/fonts`, licences included).
- **Signed URLs:** no Planetary Computer URL ever reaches the browser. Imagery is rendered server-side into PNGs: the snapshot's `truecolor.png` and the map cards.
