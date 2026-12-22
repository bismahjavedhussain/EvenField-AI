"""Hourly supply, the MILP scheduler, the action layer and the sequential policies (v2, WP5)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from evenfield.decision import actions as act
from evenfield.decision import policies as pol
from evenfield.decision.capacity import build_supply, solar_fraction
from evenfield.decision.plan_inputs import FarmUnits
from evenfield.decision.scheduler import ScheduleProblem, solve
from evenfield.registry import Assumptions

A = Assumptions()
START = pd.Timestamp("2026-03-10 06:00")  # a Tuesday


def test_supply_windows_and_canal_turn() -> None:
    diesel = build_supply("diesel", START, A)
    assert diesel.n_hours == 168 and np.all(diesel.pump_m3h == pytest.approx(28.3 * 3.6))
    assert diesel.day[0] == 0 and diesel.day[17] == 0 and diesel.day[18] == 1 and diesel.day[-1] == 7
    grid = build_supply("grid", START, A)
    on = grid.pump_m3h > 0
    assert on.sum() == 7 * 8 or on.sum() == 7 * 8 - 2  # 8 h a day from 22:00 (the last window is cut at 06:00)
    assert set(grid.hours[on].hour) <= {22, 23, 0, 1, 2, 3, 4, 5}
    canal = build_supply("diesel", START, A, canal=True)
    turn = canal.hours[canal.canal_m3h > 0]
    assert len(turn) == 3 and turn[0] == pd.Timestamp("2026-03-11 22:00")  # Wednesday night, 22:00-01:00
    assert canal.canal_m3h.max() == pytest.approx(56.6 * 3.6)


def test_solar_fraction() -> None:
    f = solar_fraction(np.array([0.0, 50.0, 100.0, 350.0, 700.0, 900.0]), A)
    np.testing.assert_allclose(f, [0, 0, 100 / 700, 0.5, 1.0, 1.0])


def tiny_problem(d0: float, n_s: int = 3, hours: int = 48) -> ScheduleProblem:
    sup = build_supply("diesel", START, A, n_hours=hours)
    n_d = sup.n_days
    rng = np.random.default_rng(0)
    area = np.array([2.0, 2.0]) * 4046.8564224
    return ScheduleProblem(
        supply=sup,
        unit_ids=["U1", "U2"],
        unit_area_m2=area,
        d0=np.array([[d0] * n_s, [d0 - 30.0] * n_s]),
        etc=np.full((2, n_d, n_s), 5.0),
        peff=np.zeros((2, n_d, n_s)),
        raw=np.full((2, n_d, n_s), 90.0) + rng.normal(0, 2, (2, n_d, n_s)),
        w=np.full((2, n_d, n_s), 0.01),
        price_wheat=3500.0,
        switch_cost=200.0,
        time_limit=30.0,
    )


def test_milp_respects_constraints_and_economics() -> None:
    p = tiny_problem(d0=120.0)
    s = solve(p)
    assert s.method == "milp" and s.status.startswith("optimal")
    assert np.all(s.x.sum(0) <= 1 + 1e-9)  # one pump
    assert np.all(s.x[:, p.supply.pump_m3h == 0] == 0)
    assert np.all(s.g <= p.d_max + 1e-6)
    assert s.x[0].sum() > 0  # the stressed unit is served
    calm = solve(tiny_problem(d0=10.0))
    assert calm.x.sum() == 0  # nothing near the stress line: pumping is not worth the diesel


def test_surrogate_matches_milp_objective() -> None:
    p = tiny_problem(d0=120.0)
    s = solve(p)
    loss = pol.evaluate_surrogate(p, s.g).mean()
    assert loss == pytest.approx(s.parts["expected_loss_pkr"], rel=1e-4, abs=1.0)


def test_tail_blocks_start_at_the_irrigation_cutoff() -> None:
    """After the cut-off no later plan can water: the days to maturity are scored in blocks (M16)."""
    from evenfield.decision.plan_inputs import tail_blocks

    early = build_supply("diesel", pd.Timestamp("2026-03-10 00:00"), A)  # ends 16 Mar, cut-off 27 Mar
    assert len(tail_blocks(early, A, "2026-04-10")[0]) == 0
    assert len(tail_blocks(early, A, None)[0]) == 0
    late = build_supply("diesel", pd.Timestamp("2026-03-27 00:00"), A)  # ends 2 Apr: 8 days to maturity
    days, mid = tail_blocks(late, A, "2026-04-10")
    np.testing.assert_allclose(days, [4, 4])
    np.testing.assert_allclose(mid, [2.5, 6.5])
    assert days.sum() == (pd.Timestamp("2026-04-10") - late.hours[-1].normalize()).days


def test_the_tail_makes_the_last_plan_fill_the_soil() -> None:
    """With no stress inside the week the plan stays dry, unless the crop must last to maturity without water."""
    dry = tiny_problem(d0=60.0)  # 60 + 5 mm a day stays below the stress line (90) for the whole horizon
    assert solve(dry).x.sum() == 0
    last = tiny_problem(d0=60.0)
    last.tail_days, last.tail_mid = np.array([4.0, 4.0, 4.0, 2.0]), np.array([2.5, 6.5, 10.5, 13.5])
    s = solve(last)
    assert s.status.startswith("optimal") and s.x.sum() > 0 and s.parts["tail_loss_pkr"] >= 0
    # the surrogate (simulated with the same blocks) agrees with the MILP's own loss terms
    loss = pol.evaluate_surrogate(last, s.g).mean()
    assert loss == pytest.approx(s.parts["expected_loss_pkr"] + s.parts["tail_loss_pkr"], rel=1e-4, abs=1.0)


def toy_units() -> FarmUnits:
    k = 6
    w = np.eye(k)
    return FarmUnits(
        k=2,
        unit_ids=["U1", "U2"],
        unit_area_m2=np.array([3, 3]) * 4046.8564224,
        unit_of_patch=np.array([0, 0, 0, 1, 1, 1]),
        killa_ids=[f"K{i}" for i in range(k)],
        killa_area_m2=np.full(k, 4046.8564224),
        killa_unit=np.array([0, 0, 0, 1, 1, 1]),
        killa_order=[[0, 1, 2], [3, 4, 5]],
        killa_labels=[f"1/{i + 1}" for i in range(k)],
        weights=w,
    )


def test_sequential_queue_and_killa_applications() -> None:
    fu = toy_units()
    sup = build_supply("diesel", START, A, n_hours=72)
    sched = pol.sequential_schedule(sup, [(0, 75.0), (1, 40.0)], fu)
    assert np.all(sched.x.sum(0) <= 1)
    vol = sched.x * sup.pump_m3h[None]
    need = np.array([75.0, 40.0]) * fu.unit_area_m2 / 1000.0
    assert np.all(vol.sum(1) >= need - 1e-6) and np.all(vol.sum(1) < need + sup.pump_m3h[0])  # whole hours
    apps, _ = act.killa_applications(sched, sup, fu, g_min=40.0, d_max=75.0)
    assert sum(ap.volume_m3 for ap in apps) == pytest.approx(vol.sum())  # every m3 lands on a killa
    assert all(40.0 <= ap.round_depth_mm <= 75.0 for ap in apps)
    blocks = act.action_blocks(apps, sup, fu)
    b = blocks[0]
    assert b["unit_id"] == "U1" and b["source"] == "tube_well"
    # one cusec for an hour puts ~25 mm on an acre: 75 mm takes about three hours per one-acre killa
    assert b["hours_per_killa"] == pytest.approx(75.0 * 4046.8564224 / 1000.0 / sup.pump_m3h[0], abs=0.05)
    net = act.patch_net_irrigation(apps, sup, fu, eta=0.6)
    assert net.sum() == pytest.approx(0.6 * 1000.0 * vol.sum() / 4046.8564224, rel=1e-6)


def test_light_round_floods_head_killas_at_the_minimum_depth() -> None:
    fu = toy_units()
    sup = build_supply("diesel", START, A, n_hours=24)
    sched = pol.sequential_schedule(sup, [(0, 20.0)], fu)  # less than one basin depth over the unit
    apps, _ = act.killa_applications(sched, sup, fu, g_min=40.0, d_max=75.0)
    got = {ap.killa for ap in apps}
    assert got and max(got) < 2  # only the head killas, each at >= 40 mm
    assert all(ap.round_depth_mm == 40.0 for ap in apps)
