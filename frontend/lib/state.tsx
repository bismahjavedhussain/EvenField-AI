"use client";

// Shared view state of the command centre: language, energy and canal variant, the plan shown, the compare and
// season views, the selected day, playback, and cross-highlighting (hovered unit or day).
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Lang, PlanView, Variant } from "./types";

export interface UiState {
  lang: Lang;
  setLang: (l: Lang) => void;
  energy: Variant;
  setEnergy: (e: Variant) => void;
  canal: boolean;
  setCanal: (c: boolean) => void;
  plan: PlanView;
  setPlan: (p: PlanView) => void;
  compare: boolean;
  setCompare: (c: boolean) => void;
  season: boolean;
  setSeason: (s: boolean) => void;
  day: number;
  setDay: (d: number | ((d: number) => number)) => void;
  playing: boolean;
  setPlaying: (p: boolean) => void;
  hoverUnit: string | null;
  setHoverUnit: (u: string | null) => void;
  hoverDay: number | null;
  setHoverDay: (d: number | null) => void;
  variant: string; // e.g. "diesel" or "grid_with_canal": the key of the selected plan
  reducedMotion: boolean;
}

const Ctx = createContext<UiState | null>(null);

export function UiProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>("en");
  const [energy, setEnergy] = useState<Variant>("diesel");
  const [canal, setCanal] = useState(false);
  const [plan, setPlan] = useState<PlanView>("B5");
  const [compare, setCompare] = useState(false);
  const [season, setSeason] = useState(false);
  const [day, setDay] = useState(3);
  const [playing, setPlaying] = useState(false);
  const [hoverUnit, setHoverUnit] = useState<string | null>(null);
  const [hoverDay, setHoverDay] = useState<number | null>(null);
  const [reducedMotion, setReducedMotion] = useState(false);

  // reproducible views: ?lang=ur&energy=grid&canal=1&compare=1&season=1&day=40&plan=B2
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const l = q.get("lang");
    if (l === "ur" || l === "en") setLang(l);
    const e = q.get("energy");
    if (e === "diesel" || e === "grid" || e === "solar") setEnergy(e);
    if (q.get("canal") === "1") setCanal(true);
    if (q.get("compare") === "1") setCompare(true);
    if (q.get("season") === "1") setSeason(true);
    const p = q.get("plan");
    if (p === "B0" || p === "B2" || p === "B5") setPlan(p);
    const d = Number(q.get("day") ?? q.get("lead"));
    if (Number.isInteger(d) && d >= 0) setDay(d);
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const on = () => setReducedMotion(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  // keep the URL in step with the view, so a view can be shared
  useEffect(() => {
    const q = new URLSearchParams();
    if (lang !== "en") q.set("lang", lang);
    if (energy !== "diesel") q.set("energy", energy);
    if (canal) q.set("canal", "1");
    if (compare) q.set("compare", "1");
    if (season) q.set("season", "1");
    if (plan !== "B5") q.set("plan", plan);
    q.set("day", String(day));
    const url = `${window.location.pathname}?${q.toString()}${window.location.hash}`;
    window.history.replaceState(null, "", url);
  }, [lang, energy, canal, compare, season, plan, day]);

  const value = useMemo<UiState>(
    () => ({
      lang, setLang, energy, setEnergy, canal, setCanal, plan, setPlan, compare, setCompare, season, setSeason,
      day, setDay, playing, setPlaying, hoverUnit, setHoverUnit, hoverDay, setHoverDay,
      variant: canal ? `${energy}_with_canal` : energy, reducedMotion,
    }),
    [lang, energy, canal, plan, compare, season, day, playing, hoverUnit, hoverDay, reducedMotion],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useUi(): UiState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useUi outside UiProvider");
  return v;
}
