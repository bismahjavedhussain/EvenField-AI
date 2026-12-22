"""Hourly irrigation scheduler: the stochastic MILP of the v2 brief, section 8 (v2, WP5).

For units u, plan hours h (issue time onwards, local time), plan days d = 0..7 and scenarios s:

    minimise  price_wheat * (1/S) sum_s,u,d acres_u * w[u,d,s] * z[u,d,s]        expected value of wheat lost
              + sum_h,u x[u,h] * (energy cost per pump hour + lambda_gw * Q_h)    pumping cost and water price
              + c_switch * sum k[u,h]                                            moving the water between units
              (+ the CVaR of the scenario loss at level alpha, in the cautious setting)
    s.t.      sum_u x[u,h] <= 1,   sum_u y[u,h] <= 1                             one pump, one canal turn
              g[u,d] = 1000 * sum_{h in d} (x[u,h] Q_h + y[u,h] C_h) / A_u <= d_max     gross depth, mm per day
              r[u,d,s] <= eta * g[u,d];   r[u,d,s] <= D[u,d-1,s] + ETc - Peff      storage within the deficit
              D[u,0,s] >= D0[u,s] - r[u,0,s];   D[u,d,s] >= D[u,d-1,s] + ETc - Peff - r[u,d,s]
              z[u,d,s] >= D[u,d,s] - RAW[u,d,s];   k[u,h] >= x[u,h] - x[u,h-1];   all >= 0, x, y binary

Stress term. Above RAW the FAO-56 stress coefficient falls linearly to 0 at TAW, so a day's relative ET
deficit is z / (TAW - RAW). FAO-33's 1 - Ya/Ym = Ky (1 - ETa/ETc), with each day weighted by its share of
seasonal ETc, makes the loss linear in z: w = Ky Ym ETc / (ETc_season (TAW - RAW)), in maunds per acre per mm.
The surrogate ignores the slowing of ET under stress, so every plan is re-scored with the full simulator
(:mod:`evenfield.decision.accounting`).

Terminal value. A 7-day objective would ignore the water left in the root zone at the end of the week. The
depletion left on the last day is therefore charged at the cost of pumping that water later (``terminal_cost``,
PKR per mm-acre; zero near maturity). Deferring a refill pays only when rain is likely to replace it.

End of the season. Once the plan reaches the irrigation cut-off, no later plan can water, so the depletion left on
the last day must carry the crop to maturity. The days after the horizon are then scored like the days inside it:
in blocks of up to four days, each at its midpoint, depletion grows by the last day's crop ET with no rain, against
the last day's stress line, with the last day's loss weight (``tail_days``, ``tail_mid``; docs/farms/DECISIONS.md, M16).
The terminal value is then zero, since the water cannot be replaced.

Stress groups. Each unit's patches are split into K groups by how far their depletion sits from the unit mean.
Each group is scored at its own offset, z[u,k,d,s] >= D[u,d,s] + dev[u,k,s] - RAW[u,k,d,s], weighted by its
area share. A unit whose average is below RAW while half its patches are above it then still counts as
stressed: the loss is convex in depletion. Water and storage stay at unit level.

Binaries exist only for hours when the pump (or canal) delivers water, which keeps grid and solar problems
small. Solved with ``scipy.optimize.milp`` (HiGHS), with a time limit and relative gap; if the solver returns
no solution, :func:`heuristic` serves units in order of expected loss avoided per pump-hour.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from evenfield.decision.capacity import Supply

MILP_STATUS = {0: "optimal", 1: "time or iteration limit (best solution found)", 2: "infeasible", 3: "unbounded"}


@dataclass
class ScheduleProblem:
    supply: Supply
    unit_ids: list[str]
    unit_area_m2: np.ndarray  # (U,)
    d0: np.ndarray  # (U, S) end of day 0 depletion before any irrigation (mm)
    etc: np.ndarray  # (U, D, S) unstressed crop ET (mm/day); the day-0 column is not used in the balance
    peff: np.ndarray  # (U, D, S) effective rain (mm/day)
    raw: np.ndarray  # (U, D, S) stress line (mm)
    w: np.ndarray  # (U, D, S) maunds per acre per mm above RAW
    eta: float = 0.60
    d_max: float = 75.0
    price_wheat: float = 3500.0
    groundwater_price: float = 0.0  # PKR per m3
    switch_cost: float = 200.0
    risk: str = "balanced"  # balanced | cautious | water-saving
    cvar_alpha: float = 0.9
    cvar_weight: float = 1.0
    time_limit: float = 60.0
    mip_gap: float = 0.01
    forbid_hours: np.ndarray | None = None  # (U, H) bool: hours a unit may not be pumped (policy constraints)
    terminal_cost: float = 0.0  # PKR per mm-acre of depletion left at the end of the horizon (replacement cost)
    day0_et: bool = False  # True when plan day 0 is a whole day with crop ET (the season replay issues at 00:00)
    group_dev: np.ndarray | None = None  # (U, K, S) depletion of each stress group minus the unit mean (mm)
    group_raw: np.ndarray | None = None  # (U, K, D, S) stress line of each group (mm)
    group_share: np.ndarray | None = None  # (U, K) area share of each group in its unit
    tail_days: np.ndarray | None = None  # (B,) days in each block after the horizon, up to maturity (after the cut-off)
    tail_mid: np.ndarray | None = None  # (B,) each block's midpoint, in days after the plan's last day

    @property
    def n_tail(self) -> int:
        return 0 if self.tail_days is None else len(self.tail_days)

    @property
    def n_units(self) -> int:
        return len(self.unit_ids)

    @property
    def n_scen(self) -> int:
        return self.d0.shape[1]

    @property
    def unit_acres(self) -> np.ndarray:
        return self.unit_area_m2 / 4046.8564224


@dataclass
class Schedule:
    x: np.ndarray  # (U, H) pump serves unit u in hour h
    y: np.ndarray  # (U, H) canal serves unit u in hour h
    g: np.ndarray  # (U, D) gross depth per day (mm)
    method: str
    status: str
    objective: float | None = None
    mip_gap: float | None = None
    solve_seconds: float = 0.0
    parts: dict[str, float] = field(default_factory=dict)

    @property
    def pump_hours(self) -> float:
        return float(self.x.sum())

    def volume_m3(self, supply: Supply) -> tuple[float, float]:
        """(pumped, canal) water in m3."""
        return float((self.x * supply.pump_m3h[None]).sum()), float((self.y * supply.canal_m3h[None]).sum())


class _Vars:
    def __init__(self) -> None:
        self.n = 0
        self.lb: list[np.ndarray] = []
        self.ub: list[np.ndarray] = []
        self.integ: list[np.ndarray] = []

    def add(self, shape: tuple[int, ...], lb: float, ub: float, integer: bool = False) -> np.ndarray:
        size = int(np.prod(shape)) if shape else 1
        idx = np.arange(self.n, self.n + size).reshape(shape)
        self.n += size
        self.lb.append(np.full(size, lb, dtype=float))
        self.ub.append(np.full(size, ub, dtype=float))
        self.integ.append(np.full(size, 1 if integer else 0, dtype=int))
        return idx


class _Rows:
    def __init__(self) -> None:
        self.r: list[int] = []
        self.c: list[int] = []
        self.v: list[float] = []
        self.lb: list[float] = []
        self.ub: list[float] = []

    def add(self, cols, vals, lb: float, ub: float) -> None:
        row = len(self.lb)
        cols = np.atleast_1d(cols)
        vals = np.broadcast_to(np.atleast_1d(np.asarray(vals, dtype=float)), cols.shape)
        self.r.extend([row] * len(cols))
        self.c.extend(int(x) for x in cols)
        self.v.extend(float(x) for x in vals)
        self.lb.append(lb)
        self.ub.append(ub)


def solve(p: ScheduleProblem) -> Schedule:
    sup = p.supply
    n_u, n_s, n_d, n_h = p.n_units, p.n_scen, p.etc.shape[1], sup.n_hours
    pump_h = np.where(sup.pump_m3h > 1e-9)[0]
    canal_h = np.where(sup.canal_m3h > 1e-9)[0]
    v = _Vars()
    x = v.add((n_u, len(pump_h)), 0, 1, integer=True)
    y = v.add((n_u, len(canal_h)), 0, 1, integer=True)
    k = v.add((n_u, len(pump_h)), 0, np.inf)
    g = v.add((n_u, n_d), 0, p.d_max)
    r = v.add((n_u, n_d, n_s), 0, np.inf)
    dd = v.add((n_u, n_d, n_s), 0, np.inf)
    groups = p.group_dev is not None
    n_k = p.group_dev.shape[1] if groups else 1
    z = v.add((n_u, n_k, n_d, n_s), 0, np.inf)
    n_b = p.n_tail
    zt = v.add((n_u, n_k, n_b, n_s), 0, np.inf) if n_b else None  # stress after the horizon, to maturity
    cautious = p.risk == "cautious"
    if cautious:
        eta_c = v.add((), -np.inf, np.inf)
        xi = v.add((n_s,), 0, np.inf)
    lb, ub = np.concatenate(v.lb), np.concatenate(v.ub)
    integ = np.concatenate(v.integ)
    if p.forbid_hours is not None:
        for u in range(n_u):
            for j, h in enumerate(pump_h):
                if p.forbid_hours[u, h]:
                    ub[x[u, j]] = 0.0

    c = np.zeros(v.n)
    acres = p.unit_acres
    loss_coef = p.price_wheat * acres[:, None, None] * p.w  # (U, D, S) PKR per mm above RAW
    if p.risk == "water-saving" and p.groundwater_price <= 0:
        raise ValueError("the water-saving setting needs a positive groundwater price")
    share = p.group_share if groups else np.ones((n_u, 1))
    zcoef = loss_coef[:, None, :, :] * share[:, :, None, None]  # (U, K, D, S)
    c[z] = zcoef / n_s
    if n_b:  # each block counts its days at the last day's loss weight
        tcoef = (
            loss_coef[:, None, -1, None, :] * share[:, :, None, None] * p.tail_days[None, None, :, None]
        )  # (U,K,B,S)
        c[zt] = tcoef / n_s
    c[x] = (sup.rates.cost_pkr_per_h + p.groundwater_price * sup.pump_m3h[pump_h])[None, :] + 1e-3 * pump_h[None, :]
    c[y] = 1e-3 * canal_h[None, :]  # canal water is free; a tiny time preference breaks ties toward early hours
    c[k] = p.switch_cost
    if p.terminal_cost > 0:  # water not pumped now must be pumped later unless rain replaces it
        c[dd[:, n_d - 1, :]] += p.terminal_cost * acres[:, None] / n_s
    if cautious:
        c[eta_c] = p.cvar_weight
        c[xi] = p.cvar_weight / ((1.0 - p.cvar_alpha) * n_s)

    rows = _Rows()
    for j in range(len(pump_h)):  # one pump
        rows.add(x[:, j], 1.0, -np.inf, 1.0)
    for j in range(len(canal_h)):  # one canal turn
        rows.add(y[:, j], 1.0, -np.inf, 1.0)
    for u in range(n_u):  # gross depth per day
        scale = 1000.0 / p.unit_area_m2[u]
        for d in range(n_d):
            jp = np.where(sup.day[pump_h] == d)[0]
            jc = np.where(sup.day[canal_h] == d)[0]
            cols = np.concatenate([[g[u, d]], x[u, jp], y[u, jc]])
            vals = np.concatenate([[1.0], -scale * sup.pump_m3h[pump_h[jp]], -scale * sup.canal_m3h[canal_h[jc]]])
            rows.add(cols, vals, 0.0, 0.0)
    for u in range(n_u):
        for s in range(n_s):
            for d in range(n_d):
                rows.add([r[u, d, s], g[u, d]], [1.0, -p.eta], -np.inf, 0.0)  # r <= eta g
                if d == 0:
                    pre0 = p.d0[u, s] + (p.etc[u, 0, s] - p.peff[u, 0, s] if p.day0_et else 0.0)
                    ub[r[u, 0, s]] = max(pre0, 0.0)  # storage within the deficit
                    rows.add([dd[u, 0, s], r[u, 0, s]], [1.0, 1.0], pre0, np.inf)
                else:
                    net = p.etc[u, d, s] - p.peff[u, d, s]
                    rows.add([r[u, d, s], dd[u, d - 1, s]], [1.0, -1.0], -np.inf, net)
                    rows.add([dd[u, d, s], dd[u, d - 1, s], r[u, d, s]], [1.0, -1.0, 1.0], net, np.inf)
                for kk in range(n_k):  # each stress group sits at a fixed offset from the unit mean
                    dev = p.group_dev[u, kk, s] if groups else 0.0
                    raw_g = p.group_raw[u, kk, d, s] if groups else p.raw[u, d, s]
                    rows.add([z[u, kk, d, s], dd[u, d, s]], [1.0, -1.0], dev - raw_g, np.inf)
            for kk in range(n_k if n_b else 0):  # after the horizon: no water, the last day's ET and stress line
                dev = p.group_dev[u, kk, s] if groups else 0.0
                raw_g = p.group_raw[u, kk, n_d - 1, s] if groups else p.raw[u, n_d - 1, s]
                for b in range(n_b):
                    grow = p.tail_mid[b] * p.etc[u, n_d - 1, s]
                    rows.add([zt[u, kk, b, s], dd[u, n_d - 1, s]], [1.0, -1.0], dev + grow - raw_g, np.inf)
    for u in range(n_u):  # switches: a new run of unit u starts
        for j, h in enumerate(pump_h):
            if j > 0 and pump_h[j - 1] == h - 1:
                rows.add([k[u, j], x[u, j], x[u, j - 1]], [1.0, -1.0, 1.0], 0.0, np.inf)
            else:
                rows.add([k[u, j], x[u, j]], [1.0, -1.0], 0.0, np.inf)
    if cautious:  # xi_s >= loss_s - eta_c
        for s in range(n_s):
            cols = np.concatenate([[xi[s], eta_c], z[:, :, :, s].ravel()])
            vals = np.concatenate([[1.0, 1.0], -zcoef[:, :, :, s].ravel()])
            if n_b:
                cols = np.concatenate([cols, zt[:, :, :, s].ravel()])
                vals = np.concatenate([vals, -tcoef[:, :, :, s].ravel()])
            rows.add(cols, vals, 0.0, np.inf)

    a_mat = coo_matrix((rows.v, (rows.r, rows.c)), shape=(len(rows.lb), v.n)).tocsr()
    t = time.perf_counter()
    res = milp(
        c,
        integrality=integ,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(a_mat, np.array(rows.lb), np.array(rows.ub)),
        options={"time_limit": p.time_limit, "mip_rel_gap": p.mip_gap, "disp": False},
    )
    dt = time.perf_counter() - t
    if res.x is None:
        sched = heuristic(p)
        sched.status = f"{MILP_STATUS.get(res.status, res.message)}; heuristic fallback"
        sched.solve_seconds = dt
        return sched
    sol = res.x
    xs = np.zeros((n_u, n_h))
    ys = np.zeros((n_u, n_h))
    xs[:, pump_h] = np.round(sol[x])
    ys[:, canal_h] = np.round(sol[y])
    exp_loss = float((zcoef * sol[z]).sum() / n_s)
    tail_loss = float((tcoef * sol[zt]).sum() / n_s) if n_b else 0.0
    parts = {
        "expected_loss_pkr": exp_loss,
        "expected_loss_maunds": exp_loss / p.price_wheat,
        "energy_pkr": float(xs.sum() * sup.rates.cost_pkr_per_h),
        "groundwater_pkr": float(p.groundwater_price * (xs * sup.pump_m3h[None]).sum()),
        "switches": float(sol[k].sum()),
        "terminal_pkr": float(p.terminal_cost * (acres[:, None] * sol[dd[:, n_d - 1, :]]).sum() / n_s),
        "tail_loss_pkr": tail_loss,
    }
    if cautious:
        parts["cvar_pkr"] = float(sol[eta_c] + sol[xi].sum() / ((1.0 - p.cvar_alpha) * n_s))
    return Schedule(
        x=xs,
        y=ys,
        g=sol[g].reshape(n_u, n_d),
        method="milp",
        status=MILP_STATUS.get(res.status, str(res.message)),
        objective=float(res.fun),
        mip_gap=float(getattr(res, "mip_gap", np.nan) or 0.0),
        solve_seconds=dt,
        parts=parts,
    )


def heuristic(p: ScheduleProblem) -> Schedule:
    """Serve units in order of expected loss avoided per pump-hour: each in turn gets a full refill (up to
    ``d_max`` gross) from the first free pump hours."""
    sup = p.supply
    n_u, n_d, n_h = p.n_units, p.etc.shape[1], sup.n_hours
    rated = sup.rates.rated_m3h
    need_mm = np.minimum(np.median(p.d0, axis=1) / p.eta, p.d_max)  # gross mm for a full refill
    hours_needed = need_mm * p.unit_area_m2 / 1000.0 / max(rated, 1e-9)
    loss = (p.price_wheat * p.unit_acres[:, None, None] * p.w * np.maximum(p.d0[:, None, :] - p.raw, 0)).mean(2).sum(1)
    order = np.argsort(-loss / np.maximum(hours_needed, 1e-9))
    xs = np.zeros((n_u, n_h))
    free = sup.pump_m3h > 1e-9
    for u in order:
        vol = need_mm[u] * p.unit_area_m2[u] / 1000.0
        for h in np.where(free)[0]:
            if vol <= 0:
                break
            xs[u, h] = 1.0
            free[h] = False
            vol -= sup.pump_m3h[h]
    g = np.zeros((n_u, n_d))
    for d in range(n_d):
        sel = sup.day == d
        g[:, d] = 1000.0 * (xs[:, sel] * sup.pump_m3h[sel][None]).sum(1) / p.unit_area_m2
    return Schedule(x=xs, y=np.zeros((n_u, n_h)), g=np.minimum(g, p.d_max), method="heuristic", status="heuristic")
