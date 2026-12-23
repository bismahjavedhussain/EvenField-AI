"""Killa grid and irrigation units of a canal-colony farm (v2, WP4).

**Grid.** Canal-colony land in Punjab was surveyed into murabbas (squares) of 25 killas. Each killa is one acre,
36 x 40 karam (198 x 220 ft), and they are laid out five by five, so a murabba measures 1,100 x 990 ft. The
pilot farm was digitised along two adjacent murabbas. :func:`killa_grid` divides the minimum rotated rectangle
of the farm's outer ring into ``n_short`` x ``n_long`` killas, numbered from the inlet corner, and clips them
to the farm polygon, hole included. Clipped slivers under 0.1 acre are merged into the neighbour they share the
longest edge with.

**Properties.** :func:`patch_killa_weights` gives the area overlap of every 40 m model patch with every killa
inside the field. Each killa is then given the lasting properties available:
* TAW from the SoilGrids prior;
* v1 zone membership (majority of its 10 m pixels);
* the bare-soil salinity indices SI and BI;
* the radar wetting-uniformity index.

**Units.** :func:`irrigation_units` forms contiguous units by spatially constrained Ward clustering
(rook adjacency between killas) of the standardised properties. Units are numbered head to tail from the inlet.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import rasterio
import rasterio.features
from shapely.geometry import MultiPolygon, Polygon, mapping
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from sklearn.cluster import AgglomerativeClustering

ACRE_M2 = 4046.8564224


@dataclass
class Killa:
    id: str  # "M1-07": murabba 1, killa 7
    murabba: int
    number: int  # 1..25 within the murabba, numbered from the inlet corner
    i: int  # cell index along the long axis (from the inlet)
    j: int  # cell index along the short axis
    geom: BaseGeometry  # clipped to the farm (UTM)
    full_area_m2: float  # the uncut cell
    head_rank: int = 0

    @property
    def area_m2(self) -> float:
        return float(self.geom.area)

    @property
    def acres(self) -> float:
        return self.area_m2 / ACRE_M2

    @property
    def label(self) -> str:
        return f"{self.murabba}/{self.number}"


def _corners(rect: Polygon) -> np.ndarray:
    return np.asarray(rect.exterior.coords)[:4]


def grid_frame(outer: Polygon, inlet: str = "north", tie_m: float = 0.5) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Origin and the two edge vectors (long, short) of the outer ring's minimum rotated rectangle.

    The origin is the inlet corner: the corner furthest in the inlet's direction. On a rectangle aligned with the axes
    two corners tie to within rounding, so the corners within ``tie_m`` of the furthest are tied and the westernmost
    (inlet north or south) or northernmost (east or west) of them is taken (docs/farms/DECISIONS.md M24).
    """
    c = _corners(outer.minimum_rotated_rectangle)
    axis, sign = {"north": (1, 1.0), "south": (1, -1.0), "east": (0, 1.0)}.get(inlet, (0, -1.0))
    score = sign * c[:, axis]
    tied = np.where(score >= score.max() - tie_m)[0]
    k = int(tied[np.argmin(c[tied, 0])] if axis == 1 else tied[np.argmax(c[tied, 1])])
    o = c[k]
    e1, e2 = c[(k + 1) % 4] - o, c[(k - 1) % 4] - o
    return (o, e1, e2) if np.linalg.norm(e1) >= np.linalg.norm(e2) else (o, e2, e1)


def killa_grid(
    farm: Polygon | MultiPolygon, n_short: int = 5, n_long: int = 10, inlet: str = "north", min_acre: float = 0.1
) -> list[Killa]:
    outer = Polygon(farm.exterior) if isinstance(farm, Polygon) else Polygon(max(farm.geoms, key=lambda g: g.area))
    o, lv, sv = grid_frame(outer, inlet)
    du, dv = lv / n_long, sv / n_short
    cells: list[Killa] = []
    for i in range(n_long):
        for j in range(n_short):
            p0 = o + i * du + j * dv
            cell = Polygon([p0, p0 + du, p0 + du + dv, p0 + dv])
            clipped = cell.intersection(farm)
            m = 1 + i // 5
            num = (i % 5) * n_short + j + 1
            cells.append(Killa(f"M{m}-{num:02d}", m, num, i, j, clipped, float(cell.area)))
    # merge slivers into the neighbour with the longest shared boundary
    keep = [k for k in cells if k.acres >= min_acre]
    for s in (k for k in cells if k.area_m2 > 0 and k.acres < min_acre):
        best = max(keep, key=lambda k: k.geom.buffer(0.01).intersection(s.geom.buffer(0.01)).area)
        best.geom = unary_union([best.geom, s.geom])
    keep.sort(key=lambda k: (k.i, k.j))
    for r, k in enumerate(keep):
        k.head_rank = r
    return keep


def rook_adjacency(killas: list[Killa], tol_m: float = 1.0) -> np.ndarray:
    """(K, K) 0/1 matrix of killas sharing an edge (not just a corner)."""
    n = len(killas)
    adj = np.zeros((n, n), dtype=int)
    for a in range(n):
        for b in range(a + 1, n):
            shared = killas[a].geom.buffer(tol_m).intersection(killas[b].geom.buffer(tol_m))
            if shared.area > 20.0 * tol_m:  # an edge overlap, not a corner touch
                adj[a, b] = adj[b, a] = 1
    return adj


def patch_killa_weights(patch_polys: list[Polygon], killas: list[Killa], farm: BaseGeometry) -> np.ndarray:
    """(P, K): share of each patch's in-field area that lies in each killa (rows sum to 1 for in-field patches)."""
    w = np.zeros((len(patch_polys), len(killas)))
    for p, poly in enumerate(patch_polys):
        inside = poly.intersection(farm)
        if inside.area <= 0:
            continue
        for k, kl in enumerate(killas):
            w[p, k] = inside.intersection(kl.geom).area
        w[p] /= max(w[p].sum(), 1e-9)
    return w


def raster_means(killas: list[Killa], tif: str, bands: list[str]) -> dict[str, np.ndarray]:
    """Mean of each named band over each killa's 10 m pixels."""
    out: dict[str, np.ndarray] = {}
    with rasterio.open(tif) as src:
        names = list(src.descriptions)
        for b in bands:
            arr = src.read(names.index(b) + 1).astype(float)
            vals = []
            for k in killas:
                m = rasterio.features.geometry_mask([mapping(k.geom)], arr.shape, src.transform, invert=True)
                v = arr[m & np.isfinite(arr)]
                vals.append(float(np.nanmean(v)) if v.size else np.nan)
            out[b] = np.asarray(vals)
    return out


def standardise(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    x = np.where(np.isfinite(x), x, np.nanmean(x))
    sd = x.std()
    return (x - x.mean()) / sd if sd > 1e-9 else np.zeros_like(x)


def irrigation_units(killas: list[Killa], features: np.ndarray, k: int, adjacency: np.ndarray) -> np.ndarray:
    """(K,) unit index per killa, 0 = nearest the inlet; contiguous by construction (connectivity-constrained Ward)."""
    if k == 1:
        return np.zeros(len(killas), dtype=int)
    labels = AgglomerativeClustering(n_clusters=k, linkage="ward", connectivity=adjacency).fit_predict(features)
    first = {lab: min(killas[i].head_rank for i in np.where(labels == lab)[0]) for lab in set(labels)}
    order = {lab: r for r, lab in enumerate(sorted(first, key=first.get))}
    return np.array([order[lab] for lab in labels])


def is_contiguous(unit_of: np.ndarray, adjacency: np.ndarray) -> bool:
    for u in set(unit_of.tolist()):
        idx = np.where(unit_of == u)[0]
        seen, stack = {idx[0]}, [idx[0]]
        while stack:
            a = stack.pop()
            for b in np.where(adjacency[a] > 0)[0]:
                if unit_of[b] == u and b not in seen:
                    seen.add(b)
                    stack.append(b)
        if len(seen) != len(idx):
            return False
    return True


def zone_shares(killas: list[Killa], zones: list[tuple[str, BaseGeometry]]) -> np.ndarray:
    """(K, Z) share of each killa's area in each v1 management zone polygon."""
    out = np.zeros((len(killas), len(zones)))
    for i, k in enumerate(killas):
        for z, (_, g) in enumerate(zones):
            out[i, z] = k.geom.intersection(g).area
        out[i] /= max(out[i].sum(), 1e-9)
    return out


def _connected(members: set[int], adjacency: np.ndarray) -> bool:
    if not members:
        return True
    start = next(iter(members))
    seen, stack = {start}, [start]
    while stack:
        a = stack.pop()
        for b in np.where(adjacency[a] > 0)[0]:
            if b in members and b not in seen:
                seen.add(int(b))
                stack.append(int(b))
    return len(seen) == len(members)


def balance_units(
    unit_of: np.ndarray, areas: np.ndarray, features: np.ndarray, adjacency: np.ndarray, tol: float = 0.25
) -> np.ndarray:
    """Local search that equalises unit areas while keeping every unit contiguous.

    Each step moves one boundary killa to a neighbouring unit: the move that most reduces
    sum_u (area_u - mean)^2. Ties go to the killa closest in feature space to the receiving unit. The search
    stops when every unit is within ``tol`` of the mean area, or when no move reduces the imbalance."""
    lab = np.asarray(unit_of).copy()
    k = int(lab.max()) + 1
    if k == 1:
        return lab
    target = areas.sum() / k
    for _ in range(20 * len(lab)):
        unit_area = np.array([areas[lab == u].sum() for u in range(k)])
        if np.all(np.abs(unit_area - target) <= tol * target):
            break
        best, best_score = None, -np.inf
        for i in range(len(lab)):
            donor = int(lab[i])
            nbrs = lab[np.where(adjacency[i] > 0)[0]]
            for nb in set(nbrs.tolist()) - {donor}:
                gain = (unit_area[donor] - target) ** 2 + (unit_area[nb] - target) ** 2
                gain -= (unit_area[donor] - areas[i] - target) ** 2 + (unit_area[nb] + areas[i] - target) ** 2
                if gain <= 1e-9:
                    continue
                rest = set(np.where(lab == donor)[0].tolist()) - {i}
                if not rest or not _connected(rest, adjacency):
                    continue
                # compactness: prefer killas more attached to the receiving unit than to their own
                attach = float(np.sum(nbrs == nb) - np.sum(nbrs == donor))
                similar = -float(np.sum((features[i] - features[lab == nb].mean(0)) ** 2))
                score = gain / target**2 + 0.5 * attach + 0.05 * similar
                if score > best_score:
                    best, best_score = (i, nb), score
        if best is None:
            break
        lab[best[0]] = best[1]
    return smooth_units(lab, areas, adjacency, tol)


def smooth_units(lab: np.ndarray, areas: np.ndarray, adjacency: np.ndarray, tol: float = 0.25) -> np.ndarray:
    """Absorb protrusions: a killa with more rook neighbours in another unit than in its own moves there, as long
    as both units stay contiguous and within ``tol`` of the mean area."""
    lab = lab.copy()
    k = int(lab.max()) + 1
    target = areas.sum() / k
    for _ in range(3 * len(lab)):
        moved = False
        for i in range(len(lab)):
            nbrs = lab[np.where(adjacency[i] > 0)[0]]
            own = int(np.sum(nbrs == lab[i]))
            counts = {int(u): int(np.sum(nbrs == u)) for u in set(nbrs.tolist()) - {int(lab[i])}}
            if not counts:
                continue
            nb, cnt = max(counts.items(), key=lambda kv: kv[1])
            if cnt <= own:
                continue
            donor = int(lab[i])
            a_d, a_r = areas[lab == donor].sum() - areas[i], areas[lab == nb].sum() + areas[i]
            if abs(a_d - target) > tol * target or abs(a_r - target) > tol * target:
                continue
            rest = set(np.where(lab == donor)[0].tolist()) - {i}
            if rest and _connected(rest, adjacency):
                lab[i] = nb
                moved = True
        if not moved:
            break
    return lab


def relabel_head_to_tail(unit_of: np.ndarray, killas: list[Killa]) -> np.ndarray:
    first = {u: min(killas[i].head_rank for i in np.where(unit_of == u)[0]) for u in set(unit_of.tolist())}
    order = {u: r for r, u in enumerate(sorted(first, key=first.get))}
    return np.array([order[u] for u in unit_of])
