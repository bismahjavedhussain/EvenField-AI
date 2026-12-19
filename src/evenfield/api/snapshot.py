"""Field snapshot: the single JSON document behind the command centre UI (Phase 5).

``build_snapshot`` gathers everything the map, the 7-day scrubber, the HUD cards and the WhatsApp
preview need for one field and issue date, so the UI renders identically from the live API
(``GET /v1/fields/{id}/snapshot``) and from the bundled demo file (``scripts/export_frontend_snapshot.py``):

* ``patches``: every 40 m patch inside the field as a WGS84 square. Each carries depletion medians,
  stress probability and Dr/RAW per lead day for both scenarios (no irrigation vs following the
  prescription). These are the 3D-extruded columns.
* ``zones``: management-zone polygons with letters A, B, ... matching the plan; ``plans``: diesel,
  grid and solar prescriptions; ``scenarios``: zone trajectories with 90 % bands.
* ``weather``: ET₀ and rain forecast as issued for each lead day; ``sar``: the latest Sentinel-1 state
  (relative SSM and the canopy transmissivity τ², i.e. how much of the radar signal reaches the soil).
* ``imagery``: a true-colour Sentinel-2 composite of the field's chip on the last clear date before t0.
* ``model``: the Phase 3 credentials shown in the HUD (held-out skill and conformal coverage).
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import xarray as xr
from PIL import Image
from shapely import contains_xy
from shapely.geometry import Polygon, shape

from evenfield.api.schemas import PrescriptionRequest
from evenfield.core.config import PROJECT_ROOT
from evenfield.core.projection import reproject
from evenfield.engine.advisory import advisory_text
from evenfield.engine.field_forecast import field_store_cfg
from evenfield.engine.prescription_engine import exceedance_probability
from evenfield.models.tensor_store import EPOCH, FC, SC

LETTERS = "ABCDEFGH"


def _round(a: Any, nd: int = 2) -> list[float]:
    return [round(float(v), nd) for v in np.asarray(a).ravel()]


def find_stack(site_nc: Path, cache_dir: Path) -> Path | None:
    """The cached Phase 1/2 multi-sensor stack on the same 10 m grid as a site cube (matched by origin)."""
    with xr.open_dataset(site_nc, group="optical", engine="h5netcdf") as o:
        x0, y0, nx = float(o.x[0]), float(o.y[0]), o.sizes["x"]
    for f in sorted(cache_dir.glob("stack_*.nc")):
        try:
            with xr.open_dataset(f, group="optical", engine="h5netcdf") as s:
                if (
                    "x" in s.coords
                    and abs(float(s.x[0]) - x0) < 1
                    and abs(float(s.y[0]) - y0) < 1
                    and s.sizes["x"] == nx
                ):
                    return f
        except OSError:
            continue
    return None


def truecolor_png(site_nc: Path, t0: str, epsg: int, cache_dir: Path) -> tuple[bytes, list[float], str] | None:
    """PNG of the last clear (>= 80 % valid) Sentinel-2 scene up to t0, 2-98 % stretched, with WGS84 bounds."""
    stack = find_stack(site_nc, cache_dir)
    if stack is None:
        return None
    with xr.open_dataset(stack, group="optical", engine="h5netcdf") as s:
        times = pd.DatetimeIndex(s.time.values)
        ok = (times <= pd.Timestamp(t0) + pd.Timedelta(days=1)) & (s["clear_fraction"].values >= 0.8)
        if not ok.any():
            return None
        i = int(np.where(ok)[0][-1])
        rgb = np.stack([s[b].values[i] for b in ("B04", "B03", "B02")], axis=-1).astype(np.float32)
        xs, ys = s.x.values, s.y.values
        date = times[i].date().isoformat()
    finite = np.isfinite(rgb).all(-1)
    lo, hi = np.nanpercentile(rgb[finite], 2), np.nanpercentile(rgb[finite], 98)
    img = np.clip((rgb - lo) / max(hi - lo, 1e-6), 0, 1) ** (1 / 1.2)
    img = np.where(finite[..., None], img, 0)
    buf = io.BytesIO()
    Image.fromarray((img * 255).astype(np.uint8)).save(buf, format="PNG", optimize=True)
    half = (xs[1] - xs[0]) / 2
    box_utm = Polygon(
        [
            (xs[0] - half, ys[-1] - half),
            (xs[-1] + half, ys[-1] - half),
            (xs[-1] + half, ys[0] + half),
            (xs[0] - half, ys[0] + half),
        ]
    )
    w, s_, e, n = reproject(box_utm, epsg, 4326).bounds
    return buf.getvalue(), [w, s_, e, n], date


def model_credentials() -> dict[str, Any]:
    """Held-out Phase 3 metrics of the deployed model (test districts never seen in training)."""
    out: dict[str, Any] = {"name": "ST-FusionNet (physics-informed)", "test_districts": ["Hafizabad", "Sanghar"]}
    m = PROJECT_ROOT / "outputs" / "phase3" / "metrics_spatial_seed0.json"
    if m.exists():
        v = json.loads(m.read_text(encoding="utf-8"))["variants"].get("pi_fusion", {})
        s = v.get("summary", {})
        out.update(
            {
                "parameters": v.get("parameters"),
                "ssm_skill_vs_persistence": s.get("ssm_skill"),
                "ssm_rmse": s.get("ssm_rmse"),
                "coverage90": {"ssm": s.get("ssm_cov90"), "ndmi": s.get("ndmi_cov90"), "dr": s.get("dr_cov90")},
                "water_balance_residual_mm": s.get("abs_residual_mm"),
                "wcm": v.get("wcm"),
            }
        )
    c = PROJECT_ROOT / "data" / "phase3" / "runs" / "spatial_seed0" / "crossfit" / "metrics.json"
    if c.exists():  # the deployed ensemble (4 fold models) with cross-conformal calibration over 8 districts
        cc = json.loads(c.read_text(encoding="utf-8"))
        out["cross_conformal_coverage90"] = {
            t: cc["targets"][t]["intervals"]["0.9"]["cqr"]["coverage"] for t in cc["targets"]
        }
        out["ssm_skill_vs_persistence"] = cc["targets"]["ssm"]["skill_vs_persistence"]
        out["ssm_rmse"] = cc["targets"]["ssm"]["point"]["rmse"]
        out["name"] = "ST-FusionNet ensemble (4 fold models, physics-informed)"
    return out


def build_snapshot(
    service: Any, field_id: str, t0: str | None = None, energy: str = "diesel", image_url: str | None = None
) -> tuple[dict[str, Any], bytes | None]:
    """Snapshot dict plus the true-colour PNG bytes (served or written by the caller)."""
    rec = service.get(field_id)
    aoi = service.aoi(field_id)
    fc, zones = service.load(field_id, t0)

    plans, base_scen, pres_q, chosen = {}, None, None, None
    for e in ("diesel", "grid", "solar"):
        plan, scen = service.prescription(field_id, PrescriptionRequest(pump={"energy": e}))
        plans[e] = plan.to_dict()
        if e == energy:
            base_scen, pres_q, chosen = scen, service.last_prescription_q, plan
    # zones with the same lettering as the plan (sorted by zone id)
    feats = sorted(zones.get("features", []), key=lambda f: str(f["properties"].get("zone_id")))
    zone_fc = {"type": "FeatureCollection", "features": []}
    for i, f in enumerate(feats):
        zone_fc["features"].append(
            {
                "type": "Feature",
                "geometry": f["geometry"],
                "properties": {
                    "zone_id": str(f["properties"].get("zone_id")),
                    "label": LETTERS[i % 8],
                    "area_acres": f["properties"].get("area_acres"),
                },
            }
        )

    # per-patch cells (WGS84 squares) with both scenarios
    tr = fc.patch_transform
    zone_geoms = [
        (zf["properties"]["zone_id"], reproject(shape(zf["geometry"]), 4326, fc.utm_epsg)) for zf in zone_fc["features"]
    ]
    scen_q = {"no_irrigation": fc.dr_q["no_irrigation"]}
    if pres_q is not None:
        scen_q["prescription"] = pres_q
    patches = []
    for r, c in zip(*np.where(fc.in_field), strict=True):
        corners = [tr @ (c, r), tr @ (c + 1, r), tr @ (c + 1, r + 1), tr @ (c, r + 1)]
        poly = reproject(Polygon(corners), fc.utm_epsg, 4326)
        cx, cy = tr @ (c + 0.5, r + 0.5)
        zid = next((z for z, g in zone_geoms if contains_xy(g, cx, cy)), None)
        raw = float(fc.raw[r, c])
        cell: dict[str, Any] = {
            "id": f"{r}-{c}",
            "poly": [list(map(lambda v: round(v, 7), xy)) for xy in poly.exterior.coords],
            "zone": zid,
            "taw": round(float(fc.taw[r, c]), 1),
            "raw": round(raw, 1),
            "dr0": round(float(fc.dr0[r, c]), 1),
            "scen": {},
        }
        for name, q in scen_q.items():
            med = q[:, r, c, 3]
            cell["scen"][name] = {
                "dr": _round(med, 1),
                "ratio": _round(med / max(raw, 1e-3), 3),
                "p": [round(exceedance_probability(q[li, r, c], raw), 3) for li in range(q.shape[0])],
            }
        patches.append(cell)

    # weather as issued and the latest SAR state, from the field tensors (absent for stub forecasters)
    work_dir = getattr(service.forecaster, "work_dir", service.data_dir / "fields")
    cfg = field_store_cfg(work_dir, field_id)
    weather: dict[str, Any] = {}
    sar: dict[str, Any] = {}
    npz = cfg.tensor_dir / f"{field_id}.npz"
    if npz.exists():
        tz = np.load(npz)
        day0 = int(tz["day_t"][0])
        t0_day = (pd.Timestamp(fc.t0) - EPOCH).days
        rows = [t0_day + lead - day0 for lead in range(1, len(fc.lead_dates) + 1)]
        weather = {
            "et0_mm": [round(float(tz["forecast"][r, i, FC["et0_fc"]]), 2) for i, r in enumerate(rows)],
            "rain_mm": [round(float(tz["forecast"][r, i, FC["precip_fc"]]), 1) for i, r in enumerate(rows)],
            "source": "ECMWF IFS 0.25° as issued (Open-Meteo Previous Runs API)",
        }
        mask = fc.in_field
        sar_t = tz["sar_t"]
        k = np.where(sar_t < t0_day + 1)[0]
        if len(k):
            j = int(k[-1])
            cube = tz["sar"][j].astype(np.float32)
            sar = {
                "date": (EPOCH + pd.Timedelta(days=float(sar_t[j]))).date().isoformat(),
                "ssm": round(float(np.nanmean(cube[..., SC["ssm"]][mask])), 3),
                "tau2": round(float(np.nanmean(cube[..., SC["tau2"]][mask])), 3),
                "vv_db": round(float(np.nanmean(cube[..., SC["vv_db"]][mask])), 2),
                "ssm_forecast_median": _round(np.nanmean(fc.ssm_q[:, mask, 3], axis=1), 3),
                "ssm_forecast_p05": _round(np.nanmean(fc.ssm_q[:, mask, 0], axis=1), 3),
                "ssm_forecast_p95": _round(np.nanmean(fc.ssm_q[:, mask, 6], axis=1), 3),
            }

    site_nc = cfg.sites_dir / f"{field_id}.nc"
    tc = truecolor_png(site_nc, fc.t0, fc.utm_epsg, PROJECT_ROOT / "data" / "cache") if site_nc.exists() else None
    png, imagery = None, None
    if tc is not None:
        png, bounds, date = tc
        imagery = {
            "url": image_url or f"/v1/fields/{field_id}/truecolor.png",
            "bounds": _round(bounds, 7),
            "date": date,
            "attribution": f"Contains modified Copernicus Sentinel data {date[:4]}",
        }
    lon, lat = aoi.centroid_lonlat
    snap = {
        "schema": "evenfield.snapshot/1",
        "field": {
            "id": field_id,
            "name": rec["name"],
            "district": rec["district"],
            "crop": rec["crop"],
            "area_acres": rec["area_acres"],
            "center": [round(lon, 6), round(lat, 6)],
            "boundary": rec["boundary"],
            "t0": fc.t0,
            "lead_dates": fc.lead_dates,
        },
        "patches": patches,
        "zones": zone_fc,
        "plans": plans,
        "scenarios": base_scen,
        "weather": weather,
        "sar": sar,
        "imagery": imagery,
        "advisory": {"en": advisory_text(chosen, "en"), "ur": advisory_text(chosen, "ur")}
        if chosen is not None
        else {},
        "advisory_energy": energy,
        "model": model_credentials(),
        "basemap": {
            "tiles": "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg",
            "attribution": "EOxCloudless https://cloudless.eox.at by EOX IT Services GmbH (Contains modified Copernicus "
            "Sentinel data 2024), CC BY-NC-SA 4.0",
        },
        "attribution": "Contains modified Copernicus Sentinel data 2023–2026 · S1 RTC: Microsoft Planetary Computer/Catalyst "
        "CC BY 4.0 · Weather: Open-Meteo.com (CC BY 4.0; ECMWF IFS)",
    }
    return snap, png
