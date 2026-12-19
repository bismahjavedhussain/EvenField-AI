"""Extract frozen Clay v1.5 embeddings for every Phase 2 site and Sentinel-2 date.

Steps:
1. For each site, read the original 8-band L2A reflectance of the 1.28 km interior (128 x 128 px at
   10 m) from the Phase 1 stack cache (same grid as the site cube).
2. Run the frozen Clay v1.5 encoder: 16 x 16 tokens of 80 m, 1024-D.
3. Fit a PCA on tokens from training and calibration sites only (test districts never touched).
4. Reduce every token to 32-D and broadcast each 80 m token to its 2 x 2 block of 40 m patches.

Output: ``data/phase3/clay/<site>.npz`` with ``emb`` (T_opt, 32, 32, 32) aligned with the tensor-store
optical entries, plus ``pca.json``.

Usage:  python scripts/extract_clay_embeddings.py [--components 32] [--batch 12]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import xarray as xr
from sklearn.decomposition import PCA

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evenfield.core.logging import configure_logging, get_logger  # noqa: E402
from evenfield.models.clay_encoder import (  # noqa: E402
    CLAY_CHECKPOINT,
    latlon_encoding,
    load_clay_encoder,
    normalise_s2,
    time_encoding,
    wavelengths,
)
from evenfield.models.tensor_store import StoreConfig, interior_patch_origin  # noqa: E402

log = get_logger("clay")
BANDS = ("B02", "B03", "B04", "B05", "B08", "B8A", "B11", "B12")


def find_stack(site_opt: xr.Dataset, cache_dir: Path) -> Path:
    x0, y0 = float(site_opt.x[0]), float(site_opt.y[0])
    for f in sorted(cache_dir.glob("stack_*.nc")):
        with xr.open_dataset(f, group="optical", engine="h5netcdf") as s:
            if "x" not in s.coords:
                continue
            if abs(float(s.x[0]) - x0) < 1 and abs(float(s.y[0]) - y0) < 1 and s.sizes["x"] == site_opt.sizes["x"]:
                return f
    raise FileNotFoundError(f"no cached Phase 1 stack matches grid origin ({x0}, {y0})")


@torch.no_grad()
def site_tokens(encoder: torch.nn.Module, site_path: Path, cache_dir: Path, cfg: StoreConfig, batch: int):
    with (
        xr.open_dataset(site_path, group="optical", engine="h5netcdf") as o,
        xr.open_dataset(site_path, group="static", engine="h5netcdf") as st,
        xr.open_dataset(site_path, group="meta", engine="h5netcdf") as meta,
    ):
        pr0, pc0 = interior_patch_origin(st.chip_mask.values.astype(bool), cfg.patch_px)
        r0, c0, n = pr0 * cfg.patch_px, pc0 * cfg.patch_px, cfg.interior_patches * cfg.patch_px
        times = pd.DatetimeIndex(o.t_opt.values)
        valid = o["valid"].values[:, r0 : r0 + n, c0 : c0 + n].astype(bool)
        clear = o["clear_fraction"].values.astype(np.float32)
        site = json.loads(meta.attrs["site"])
        stack_path = find_stack(o, cache_dir)
    with xr.open_dataset(stack_path, group="optical", engine="h5netcdf") as s:
        s = s.sel(time=times.values)
        refl = np.stack([s[b].values[:, r0 : r0 + n, c0 : c0 + n] for b in BANDS], axis=1).astype(np.float32)
    refl[~np.repeat(valid[:, None], len(BANDS), axis=1)] = np.nan
    pix = normalise_s2(refl, BANDS)
    tenc = time_encoding(times)
    ll = latlon_encoding(site["lat"], site["lon"])
    waves = wavelengths(BANDS).cuda()
    gsd = torch.tensor(10.0)
    out = []
    for i in range(0, len(times), batch):
        px = torch.from_numpy(pix[i : i + batch]).cuda()
        b = px.shape[0]
        with torch.autocast("cuda", dtype=torch.float16):
            tok = encoder(
                px,
                torch.from_numpy(tenc[i : i + b]).cuda(),
                torch.from_numpy(np.repeat(ll[None], b, axis=0)).cuda(),
                gsd,
                waves,
            )
        g = int(np.sqrt(tok.shape[1] - 1))
        out.append(tok[:, 1:].reshape(b, g, g, -1).float().cpu().numpy().astype(np.float16))
    return np.concatenate(out), clear, str(site["site_id"]), stack_path.name


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--components", type=int, default=32)
    ap.add_argument("--batch", type=int, default=12)
    ap.add_argument("--fit-tokens", type=int, default=200_000)
    args = ap.parse_args()
    configure_logging()
    cfg = StoreConfig()
    out_dir = cfg.out_dir / "clay"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(cfg.manifest.read_text(encoding="utf-8"))
    site_fold = manifest["folds"]["site_fold"]
    if isinstance(site_fold, str):
        import ast

        site_fold = ast.literal_eval(site_fold)

    t_start = time.perf_counter()
    encoder = load_clay_encoder(CLAY_CHECKPOINT)
    n_params = sum(p.numel() for p in encoder.parameters())
    log.info("Clay v1.5 encoder loaded strictly: %.1f M parameters", n_params / 1e6)
    tokens, clears, sources = {}, {}, {}
    for path in sorted(cfg.sites_dir.glob("*.nc")):
        tok, clear, sid, src = site_tokens(encoder, path, ROOT / "data" / "cache", cfg, args.batch)
        tokens[sid], clears[sid], sources[sid] = tok, clear, src
        log.info("%s: %d dates -> tokens %s", sid, tok.shape[0], tok.shape[1:])
    del encoder
    torch.cuda.empty_cache()

    # PCA on clear-sky tokens of non-test sites only
    rng = np.random.default_rng(0)
    fit_sites = [s for s in tokens if site_fold[s] >= 0]
    pool = np.concatenate([tokens[s][clears[s] >= 0.5].reshape(-1, tokens[s].shape[-1]) for s in fit_sites]).astype(
        np.float32
    )
    sel = rng.choice(len(pool), min(args.fit_tokens, len(pool)), replace=False)
    pca = PCA(n_components=args.components, random_state=0).fit(pool[sel])
    evr = pca.explained_variance_ratio_
    log.info(
        "PCA on %d tokens from %d sites: %d components explain %.1f%%",
        len(sel),
        len(fit_sites),
        args.components,
        100 * evr.sum(),
    )
    for sid, tok in tokens.items():
        t, g, _, d = tok.shape
        red = pca.transform(tok.reshape(-1, d).astype(np.float32)).reshape(t, g, g, -1)
        emb = np.repeat(np.repeat(red, 2, axis=1), 2, axis=2)  # 80 m token -> its 2 x 2 block of 40 m patches
        np.savez_compressed(out_dir / f"{sid}.npz", emb=emb.astype(np.float16))
    (out_dir / "pca.json").write_text(
        json.dumps(
            {
                "model": "Clay v1.5 (ViT-L, patch 8), frozen",
                "checkpoint_sha256": "21432069250b9b3f9a65ffd0071c5ad56b793247285ab0604edf7f531d4798d0",
                "encoder_parameters_m": round(n_params / 1e6, 1),
                "bands": list(BANDS),
                "components": args.components,
                "explained_variance_ratio": [round(float(v), 5) for v in evr],
                "explained_variance_total": round(float(evr.sum()), 4),
                "fit_sites": fit_sites,
                "fit_tokens": len(sel),
                "stack_sources": sources,
                "seconds": round(time.perf_counter() - t_start, 1),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    log.info("Clay embeddings written to %s in %.0f s", out_dir, time.perf_counter() - t_start)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
