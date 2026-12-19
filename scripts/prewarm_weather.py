"""Pre-warm Open-Meteo caches for Phase 2, politely: probe capacity, back off on throttling, resume from cache.

Archived forecasts are fetched per district and archive weather per site, strictly one request at a time.
On HTTP 429 the script waits (default 5 min) and retries, so the per-IP concurrency throttle can clear.
"""

from __future__ import annotations

import argparse
import json
import time

import httpx
import pandas as pd

from evenfield.core.config import PROJECT_ROOT
from evenfield.ingestion.dataset_config import CALIBRATION_START, DATASET_END, DATASET_START
from evenfield.ingestion.weather import FAO56_DAILY_VARIABLES, OpenMeteoProvider

PROBE = (
    "https://archive-api.open-meteo.com/v1/archive",
    {
        "latitude": 31.2,
        "longitude": 73.4,
        "start_date": "2025-01-01",
        "end_date": "2025-01-02",
        "daily": "precipitation_sum",
    },
)


def wait_for_capacity(pause_s: float, max_wait_s: float) -> None:
    waited = 0.0
    while True:
        status = httpx.get(PROBE[0], params=PROBE[1], timeout=60).status_code
        if status != 429:
            return
        if waited >= max_wait_s:
            raise RuntimeError("Open-Meteo still throttling after waiting; try again later")
        print(f"  throttled (429); waiting {pause_s:.0f} s", flush=True)
        time.sleep(pause_s)
        waited += pause_s


def patient(call, pause_s: float, max_wait_s: float):
    while True:
        wait_for_capacity(pause_s, max_wait_s)
        try:
            return call()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 429:
                raise
            print("  429 during fetch; backing off", flush=True)
            time.sleep(pause_s)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--initial-cooldown", type=float, default=0.0)
    ap.add_argument("--pause", type=float, default=300.0)
    ap.add_argument("--max-wait", type=float, default=5400.0)
    args = ap.parse_args()
    if args.initial_cooldown:
        time.sleep(args.initial_cooldown)
    w = OpenMeteoProvider()
    sites = json.loads((PROJECT_ROOT / "configs" / "sites" / "phase2_sites.geojson").read_text(encoding="utf-8"))[
        "features"
    ]
    df = pd.DataFrame([f["properties"] for f in sites])
    t = time.perf_counter()
    for d, g in df.groupby("district"):
        fc = patient(
            lambda g=g: w.forecast_leads(
                float(g.lat.mean()),
                float(g.lon.mean()),
                (DATASET_START - pd.Timedelta(days=60)).date(),
                DATASET_END.date(),
                7,
            ),
            args.pause,
            args.max_wait,
        )
        cov = fc.xs("tmax", axis=1, level="variable").notna().mean()
        print(
            f"forecast {d:18s} rows {len(fc)} coverage lead1 {cov[1]:.1%} lead7 {cov[7]:.1%} ({time.perf_counter() - t:.0f} s)",
            flush=True,
        )
    for r in df.itertuples():
        patient(
            lambda r=r: w.daily(r.lat, r.lon, CALIBRATION_START.date(), DATASET_END.date(), FAO56_DAILY_VARIABLES),
            args.pause,
            args.max_wait,
        )
    print(f"archive daily cached for {len(df)} sites; total {time.perf_counter() - t:.0f} s", flush=True)


if __name__ == "__main__":
    main()
