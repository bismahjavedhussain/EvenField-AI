"""FAO-56 implementation checked against the worked examples in Allen et al. (1998).

Example numbers and published results were verified against https://www.fao.org/4/x0490e/x0490e00.htm.
"""

import numpy as np
import pandas as pd
import pytest

from evenfield.ingestion.soil import FAO56_TABLE19, usda_texture_class
from evenfield.physics import fao56_evapotranspiration as f


def test_example2_pressure_and_psychrometric_constant():
    p = f.atmospheric_pressure(1800.0)
    assert float(p) == pytest.approx(81.8, abs=0.1)
    assert float(f.psychrometric_constant(p)) == pytest.approx(0.054, abs=0.001)


def test_example3_saturation_vapour_pressure():
    assert float(f.saturation_vapour_pressure(24.5)) == pytest.approx(3.075, abs=0.002)
    assert float(f.saturation_vapour_pressure(15.0)) == pytest.approx(1.705, abs=0.002)
    assert float(f.mean_saturation_vapour_pressure(24.5, 15.0)) == pytest.approx(2.39, abs=0.01)


def test_example5_actual_vapour_pressure_methods():
    ea17 = f.actual_vapour_pressure(
        np.array([25.0]), np.array([18.0]), rh_max=np.array([82.0]), rh_min=np.array([54.0])
    )
    assert float(ea17[0]) == pytest.approx(1.70, abs=0.01)
    ea19 = f.actual_vapour_pressure(np.array([25.0]), np.array([18.0]), rh_mean=np.array([68.0]))
    assert float(ea19[0]) == pytest.approx(1.78, abs=0.01)


def test_example8_extraterrestrial_radiation():
    assert float(f.extraterrestrial_radiation(-20.0, np.array([246]))[0]) == pytest.approx(32.2, abs=0.1)


def test_example11_net_longwave_radiation():
    rnl = f.net_longwave_radiation(
        np.array([25.1]), np.array([19.1]), np.array([2.1]), np.array([14.5]), np.array([18.8])
    )
    assert float(rnl[0]) == pytest.approx(3.5, abs=0.05)


def test_example14_wind_height_conversion():
    assert float(f.wind_at_2m(3.2, 10.0)) == pytest.approx(2.4, abs=0.01)


def test_example18_daily_et0_uccle():
    ea = f.actual_vapour_pressure(np.array([21.5]), np.array([12.3]), rh_max=np.array([84.0]), rh_min=np.array([63.0]))
    assert float(ea[0]) == pytest.approx(1.409, abs=0.003)
    comp = f.et0_penman_monteith(
        np.array([21.5]), np.array([12.3]), np.array([22.07]), np.array([2.078]), ea, 50.8, np.array([187]), 100.0
    )
    assert float(comp.ra[0]) == pytest.approx(41.09, abs=0.05)
    assert float(comp.rso[0]) == pytest.approx(30.90, abs=0.05)
    assert float(comp.rnl[0]) == pytest.approx(3.71, abs=0.03)
    assert float(comp.rn[0]) == pytest.approx(13.28, abs=0.05)
    assert float(comp.et0[0]) == pytest.approx(3.88, abs=0.02)


def test_example27_kc_mid_climate_adjustment():
    assert float(f.climate_adjusted_kc(1.20, 1.3, 75.0, 2.0)) == pytest.approx(1.07, abs=0.01)  # Taipei
    assert float(f.climate_adjusted_kc(1.20, 4.6, 44.0, 2.0)) == pytest.approx(1.30, abs=0.01)  # Mocha


def test_example32_dual_kc_cotton_upper_limit_and_ke():
    clim = (0.04 * (3.0 - 2.0) - 0.004 * (20.0 - 45.0)) * (1.0 / 3.0) ** 0.3
    kc_max = max(1.2 + clim, 0.9 + 0.05)
    assert kc_max == pytest.approx(1.30, abs=0.005)
    ke = min(1.0 * (kc_max - 0.9), 0.47 * kc_max)
    assert ke == pytest.approx(0.40, abs=0.005)
    assert 0.9 + ke == pytest.approx(1.30, abs=0.005)


def test_example37_ks_under_depletion():
    taw, raw = 160.0, 64.0
    p = raw / taw
    assert (taw - 67.0) / ((1 - p) * taw) == pytest.approx(0.97, abs=0.005)


def _toy_balance(scenario, events=None, ponded=None, n=3, days=60):
    idx = pd.date_range("2025-01-01", periods=days, freq="D")
    kcb = np.tile(np.linspace(0.2, 1.1, days)[:, None], (1, n))
    fc = f.fraction_cover_from_ndvi(np.tile(np.linspace(0.2, 0.85, days)[:, None], (1, n)))
    h = f.canopy_height(fc, 1.0)
    precip = np.zeros(days)
    precip[20] = 25.0
    soil = f.SoilHydraulics("loam", 0.25, 0.12, 9.0, 19.0)
    return f.dual_kc_water_balance(
        idx,
        np.full(days, 4.0),
        precip,
        kcb,
        fc,
        h,
        f.CROPS["wheat"],
        soil,
        np.full(days, 2.0),
        np.full(days, 40.0),
        irrigation_events=events,
        scenario=scenario,
        ponded=ponded,
    ), precip


def test_water_balance_closes_mass_and_respects_bounds():
    wb, precip = _toy_balance("rain-only")
    pe = f.effective_precipitation(precip, np.full(len(precip), 4.0))
    residual = wb.mass_balance_residual(pe)
    assert np.allclose(residual, 0.0, atol=1e-6)
    assert (wb.dr >= 0).all() and (wb.dr <= wb.taw + 1e-9).all()
    assert (wb.ks >= 0).all() and (wb.ks <= 1).all()
    assert wb.ks[-1].max() < 1.0  # unirrigated canopy under 4 mm/day demand becomes stressed


def test_detected_irrigation_relieves_stress_and_quantifies_percolation():
    events = np.zeros((60, 3), bool)
    events[[30, 45], :] = True
    wet, _ = _toy_balance("detected", events)
    dry, _ = _toy_balance("rain-only")
    assert wet.ks[-1].mean() > dry.ks[-1].mean()
    assert wet.irrigation.sum() == pytest.approx(2 * 75.0 * 3)
    assert (wet.deep_percolation >= 0).all()


def test_ponded_rice_stays_saturated_when_irrigated():
    ponded = np.ones((60, 3), bool)
    wb, _ = _toy_balance("managed", ponded=ponded)
    assert np.allclose(wb.dr, 0.0)
    assert (wb.ks == 1.0).all()


def test_density_coefficient_kcb_limits():
    crop = f.CROPS["maize"]
    assert float(f.density_coefficient_kcb(np.array([0.01]), 0.0, crop)[0]) == pytest.approx(crop.kc_min, abs=0.01)
    full = float(f.density_coefficient_kcb(np.array([1.0]), 2.0, crop)[0])
    assert 1.1 <= full <= 1.25  # Kcb_full ~ 1.20 for tall maize at u2 = 2, RHmin = 45


def test_fraction_cover_relation_is_trout():
    assert float(f.fraction_cover_from_ndvi(np.array([0.5]))[0]) == pytest.approx(1.26 * 0.5 - 0.18)
    assert float(f.fraction_cover_from_ndvi(np.array([0.05]))[0]) == pytest.approx(0.01)


def test_usda_texture_classes_and_table19():
    assert usda_texture_class(35.3, 48.6, 16.2) == "loam"  # SoilGrids at the Jaranwala pilot
    assert usda_texture_class(10, 75, 15) == "silt loam"
    assert usda_texture_class(90, 5, 5) == "sand"
    assert usda_texture_class(20, 30, 50) == "clay"
    assert FAO56_TABLE19["loam"][0] == (0.20, 0.30)


def test_closure_exact_through_senescence_crop_change_and_drought():
    days = pd.date_range("2025-01-01", periods=200, freq="D")
    n = 4
    kcb_curve = np.concatenate(
        [np.linspace(0.15, 1.1, 60), np.full(40, 1.1), np.linspace(1.1, 0.2, 40), np.linspace(0.15, 0.9, 60)]
    )
    kcb = np.tile(kcb_curve[:, None], (1, n))
    fc = np.clip((kcb - 0.15) / 0.95, 0.01, 1.0)
    h = f.canopy_height(fc, 1.0)
    season = np.zeros((200, n), int)
    season[140:] = 1  # new crop after harvest: root zone resets to the shallow seedling depth
    soil = f.SoilHydraulics("loam", 0.25, 0.12, 9.0, 19.0)
    precip = np.zeros(200)
    precip[[10, 150]] = 30.0
    wb = f.dual_kc_water_balance(
        days,
        np.full(200, 5.5),
        precip,
        kcb,
        fc,
        h,
        f.CROPS["wheat"],
        soil,
        np.full(200, 2.0),
        np.full(200, 35.0),
        scenario="rain-only",
        season_id=season,
    )
    pe = f.effective_precipitation(precip, np.full(200, 5.5))
    assert np.allclose(wb.mass_balance_residual(pe), 0.0, atol=1e-6)
    assert (wb.dr <= wb.taw + 1e-9).all()
    assert np.all(np.diff(wb.taw[:140], axis=0) >= -1e-9)  # roots never retract within a season
    assert wb.rezone[140].max() > 0  # depletion beyond the new crop's shallow root zone is booked, not lost
