"use client";

// Season results against usual practice (B2), from the WP6 replay, ordered by the size of the benefit: one ruled band
// of six cells. Each cell shows its value, the comparison, a sparkline of the cumulative effect through the season
// (with the season cursor when the timeline is in season mode) and an ⓘ note on how it is computed. Clicking a cell
// scrolls to its chart. Values keep their sign and the ink colour: a negative result is reported, not alarmed.
import { InfoTip, Sparkline } from "./charts/kit";
import { CSS } from "@/lib/colors";
import { dateLabel, fmt } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useUi } from "@/lib/state";
import type { KpiV2, SeasonSeries, SnapshotV2 } from "@/lib/types";

const TARGET: Record<string, string> = {
  water_saved: "chart-savings",
  diesel_saved: "chart-savings",
  co2_avoided: "chart-savings",
  wheat_protected: "chart-policies",
  stress_days_avoided: "chart-season-wb",
  served_share: "chart-policies",
};

// Scroll to a chart; if the analytics section has not loaded yet, ask the command centre to load it first.
function goTo(id: string) {
  const el = document.getElementById(id);
  const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (el) el.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "center" });
  else window.dispatchEvent(new CustomEvent("evenfield:chart", { detail: id }));
}

function main(k: KpiV2, v: number = k.value.value): string {
  switch (k.name) {
    case "water_saved":
      return `${fmt.int(v)} m³`;
    case "diesel_saved":
      return `${fmt.int(v)} L`;
    case "co2_avoided":
      return `${fmt.int(v)} kg`;
    case "wheat_protected":
      return `${fmt.two(v)} md/ac`;
    case "stress_days_avoided":
      return `${fmt.one(v)} d`;
    case "served_share":
      return fmt.pct(v);
    default:
      return String(v);
  }
}

function second(k: KpiV2, lang: "en" | "ur"): string {
  if (!k.secondary) return "";
  const v = k.secondary.value;
  switch (k.name) {
    case "water_saved":
      return `${fmt.signed(v, 1)} %`;
    case "diesel_saved":
      return fmt.pkr(v);
    case "wheat_protected":
      return `${fmt.pkr(v)} ${t("per_acre", lang)}`;
    case "served_share":
      return `${t("usual_practice", lang)} ${fmt.pct(v)}`;
    default:
      return "";
  }
}

export default function KpiStrip({ snap, series }: { snap: SnapshotV2; series: SeasonSeries | null }) {
  const { lang, season, day } = useUi();
  const ur = lang === "ur";
  const kpis = [...snap.season.kpis].sort((a, b) => a.benefit_rank - b.benefit_rank);
  const dates = series?.policies.B5.date ?? [];
  const toDate = season && series ? dates[Math.min(day, dates.length - 1)] : null;
  return (
    <section aria-labelledby="kpi-title" className="px-4 pt-4 md:px-6">
      <div className={`mb-2 flex flex-wrap items-end justify-between gap-x-4 gap-y-1 ${ur ? "flex-row-reverse" : ""}`}>
        <div className={ur ? "text-right" : ""}>
          <h2 id="kpi-title" className={`text-title ${ur ? "urdu leading-snug" : ""}`}>
            {t("kpi_title", lang)} <span className="text-ink-3">·</span> <bdi>{snap.season.season}</bdi>
          </h2>
          <p className={`text-caption text-ink-2 ${ur ? "urdu leading-relaxed" : ""}`}>{t("kpi_vs", lang)}</p>
        </div>
        {toDate && (
          <p className={`flex items-center gap-2 rounded-control border border-line px-2 py-1 text-caption text-ink ${ur ? "flex-row-reverse" : ""}`}>
            <span className="h-2 w-2 rounded-dot bg-accent" aria-hidden />
            <span className={ur ? "urdu leading-none" : ""}>{t("running_total", lang)}</span>
            <bdi>{dateLabel(toDate, lang)}</bdi>
          </p>
        )}
      </div>
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-panel border border-line bg-line md:grid-cols-3 xl:grid-cols-6">
        {kpis.map((k) => {
          const cum = series?.kpi_cumulative[k.cumulative_series] ?? [];
          const shownV = toDate && cum.length ? cum[Math.min(day, cum.length - 1)] : k.value.value;
          const sub = toDate ? `${t("season_total", lang)} ${main(k)}` : second(k, lang);
          return (
            <div key={k.name} className={`group relative flex min-w-0 flex-col bg-surface-1 p-4 transition-colors hover:bg-surface-2 ${ur ? "text-right" : ""}`}>
              {/* the whole cell opens its chart; the ⓘ note sits above this button */}
              <button
                type="button"
                onClick={() => goTo(TARGET[k.name])}
                aria-label={`${k.label[lang]}: ${main(k, shownV)}`}
                className="absolute inset-0 z-0 focus-visible:outline-offset-[-2px]"
              />
              <div className={`pointer-events-none flex items-start gap-1 ${ur ? "flex-row-reverse" : ""}`}>
                {/* line-clamp clips with overflow: hidden, which would cut Nastaliq's tall glyphs */}
                <span className={`text-caption text-ink-2 ${ur ? "urdu leading-relaxed" : "line-clamp-2"}`}>{k.label[lang]}</span>
                <span className="pointer-events-auto relative z-10 mt-px flex-none">
                  <InfoTip text={k.info[lang]} lang={lang} />
                </span>
              </div>
              {/* the sparkline sits beside the value from tablet width up, under it on phones */}
              <div className="pointer-events-none mt-1 grid grid-cols-1 items-end gap-x-2 gap-y-2 md:grid-cols-[auto_minmax(48px,1fr)]">
                <div className="min-w-0">
                  <div className="font-display text-metric font-semibold tracking-display text-ink">{main(k, shownV)}</div>
                  <div className={`min-h-4 truncate text-caption text-ink-3 ${ur ? "urdu leading-tight" : ""}`}>{sub}</div>
                </div>
                <div className="min-w-0 md:pb-1">
                  <Sparkline values={cum} color={CSS.pumped} cursor={season ? day : null} label={`${k.label.en} through the season`} fluid h={28} />
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
