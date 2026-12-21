"use client";

// The loaded data, shared by every tab: the snapshot and its companion files. Components read results from here and
// never type a number themselves.
import { createContext, useContext, type ReactNode } from "react";
import type { AssumptionRow, SeasonPatches, SeasonSeries, SnapshotV2 } from "./types";

export interface Data {
  snap: SnapshotV2;
  series: SeasonSeries | null;
  spatches: SeasonPatches | null;
  units: GeoJSON.FeatureCollection | null;
  killas: GeoJSON.FeatureCollection | null;
  assumptions: AssumptionRow[] | null;
  seriesFailed: boolean;
}

const Ctx = createContext<Data | null>(null);

export function DataProvider({ value, children }: { value: Data; children: ReactNode }) {
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useData(): Data {
  const v = useContext(Ctx);
  if (!v) throw new Error("useData outside DataProvider");
  return v;
}

/** An assumption's value from assumptions.json, or null while it loads. */
export function assumption(rows: AssumptionRow[] | null, name: string): number | null {
  const r = rows?.find((x) => x.name === name);
  return typeof r?.value === "number" ? r.value : null;
}
