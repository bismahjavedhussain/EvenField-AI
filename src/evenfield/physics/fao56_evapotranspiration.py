"""FAO-56 Penman-Monteith reference evapotranspiration, crop coefficients and root-zone water balance.

Implements Allen, Pereira, Raes & Smith (1998), *Crop evapotranspiration*, FAO Irrigation and
Drainage Paper 56 (https://www.fao.org/4/x0490e/x0490e00.htm). Equation numbers in docstrings refer
to that text. All functions are vectorised over numpy arrays.

* Reference ET: daily ET0 (Eq. 6) with radiation from measured or reanalysis shortwave (Eqs. 21-40),
  vapour pressure from dew point or RHmax/RHmin (Eqs. 11-19), and wind reduced to 2 m (Eq. 47).
* Crop water demand: single Kc curves (Table 12, Eqs. 62/65 climate adjustment). The dual
  coefficient uses basal Kcb (Table 17) and soil evaporation Ke (Eqs. 69-77).
* Satellite canopy: Kcb from Sentinel-2 fraction cover via the Allen & Pereira (2009) density
  coefficient, so the water balance follows the observed canopy rather than a calendar.
* Root-zone balance (Eqs. 82-88): TAW, RAW with the p adjustment, water-stress coefficient Ks, deep
  percolation. Run as scenarios (rain-only demand; SAR-detected irrigation; FAO-managed refill).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

SIGMA_MJ = 4.903e-9  # Stefan-Boltzmann constant, MJ K-4 m-2 day-1
GSC = 0.0820  # solar constant, MJ m-2 min-1
ALBEDO_GRASS = 0.23


# =============================================================================== psychrometrics (Ch. 3)
def atmospheric_pressure(z_m: float | np.ndarray) -> np.ndarray:
    """Eq. 7: P = 101.3 ((293 - 0.0065 z) / 293)^5.26  [kPa]."""
    return 101.3 * ((293.0 - 0.0065 * np.asarray(z_m, dtype=float)) / 293.0) ** 5.26


def psychrometric_constant(pressure_kpa: float | np.ndarray) -> np.ndarray:
    """Eq. 8: gamma = 0.665e-3 P  [kPa C-1]."""
    return 0.665e-3 * np.asarray(pressure_kpa, dtype=float)


def saturation_vapour_pressure(t_c: float | np.ndarray) -> np.ndarray:
    """Eq. 11: e0(T) = 0.6108 exp(17.27 T / (T + 237.3))  [kPa]."""
    t = np.asarray(t_c, dtype=float)
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def svp_slope(t_mean_c: float | np.ndarray) -> np.ndarray:
    """Eq. 13: Delta = 4098 e0(T) / (T + 237.3)^2  [kPa C-1]."""
    t = np.asarray(t_mean_c, dtype=float)
    return 4098.0 * saturation_vapour_pressure(t) / (t + 237.3) ** 2


def mean_saturation_vapour_pressure(tmax: np.ndarray, tmin: np.ndarray) -> np.ndarray:
    """Eq. 12: es = (e0(Tmax) + e0(Tmin)) / 2."""
    return (saturation_vapour_pressure(tmax) + saturation_vapour_pressure(tmin)) / 2.0


def actual_vapour_pressure(
    tmax: np.ndarray,
    tmin: np.ndarray,
    rh_max: np.ndarray | None = None,
    rh_min: np.ndarray | None = None,
    tdew: np.ndarray | None = None,
    rh_mean: np.ndarray | None = None,
) -> np.ndarray:
    """Actual vapour pressure ea [kPa], using the best available input in FAO-56 order of preference.

    1. Dew point, Eq. 14: ea = e0(Tdew).
    2. RHmax and RHmin, Eq. 17: ea = [e0(Tmin) RHmax/100 + e0(Tmax) RHmin/100] / 2.
    3. RHmean, Eq. 19: ea = RHmean/100 * es.
    Gaps in a preferred input are filled from the next method.
    """
    tmax, tmin = np.asarray(tmax, dtype=float), np.asarray(tmin, dtype=float)
    out = np.full(np.broadcast(tmax, tmin).shape, np.nan)
    if tdew is not None:
        out = saturation_vapour_pressure(tdew).astype(float)
    if rh_max is not None and rh_min is not None:
        alt = (
            saturation_vapour_pressure(tmin) * np.asarray(rh_max, float) / 100.0
            + saturation_vapour_pressure(tmax) * np.asarray(rh_min, float) / 100.0
        ) / 2.0
        out = np.where(np.isfinite(out), out, alt)
    if rh_mean is not None:
        alt = np.asarray(rh_mean, float) / 100.0 * mean_saturation_vapour_pressure(tmax, tmin)
        out = np.where(np.isfinite(out), out, alt)
    return out


def vapour_pressure_deficit(tmax: np.ndarray, tmin: np.ndarray, ea: np.ndarray) -> np.ndarray:
    """VPD = es - ea [kPa], with es from Eq. 12 (never negative)."""
    return np.maximum(mean_saturation_vapour_pressure(tmax, tmin) - np.asarray(ea, float), 0.0)


# =============================================================================== radiation (Ch. 3)
def extraterrestrial_radiation(lat_deg: float | np.ndarray, doy: np.ndarray) -> np.ndarray:
    """Eqs. 21-25: daily Ra [MJ m-2 day-1] from latitude and day of year."""
    phi = np.radians(np.asarray(lat_deg, dtype=float))
    j = np.asarray(doy, dtype=float)
    dr = 1.0 + 0.033 * np.cos(2.0 * np.pi * j / 365.0)
    delta = 0.409 * np.sin(2.0 * np.pi * j / 365.0 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(delta), -1.0, 1.0))
    return (
        (24.0 * 60.0 / np.pi) * GSC * dr * (ws * np.sin(phi) * np.sin(delta) + np.cos(phi) * np.cos(delta) * np.sin(ws))
    )


def clear_sky_radiation(ra: np.ndarray, z_m: float) -> np.ndarray:
    """Eq. 37: Rso = (0.75 + 2e-5 z) Ra."""
    return (0.75 + 2e-5 * z_m) * np.asarray(ra, dtype=float)


def net_longwave_radiation(
    tmax: np.ndarray, tmin: np.ndarray, ea: np.ndarray, rs: np.ndarray, rso: np.ndarray
) -> np.ndarray:
    """Eq. 39: Rnl = sigma [(Tmax,K^4 + Tmin,K^4)/2] (0.34 - 0.14 sqrt(ea)) (1.35 Rs/Rso - 0.35), Rs/Rso <= 1."""
    tk4 = ((np.asarray(tmax, float) + 273.16) ** 4 + (np.asarray(tmin, float) + 273.16) ** 4) / 2.0
    ratio = np.clip(np.asarray(rs, float) / np.maximum(np.asarray(rso, float), 1e-6), 0.25, 1.0)
    return SIGMA_MJ * tk4 * (0.34 - 0.14 * np.sqrt(np.maximum(ea, 0.0))) * (1.35 * ratio - 0.35)


def wind_at_2m(u_z: np.ndarray, z_m: float = 10.0) -> np.ndarray:
    """Eq. 47: u2 = uz 4.87 / ln(67.8 z - 5.42)."""
    return np.asarray(u_z, dtype=float) * 4.87 / np.log(67.8 * z_m - 5.42)


@dataclass
class ET0Components:
    et0: np.ndarray
    rn: np.ndarray
    rns: np.ndarray
    rnl: np.ndarray
    ra: np.ndarray
    rso: np.ndarray
    es: np.ndarray
    ea: np.ndarray
    vpd: np.ndarray
    delta: np.ndarray
    gamma: np.ndarray
    u2: np.ndarray


def et0_penman_monteith(
    tmax: np.ndarray,
    tmin: np.ndarray,
    rs: np.ndarray,
    u2: np.ndarray,
    ea: np.ndarray,
    lat_deg: float,
    doy: np.ndarray,
    z_m: float,
    g: float | np.ndarray = 0.0,
) -> ET0Components:
    """Eq. 6, daily FAO-56 Penman-Monteith reference ET [mm day-1] for a hypothetical grass surface.

    ET0 = [0.408 Delta (Rn - G) + gamma (900 / (T + 273)) u2 (es - ea)] / [Delta + gamma (1 + 0.34 u2)],
    with T = (Tmax + Tmin)/2 (Eq. 9) and soil heat flux G ~ 0 at the daily step (Eq. 42).
    """
    tmax, tmin = np.asarray(tmax, float), np.asarray(tmin, float)
    t = (tmax + tmin) / 2.0
    delta = svp_slope(t)
    gamma = psychrometric_constant(atmospheric_pressure(z_m))
    es = mean_saturation_vapour_pressure(tmax, tmin)
    ra = extraterrestrial_radiation(lat_deg, doy)
    rso = clear_sky_radiation(ra, z_m)
    rns = (1.0 - ALBEDO_GRASS) * np.asarray(rs, float)
    rnl = net_longwave_radiation(tmax, tmin, ea, rs, rso)
    rn = rns - rnl
    u2 = np.asarray(u2, float)
    num = 0.408 * delta * (rn - g) + gamma * (900.0 / (t + 273.0)) * u2 * (es - ea)
    den = delta + gamma * (1.0 + 0.34 * u2)
    et0 = np.maximum(num / den, 0.0)
    return ET0Components(
        et0, rn, rns, rnl, ra, rso, es, np.asarray(ea, float), np.maximum(es - ea, 0.0), delta, gamma, u2
    )


def et0_from_open_meteo(daily: pd.DataFrame, lat_deg: float, z_m: float) -> pd.DataFrame:
    """Daily ET0 and VPD from an Open-Meteo frame with ``FAO56_DAILY_VARIABLES`` (wind in m/s)."""
    d = daily
    ea = actual_vapour_pressure(
        d["temperature_2m_max"].to_numpy(),
        d["temperature_2m_min"].to_numpy(),
        rh_max=d.get("relative_humidity_2m_max", pd.Series(np.nan, index=d.index)).to_numpy(),
        rh_min=d.get("relative_humidity_2m_min", pd.Series(np.nan, index=d.index)).to_numpy(),
        tdew=d.get("dew_point_2m_mean", pd.Series(np.nan, index=d.index)).to_numpy(),
    )
    comp = et0_penman_monteith(
        d["temperature_2m_max"].to_numpy(),
        d["temperature_2m_min"].to_numpy(),
        d["shortwave_radiation_sum"].to_numpy(),
        wind_at_2m(d["wind_speed_10m_mean"].to_numpy(), 10.0),
        ea,
        lat_deg,
        d.index.dayofyear.to_numpy(),
        z_m,
    )
    return pd.DataFrame(
        {
            "et0": comp.et0,
            "vpd": comp.vpd,
            "rn": comp.rn,
            "ea": comp.ea,
            "u2": comp.u2,
            "precip": d["precipitation_sum"].to_numpy(),
            "rh_min": d.get("relative_humidity_2m_min", np.nan),
        },
        index=d.index,
    )


# =============================================================================== crops (Ch. 6-8)
@dataclass(frozen=True)
class CropParams:
    """FAO-56 crop parameters. Stage lengths follow Pakistani calendars (see docs/PROBLEM_AND_CLAIMS.md)."""

    name: str
    kc_ini: float
    kc_mid: float
    kc_end: float
    kcb_ini: float
    kcb_mid: float
    kcb_end: float
    h_max_m: float
    zr_min_m: float
    zr_max_m: float
    p_table: float
    stages_days: tuple[int, int, int, int]  # L_ini, L_dev, L_mid, L_late
    kc_min: float = 0.15
    flooded: bool = False
    notes: str = ""

    @property
    def season_days(self) -> int:
        return int(sum(self.stages_days))


# Values from FAO-56 Tables 12 (Kc, h), 17 (Kcb), 22 (Zr, p) and 11 (stage lengths); ranges use midpoints.
# Root depth runs from an assumed 0.20 m at sowing to the Table 22 midpoint (Zr_max). Table 22 notes that
# smaller values suit scheduling and larger ones suit stress modelling.
CROPS: dict[str, CropParams] = {
    "wheat": CropParams(
        "wheat",
        0.30,
        1.15,
        0.30,
        0.15,
        1.10,
        0.22,
        1.0,
        0.20,
        1.25,
        0.55,
        (25, 35, 65, 40),
        notes="FAO-56 spring wheat (spring-habit cultivars sown Oct/Nov); stages Table 11 'Grains (small), Pakistan; Arid Reg.'",
    ),
    "cotton": CropParams(
        "cotton",
        0.35,
        1.18,
        0.60,
        0.15,
        1.13,
        0.45,
        1.35,
        0.20,
        1.35,
        0.65,
        (30, 50, 60, 55),
        notes="stages Table 11 'Egypt; Pakistan; Calif.' (Mar-May planting)",
    ),
    "rice": CropParams(
        "rice",
        1.10,
        1.20,
        0.75,
        1.00,
        1.15,
        0.58,
        1.0,
        0.20,
        0.75,
        0.20,
        (30, 30, 60, 30),
        flooded=True,
        notes="Kc_ini 1.10 for arid/semi-arid, light wind (Table 14); p is 0.20 of saturation, so a ponded balance is used",
    ),
    "maize": CropParams(
        "maize",
        0.30,
        1.20,
        0.60,
        0.15,
        1.15,
        0.50,
        2.0,
        0.20,
        1.35,
        0.55,
        (20, 35, 40, 30),
        notes="grain maize; stages Table 11 'India (dry, cool)' (125 d), close to Punjab autumn maize",
    ),
    "generic": CropParams(
        "generic",
        0.50,
        1.00,
        0.60,
        0.15,
        0.95,
        0.50,
        1.0,
        0.20,
        1.00,
        0.50,
        (30, 40, 50, 30),
        notes="unclassified or perennial land: generic field-crop parameters (flagged in outputs)",
    ),
    # Applied to a whole rice farm by the farm replays (docs/crops/DECISIONS.md C10), never by the crop map, so the
    # reanalysis is unchanged.
    "rice_paddy": CropParams(
        "rice_paddy",
        1.10,
        1.20,
        0.75,
        0.15,
        1.15,
        0.58,
        1.0,
        0.20,
        0.75,
        0.20,
        (30, 30, 60, 30),
        flooded=True,
        notes=(
            "transplanted rice on a farm's paddy balance: Table 17 Kcb mid and end, Table 22 Zr and p (of saturation);"
            " Kcb_ini is the bare value of the satellite Kcb, since the standing water's evaporation is in Ke"
        ),
    ),
}


def climate_adjusted_kc(kc_table: float, u2: float | np.ndarray, rh_min: float | np.ndarray, h_m: float) -> np.ndarray:
    """Eq. 62 (also used for Kc_end > 0.45, Eq. 65): adjust tabulated Kc for climates other than u2 = 2 m/s, RHmin = 45%.

    Kc = Kc_table + [0.04 (u2 - 2) - 0.004 (RHmin - 45)] (h/3)^0.3, valid for 1 <= u2 <= 6 m/s, 20 <= RHmin <= 80%.
    """
    u = np.clip(np.asarray(u2, float), 1.0, 6.0)
    rh = np.clip(np.asarray(rh_min, float), 20.0, 80.0)
    return kc_table + (0.04 * (u - 2.0) - 0.004 * (rh - 45.0)) * (h_m / 3.0) ** 0.3


def kc_curve(crop: CropParams, planting: pd.Timestamp, days: pd.DatetimeIndex, basal: bool = False) -> np.ndarray:
    """Piecewise-linear FAO-56 crop coefficient curve (Fig. 25 construction) on a daily index."""
    li, ld, lm, ll = crop.stages_days
    ini, mid, end = (crop.kcb_ini, crop.kcb_mid, crop.kcb_end) if basal else (crop.kc_ini, crop.kc_mid, crop.kc_end)
    x = ((days - planting) / pd.Timedelta(days=1)).to_numpy(dtype=float)
    knots_x = [0, li, li + ld, li + ld + lm, li + ld + lm + ll]
    knots_y = [ini, ini, mid, mid, end]
    out = np.interp(x, knots_x, knots_y)
    out[(x < 0) | (x > knots_x[-1])] = np.nan
    return out


# =============================================================================== satellite Kcb (Allen & Pereira 2009)
def fraction_cover_from_ndvi(ndvi: np.ndarray) -> np.ndarray:
    """Effective fraction cover fc_eff = 1.26 NDVI - 0.18, clipped to [0.01, 1].

    Trout et al. (2008); Johnson & Trout (2012): r^2 = 0.96, RMSE 0.06 over 49 fields and 18 crops,
    as used in the FAO-56 A&P revision (Pereira et al. 2020, Agric. Water Manage. 241:106197, Eq. 10).
    """
    return np.clip(1.26 * np.asarray(ndvi, float) - 0.18, 0.01, 1.0)


def canopy_height(fc_eff: np.ndarray, h_max_m: float | np.ndarray) -> np.ndarray:
    """Crop height rising linearly with cover and reaching h_max at fc_eff = 0.7 (SIMS rule; Pereira et al. 2021)."""
    return np.asarray(h_max_m, float) * np.clip(np.asarray(fc_eff, float) / 0.7, 0.0, 1.0)


def density_coefficient_kcb(
    fc: np.ndarray,
    h_m: np.ndarray | float,
    crop: CropParams,
    u2: np.ndarray | float = 2.0,
    rh_min: np.ndarray | float = 45.0,
    ml: float = 2.0,
    kh: float = 0.1,
    fr: float = 1.0,
) -> np.ndarray:
    """Basal crop coefficient from fraction cover and height (A&P density coefficient approach).

    Allen & Pereira (2009), as restated in Pereira et al. (2020) Eqs. 4, 6, 9:
      Kd = min(1, ML fc_eff, fc_eff^(1/(1+h)))
      Kcb_full = Fr {min(1.0 + kh h, 1.20) + [0.04 (u2 - 2) - 0.004 (RHmin - 45)] (h/3)^0.3}
      Kcb = Kc_min + Kd (Kcb_full - Kc_min),  with Kc_min = 0.15 for annual crops.
    ML = 2.0 for wheat, maize and cotton (Pereira et al. 2021, Agric. Water Manage. 252:106663,
    doi:10.1016/j.agwat.2020.106663, Table 1). kh = 0.1 for tall field crops.
    """
    fc = np.clip(np.asarray(fc, float), 0.01, 1.0)
    h = np.maximum(np.asarray(h_m, float), 0.0)
    kd = np.minimum.reduce([np.ones_like(fc), ml * fc, np.power(fc, 1.0 / (1.0 + h))])
    clim = (0.04 * (np.clip(u2, 1, 6) - 2.0) - 0.004 * (np.clip(rh_min, 20, 80) - 45.0)) * (h / 3.0) ** 0.3
    full = fr * (np.minimum(1.0 + kh * h, 1.20) + clim)
    return crop.kc_min + kd * (np.maximum(full, crop.kc_min) - crop.kc_min)


# Published Kcb-VI regressions (compiled in Calera et al. 2017, Sensors 17:1104, Table 1): an independent cross-check.
KCB_NDVI_REGRESSIONS: dict[str, tuple[float, float, str]] = {
    "maize": (1.36, -0.06, "Bausch & Neale 1987"),
    "cotton": (1.49, -0.12, "Hunsaker et al. 2005"),
    "wheat": (1.64, -0.12, "Duchemin et al. 2006"),
}


def kcb_from_ndvi_regression(ndvi: np.ndarray, crop_name: str) -> np.ndarray:
    a, b, _ = KCB_NDVI_REGRESSIONS[crop_name]
    return np.clip(a * np.asarray(ndvi, float) + b, 0.0, 1.4)


# =============================================================================== soil water balance (Ch. 7-8)
@dataclass(frozen=True)
class SoilHydraulics:
    """Soil water characteristics (FAO-56 Table 19 midpoints for the texture class)."""

    texture: str
    theta_fc: float
    theta_wp: float
    rew_mm: float
    tew_mm: float
    ze_m: float = 0.10

    @property
    def taw_per_m(self) -> float:
        return 1000.0 * (self.theta_fc - self.theta_wp)


@dataclass
class WaterBalance:
    days: pd.DatetimeIndex
    dr: np.ndarray  # root-zone depletion at end of day [mm]
    ks: np.ndarray  # water-stress coefficient
    etc_adj: np.ndarray  # actual crop ET [mm/day]
    etc_pot: np.ndarray  # unstressed crop ET [mm/day]
    evaporation: np.ndarray
    transpiration: np.ndarray
    deep_percolation: np.ndarray
    irrigation: np.ndarray
    taw: np.ndarray
    raw: np.ndarray
    kcb: np.ndarray
    ke: np.ndarray
    scenario: str
    meta: dict = field(default_factory=dict)

    def mass_balance_residual(self, precip_eff: np.ndarray) -> np.ndarray:
        """Closure error per element [mm]; exactly 0 up to float error.

        P_eff + I - ETc - DP + (Dr_end - Dr_start) + rezone = 0, where ``rezone`` books depletion
        removed when a new crop's shallower root zone replaces the previous one.
        """
        return (
            precip_eff[:, None].sum(0)
            + self.irrigation.sum(0)
            - self.etc_adj.sum(0)
            - self.deep_percolation.sum(0)
            + (self.dr[-1] - self.dr_initial)
            + self.rezone.sum(0)
        )

    dr_initial: np.ndarray = field(default_factory=lambda: np.zeros(1))
    rezone: np.ndarray = field(default_factory=lambda: np.zeros((1, 1)))


# Total porosity (saturated water content) by USDA texture class: Rawls, Brakensiek & Saxton (1982), Estimation of
# soil water properties, Trans. ASAE 25(5):1316-1320, Table 2 (means of 5,350 horizons). Silt has no row there and
# takes silt loam's value. Used only by the paddy balance below.
RAWLS_POROSITY: dict[str, float] = {
    "sand": 0.437,
    "loamy sand": 0.437,
    "sandy loam": 0.453,
    "loam": 0.463,
    "silt loam": 0.501,
    "silt": 0.501,
    "sandy clay loam": 0.398,
    "clay loam": 0.464,
    "silty clay loam": 0.471,
    "sandy clay": 0.430,
    "silty clay": 0.479,
    "clay": 0.475,
}

# Paddy keys of ``param_arrays`` ((D, N) arrays), set only on rice farms (docs/crops/DECISIONS.md C10):
# paddy (1 = a puddled, bunded paddy), pond_mm (standing water the bunds hold before they spill), sp_mm (seepage and
# percolation under standing water, mm/day), gs_per_m (water between field capacity and saturation, mm per m of
# root zone), pan_m (depth of the plough pan under the puddled layer, m) and line_mm (a planner's stress line, mm below
# a full pond; NaN = FAO-56's line, used for the truth).
PADDY_KEYS = ("paddy", "pond_mm", "sp_mm", "gs_per_m", "pan_m", "line_mm")


def gravitational_water_per_m(soil: SoilHydraulics) -> float:
    """Water held between field capacity and saturation (mm per m of soil): Rawls porosity less FAO-56 theta_FC."""
    return 1000.0 * max(RAWLS_POROSITY.get(soil.texture, 0.463) - soil.theta_fc, 0.0)


def effective_precipitation(precip: np.ndarray, et0: np.ndarray) -> np.ndarray:
    """Rain below 0.2 ET0 is normally entirely evaporated and can be ignored (FAO-56 Ch. 8).

    Bunded basin fields in the Indus plains generate negligible runoff, so RO = 0 above that threshold.
    """
    p = np.nan_to_num(np.asarray(precip, float))
    return np.where(p >= 0.2 * np.asarray(et0, float), p, 0.0)


def root_depth(kcb: np.ndarray, crop: CropParams) -> np.ndarray:
    """Root depth growing with canopy development (FAO-56 Ch. 8 approach, scaled by Kcb progress)."""
    prog = np.clip((kcb - crop.kcb_ini) / max(crop.kcb_mid - crop.kcb_ini, 1e-6), 0.0, 1.0)
    return crop.zr_min_m + prog * (crop.zr_max_m - crop.zr_min_m)


def crop_parameter_arrays(codes: np.ndarray, crops_by_code: dict[int, CropParams]) -> dict[str, np.ndarray]:
    """Per-element crop parameters from a crop-code array (e.g. (D, N) day x patch codes)."""
    keys = ("zr_min_m", "zr_max_m", "kcb_ini", "kcb_mid", "p_table", "kc_min", "h_max_m", "kcb_end")
    out = {k: np.zeros(codes.shape, dtype=float) for k in keys}
    for code, crop in crops_by_code.items():
        sel = codes == code
        for k in keys:
            out[k][sel] = getattr(crop, k)
    return out


def dual_kc_water_balance(
    days: pd.DatetimeIndex,
    et0: np.ndarray,
    precip: np.ndarray,
    kcb: np.ndarray,
    fc: np.ndarray,
    h_m: np.ndarray,
    crop: CropParams | None,
    soil: SoilHydraulics,
    u2: np.ndarray,
    rh_min: np.ndarray,
    irrigation_events: np.ndarray | None = None,
    scenario: str = "rain-only",
    event_depth_mm: float = 75.0,
    fw_irrigation: float = 1.0,
    dr_initial: np.ndarray | float = 0.0,
    param_arrays: dict[str, np.ndarray] | None = None,
    ponded: np.ndarray | None = None,
    season_id: np.ndarray | None = None,
    irrigation_mm: np.ndarray | None = None,
    de_initial: np.ndarray | float | None = None,
    zr_initial: np.ndarray | float | None = None,
    taw_scale: np.ndarray | float = 1.0,
) -> WaterBalance:
    """Daily FAO-56 dual crop coefficient root-zone balance for N elements (arrays shaped (D, N)).

    Crop parameters come either from one ``crop`` or from ``param_arrays`` (per day and element, e.g.
    from :func:`crop_parameter_arrays`), so crop rotations (Rabi wheat then Kharif rice) run in one
    continuous balance with depletion carried across season boundaries. ``et0`` and ``precip`` may be
    (D,) for one site or (D, N) per element, for example one weather sample per element.

    Scenarios:
    * ``rain-only``: no irrigation, giving the demand trajectory and stress if unirrigated.
    * ``detected``: ``irrigation_events`` (bool (D, N)) apply ``event_depth_mm`` (basin irrigation,
      fw = 1); water beyond the root-zone deficit becomes deep percolation (waste).
    * ``managed``: FAO-56 reference schedule, refilling to field capacity when depletion reaches RAW.
    * ``planned``: ``irrigation_mm`` ((D, N) or broadcastable) is the net depth that infiltrates each day,
      as a scheduler plans it (FAO-56 Eq. 85 I). Water beyond the deficit becomes deep percolation.

    Starting mid-season (v2 rollouts): ``dr_initial``, ``de_initial`` (surface-layer depletion, default
    REW) and ``zr_initial`` (root depth in m) give the state at the start of the first day. When
    ``zr_initial`` is set, day 0 continues the season already in progress instead of starting a new
    one. ``taw_scale`` multiplies the soil's TAW per element, for drawing TAW from its prior.

    ``ponded`` (bool (D, N)) marks puddled rice under standing water. For rice, FAO-56 defines p
    relative to saturation, so in the irrigated scenarios ponded elements are kept saturated:
    Dr = 0, and irrigation supplies the day's ETc plus the refill. In ``rain-only`` the ponding is
    not maintained.

    Per day: Kc_max (Eq. 72), Kr (Eq. 74), Ke (Eq. 71), surface balance De (Eq. 77), p adjusted for
    ETc (Table 22 footnote), RAW (Eq. 83), Ks (Eq. 84), ETc_adj = (Ks Kcb + Ke) ET0 (Eq. 80), and
    root-zone balance Dr (Eq. 85) with deep percolation (Eq. 88).

    Root depth grows with canopy development and never shrinks within a crop season (FAO-56 holds
    Zr at its maximum from mid-season). ``season_id`` (int (D, N)) marks crop seasons; a change resets
    Zr for the new crop and books any depletion beyond the new TAW as ``rezone``. Actual ET is capped
    by available water (Dr <= TAW), so the balance closes exactly.

    **Paddy** (``param_arrays`` with the :data:`PADDY_KEYS`; docs/crops/DECISIONS.md C10). For a puddled rice field
    the state is measured from a full pond: Dr = 0 holds ``pond_mm`` of standing water, Dr = pond_mm is a saturated
    soil with no water on top, and below that the soil drains, first its water above field capacity (Gs = gs_per_m
    x Zr), then its TAW. So TAW = pond + Gs + TAW_soil. FAO-56 sets p for rice relative to saturation (Table 22,
    p = 0.20), so the stress line is pond + p (Gs + TAW_soil) and Ks falls linearly from there to 0 at TAW. Standing
    water keeps the surface wet (De = 0). Seepage and percolation run at ``sp_mm`` a day under standing water. Seepage
    through the bunds needs standing water, and percolation through the plough pan needs free water above it, so once
    the pond is gone both fall linearly to zero as the puddled layer above the pan (``pan_m``) drains to field
    capacity. Rain beyond the pond the bunds hold spills over them. Both losses are booked as deep percolation, so the
    balance still closes. Elements without the paddy flag are computed exactly as before.
    """
    if crop is None and param_arrays is None:
        raise ValueError("provide crop or param_arrays")
    D, N = kcb.shape
    et0 = np.asarray(et0, float)
    pe = effective_precipitation(precip, et0)

    def par(name: str, i: int) -> np.ndarray:
        if param_arrays is not None:
            return np.broadcast_to(param_arrays[name][i], (N,))
        return np.full(N, getattr(crop, name))

    out = {k: np.zeros((D, N)) for k in ("dr", "ks", "etc", "etp", "e", "t", "dp", "irr", "taw", "raw", "ke", "rezone")}
    dr = np.broadcast_to(np.asarray(dr_initial, float), (N,)).copy()
    de = np.full(N, soil.rew_mm) if de_initial is None else np.broadcast_to(np.asarray(de_initial, float), (N,)).copy()
    dr0 = dr.copy()
    zr_state = np.zeros(N)
    season_prev = np.full(N, -(10**9))
    if zr_initial is not None:  # continue the season in progress on day 0
        zr_state = np.broadcast_to(np.asarray(zr_initial, float), (N,)).copy()
        season_prev = np.broadcast_to(season_id[0] if season_id is not None else np.zeros(N), (N,)).copy()
    scale = np.broadcast_to(np.asarray(taw_scale, float), (N,))
    paddy_on = param_arrays is not None and "paddy" in param_arrays
    for i in range(D):
        kc_min, kcb_ini, kcb_mid = par("kc_min", i), par("kcb_ini", i), par("kcb_mid", i)
        zr_min, zr_max, p_tab = par("zr_min_m", i), par("zr_max_m", i), par("p_table", i)
        kb = np.where(np.isfinite(kcb[i]), kcb[i], kc_min)
        h = np.nan_to_num(h_m[i], nan=0.0)
        prog = np.clip((kb - kcb_ini) / np.maximum(kcb_mid - kcb_ini, 1e-6), 0.0, 1.0)
        zr_target = zr_min + prog * (zr_max - zr_min)
        sid = season_id[i] if season_id is not None else np.zeros(N)
        new_season = sid != season_prev
        zr_state = np.where(new_season, zr_target, np.maximum(zr_state, zr_target))
        season_prev = np.asarray(sid).copy()
        taw = soil.taw_per_m * zr_state * scale
        if paddy_on:  # measured from a full pond: standing water, then water above field capacity, then the TAW
            pad = par("paddy", i) > 0.5
            pond_cap = np.where(pad, par("pond_mm", i), 0.0)
            gs = np.where(pad, par("gs_per_m", i) * zr_state * scale, 0.0)
            taw = np.where(pad, pond_cap + gs + taw, taw)
            de = np.where(pad & (dr < pond_cap), 0.0, de)  # standing water keeps the surface wet
        rezone = np.maximum(dr - taw, 0.0)  # depletion beyond a freshly reset (shallower) root zone
        dr = dr - rezone
        clim = (0.04 * (np.clip(u2[i], 1, 6) - 2.0) - 0.004 * (np.clip(rh_min[i], 20, 80) - 45.0)) * (h / 3.0) ** 0.3
        kc_max = np.maximum(1.2 + clim, kb + 0.05)
        few = np.clip(np.minimum(1.0 - np.nan_to_num(fc[i]), fw_irrigation), 0.01, 1.0)
        kr = np.where(
            de <= soil.rew_mm, 1.0, np.clip((soil.tew_mm - de) / max(soil.tew_mm - soil.rew_mm, 1e-6), 0.0, 1.0)
        )
        ke = np.minimum(kr * (kc_max - kb), few * kc_max)
        etp = (kb + ke) * et0[i]
        p_adj = np.clip(p_tab + 0.04 * (5.0 - etp), 0.1, 0.8)
        raw = p_adj * taw
        taw_out = taw
        if paddy_on:  # p of saturation (FAO-56 Table 22), or a planner's more cautious line where one is set
            raw_fao = pond_cap + p_adj * (taw - pond_cap)
            line = par("line_mm", i)
            own = pad & np.isfinite(line) & (line < raw_fao)
            raw = np.where(pad, np.where(own, line, raw_fao), raw)
            # under a planner's own line, Ks falls from that line to 0 at FAO-56's, and TAW reports that point so the
            # optimiser's loss weight matches; the water balance itself keeps the full store
            ks_zero = np.where(own, raw_fao, taw)
            taw_out = np.where(own, raw_fao, taw)
        if scenario == "managed":
            irr = np.where(dr >= raw, dr, 0.0)
        elif scenario == "detected" and irrigation_events is not None:
            irr = np.where(irrigation_events[i], event_depth_mm, 0.0)
        elif scenario == "planned" and irrigation_mm is not None:
            irr = np.broadcast_to(np.asarray(irrigation_mm[i], float), (N,)).copy()
        else:
            irr = np.zeros(N)
        ks = np.where(dr > raw, np.clip((taw - dr) / np.maximum((1.0 - p_adj) * taw, 1e-6), 0.0, 1.0), 1.0)
        if paddy_on:
            ks_pad = np.where(dr > raw, np.clip((ks_zero - dr) / np.maximum(ks_zero - raw, 1e-6), 0.0, 1.0), 1.0)
            ks = np.where(pad, ks_pad, ks)
        e = ke * et0[i]
        t = ks * kb * et0[i]
        etc = e + t
        de = np.clip(de - pe[i] - irr / fw_irrigation + e / few, 0.0, soil.tew_mm)
        if ponded is not None and scenario != "rain-only":
            pond = ponded[i] & ~pad if paddy_on else ponded[i]  # the paddy balance keeps its own standing water
            refill = np.where(pond, np.maximum(dr + etc - pe[i] - irr, 0.0), 0.0)
            irr = irr + refill
        dr_new = dr - (pe[i] + irr) + etc
        excess = np.maximum(dr_new - taw, 0.0)  # ET cannot draw water the root zone does not hold
        t_cut = np.minimum(t, excess)
        t = t - t_cut
        e = np.maximum(e - (excess - t_cut), 0.0)
        etc = e + t
        dr_new = dr - (pe[i] + irr) + etc
        if paddy_on:  # seepage and percolation: full rate under standing water, then with the free water above the pan
            band = par("gs_per_m", i) * par("pan_m", i) * scale  # free water in the puddled layer above the plough pan
            room = np.maximum(pond_cap + band - dr_new, 0.0)
            frac = np.where(dr_new < pond_cap, 1.0, np.clip(room / np.maximum(band, 1e-6), 0.0, 1.0))
            sp = np.where(pad, np.minimum(par("sp_mm", i) * frac, room), 0.0)
            dr_new = dr_new + sp
        dp = np.maximum(-dr_new, 0.0)  # paddy: water above a full pond spills over the bunds
        if paddy_on:
            dp = dp + sp
        dr = np.clip(dr_new, 0.0, taw)
        if paddy_on:
            de = np.where(pad & (dr < pond_cap), 0.0, de)
        for k, v in (
            ("dr", dr),
            ("ks", ks),
            ("etc", etc),
            ("etp", etp),
            ("e", e),
            ("t", t),
            ("dp", dp),
            ("irr", irr),
            ("taw", taw_out),
            ("raw", raw),
            ("ke", ke),
            ("rezone", rezone),
        ):
            out[k][i] = v
    name = crop.name if crop is not None else "per-element crop parameters"
    return WaterBalance(
        days,
        out["dr"],
        out["ks"],
        out["etc"],
        out["etp"],
        out["e"],
        out["t"],
        out["dp"],
        out["irr"],
        out["taw"],
        out["raw"],
        np.nan_to_num(kcb, nan=0.15),
        out["ke"],
        scenario,
        {
            "crop": name,
            "soil": soil.texture,
            "event_depth_mm": event_depth_mm,
            "de_final": de.copy(),  # end-of-run surface-layer depletion and root depth, to chain rollouts
            "zr_final": zr_state.copy(),
        },
        dr0,
        out["rezone"],
    )
