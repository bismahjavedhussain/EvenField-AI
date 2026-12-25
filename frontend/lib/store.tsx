"use client";

// The interface's shared state: the farm and the issue date, the tab, language, energy source and canal turn, the
// selected week day, season day and compare day, playback, the compare divider, the focused and hovered unit, and the
// open sheet. The parts that define a view are mirrored in the URL
// (?farm=hafizabad-demo&date=2026-03-10&tab=week&day=3&energy=grid&canal=1&lang=ur&sday=60&cday=90).
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { Lang, Variant } from "./types";

export const TABS = ["overview", "week", "season", "compare", "accuracy"] as const;
export type Tab = (typeof TABS)[number];
export type Sheet = null | "message" | "results" | "farms" | "add-farm" | "about" | "report" | { kind: "table"; title: string; columns: string[]; rows: (string | number)[][] };
export type Playing = null | "week" | "season";

export interface UiState {
  farmId: string | null; // null until the farm list is in
  setFarmId: (f: string) => void;
  date: string | null; // the issue date of the week plan; null: the farm's default
  setDate: (d: string | null) => void;
  tab: Tab;
  setTab: (t: Tab) => void;
  lang: Lang;
  setLang: (l: Lang) => void;
  energy: Variant;
  setEnergy: (e: Variant) => void;
  canal: boolean;
  setCanal: (c: boolean) => void;
  variant: string; // the plan key: "diesel", "grid_with_canal", ...
  day: number; // week day 0 (today) to 7
  setDay: (d: number | ((d: number) => number)) => void;
  seasonDay: number;
  setSeasonDay: (d: number | ((d: number) => number)) => void;
  compareDay: number;
  setCompareDay: (d: number) => void;
  playing: Playing;
  setPlaying: (p: Playing) => void;
  split: number; // compare divider, 0..1 of the stage's width
  setSplit: (s: number) => void;
  focusUnit: string | null;
  setFocusUnit: (u: string | null) => void;
  hoverUnit: string | null;
  setHoverUnit: (u: string | null) => void;
  sheet: Sheet;
  setSheet: (s: Sheet) => void;
  reduced: boolean;
}

const Ctx = createContext<UiState | null>(null);
const int = (v: string | null, lo: number, hi: number) => {
  const n = Number(v);
  return v != null && Number.isInteger(n) && n >= lo && n <= hi ? n : null;
};

export function UiProvider({ children }: { children: ReactNode }) {
  const [farmId, setFarmIdState] = useState<string | null>(null);
  const [date, setDate] = useState<string | null>(null);
  const [tab, setTabState] = useState<Tab>("overview");
  const [lang, setLang] = useState<Lang>("en");
  const [energy, setEnergy] = useState<Variant>("diesel");
  const [canal, setCanal] = useState(false);
  const [day, setDay] = useState(0);
  const [seasonDay, setSeasonDay] = useState(91);
  const [compareDay, setCompareDay] = useState(90);
  const [playing, setPlaying] = useState<Playing>(null);
  const [split, setSplit] = useState(0.5);
  const [focusUnit, setFocusUnit] = useState<string | null>(null);
  const [hoverUnit, setHoverUnit] = useState<string | null>(null);
  const [sheet, setSheet] = useState<Sheet>(null);
  const [reduced, setReduced] = useState(false);
  const loaded = useRef(false);

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const f = q.get("farm");
    if (f && /^[a-z0-9-]{1,80}$/.test(f)) setFarmIdState(f);
    const dt = q.get("date");
    if (dt && /^\d{4}-\d{2}-\d{2}$/.test(dt)) setDate(dt);
    const t = q.get("tab");
    if (t && (TABS as readonly string[]).includes(t)) setTabState(t as Tab);
    if (q.get("lang") === "ur") setLang("ur");
    const e = q.get("energy");
    if (e === "grid" || e === "solar") setEnergy(e);
    if (q.get("canal") === "1") setCanal(true);
    const d = int(q.get("day"), 0, 7);
    if (d != null) setDay(d);
    const sd = int(q.get("sday"), 0, 400);
    if (sd != null) setSeasonDay(sd);
    const cd = int(q.get("cday"), 0, 400);
    if (cd != null) setCompareDay(cd);
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduced(mq.matches);
    const on = () => setReduced(mq.matches);
    mq.addEventListener("change", on);
    loaded.current = true;
    return () => mq.removeEventListener("change", on);
  }, []);

  useEffect(() => {
    if (!loaded.current) return;
    const q = new URLSearchParams();
    if (farmId) q.set("farm", farmId);
    if (date) q.set("date", date);
    if (tab !== "overview") q.set("tab", tab);
    if (lang !== "en") q.set("lang", lang);
    if (energy !== "diesel") q.set("energy", energy);
    if (canal) q.set("canal", "1");
    if (day !== 0) q.set("day", String(day));
    if (tab === "season") q.set("sday", String(seasonDay));
    if (tab === "compare") q.set("cday", String(compareDay));
    const s = q.toString();
    window.history.replaceState(null, "", `${window.location.pathname}${s ? `?${s}` : ""}${window.location.hash}`);
  }, [farmId, date, tab, lang, energy, canal, day, seasonDay, compareDay]);

  const setFarmId = useCallback((f: string) => {
    setFarmIdState(f);
    setDate(null);
    setDay(0);
    setPlaying(null);
    setFocusUnit(null);
    setSheet(null);
  }, []);

  const setTab = useCallback((t: Tab) => {
    setTabState(t);
    setPlaying(null);
    setFocusUnit(null);
    setSheet(null);
  }, []);

  const value = useMemo<UiState>(
    () => ({
      farmId,
      setFarmId,
      date,
      setDate,
      tab,
      setTab,
      lang,
      setLang,
      energy,
      setEnergy,
      canal,
      setCanal,
      variant: canal ? `${energy}_with_canal` : energy,
      day,
      setDay,
      seasonDay,
      setSeasonDay,
      compareDay,
      setCompareDay,
      playing,
      setPlaying,
      split,
      setSplit,
      focusUnit,
      setFocusUnit,
      hoverUnit,
      setHoverUnit,
      sheet,
      setSheet,
      reduced,
    }),
    [farmId, setFarmId, date, tab, setTab, lang, energy, canal, day, seasonDay, compareDay, playing, split, focusUnit, hoverUnit, sheet, reduced],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useUi(): UiState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useUi outside UiProvider");
  return v;
}
