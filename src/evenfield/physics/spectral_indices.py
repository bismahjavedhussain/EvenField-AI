"""Pixel-level spectral indices from Sentinel-2 L2A surface reflectance.

Each index is a pure, NaN-safe float32 function of reflectance arrays in [0, 1].
Formulas and citations were verified against the original sources (see docs/PROBLEM_AND_CLAIMS.md):

* NDVI = (NIR - Red) / (NIR + Red) (Rouse et al. 1974, NASA SP-351).
* NDMI / NDII = (NIR_n - SWIR1) / (NIR_n + SWIR1) (Hardisky et al. 1983; Wilson & Sader 2002,
  RSE 80:385-396). Uses B8A (narrow NIR) with B11 so both bands are native 20 m.
* NDRE = (NIR_n - RE) / (NIR_n + RE) (Barnes et al. 2000, at 720 nm). Sentinel-2 adaptation with
  B05 (704-707 nm, 20 m) and B8A.
* SAVI = (1 + L)(NIR - Red) / (NIR + Red + L), L = 0.5 (Huete 1988, RSE 25:295-309).
* MSAVI2 = (2 NIR + 1 - sqrt((2 NIR + 1)^2 - 8 (NIR - Red))) / 2 (Qi et al. 1994, RSE 48:119-126).
* SI = sqrt(Blue * Red), BI = sqrt(Red^2 + NIR^2) (Khan et al. 2001 ACRS; Khan et al. 2005,
  Agric. Water Manage. 77:96-109). Developed on Faisalabad imagery. Meaningful on bare-soil,
  dry-season dates only.

Deliberately excluded as algebraically redundant: MSI = SWIR/NIR (NDMI = (1 - MSI)/(1 + MSI)) and
the salinity NDSI = (Red - NIR)/(Red + NIR) (= -NDVI).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

ArrayF = np.ndarray


@dataclass(frozen=True)
class IndexSpec:
    name: str
    formula: str
    bands: tuple[str, ...]
    effective_resolution_m: int
    citation: str
    meaning: str


INDEX_SPECS: dict[str, IndexSpec] = {
    "ndvi": IndexSpec(
        "NDVI",
        "(B08-B04)/(B08+B04)",
        ("B08", "B04"),
        10,
        "Rouse et al. 1974",
        "green biomass / canopy cover",
    ),
    "ndmi": IndexSpec(
        "NDMI",
        "(B8A-B11)/(B8A+B11)",
        ("B8A", "B11"),
        20,
        "Hardisky et al. 1983; Wilson & Sader 2002",
        "canopy water content (largely biomass-driven)",
    ),
    "ndre": IndexSpec(
        "NDRE",
        "(B8A-B05)/(B8A+B05)",
        ("B8A", "B05"),
        20,
        "Barnes et al. 2000 (S2 adaptation)",
        "chlorophyll / nitrogen status; resists NDVI saturation",
    ),
    "savi": IndexSpec(
        "SAVI",
        "1.5*(B08-B04)/(B08+B04+0.5)",
        ("B08", "B04"),
        10,
        "Huete 1988",
        "vigour with soil-background suppression (L=0.5)",
    ),
    "msavi2": IndexSpec(
        "MSAVI2",
        "(2*B08+1-sqrt((2*B08+1)^2-8*(B08-B04)))/2",
        ("B08", "B04"),
        10,
        "Qi et al. 1994",
        "vigour with self-adjusting soil factor",
    ),
    "si": IndexSpec(
        "SI",
        "sqrt(B02*B04)",
        ("B02", "B04"),
        10,
        "Khan et al. 2001/2005",
        "salinity risk (bare-soil dates only)",
    ),
    "bi": IndexSpec(
        "BI",
        "sqrt(B04^2+B08^2)",
        ("B04", "B08"),
        10,
        "Khan et al. 2001/2005",
        "soil brightness / salt crust (bare-soil dates only)",
    ),
}


def _f32(a: ArrayF) -> ArrayF:
    return np.asarray(a, dtype=np.float32)


def normalized_difference(a: ArrayF, b: ArrayF) -> ArrayF:
    """(a - b) / (a + b), NaN where the denominator is ~0 or either input is NaN."""
    a32, b32 = _f32(a), _f32(b)
    den = a32 + b32
    out = np.full(np.broadcast(a32, b32).shape, np.nan, dtype=np.float32)
    ok = np.isfinite(den) & (np.abs(den) > 1e-6)
    np.divide(a32 - b32, den, out=out, where=ok)
    return out


def ndvi(nir: ArrayF, red: ArrayF) -> ArrayF:
    return normalized_difference(nir, red)


def ndmi(nir_narrow: ArrayF, swir1: ArrayF) -> ArrayF:
    return normalized_difference(nir_narrow, swir1)


def ndre(nir_narrow: ArrayF, red_edge: ArrayF) -> ArrayF:
    return normalized_difference(nir_narrow, red_edge)


def savi(nir: ArrayF, red: ArrayF, soil_factor: float = 0.5) -> ArrayF:
    nir32, red32 = _f32(nir), _f32(red)
    den = nir32 + red32 + np.float32(soil_factor)
    out = np.full(den.shape, np.nan, dtype=np.float32)
    ok = np.isfinite(den) & (np.abs(den) > 1e-6)
    np.divide((1.0 + soil_factor) * (nir32 - red32), den, out=out, where=ok)
    return out


def msavi2(nir: ArrayF, red: ArrayF) -> ArrayF:
    nir32, red32 = _f32(nir), _f32(red)
    a = 2.0 * nir32 + 1.0
    disc = a * a - 8.0 * (nir32 - red32)
    out = np.full(a.shape, np.nan, dtype=np.float32)
    ok = np.isfinite(disc) & (disc >= 0.0)
    out[ok] = 0.5 * (a[ok] - np.sqrt(disc[ok]))
    return out


def salinity_index(blue: ArrayF, red: ArrayF) -> ArrayF:
    b, r = _f32(blue), _f32(red)
    prod = b * r
    out = np.full(prod.shape, np.nan, dtype=np.float32)
    ok = np.isfinite(prod) & (prod >= 0.0)
    out[ok] = np.sqrt(prod[ok])
    return out


def brightness_index(red: ArrayF, nir: ArrayF) -> ArrayF:
    r, n = _f32(red), _f32(nir)
    return np.sqrt(r * r + n * n).astype(np.float32)


def compute_all(bands: dict[str, ArrayF]) -> dict[str, ArrayF]:
    """Compute every registered index from a mapping of band name to reflectance array."""
    return {
        "ndvi": ndvi(bands["B08"], bands["B04"]),
        "ndmi": ndmi(bands["B8A"], bands["B11"]),
        "ndre": ndre(bands["B8A"], bands["B05"]),
        "savi": savi(bands["B08"], bands["B04"]),
        "msavi2": msavi2(bands["B08"], bands["B04"]),
        "si": salinity_index(bands["B02"], bands["B04"]),
        "bi": brightness_index(bands["B04"], bands["B08"]),
    }
