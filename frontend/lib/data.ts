import type { Snapshot } from "./types";

// Live mode: NEXT_PUBLIC_EVENFIELD_API=http://localhost:8000 and NEXT_PUBLIC_EVENFIELD_FIELD=<field id>.
// Demo mode (default): the bundled snapshot exported from a real Phase 4 analysis of the pilot farm.
const API = process.env.NEXT_PUBLIC_EVENFIELD_API?.replace(/\/$/, "");
const FIELD = process.env.NEXT_PUBLIC_EVENFIELD_FIELD;

export const isLive = Boolean(API && FIELD);

export function assetUrl(path: string): string {
  if (/^https?:\/\//.test(path)) return path;
  if (path.startsWith("/v1/") && API) return `${API}${path}`;
  return path.startsWith("/") ? path : `/${path}`;
}

export async function loadSnapshot(signal?: AbortSignal): Promise<Snapshot> {
  const url = isLive ? `${API}/v1/fields/${FIELD}/snapshot` : "/demo/snapshot.json";
  const res = await fetch(url, { signal, cache: "no-store" });
  if (!res.ok) throw new Error(`snapshot ${res.status}: ${await res.text()}`);
  const snap = (await res.json()) as Snapshot;
  if (snap.schema !== "evenfield.snapshot/1") throw new Error(`unsupported snapshot schema ${snap.schema}`);
  return snap;
}
