# Interface redesign: decisions

Each entry records a choice made during the redesign, why, and what it affects. Numbers on screen always come from the snapshot or the results registry.

## Process

**R01. Preservation.** The uncommitted restyle was committed to `archive/ui-before-redesign` (a52c191) and tagged `ui-before-redesign`. `ui-redesign` starts from that tag. The branch the run started from, `v2`, receives no commits; the draft pull request targets it.

**R02. The prompt file stays local.** `docs/ui/REDESIGN_PROMPT.md` holds the brief verbatim and is listed in `.git/info/exclude`, like `docs/v2/BUILD_PROMPT.md` in the v2 run, because it names local session files that the repository's conventions keep out of committed files. `PROGRESS.md`, `DECISIONS.md` and every other document in `docs/ui/` are committed.

**R04. Dependencies.** Each pinned exactly, at the newest release at least two weeks old on 21 Dec 2026, and checked against React 19.3 and Next 16.4 before use (peer ranges, and an import test of every export the interface uses):
- `motion` 15.0.1 (peer `react ^18 || ^19`): React transitions, presence and number tweens;
- `lucide-react` 1.88.0 (peer `react` up to 19): the one icon set;
- `@playwright/test` 1.65.2, dev only, with its Chromium download (build 1255): screenshots.

**R05. Screenshots.** `npm run shots` (`frontend/scripts/shots.mjs`) uses Playwright's library API rather than test specs: it serves `frontend/out` itself, launches Chromium with SwiftShader WebGL (`--use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist`), and decodes each screenshot to check that every visible canvas has real variety (at least 5 % of pixels away from the dominant colour). It also records console errors and page overflow. Output goes to `outputs/ui/shots/` (ignored by git); the before set and the final set are committed under `docs/ui/`.

**R06. The before set.** `docs/ui/before/` holds six 1440 × 900 captures of the previous interface (default, compare, season, analytics, Urdu, and a 390 px phone view). Its canvases are non-blank (variety 0.73–0.97). Each page logs MapLibre's "Worker failed to load", which the redesign fixes (R07).

**R07. MapLibre's worker.** MapLibre 6 resolves its module worker as `new URL("./maplibre-gl-worker.mjs", import.meta.url)`, which after bundling points into `_next/static/chunks/`, where no such file exists. The worker file is self-contained, so the build copies it to `public/maplibre/` (a `prebuild` step) and the map calls `setWorkerUrl` before it starts.

**R03. Gate cadence.** The full gate (`scripts/run_gate.py --full`: pytest with the snapshot consistency test, ruff check and format, `verify_phase1.py` to `verify_v2.py`, typecheck and build) runs whenever Python or exported data change (step 2) and before the final push. Commits that change only `frontend/` or `docs/ui/` run `run_gate.py --frontend` (pytest, including the snapshot consistency test, ruff, typecheck, build): the verify scripts read no file those commits touch, so their last green run still holds for them.
