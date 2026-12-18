"""Zoning: FCM_S1 recovery, spatial regularisation, FPI/NCE semantics, MMU, semantic gates."""

import numpy as np
import pytest
from sklearn.metrics import adjusted_rand_score

from evenfield.physics import spatial_zoning as zn


def _synthetic_field(rng, noise=0.6):
    truth = np.zeros((60, 60), int)
    truth[:, 20:40] = 1
    truth[:, 40:] = 2
    centers = np.array([[0.0, 0.0], [2.5, -1.5], [-1.0, 3.0]])
    feats = centers[truth] + rng.normal(0, noise, (60, 60, 2))
    return truth, feats


def _fit(feats, c, alpha):
    y, x, f = feats.shape
    rows, cols = (a.ravel() for a in np.mgrid[0:y, 0:x])
    std = zn.robust_standardize(feats.reshape(-1, f))
    wh = zn.pca_whiten(std.z, 0.99)
    xbar = zn.neighbourhood_mean(wh.w, rows, cols, (y, x), 3)
    res = zn.fcm_s1(wh.w, xbar, c, m=1.5, alpha=alpha, n_init=4, seed=0)
    img = np.full((y, x), -1)
    img[rows, cols] = res.labels
    return res, img


def test_fcm_s1_recovers_planted_zones(rng):
    truth, feats = _synthetic_field(rng)
    res, img = _fit(feats, 3, alpha=1.0)
    assert adjusted_rand_score(truth.ravel(), img.ravel()) > 0.9
    assert res.converged


def test_spatial_term_reduces_fragmentation(rng):
    _, feats = _synthetic_field(rng, noise=1.1)
    _, plain = _fit(feats, 3, alpha=0.0)
    _, spatial = _fit(feats, 3, alpha=1.0)
    assert zn.zone_fragmentation(spatial) < zn.zone_fragmentation(plain)


def test_fpi_and_nce_semantics():
    crisp = np.eye(3)[np.repeat([0, 1, 2], 10)]
    fuzzy = np.full((30, 3), 1.0 / 3.0)
    assert zn.fuzziness_performance_index(crisp) == pytest.approx(0.0, abs=1e-12)
    assert zn.fuzziness_performance_index(fuzzy) == pytest.approx(1.0)
    assert zn.normalized_classification_entropy(crisp) == pytest.approx(0.0, abs=1e-9)
    assert zn.normalized_classification_entropy(fuzzy) == pytest.approx(np.log(3) / (1 - 3 / 30))


def _result(fpi, nce):
    return zn.FCMResult(3, np.zeros((3, 2)), np.zeros((1, 3)), 0.0, 1, True, fpi, nce)


def test_choose_zone_count_prefers_smaller_c_on_disagreement():
    assert zn.choose_zone_count({3: _result(0.5, 0.40), 4: _result(0.4, 0.45)}, (3, 4))[0] == 3
    assert zn.choose_zone_count({3: _result(0.5, 0.5), 4: _result(0.4, 0.4)}, (3, 4))[0] == 4


def test_min_mapping_unit_merges_small_islands():
    lab = np.zeros((20, 20), int)
    lab[:, 10:] = 1
    lab[5:7, 3:5] = 1
    out = zn.enforce_min_mapping_unit(lab, min_px=10)
    assert (out[5:7, 3:5] == 0).all()
    assert zn.zone_fragmentation(out) == 2


def test_fill_to_mask_and_relabel():
    lab = np.full((5, 5), -1)
    lab[2, 2] = 7
    mask = np.zeros((5, 5), bool)
    mask[1:4, 1:4] = True
    filled = zn.fill_to_mask(lab, mask)
    assert (filled[mask] == 7).all() and (filled[~mask] == -1).all()
    assert set(np.unique(zn.relabel_consecutive(filled)).tolist()) == {-1, 0}


def test_robust_standardize_and_whitening(rng):
    x = rng.normal(5, 2, (500, 3))
    x[:, 2] = 0.9 * x[:, 0] + rng.normal(0, 0.3, 500)
    x[0, 1] = np.nan
    std = zn.robust_standardize(x)
    assert np.isfinite(std.z).all()
    assert abs(np.median(std.z[:, 0])) < 1e-9
    wh = zn.pca_whiten(std.z, 0.999)
    assert np.allclose(np.cov(wh.w, rowvar=False), np.eye(wh.w.shape[1]), atol=1e-6)


def test_cohens_d(rng):
    assert zn.cohens_d(rng.normal(1, 1, 4000), rng.normal(0, 1, 4000)) == pytest.approx(1.0, abs=0.08)


def _stats(effects):
    return [zn.ZoneStats(z, 100, 1.0, 2.47, 1 / len(effects), {}, {}, e) for z, e in enumerate(effects)]


def test_label_zones_severe_and_optimal():
    stats = _stats(
        [
            {
                "ndmi_resid": -1.5,
                "ndmi_resid_slope": -0.8,
                "ssm_now": -0.6,
                "ssm_30d": -0.5,
                "msavi2": -0.2,
                "ndre": -0.2,
            },
            {"ndmi_resid": 0.6, "ndmi_resid_slope": 0.3, "ssm_now": 0.4, "ssm_30d": 0.3, "msavi2": 0.3, "ndre": 0.2},
            {"ndmi_resid": 0.9, "ndmi_resid_slope": 0.5, "ssm_now": 0.2, "ssm_30d": 0.2, "msavi2": 0.1, "ndre": 0.1},
        ]
    )
    labels, homogeneous = zn.label_zones(stats, sar_confidence=0.8)
    by_zone = {lab.zone: lab for lab in labels}
    assert by_zone[0].label_key == "severe" and by_zone[0].zone_id == "Z1"
    assert by_zone[1].label_key == "optimal" and by_zone[2].label_key == "optimal"
    assert not homogeneous


def test_waterlogging_requires_wetness_while_soil_visible():
    recent_only = {"ssm_30d": 2.0, "ssm_now": 1.5, "ndre": -0.8, "ndmi_resid": -1.0, "msavi2": -0.4}
    others = [{"ndmi_resid": 0.5}, {"ndmi_resid": 0.4}]
    labels, _ = zn.label_zones(_stats([recent_only, *others]), 0.3)
    assert {lab.zone: lab for lab in labels}[0].label_key != "anomaly"
    persistent = {**recent_only, "ssm_visible": 1.2}
    labels, _ = zn.label_zones(_stats([persistent, *others]), 0.3)
    assert {lab.zone: lab for lab in labels}[0].label_key == "anomaly"


def test_context_notes_enter_the_diagnosis():
    stats = _stats([{"ndmi_resid": -1.5, "ndmi_resid_slope": -0.5}, {"ndmi_resid": 0.7}, {"ndmi_resid": 0.8}])
    ctx = {
        0: {
            "peak_offset_days": -9.0,
            "days_since_wetting": 24.0,
            "last_wetting": "14 Feb",
            "season_wetting_checked": True,
        }
    }
    labels, _ = zn.label_zones(stats, 0.3, ctx)
    diag = {lab.zone: lab for lab in labels}[0].diagnosis
    assert "9 d earlier" in diag and "24 d" in diag


def test_homogeneous_field_is_reported():
    stats = _stats([{"ndmi_resid": 0.05, "ndre": -0.05}, {"ndmi_resid": -0.05, "ndre": 0.1}, {"ndmi_resid": 0.0}])
    assert zn.label_zones(stats, 0.5)[1] is True
