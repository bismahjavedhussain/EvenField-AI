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
