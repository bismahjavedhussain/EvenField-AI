# EvenField AI: the command centre

The interface for any farm in the catalogue and any issue date in its season. Pick both in the top bar; five tabs then answer one question each, for that farm:

| Tab | Question | What it shows |
|---|---|---|
| **Overview** | What did EvenField do for this farm? | One sentence beside the 3D farm; water saved, diesel saved, CO₂ avoided and yield secured; water used through the season with the saving shaded; value per acre and its range across assumptions; the next irrigation |
| **This week** | What should the farmer do, and when? | The farm with a 7-day scrubber and Play; the "Tonight" panel with the next action, the energy and canal controls and the week's pump hours, fuel and cost; each unit's chance of stress; the plan as a timeline per unit; the farmer's WhatsApp message in a sheet |
| **Season** | How did the whole season go? | Soil water through the season against the stress line; water used per month; cumulative diesel cost and CO₂; "Play the season" on the farm |
| **Compare** | Why is this the better plan? | Water used against the crop at risk (wheat, seed cotton or maize) for every plan; the two ways EvenField wins; the scenarios; flooding on demand and EvenField side by side on the farm on a chosen day |
| **Accuracy** | Can these numbers be trusted? | Calibration in districts the model never saw; forecast skill by model; value per acre across each assumption; data freshness; every result in a sheet |

The interface is in English and Urdu (the layout mirrors; chart time axes stay left to right), in light and dark themes. It does no result arithmetic: every number comes from the snapshot, its companion files or the results registry's derived figures (`derived.*`, written by `scripts/export_snapshot_v2.py`).

The design rules (tokens, type, layout, charts, the 3D farm, motion, copy) are in [DESIGN.md](../DESIGN.md), and `npm run lint` checks the mechanical parts. The design plan and decisions are in [docs/ui](../docs/ui).

## Stack

Next.js 16 (static export), React 19, Tailwind 4, deck.gl 9 with MapLibre GL 6 for the farm, d3-scale and d3-shape for the charts, motion for interface animation, and lucide-react for icons. Every version is pinned exactly in `package.json`. No map token is needed.

## Run

```bash
npm install
npm run lint && npm run typecheck    # design rules and token parity, then types
npm run build                        # static export to out/ (copies MapLibre's worker first)
python -m http.server 3000 -d out    # then open http://localhost:3000
```

`npm run dev` starts the development server on port 3000.

The UI has two modes:
- **Demo mode (default)** reads the static export:
  - the farm list, `public/farms/index.json`;
  - for each demonstration farm, one document per issue date (`public/farms/<id>/<date>.json`) and its companion files;
  - for the pilot farm, `public/demo/`.

  `python -m evenfield.farms export` writes the farms; `python scripts/export_snapshot_v2.py` writes the pilot. Every number comes from the farm's registry.

  The demo is deployed at [even-field-ai.vercel.app](https://even-field-ai.vercel.app). Vercel builds this folder (root directory `frontend`) from the `farms` branch, with the build command `npm run build`, which copies MapLibre's worker before `next build`; a plain `next build` skips that step and the map does not load. No environment variable is set, so the build is demo mode.
- **Live mode:** set `NEXT_PUBLIC_EVENFIELD_API=http://localhost:8000` before building, and run the FastAPI service (`uvicorn evenfield.api.main:app`). The farm list comes from `GET /v1/farms`. You can add a farm from the farm panel, drawing its boundary on a data site's satellite image (or placing a square), remove one you added, run the model on it (`POST /v1/farms/{id}/runs`, a background job with stages), and plan a week from any date in its season.

URL parameters make views reproducible:
- `farm`: a farm id from the farm list (for example `hafizabad-demo`), and `date`: its issue date;
- `tab`: `overview`, `week`, `season`, `compare` or `accuracy`;
- `lang=ur`;
- `energy`: `grid` or `solar`;
- `canal=1`;
- `day`: 0 to 7, the week;
- `sday` and `cday`: the season and compare days.

For example: `/?tab=week&lang=ur&energy=solar&day=3`.

The theme is not in the URL. It follows the system setting until the viewer picks light or dark with the switch in the top bar, and the browser remembers the choice (`lib/theme.ts`).

## Screenshots

`npm run shots` serves `out/` and captures every tab with Playwright's Chromium, using software WebGL:
- at 1440 × 900, 1920 × 1080 and 1366 × 768;
- in English and Urdu, light and dark;
- plus eight states: compare in use, the "Tonight" panel in use, the message sheet open, the season playing, the farm panel open, the farm panel filtered to Sindh, the date picker open, and the theme switched to dark in a light browser;
- with `--farms a-demo,b-demo`, those demonstration farms on every tab.

It writes the captures and a `report.json` to `../outputs/ui/shots/latest/`. It fails if a 3D canvas is blank or the console logs an error. Other modes:
- `--quick`: 1440 × 900 only, in English;
- `--only <text>`: only the shots whose name contains the text;
- `--before`: the capture set for the interface before the redesign, into `docs/ui/before` (build the `ui-before-redesign` tag into `out/` first).

The first run needs `npx playwright install chromium`.

## Data, licences and security

- **Imagery:** the farm's scene is its own Sentinel-2 true-colour image, rendered server-side into `truecolor.png` (contains modified Copernicus Sentinel data). Sentinel-1 RTC comes from Microsoft Planetary Computer (CC BY 4.0), and weather from Open-Meteo.com (CC BY 4.0). Attribution appears in the data-freshness popover.
- **Fonts:** Inter (subset, with the optical-size and weight axes) and Noto Nastaliq Urdu, both bundled from `app/fonts` under the SIL Open Font License 1.1 (licences included). Apple devices use their system font, SF Pro.
- **Signed URLs:** no Planetary Computer URL ever reaches the browser.
