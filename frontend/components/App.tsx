"use client";

// The EvenField command centre: pick a farm and an issue date, and the dashboard shows that farm's results. A top bar
// with five tabs, each answering one question, and one 3D farm that moves between them as a shared element. Every
// number comes from the farm's snapshot, its companion files and the registry's derived figures; the interface does
// no result arithmetic (docs/ui/DESIGN_PLAN.md, docs/ui/DECISIONS.md, docs/farms/DECISIONS.md).
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { RotateCcw } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import FarmStage, { FarmSlotProvider } from "./farm/FarmStage";
import RunView from "./RunView";
import Sheets from "./Sheets";
import TopBar from "./TopBar";
import Accuracy from "./tabs/Accuracy";
import Compare from "./tabs/Compare";
import Overview from "./tabs/Overview";
import Season from "./tabs/Season";
import Week from "./tabs/Week";
import { loadAssumptions, loadCatalogue, loadGeo, loadSeasonPatches, loadSeries, loadSnapshot, type FarmEntry } from "@/lib/data";
import { CatalogueProvider, DataProvider, type Data } from "@/lib/data-context";
import { t } from "@/lib/i18n";
import { T } from "@/lib/motion";
import { UiProvider, useUi, type Tab } from "@/lib/store";
import type { AssumptionRow, SeasonPatches, SeasonSeries, SnapshotV2 } from "@/lib/types";

const TAB_VIEW: Record<Tab, () => React.ReactElement> = { overview: Overview, week: Week, season: Season, compare: Compare, accuracy: Accuracy };

export default function App() {
  return (
    <UiProvider>
      <Root />
    </UiProvider>
  );
}

function Root() {
  const ui = useUi();
  const { lang, tab, playing, setPlaying, setDay, setSeasonDay, setCompareDay, farmId, setFarmId } = ui;
  const [farms, setFarms] = useState<FarmEntry[] | null>(null);
  const [snap, setSnap] = useState<SnapshotV2 | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [series, setSeries] = useState<SeasonSeries | null>(null);
  const [spatches, setSpatches] = useState<SeasonPatches | null>(null);
  const [units, setUnits] = useState<GeoJSON.FeatureCollection | null>(null);
  const [killas, setKillas] = useState<GeoJSON.FeatureCollection | null>(null);
  const [assumptions, setAssumptions] = useState<AssumptionRow[] | null>(null);
  const [seriesFailed, setSeriesFailed] = useState(false);
  const main = useRef<HTMLElement | null>(null);

  // the farm list, then the chosen farm (the URL's, or the pilot) and its date (the URL's, or the farm's default)
  useEffect(() => {
    const c = new AbortController();
    loadCatalogue(c.signal)
      .then(setFarms)
      .catch((e: unknown) => {
        if (!c.signal.aborted) setError(e instanceof Error ? e.message : String(e));
      });
    return () => c.abort();
  }, []);
  const refreshFarms = useCallback(async () => setFarms(await loadCatalogue()), []);
  const farm = farms ? (farms.find((f) => f.id === farmId) ?? farms.find((f) => f.kind === "pilot") ?? farms[0]) : null;
  useEffect(() => {
    if (farm && farmId !== farm.id) setFarmId(farm.id);
  }, [farm, farmId, setFarmId]);
  const date = farm ? (ui.date && farm.dates.includes(ui.date) ? ui.date : (farm.default_date ?? farm.dates.at(-1) ?? null)) : null;

  // the catalogue farm the loaded snapshot belongs to (the pilot's snapshot carries its v1 field id)
  const [snapFarm, setSnapFarm] = useState<string | null>(null);
  const snapFarmRef = useRef<string | null>(null);
  snapFarmRef.current = snapFarm;
  useEffect(() => {
    if (!farm || !date) return;
    const c = new AbortController();
    setError(null);
    // a new farm starts clean; a new date on the same farm keeps its companion files until the new ones arrive
    if (snapFarmRef.current !== farm.id) {
      setSnapFarm(null);
      setSnap(null);
      setSeries(null);
      setSpatches(null);
      setUnits(null);
      setKillas(null);
      setAssumptions(null);
      setSeriesFailed(false);
    }
    loadSnapshot(farm, date, c.signal)
      .then((s) => {
        setError(null);
        setSnap(s);
        setSnapFarm(farm.id);
        const soft = <V,>(p: Promise<V>, set: (v: V) => void, failed?: () => void) =>
          p.then(set).catch(() => {
            if (!c.signal.aborted) failed?.();
          });
        soft(loadSeries(s, c.signal), setSeries, () => setSeriesFailed(true));
        soft(loadSeasonPatches(s, c.signal), setSpatches);
        soft(loadGeo(s.units_file, c.signal), setUnits);
        soft(loadGeo(s.killas_file, c.signal), setKillas);
        soft(loadAssumptions(s, c.signal), setAssumptions);
      })
      .catch((e: unknown) => {
        if (!c.signal.aborted) setError(e instanceof Error ? e.message : String(e));
      });
    return () => c.abort();
  }, [farm, date]);

  // switching farms opens the new farm on its own well (the energy control can still try the others); the first load
  // keeps what the URL asked for
  const { setEnergy, setCanal, energy } = ui;
  const farmOfSnap = snap?.farm.id;
  const energyOfSnap = snap?.farm.energy;
  const prevFarm = useRef<string | null>(null);
  useEffect(() => {
    if (!farmOfSnap) return;
    if (prevFarm.current !== null && prevFarm.current !== farmOfSnap) {
      setEnergy(energyOfSnap ?? "diesel");
      setCanal(false);
    } else if (prevFarm.current === null && energyOfSnap && energyOfSnap !== "diesel" && energy === "diesel") {
      setEnergy(energyOfSnap);
    }
    prevFarm.current = farmOfSnap;
  }, [farmOfSnap, energyOfSnap, setEnergy, setCanal, energy]);

  // the season and compare cursors start at the issue date, and the week at its first day
  useEffect(() => {
    if (!series || !snap) return;
    const i = series.policies.B5.date.indexOf(snap.farm.t0);
    if (i >= 0) {
      setSeasonDay(i);
      setCompareDay(i);
    }
    setDay(0);
  }, [series, snap, setSeasonDay, setCompareDay, setDay]);

  // Urdu mirrors the layout; time axes stay left to right inside the charts
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ur" ? "rtl" : "ltr";
  }, [lang]);

  // playback: a week day every 1.2 s, a season day every 0.26 s; it stops at the end
  const nSeason = series?.policies.B5.date.length ?? 0;
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(
      () => {
        if (playing === "week")
          setDay((d) => {
            if (d >= 7) {
              setPlaying(null);
              return d;
            }
            return d + 1;
          });
        else
          setSeasonDay((d) => {
            if (d >= nSeason - 1) {
              setPlaying(null);
              return d;
            }
            return d + 1;
          });
      },
      playing === "week" ? 1200 : 260,
    );
    return () => window.clearInterval(id);
  }, [playing, nSeason, setDay, setSeasonDay, setPlaying]);

  // the arrow keys change the day (later to the right, in both languages, like the time axes)
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      const el = e.target as HTMLElement | null;
      if (el?.closest("[role=tablist],[role=radiogroup],[role=slider],[role=dialog],input,select,textarea")) return;
      const step = e.key === "ArrowRight" ? 1 : -1;
      const clamp = (v: number, hi: number) => Math.max(0, Math.min(hi, v));
      if (tab === "week") setDay((d) => clamp(d + step, 7));
      else if (tab === "season") setSeasonDay((d) => clamp(d + step, nSeason - 1));
      else if (tab === "compare") setCompareDay(clamp(ui.compareDay + step, nSeason - 1));
      else return;
      setPlaying(null);
      e.preventDefault();
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [tab, nSeason, setDay, setSeasonDay, setCompareDay, setPlaying, ui.compareDay]);

  // a tab that scrolls: a new tab starts at its top
  useEffect(() => {
    main.current?.scrollTo({ top: 0 });
  }, [tab]);

  const onArrived = useCallback(() => {
    document.documentElement.dataset.ready = "1";
  }, []);

  if (error && !farms) return <ErrorView message={error} lang={lang} />;
  if (!farms || !farm) return <Loading lang={lang} />;
  const catalogue = { farms, farm, date, refreshFarms };
  if (!date || (error && !snap)) {
    // a farm with no week plan yet: run the model on it (live mode); a farm whose document failed to load: the error.
    // Either way the top bar stays, to pick another farm.
    return (
      <CatalogueProvider value={catalogue}>
        <MotionConfig reducedMotion="user">
          <div className="flex h-dvh flex-col overflow-hidden bg-page text-ink">
            <TopBar />
            {date ? <ErrorView message={error ?? ""} lang={lang} inline /> : <RunView key={farm.id} />}
          </div>
          <Sheets />
        </MotionConfig>
      </CatalogueProvider>
    );
  }
  if (!snap || snapFarm !== farm.id) return <Loading lang={lang} />;
  const data: Data = { snap, series, spatches, units, killas, assumptions, seriesFailed };
  const View = TAB_VIEW[tab];
  return (
    <CatalogueProvider value={catalogue}>
    <DataProvider value={data}>
      <MotionConfig reducedMotion="user">
        <div className="flex h-dvh flex-col overflow-hidden bg-page text-ink">
          <TopBar />
          {/* each tab fills the window under the top bar (desktop: rows at least --tab-h tall in all; under 1024 px: one
              column), and scrolls under the top bar when its content needs more room than the window has: a laptop's
              browser, a phone. The farm stage, positioned inside main, scrolls with it; a fade at an edge the tab runs
              on past is the cue that there is more (DESIGN.md, Layout) */}
          <div className="relative min-h-0 flex-1">
            <main ref={main} className="tab-scroller absolute inset-0 overflow-x-hidden overflow-y-auto overscroll-contain">
              <FarmSlotProvider root={main}>
                {(rect) => (
                  <>
                    <AnimatePresence initial={false}>
                      <motion.section
                        key={tab}
                        id={`panel-${tab}`}
                        role="tabpanel"
                        aria-label={t(`tab_${tab}`, lang)}
                        className="absolute inset-x-0 top-0 px-14 pt-4 pb-8 max-lg:px-8 max-lg:pt-4 max-lg:pb-12 max-md:px-4"
                        initial={{ opacity: 0, y: 8 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -8 }}
                        transition={T.tab}
                      >
                        <div className="mx-auto w-full max-w-[1720px]">
                          <View />
                        </div>
                      </motion.section>
                    </AnimatePresence>
                    <FarmStage key={farm.id} rect={rect} snap={snap} series={series} spatches={spatches} units={units} killas={killas} onArrived={onArrived} />
                  </>
                )}
              </FarmSlotProvider>
            </main>
            <ScrollEdges target={main} />
          </div>
        </div>
        <Sheets />
      </MotionConfig>
    </DataProvider>
    </CatalogueProvider>
  );
}

/** The fades at the edges of a tab that scrolls: the bottom one while the tab runs on below the window, the top one
 *  once it has scrolled, so a cut through the content reads as a page that continues (styles: .scroll-edge). */
function ScrollEdges({ target }: { target: React.RefObject<HTMLElement | null> }) {
  const [edges, setEdges] = useState({ above: false, below: false });
  useEffect(() => {
    const el = target.current;
    if (!el) return;
    const update = () => {
      const above = el.scrollTop > 1;
      const below = el.scrollHeight - el.clientHeight - el.scrollTop > 1;
      setEdges((e) => (e.above === above && e.below === below ? e : { above, below }));
    };
    // the tab panels are positioned inside main: their height changes (a tab's charts arriving, a new tab) change what
    // main scrolls without resizing it
    const ro = new ResizeObserver(update);
    const watch = () => {
      ro.disconnect();
      ro.observe(el);
      for (const child of el.children) ro.observe(child);
      update();
    };
    const mo = new MutationObserver(watch);
    mo.observe(el, { childList: true });
    watch();
    el.addEventListener("scroll", update, { passive: true });
    return () => {
      el.removeEventListener("scroll", update);
      mo.disconnect();
      ro.disconnect();
    };
  }, [target]);
  return (
    <>
      <div aria-hidden className="scroll-edge scroll-edge-top" data-on={edges.above || undefined} />
      <div aria-hidden className="scroll-edge scroll-edge-bottom" data-on={edges.below || undefined} />
    </>
  );
}

function Loading({ lang }: { lang: "en" | "ur" }) {
  return (
    <div className="flex h-dvh flex-col bg-page" aria-busy="true">
      <p className="sr-only" role="status">
        {t("loading", lang)}
      </p>
      <div className="flex h-16 items-center gap-6 px-14 max-lg:px-8 max-md:px-4">
        <span className="h-5 w-28 rounded-chip bg-fill" />
        <span className="mx-auto h-8 w-[30rem] rounded-control bg-fill max-lg:hidden" />
        <span className="h-6 w-24 rounded-chip bg-fill max-lg:ms-auto" />
      </div>
      <div className="grid flex-1 grid-cols-12 gap-6 px-14 pt-4 pb-8 max-lg:flex max-lg:flex-col max-lg:px-8 max-md:px-4">
        <div className="col-span-5 flex flex-col gap-4 pt-6">
          {[100, 92, 84, 60].map((w) => (
            <span key={w} className="h-9 rounded-chip bg-fill" style={{ width: `${w}%` }} />
          ))}
        </div>
        <span className="col-span-7 rounded-panel bg-fill" />
      </div>
    </div>
  );
}

function ErrorView({ message, lang, inline = false }: { message: string; lang: "en" | "ur"; inline?: boolean }) {
  const ur = lang === "ur";
  return (
    <div className={`flex flex-col bg-page px-14 max-lg:px-8 max-md:px-4 ${inline ? "min-h-0 flex-1 pt-16" : "h-dvh pt-24"}`} role="alert">
      <h1 className={`text-display text-ink ${ur ? "urdu" : ""}`}>{t("error_title", lang)}</h1>
      <p className="mt-3 max-w-prose text-body text-muted">{message}</p>
      <button type="button" onClick={() => window.location.reload()} className="mt-6 flex h-9 w-fit items-center gap-2 rounded-pill bg-ink px-4 text-label font-semibold text-page">
        <RotateCcw size={14} strokeWidth={2.25} />
        <span className={ur ? "urdu leading-none" : ""}>{t("retry", lang)}</span>
      </button>
    </div>
  );
}
