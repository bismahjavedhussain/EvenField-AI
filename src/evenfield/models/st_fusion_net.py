"""Physics-Informed Spatiotemporal Fusion Transformer (ST-FusionNet).

What the network does, per 40 m patch of a 320 m chip, for the 7 days after the information cutoff t0:

* forecasts the two observable states:
  - Sentinel-1 relative surface soil moisture (SSM);
  - Sentinel-2 NDMI residual (canopy water beyond biomass);
* forecasts the latent root-zone hydrology of FAO-56: depletion Dr, actual ET, deep percolation,
  capillary rise and the irrigation implied by the trajectory.

The quantity heads give 7 non-crossing quantiles (5-95 %). They are later conformalised (see
:mod:`evenfield.models.conformal`).

Architecture
------------
1. **Multi-sensor temporal encoder.** For each patch, irregular Sentinel-2, Sentinel-1 and daily FAO-56
   tokens are merged in continuous time (no resampling to a grid).
   - Each token carries a learnable Fourier encoding of its age Δt (Time2Vec / mTAN style), so uneven
     revisits (5-day S2 with cloud gaps, 3-track S1) need no imputation.
   - A learned STATE query reads the sequence.
   - SAR tokens include a differentiable Water Cloud Model whose A and B start at the Baghdadi et al.
     (2017) priors and are learned end-to-end.
2. **Spatial encoder.** Self-attention over the 8 x 8 patch states of a chip. Fields share canals,
   rotations and soils, so neighbouring patches inform each other.
3. **Forecast-fusion decoder.** One token per lead day carries:
   - the weather forecast as issued (ECMWF IFS, issued <= t0);
   - an optional irrigation plan (scenario input);
   - a differentiable FAO-56 dual-Kc rollout that serves as the physics prior.
   The decoder is causal over lead days, like a rollout.

Physics-informed loss
---------------------
The predicted median trajectory must satisfy the FAO-56 root-zone balance (Allen et al. 1998, Eq. 85)

    Dr(L) = Dr(L-1) - (P_e - RO)(L) - I(L) - CR(L) + ET_a(L) + DP(L),

and its fluxes must respect the FAO-56 constitutive laws:

* actual ET between Ks Kcb ET0 (no soil evaporation) and min(Kc_max, Ks Kcb + few Kc_max) ET0
  (Eqs. 71-72, 80-84);
* drainage only from water in excess of field capacity (Eq. 88);
* capillary rise is non-negative and L1-sparse (FAO-56 neglects it; Phase 2 set it to 0).

The residual needs no labels, so it constrains every sample, as in physics-guided networks
(Karpatne et al. 2017; Read et al. 2019). With an irrigation plan supplied, I(L) is fixed and the
residual forces physically consistent counterfactuals: the "un-irrigated vs prescription" scenarios
of Phases 4-5.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import torch
import torch.nn.functional as F
from torch import nn

from evenfield.models.tensor_store import DC, FC, OC, SC, WC, Normalizer

QUANTILES = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
EVENT_DEPTH_MM = 75.0  # Phase 2 assumption for one SAR-detected basin irrigation (Ahmad & Choi 2021)
P_TABLE_BY_CODE = (0.50, 0.55, 0.65, 0.20, 0.55, 0.50)  # FAO-56 Table 22 p via the Phase 2 crop mapping
WCM_A_PRIOR, WCM_B_PRIOR = 0.0950, 0.5513  # Baghdadi et al. 2017, VV


@dataclass
class ModelConfig:
    d_model: int = 64
    n_heads: int = 4
    temporal_layers: int = 2
    spatial_layers: int = 2
    decoder_layers: int = 2
    ff_mult: int = 4
    dropout: float = 0.1
    n_time_freq: int = 16
    use_optical: bool = True
    use_sar: bool = True
    use_physics_inputs: bool = True  # FAO-56 trajectories/state as inputs and the prior rollout as features
    physics_prior: bool = True  # Dr head parametrised as a learned correction of the FAO-56 rollout
    use_clay: bool = False
    use_forecast: bool = True  # False: lead weather = trailing 7-day observed mean (no forecast information)
    learnable_wcm: bool = True
    # physics-prior form of the depletion head: "gated" (g * rollout + (1 - g) * free) or "residual" (rollout + delta)
    dr_head: str = "gated"
    dr_median_decoupled: bool = False  # Dr median learns only from the tau = 0.5 loss (gaps see a detached median)
    clay_dim: int = 32
    n_tracks: int = 3
    n_crops: int = 6
    chip: int = 8
    lead_days: int = 7
    daily_hist_days: int = 21

    def to_dict(self) -> dict:
        return asdict(self)


# =============================================================================== building blocks
class ContinuousTimeEncoding(nn.Module):
    """Learnable Fourier features of a continuous time offset (days) plus a fixed seasonal phase.

    Frequencies start log-spaced over periods of 0.5-400 days and are trained (Time2Vec, Kazemi et al.
    2019; mTAN, Shukla & Marlin 2021). A linear trend term covers monotone ageing.
    """

    def __init__(self, n_freq: int, d: int) -> None:
        super().__init__()
        periods = torch.logspace(math.log10(0.5), math.log10(400.0), n_freq)
        self.omega = nn.Parameter(2 * math.pi / periods)
        self.phase = nn.Parameter(torch.zeros(n_freq))
        self.lin = nn.Linear(2 * n_freq + 3, d)

    def forward(self, dt: torch.Tensor, doy: torch.Tensor) -> torch.Tensor:
        arg = dt[..., None] * self.omega + self.phase
        season = 2 * math.pi * doy[..., None] / 365.25
        feats = torch.cat([arg.sin(), arg.cos(), dt[..., None] / 60.0, season.sin(), season.cos()], dim=-1)
        return self.lin(feats)


class LearnableWaterCloud(nn.Module):
    """Differentiable Water Cloud Model (Attema & Ulaby 1978, Baghdadi et al. 2017 form), VV.

    σ⁰_soil = (σ⁰ - A V cosθ (1 - τ²)) / τ²,  τ² = exp(-2 B V / cosθ),  V = NDVI.
    A and B are initialised at the published priors and stay positive (softplus).
    """

    def __init__(self, learnable: bool = True) -> None:
        super().__init__()

        def inv_softplus(v: float) -> float:
            return math.log(math.expm1(v))

        self.a_raw = nn.Parameter(torch.tensor(inv_softplus(WCM_A_PRIOR)), requires_grad=learnable)
        self.b_raw = nn.Parameter(torch.tensor(inv_softplus(WCM_B_PRIOR)), requires_grad=learnable)

    @property
    def A(self) -> torch.Tensor:
        return F.softplus(self.a_raw)

    @property
    def B(self) -> torch.Tensor:
        return F.softplus(self.b_raw)

    def forward(self, vv_db: torch.Tensor, ndvi: torch.Tensor, inc_deg: torch.Tensor):
        cos_t = torch.cos(torch.deg2rad(inc_deg)).clamp_min(0.2)
        v = ndvi.clamp(0.0, 1.0)
        tau2 = torch.exp(-2.0 * self.B * v / cos_t)
        sigma = torch.pow(10.0, vv_db / 10.0)
        soil = (sigma - self.A * v * cos_t * (1.0 - tau2)) / tau2.clamp_min(0.05)
        soil_db = 10.0 * torch.log10(soil.clamp_min(1e-4))
        return soil_db, tau2


class Block(nn.Module):
    """Pre-LayerNorm transformer block on fused scaled-dot-product attention.

    ``keep`` is a boolean mask broadcastable to (M, heads, N, N) with True = may attend: a key
    padding mask (M, 1, 1, N) or a causal mask (N, N). Broadcasting avoids materialising a
    per-head mask for thousands of short patch sequences.
    """

    def __init__(self, d: int, heads: int, ff: int, dropout: float) -> None:
        super().__init__()
        self.heads = heads
        self.n1 = nn.LayerNorm(d)
        self.qkv = nn.Linear(d, 3 * d)
        self.proj = nn.Linear(d, d)
        self.n2 = nn.LayerNorm(d)
        self.ff = nn.Sequential(nn.Linear(d, ff * d), nn.GELU(), nn.Linear(ff * d, d))
        self.drop = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, keep: torch.Tensor | None = None) -> torch.Tensor:
        m, n, d = x.shape
        q, k, v = self.qkv(self.n1(x)).view(m, n, 3, self.heads, d // self.heads).permute(2, 0, 3, 1, 4)
        o = F.scaled_dot_product_attention(q, k, v, attn_mask=keep)
        x = x + self.drop(self.proj(o.transpose(1, 2).reshape(m, n, d)))
        return x + self.drop(self.ff(self.n2(x)))


class Stack(nn.Module):
    def __init__(self, d: int, heads: int, layers: int, ff: int, dropout: float) -> None:
        super().__init__()
        self.blocks = nn.ModuleList([Block(d, heads, ff, dropout) for _ in range(layers)])
        self.norm = nn.LayerNorm(d)

    def forward(self, x: torch.Tensor, keep: torch.Tensor | None = None) -> torch.Tensor:
        for blk in self.blocks:
            x = blk(x, keep)
        return self.norm(x)


def encoder_stack(d: int, heads: int, layers: int, ff: int, dropout: float) -> Stack:
    return Stack(d, heads, layers, ff, dropout)


def monotone_quantiles(raw: torch.Tensor, median: torch.Tensor, scale: float | torch.Tensor) -> torch.Tensor:
    """Non-crossing quantiles: the median plus cumulative positive gaps on each side.

    ``raw`` has 6 channels (3 gaps below, nearest first; 3 above). Returns 7 ascending quantiles.
    """
    gaps = F.softplus(raw) * scale + 1e-4
    low = median[..., None] - torch.cumsum(gaps[..., :3], -1)
    high = median[..., None] + torch.cumsum(gaps[..., 3:], -1)
    return torch.cat([torch.flip(low, [-1]), median[..., None], high], -1)


def pinball_loss(q: torch.Tensor, y: torch.Tensor, mask: torch.Tensor, taus: torch.Tensor) -> torch.Tensor:
    """Quantile (check) loss of Koenker & Bassett (1978), averaged over observed cells."""
    diff = y[..., None] - q
    loss = torch.maximum(taus * diff, (taus - 1.0) * diff).mean(-1)
    m = mask.float()
    return (loss * m).sum() / m.sum().clamp_min(1.0)


# =============================================================================== FAO-56 rollout
def fao56_rollout(
    dr0: torch.Tensor,
    de0: torch.Tensor,
    taw: torch.Tensor,
    kcb: torch.Tensor,
    fc: torch.Tensor,
    p_table: torch.Tensor,
    rew: torch.Tensor,
    tew: torch.Tensor,
    et0: torch.Tensor,
    precip: torch.Tensor,
    irr: torch.Tensor,
    maintain: torch.Tensor | None = None,
) -> dict[str, torch.Tensor]:
    """Daily FAO-56 dual-Kc balance over the lead days (differentiable, parameter-free).

    Patch tensors are shaped (M,); forcings are (M, L).
    * Kcb and fc are held at their t0 values.
    * Kc_max = max(1.2, Kcb + 0.05) (Eq. 72, standard climate).
    * Kr comes from the surface layer De (Eq. 74), Ke = min(Kr (Kc_max - Kcb), few Kc_max) (Eq. 71).
    * p is adjusted for ETc (Table 22 footnote), Ks follows Eq. 84 and ET_a = (Ks Kcb + Ke) ET0 (Eq. 80).
    * Root-zone balance per Eq. 85, with deep percolation of any excess over field capacity (Eq. 88).
    * ET is capped by the available water.
    * ``maintain`` (M,) marks puddled rice under business-as-usual ponding. As in the Phase 2
      detected-irrigation scenario, irrigation each day refills the root zone (Dr = 0).
    """
    dr, de = dr0, de0
    few = (1.0 - fc).clamp(0.01, 1.0)
    kc_max = torch.maximum(torch.full_like(kcb, 1.2), kcb + 0.05)
    out = {k: [] for k in ("dr", "ks", "eta", "dp", "de", "irr")}
    for li in range(et0.shape[1]):
        e0, pi = et0[:, li], precip[:, li]
        pe = torch.where(pi >= 0.2 * e0, pi, torch.zeros_like(pi))  # FAO-56 Ch. 8 effective rain
        kr = torch.where(de <= rew, torch.ones_like(de), ((tew - de) / (tew - rew).clamp_min(1e-3)).clamp(0.0, 1.0))
        ke = torch.minimum(kr * (kc_max - kcb), few * kc_max)
        p = (p_table + 0.04 * (5.0 - (kcb + ke) * e0)).clamp(0.1, 0.8)
        ks = torch.where(
            dr > p * taw, ((taw - dr) / ((1.0 - p) * taw).clamp_min(1e-3)).clamp(0.0, 1.0), torch.ones_like(dr)
        )
        eta = (ks * kcb + ke) * e0
        irr_l = irr[:, li]
        if maintain is not None:
            irr_l = torch.where(maintain, F.relu(dr - pe + eta), irr_l)
        water_in = pe + irr_l
        dr_new = dr - water_in + eta
        dp = F.relu(-dr_new)
        over = F.relu(dr_new - taw)  # cannot deplete beyond TAW: ET limited by available water
        eta = eta - over
        dr = dr_new.clamp(0.0, None) - over
        de = ((de - water_in).clamp_min(0.0) + ke * e0 / few).clamp(0.0, None)
        de = torch.minimum(de, tew)
        for k, v in (("dr", dr), ("ks", ks), ("eta", eta), ("dp", dp), ("de", de), ("irr", irr_l)):
            out[k].append(v)
    return {k: torch.stack(v, dim=1) for k, v in out.items()}


# =============================================================================== shared helpers
def latest_valid(values: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    """Most recent valid value per patch from oldest-first histories (B, N, P, P) -> (B, P, P); NaN if none."""
    idx = torch.arange(values.shape[1], device=values.device)[None, :, None, None].expand_as(values)
    last = torch.where(mask, idx, torch.full_like(idx, -1)).max(dim=1).values  # (B, P, P)
    val = values.gather(1, last.clamp_min(0)[:, None])[:, 0]
    return torch.where(last >= 0, val, torch.full_like(val, float("nan")))


def latest_age(dt: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    """Age (days before the cutoff) of the most recent valid observation; NaN if none. dt is (B, N)."""
    big = torch.full_like(dt, float("inf"))[:, :, None, None].expand(*mask.shape)
    age = torch.where(mask, dt[:, :, None, None].expand(*mask.shape), big).min(dim=1).values
    return torch.where(torch.isfinite(age), age, torch.full_like(age, float("nan")))


def prior_rollout(
    batch: dict[str, torch.Tensor],
    wx: torch.Tensor,
    irr: torch.Tensor,
    chip: int,
    p_by_crop: torch.Tensor,
    use_sar_init: bool = True,
    plan_given: torch.Tensor | None = None,
) -> dict[str, torch.Tensor]:
    """FAO-56 dual-Kc rollout from the Phase 2 state at t0, per patch (M = B*P*P rows).

    Without a plan (``plan_given`` False or None), puddled rice keeps business-as-usual ponding.
    With a plan, irrigation is exactly the plan, so "no irrigation" scenarios drain the paddy.

    ``wx`` (B, L, 5) is lead weather in forecast-channel order; ``irr`` (M, L) irrigation in mm/day.
    The surface layer starts from the latest SAR relative wetness (De0 = TEW (1 - SSM)) when available,
    else at REW.
    """
    b, p = wx.shape[0], chip
    st = batch["state"].reshape(b * p * p, -1)
    taw = st[:, DC["taw"]].clamp_min(1.0)
    dr0 = st[:, DC["dr_det"]].clamp(min=0.0).minimum(taw)
    crop = batch["crop0"].reshape(-1).clamp(0, len(p_by_crop) - 1)
    rew = batch["static"][:, 3].repeat_interleave(p * p)
    tew = batch["static"][:, 4].repeat_interleave(p * p)
    de0 = rew.clone()
    if use_sar_init:
        last = latest_valid(batch["sar_x"][..., SC["ssm"]], batch["sar_mask"]).reshape(-1)
        de0 = torch.where(torch.isfinite(last), tew * (1.0 - last.clamp(0, 1)), de0)
    rep = lambda t: t.repeat_interleave(p * p, dim=0)  # noqa: E731 - (B, L) -> (M, L)
    ponded = st[:, DC["ponded"]].nan_to_num(0.0) > 0.5
    given = torch.zeros_like(ponded) if plan_given is None else plan_given.repeat_interleave(p * p)
    return fao56_rollout(
        dr0=dr0,
        de0=de0,
        taw=taw,
        kcb=st[:, DC["kcb"]].nan_to_num(0.15).clamp(0.15, 1.3),
        fc=st[:, DC["fc"]].nan_to_num(0.0).clamp(0.0, 1.0),
        p_table=p_by_crop[crop],
        rew=rew,
        tew=tew,
        et0=rep(wx[..., 0]).clamp_min(0.0),
        precip=rep(wx[..., 2]).clamp_min(0.0),
        irr=irr,
        maintain=ponded & ~given,
    ) | {"taw": taw, "dr0": dr0}


# =============================================================================== the network
class STFusionNet(nn.Module):
    def __init__(self, cfg: ModelConfig, normalizer: Normalizer) -> None:
        super().__init__()
        self.cfg = cfg
        d = cfg.d_model
        for key in ("opt", "sar", "daily", "weather", "forecast", "static", "sar_inc") + (
            ("clay",) if cfg.use_clay else ()
        ):
            m, s = normalizer.stats[key]
            self.register_buffer(f"{key}_m", torch.tensor(m, dtype=torch.float32))
            self.register_buffer(f"{key}_s", torch.tensor(s, dtype=torch.float32))
        self.register_buffer("taus", torch.tensor(QUANTILES, dtype=torch.float32))
        self.register_buffer("p_by_crop", torch.tensor(P_TABLE_BY_CODE, dtype=torch.float32))

        self.time_enc = ContinuousTimeEncoding(cfg.n_time_freq, d)
        self.type_emb = nn.Embedding(3, d)  # 0 optical, 1 SAR, 2 daily physics/weather
        self.state_query = nn.Parameter(torch.randn(1, 1, d) * 0.02)
        if cfg.use_optical:
            self.opt_in = nn.Linear(len(OC) + 1, d)
            if cfg.use_clay:
                self.clay_in = nn.Linear(cfg.clay_dim, d)
        if cfg.use_sar:
            self.wcm = LearnableWaterCloud(cfg.learnable_wcm)
            self.sar_in = nn.Linear(len(SC) + 2 + cfg.n_tracks + 2, d)
        if cfg.use_physics_inputs:
            self.daily_in = nn.Linear(len(DC) + 1 + len(WC), d)
            self.state_in = nn.Linear(6, d)
        self.temporal = encoder_stack(d, cfg.n_heads, cfg.temporal_layers, cfg.ff_mult, cfg.dropout)

        self.static_in = nn.Linear(10, d)
        self.crop_emb = nn.Embedding(cfg.n_crops, d)
        self.pos2d = nn.Parameter(torch.randn(1, cfg.chip * cfg.chip, d) * 0.02)
        self.spatial = encoder_stack(d, cfg.n_heads, cfg.spatial_layers, cfg.ff_mult, cfg.dropout)

        n_lead_feats = len(FC) + 2 + 2 + 8 + (4 if cfg.use_physics_inputs else 0)
        self.lead_in = nn.Linear(n_lead_feats, d)
        self.lead_emb = nn.Embedding(cfg.lead_days, d)
        self.decoder = encoder_stack(d, cfg.n_heads, cfg.decoder_layers, cfg.ff_mult, cfg.dropout)
        causal = torch.tril(torch.ones(cfg.lead_days + 1, cfg.lead_days + 1, dtype=torch.bool))  # True = attend
        self.register_buffer("causal_keep", causal)

        self.head = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, 7 * 3 + 5))
        self.dr0_head = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, 1))
        nn.init.zeros_(self.head[-1].weight)
        nn.init.zeros_(self.head[-1].bias)
        nn.init.zeros_(self.dr0_head[-1].weight)
        nn.init.zeros_(self.dr0_head[-1].bias)

    # ------------------------------------------------------------------ helpers
    def _norm(self, x: torch.Tensor, key: str) -> torch.Tensor:
        return (x - getattr(self, f"{key}_m")) / getattr(self, f"{key}_s")

    @staticmethod
    def _to_patch_seq(x: torch.Tensor) -> torch.Tensor:
        """(B, N, P, P, ...) -> (B*P*P, N, ...)."""
        b, n, p1, p2 = x.shape[:4]
        perm = (0, 2, 3, 1, *range(4, x.dim()))
        return x.permute(*perm).reshape(b * p1 * p2, n, *x.shape[4:])

    def lead_weather(self, batch: dict[str, torch.Tensor], weather: str) -> torch.Tensor:
        """(B, L, 5) lead-day weather in forecast-channel order for the chosen information setting."""
        if weather == "perfect":  # realised weather: the upper bound of forecast skill
            w = batch["weather_future"]
            return torch.stack(
                [w[..., WC["et0"]], w[..., WC["vpd"]], w[..., WC["precip"]], w[..., WC["tmax"]], w[..., WC["tmin"]]],
                dim=-1,
            )
        if weather == "forecast" and self.cfg.use_forecast:
            return batch["forecast"]
        h = batch["weather_hist"][:, -7:]  # trailing week, persisted (no forecast information)
        persist = torch.stack(
            [h[..., WC["et0"]], h[..., WC["vpd"]], h[..., WC["precip"]], h[..., WC["tmax"]], h[..., WC["tmin"]]],
            dim=-1,
        ).mean(1, keepdim=True)
        return persist.expand(-1, self.cfg.lead_days, -1)

    def physics_prior(
        self, batch: dict[str, torch.Tensor], wx: torch.Tensor, irr: torch.Tensor, plan_given: torch.Tensor
    ) -> dict[str, torch.Tensor]:
        """FAO-56 rollout from the t0 state under the lead weather and irrigation (per patch)."""
        return prior_rollout(
            batch, wx, irr, self.cfg.chip, self.p_by_crop, use_sar_init=self.cfg.use_sar, plan_given=plan_given
        )

    def last_observations(self, batch: dict[str, torch.Tensor]) -> dict[str, torch.Tensor]:
        """Latest valid SSM / NDMI-residual per patch and their ages (NaN where absent or stream unused)."""
        b, p = batch["state"].shape[0], self.cfg.chip
        nan = torch.full((b, p, p), float("nan"), device=batch["state"].device)
        out = {"ssm": nan, "ssm_age": nan, "ssm_mean": nan, "ndmi": nan, "ndmi_age": nan, "ndmi_mean": nan}

        def masked_mean(v: torch.Tensor, m: torch.Tensor) -> torch.Tensor:
            mean = torch.where(m, v, 0.0).sum(1) / m.sum(1).clamp_min(1)
            return torch.where(m.any(1), mean, torch.full_like(mean, float("nan")))

        if self.cfg.use_sar:
            v, m = batch["sar_x"][..., SC["ssm"]], batch["sar_mask"]
            out["ssm"], out["ssm_age"], out["ssm_mean"] = (
                latest_valid(v, m),
                latest_age(batch["sar_dt"], m),
                masked_mean(v, m),
            )
        if self.cfg.use_optical:
            v, m = batch["opt_x"][..., OC["ndmi_resid"]], batch["opt_mask"]
            out["ndmi"], out["ndmi_age"], out["ndmi_mean"] = (
                latest_valid(v, m),
                latest_age(batch["opt_dt"], m),
                masked_mean(v, m),
            )
        return out

    # ------------------------------------------------------------------ forward
    def forward(
        self,
        batch: dict[str, torch.Tensor],
        plan: torch.Tensor | None = None,
        plan_given: torch.Tensor | None = None,
        weather: str = "forecast",
    ) -> dict[str, torch.Tensor]:
        """``plan`` (B, L, P, P) irrigation in mm/day; ``plan_given`` (B,) bool selects scenario mode."""
        cfg = self.cfg
        b, p, L = batch["state"].shape[0], cfg.chip, cfg.lead_days
        m = b * p * p
        dev = batch["state"].device
        if plan is None:
            plan = torch.zeros(b, L, p, p, device=dev)
        if plan_given is None:
            plan_given = torch.zeros(b, dtype=torch.bool, device=dev)
        plan_flag = plan_given[:, None, None, None].float().expand(b, L, p, p)
        plan = plan * plan_flag
        plan_seq = plan.permute(0, 2, 3, 1).reshape(m, L)
        flag_seq = plan_flag.permute(0, 2, 3, 1).reshape(m, L)

        tokens, masks = [], []
        if cfg.use_optical:
            x = self._norm(batch["opt_x"], "opt")
            x = torch.cat([x, batch["opt_clear"][:, :, None, None, None].expand(*x.shape[:4], 1)], -1)
            tok = self.opt_in(x)
            if cfg.use_clay and "clay" in batch:
                tok = tok + self.clay_in(self._norm(batch["clay"], "clay"))
            tok = tok + (self.time_enc(batch["opt_dt"], batch["opt_doy"]) + self.type_emb.weight[0])[:, :, None, None]
            tokens.append(self._to_patch_seq(tok))
            masks.append(self._to_patch_seq(batch["opt_mask"]))
        if cfg.use_sar:
            sx = batch["sar_x"]
            inc = batch["sar_inc"][:, :, None, None].expand(*sx.shape[:4])
            soil_db, tau2 = self.wcm(sx[..., SC["vv_db"]], batch["sar_ndvi"], inc)
            track = F.one_hot(batch["sar_track"].clamp(0, cfg.n_tracks - 1), cfg.n_tracks).float()
            feats = torch.cat(
                [
                    self._norm(sx, "sar"),
                    ((sx[..., SC["vh_db"]] - sx[..., SC["vv_db"]] + 6.0) / 3.0)[..., None],
                    self._norm(inc[..., None], "sar_inc"),
                    track[:, :, None, None, :].expand(*sx.shape[:4], cfg.n_tracks),
                    ((soil_db - self.sar_m[SC["vv_db"]]) / self.sar_s[SC["vv_db"]])[..., None],
                    tau2[..., None],
                ],
                dim=-1,
            )
            tok = self.sar_in(feats)
            tok = tok + (self.time_enc(batch["sar_dt"], batch["sar_doy"]) + self.type_emb.weight[1])[:, :, None, None]
            tokens.append(self._to_patch_seq(tok))
            masks.append(self._to_patch_seq(batch["sar_mask"]))
        if cfg.use_physics_inputs:
            dx = batch["daily_x"]
            ratio = (dx[..., DC["dr_det"]] / dx[..., DC["taw"]].clamp_min(1.0)).clamp(0, 1)[..., None]
            wx_h = self._norm(batch["weather_hist"], "weather")[:, :, None, None, :].expand(*dx.shape[:4], len(WC))
            tok = self.daily_in(torch.cat([self._norm(dx, "daily"), ratio, wx_h], -1))
            tok = (
                tok + (self.time_enc(batch["daily_dt"], batch["daily_doy"]) + self.type_emb.weight[2])[:, :, None, None]
            )
            tokens.append(self._to_patch_seq(tok))
            masks.append(torch.ones(m, dx.shape[1], dtype=torch.bool, device=dev))

        seq = torch.cat([self.state_query.expand(m, 1, -1), *tokens], dim=1)
        valid = torch.cat([torch.ones(m, 1, dtype=torch.bool, device=dev), *masks], dim=1)
        h = self.temporal(seq, valid[:, None, None, :])[:, 0]  # (M, d) patch state

        # static context, crop (farmer-declared in deployment) and the t0 physics state
        static = self._norm(batch["static"], "static")
        ctx = self.static_in(static).repeat_interleave(p * p, dim=0)
        ctx = ctx + self.crop_emb(batch["crop0"].reshape(-1).clamp(0, cfg.n_crops - 1))
        st = batch["state"].reshape(m, -1)
        if cfg.use_physics_inputs:
            taw0 = st[:, DC["taw"]].clamp_min(1.0)
            sfeat = torch.stack(
                [
                    (st[:, DC["dr_det"]] / taw0).clamp(0, 1),
                    st[:, DC["ks_det"]].nan_to_num(1.0),
                    st[:, DC["kcb"]].nan_to_num(0.15),
                    st[:, DC["fc"]].nan_to_num(0.0),
                    (taw0 - self.daily_m[DC["taw"]]) / self.daily_s[DC["taw"]],
                    st[:, DC["ponded"]].nan_to_num(0.0),
                ],
                dim=-1,
            )
            ctx = ctx + self.state_in(sfeat)
        h = (h + ctx).reshape(b, p * p, -1) + self.pos2d
        h = self.spatial(h).reshape(m, -1)

        # physics prior rollout under the lead weather and (scenario or zero) irrigation
        wx = self.lead_weather(batch, weather)  # (B, L, 5)
        prior = self.physics_prior(batch, wx, plan_seq, plan_given)
        taw = prior["taw"]

        # persistence anchors: last valid observation of each observable and its age (days)
        last = {k: v.reshape(m) for k, v in self.last_observations(batch).items()}
        has_ssm, has_ndmi = torch.isfinite(last["ssm"]), torch.isfinite(last["ndmi"])
        last_feats = torch.stack(
            [
                last["ssm"].nan_to_num(0.5),
                (last["ssm_age"].nan_to_num(60.0) / 30.0).clamp(0, 2),
                last["ssm_mean"].nan_to_num(0.5),
                has_ssm.float(),
                last["ndmi"].nan_to_num(0.0) / 0.05,
                (last["ndmi_age"].nan_to_num(60.0) / 30.0).clamp(0, 2),
                last["ndmi_mean"].nan_to_num(0.0) / 0.05,
                has_ndmi.float(),
            ],
            dim=-1,
        )[:, None, :].expand(m, L, 8)
        cum = torch.stack([wx[..., 2].clamp_min(0).cumsum(1) / 25.0, wx[..., 0].clamp_min(0).cumsum(1) / 25.0], -1)
        lead_feats = [
            self._norm(wx, "forecast").repeat_interleave(p * p, dim=0),
            cum.repeat_interleave(p * p, dim=0),
            (plan_seq / EVENT_DEPTH_MM)[..., None],
            flag_seq[..., None],
            last_feats,
        ]
        if cfg.use_physics_inputs:
            lead_feats += [
                (prior["dr"] / taw[:, None])[..., None],
                prior["ks"][..., None],
                (prior["eta"] / 5.0)[..., None],
                (prior["dp"] / 10.0)[..., None],
            ]
        lt = self.lead_in(torch.cat(lead_feats, -1))  # (M, L, d)
        lead_idx = torch.arange(L, device=dev)
        lead_doy = batch["lead_doy"].repeat_interleave(p * p, dim=0)
        lt = lt + self.lead_emb(lead_idx)[None] + self.time_enc(-(lead_idx.float() + 0.5).expand(m, L), lead_doy)
        z = self.decoder(torch.cat([h[:, None], lt], 1), self.causal_keep)[:, 1:]  # (M, L, d)
        raw = self.head(z).float()

        # ---- heads
        # observables: the last observation, its age and the history mean enter as decoder features (mean
        # reversion is learned); a hard persistence anchor in the output was tested and slowed learning
        q_ssm = monotone_quantiles(raw[..., 1:7], torch.sigmoid(raw[..., 0]), 0.05)
        q_ndmi = monotone_quantiles(raw[..., 8:14], raw[..., 7] * 0.05, 0.02)
        dr0_logit = self.dr0_head(h).float()[:, 0]
        if cfg.physics_prior and cfg.use_physics_inputs:
            prior_rel = (prior["dr"] / taw[:, None]).clamp(0.0, 1.0)
            if cfg.dr_head == "residual":
                # linear residual on the FAO-56 rollout: full-strength gradients everywhere in [0, TAW], so the
                # network can learn the refill-driven blend between rollout and current state
                dr_med_rel = (prior_rel + 0.5 * torch.tanh(raw[..., 14])).clamp(0.0, 1.0)
            else:
                # gated prior: g * FAO-56 rollout + (1 - g) * free estimate, g learned per patch and lead (g0 ~ 0.88)
                gate = torch.sigmoid(raw[..., 25] + 2.0)
                dr_med_rel = gate * prior_rel + (1.0 - gate) * torch.sigmoid(raw[..., 14])
            dr0_rel = torch.sigmoid(torch.logit((prior["dr0"] / taw).clamp(1e-3, 1 - 1e-3)) + dr0_logit)
        else:
            dr_med_rel = torch.sigmoid(raw[..., 14])
            dr0_rel = torch.sigmoid(dr0_logit)
        if cfg.dr_median_decoupled:
            # with refill-skewed depletion, coupling would let every quantile loss move the median; detaching it for
            # the gaps keeps the median a median (values and monotonicity unchanged, only gradients differ)
            q_dr_rel = monotone_quantiles(raw[..., 15:21], dr_med_rel.detach(), 0.05)
            q_dr_rel = torch.cat([q_dr_rel[..., :3], dr_med_rel[..., None], q_dr_rel[..., 4:]], -1).clamp(0.0, 1.0)
        else:
            q_dr_rel = monotone_quantiles(raw[..., 15:21], dr_med_rel, 0.05).clamp(0.0, 1.0)
        et0 = wx[..., 0].repeat_interleave(p * p, dim=0).clamp_min(0.0)
        kcb0 = st[:, DC["kcb"]].nan_to_num(0.15).clamp(0.15, 1.3)
        kc_max = torch.maximum(torch.full_like(kcb0, 1.2), kcb0 + 0.05)
        eta = kc_max[:, None] * et0 * torch.sigmoid(raw[..., 21])
        dp = 10.0 * F.softplus(raw[..., 22] - 2.0)
        cr = F.softplus(raw[..., 23] - 3.0)
        irr_hat = 10.0 * F.softplus(raw[..., 24] - 2.0)

        def back(t: torch.Tensor) -> torch.Tensor:  # (M, L, ...) -> (B, L, P, P, ...)
            return t.reshape(b, p, p, L, *t.shape[2:]).permute(0, 3, 1, 2, *range(4, t.dim() + 2))

        return {
            "q_ssm": back(q_ssm),
            "q_ndmi": back(q_ndmi),
            "q_dr": back(q_dr_rel * taw[:, None, None]),
            "dr0": (dr0_rel * taw).reshape(b, p, p),
            "eta": back(eta),
            "dp": back(dp),
            "cr": back(cr),
            "irr_hat": back(irr_hat),
            "taw": taw.reshape(b, p, p),
            "prior_dr": back(prior["dr"]),
            "prior_ks": back(prior["ks"]),
            "prior_eta": back(prior["eta"]),
            "prior_dp": back(prior["dp"]),
            "kcb0": kcb0.reshape(b, p, p),
            "fc0": st[:, DC["fc"]].nan_to_num(0.0).clamp(0, 1).reshape(b, p, p),
            "p0": self.p_by_crop[batch["crop0"].reshape(-1).clamp(0, cfg.n_crops - 1)].reshape(b, p, p),
            "et0": wx[..., 0].clamp_min(0.0),
            "precip": wx[..., 2].clamp_min(0.0),
            "plan": plan,
            "plan_flag": plan_flag,
        }


# =============================================================================== losses
@dataclass
class LossWeights:
    ssm: float = 1.0
    ndmi: float = 1.0
    dr: float = 1.0
    aux: float = 0.1  # ET_a, DP and implied irrigation anchored to the FAO-56 reanalysis
    physics: float = 1.0  # water-balance residual + constitutive flux laws (0 disables)
    cr_l1: float = 0.05
    ndmi_scale: float = 0.05  # NDMI-residual units -> pinball scale comparable to SSM


def effective_rain(precip: torch.Tensor, et0: torch.Tensor) -> torch.Tensor:
    return torch.where(precip >= 0.2 * et0, precip, torch.zeros_like(precip))


def water_balance_terms(out: dict[str, torch.Tensor]) -> dict[str, torch.Tensor]:
    """Residual of the median trajectory and violations of the FAO-56 flux laws (mm/day), (B, L, P, P)."""
    q = out["q_dr"][..., 3]  # median depletion (mm)
    dr_prev = torch.cat([out["dr0"][:, None], q[:, :-1]], dim=1)
    et0 = out["et0"][:, :, None, None]
    pe = effective_rain(out["precip"], out["et0"])[:, :, None, None]
    given = out["plan_flag"] > 0.5
    irr = torch.where(given, out["plan"], out["irr_hat"])
    resid = q - dr_prev - (out["eta"] + out["dp"] - pe - irr - out["cr"])
    taw = out["taw"][:, None]
    p = out["p0"][:, None]
    ks = torch.where(
        dr_prev > p * taw, ((taw - dr_prev) / ((1 - p) * taw).clamp_min(1e-3)).clamp(0, 1), torch.ones_like(dr_prev)
    )
    kcb, fc = out["kcb0"][:, None], out["fc0"][:, None]
    kc_max = torch.maximum(torch.full_like(kcb, 1.2), kcb + 0.05)
    et_lo = ks * kcb * et0
    et_hi = torch.minimum(kc_max, ks * kcb + (1 - fc).clamp(0.01, 1) * kc_max) * et0
    et_viol = F.relu(et_lo - out["eta"]) + F.relu(out["eta"] - et_hi)
    dp_law = out["dp"] - F.relu(pe + irr + out["cr"] - out["eta"] - dr_prev)
    return {"residual": resid, "et_violation": et_viol, "dp_law": dp_law, "irr_used": irr}


def compute_losses(
    out: dict[str, torch.Tensor], batch: dict[str, torch.Tensor], w: LossWeights, taus: torch.Tensor
) -> dict[str, torch.Tensor]:
    y_ssm, y_ndmi = batch["y_ssm"], batch["y_ndmi"]
    m_ssm, m_ndmi = torch.isfinite(y_ssm), torch.isfinite(y_ndmi)
    l_ssm = pinball_loss(out["q_ssm"], y_ssm.nan_to_num(0.0), m_ssm, taus)
    l_ndmi = pinball_loss(out["q_ndmi"] / w.ndmi_scale, y_ndmi.nan_to_num(0.0) / w.ndmi_scale, m_ndmi, taus)
    taw = out["taw"][:, None]
    y_dr = batch["y_dr"]
    m_dr = torch.isfinite(y_dr)
    l_dr = pinball_loss(out["q_dr"] / taw[..., None], (y_dr.nan_to_num(0.0) / taw), m_dr, taus)

    huber = lambda a, b: F.smooth_l1_loss(a, b.nan_to_num(0.0), beta=1.0)  # noqa: E731
    l_aux = huber(out["eta"], batch["y_etc"]) / 5.0 + huber(out["dp"], batch["y_dp"]) / 10.0
    free = out["plan_flag"] < 0.5  # implied irrigation is only free when no plan is supplied
    if free.any():
        l_aux = l_aux + huber(out["irr_hat"][free], batch["y_irr"][free]) / 10.0

    terms = water_balance_terms(out)
    l_res = (terms["residual"] / 5.0).pow(2).mean()
    l_flux = (terms["et_violation"] / 5.0).pow(2).mean() + (terms["dp_law"] / 10.0).pow(2).mean()
    l_cr = out["cr"].mean() / 5.0
    total = w.ssm * l_ssm + w.ndmi * l_ndmi + w.dr * l_dr + w.aux * l_aux
    if w.physics > 0:
        total = total + w.physics * (l_res + l_flux) + w.cr_l1 * l_cr
    return {
        "total": total,
        "ssm": l_ssm.detach(),
        "ndmi": l_ndmi.detach(),
        "dr": l_dr.detach(),
        "aux": l_aux.detach(),
        "residual": l_res.detach(),
        "flux": l_flux.detach(),
        "cr": l_cr.detach(),
    }
