"use client";

// EvenField v2 command centre. Top: the season replay's results against usual practice. Left: the 3D farm (killas,
// irrigation units, depletion columns, an irrigation glow) with the timeline for this week or the whole season.
// Right: the hour-by-hour plan and the cards. Below: the season analytics, loaded when scrolled into view.
// Every number is read from the v2 snapshot and its companion files; the interface does no result arithmetic.
import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef, useState } from "react";
import KpiStrip from "./KpiStrip";
import TimeScrubber from "./TimeScrubber";
import PlanCard from "./hud/PlanCard";
import { AssumptionsCard, ConfidenceCard, MessageCard, SarCard, StressOutlookCard, WaterBalanceCard, WeekValueCard } from "./hud/Cards";
import type { MapFrame } from "./FieldMap";
import { glow, rgb, stressColor, STRESS_CLASSES } from "@/lib/colors";
import { isLive, loadGeo, loadSeasonPatches, loadSeries, loadSnapshot } from "@/lib/data";
import { dateLabel, dayLabel, fmt, whenLabel } from "@/lib/format";
import { localName, t } from "@/lib/i18n";
import { UiProvider, useUi } from "@/lib/state";
import type { ActionV2, Lang, PlanView, SeasonPatches, SeasonSeries, SnapshotV2 } from "@/lib/types";
import { CAMERAS, type CameraName } from "@/lib/view";

const FieldMap = dynamic(() => import("./FieldMap"), {
  ssr: false,
  loading: () => <div className="absolute inset-0 grid place-items-center text-ink2">loading map…</div>,
});
const AnalyticsSection = dynamic(() => import("./analytics/AnalyticsSection"), {
  ssr: false,
  loading: () => <div className="h-48 animate-pulse rounded-2xl bg-card/60" />,
});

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
    rows.push([
      `${t("wheat_at_risk", lang)}, ${ur ? "یہ ہفتہ" : "this week"} (md/ac)`,
      w(u) != null ? fmt.two(w(u)!) : "–",
      w(e) != null ? fmt.two(w(e)!) : "–",
    ]);
  }
  return (
    <div className="pointer-events-auto rounded-xl border border-white/15 bg-page/85 px-3 py-2 backdrop-blur-md" aria-live="polite">
      <p className={`mb-1 text-[11px] font-semibold ${ur ? "urdu leading-tight" : ""}`}>{t("day_diff", lang)}</p>
      <table className="text-[11px]">
        <thead>
          <tr className="text-ink2">
            <th />
            <th className={`px-2 text-right font-normal ${ur ? "urdu leading-tight" : ""}`}>{t("usual_practice", lang)}</th>
            <th className={`px-2 text-right font-normal ${ur ? "urdu leading-tight" : ""}`}>{t("evenfield", lang)}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([k, a, b]) => (
            <tr key={k} className="border-t border-white/5">
              <td className={`py-0.5 pr-2 text-ink2 ${ur ? "urdu leading-tight" : ""}`}>{k}</td>
              <td className="px-2 py-0.5 text-right tabular">{a}</td>
              <td className="px-2 py-0.5 text-right tabular font-semibold">{b}</td>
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
    <div className="pointer-events-auto rounded-xl border border-white/10 bg-page/80 p-3 backdrop-blur-md">
      <p className={`mb-2 max-w-[210px] text-[10.5px] leading-snug text-ink2 ${ur ? "urdu text-right" : ""}`}>{t("legend_title", lang)}</p>
      <ul className="space-y-1">
        {STRESS_CLASSES.map((c) => (
          <li key={c.en} className={`flex items-center gap-2 text-[11px] ${ur ? "flex-row-reverse" : ""}`}>
            <span className="h-3 w-3 rounded-sm" style={{ background: rgb(stressColor(c.stop)) }} />
            <span className={ur ? "urdu leading-tight" : ""}>{ur ? c.ur : c.en}</span>
          </li>
        ))}
        <li className={`flex items-center gap-2 text-[11px] ${ur ? "flex-row-reverse" : ""}`}>
          <span className="h-3 w-3 rounded-sm" style={{ background: rgb(glow(stressColor(0.9), 0.85)), boxShadow: "0 0 6px rgb(74 163 255 / 0.9)" }} />
          <span className={ur ? "urdu leading-tight" : ""}>{t("legend_irrigating", lang)}</span>
        </li>
      </ul>
    </div>
  );
}

function Dashboard() {
  const ui = useUi();
  const { lang, setLang, variant, plan, compare, setCompare, season, day, setDay, playing, reducedMotion, hoverUnit, setHoverUnit } = ui;
  const ur = lang === "ur";
  const [snap, setSnap] = useState<SnapshotV2 | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [series, setSeries] = useState<SeasonSeries | null>(null);
  const [spatches, setSpatches] = useState<SeasonPatches | null>(null);
  const [units, setUnits] = useState<GeoJSON.FeatureCollection | null>(null);
  const [killas, setKillas] = useState<GeoJSON.FeatureCollection | null>(null);
  const [camera, setCamera] = useState<{ name: CameraName; n: number } | null>(null);
  const [analytics, setAnalytics] = useState(false);
  const [target, setTarget] = useState<string | null>(null);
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
        const soft = <T,>(p: Promise<T>, set: (v: T) => void) =>
          p.then(set).catch((e: unknown) => {
            if (!c.signal.aborted) console.warn("optional data not loaded:", e);
          });
        soft(loadSeries(s, c.signal), setSeries);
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

  if (error) {
    return (
      <main className="grid min-h-screen place-items-center p-8 text-center">
        <div>
          <p className="text-lg font-semibold">Could not load the field snapshot</p>
          <p className="mt-2 max-w-xl text-sm text-ink2">{error}</p>
          <p className="mt-4 text-xs text-ink2">
            Run <code>python scripts/export_snapshot_v2.py</code> to export the demo snapshot, or set NEXT_PUBLIC_EVENFIELD_API
            and NEXT_PUBLIC_EVENFIELD_FIELD for the live API.
          </p>
        </div>
      </main>
    );
  }
  if (!snap) return <main className="grid min-h-screen place-items-center text-ink2">loading field intelligence…</main>;

  const f = snap.farm;
  const d = Math.min(day, nDays - 1);
  const inSeason = season && series;
  const when = inSeason ? series.policies.B5.date[d] : (f.plan_days[d] ?? f.t0);
  const shareOf = (p: PlanView): number | null => {
    if (inSeason) return p === "B0" ? null : series.policies[p].share_stressed[d] ?? null;
    return d === 0 ? null : probValue(snap, "share_of_field_stressed", probLabel(p, variant), null, d);
  };
  const shown: PlanView[] = compare ? ["B2", "B5"] : [inSeason && plan === "B0" ? "B5" : plan];

  return (
    <main className="flex min-h-screen flex-col" lang={lang}>
      <header className="flex flex-wrap items-center gap-x-5 gap-y-2 border-b border-white/10 px-5 py-2.5">
        <div className="flex items-baseline gap-3">
          <span className="text-[19px] font-bold tracking-tight">EvenField AI</span>
          <span className={`text-[12px] text-ink2 ${ur ? "urdu" : ""}`}>{t("brand_sub", lang)}</span>
        </div>
        <div className={`flex flex-wrap items-baseline gap-x-1.5 text-[12.5px] ${ur ? "urdu leading-snug" : ""}`} dir={ur ? "rtl" : "ltr"}>
          {[
            localName(f.name, lang),
            localName(f.district, lang),
            localName(f.crop, lang),
            `${fmt.one(f.acres)} ${t("acres", lang)}`,
            `${snap.units.length} ${ur ? "حصے" : "irrigation units"}`,
            `${t("issued", lang)} ${whenLabel(f.issued, lang)}`,
          ].map((seg, i) => (
            <span key={i} className={i === 0 ? "font-semibold" : "text-ink2"}>
              {i > 0 && <span className="mx-0.5 text-ink2">·</span>}
              <bdi>{seg}</bdi>
            </span>
          ))}
        </div>
        <div className="ml-auto flex items-center gap-2 text-[11px]">
          <span className="rounded-full border border-white/10 px-2.5 py-1 text-ink2">Sentinel-2 · Sentinel-1 · ECMWF</span>
          <span className={`rounded-full px-2.5 py-1 ${isLive ? "bg-accent text-page" : "border border-white/10 text-ink2"} ${ur ? "urdu leading-tight" : ""}`}>
            {isLive ? t("live_api", lang) : t("pilot_snapshot", lang)}
          </span>
          <div className="flex rounded-full border border-white/10 bg-surface p-0.5" role="group" aria-label="language">
            {(["en", "ur"] as Lang[]).map((l) => (
              <button
                key={l}
                type="button"
                aria-pressed={lang === l}
                onClick={() => setLang(l)}
                className={`rounded-full px-2.5 py-0.5 ${lang === l ? "bg-ink text-page" : "text-ink2 hover:text-ink"} ${l === "ur" ? "urdu leading-normal" : ""}`}
              >
                {l === "en" ? "EN" : "اردو"}
              </button>
            ))}
          </div>
        </div>
      </header>

      <KpiStrip snap={snap} series={series} />

      <div className="grid grid-cols-1 items-start gap-4 p-4 xl:grid-cols-[minmax(0,1fr)_420px]">
        <section
          aria-label={ur ? "کھیت کا سہ جہتی نقشہ" : "3D farm map"}
          data-units={units ? units.features.length : 0}
          data-killas={killas ? killas.features.length : 0}
          data-season={series ? series.policies.B5.date.length : 0}
          className="relative h-[78vh] min-h-[540px] overflow-hidden rounded-2xl border border-white/10 bg-surface xl:sticky xl:top-4 xl:h-[calc(100vh-12.25rem)] xl:max-h-[56rem]"
        >
          <FieldMap
            snap={snap}
            frames={frames}
            units={units}
            killas={killas}
            lang={lang}
            hoverUnit={hoverUnit}
            setHoverUnit={setHoverUnit}
            reducedMotion={reducedMotion}
            camera={camera ? CAMERAS[camera.name](snap) : null}
            cameraKey={camera?.n ?? 0}
          />
          <div className={`pointer-events-none absolute top-4 flex flex-col gap-3 ${ur ? "right-4 items-end" : "left-4"}`}>
            <div className="pointer-events-auto rounded-xl border border-white/10 bg-page/80 px-3 py-2 backdrop-blur-md">
              <p className={`text-[11px] text-ink2 ${ur ? "urdu leading-tight" : ""}`}>
                {inSeason ? `${t("season_day", lang)} · ${snap.season.season}` : d === 0 ? t("current_state", lang) : t("forecast", lang)}
              </p>
              <p className={`text-[15px] font-semibold ${ur ? "urdu leading-snug" : ""}`}>
                {d === 0 && !inSeason ? `${t("today", lang)} · ` : ""}
                {dayLabel(when, lang)} · {dateLabel(when, lang)}
              </p>
              {!compare && shown.map((p) => {
                const s = shareOf(p);
                return (
                  <p key={p} className={`text-[11px] text-ink2 ${ur ? "urdu leading-tight" : ""}`}>
                    {planLabel(p, lang)}
                    {s != null && (
                      <>
                        {" · "}
                        {t(inSeason ? "share_above" : "stress_share", lang)} <span className="tabular font-semibold text-ink">{inSeason ? fmt.pct(s) : fmt.prob(s)}</span>
                      </>
                    )}
                  </p>
                );
              })}
            </div>
            <MapLegend lang={lang} />
          </div>
          <div className={`pointer-events-none absolute top-4 flex flex-col gap-2 ${ur ? "left-4 items-start" : "right-4 items-end"}`}>
            <div className="pointer-events-auto flex rounded-full border border-white/10 bg-page/80 p-0.5 text-[11px] backdrop-blur-md" role="group" aria-label="camera">
              {(["overview", "top"] as CameraName[]).map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setCamera((v) => ({ name: c, n: (v?.n ?? 0) + 1 }))}
                  className={`rounded-full px-2.5 py-0.5 text-ink2 hover:text-ink ${ur ? "urdu leading-normal" : ""}`}
                >
                  {c === "overview" ? t("view_overview", lang) : t("view_top", lang)}
                </button>
              ))}
            </div>
            <button
              type="button"
              aria-pressed={compare}
              onClick={() => setCompare(!compare)}
              className={`pointer-events-auto rounded-full border px-3 py-1 text-[11.5px] font-semibold backdrop-blur-md ${compare ? "border-white/40 bg-ink text-page" : "border-white/10 bg-page/80 text-ink hover:border-white/30"} ${ur ? "urdu leading-normal" : ""}`}
            >
              {compare ? t("compare_on", lang) : t("compare", lang)}
            </button>
          </div>
          {compare && (
            <div className="pointer-events-none absolute left-1/2 top-4 -translate-x-1/2">
              <CompareDiff snap={snap} series={inSeason ? series : null} variant={variant} day={d} lang={lang} />
            </div>
          )}
          <div className="pointer-events-none absolute inset-x-4 bottom-4">
            <TimeScrubber snap={snap} series={series} />
          </div>
        </section>

        <aside className="flex flex-col gap-4" aria-label={ur ? "منصوبہ اور کارڈ" : "plan and cards"}>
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

      <div ref={sentinel} id="analytics" className="px-4 pb-6">
        {analytics ? (
          <AnalyticsSection snap={snap} series={series} target={target} onTargetDone={() => setTarget(null)} />
        ) : (
          <div className="h-48 rounded-2xl border border-white/10 bg-card/60" />
        )}
      </div>

      <footer className={`border-t border-white/10 px-5 py-2.5 text-[10.5px] text-ink2 ${ur ? "text-right" : ""}`}>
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
