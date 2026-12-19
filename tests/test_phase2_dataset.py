"""Phase 2 dataset components: patch aggregation, wetting events, spatial folds, crop typing."""

import numpy as np
import pandas as pd
import pytest

from evenfield.ingestion.dataset_builder import patch_mode, patch_wetting_events, patchify
from evenfield.ingestion.spatial_cv import correlation_length_km, haversine_km, plan_folds
from evenfield.physics.crop_typing import (
    CROP_CODES,
    classify_kharif,
    classify_rabi,
    optical_flood_signal,
    season_of,
)


# ----------------------------------------------------------------------------- aggregation
def test_patchify_nanmean_blocks():
    a = np.arange(64, dtype=float).reshape(8, 8)
    a[0, 0] = np.nan
    p = patchify(a, 4)
    assert p.shape == (2, 2)
    assert p[1, 1] == pytest.approx(a[4:, 4:].mean())
    assert p[0, 0] == pytest.approx(np.nanmean(a[:4, :4]))


def test_patch_mode_majority():
    lab = np.zeros((8, 8), np.int8)
    lab[:4, :4] = 3
    lab[0, 0] = 1
    assert patch_mode(lab, 4).tolist() == [[3, 0], [0, 0]]


def test_patch_wetting_events_rules():
    days = pd.date_range("2025-01-01", "2025-03-31")
    times = pd.DatetimeIndex(["2025-01-05", "2025-01-17", "2025-01-29", "2025-02-10", "2025-02-22"])
    tracks = np.full(5, 100)
    vv = np.array([[-12, -12], [-10, -12], [-12, -12], [-10, -10], [-12, -12]], dtype=float)
    regional = np.array([-12, -12, -12, -10, -12], dtype=float)  # regional wetting on 02-10
    rain = pd.Series(0.0, index=days)
    ev = patch_wetting_events(times, tracks, vv, regional, rain, days)
    i17, i10 = days.get_loc(pd.Timestamp("2025-01-17")), days.get_loc(pd.Timestamp("2025-02-10"))
    assert ev[i17].tolist() == [True, False]
    assert not ev[i10].any()
    rain.loc["2025-01-16"] = 10.0
    assert not patch_wetting_events(times, tracks, vv, regional, rain, days)[i17].any()


# ----------------------------------------------------------------------------- spatial CV
def _sites():
    rng = np.random.default_rng(0)
    rows = []
    centres = {f"D{i}": (70 + i * 0.6, 28 + (i % 3) * 0.8) for i in range(10)}
    for d, (lon, lat) in centres.items():
        for k in range(3):
            rows.append(
                {
                    "site_id": f"{d}-{k}",
                    "district": d,
                    "lon": lon + rng.normal(0, 0.05),
                    "lat": lat + rng.normal(0, 0.05),
                }
            )
    return pd.DataFrame(rows)


def test_fold_plan_holds_out_test_districts_and_balances_folds():
    plan = plan_folds(_sites(), ("D0", "D9"), n_folds=4)
    assert all(plan.district_fold[d] == -1 for d in ("D0", "D9"))
    counts = pd.Series([f for d, f in plan.district_fold.items() if f >= 0]).value_counts()
    assert sorted(counts.tolist()) == [2, 2, 2, 2]
    for fold in range(4):
        train, val = plan.split(fold)
        assert not set(train) & set(val)
        assert not (set(train) | set(val)) & set(plan.test_sites)
    assert plan.diagnostics["min_train_test_km"] > 0
    assert plan.diagnostics["no_site_in_two_blocks"]


def test_correlation_length_recovers_exponential_decay():
    rng = np.random.default_rng(1)
    n_sites, n_t, true_l = 12, 400, 150.0
    coords = pd.DataFrame(
        {"lon": np.linspace(70, 76, n_sites), "lat": np.full(n_sites, 30.0)}, index=[f"s{i}" for i in range(n_sites)]
    )
    d = haversine_km(
        coords.lon.to_numpy()[:, None],
        coords.lat.to_numpy()[:, None],
        coords.lon.to_numpy()[None],
        coords.lat.to_numpy()[None],
    )
    cov = np.exp(-d / true_l)
    x = rng.multivariate_normal(np.zeros(n_sites), cov, size=n_t)
    idx = pd.date_range("2025-01-01", periods=n_t)
    series = {sid: pd.Series(x[:, i], index=idx) for i, sid in enumerate(coords.index)}
    est = correlation_length_km(series, coords)["length_km"]
    assert 0.6 * true_l < est < 1.6 * true_l


# ----------------------------------------------------------------------------- crop typing
DAYS = pd.date_range("2024-04-15", "2025-05-15")


def _curve(peak_day: str, width: float, base: float = 0.12, amp: float = 0.72) -> np.ndarray:
    t = (DAYS - pd.Timestamp(peak_day)) / pd.Timedelta(days=1)
    return (base + amp * np.exp(-((t / width) ** 2))).to_numpy()


def test_rabi_wheat_signature():
    nd = _curve("2025-02-25", 40)[:, None]
    assert classify_rabi(nd, DAYS, 2024)[0] == CROP_CODES["wheat"]


def test_kharif_rice_requires_flood_and_optical_signal():
    nd = _curve("2024-09-20", 35)[:, None]
    vh_times = pd.date_range("2024-05-01", "2024-11-30", freq="6D")
    vh = np.where((vh_times >= "2024-07-05") & (vh_times <= "2024-07-25"), -21.5, -15.0)[:, None]
    opt_t = pd.DatetimeIndex(["2024-07-20", "2024-09-15"])
    flooded_ndvi, flooded_lswi = np.array([[0.20], [0.80]]), np.array([[0.38], [0.40]])
    lab = classify_kharif(nd, DAYS, vh, vh_times, 2024, opt_times=opt_t, ndvi_obs=flooded_ndvi, lswi_obs=flooded_lswi)
    assert lab[0] == CROP_CODES["rice"]
    dry_lswi = np.array([[-0.10], [0.40]])  # clear scene shows dry bare soil, not standing water
    lab = classify_kharif(nd, DAYS, vh, vh_times, 2024, opt_times=opt_t, ndvi_obs=flooded_ndvi, lswi_obs=dry_lswi)
    assert lab[0] != CROP_CODES["rice"]


def test_kharif_cotton_and_perennial():
    cotton = _curve("2024-09-01", 60)[:, None]
    vh_times = pd.date_range("2024-05-01", "2024-11-30", freq="6D")
    vh = np.full((len(vh_times), 1), -15.0)
    assert classify_kharif(cotton, DAYS, vh, vh_times, 2024)[0] == CROP_CODES["cotton"]
    perennial = np.full((len(DAYS), 1), 0.7)
    assert classify_kharif(perennial, DAYS, vh, vh_times, 2024)[0] == CROP_CODES["perennial"]


def test_optical_flood_signal_and_season_keys():
    assert optical_flood_signal(np.array([[0.2]]), np.array([[0.3]]))[0, 0]
    assert not optical_flood_signal(np.array([[0.6]]), np.array([[0.7]]))[0, 0]  # dense canopy, not a flood
    assert season_of(pd.Timestamp("2025-11-15")) == ("rabi", 2025)
    assert season_of(pd.Timestamp("2026-02-01")) == ("rabi", 2025)
    assert season_of(pd.Timestamp("2025-07-01")) == ("kharif", 2025)
