"""The flooded paddy balance, safe AWD's line and the rice crop (docs/crops/DECISIONS.md C10, C11, C13)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from evenfield.physics import fao56_evapotranspiration as f

SOIL = f.SoilHydraulics("loam", 0.25, 0.12, 9.0, 19.0)  # FAO-56 Table 19 midpoints for loam


def _run(n_days: int, rain: np.ndarray, dr0: np.ndarray, paddy: np.ndarray, line: np.ndarray | None = None):
    """Three elements of transplanted rice on the paddy keys; ``paddy`` (3,) says which are flooded paddies."""
    n = len(dr0)
    days = pd.date_range("2025-07-15", periods=n_days)
    codes = np.full((n_days, n), 3, dtype=np.int8)
    pa = f.crop_parameter_arrays(codes, {3: f.CROPS["rice_paddy"]})
    pa["paddy"] = np.repeat(paddy[None, :].astype(float), n_days, axis=0)
    pa["pond_mm"] = np.full((n_days, n), 100.0)
    pa["sp_mm"] = np.full((n_days, n), 6.0)
    pa["gs_per_m"] = np.full((n_days, n), f.gravitational_water_per_m(SOIL))
    pa["pan_m"] = np.full((n_days, n), 0.15)
    pa["line_mm"] = np.full((n_days, n), np.nan) if line is None else np.repeat(line[None, :], n_days, axis=0)
    kcb, fc, h = (np.full((n_days, n), v) for v in (0.6, 0.4, 0.5))
    wb = f.dual_kc_water_balance(
        days,
        np.full(n_days, 6.0),
        rain,
        kcb,
        fc,
        h,
        None,
        SOIL,
        np.full(n_days, 2.0),
        np.full(n_days, 60.0),
        scenario="planned",
        irrigation_mm=np.zeros((n_days, n)),
        param_arrays=pa,
        dr_initial=dr0,
        zr_initial=0.5,
    )
    return wb, pa


def test_gravitational_water_is_porosity_less_field_capacity() -> None:
    # Rawls et al. (1982): loam porosity 0.463; FAO-56 Table 19 loam theta_FC midpoint 0.25
    assert f.gravitational_water_per_m(SOIL) == 1000.0 * (0.463 - 0.25)
    assert set(f.RAWLS_POROSITY) >= {"loam", "clay loam", "silt loam", "silty clay loam", "clay", "sandy loam"}


def test_the_paddy_balance_closes_and_leaves_other_elements_alone() -> None:
    rain = np.zeros(30)
    rain[18] = 180.0
    wb, pa = _run(30, rain, np.array([70.0, 70.0, 10.0]), np.array([True, True, False]))
    pe = f.effective_precipitation(rain, np.full(30, 6.0))
    assert np.allclose(wb.mass_balance_residual(pe), 0.0, atol=1e-9)
    # the third element has no paddy flag: exactly as without the paddy keys at all
    plain = {k: v for k, v in pa.items() if k not in f.PADDY_KEYS}
    ref = f.dual_kc_water_balance(
        wb.days,
        np.full(30, 6.0),
        rain,
        np.full((30, 3), 0.6),
        np.full((30, 3), 0.4),
        np.full((30, 3), 0.5),
        None,
        SOIL,
        np.full(30, 2.0),
        np.full(30, 60.0),
        scenario="planned",
        irrigation_mm=np.zeros((30, 3)),
        param_arrays=plain,
        dr_initial=np.array([70.0, 70.0, 10.0]),
        zr_initial=0.5,
    )
    assert np.array_equal(wb.dr[:, 2], ref.dr[:, 2]) and np.array_equal(wb.etc_adj[:, 2], ref.etc_adj[:, 2])


def test_standing_water_loses_crop_et_and_seepage_then_seepage_stops() -> None:
    wb, _ = _run(20, np.zeros(20), np.array([40.0]), np.array([True]))
    # under standing water (60 mm of it): the full seepage and percolation every day
    assert np.allclose(wb.deep_percolation[:3, 0], 6.0)
    assert np.allclose(np.diff(wb.dr[:3, 0]), wb.etc_adj[1:3, 0] + 6.0)
    # once the puddled layer above the plough pan has drained (15 cm of porosity less FC), only the crop draws water
    band = f.gravitational_water_per_m(SOIL) * 0.15
    dry = wb.dr[:-1, 0] >= 100.0 + band
    assert dry.any() and np.allclose(wb.deep_percolation[1:, 0][dry], 0.0)


def test_rain_beyond_what_the_bunds_hold_spills_over() -> None:
    rain = np.zeros(3)
    rain[1] = 150.0
    wb, _ = _run(3, rain, np.array([10.0]), np.array([True]))
    assert wb.dr[1, 0] == 0.0  # a full pond
    assert wb.deep_percolation[1, 0] > 6.0 + 50.0  # seepage plus the spill over the bunds


def test_the_stress_line_is_fao56_p_of_saturation_and_a_planner_line_only_tightens_it() -> None:
    wb, _ = _run(2, np.zeros(2), np.array([100.0, 100.0, 100.0]), np.array([True, True, True]))
    sat = wb.taw[0, 0] - 100.0  # saturation to wilting over the root zone
    assert 100.0 < wb.raw[0, 0] <= 100.0 + 0.25 * sat
    fao = wb.raw[0, 0]
    tight, loose = 100.0 + 0.5 * (fao - 100.0), fao + 30.0
    wl, _ = _run(
        2, np.zeros(2), np.array([100.0, 100.0, 100.0]), np.array([True] * 3), np.array([tight, loose, np.nan])
    )
    assert np.isclose(wl.raw[0, 0], tight) and np.isclose(wl.raw[0, 1], fao) and np.isclose(wl.raw[0, 2], fao)
    # under a planner's own line, stress is at its worst by FAO-56's line, and TAW reports that point
    assert np.isclose(wl.taw[0, 0], fao) and np.isclose(wl.taw[0, 1], wb.taw[0, 0])


def test_safe_awd_lines_flood_establishment_and_flowering() -> None:
    from evenfield.decision.simulator import FieldInputs
    from evenfield.farms.context import paddy_lines
    from evenfield.farms.crops import profile

    days = pd.date_range("2025-07-01", "2025-10-31")
    n = 2
    params = {
        "paddy": np.ones((len(days), n)),
        "pond_mm": np.full((len(days), n), 100.0),
        "gs_per_m": np.full((len(days), n), 213.0),
    }
    inp = FieldInputs(
        days, np.arange(n), (1, n), *(np.zeros(len(days)) for _ in range(4)),
        *(np.zeros((len(days), n)) for _ in range(3)), params, np.zeros((len(days), n), int), SOIL, "loam",
        *(np.zeros((len(days), n), bool) for _ in range(2)), np.zeros((len(days), n)), np.zeros((len(days), n)),
    )  # fmt: skip
    ph = {"emergence_date": "2025-07-10", "peak_date": "2025-09-16"}
    line = paddy_lines(inp, profile("rice"), ph)
    at = {str(d.date()): line[i, 0] for i, d in enumerate(days)}
    assert at["2025-07-10"] == at["2025-07-23"] == 100.0  # two weeks after transplanting: keep standing water
    assert at["2025-07-24"] == at["2025-09-08"] == 100.0 + 213.0 * 0.15  # water 15 cm below the surface
    assert at["2025-09-09"] == at["2025-09-23"] == 100.0  # a week either side of flowering
    assert at["2025-09-24"] == 100.0 + 213.0 * 0.15


def test_the_rice_profile() -> None:
    from evenfield.farms.crops import crop_like, profile

    rice = profile("rice")
    assert rice.whole_farm and rice.fao56 == "rice_paddy"
    assert set(rice.policies) == {"B0", "B1", "B2", "B4", "B5", "oracle"}
    assert rice.paddy_values("clay")["sp_mm"] == 4 and rice.paddy_values("loam")["sp_mm"] == 6
    assert rice.paddy_values("no such texture")["sp_mm"] == 6 and profile("wheat").paddy_values("loam") is None
    assert f.CROPS["rice"].kcb_ini == 1.00  # the crop map's rice (the reanalysis) is unchanged
    # NDVI shape: flooded in early July, a peak by October, harvested by late November
    dates = pd.date_range("2025-02-01", "2025-12-31", freq="5D")
    doy = (dates - pd.Timestamp("2025-02-01")).days.to_numpy(float)
    rice_nd = 0.08 + 0.75 * np.exp(-(((doy - 225) / 32) ** 2))  # peak mid-September
    cotton_like = 0.15 + 0.67 * np.exp(-(((doy - 242) / 80) ** 2))  # green from June
    wheat_like = 0.2 + 0.6 * np.exp(-(((doy - 20) / 25) ** 2))
    nd = np.stack([rice_nd, cotton_like, wheat_like], axis=1)
    assert crop_like("rice", dates, nd).tolist() == [True, False, False]


def test_safe_awd_refills_only_the_units_about_to_pass_their_line() -> None:
    """The safe-AWD candidate (docs/crops/DECISIONS.md C10): a unit likely to pass its line within three days is
    flooded back to about 5 cm of standing water; a unit still under water is left alone."""
    from tests.test_scheduler import toy_units

    from evenfield.decision import policies as pol
    from evenfield.decision.capacity import build_supply
    from evenfield.registry import Assumptions
    from evenfield.uq.joint import JointSamples

    a = Assumptions().with_overrides(application_efficiency=0.75)
    fu = toy_units()  # two units of three 1-acre patches
    sup = build_supply("diesel", pd.Timestamp("2025-08-10 00:00"), a)
    n_s, n_h = 4, 7
    x0 = np.array([105.0] * 3 + [30.0] * 3)  # unit 1's standing water has gone; unit 2 still has 70 mm
    rollout = x0[None, None, :] + 10.0 * np.arange(1, n_h + 1)[None, :, None] * np.ones((n_s, 1, 1))
    js = JointSamples(
        t0=0,
        weather=np.zeros((n_s, n_h, 2)),
        dr0=np.repeat(x0[None], n_s, axis=0),
        taw_scale=np.ones((n_s, 6)),
        p_table=np.full(n_s, 0.2),
        raw=np.full((n_s, n_h, 6), 132.0),  # the AWD mark: 32 mm below a 100 mm pond
        taw=np.full((n_s, n_h, 6), 150.0),
        info={"paddy_pond": np.full(6, 100.0)},
    )
    js.physics["none"] = rollout
    sched = pol.awd_refill(js, fu, sup, a)
    gross = sched.g.sum(1)
    want = (105.0 - (100.0 - 50.0)) / 0.75  # back to about 5 cm standing
    one_hour = 1000.0 * sup.rates.rated_m3h / fu.unit_area_m2[0]  # the well pumps whole hours
    assert want <= gross[0] < want + one_hour
    assert gross[1] == 0.0


def test_a_whole_farm_crop_carries_its_own_root_zone_from_its_sowing() -> None:
    """C13: over the crop's window the record's TAW follows the crop's own root zone (its running maximum from the
    canopy, as the balance grows it), in one season across 1 October; before the window nothing changes."""
    from evenfield.decision.simulator import FieldInputs, with_crop

    days = pd.date_range("2025-09-01", "2025-12-31")
    n = 2
    kcb = np.repeat(np.interp(np.arange(len(days)), [0, 40, 120], [0.3, 1.1, 0.6])[:, None], n, axis=1)
    sid = np.where((days >= "2025-10-01")[:, None], 9, 8) * np.ones((1, n), int)  # Kharif, then Rabi from 1 October
    params = f.crop_parameter_arrays(np.full((len(days), n), 2, np.int8), {2: f.CROPS["cotton"]})
    inp = FieldInputs(
        days, np.arange(n), (1, n), *(np.zeros(len(days)) for _ in range(4)),
        kcb, np.full((len(days), n), 0.5), np.full((len(days), n), 1.0), params, sid, SOIL, "loam",
        *(np.zeros((len(days), n), bool) for _ in range(2)), np.zeros((len(days), n)), np.full((len(days), n), 99.0),
    )  # fmt: skip
    crop = f.CROPS["rice_paddy"]
    out = with_crop(inp, crop, "2025-09-10", "2025-12-31", 8)
    rows = days >= "2025-09-10"
    zr = out.zr_from_taw(out.taw_det[rows])[:, 0]
    assert np.all(np.diff(zr) >= 0)  # it never shrinks, and is not reset on 1 October
    prog = np.clip((kcb[rows, 0] - crop.kcb_ini) / (crop.kcb_mid - crop.kcb_ini), 0, 1)
    assert np.allclose(zr, np.maximum.accumulate(crop.zr_min_m + prog * (crop.zr_max_m - crop.zr_min_m)))
    assert np.all(out.season_id[rows] == 8) and np.array_equal(out.taw_det[~rows], inp.taw_det[~rows])
    assert np.all(out.params["zr_max_m"][rows] == crop.zr_max_m) and np.all(out.params["zr_max_m"][~rows] == 1.35)
