import type { AssumptionRow, SeasonPatches, SeasonSeries, SnapshotV2 } from "./types";

// Live mode: NEXT_PUBLIC_EVENFIELD_API=http://localhost:8000 and NEXT_PUBLIC_EVENFIELD_FIELD=<field id>.
// Demo mode (default): the bundled v2 snapshot exported from the registry and the pipeline outputs.
const API = process.env.NEXT_PUBLIC_EVENFIELD_API?.replace(/\/$/, "");
const FIELD = process.env.NEXT_PUBLIC_EVENFIELD_FIELD;

export const isLive = Boolean(API && FIELD);

export function assetUrl(path: string): string {
  if (/^https?:\/\//.test(path)) return path;
  if (path.startsWith("/v1/") && API) return `${API}${path}`;
  return path.startsWith("/") ? path : `/${path}`;
}

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, { signal, cache: "no-store" });
  if (!res.ok) throw new Error(`${url} ${res.status}: ${await res.text()}`);
  return (await res.json()) as T;
}

export async function loadSnapshot(signal?: AbortSignal): Promise<SnapshotV2> {
  const url = isLive ? `${API}/v1/fields/${FIELD}/snapshot?schema=2` : "/demo/snapshot.json";
  const snap = await getJson<SnapshotV2>(url, signal);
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
