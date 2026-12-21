"use client";

// EvenField v2 command centre. Top: the season replay's results against usual practice. Left: the 3D farm (killas,
// irrigation units, depletion columns, an irrigation glow) with the timeline docked underneath, for this week or the
// whole season. Right: the hour-by-hour plan and the cards. Below: the season analytics, loaded when scrolled into
// view. Every number is read from the v2 snapshot and its companion files; the interface does no result arithmetic.
// Visual rules (tokens, type, spacing, states) are in DESIGN.md at the repository root.
import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef, useState } from "react";
import KpiStrip from "./KpiStrip";
import TimeScrubber from "./TimeScrubber";
import PlanCard from "./hud/PlanCard";
import { AssumptionsCard, ConfidenceCard, MessageCard, SarCard, StressOutlookCard, WaterBalanceCard, WeekValueCard } from "./hud/Cards";
import type { MapFrame } from "./FieldMap";
import Icon from "./ui/Icon";
import Segmented from "./ui/Segmented";
import { Bar, DashboardSkeleton } from "./ui/Skeleton";
import { glow, rgb, stressColor, STRESS_CLASSES } from "@/lib/colors";
import { isLive, loadGeo, loadSeasonPatches, loadSeries, loadSnapshot } from "@/lib/data";
import { dateLabel, dayLabel, fmt, whenLabel } from "@/lib/format";
import { localName, t } from "@/lib/i18n";
import { UiProvider, useUi } from "@/lib/state";
import type { ActionV2, Lang, PlanView, SeasonPatches, SeasonSeries, SnapshotV2 } from "@/lib/types";
import type { CameraName } from "@/lib/view";

function MapLoading() {
  const { lang } = useUi();
  return (
    <div className="absolute inset-0 flex flex-col justify-end p-4" role="status">
      <Bar className="absolute inset-4 opacity-40" />
      <span className={`relative text-caption text-ink-3 ${lang === "ur" ? "urdu text-right" : ""}`}>{t("map_loading", lang)}</span>
    </div>
  );
}

const FieldMap = dynamic(() => import("./FieldMap"), { ssr: false, loading: () => <MapLoading /> });
const AnalyticsSection = dynamic(() => import("./analytics/AnalyticsSection"), {
  ssr: false,
  loading: () => <AnalyticsPlaceholder />,
});

function AnalyticsPlaceholder() {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2" aria-hidden>
      <div className="panel flex h-72 flex-col gap-2 p-4 lg:col-span-2">
        <Bar className="h-4 w-48" />
        <Bar className="mt-2 flex-1" />
      </div>
      {[0, 1].map((i) => (
        <div key={i} className="panel flex h-56 flex-col gap-2 p-4">
          <Bar className="h-4 w-40" />
          <Bar className="mt-2 flex-1" />
        </div>
      ))}
    </div>
  );
}

const DAY_MS = 86_400_000;

/** Does an action's [start, end) interval overlap the local calendar day `iso` (Asia/Karachi, UTC+5)? */
function overlapsDay(a: ActionV2, iso: string): boolean {
  const d0 = Date.parse(`${iso}T00:00:00+05:00`);
  return Date.parse(a.start) < d0 + DAY_MS && Date.parse(a.end) > d0;
}

function probLabel(plan: PlanView, variant: string): string {
  return plan === "B0" ? "B0" : variant === "diesel" ? plan : `${variant}.${plan}`;
}

function probValue(snap: SnapshotV2, name: string, label: string, unit: string | null, lead: number): number | null {
  const p = snap.probabilities.find((x) => x.name === name && x.plan === label && x.unit_id === unit && x.lead_day === lead);
  return typeof p?.value === "number" ? p.value : null;
}

function planLabel(plan: PlanView, lang: Lang): string {
  return plan === "B0" ? t("if_unirrigated", lang) : plan === "B2" ? t("following_usual", lang) : t("following_evenfield", lang);
}

function weekFrame(snap: SnapshotV2, variant: string, plan: PlanView, day: number, lang: Lang): MapFrame {
  const key = plan === "B0" ? "B0" : `${variant}:${plan}`;
  const p = plan === "B5" ? (snap.plans[variant] ?? snap.plans.diesel) : plan === "B2" ? (snap.plans_usual[variant] ?? snap.plans_usual.diesel) : null;
  const acts = p?.actions ?? [];
  const iso = snap.farm.plan_days[day] ?? snap.farm.t0;
  const irrigating = new Set(acts.filter((a) => overlapsDay(a, iso)).map((a) => a.unit_id));
  const label = probLabel(plan, variant);
  const lead = Math.max(day, 1);
  const nextIrrigation: Record<string, string | null> = {};
  const probs: Record<string, number | null> = {};
  for (const u of snap.units) {
    const a = acts.find((x) => x.unit_id === u.id && Date.parse(x.end) > Date.parse(`${iso}T00:00:00+05:00`));
    nextIrrigation[u.id] = a ? whenLabel(a.start, lang) : null;
    probs[u.id] = probValue(snap, "unit_average_stressed", label, u.id, lead);
  }
  const at = day - 1;
  return {
    key: plan,
    version: `${key}@${day}`,
    label: plan === "B2" ? t("usual_practice", lang) : plan === "B5" ? t("evenfield", lang) : t("if_unirrigated", lang),
    ratio: (q) => (day === 0 ? q.dr0_over_raw : (q.dr_over_raw[key]?.[at] ?? NaN)),
    depletion: (q) => (day === 0 ? q.dr0 : (q.dr_mm[key]?.[at] ?? null)),
    raw: (q) => q.raw[Math.max(at, 0)] ?? null,
    irrigating,
    nextIrrigation,
    probs,
  };
}

function seasonFrame(series: SeasonSeries, sp: SeasonPatches, plan: "B2" | "B5", day: number, lang: Lang, col: Record<string, number>): MapFrame {
  const s = series.policies[plan];
  const row = sp.dr_over_raw[plan][day] ?? [];
  const gross = s.unit_gross_mm[day] ?? [];
  const irrigating = new Set(series.units.filter((_, i) => (gross[i] ?? 0) > 0));
  const nextIrrigation: Record<string, string | null> = {};
  series.units.forEach((u, i) => {
    let j = day;
    while (j < s.date.length && !((s.unit_gross_mm[j]?.[i] ?? 0) > 0)) j++;
    nextIrrigation[u] = j < s.date.length ? dateLabel(s.date[j], lang) : t("tt_none_season", lang);
  });
  return {
    key: plan,
    version: `season:${plan}@${day}`,
    label: plan === "B2" ? t("usual_practice", lang) : t("evenfield", lang),
    ratio: (q) => row[col[q.id]] ?? NaN,
    depletion: () => null,
    raw: () => null,
    irrigating,
    nextIrrigation,
    probs: {},
  };
}

/** The compare view's panel: the selected day under usual practice and under EvenField, values as published. */
function CompareDiff({ snap, series, variant, day, lang }: { snap: SnapshotV2; series: SeasonSeries | null; variant: string; day: number; lang: Lang }) {
  const ur = lang === "ur";
  const rows: [string, string, string][] = [];
  if (series) {
    const a = series.policies.B2;
    const b = series.policies.B5;
    rows.push([t("share_above", lang), fmt.pct(a.share_stressed[day] ?? NaN), fmt.pct(b.share_stressed[day] ?? NaN)]);
    rows.push([`${t("water_applied", lang)} (m³)`, fmt.int(a.water_m3[day] ?? 0), fmt.int(b.water_m3[day] ?? 0)]);
    rows.push([
      `${t("wheat_at_risk", lang)}, ${ur ? "اس دن تک" : "to date"} (md/ac)`,
      fmt.two(a.cum_loss_maunds_per_acre[day] ?? NaN),
      fmt.two(b.cum_loss_maunds_per_acre[day] ?? NaN),
    ]);
  } else {
    const u = snap.plans_usual[variant] ?? snap.plans_usual.diesel;
    const e = snap.plans[variant] ?? snap.plans.diesel;
    const share = (p: PlanView) => (day === 0 ? null : probValue(snap, "share_of_field_stressed", probLabel(p, variant), null, day));
    const fp = (v: number | null) => (v == null ? "–" : fmt.prob(v));
    rows.push([t("stress_share", lang), fp(share("B2")), fp(share("B5"))]);
    rows.push([`${t("water_applied", lang)} (m³)`, fmt.int(u.water_by_day_m3[day] ?? 0), fmt.int(e.water_by_day_m3[day] ?? 0)]);
    const w = (pl: typeof u) => pl.totals.wheat_loss_maunds_per_acre?.value;
    rows.push([`${t("wheat_at_risk", lang)}, ${ur ? "یہ ہفتہ" : "this week"} (md/ac)`, w(u) != null ? fmt.two(w(u)!) : "–", w(e) != null ? fmt.two(w(e)!) : "–"]);
  }
  return (
    <div className="px-4 py-2 xl:px-2" aria-live="polite">
      <p className={`mb-1 text-caption font-medium text-ink ${ur ? "urdu leading-tight" : ""}`}>{t("day_diff", lang)}</p>
      <table className="w-full text-caption">
        <thead>
          <tr className="text-ink-3">
            <th />
            <th className={`px-2 pb-1 text-right font-medium ${ur ? "urdu leading-tight" : ""}`}>{t("usual_practice", lang)}</th>
            <th className={`ps-2 pb-1 text-right font-medium ${ur ? "urdu leading-tight" : ""}`}>{t("evenfield", lang)}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([k, a, b]) => (
            <tr key={k} className="border-t border-line">
              <td className={`py-1 pe-2 text-ink-2 ${ur ? "urdu leading-tight" : ""}`}>{k}</td>
              <td className="px-2 py-1 text-right text-ink-2">{a}</td>
              <td className="ps-2 py-1 text-right font-semibold text-ink">{b}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MapLegend({ lang }: { lang: Lang }) {
  const ur = lang === "ur";
  return (
    <div className="overlay pointer-events-auto p-2 md:px-4 md:py-2">
      <p className={`mb-1 max-w-60 text-caption text-ink-2 ${ur ? "urdu text-right leading-snug" : ""}`}>{t("legend_title", lang)}</p>
      <ul className="grid grid-cols-2 gap-x-4 gap-y-1" dir={ur ? "rtl" : "ltr"}>
        {STRESS_CLASSES.map((c) => (
          <li key={c.en} className="flex items-center gap-2 whitespace-nowrap text-caption">
            <span className="h-3 w-3 flex-none rounded-mark" style={{ background: rgb(stressColor(c.stop)) }} />
            <span className={ur ? "urdu leading-tight" : ""}>{ur ? c.ur : c.en}</span>
          </li>
        ))}
        <li className="flex items-center gap-2 whitespace-nowrap text-caption">
          <span className="h-3 w-3 flex-none rounded-mark" style={{ background: rgb(glow(stressColor(0.9), 0.9)) }} />
          <span className={ur ? "urdu leading-tight" : ""}>{t("legend_irrigating", lang)}</span>
        </li>
      </ul>
    </div>
  );
}

/** The map's sources and licences behind one info button; the page footer repeats them in full. */
function MapCredits({ snap, lang }: { snap: SnapshotV2; lang: Lang }) {
  const [open, setOpen] = useState(false);
  const ur = lang === "ur";
  return (
    <div className="pointer-events-auto relative">
      {open && (
        <p className={`overlay absolute bottom-8 w-[min(22rem,calc(100vw-2rem))] animate-fade-in p-2 text-caption text-ink-2 shadow-pop ${ur ? "left-0" : "right-0"}`}>
          {snap.basemap.attribution} · {snap.imagery?.attribution ?? ""} · {snap.attribution}
        </p>
      )}
      <button type="button" className="btn btn-icon" aria-expanded={open} aria-label={ur ? "نقشے کے ذرائع اور لائسنس" : "Map sources and licences"} onClick={() => setOpen((v) => !v)}>
        <Icon name="info" size={14} />
      </button>
    </div>
  );
}

function ErrorState({ error, lang }: { error: string; lang: Lang }) {
  const ur = lang === "ur";
  return (
    <main className="min-h-screen" lang={lang}>
      <header className="flex h-14 items-center border-b border-line px-4 md:px-6">
        <span className="font-display text-heading font-semibold tracking-display">
          EvenField<span className="text-ink-3"> AI</span>
        </span>
      </header>
      <div className="px-4 py-12 md:px-6">
        <div className="panel max-w-2xl p-6" role="alert">
          <div className={`flex items-center gap-2 text-critical ${ur ? "flex-row-reverse" : ""}`}>
            <Icon name="alert" size={20} />
            <h1 className={`text-heading text-ink ${ur ? "urdu leading-snug" : ""}`}>{t("error_title", lang)}</h1>
          </div>
          <p className="mt-2 break-words text-body text-ink-2">{error}</p>
          <button type="button" onClick={() => window.location.reload()} className="btn btn-primary mt-4">
            <Icon name="retry" size={14} />
            <span className={ur ? "urdu leading-none" : ""}>{t("retry", lang)}</span>
          </button>
          <p className="mt-6 max-w-prose border-t border-line pt-4 text-caption text-ink-3">
            Export the demo snapshot with <code className="text-ink-2">python scripts/export_snapshot_v2.py</code>, or set{" "}
            <code className="text-ink-2">NEXT_PUBLIC_EVENFIELD_API</code> and <code className="text-ink-2">NEXT_PUBLIC_EVENFIELD_FIELD</code> for the live API.
          </p>
        </div>
      </div>
    </main>
  );
}

function Dashboard() {
  const ui = useUi();
  const { lang, setLang, variant, plan, compare, setCompare, season, day, setDay, playing, reducedMotion, hoverUnit, setHoverUnit } = ui;
  const ur = lang === "ur";
  const [snap, setSnap] = useState<SnapshotV2 | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [series, setSeries] = useState<SeasonSeries | null>(null);
  const [seriesFailed, setSeriesFailed] = useState(false);
  const [spatches, setSpatches] = useState<SeasonPatches | null>(null);
  const [units, setUnits] = useState<GeoJSON.FeatureCollection | null>(null);
  const [killas, setKillas] = useState<GeoJSON.FeatureCollection | null>(null);
  const [camera, setCamera] = useState<{ name: CameraName; n: number } | null>(null);
  const [analytics, setAnalytics] = useState(false);
  const [target, setTarget] = useState<string | null>(null);
  const [legendOpen, setLegendOpen] = useState(false);
  const sentinel = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const c = new AbortController();
    loadSnapshot(c.signal)
      .then((s) => {
        setSnap(s);
        const hash = window.location.hash.slice(1);
        if (hash === "analytics" || hash.startsWith("chart-")) {
          setAnalytics(true);
          setTarget(hash);
        }
        const soft = <T,>(p: Promise<T>, set: (v: T) => void, failed?: () => void) =>
          p.then(set).catch((e: unknown) => {
            if (c.signal.aborted) return;
            console.warn("optional data not loaded:", e);
            failed?.();
          });
        soft(loadSeries(s, c.signal), setSeries, () => setSeriesFailed(true));
        soft(loadSeasonPatches(s, c.signal), setSpatches);
        soft(loadGeo(s.units_file, c.signal), setUnits);
        soft(loadGeo(s.killas_file, c.signal), setKillas);
      })
      .catch((e: unknown) => {
        if (!c.signal.aborted) setError(e instanceof Error ? e.message : String(e));
      });
    return () => c.abort();
  }, []);

  // the analytics section loads when it comes near the viewport, or when a KPI asks for one of its charts
  useEffect(() => {
    const el = sentinel.current;
    if (!el || analytics) return;
    const io = new IntersectionObserver((es) => es.some((e) => e.isIntersecting) && setAnalytics(true), { rootMargin: "600px" });
    io.observe(el);
    return () => io.disconnect();
  }, [analytics, snap]);
  useEffect(() => {
    const on = (e: Event) => {
      setAnalytics(true);
      setTarget(String((e as CustomEvent<string>).detail));
    };
    window.addEventListener("evenfield:chart", on);
    return () => window.removeEventListener("evenfield:chart", on);
  }, []);

  const nDays = season ? (series?.policies.B5.date.length ?? 1) : 8;
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => setDay((d) => (d + 1) % nDays), season ? 280 : 1300);
    return () => window.clearInterval(id);
  }, [playing, season, nDays, setDay]);
  useEffect(() => {
    if (season && !series) return; // wait for the season series before clamping a shared ?day= link
    if (day > nDays - 1) setDay(nDays - 1);
  }, [day, nDays, setDay, season, series]);

  const col = useMemo(() => Object.fromEntries((spatches?.patch_ids ?? []).map((id, i) => [id, i])), [spatches]);
  const frames = useMemo<MapFrame[]>(() => {
    if (!snap) return [];
    const d = Math.min(day, nDays - 1);
    if (season && series && spatches) {
      const pol = plan === "B2" ? "B2" : "B5";
      return compare ? (["B2", "B5"] as const).map((p) => seasonFrame(series, spatches, p, d, lang, col)) : [seasonFrame(series, spatches, pol, d, lang, col)];
    }
    if (compare) return (["B2", "B5"] as const).map((p) => weekFrame(snap, variant, p, d, lang));
    return [weekFrame(snap, variant, plan, d, lang)];
  }, [snap, series, spatches, season, compare, plan, variant, day, nDays, lang, col]);

  if (error) return <ErrorState error={error} lang={lang} />;
  if (!snap) return <DashboardSkeleton label={t("loading", lang)} />;

  const f = snap.farm;
  const d = Math.min(day, nDays - 1);
  const inSeason = season && series;
  const when = inSeason ? series.policies.B5.date[d] : (f.plan_days[d] ?? f.t0);
  const shareOf = (p: PlanView): number | null => {
    if (inSeason) return p === "B0" ? null : (series.policies[p].share_stressed[d] ?? null);
    return d === 0 ? null : probValue(snap, "share_of_field_stressed", probLabel(p, variant), null, d);
  };
  const shown: PlanView[] = compare ? ["B2", "B5"] : [inSeason && plan === "B0" ? "B5" : plan];
  // the blocks ease between days; while the timeline plays, the easing is shorter than the playback step
  const transitionMs = playing ? (season ? 240 : 700) : 450;
  const topOffset = compare ? "top-12" : "top-2 md:top-4";

  return (
    <main className="flex min-h-screen flex-col" lang={lang}>
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line px-4 py-2 md:px-6">
        <div className="flex items-baseline gap-2">
          <span className="font-display text-heading font-semibold tracking-display">
            EvenField<span className="text-ink-3"> AI</span>
          </span>
          <span className={`hidden text-caption text-ink-3 lg:inline ${ur ? "urdu leading-none" : ""}`}>{t("brand_sub", lang)}</span>
        </div>
        <div className={`order-last flex w-full flex-wrap items-baseline gap-x-2 text-caption md:order-none md:w-auto ${ur ? "urdu leading-snug" : ""}`} dir={ur ? "rtl" : "ltr"}>
          {[
            localName(f.name, lang),
            localName(f.district, lang),
            localName(f.crop, lang),
            `${fmt.one(f.acres)} ${t("acres", lang)}`,
            `${snap.units.length} ${t("units_word", lang)}`,
            `${t("issued", lang)} ${whenLabel(f.issued, lang)}`,
          ].map((seg, i) => (
            <span key={i} className={i === 0 ? "font-semibold text-ink" : "text-ink-2"}>
              {i > 0 && <span className="me-2 text-ink-3">·</span>}
              <bdi>{seg}</bdi>
            </span>
          ))}
        </div>
        <div className="ms-auto flex items-center gap-4">
          <span className={`hidden text-caption text-ink-3 xl:inline ${ur ? "urdu leading-none" : ""}`}>{t("data_sources", lang)}</span>
          <span className={`flex items-center gap-2 text-caption text-ink-2 ${ur ? "urdu leading-none" : ""}`}>
            <span className={`h-2 w-2 rounded-dot ${isLive ? "bg-good" : "bg-ink-3"}`} aria-hidden />
            {isLive ? t("live_api", lang) : t("pilot_snapshot", lang)}
          </span>
          <Segmented
            lang={lang}
            label={t("language", lang)}
            value={lang}
            onChange={(l) => setLang(l as Lang)}
            options={[
              { value: "en", label: "EN" },
              { value: "ur", label: "اردو" },
            ]}
          />
        </div>
      </header>

      <KpiStrip snap={snap} series={series} />

      <div className="grid grid-cols-1 items-start gap-4 px-4 py-4 md:px-6 xl:grid-cols-[minmax(0,1fr)_420px]">
        <section
          aria-label={ur ? "کھیت کا سہ جہتی نقشہ" : "3D farm map"}
          data-units={units ? units.features.length : 0}
          data-killas={killas ? killas.features.length : 0}
          data-season={series ? series.policies.B5.date.length : 0}
          className="panel relative flex flex-col overflow-hidden xl:sticky xl:top-4 xl:h-[calc(100vh-15.25rem)] xl:min-h-[30rem] xl:max-h-[60rem]"
        >
          <div className="relative h-[56vh] min-h-[22rem] xl:h-auto xl:min-h-0 xl:flex-1">
            <FieldMap
              snap={snap}
              frames={frames}
              units={units}
              killas={killas}
              lang={lang}
              hoverUnit={hoverUnit}
              setHoverUnit={setHoverUnit}
              reducedMotion={reducedMotion}
              transitionMs={transitionMs}
              cameraName={camera?.name ?? null}
              cameraKey={camera?.n ?? 0}
            />
            {/* readout: compact at the bottom on phones, a full readout at the top from tablets up */}
            <div className={`pointer-events-none absolute bottom-2 max-md:max-w-[calc(100%-1rem)] md:bottom-auto ${compare ? "md:top-12" : "md:top-4"} ${ur ? "right-2 md:right-4" : "left-2 md:left-4"}`}>
              <div className={`overlay px-2 py-1 md:px-4 md:py-2 ${ur ? "text-right" : ""}`}>
                <p className={`text-caption text-ink-2 ${ur ? "urdu leading-tight" : ""}`}>
                  {inSeason ? `${t("season_day", lang)} · ${snap.season.season}` : d === 0 ? t("current_state", lang) : t("forecast", lang)}
                </p>
                <p className={`font-display text-title font-semibold tracking-display md:text-metric ${ur ? "urdu leading-snug" : ""}`}>
                  {d === 0 && !inSeason ? `${t("today", lang)} · ` : ""}
                  {dayLabel(when, lang)} · {dateLabel(when, lang)}
                </p>
                {!compare &&
                  shown.map((p) => {
                    const s = shareOf(p);
                    return (
                      <p key={p} className={`text-caption text-ink-2 max-md:hidden ${ur ? "urdu leading-tight" : ""}`}>
                        {planLabel(p, lang)}
                        {s != null && (
                          <>
                            <span className="text-ink-3"> · </span>
                            {t(inSeason ? "share_above" : "stress_share", lang)} <span className="font-semibold text-ink">{inSeason ? fmt.pct(s) : fmt.prob(s)}</span>
                          </>
                        )}
                      </p>
                    );
                  })}
              </div>
            </div>
            {/* controls */}
            <div className={`pointer-events-none absolute flex flex-col gap-2 ${topOffset} ${ur ? "left-2 items-start md:left-4" : "right-2 items-end md:right-4"}`}>
              <div className={`pointer-events-auto flex items-center gap-2 ${ur ? "flex-row-reverse" : ""}`}>
                <div className="seg" role="group" aria-label={t("camera", lang)}>
                  {(["overview", "top"] as CameraName[]).map((c) => (
                    <button key={c} type="button" onClick={() => setCamera((v) => ({ name: c, n: (v?.n ?? 0) + 1 }))} className={ur ? "urdu leading-none" : ""}>
                      {c === "overview" ? t("view_overview", lang) : t("view_top", lang)}
                    </button>
                  ))}
                </div>
                <button type="button" aria-pressed={compare} onClick={() => setCompare(!compare)} title={t("compare_hint", lang)} className="btn">
                  <Icon name="compare" size={14} />
                  <span className={ur ? "urdu leading-none" : ""}>{t("compare", lang)}</span>
                </button>
                <button type="button" aria-expanded={legendOpen} onClick={() => setLegendOpen((v) => !v)} className="btn md:hidden" aria-label={t("legend", lang)}>
                  <Icon name="layers" size={14} />
                </button>
              </div>
              {legendOpen && (
                <div className="md:hidden">
                  <MapLegend lang={lang} />
                </div>
              )}
            </div>
            <div className={`pointer-events-none absolute bottom-4 max-md:hidden ${ur ? "right-4" : "left-4"}`}>
              <MapLegend lang={lang} />
            </div>
            <div className={`pointer-events-none absolute bottom-2 md:bottom-4 ${ur ? "left-2 md:left-4" : "right-2 md:right-4"}`}>
              <MapCredits snap={snap} lang={lang} />
            </div>
          </div>
          {compare && (
            <div className="border-t border-line bg-surface-1 xl:absolute xl:left-1/2 xl:top-12 xl:z-10 xl:w-80 xl:-translate-x-1/2 xl:rounded-control xl:border xl:border-line-strong xl:shadow-pop">
              <CompareDiff snap={snap} series={inSeason ? series : null} variant={variant} day={d} lang={lang} />
            </div>
          )}
          <TimeScrubber snap={snap} series={series} seriesFailed={seriesFailed} />
        </section>

        <aside className="flex min-w-0 flex-col gap-4" aria-label={ur ? "منصوبہ اور کارڈ" : "plan and cards"}>
          <PlanCard snap={snap} />
          <WeekValueCard snap={snap} />
          <WaterBalanceCard snap={snap} />
          <StressOutlookCard snap={snap} />
          <SarCard snap={snap} />
          <ConfidenceCard snap={snap} />
          <AssumptionsCard snap={snap} />
          <MessageCard snap={snap} />
        </aside>
      </div>

      <div ref={sentinel} id="analytics" className="px-4 pb-8 md:px-6">
        {analytics ? <AnalyticsSection snap={snap} series={series} target={target} onTargetDone={() => setTarget(null)} /> : <AnalyticsPlaceholder />}
      </div>

      <footer className={`border-t border-line px-4 py-4 text-caption text-ink-3 md:px-6 ${ur ? "text-right" : ""}`}>
        {snap.attribution} · {snap.imagery?.attribution ?? ""} · basemap: {snap.basemap.attribution} · {t("attribution_foot", lang)} · snapshot {snap.git_sha.slice(0, 7)}
      </footer>
    </main>
  );
}

export default function CommandCenter() {
  return (
    <UiProvider>
      <Dashboard />
    </UiProvider>
  );
}
