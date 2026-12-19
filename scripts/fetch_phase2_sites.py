"""Fetch and cache Sentinel-2 + Sentinel-1 stacks for every Phase 2 site (parallel, resumable).

    python scripts/fetch_phase2_sites.py --workers 3

Each site's stack is cached under data/cache/, so reruns skip finished sites. Failures are logged
and reported at the end; they never abort the batch.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from evenfield.core.config import PROJECT_ROOT


def _fetch_one(feature: dict) -> tuple[str, str, float]:
    from evenfield.core.geometry import FieldAOI
    from evenfield.ingestion.dataset_config import DATASET_END, PHASE2_FETCH_CONFIG
    from evenfield.ingestion.multisensor_fetcher import MultiSensorFetcher

    t0 = time.perf_counter()
    sid = feature["properties"]["site_id"]
    try:
        aoi = FieldAOI.from_geojson(feature, name=sid)
        stack = MultiSensorFetcher(config=PHASE2_FETCH_CONFIG).fetch(aoi, DATASET_END)
        tracks = sorted(stack.provenance["s1"]["tracks"])
        msg = f"ok: S2 {stack.optical.sizes['time']} days, S1 {stack.sar.sizes['time']} acq on tracks {tracks}"
    except Exception as exc:
        msg = f"FAILED: {type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}"
    return sid, msg, time.perf_counter() - t0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sites", type=Path, default=PROJECT_ROOT / "configs" / "sites" / "phase2_sites.geojson")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    feats = json.loads(args.sites.read_text(encoding="utf-8"))["features"]
    print(f"fetching {len(feats)} sites with {args.workers} workers", flush=True)
    failures = 0
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(_fetch_one, f) for f in feats]
        for fut in as_completed(futures):
            sid, msg, dt = fut.result()
            failures += msg.startswith("FAILED")
            print(f"[{time.strftime('%H:%M:%S')}] {sid}: {msg} ({dt:.0f} s)", flush=True)
    print(f"done: {len(feats) - failures} ok, {failures} failed", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
