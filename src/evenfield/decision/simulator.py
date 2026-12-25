"""FAO-56 dual-Kc simulator for v2 decisions, driven by a field's own daily inputs.

The inputs are exactly those of the v1 reanalysis, taken from the field's Phase 2 site cube:
* per patch: effective cover fc and basal Kcb from as-of NDVI (density coefficient method), and crop codes,
  which give per-day crop parameters and seasons;
* per site: FAO-56 Penman-Monteith ET0, rain, u2 and RHmin;
* the soil hydraulics of the site's SoilGrids texture (FAO-56 Table 19 midpoints), from the field tensors;
* the radar-detected wetting events.

The cube also stores the reanalysis itself (``dr_det``, ``taw``), so any day's root depth is recovered
exactly as Zr = TAW / (1000 (theta_FC - theta_WP)). :func:`replay_detected` re-runs the reanalysis from a
mid-record state and must reproduce ``dr_det``; that is the simulator's consistency test.
:func:`rollout` runs one horizon for many elements (patch x sample), with per-element initial state,
weather, TAW scale, depletion fraction p and planned net irrigation (FAO-56 Eq. 85 I).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

from evenfield.ingestion.dataset_builder import CROPS_BY_CODE, SEASONS
from evenfield.ingestion.soil import FAO56_TABLE19, USDA_TO_TABLE19, usda_texture_class
from evenfield.models.channels import EPOCH
from evenfield.physics.crop_typing import CROP_CODES, season_of
from evenfield.physics.fao56_evapotranspiration import (
    CropParams,
    SoilHydraulics,
    WaterBalance,
    canopy_height,
    crop_parameter_arrays,
    dual_kc_water_balance,
    gravitational_water_per_m,
)

STATIC = ("theta_fc", "theta_wp", "taw_mm_per_m", "rew_mm", "tew_mm", "sand", "silt", "clay", "lat", "lon")
CALENDAR_KEYS = ("line_mm",)  # per-day parameters a planner knows ahead (a paddy's flooded stages), not persisted


@dataclass
class FieldInputs:
    """Daily inputs of one site for P patches (flat indices into its patch grid)."""

    days: pd.DatetimeIndex
    patch_index: np.ndarray  # (P,) flat index into the (ny, nx) patch grid
    grid_shape: tuple[int, int]
    et0: np.ndarray  # (D,)
    precip: np.ndarray
    u2: np.ndarray
    rh_min: np.ndarray
    kcb: np.ndarray  # (D, P)
    fc: np.ndarray
    h: np.ndarray
    params: dict[str, np.ndarray]  # (D, P) crop parameters per day
    season_id: np.ndarray  # (D, P)
    soil: SoilHydraulics
    texture: str  # FAO-56 Table 19 class
    events: np.ndarray  # (D, P) bool radar-detected wetting
    ponded: np.ndarray  # (D, P) bool
    dr_det: np.ndarray  # (D, P) reanalysis depletion, end of day (mm)
    taw_det: np.ndarray  # (D, P) reanalysis TAW (mm)

    @property
    def n_patch(self) -> int:
        return len(self.patch_index)

    def day_index(self, day: str | pd.Timestamp) -> int:
        i = self.days.get_indexer([pd.Timestamp(day)])[0]
        if i < 0:
            raise KeyError(f"{day} not in the field record ({self.days[0].date()} to {self.days[-1].date()})")
        return int(i)

    def zr_from_taw(self, taw_mm: np.ndarray) -> np.ndarray:
        return np.asarray(taw_mm, float) / self.soil.taw_per_m

    @property
    def is_paddy(self) -> bool:
        return "paddy" in self.params and bool((self.params["paddy"] > 0.5).any())

    def paddy_mask(self, t: int) -> np.ndarray:
        """(P,) bool: the patches managed as a flooded paddy on row t."""
        if "paddy" not in self.params:
            return np.zeros(self.n_patch, dtype=bool)
        return self.params["paddy"][t] > 0.5

    def state_cap(self, t: int, scale: np.ndarray | float = 1.0) -> np.ndarray:
        """The largest depletion the balance allows on row t: the reanalysis TAW, or on a paddy the full pond, the
        water above field capacity and the soil's TAW over the same root depth (docs/crops/DECISIONS.md C10)."""
        cap = self.taw_det[t] * scale
        if not self.is_paddy:
            return cap
        pad = self.paddy_mask(t)
        zr = self.zr_from_taw(self.taw_det[t])
        paddy_cap = self.params["pond_mm"][t] + (self.params["gs_per_m"][t] + self.soil.taw_per_m) * zr * scale
        return np.where(pad, paddy_cap, cap)

    def subset(self, patch_mask: np.ndarray) -> FieldInputs:
        """Restrict to the patches where ``patch_mask`` (P,) is true."""
        m = np.asarray(patch_mask, dtype=bool)
        per_patch = {k: getattr(self, k)[:, m] for k in ("kcb", "fc", "h", "season_id", "events", "ponded", "dr_det")}
        per_patch["taw_det"] = self.taw_det[:, m]
        return replace(
            self, patch_index=self.patch_index[m], params={k: v[:, m] for k, v in self.params.items()}, **per_patch
        )


def soil_from_static(static: np.ndarray) -> tuple[SoilHydraulics, str]:
    s = dict(zip(STATIC, np.asarray(static, dtype=float), strict=True))
    usda = usda_texture_class(s["sand"], s["silt"], s["clay"])
    return SoilHydraulics(usda, s["theta_fc"], s["theta_wp"], s["rew_mm"], s["tew_mm"]), USDA_TO_TABLE19[usda]


def season_ids(days: pd.DatetimeIndex, codes: np.ndarray) -> np.ndarray:
    """Season index per day and patch, as the Phase 2 builder assigns it (Kharif crops kept into Oct-Nov)."""
    season_index = {k: i for i, k in enumerate(SEASONS)}
    keys = [season_of(d) for d in days]
    sid = np.repeat(np.array([season_index.get(k, -1) for k in keys])[:, None], codes.shape[1], axis=1)
    kharif_codes = [CROP_CODES["cotton"], CROP_CODES["rice"], CROP_CODES["maize"]]
    for kind, yr in SEASONS:
        if kind != "kharif":
            continue
        late = (days >= pd.Timestamp(f"{yr}-10-01")) & (days <= pd.Timestamp(f"{yr}-11-30"))
        july = (days >= pd.Timestamp(f"{yr}-07-01")) & (days <= pd.Timestamp(f"{yr}-08-31"))
        if not july.any() or not late.any():
            continue
        kh = codes[july][len(codes[july]) // 2]  # the Kharif label of each patch
        still = np.isin(kh, kharif_codes)
        sid[np.ix_(late, still)] = season_index[(kind, yr)]
    return sid


def load_field_inputs(site_nc: Path, tensors_npz: Path) -> FieldInputs:
    """All patches of a site cube (Phase 2 builder output) with the soil from its tensors."""
    with h5py.File(site_nc, "r") as f:
        dp, ds = f["daily_patch"], f["daily_site"]
        day_raw = dp["day"][:]
        units = dp["day"].attrs.get("units", b"days since 1970-01-01")
        units = units.decode() if isinstance(units, bytes) else str(units)
        origin = pd.Timestamp(units.split("since")[1].strip()) if "since" in units else pd.Timestamp("1970-01-01")
        days = pd.DatetimeIndex(origin + pd.to_timedelta(day_raw, unit="D"))

        def grid(name: str) -> np.ndarray:
            a = dp[name][:].astype(np.float64)
            return a.reshape(a.shape[0], -1)

        ny, nx = dp["kcb"].shape[1:]
        kcb, fc = grid("kcb"), grid("fc")
        codes = dp["crop_code"][:].reshape(len(days), -1).astype(np.int8)
        events = dp["irr_event"][:].reshape(len(days), -1).astype(bool)
        ponded = dp["ponded"][:].reshape(len(days), -1).astype(bool)
        dr_det, taw_det = grid("dr_det"), grid("taw")
        met = {k: ds[k][:].astype(np.float64) for k in ("et0", "precip", "u2", "rh_min")}
    soil, texture = soil_from_static(np.load(tensors_npz)["static"])
    params = crop_parameter_arrays(codes, CROPS_BY_CODE)
    return FieldInputs(
        days=days,
        patch_index=np.arange(ny * nx),
        grid_shape=(int(ny), int(nx)),
        et0=met["et0"],
        precip=met["precip"],
        u2=met["u2"],
        rh_min=met["rh_min"],
        kcb=kcb,
        fc=fc,
        h=canopy_height(fc, params["h_max_m"]),
        params=params,
        season_id=season_ids(days, codes),
        soil=soil,
        texture=texture,
        events=events,
        ponded=ponded,
        dr_det=dr_det,
        taw_det=taw_det,
    )


def with_crop(
    inp: FieldInputs,
    crop: CropParams,
    start: str | pd.Timestamp,
    end: str | pd.Timestamp,
    season_value: int,
    paddy: dict[str, float] | None = None,
) -> FieldInputs:
    """Every patch carries the farm's own crop from ``start`` to ``end`` (inclusive): its FAO-56 parameters and canopy
    height, its root zone (the record's TAW follows it), one crop season (so the root zone is not reset at the
    Kharif-Rabi boundary of 1 October), and on a paddy
    the paddy keys of the balance (``pond_mm``, ``sp_mm`` and ``pan_m``; the line is FAO-56's). Outside the window nothing
    changes. Used where the crop map cannot say: inside a bunded paddy every patch is flooded together
    (docs/crops/DECISIONS.md C10, C13)."""
    rows = (inp.days >= pd.Timestamp(start)) & (inp.days <= pd.Timestamp(end))
    params = {k: v.copy() for k, v in inp.params.items()}
    for k in ("zr_min_m", "zr_max_m", "kcb_ini", "kcb_mid", "p_table", "kc_min", "h_max_m", "kcb_end"):
        params[k][rows] = getattr(crop, k)
    h = inp.h.copy()
    h[rows] = canopy_height(inp.fc[rows], crop.h_max_m)
    sid = inp.season_id.copy()
    sid[rows] = season_value
    # the root zone the balance grows for this crop (its running maximum from the canopy over the season), so that the
    # planners' rollouts, which start from the record's TAW, see the same root zone as the field
    kb = np.where(np.isfinite(inp.kcb[rows]), inp.kcb[rows], crop.kc_min)
    prog = np.clip((kb - crop.kcb_ini) / max(crop.kcb_mid - crop.kcb_ini, 1e-6), 0.0, 1.0)
    taw_det = inp.taw_det.copy()
    taw_det[rows] = inp.soil.taw_per_m * np.maximum.accumulate(crop.zr_min_m + prog * (crop.zr_max_m - crop.zr_min_m))
    if paddy is not None:
        shape = params["p_table"].shape
        params["paddy"] = np.zeros(shape)
        params["paddy"][rows] = 1.0
        for k in ("pond_mm", "sp_mm", "pan_m"):
            params[k] = np.zeros(shape)
            params[k][rows] = float(paddy[k])
        params["gs_per_m"] = np.full(shape, gravitational_water_per_m(inp.soil))
        params["line_mm"] = np.full(shape, np.nan)
    return replace(inp, params=params, h=h, season_id=sid, taw_det=taw_det)


def with_line(inp: FieldInputs, line_mm: np.ndarray) -> FieldInputs:
    """A planner's view of a paddy: its own stress line ((D, P), mm below a full pond; NaN keeps FAO-56's)."""
    params = dict(inp.params)
    params["line_mm"] = np.asarray(line_mm, dtype=float)
    return replace(inp, params=params)


def replay_detected(inp: FieldInputs, start: int, end: int, spin_up: int = 30) -> WaterBalance:
    """Re-run the reanalysis (radar-detected events at 75 mm) over days [start, end), from the stored state
    ``spin_up`` days before ``start``. The surface layer is not stored, so it starts at REW and converges."""
    s0 = max(start - spin_up, 1)
    sl = slice(s0, end)
    wb = dual_kc_water_balance(
        inp.days[sl],
        inp.et0[sl],
        inp.precip[sl],
        inp.kcb[sl],
        inp.fc[sl],
        inp.h[sl],
        None,
        inp.soil,
        inp.u2[sl],
        inp.rh_min[sl],
        irrigation_events=inp.events[sl],
        scenario="detected",
        param_arrays={k: v[sl] for k, v in inp.params.items()},
        ponded=inp.ponded[sl],
        season_id=inp.season_id[sl],
        dr_initial=inp.dr_det[s0 - 1],
        zr_initial=inp.zr_from_taw(inp.taw_det[s0 - 1]),
    )
    k = start - s0
    return WaterBalance(
        wb.days[k:],
        wb.dr[k:],
        wb.ks[k:],
        wb.etc_adj[k:],
        wb.etc_pot[k:],
        wb.evaporation[k:],
        wb.transpiration[k:],
        wb.deep_percolation[k:],
        wb.irrigation[k:],
        wb.taw[k:],
        wb.raw[k:],
        wb.kcb[k:],
        wb.ke[k:],
        wb.scenario,
        wb.meta,
        wb.dr[k - 1] if k > 0 else wb.dr_initial,
        wb.rezone[k:],
    )


def surface_state(inp: FieldInputs, day: int, spin_up: int = 30) -> np.ndarray:
    """Surface-layer depletion De at the end of ``day`` under the reanalysis (for starting rollouts)."""
    wb = replay_detected(inp, day, day + 1, spin_up)
    return np.asarray(wb.meta["de_final"])


@dataclass
class RolloutInputs:
    """Per-element arrays for one horizon of H days, elements ordered sample-major (e = s * P + p)."""

    et0: np.ndarray  # (H, N)
    precip: np.ndarray  # (H, N)
    irrigation_net_mm: np.ndarray  # (H, N)
    dr0: np.ndarray  # (N,)
    de0: np.ndarray  # (N,)
    zr0: np.ndarray  # (N,)
    taw_scale: np.ndarray  # (N,)
    p_table: np.ndarray | None  # (N,) or None for the crop table value


def tile_patches(a: np.ndarray, n_samples: int) -> np.ndarray:
    """(H, P) patch arrays -> (H, S * P); (P,) -> (S * P,)."""
    return np.tile(a, (1, n_samples)) if a.ndim == 2 else np.tile(a, n_samples)


def repeat_samples(a: np.ndarray, n_patch: int) -> np.ndarray:
    """(H, S) sample arrays -> (H, S * P); (S,) -> (S * P,)."""
    return np.repeat(a, n_patch, axis=-1)


def rollout(inp: FieldInputs, t0: int, ri: RolloutInputs, n_samples: int, canopy: str = "persist") -> WaterBalance:
    """Run days t0+1 .. t0+H for N = n_samples x P elements.

    ``canopy`` is "persist" for the planner's view (Kcb, fc, height, u2 and RHmin held at day t0, the
    information available when the plan is made) or "actual" for the truth (the field's own daily values).
    """
    n_h = ri.et0.shape[0]
    days = inp.days[t0 + 1 : t0 + 1 + n_h]
    if canopy == "actual":
        rows = slice(t0 + 1, t0 + 1 + n_h)
        kcb, fc, h = inp.kcb[rows], inp.fc[rows], inp.h[rows]
        u2, rh = inp.u2[rows], inp.rh_min[rows]
        params = {k: v[rows] for k, v in inp.params.items()}
        sid = inp.season_id[rows]
    else:
        rep = np.repeat(np.arange(1), n_h)  # helper for broadcasting row t0 over the horizon
        kcb, fc, h = (np.repeat(x[t0][None], n_h, axis=0) for x in (inp.kcb, inp.fc, inp.h))
        u2, rh = np.full(n_h, inp.u2[t0]), np.full(n_h, inp.rh_min[t0])
        params = {k: np.repeat(v[t0][None], n_h, axis=0) for k, v in inp.params.items()}
        rows = slice(t0 + 1, t0 + 1 + n_h)
        for k in CALENDAR_KEYS:  # a management calendar is known ahead, not observed: its own days
            if k in inp.params and inp.params[k][rows].shape[0] == n_h:
                params[k] = inp.params[k][rows]
        sid = np.repeat(inp.season_id[t0][None], n_h, axis=0)
        del rep
    params = {k: tile_patches(v, n_samples) for k, v in params.items()}
    if ri.p_table is not None:
        params["p_table"] = np.broadcast_to(ri.p_table, params["p_table"].shape).copy()
    return dual_kc_water_balance(
        days,
        ri.et0,
        ri.precip,
        tile_patches(kcb, n_samples),
        tile_patches(fc, n_samples),
        tile_patches(h, n_samples),
        None,
        inp.soil,
        u2,
        rh,
        scenario="planned",
        irrigation_mm=ri.irrigation_net_mm,
        param_arrays=params,
        season_id=tile_patches(sid, n_samples),
        dr_initial=ri.dr0,
        de_initial=ri.de0,
        zr_initial=ri.zr0,
        taw_scale=ri.taw_scale,
    )


# FAO-56 Table 19, column (theta_FC - theta_WP) in m3/m3 (Allen et al. 1998, ch. 7: x0490e0c.htm).
# Drawing theta_FC and theta_WP independently would ignore that they rise together in finer soils.
TABLE19_TAW_RANGE: dict[str, tuple[float, float]] = {
    "sand": (0.05, 0.11),
    "loamy sand": (0.06, 0.12),
    "sandy loam": (0.11, 0.15),
    "loam": (0.13, 0.18),
    "silt loam": (0.13, 0.19),
    "silt": (0.16, 0.20),
    "silt clay loam": (0.13, 0.18),
    "silty clay": (0.13, 0.19),
    "clay": (0.12, 0.20),
}


def taw_scale_prior(texture: str, n: int, rng: np.random.Generator) -> np.ndarray:
    """(n,) farm-level TAW multipliers, centred on the reanalysis soil (scale 1).

    The relative half-width is that of the texture's FAO-56 Table 19 (theta_FC - theta_WP) range: for loam,
    0.13-0.18 m3/m3, about +/- 16 %. Centring on 1 keeps the prior consistent with the depletion the model
    learned from the reanalysis.
    """
    lo, hi = TABLE19_TAW_RANGE.get(texture, (0.13, 0.18))
    half = (hi - lo) / (hi + lo)
    return rng.uniform(1.0 - half, 1.0 + half, n)


assert set(TABLE19_TAW_RANGE) == set(FAO56_TABLE19)


def day_of(inp: FieldInputs, t: int) -> int:
    """Days since the tensor-store epoch for row t (the index the model tensors use)."""
    return int((inp.days[t] - EPOCH).days)
