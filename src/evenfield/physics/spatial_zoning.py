"""Sub-field management-zone delineation with spatially regularised fuzzy c-means.

Pipeline (sources verified in docs/PROBLEM_AND_CLAIMS.md):

1. Robust standardisation of per-pixel features: median / (IQR / 1.349).
2. PCA whitening with the full covariance, keeping 95% of the variance. Euclidean distance in
   whitened space equals the Mahalanobis metric that Management Zone Analyst recommends for
   correlated indices (Fridgen et al. 2004, doi:10.2134/agronj2004.1000).
3. FCM_S1 (Chen & Zhang 2004, doi:10.1109/TSMCB.2004.831165):
       J = sum_ik u_ik^m ||x_k - v_i||^2 + alpha sum_ik u_ik^m ||xbar_k - v_i||^2
       u_ik ∝ (||x_k - v_i||^2 + alpha ||xbar_k - v_i||^2)^(-1/(m-1))
       v_i  = sum_k u_ik^m (x_k + alpha xbar_k) / ((1 + alpha) sum_k u_ik^m)
   where xbar_k is the mask-aware 3x3 neighbourhood mean of the whitened features.
4. Zone count from the Fuzziness Performance Index FPI = c/(c-1) (1 - F), with F = sum u^2 / n,
   equivalently 1 - (cF - 1)/(c - 1) (Odeh et al. 1992). It is 0 for a crisp partition and 1 for a
   maximally fuzzy one. Paired with the Normalized Classification Entropy NCE = H / (1 - c/n),
   H = -sum u ln u / n (Fridgen et al. 2004). Both are minimised; if they disagree the smaller c is chosen.
5. Minimum mapping unit: components below the threshold merge into the neighbour with the longest
   shared boundary.
6. Semantic labels gated by Cohen's d effect sizes (0.2 / 0.5 / 0.8 conventions, Cohen 1992).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
from rasterio import features as rio_features
from scipy import ndimage
from shapely.geometry import mapping, shape
from shapely.ops import unary_union
from sklearn.metrics import silhouette_score

from evenfield.physics.sar_physics import nan_uniform_filter

EPS = 1e-12
STRUCT8 = np.ones((3, 3), dtype=bool)


# --------------------------------------------------------------------------- feature conditioning
@dataclass
class StandardizedFeatures:
    z: np.ndarray  # (n, F)
    medians: np.ndarray
    scales: np.ndarray
    imputed_fraction: np.ndarray  # per feature


def robust_standardize(x: np.ndarray, clip: float = 6.0) -> StandardizedFeatures:
    """Column-wise (x - median) / (IQR/1.349); NaNs are imputed at the median (z = 0)."""
    arr = np.asarray(x, dtype=np.float64)
    med = np.nanmedian(arr, axis=0)
    q75, q25 = np.nanpercentile(arr, [75, 25], axis=0)
    scale = (q75 - q25) / 1.349
    std = np.nanstd(arr, axis=0)
    scale = np.where(scale > 1e-9, scale, np.where(std > 1e-9, std, 1.0))
    z = (arr - med) / scale
    imputed = np.mean(~np.isfinite(z), axis=0)
    z = np.where(np.isfinite(z), z, 0.0)
    return StandardizedFeatures(np.clip(z, -clip, clip), med, scale, imputed)


@dataclass
class Whitening:
    w: np.ndarray  # (n, k)
    components: np.ndarray  # (k, F)
    eigenvalues: np.ndarray
    explained_ratio: np.ndarray


def pca_whiten(z: np.ndarray, var_keep: float = 0.95, min_components: int = 2) -> Whitening:
    cov = np.cov(z, rowvar=False)
    vals, vecs = np.linalg.eigh(cov)
    order = np.argsort(vals)[::-1]
    vals, vecs = np.clip(vals[order], 0.0, None), vecs[:, order]
    ratio = vals / max(vals.sum(), EPS)
    k = int(np.searchsorted(np.cumsum(ratio), var_keep) + 1)
    k = int(np.clip(k, min(min_components, z.shape[1]), z.shape[1]))
    keep = vals[:k] > 1e-10
    vals, vecs, ratio = vals[:k][keep], vecs[:, :k][:, keep], ratio[:k][keep]
    w = (z - z.mean(axis=0)) @ vecs / np.sqrt(vals)
    return Whitening(w, vecs.T, vals, ratio)


def neighbourhood_mean(
    w: np.ndarray, rows: np.ndarray, cols: np.ndarray, shape: tuple[int, int], size: int = 3
) -> np.ndarray:
    """Mask-aware size x size mean of each whitened component (normalized convolution)."""
    out = np.empty_like(w)
    for j in range(w.shape[1]):
        img = np.full(shape, np.nan, dtype=np.float32)
        img[rows, cols] = w[:, j]
        out[:, j] = nan_uniform_filter(img, size)[rows, cols]
    return out


# --------------------------------------------------------------------------- FCM_S1
@dataclass
class FCMResult:
    n_clusters: int
    centers: np.ndarray  # (c, k)
    memberships: np.ndarray  # (n, c)
    objective: float
    n_iter: int
    converged: bool
    fpi: float = float("nan")
    nce: float = float("nan")

    @property
    def labels(self) -> np.ndarray:
        return np.argmax(self.memberships, axis=1)


def fuzziness_performance_index(u: np.ndarray) -> float:
    n, c = u.shape
    f = float(np.sum(u**2) / n)
    return (c / (c - 1.0)) * (1.0 - f)


def normalized_classification_entropy(u: np.ndarray) -> float:
    n, c = u.shape
    h = float(-np.sum(u * np.log(np.clip(u, EPS, 1.0))) / n)
    return h / (1.0 - c / n)


def _kmeans_pp(x: np.ndarray, c: int, rng: np.random.Generator) -> np.ndarray:
    centers = [x[rng.integers(len(x))]]
    for _ in range(1, c):
        d2 = np.min(((x[:, None, :] - np.asarray(centers)[None]) ** 2).sum(-1), axis=1)
        probs = d2 / max(d2.sum(), EPS)
        centers.append(x[rng.choice(len(x), p=probs)])
    return np.asarray(centers)


def _memberships(dtot: np.ndarray, m: float) -> np.ndarray:
    inv = np.power(np.maximum(dtot, EPS), -1.0 / (m - 1.0))
    return inv / inv.sum(axis=1, keepdims=True)


def fcm_s1(
    x: np.ndarray,
    xbar: np.ndarray,
    n_clusters: int,
    m: float = 1.5,
    alpha: float = 1.0,
    max_iter: int = 300,
    tol: float = 1e-5,
    n_init: int = 8,
    seed: int = 0,
) -> FCMResult:
    """Spatially regularised fuzzy c-means (FCM_S1); the best of ``n_init`` k-means++ starts wins."""
    if m <= 1.0:
        raise ValueError("fuzzifier m must be > 1")
    rng = np.random.default_rng(seed)
    best: FCMResult | None = None
    for _ in range(n_init):
        v = _kmeans_pp(x, n_clusters, rng)
        u = np.zeros((len(x), n_clusters))
        converged, n_iter, obj = False, 0, np.inf
        for it in range(1, max_iter + 1):
            n_iter = it
            d = ((x[:, None, :] - v[None]) ** 2).sum(-1)
            dbar = ((xbar[:, None, :] - v[None]) ** 2).sum(-1)
            dtot = d + alpha * dbar
            u_new = _memberships(dtot, m)
            um = u_new**m
            v = (um.T @ (x + alpha * xbar)) / ((1.0 + alpha) * um.sum(axis=0)[:, None] + EPS)
            obj = float(np.sum(um * dtot))
            delta = float(np.max(np.abs(u_new - u)))
            u = u_new
            if delta < tol:
                converged = True
                break
        res = FCMResult(n_clusters, v, u, obj, n_iter, converged)
        if best is None or res.objective < best.objective:
            best = res
    assert best is not None
    best.fpi = fuzziness_performance_index(best.memberships)
    best.nce = normalized_classification_entropy(best.memberships)
    return best


def choose_zone_count(results: dict[int, FCMResult], candidates: tuple[int, ...] = (3, 4)) -> tuple[int, str]:
    """Pick c among candidates minimising FPI and NCE; if they disagree prefer the smaller c."""
    cand = [c for c in candidates if c in results]
    if not cand:
        raise ValueError("no candidate zone counts were evaluated")
    by_fpi = min(cand, key=lambda c: results[c].fpi)
    by_nce = min(cand, key=lambda c: results[c].nce)
    if by_fpi == by_nce:
        return by_fpi, f"FPI and NCE both minimised at c={by_fpi}"
    chosen = min(by_fpi, by_nce)
    return chosen, f"FPI min at c={by_fpi}, NCE min at c={by_nce}; smaller c chosen (Fridgen et al. 2004)"


# --------------------------------------------------------------------------- raster cleanup
def enforce_min_mapping_unit(labels: np.ndarray, min_px: int, max_iter: int = 50) -> np.ndarray:
    """Merge connected components smaller than ``min_px`` into the neighbour sharing the longest boundary.

    ``labels`` uses -1 outside the field. Uses 8-connectivity.
    """
    lab = labels.copy()
    for _ in range(max_iter):
        changed = False
        for z in [int(v) for v in np.unique(lab) if v >= 0]:
            comp, n = ndimage.label(lab == z, structure=STRUCT8)
            if n == 0:
                continue
            sizes = np.bincount(comp.ravel())[1:]
            for ci in np.where(sizes < min_px)[0] + 1:
                region = comp == ci
                ring = ndimage.binary_dilation(region, structure=STRUCT8) & ~region & (lab >= 0)
                neigh = lab[ring]
                neigh = neigh[neigh != z]
                if neigh.size == 0:
                    continue
                lab[region] = np.bincount(neigh).argmax()
                changed = True
        if not changed:
            break
    return lab


def fill_to_mask(labels: np.ndarray, target_mask: np.ndarray) -> np.ndarray:
    """Give every pixel of ``target_mask`` the label of its nearest labelled pixel."""
    lab = labels.copy()
    known = lab >= 0
    if not known.any():
        return lab
    _, (ri, ci) = ndimage.distance_transform_edt(~known, return_indices=True)
    fill = target_mask & ~known
    lab[fill] = lab[ri[fill], ci[fill]]
    lab[~target_mask] = -1
    return lab


def relabel_consecutive(labels: np.ndarray) -> np.ndarray:
    out = np.full(labels.shape, -1, dtype=np.int32)
    for new, old in enumerate(int(v) for v in np.unique(labels) if v >= 0):
        out[labels == old] = new
    return out


def zone_fragmentation(labels: np.ndarray) -> int:
    """Total number of 8-connected patches over all zones (lower means more spatially coherent)."""
    return int(sum(ndimage.label(labels == z, structure=STRUCT8)[1] for z in np.unique(labels) if z >= 0))


# --------------------------------------------------------------------------- statistics and semantics
def cohens_d(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    if a.size < 3 or b.size < 3:
        return float("nan")
    va, vb = a.var(ddof=1), b.var(ddof=1)
    pooled = np.sqrt(((a.size - 1) * va + (b.size - 1) * vb) / (a.size + b.size - 2))
    return float((a.mean() - b.mean()) / pooled) if pooled > 1e-12 else 0.0


@dataclass
class ZoneStats:
    zone: int
    n_px: int
    area_ha: float
    area_acres: float
    fraction: float
    mean: dict[str, float]
    sd: dict[str, float]
    effect: dict[str, float]  # Cohen's d of this zone against the rest of the field


def zone_statistics(labels: np.ndarray, raw: dict[str, np.ndarray], pixel_area_m2: float) -> list[ZoneStats]:
    inside = labels >= 0
    total = int(inside.sum())
    out: list[ZoneStats] = []
    for z in [int(v) for v in np.unique(labels) if v >= 0]:
        sel = labels == z
        rest = inside & ~sel
        means, sds, eff = {}, {}, {}
        for name, img in raw.items():
            a, b = img[sel], img[rest]
            means[name] = float(np.nanmean(a)) if np.isfinite(a).any() else float("nan")
            sds[name] = float(np.nanstd(a)) if np.isfinite(a).any() else float("nan")
            eff[name] = cohens_d(a, b)
        n = int(sel.sum())
        area = n * pixel_area_m2
        out.append(ZoneStats(z, n, area / 1e4, area / 4046.8564224, n / max(total, 1), means, sds, eff))
    return out


SEMANTIC = {
    "severe": "Severe Stress · High-ET Deficit",
    "emerging": "Emerging Stress",
    "optimal": "Optimal",
    "anomaly": "Waterlogged / Salinity Anomaly",
}


@dataclass
class ZoneLabel:
    zone: int
    zone_id: str
    label_key: str
    label: str
    diagnosis: str
    confidence: str
    deficit_score: float
    vigour_score: float
    evidence: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _wmean(pairs: list[tuple[float, float]]) -> float:
    pairs = [(v, w) for v, w in pairs if np.isfinite(v) and w > 0]
    return float(sum(v * w for v, w in pairs) / sum(w for _, w in pairs)) if pairs else float("nan")


def _confidence(strength: float) -> str:
    a = abs(strength) if np.isfinite(strength) else 0.0
    return "high" if a >= 0.8 else "medium" if a >= 0.5 else "low"


def _context_notes(ctx: dict[str, Any] | None) -> list[str]:
    notes: list[str] = []
    if not ctx:
        return notes
    off = ctx.get("peak_offset_days")
    if off is not None and np.isfinite(off) and abs(off) >= 7:
        notes.append(
            f"NDVI peak {abs(off):.0f} d {'earlier' if off < 0 else 'later'} than field"
            + ("; canopy drying partly phenological" if off < 0 else "")
        )
    days = ctx.get("days_since_wetting")
    if days is not None and np.isfinite(days):
        note = f"last SAR-detected wetting {days:.0f} d before analysis ({ctx.get('last_wetting')})"
        if ctx.get("detection_weak_since"):
            note += ", detection weak under dense canopy since then"
        notes.append(note)
    elif ctx.get("season_wetting_checked"):
        notes.append("no SAR-detected wetting this season")
    return notes


def label_zones(
    stats: list[ZoneStats], sar_confidence: float, context: dict[int, dict[str, Any]] | None = None
) -> tuple[list[ZoneLabel], bool]:
    """Assign agronomic meaning to zones from effect sizes; returns (labels, field_is_homogeneous).

    * Water deficit combines canopy water beyond biomass (NDMI residual and its trend) with SAR
      surface wetness. The SAR terms are weighted by the field's soil-visibility confidence (WCM
      tau^2), so dense canopies shift the weight to optical evidence.
    * Waterlogging must be shown while the soil was visible: wetness persisting over the current
      season's soil-visible acquisitions (tau^2 >= 0.5, ``ssm_visible``), plus recent wetness and
      chlorophyll loss (NDRE). Recent wetness alone under dense canopy is not enough, because
      canopy senescence also raises VV.
    * Salinity risk requires a bright bare-soil salinity index together with low vigour.
    * ``context`` adds per-zone phenology offsets and wetting recency to the diagnosis text.
    """
    w_sar = float(np.clip(sar_confidence if np.isfinite(sar_confidence) else 0.2, 0.2, 1.0))
    rows = []
    for s in stats:
        e = s.effect
        g = lambda k, e=e: e.get(k, float("nan"))  # noqa: E731
        deficit = _wmean(
            [
                (-g("ndmi_resid"), 1.0),
                (-g("ndmi_resid_slope"), 0.5),
                (-g("ssm_now"), w_sar),
                (-g("ssm_30d"), 0.5 * w_sar),
            ]
        )
        vigour = _wmean([(g("msavi2"), 1.0), (g("ndre"), 1.0)])
        wl_terms = [g("ssm_visible"), g("ssm_30d"), -g("ndre")]
        waterlog = float(min(wl_terms)) if all(np.isfinite(wl_terms)) else float("nan")
        sal_ev = (
            np.nanmax([g("si_bare"), g("bi_bare")]) if np.isfinite([g("si_bare"), g("bi_bare")]).any() else float("nan")
        )
        salinity = min(sal_ev, -vigour) if np.isfinite(sal_ev) and np.isfinite(vigour) else float("nan")
        sar_wet = _wmean([(g("ssm_now"), 1.0), (g("ssm_30d"), 1.0)])
        rows.append((s, deficit, vigour, waterlog, salinity, sar_wet))

    labels: list[ZoneLabel] = []
    remaining = []
    for s, deficit, vigour, waterlog, salinity, sar_wet in rows:
        ctx_notes = _context_notes((context or {}).get(s.zone))
        wl_ok = np.isfinite(waterlog) and waterlog >= 0.5
        sal_ok = np.isfinite(salinity) and salinity >= 0.5
        if wl_ok or sal_ok:
            parts = []
            if wl_ok:
                parts.append(
                    f"waterlogging: wetness persisting while soil visible (d={s.effect.get('ssm_visible', float('nan')):+.2f}) "
                    f"and recently (d={s.effect.get('ssm_30d', float('nan')):+.2f}) with chlorophyll loss (NDRE d={s.effect.get('ndre', float('nan')):+.2f})"
                )
            if sal_ok:
                parts.append(
                    f"salinity risk: bright bare-soil salinity index (d={max(s.effect.get('si_bare', -9), s.effect.get('bi_bare', -9)):+.2f}) with low vigour"
                )
            strength = max(waterlog if wl_ok else -9, salinity if sal_ok else -9)
            labels.append(
                ZoneLabel(
                    s.zone,
                    "",
                    "anomaly",
                    SEMANTIC["anomaly"],
                    "; ".join(parts + ctx_notes),
                    _confidence(strength),
                    deficit,
                    vigour,
                    {"waterlogging": waterlog, "salinity": salinity},
                )
            )
        else:
            remaining.append((s, deficit, vigour, sar_wet, ctx_notes))

    remaining.sort(key=lambda r: r[1] if np.isfinite(r[1]) else -9, reverse=True)
    for rank, (s, deficit, vigour, sar_wet, ctx_notes) in enumerate(remaining):
        d = deficit if np.isfinite(deficit) else 0.0
        resid = s.effect.get("ndmi_resid", float("nan"))
        slope = s.effect.get("ndmi_resid_slope", float("nan"))
        sar_conflict = np.isfinite(sar_wet) and sar_wet >= 0.5 and np.isfinite(resid) and resid <= -0.5
        if (rank == 0 and d >= 0.5) or d >= 0.8:
            key = "severe"
            diag = (
                f"canopy-water deficit beyond biomass (NDMI-residual d={resid:+.2f}"
                + (f", {'drying' if slope < 0 else 'stable'} trend" if np.isfinite(slope) else "")
                + ")"
            )
        elif d >= 0.2:
            key = "emerging"
            diag = f"moderate water-deficit evidence (deficit score {d:+.2f})"
        elif np.isfinite(vigour) and vigour <= -0.5:
            key = "emerging"
            diag = f"low vigour (d={vigour:+.2f}) without water-deficit evidence; non-water cause likely"
        else:
            key = "optimal"
            diag = f"canopy water and vigour at or above field level (deficit score {d:+.2f}, vigour {vigour:+.2f})"
        if sar_conflict:
            diag += f"; SAR surface wetness ambiguous under dense canopy (soil visibility tau2 {sar_confidence:.2f})"
        elif key != "severe":
            now = s.effect.get("ssm_now", float("nan"))
            if np.isfinite(now) and abs(now) >= 0.8:
                diag += f"; SAR surface currently {'wetter' if now > 0 else 'drier'} than field (SSM d={now:+.2f}, tau2 {sar_confidence:.2f})"
        labels.append(
            ZoneLabel(
                s.zone,
                "",
                key,
                SEMANTIC[key],
                "; ".join([diag, *ctx_notes]),
                _confidence(max(abs(d), abs(vigour) if np.isfinite(vigour) else 0)),
                deficit,
                vigour,
                {"deficit": deficit, "vigour": vigour, "sar_wetness": sar_wet},
            )
        )

    order = {"anomaly": 0, "severe": 1, "emerging": 2, "optimal": 3}
    labels.sort(key=lambda z: (order[z.label_key], -(z.deficit_score if np.isfinite(z.deficit_score) else -9)))
    for i, z in enumerate(labels, start=1):
        z.zone_id = f"Z{i}"
    key_feats = ("ndmi_resid", "msavi2", "ndre", "ssm_now", "ssm_30d")
    max_effect = max(
        (abs(s.effect.get(k, 0.0)) for s in stats for k in key_feats if np.isfinite(s.effect.get(k, np.nan))),
        default=0.0,
    )
    return labels, bool(max_effect < 0.2)


# --------------------------------------------------------------------------- vectorisation
def vectorize_zones(
    labels: np.ndarray, affine: Any, field_utm: Any, to_wgs84: Any, properties: dict[int, dict[str, Any]]
) -> dict[str, Any]:
    """Zone raster to a WGS84 GeoJSON FeatureCollection, clipped to the field boundary."""
    groups: dict[int, list] = {}
    for geom, val in rio_features.shapes(labels.astype(np.int32), mask=labels >= 0, transform=affine, connectivity=8):
        groups.setdefault(int(val), []).append(shape(geom))
    feats = []
    for z, geoms in sorted(groups.items()):
        merged = unary_union(geoms).intersection(field_utm)
        if merged.is_empty:
            continue
        feats.append(
            {"type": "Feature", "properties": properties.get(z, {"zone": z}), "geometry": mapping(to_wgs84(merged))}
        )
    return {"type": "FeatureCollection", "features": feats}


def silhouette(w: np.ndarray, labels: np.ndarray, max_n: int = 3000, seed: int = 0) -> float:
    if len(np.unique(labels)) < 2:
        return float("nan")
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(w), size=min(max_n, len(w)), replace=False)
    if len(np.unique(labels[idx])) < 2:
        return float("nan")
    return float(silhouette_score(w[idx], labels[idx]))
