"""Export the v2 command-centre bundle into frontend/public/demo (v2, WP7).

Writes ``snapshot.json`` (``evenfield.snapshot/2``) and its companion files: ``units.geojson``, ``killas.geojson``,
``season_series.json``, ``season_patches.json``, ``assumptions.json`` and the v2 map cards ``card_v2_{en,ur}.png``.
They are assembled from the registry and the WP3-WP6 outputs. The v1 document stays as ``snapshot_v1.json``,
which ``scripts/verify_phase4.py`` writes. The v2 advisories (text and SSML) also go to ``outputs/v2/``, and the
cards to ``docs/assets/``.

Before the snapshot is built, the figures the interface needs but the pipeline does not produce directly are derived
from existing results and recorded in the registry under ``derived.*`` keys (see ``docs/ui/RESULTS_REVIEW.md``):
yield secured as a share of expected yield, EvenField's margin over each comparison (positive when EvenField does
better), the range of value per acre across every assumption tested, water per month, and this week's units watered
before they stress. Nothing here re-runs a model, the scheduler or the replay.
"""

from __future__ import annotations

import json
import shutil

from evenfield.api.derived import derived_items, served_threshold
from evenfield.api.snapshot_v2 import build_snapshot_v2
from evenfield.core.config import PROJECT_ROOT
from evenfield.engine.cards import render_card_v2
from evenfield.registry import Registry

DEMO = PROJECT_ROOT / "frontend" / "public" / "demo"
OUT = PROJECT_ROOT / "outputs" / "v2"


def main() -> int:
    v1_path = DEMO / "snapshot_v1.json"
    if not v1_path.exists():  # first run on a v1 checkout: snapshot.json is still the v1 document
        v1 = json.loads((DEMO / "snapshot.json").read_text(encoding="utf-8"))
        if v1.get("schema") != "evenfield.snapshot/1":
            raise SystemExit("no v1 snapshot found: run scripts/verify_phase4.py first")
        shutil.copy(DEMO / "snapshot.json", v1_path)
    v1 = json.loads(v1_path.read_text(encoding="utf-8"))
    first, _ = build_snapshot_v2(v1, base="demo/")  # the plans the week figures need
    written = Registry().record_many(
        derived_items(first), run_id="derived-ui", config={"served_threshold": served_threshold()}
    )
    print(f"derived figures: {len(written)} new or changed registry entries")
    snap, files = build_snapshot_v2(v1, base="demo/")
    (DEMO / "snapshot.json").write_text(json.dumps(snap, ensure_ascii=False, default=float), encoding="utf-8")
    for name, content in files.items():
        (DEMO / name).write_text(json.dumps(content, ensure_ascii=False, default=float), encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    for lang in ("en", "ur"):
        png = render_card_v2(snap["plans"]["diesel"], files["units.geojson"], files["killas.geojson"], lang)
        (DEMO / f"card_v2_{lang}.png").write_bytes(png)
        (PROJECT_ROOT / "docs" / "assets" / f"v2_card_{lang}.png").write_bytes(png)
        (OUT / f"advisory_{lang}.txt").write_text(snap["advisory"][lang], encoding="utf-8")
        (OUT / f"advisory_{lang}.ssml").write_text(snap["ssml"][lang], encoding="utf-8")
    sizes = {p.name: round(p.stat().st_size / 1024, 1) for p in sorted(DEMO.iterdir()) if p.is_file()}
    print(json.dumps(sizes, indent=1))
    print(snap["advisory"]["en"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
