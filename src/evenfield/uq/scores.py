"""Proper scores for multivariate ensemble forecasts, used to compare ways of coupling calibrated marginals.

* Energy score (Gneiting & Raftery 2007, JASA 102:359): ES = E||X - y|| - 0.5 E||X - X'||, estimated from M
  ensemble members. It rewards the whole multivariate distribution, but it is known to be weak at telling
  dependence structures apart.
* Variogram score of order p (Scheuerer & Hamill 2015, MWR 143:1321):
  VS_p = sum_{i<j} w_ij (|y_i - y_j|^p - E|X_i - X_j|^p)^2. It is sensitive to the correlations between
  components; p = 0.5 is the authors' recommended order.

Lower is better for both. Inputs are ensembles ``x`` (M, d) and an outcome ``y`` (d,).
"""

from __future__ import annotations

import numpy as np


def energy_score(x: np.ndarray, y: np.ndarray) -> float:
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    m = x.shape[0]
    term1 = np.linalg.norm(x - y[None], axis=1).mean()
    g = x @ x.T
    sq = np.diag(g)
    d2 = np.maximum(sq[:, None] + sq[None, :] - 2.0 * g, 0.0)
    term2 = np.sqrt(d2).sum() / (2.0 * m * m)
    return float(term1 - term2)


def variogram_score(x: np.ndarray, y: np.ndarray, p: float = 0.5, weights: np.ndarray | None = None) -> float:
    """All component pairs. The ensemble variogram is accumulated member by member, as a (d, d) float64 array,
    so memory stays at O(d^2) rather than O(M d^2)."""
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    vx = np.zeros((y.shape[0], y.shape[0]))
    for member in x:
        vx += np.abs(member[:, None] - member[None, :]) ** p
    vx /= x.shape[0]
    vy = np.abs(y[:, None] - y[None, :]) ** p
    sq = (vy - vx) ** 2
    if weights is not None:
        sq *= np.asarray(weights, dtype=float)
    return float(np.triu(sq, k=1).sum())


def variogram_score_gpu(x: np.ndarray, y: np.ndarray, p: float = 0.5, device: str = "cuda") -> float:
    """:func:`variogram_score` with unit weights on the GPU (identical result up to float32 rounding)."""
    import torch

    xt = torch.as_tensor(np.asarray(x), dtype=torch.float32, device=device)
    yt = torch.as_tensor(np.asarray(y), dtype=torch.float32, device=device)
    vx = (xt[:, :, None] - xt[:, None, :]).abs().pow(p).mean(0)
    vy = (yt[:, None] - yt[None, :]).abs().pow(p)
    return float(torch.triu((vy - vx) ** 2, diagonal=1).sum().item())
