"use client";

// The loaded data, shared by every tab: the farm list with the chosen farm and date (CatalogueContext), and that
// farm's snapshot for the date with its companion files (DataContext). Components read results from here and never
// type a number themselves.
import { createContext, useContext, type ReactNode } from "react";
import type { FarmEntry } from "./data";
import type { AssumptionRow, SeasonPatches, SeasonSeries, SnapshotV2 } from "./types";

export interface Catalogue {
  farms: FarmEntry[];
  farm: FarmEntry;
  date: string | null; // the issue date shown; null when the farm has no week plan yet
  refreshFarms: () => Promise<void>; // after a run, so the list and the dates show what is new
}

export interface Data {
  snap: SnapshotV2;
  series: SeasonSeries | null;
  spatches: SeasonPatches | null;
  units: GeoJSON.FeatureCollection | null;
  killas: GeoJSON.FeatureCollection | null;
  assumptions: AssumptionRow[] | null;
  seriesFailed: boolean;
}

const CatalogueCtx = createContext<Catalogue | null>(null);
const Ctx = createContext<Data | null>(null);

export function CatalogueProvider({ value, children }: { value: Catalogue; children: ReactNode }) {
  return <CatalogueCtx.Provider value={value}>{children}</CatalogueCtx.Provider>;
}

export function useCatalogue(): Catalogue {
  const v = useContext(CatalogueCtx);
  if (!v) throw new Error("useCatalogue outside CatalogueProvider");
  return v;
}

export function DataProvider({ value, children }: { value: Data; children: ReactNode }) {
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useData(): Data {
  const v = useContext(Ctx);
  if (!v) throw new Error("useData outside DataProvider");
  return v;
}

/** The data when a farm's snapshot is loaded, or null (the top bar also shows before any run). */
export function useOptionalData(): Data | null {
  return useContext(Ctx);
}

/** An assumption's value from assumptions.json, or null while it loads. */
export function assumption(rows: AssumptionRow[] | null, name: string): number | null {
  const r = rows?.find((x) => x.name === name);
  return typeof r?.value === "number" ? r.value : null;
}
