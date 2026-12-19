"""Patch-level tensor store and on-GPU batch gathering for the Phase 3 models.

The Phase 2 site cubes (``data/phase2/sites/<site>.nc``) keep optical and SAR layers at 10 m and the
FAO-56 trajectories at 40 m patches. Training reads millions of overlapping (site, t0, chip)
windows, so this module

1. converts every cube once into compact patch-level arrays (``data/phase3/tensors/<site>.npz``).
   Everything sits on the 40 m daily-patch grid of Phase 2: 10 m layers are averaged over the same
   4 x 4 pixel blocks (σ⁰ in linear power, then back to dB) and the 1.28 km interior is cut to
   32 x 32 patches;
2. loads all sites into a few concatenated GPU tensors (about 30 MB per site in float16);
3. precomputes causal history tables, so a batch is gathered with pure tensor indexing.

Causality follows the Phase 2 contract: the information cutoff is the end of (UTC) day t0.
Histories hold acquisitions with day <= t0, forecasts for day t0 + L come from runs issued L days
earlier, and targets are acquisitions with t0 < day <= t0 + 7. ``audit_batch`` re-checks this on
gathered tensors.
"""

from __future__ import annotations

import json
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
import xarray as xr

from evenfield.core.config import PROJECT_ROOT
from evenfield.core.logging import get_logger

log = get_logger(__name__)

EPOCH = pd.Timestamp("2023-01-01")  # float32 day offsets from here keep sub-minute precision

OPT_CHANNELS = ("ndvi", "ndmi", "ndre", "msavi2", "ndmi_resid", "valid_frac")
SAR_CHANNELS = ("vv_db", "vh_db", "ssm", "tau2", "soil40_db", "valid_frac")
DAILY_CHANNELS = (
    "ndvi_asof",
    "fc",
    "kcb",
    "dr_det",
    "ks_det",
    "etc_det",
    "dp_det",
    "irr_det",
    "taw",
    "irr_event",
    "ponded",
    "dr_rain",
    "ks_rain",
    "etc_rain",
    "rezone_det",
)
WEATHER_CHANNELS = ("et0", "et0_open_meteo", "vpd", "precip", "u2", "rh_min", "tmax", "tmin")
FORECAST_CHANNELS = ("et0_fc", "vpd_fc", "precip_fc", "tmax_fc", "tmin_fc")
STATIC_CHANNELS = ("theta_fc", "theta_wp", "taw_mm_per_m", "rew_mm", "tew_mm", "sand", "silt", "clay", "lat", "lon")

OC = {c: i for i, c in enumerate(OPT_CHANNELS)}
SC = {c: i for i, c in enumerate(SAR_CHANNELS)}
DC = {c: i for i, c in enumerate(DAILY_CHANNELS)}
WC = {c: i for i, c in enumerate(WEATHER_CHANNELS)}
FC = {c: i for i, c in enumerate(FORECAST_CHANNELS)}


@dataclass(frozen=True)
class StoreConfig:
    sites_dir: Path = PROJECT_ROOT / "data" / "phase2" / "sites"
    manifest: Path = PROJECT_ROOT / "data" / "phase2" / "manifest.json"
    out_dir: Path = PROJECT_ROOT / "data" / "phase3"
    patch_px: int = 4
    interior_patches: int = 32
    chip_patches: int = 8
    history_days: int = 60
    daily_hist_days: int = 21
    lead_days: int = 7
    max_opt: int = 24
    max_sar: int = 24
    min_hist_clear: float = 0.05  # optical dates with (almost) no clear pixel never enter a history
    min_clear_target: float = 0.3  # Phase 2 ``min_clear_for_residual``: NDMI-residual targets need a usable scene
    min_valid_frac: float = 0.5  # an optical patch token needs at least half its pixels clear

    @property
    def tensor_dir(self) -> Path:
        return self.out_dir / "tensors"


# =============================================================================== per-site conversion
def _epoch_days(times: np.ndarray) -> np.ndarray:
    return ((pd.DatetimeIndex(times) - EPOCH) / pd.Timedelta(days=1)).to_numpy(dtype=np.float64)


def _day_of_year(epoch_days: np.ndarray) -> np.ndarray:
    ts = EPOCH + pd.to_timedelta(np.asarray(epoch_days, dtype=np.float64), unit="D")
    return (ts.dayofyear.to_numpy() - 1 + (ts.hour.to_numpy() / 24.0)).astype(np.float32)


def _block_nanmean(a: np.ndarray, r0: int, c0: int, n: int, p: int) -> np.ndarray:
    """NaN-mean of (T, Y, X) over p x p blocks of the n x n patch window starting at pixel (r0, c0)."""
    sub = a[:, r0 : r0 + n * p, c0 : c0 + n * p].astype(np.float32)
    t = sub.shape[0]
    blocks = sub.reshape(t, n, p, n, p)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmean(blocks, axis=(2, 4))


def _block_fraction(mask: np.ndarray, r0: int, c0: int, n: int, p: int) -> np.ndarray:
    sub = mask[:, r0 : r0 + n * p, c0 : c0 + n * p].astype(np.float32)
    return sub.reshape(sub.shape[0], n, p, n, p).mean(axis=(2, 4))


def interior_patch_origin(chip_mask: np.ndarray, p: int) -> tuple[int, int]:
    """Patch-grid origin of the site interior. Phase 2 cut chips at ``r0 // p`` on the same grid."""
    rows = np.where(chip_mask.any(axis=1))[0]
    cols = np.where(chip_mask.any(axis=0))[0]
    return int(rows[0]) // p, int(cols[0]) // p


def build_site_tensors(site_path: Path, cfg: StoreConfig) -> dict[str, Any]:
    """Convert one Phase 2 cube to patch-level arrays (interior 32 x 32 patches, float16)."""
    p, n = cfg.patch_px, cfg.interior_patches
    with (
        xr.open_dataset(site_path, group="static", engine="h5netcdf") as st,
        xr.open_dataset(site_path, group="optical", engine="h5netcdf") as o,
        xr.open_dataset(site_path, group="sar", engine="h5netcdf") as s,
        xr.open_dataset(site_path, group="daily_patch", engine="h5netcdf") as dp,
        xr.open_dataset(site_path, group="daily_site", engine="h5netcdf") as ds,
        xr.open_dataset(site_path, group="forecast", engine="h5netcdf") as fc,
        xr.open_dataset(site_path, group="anchors", engine="h5netcdf") as an,
        xr.open_dataset(site_path, group="meta", engine="h5netcdf") as meta,
    ):
        pr0, pc0 = interior_patch_origin(st.chip_mask.values.astype(bool), p)
        r0, c0 = pr0 * p, pc0 * p
        if dp.sizes["py"] < pr0 + n or dp.sizes["px"] < pc0 + n:
            raise ValueError(f"{site_path.name}: interior exceeds the patch grid")

        # ---- optical: patch means over clear pixels, plus the clear fraction of each patch
        valid = o["valid"].values.astype(bool)
        opt = np.stack(
            [_block_nanmean(o[c].values, r0, c0, n, p) for c in OPT_CHANNELS[:-1]]
            + [_block_fraction(valid, r0, c0, n, p)],
            axis=-1,
        )  # (To, n, n, C)
        opt_t = _epoch_days(o.t_opt.values)
        opt_clear = o["clear_fraction"].values.astype(np.float32)

        # ---- SAR: average sigma0 in linear power, then back to dB
        def lin_db_mean(v: np.ndarray) -> np.ndarray:
            lin = np.power(10.0, v.astype(np.float32) / 10.0)
            return 10.0 * np.log10(np.maximum(_block_nanmean(lin, r0, c0, n, p), 1e-6))

        vv, vh = s["vv_db"].values, s["vh_db"].values
        sar = np.stack(
            [
                lin_db_mean(vv),
                lin_db_mean(vh),
                _block_nanmean(s["ssm"].values, r0, c0, n, p),
                _block_nanmean(s["tau2"].values, r0, c0, n, p),
                _block_nanmean(s["soil40_db"].values, r0, c0, n, p),
                _block_fraction(np.isfinite(vv.astype(np.float32)), r0, c0, n, p),
            ],
            axis=-1,
        )
        sar_t = _epoch_days(s.t_sar.values)
        tracks = s["track"].values.astype(int)
        sar_inc = s["incidence_deg"].values.astype(np.float32)

        # ---- daily patch physics, crop codes, site weather and as-issued forecasts
        days = pd.DatetimeIndex(dp.day.values).normalize()
        day_t = _epoch_days(days.values).round().astype(np.int32)
        daily = np.stack(
            [dp[c].values[:, pr0 : pr0 + n, pc0 : pc0 + n].astype(np.float32) for c in DAILY_CHANNELS], axis=-1
        )
        crop = dp["crop_code"].values[:, pr0 : pr0 + n, pc0 : pc0 + n].astype(np.int8)
        weather = np.stack([ds[c].values.astype(np.float32) for c in WEATHER_CHANNELS], axis=-1)
        forecast = np.stack([fc[c].values.astype(np.float32) for c in FORECAST_CHANNELS], axis=-1)  # (Nd, lead, C)
        if not (pd.DatetimeIndex(ds.day.values).normalize().equals(days)):
            raise ValueError(f"{site_path.name}: daily_site and daily_patch calendars differ")
        anchors = _epoch_days(pd.DatetimeIndex(an.t_anchor.values).normalize().values).round().astype(np.int32)

        site = json.loads(meta.attrs["site"])
        summary = json.loads(meta.attrs["summary"])
    soil = summary["soil"]
    static = np.array(
        [
            soil["theta_fc"],
            soil["theta_wp"],
            soil["taw_mm_per_m"],
            soil["rew_mm"],
            soil["tew_mm"],
            soil["sand_pct"],
            soil["silt_pct"],
            soil["clay_pct"],
            site["lat"],
            site["lon"],
        ],
        dtype=np.float32,
    )

    # ---- day lookups for targets (UTC calendar day of each acquisition, as in Phase 2's cutoff)
    day0 = int(day_t[0])
    nd = len(day_t)
    sar_day = np.floor(sar_t).astype(np.int64) - day0
    opt_day = np.floor(opt_t).astype(np.int64) - day0
    sar_day_idx = np.full(nd, -1, dtype=np.int32)
    best = np.full(nd, -1.0)
    for i, d in enumerate(sar_day):
        if 0 <= d < nd and sar[i, ..., SC["valid_frac"]].mean() > best[d]:
            best[d] = sar[i, ..., SC["valid_frac"]].mean()
            sar_day_idx[d] = i
    opt_day_idx = np.full(nd, -1, dtype=np.int32)
    best[:] = -1.0
    for i, d in enumerate(opt_day):
        if 0 <= d < nd and opt_clear[i] >= cfg.min_clear_target and opt_clear[i] > best[d]:
            best[d] = opt_clear[i]
            opt_day_idx[d] = i

    return {
        "site_id": np.array(site["site_id"]),
        "district": np.array(site["district"]),
        "province": np.array(site["province"]),
        "patch_origin": np.array([pr0, pc0], dtype=np.int32),
        "opt": opt.astype(np.float16),
        "opt_t": opt_t,
        "opt_clear": opt_clear,
        "sar": sar.astype(np.float16),
        "sar_t": sar_t,
        "sar_track": tracks.astype(np.int32),
        "sar_inc": sar_inc,
        "sar_day": sar_day.astype(np.int32),
        "day_t": day_t,
        "daily": daily.astype(np.float16),
        "crop": crop,
        "weather": weather,
        "forecast": forecast,
        "anchors": anchors,
        "static": static,
        "sar_day_idx": sar_day_idx,
        "opt_day_idx": opt_day_idx,
    }


def _build_one(args: tuple[Path, StoreConfig, bool]) -> str:
    path, cfg, overwrite = args
    out = cfg.tensor_dir / f"{path.stem}.npz"
    if out.exists() and not overwrite:
        return f"{path.stem}: cached"
    arrays = build_site_tensors(path, cfg)
    tmp = out.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **arrays)
    tmp.replace(out)
    return f"{path.stem}: {out.stat().st_size / 1e6:.1f} MB"


def build_store(cfg: StoreConfig | None = None, workers: int = 4, overwrite: bool = False) -> list[str]:
    """Convert every Phase 2 site cube (parallel, resumable)."""
    cfg = cfg or StoreConfig()
    cfg.tensor_dir.mkdir(parents=True, exist_ok=True)
    paths = sorted(cfg.sites_dir.glob("*.nc"))
    if not paths:
        raise FileNotFoundError(f"no site cubes in {cfg.sites_dir}; run scripts/verify_phase2.py first")
    with ProcessPoolExecutor(max_workers=workers) as pool:
        msgs = list(pool.map(_build_one, [(p, cfg, overwrite) for p in paths]))
    for m in msgs:
        log.info("tensor store %s", m)
    return msgs


# =============================================================================== GPU dataset
@dataclass
class Normalizer:
    """Per-channel robust location/scale fitted on training sites only."""

    stats: dict[str, tuple[list[float], list[float]]] = field(default_factory=dict)

    def tensors(self, key: str, device: torch.device) -> tuple[torch.Tensor, torch.Tensor]:
        m, s = self.stats[key]
        return torch.tensor(m, device=device), torch.tensor(s, device=device)

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def _robust_stats(x: np.ndarray) -> tuple[list[float], list[float]]:
    """Median and IQR/1.349 per last-axis channel (outlier-resistant z-scoring)."""
    flat = x.reshape(-1, x.shape[-1]).astype(np.float32)
    med, sc = [], []
    for c in range(flat.shape[1]):
        v = flat[:, c]
        v = v[np.isfinite(v)]
        if v.size == 0:
            med.append(0.0)
            sc.append(1.0)
            continue
        q25, q50, q75 = np.percentile(v, [25, 50, 75])
        s = (q75 - q25) / 1.349
        if not np.isfinite(s) or s < 1e-6:
            s = float(v.std()) if v.std() > 1e-6 else 1.0
        med.append(float(q50))
        sc.append(float(s))
    return med, sc


class Phase3Data:
    """All sites resident on one device, with causal history tables and a vectorised batch gather."""

    def __init__(
        self,
        cfg: StoreConfig | None = None,
        device: str | torch.device = "cuda",
        sites: list[str] | None = None,
        clay_dir: Path | None = None,
    ) -> None:
        self.cfg = cfg or StoreConfig()
        self.device = torch.device(device)
        files = sorted(self.cfg.tensor_dir.glob("*.npz"))
        if sites is not None:
            files = [f for f in files if f.stem in set(sites)]
        if not files:
            raise FileNotFoundError(f"no tensors in {self.cfg.tensor_dir}; run build_store() first")
        manifest = json.loads(self.cfg.manifest.read_text(encoding="utf-8"))
        site_fold = manifest["folds"]["site_fold"]
        if isinstance(site_fold, str):  # older manifests stored the mapping as a repr string
            import ast

            site_fold = ast.literal_eval(site_fold)

        raw = [dict(np.load(f, allow_pickle=False)) for f in files]
        self.site_ids = [str(r["site_id"]) for r in raw]
        self.districts = [str(r["district"]) for r in raw]
        self.provinces = [str(r["province"]) for r in raw]
        self.folds = [int(site_fold[s]) for s in self.site_ids]
        self.raw_static = np.stack([r["static"] for r in raw])

        # ---- concatenate with offsets
        def offsets(key: str) -> np.ndarray:
            return np.concatenate([[0], np.cumsum([len(r[key]) for r in raw])]).astype(np.int64)

        self.opt_off, self.sar_off, self.day_off = offsets("opt_t"), offsets("sar_t"), offsets("day_t")
        dev = self.device
        cat = np.concatenate
        self.opt = torch.from_numpy(cat([r["opt"] for r in raw])).to(dev)  # (ΣTo, n, n, C) f16
        self.opt_t = torch.from_numpy(cat([r["opt_t"] for r in raw]).astype(np.float32)).to(dev)
        self.opt_doy = torch.from_numpy(_day_of_year(cat([r["opt_t"] for r in raw]))).to(dev)
        self.opt_clear = torch.from_numpy(cat([r["opt_clear"] for r in raw])).to(dev)
        self.sar = torch.from_numpy(cat([r["sar"] for r in raw])).to(dev)
        self.sar_t = torch.from_numpy(cat([r["sar_t"] for r in raw]).astype(np.float32)).to(dev)
        self.sar_doy = torch.from_numpy(_day_of_year(cat([r["sar_t"] for r in raw]))).to(dev)
        all_tracks = sorted({int(t) for r in raw for t in r["sar_track"]})
        self.track_index = {t: i for i, t in enumerate(all_tracks)}
        self.sar_track = torch.from_numpy(
            cat([[self.track_index[int(t)] for t in r["sar_track"]] for r in raw]).astype(np.int64)
        ).to(dev)
        self.sar_inc = torch.from_numpy(cat([r["sar_inc"] for r in raw])).to(dev)
        self.sar_gday = torch.from_numpy(
            cat([r["sar_day"].astype(np.int64) + self.day_off[i] for i, r in enumerate(raw)])
        ).to(dev)
        self.daily = torch.from_numpy(cat([r["daily"] for r in raw])).to(dev)  # (ΣNd, n, n, F) f16
        self.crop = torch.from_numpy(cat([r["crop"] for r in raw]).astype(np.int64)).to(dev)
        self.weather = torch.from_numpy(cat([r["weather"] for r in raw])).to(dev)
        self.forecast = torch.from_numpy(cat([r["forecast"] for r in raw])).to(dev)
        self.day_t = torch.from_numpy(cat([r["day_t"] for r in raw]).astype(np.float32)).to(dev)
        self.day_doy = torch.from_numpy(_day_of_year(cat([r["day_t"] for r in raw]))).to(dev)
        self.day_site = torch.from_numpy(cat([np.full(len(r["day_t"]), i) for i, r in enumerate(raw)])).to(dev)

        def global_idx(key: str, off: np.ndarray) -> np.ndarray:
            return cat([np.where(r[key] >= 0, r[key] + off[i], -1) for i, r in enumerate(raw)]).astype(np.int64)

        self.sar_day_idx = torch.from_numpy(global_idx("sar_day_idx", self.sar_off)).to(dev)
        self.opt_day_idx = torch.from_numpy(global_idx("opt_day_idx", self.opt_off)).to(dev)
        self.static_raw = torch.from_numpy(self.raw_static).to(dev)

        # ---- anchors and causal history tables
        a_site, a_gday, a_day, opt_hist, sar_hist = [], [], [], [], []
        h, D = self.cfg.history_days, self.cfg.daily_hist_days
        for i, r in enumerate(raw):
            day0 = int(r["day_t"][0])
            for a in r["anchors"]:
                gd = int(a) - day0
                if gd - D + 1 < 0 or gd + self.cfg.lead_days >= len(r["day_t"]):
                    continue
                cutoff = a + 1.0  # end of UTC day t0, in epoch days
                ok = (r["opt_t"] < cutoff) & (r["opt_t"] >= cutoff - h) & (r["opt_clear"] >= self.cfg.min_hist_clear)
                oi = np.where(ok)[0][-self.cfg.max_opt :]
                si = np.where((r["sar_t"] < cutoff) & (r["sar_t"] >= cutoff - h))[0][-self.cfg.max_sar :]
                opt_hist.append(np.pad(oi + self.opt_off[i], (0, self.cfg.max_opt - len(oi)), constant_values=-1))
                sar_hist.append(np.pad(si + self.sar_off[i], (0, self.cfg.max_sar - len(si)), constant_values=-1))
                a_site.append(i)
                a_gday.append(gd + self.day_off[i])
                a_day.append(int(a))
        self.anchor_site = torch.tensor(a_site, device=dev)
        self.anchor_gday = torch.tensor(a_gday, device=dev)
        self.anchor_day = np.asarray(a_day, dtype=np.int64)
        self.opt_hist = torch.from_numpy(np.stack(opt_hist)).to(dev)
        self.sar_hist = torch.from_numpy(np.stack(sar_hist)).to(dev)

        self.clay: torch.Tensor | None = None
        if clay_dir is not None:
            self.attach_clay(clay_dir)
        self.normalizer: Normalizer | None = None
        log.info(
            "Phase3Data: %d sites, %d anchors, %.0f MB on %s",
            len(self.site_ids),
            len(a_site),
            self.nbytes() / 1e6,
            dev,
        )

    # ------------------------------------------------------------------ helpers
    def nbytes(self) -> int:
        return sum(t.element_size() * t.nelement() for t in vars(self).values() if isinstance(t, torch.Tensor))

    def attach_clay(self, clay_dir: Path) -> None:
        """Load per-date Clay v1.5 patch embeddings (PCA-reduced) aligned with the optical entries."""
        parts = []
        for sid, n_opt in zip(self.site_ids, np.diff(self.opt_off), strict=True):
            f = Path(clay_dir) / f"{sid}.npz"
            if not f.exists():
                raise FileNotFoundError(f"missing Clay embeddings for {sid}: {f}")
            e = np.load(f)["emb"]
            if e.shape[0] != n_opt:
                raise ValueError(f"{sid}: Clay embeddings cover {e.shape[0]} dates, optical has {n_opt}")
            parts.append(e.astype(np.float16))
        self.clay = torch.from_numpy(np.concatenate(parts)).to(self.device)

    def anchor_rows(
        self,
        sites: list[int] | None = None,
        start: str | None = None,
        end: str | None = None,
        stride: int = 1,
        frac: float = 1.0,
        seed: int = 0,
    ) -> torch.Tensor:
        """Anchor indices for a site subset and a [start, end) date window.

        ``frac`` < 1 keeps a seeded random subset. Prefer it to ``stride`` for evaluation: a fixed stride
        phase-locks with the 12-day Sentinel-1 repeat, so some lead days would never see an acquisition.
        """
        keep = np.ones(len(self.anchor_day), bool)
        if sites is not None:
            keep &= np.isin(self.anchor_site.cpu().numpy(), sites)
        if start is not None:
            keep &= self.anchor_day >= (pd.Timestamp(start) - EPOCH).days
        if end is not None:
            keep &= self.anchor_day < (pd.Timestamp(end) - EPOCH).days
        if stride > 1:
            keep &= (self.anchor_day % stride) == 0
        idx = np.where(keep)[0]
        if frac < 1.0:
            rng = np.random.default_rng(seed)
            idx = np.sort(rng.choice(idx, max(1, round(frac * len(idx))), replace=False))
        return torch.from_numpy(idx).to(self.device)

    def sites_where(self, folds: list[int]) -> list[int]:
        return [i for i, f in enumerate(self.folds) if f in folds]

    def fit_normalizer(self, train_sites: list[int], max_rows: int = 400_000, seed: int = 0) -> Normalizer:
        """Robust per-channel statistics from training sites only (test sites never touched)."""
        rng = np.random.default_rng(seed)

        def sample(t: torch.Tensor, off: np.ndarray) -> np.ndarray:
            idx = np.concatenate([np.arange(off[s], off[s + 1]) for s in train_sites])
            per_entry = int(np.prod(t.shape[1:-1])) if t.dim() > 2 else 1
            n_take = min(len(idx), max(1, max_rows // per_entry))  # subsample entries before gathering
            idx = np.sort(rng.choice(idx, n_take, replace=False))
            x = t[torch.from_numpy(idx).to(self.device)].float()
            return x.reshape(-1, x.shape[-1]).cpu().numpy()

        norm = Normalizer()
        norm.stats["opt"] = _robust_stats(sample(self.opt, self.opt_off))
        norm.stats["sar"] = _robust_stats(sample(self.sar, self.sar_off))
        norm.stats["daily"] = _robust_stats(sample(self.daily, self.day_off))
        norm.stats["weather"] = _robust_stats(sample(self.weather, self.day_off))
        fc = sample(self.forecast.reshape(len(self.forecast), -1), self.day_off).reshape(-1, self.forecast.shape[-1])
        norm.stats["forecast"] = _robust_stats(fc)
        norm.stats["static"] = _robust_stats(self.raw_static[train_sites])
        norm.stats["sar_inc"] = ([float(self.sar_inc.mean())], [float(self.sar_inc.std().clamp_min(1.0))])
        if self.clay is not None:
            norm.stats["clay"] = _robust_stats(sample(self.clay, self.opt_off))
        self.normalizer = norm
        return norm

    # ------------------------------------------------------------------ batch gather
    def gather(self, rows: torch.Tensor, chip_r: torch.Tensor, chip_c: torch.Tensor) -> dict[str, torch.Tensor]:
        """Cut a batch of (anchor, chip) samples. Chip offsets are in patches within the interior.

        Shapes use B = batch, N = history tokens, P = chip side (8), L = lead (7), D = daily history.
        """
        cfg = self.cfg
        dev = self.device
        P, L, D = cfg.chip_patches, cfg.lead_days, cfg.daily_hist_days
        ar = torch.arange(P, device=dev)
        rr = (chip_r[:, None] + ar[None, :])[:, None, :, None]  # (B, 1, P, 1)
        cc = (chip_c[:, None] + ar[None, :])[:, None, None, :]  # (B, 1, 1, P)
        g0 = self.anchor_gday[rows]  # global daily index of t0
        t_end = self.day_t[g0] + 1.0  # information cutoff: end of day t0
        site = self.anchor_site[rows]
        out: dict[str, torch.Tensor] = {"site": site, "t0_day": self.day_t[g0], "rows": rows}

        # optical history
        oi = self.opt_hist[rows]  # (B, No), oldest first and padded at the end
        oi = oi[:, : max(int((oi >= 0).sum(1).max()), 1)]  # drop slots unused by the whole batch
        om = oi >= 0
        oi_c = oi.clamp_min(0)
        opt = self.opt[oi_c[:, :, None, None], rr, cc].float()  # (B, No, P, P, C)
        valid = om[:, :, None, None] & (opt[..., OC["valid_frac"]] >= cfg.min_valid_frac)
        valid &= torch.isfinite(opt[..., : OC["valid_frac"]]).all(-1)
        out["opt_x"] = torch.nan_to_num(opt)
        out["opt_clear"] = torch.where(om, self.opt_clear[oi_c], 0.0)
        out["opt_dt"] = torch.where(om, t_end[:, None] - self.opt_t[oi_c], 0.0)
        out["opt_doy"] = self.opt_doy[oi_c]
        out["opt_mask"] = valid
        if self.clay is not None:
            out["clay"] = torch.nan_to_num(self.clay[oi_c[:, :, None, None], rr, cc].float())

        # SAR history (+ as-of NDVI on the acquisition day for the learnable Water Cloud Model)
        si = self.sar_hist[rows]
        si = si[:, : max(int((si >= 0).sum(1).max()), 1)]
        sm = si >= 0
        si_c = si.clamp_min(0)
        sar = self.sar[si_c[:, :, None, None], rr, cc].float()
        smask = sm[:, :, None, None] & torch.isfinite(sar[..., : SC["valid_frac"]]).all(-1)
        smask &= sar[..., SC["valid_frac"]] > 0.5
        out["sar_x"] = torch.nan_to_num(sar)
        out["sar_dt"] = torch.where(sm, t_end[:, None] - self.sar_t[si_c], 0.0)
        out["sar_doy"] = self.sar_doy[si_c]
        out["sar_track"] = self.sar_track[si_c]
        out["sar_inc"] = self.sar_inc[si_c]
        out["sar_ndvi"] = torch.nan_to_num(
            self.daily[self.sar_gday[si_c][:, :, None, None], rr, cc, DC["ndvi_asof"]].float()
        )
        out["sar_mask"] = smask

        # daily physics + weather history: days t0-D+1 .. t0
        dh = g0[:, None] - torch.arange(D - 1, -1, -1, device=dev)[None, :]  # (B, D), oldest first
        out["daily_x"] = torch.nan_to_num(self.daily[dh[:, :, None, None], rr, cc].float())
        out["weather_hist"] = torch.nan_to_num(self.weather[dh])
        out["daily_dt"] = t_end[:, None] - (self.day_t[dh] + 0.5)
        out["daily_doy"] = self.day_doy[dh]

        # physics state at t0 and static descriptors
        st = self.daily[g0[:, None, None], rr[:, 0], cc[:, 0]].float()  # (B, P, P, F)
        out["state"] = st
        out["crop0"] = self.crop[g0[:, None, None], rr[:, 0], cc[:, 0]]
        out["static"] = self.static_raw[site]

        # as-issued forecasts for t0+1..t0+L (lead L valid on day t0+L) and the realised weather
        lead = torch.arange(1, L + 1, device=dev)
        gl = g0[:, None] + lead[None, :]  # (B, L)
        out["forecast"] = torch.nan_to_num(self.forecast[gl, lead[None, :] - 1])
        out["weather_future"] = torch.nan_to_num(self.weather[gl])
        out["lead_doy"] = self.day_doy[gl]

        # targets on days t0+1..t0+L
        rr2, cc2 = rr[:, 0][:, None], cc[:, 0][:, None]  # (B, 1, P, 1), (B, 1, 1, P)
        tsi = self.sar_day_idx[gl]  # (B, L)
        ssm = self.sar[tsi.clamp_min(0)[:, :, None, None], rr2, cc2, SC["ssm"]].float()
        out["y_ssm"] = torch.where((tsi >= 0)[:, :, None, None], ssm, torch.nan)
        toi = self.opt_day_idx[gl]
        opt_t = self.opt[toi.clamp_min(0)[:, :, None, None], rr2, cc2].float()
        ok = (toi >= 0)[:, :, None, None] & (opt_t[..., OC["valid_frac"]] >= cfg.min_valid_frac)
        out["y_ndmi"] = torch.where(ok, opt_t[..., OC["ndmi_resid"]], torch.nan)
        fut = self.daily[gl[:, :, None, None], rr2, cc2].float()  # (B, L, P, P, F)
        out["y_dr"] = fut[..., DC["dr_det"]]
        out["y_irr"] = fut[..., DC["irr_det"]]
        out["y_etc"] = fut[..., DC["etc_det"]]
        out["y_dp"] = fut[..., DC["dp_det"]]
        out["y_taw"] = fut[..., DC["taw"]]
        out["y_ks_rain"] = fut[..., DC["ks_rain"]]
        out["y_ponded"] = fut[..., DC["ponded"]]
        out["target_sar_day"] = torch.where(tsi >= 0, self.sar_t[tsi.clamp_min(0)], torch.nan)
        out["target_opt_day"] = torch.where(toi >= 0, self.opt_t[toi.clamp_min(0)], torch.nan)
        out["t_end"] = t_end
        return out


def audit_batch(batch: dict[str, torch.Tensor], data: Phase3Data, rows: torch.Tensor) -> dict[str, bool]:
    """Causality checks on gathered tensors (mirrors Phase 2 ``audit_sample``)."""
    t_end = batch["t_end"]
    oi, si = data.opt_hist[rows], data.sar_hist[rows]
    opt_ok = bool(((data.opt_t[oi.clamp_min(0)] < t_end[:, None]) | (oi < 0)).all())
    sar_ok = bool(((data.sar_t[si.clamp_min(0)] < t_end[:, None]) | (si < 0)).all())
    tgt_s = batch["target_sar_day"]
    tgt_o = batch["target_opt_day"]
    tgt_ok = bool(((tgt_s >= t_end[:, None]) | torch.isnan(tgt_s)).all()) and bool(
        ((tgt_o >= t_end[:, None]) | torch.isnan(tgt_o)).all()
    )
    return {
        "history_optical_before_cutoff": opt_ok,
        "history_sar_before_cutoff": sar_ok,
        "targets_after_cutoff": tgt_ok,
    }
