import type { AssumptionRow, SeasonPatches, SeasonSeries, SnapshotV2 } from "./types";

// Live mode: NEXT_PUBLIC_EVENFIELD_API=http://localhost:8000 (the FastAPI service). The farm list, every farm's
// dashboard and the "run the model" jobs then come from the API. Demo mode (default): the static export in
// public/ (farms/index.json, farms/<id>/<date>.json, and the pilot farm's demo/snapshot.json).
const API = process.env.NEXT_PUBLIC_EVENFIELD_API?.replace(/\/$/, "");

export const isLive = Boolean(API);

export function assetUrl(path: string): string {
  if (/^https?:\/\//.test(path)) return path;
  if (path.startsWith("/v1/") && API) return `${API}${path}`;
  return path.startsWith("/") ? path : `/${path}`;
}

async function getJson<T>(url: string, signal?: AbortSignal, init?: RequestInit): Promise<T> {
  const res = await fetch(url, { signal, cache: "no-store", ...init });
  if (!res.ok) {
    let detail = await res.text();
    try {
      // the API sends a sentence, or for a rejected request a list of {loc, msg}
      const body = JSON.parse(detail) as { detail?: string | { msg?: string }[] };
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d) => d.msg ?? JSON.stringify(d)).join("; ");
    } catch {
      /* plain text */
    }
    throw new Error(detail || `${url} ${res.status}`);
  }
  return (res.status === 204 ? undefined : await res.json()) as T; // 204: done, nothing to return
}

/** One farm of the catalogue, with what has been run for it. */
export interface FarmEntry {
  id: string;
  name: string;
  name_ur?: string;
  district: string;
  district_ur?: string;
  province: string;
  acres: number;
  kind: "pilot" | "demo" | "user";
  crop?: string; // "wheat", "cotton", "maize" or "rice" (configs/crops.yaml); the farm panel filters by it
  note?: string;
  survey?: { season: string; crop: string } | null; // a farm on a field the crop survey visited
  center: [number, number];
  status: string; // "ready" | "season only" | "not run" | "needs data"
  dates: string[]; // issue dates with a week plan
  default_date: string | null;
  season: [string, string] | null; // the dates a week can be planned for
  snapshot: string; // the document's path, with {date}
  running?: boolean;
}

const PILOT: FarmEntry = {
  id: "jaranwala-pilot",
  name: "Jaranwala pilot farm",
  district: "Faisalabad",
  province: "Punjab",
  acres: 44.4,
  kind: "pilot",
  center: [73.4706, 31.2241],
  status: "ready",
  dates: ["2026-03-10"],
  default_date: "2026-03-10",
  season: null,
  snapshot: "demo/snapshot.json",
};

export async function loadCatalogue(signal?: AbortSignal): Promise<FarmEntry[]> {
  try {
    const data = await getJson<{ farms: FarmEntry[] }>(isLive ? `${API}/v1/farms` : "/farms/index.json", signal);
    return data.farms.length ? data.farms : [PILOT];
  } catch (e) {
    if (signal?.aborted) throw e;
    return [PILOT]; // a build without the farm catalogue: the pilot farm alone
  }
}

export async function loadSnapshot(farm: FarmEntry, date: string, signal?: AbortSignal): Promise<SnapshotV2> {
  const path = farm.snapshot.replace("{date}", date);
  const snap = await getJson<SnapshotV2>(assetUrl(path), signal);
  if (snap.schema !== "evenfield.snapshot/2") throw new Error(`unsupported snapshot schema ${snap.schema}`);
  return snap;
}

export const loadSeries = (snap: SnapshotV2, signal?: AbortSignal) =>
  getJson<SeasonSeries>(assetUrl(snap.season.series_file), signal);
export const loadSeasonPatches = (snap: SnapshotV2, signal?: AbortSignal) =>
  getJson<SeasonPatches>(assetUrl(snap.season.patches_file), signal);
export const loadAssumptions = (snap: SnapshotV2, signal?: AbortSignal) =>
  getJson<AssumptionRow[]>(assetUrl(snap.assumptions_file), signal);
export const loadGeo = (path: string, signal?: AbortSignal) => getJson<GeoJSON.FeatureCollection>(assetUrl(path), signal);

// ---------------------------------------------------------------- live mode: running the model, adding farms
export interface FarmJob {
  job_id: string;
  farm_id: string;
  dates: string[];
  status: "queued" | "running" | "done" | "failed";
  stage: string;
  log: string[];
  error: string | null;
}

const post = <T,>(url: string, body: unknown) =>
  getJson<T>(url, undefined, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

export const runFarm = (farmId: string, dates: string[]) => post<FarmJob>(`${API}/v1/farms/${farmId}/runs`, { dates, season: true });
export const getJob = (jobId: string) => getJson<FarmJob>(`${API}/v1/farm-jobs/${jobId}`);

export interface Site {
  site_id: string;
  district: string;
  province: string;
  lon: number;
  lat: number;
  utm_epsg: number;
  chip_m: number;
  truecolor: string;
}
export const loadSites = () => getJson<{ sites: Site[] }>(`${API}/v1/sites`).then((d) => d.sites);
export const addFarm = (body: { name: string; boundary: GeoJSON.Polygon; energy: string; crop: string; district?: string; province?: string }) =>
  post<FarmEntry>(`${API}/v1/farms`, body);
/** Removes a farm added in live mode, with its local data and results (the pilot and the demonstration farms stay). */
export const removeFarm = (farmId: string) => getJson<void>(`${API}/v1/farms/${encodeURIComponent(farmId)}`, undefined, { method: "DELETE" });
