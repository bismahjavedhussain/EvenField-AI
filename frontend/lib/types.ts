// Snapshot schema "evenfield.snapshot/1": produced by GET /v1/fields/{id}/snapshot (src/evenfield/api/snapshot.py)
// and by scripts/verify_phase4.py into public/demo/snapshot.json.

export type Scenario = "no_irrigation" | "prescription";
export type Energy = "diesel" | "grid" | "solar";
export type Lang = "en" | "ur";

export interface ScenarioSeries {
  dr: number[]; // median root-zone depletion per lead day (mm)
  ratio: number[]; // depletion / RAW per lead day
  p: number[]; // P(depletion > RAW) per lead day
}

export interface Patch {
  id: string;
  poly: [number, number][]; // WGS84 ring, closed
  zone: string | null;
  taw: number;
  raw: number;
  dr0: number;
  scen: Partial<Record<Scenario, ScenarioSeries>>;
}

export interface ZonePrescription {
  zone_id: string;
  label: string;
  area_acres: number;
  irrigate: boolean;
  irrigate_by_lead: number | null;
  irrigate_by_date: string | null;
  stress_probability: number[];
  deficit_mm: number;
  net_mm: number;
  gross_mm: number;
  litres_per_acre: number;
  volume_m3: number;
  pump_hours: number;
  pump_days: number;
  fuel_l: number;
  energy_kwh: number;
  energy_cost_pkr: number;
  co2_kg: number;
  baseline_volume_m3: number;
  baseline_cost_pkr: number;
  saved_m3: number;
  saved_pkr: number;
  saved_co2_kg: number;
  source: string;
  notes: string[];
}

export interface FieldPlan {
  field_name: string;
  issue_date: string;
  energy: Energy;
  risk: string;
  zones: ZonePrescription[];
  totals: Record<string, number>;
  prices: Record<string, number>;
  assumptions: Record<string, unknown>;
  capacity?: {
    feasible: boolean;
    pump_hours: number;
    hours_available: number;
    days_of_pumping?: number;
    start_with: string | null;
  };
}

export interface ZoneScenarioBand {
  median_mm: number[];
  p05_mm: number[];
  p95_mm: number[];
}

export interface Snapshot {
  schema: string;
  field: {
    id: string;
    name: string;
    district: string;
    crop: string;
    area_acres: number;
    center: [number, number];
    boundary: GeoJSON.Feature;
    t0: string;
    lead_dates: string[];
  };
  patches: Patch[];
  zones: GeoJSON.FeatureCollection;
  plans: Record<Energy, FieldPlan>;
  scenarios: {
    lead_dates: string[];
    zones: Record<string, { raw_mm: number; taw_mm: number } & Partial<Record<Scenario, ZoneScenarioBand>>>;
  };
  weather: { et0_mm?: number[]; rain_mm?: number[]; source?: string };
  sar: {
    date?: string;
    ssm?: number;
    tau2?: number;
    vv_db?: number;
    ssm_forecast_median?: number[];
    ssm_forecast_p05?: number[];
    ssm_forecast_p95?: number[];
  };
  imagery: { url: string; bounds: [number, number, number, number]; date: string; attribution: string } | null;
  advisory: Partial<Record<Lang, string>>;
  cards?: Partial<Record<Lang, string>>;
  model: {
    name: string;
    test_districts: string[];
    parameters?: number;
    ssm_skill_vs_persistence?: number;
    ssm_rmse?: number;
    coverage90?: { ssm?: number; ndmi?: number; dr?: number };
    cross_conformal_coverage90?: { ssm?: number; ndmi?: number; dr?: number };
    water_balance_residual_mm?: number;
    wcm?: { A: number; B: number; A_prior: number; B_prior: number };
  };
  basemap: { tiles: string; attribution: string };
  attribution: string;
}

// ================================================================== evenfield.snapshot/2 (v2)
// Produced by src/evenfield/api/snapshot_v2.py: scripts/export_snapshot_v2.py (demo) and
// GET /v1/fields/{id}/snapshot?schema=2 (live). Every displayed result carries its registry key.

export interface KeyedValue<T = number> {
  value: T;
  registry_key: string | null;
  unit: string;
  interval: number[] | null;
}

export type Bilingual = { en: string; ur: string };

export interface UnitV2 {
  id: string;
  killas: string[];
  killa_labels: string[];
  acres: number;
  head_rank: number;
  zone_shares: Record<string, number>;
  color_index: number;
}

export interface PatchV2 {
  id: string;
  poly: [number, number][];
  unit_id: string;
  killa: string;
  taw: number;
  raw: number[];
  dr0: number;
  dr0_over_raw: number; // today's depletion over the lead-1 stress line
  dr_mm: Record<string, number[]>; // "B0", "diesel:B2", "diesel:B5", "grid:B5", ...
  dr_over_raw: Record<string, number[]>;
  p_stress: Record<string, number[]>;
}

export interface ProbabilityV2 {
  name: string;
  plan: string;
  unit_id: string | null;
  lead_day: number | null;
  value: number | number[];
  registry_key: string;
}

export interface ActionV2 {
  unit_id: string;
  killas: string[];
  killa_labels: string[];
  source: "tube_well" | "canal";
  start: string;
  end: string;
  hours: number;
  hours_per_killa: number;
  gross_mm: number;
  volume_m3: number;
  day: number;
}

export interface PlanV2 {
  variant: string;
  policy: string;
  energy: "diesel" | "grid" | "solar";
  canal: boolean;
  field_name: string;
  issued: string;
  status: string;
  chosen: string | null;
  solver_seconds: number | null;
  actions: ActionV2[];
  totals: Record<string, KeyedValue>;
  served_before_stress: Record<string, number>;
  unit_gross_mm: Record<string, number[]>;
  water_by_day_m3: number[]; // plan days 0-7 (issue day first)
  next_canal_turn: string | null;
  usual: Record<string, number>;
  stress_by_unit: Record<string, number>;
  stress_day_label: Bilingual;
}

export interface KpiV2 {
  name: string;
  value: KeyedValue;
  secondary: KeyedValue | null;
  cumulative_series: string;
  info: Bilingual;
  label: Bilingual;
  benefit_rank: number;
}

export interface ScenarioV2 {
  id: string;
  label_key: string;
  label: Bilingual;
  metrics: Record<string, KeyedValue>;
  registry_prefix: string;
}

export interface SensitivityV2 {
  assumption: string;
  label: Bilingual;
  metric: string;
  base: KeyedValue;
  low: KeyedValue;
  high: KeyedValue;
  low_value: number;
  high_value: number;
  unit: string;
}

export interface WaterBand {
  p05: number[][];
  p50: number[][];
  p95: number[][];
  raw: number[][];
  taw: number[][];
  gross_mm: number[][];
}

export interface SnapshotV2 {
  schema: "evenfield.snapshot/2";
  generated: string;
  git_sha: string;
  farm: {
    id: string;
    name: string;
    district: string;
    crop: string;
    acres: number;
    issued: string;
    season: string;
    t0: string;
    center: [number, number];
    boundary: GeoJSON.Feature;
    lead_dates: string[];
    plan_days: string[];
    // a farm of the catalogue (src/evenfield/farms); the pilot farm keeps the defaults
    kind?: "pilot" | "demo" | "user";
    province?: string | null;
    name_ur?: string | null;
    district_ur?: string | null;
    energy?: "diesel" | "grid" | "solar";
    water?: "well" | "rain-fed"; // rain-fed: a barani farm with no well or canal (its plans show what a well would change)
    outside?: boolean; // outside the ten districts the model was trained and tested in
    note?: string | null;
    // a farm on a field the crop survey visited (src/evenfield/farms/surveyed.py): what the survey recorded there, and when
    survey?: {
      source: string;
      record_id: string;
      season: string; // "Kharif 2023", "Rabi 2022-23"
      month: string; // "2023-08"
      crop: string; // as the survey wrote it: "Cotton", "Rice", "Wheat", "Maize (Corn)"
      stage?: string | null;
      point: [number, number];
      distance_m: number;
    } | null;
    phenology?: {
      sowing_date: string;
      emergence_date: string;
      peak_date: string;
      maturity_date: string;
      reliable: boolean;
      crop_share?: number; // the share of the farm's patches the crop map gives the farm's crop
      crop_like?: boolean | null; // the farm's NDVI has the crop's shape this season (null: a test window had no clear scene)
      wheat_share?: number; // wheat farms, as before
      wheat_like?: boolean | null;
    } | null;
  };
  imagery: { url: string; bounds: [number, number, number, number]; date: string; attribution: string } | null;
  basemap: { tiles: string; attribution: string };
  attribution: string;
  units: UnitV2[];
  units_file: string;
  killas_file: string;
  patches: PatchV2[];
  probabilities: ProbabilityV2[];
  probability_names: Record<string, { en: string; ur: string; en_short: string; ur_short: string; unit: string }>;
  plans: Record<string, PlanV2>;
  plans_usual: Record<string, PlanV2>;
  week_value: {
    policy: string;
    baseline: string;
    variant: string;
    metrics: Record<string, { B5: KeyedValue; B2: KeyedValue }>;
    wheat_protected_maunds_per_acre: KeyedValue;
    wheat_protected_pkr_per_acre: KeyedValue;
    stress_days_avoided: KeyedValue;
    water_saved_m3: KeyedValue;
    cost_by_well: Record<string, { B5: KeyedValue; B2: KeyedValue }>;
    realised: Record<string, { B5: KeyedValue; B2: KeyedValue; oracle: KeyedValue }>;
  };
  policy_table: Record<string, Record<string, KeyedValue>>;
  light_vs_full: {
    better: KeyedValue<string>;
    urgency_order: string[];
    lighter_first: Record<string, KeyedValue>;
    full_refill: Record<string, KeyedValue>;
  };
  decision_value: Record<string, KeyedValue>;
  weather: {
    et0_mm: number[];
    rain_mm: number[];
    p_rain_1mm: number[];
    rain_p05: number[];
    rain_p95: number[];
    actual_et0_mm: number[];
    actual_rain_mm: number[];
    source: string;
    p_rain_keys: string[];
  };
  water_balance: Record<string, WaterBand>;
  season: {
    season: string;
    energy: string;
    policies: string[];
    series_file: string;
    patches_file: string;
    n_days: KeyedValue;
    kpis: KpiV2[];
    totals: Record<string, Record<string, KeyedValue>>;
    value: Record<string, KeyedValue>; // B5 against B2 over the season: water_m3, rupees_per_acre, ...
    vs_policies: Record<string, Record<string, KeyedValue>>; // B5 against F, B1, B3, B4 and the oracle
    b5_chosen: Record<string, KeyedValue>;
  };
  scenarios: ScenarioV2[];
  sensitivity: SensitivityV2[];
  derived: Derived;
  model: {
    name: string;
    parameters: KeyedValue;
    coverage: Record<string, KeyedValue>;
    coverage_by_district: Record<string, Record<string, KeyedValue>>;
    reliability: Record<string, { nominal: KeyedValue<number[]>; empirical: KeyedValue<number[]> }>;
    /** by-lead skill, keyed by its reference: persistence (tomorrow equals today) and, for depletion, the FAO-56 rollout */
    by_lead: Record<string, { skill_vs_persistence: KeyedValue<number[]>; skill_vs_fao56?: KeyedValue<number[]>; coverage90: KeyedValue<number[]> }>;
    ssm_skill: KeyedValue;
    dr_skill_vs_fao56: KeyedValue;
    holdout_time: Record<string, KeyedValue>;
    ablation: Record<string, Record<string, KeyedValue>>;
    wcm: { A: KeyedValue; B: KeyedValue };
    test_districts: string[];
    coupling: Record<string, Record<string, KeyedValue>>;
    rho: { unit: KeyedValue; farm: KeyedValue };
  };
  sar: Snapshot["sar"];
  advisory: Bilingual;
  ssml: Bilingual;
  cards: Bilingual;
  assumptions_file: string;
}

/** Figures derived from existing results for the interface (registry keys derived.*, scripts/export_snapshot_v2.py).
 * Margins are positive when EvenField does better. */
export interface Derived {
  yield_secured: Record<string, KeyedValue>;
  vs: Record<"B2" | "F" | "B3", Record<string, KeyedValue>>;
  value_per_acre?: { range: { min: KeyedValue; max: KeyedValue; runs: KeyedValue } }; // only where assumption runs exist (the pilot)
  season: {
    monthly: {
      months: KeyedValue<string[]>;
      water_m3: Record<"B2" | "B5", KeyedValue<number[]>>;
      saving_m3: KeyedValue<number[]>;
    };
  };
  week: { units: KeyedValue; units_on_time: Record<string, Record<"B5" | "B2", KeyedValue>> };
}

export interface SeasonSeries {
  season: string;
  units: string[];
  acres: number;
  energy: string;
  policies: Record<"B2" | "B5", SeasonPolicySeries>;
  kpi_cumulative: Record<string, number[]>;
  cost_by_well: Record<string, { source: string; B2: number[]; B5: number[] }>; // cumulative Rs by well type
}

export interface SeasonPolicySeries {
  date: string[];
  dr_mean: number[];
  raw_mean: number[];
  taw_mean: number[];
  share_stressed: number[];
  rain_mm: number[];
  et0_mm: number[];
  water_m3: number[];
  pump_hours: number[];
  loss_maunds_per_acre: number[];
  unit_gross_mm: number[][];
  irrigation_mm: number[]; // farm-average gross depth applied that day
  deep_percolation_mm: number[];
  units_stressed: boolean[][];
  band_lo: (number | null)[];
  band_hi: (number | null)[];
  cum_water_m3: number[];
  cum_diesel_l: number[];
  cum_pkr: number[];
  cum_co2_kg: number[];
  cum_stress_days: number[];
  cum_loss_maunds_per_acre: number[];
  all_units_served: boolean[];
}

export interface SeasonPatches {
  dates: string[];
  patch_ids: string[];
  dr_over_raw: Record<"B2" | "B5", number[][]>;
}

export interface AssumptionRow {
  name: string;
  value: unknown;
  range: [number, number] | null;
  rationale: string;
  source: string;
  sensitivity: { base: number; low: number; high: number; metric: string } | null;
}

export type Variant = "diesel" | "grid" | "solar";
export type PlanView = "B0" | "B2" | "B5";
