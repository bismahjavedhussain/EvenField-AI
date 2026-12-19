"use client";

// Season results against usual practice (B2), from the WP6 replay, ordered by the size of the benefit. Each KPI
// shows its value, the comparison, a sparkline of the cumulative effect through the season (with the season cursor
// when the timeline is in season mode), and an ⓘ note on how it is computed. Clicking scrolls to its chart.
import { Sparkline, InfoTip } from "./charts/kit";
import { COST, SAVINGS, WATER } from "@/lib/colors";
import { dateLabel, fmt } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useUi } from "@/lib/state";
import type { KpiV2, SeasonSeries, SnapshotV2 } from "@/lib/types";

const COLOR: Record<string, string> = {
  water_saved: WATER,
  diesel_saved: COST,
  co2_avoided: SAVINGS,
  wheat_protected: SAVINGS,
  stress_days_avoided: SAVINGS,
  served_share: SAVINGS,
};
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
  if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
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
    <section aria-label={t("kpi_title", lang)} className="border-b border-white/10 px-4 py-2.5">
      <p className={`mb-1.5 text-[11px] text-ink2 ${ur ? "urdu text-right" : ""}`}>
        {t("kpi_title", lang)} · <span className={ur ? "urdu" : ""}>{t("kpi_vs", lang)}</span>
        {toDate && (
          <span className="ml-2 rounded-full bg-white/10 px-2 py-0.5 text-ink">
            {ur ? "اس دن تک" : "running total to"} {dateLabel(toDate, lang)}
          </span>
        )}
      </p>
      <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
        {kpis.map((k) => {
          const cum = series?.kpi_cumulative[k.cumulative_series] ?? [];
          const shownV = toDate && cum.length ? cum[Math.min(day, cum.length - 1)] : k.value.value;
          const good = k.name === "served_share" ? true : shownV >= 0;
          return (
            <div
              key={k.name}
              role="button"
              tabIndex={0}
              onClick={() => goTo(TARGET[k.name])}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), goTo(TARGET[k.name]))}
              className="group flex items-center gap-2 rounded-xl border border-white/10 bg-card/80 px-3 py-2 hover:border-white/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <div className="min-w-0 flex-1">
                <div className={`flex items-center gap-1.5 text-[10.5px] text-ink2 ${ur ? "flex-row-reverse" : ""}`}>
                  <span className={`truncate ${ur ? "urdu leading-tight" : ""}`} title={k.label[lang]}>{k.label[lang]}</span>
                  <InfoTip text={k.info[lang]} lang={lang} />
                </div>
                <div className={`tabular text-[17px] font-semibold leading-tight ${good ? "text-ink" : "text-stress-high"}`}>{main(k, shownV)}</div>
                <div className={`truncate text-[10px] text-ink2 tabular ${ur ? "urdu leading-tight" : ""}`}>
                  {toDate ? `${ur ? "پورا موسم" : "season"} ${main(k)}` : second(k, lang)}
                </div>
              </div>
              <Sparkline values={cum} color={COLOR[k.name] ?? SAVINGS} cursor={season ? day : null} label={`${k.label.en} through the season`} w={72} />
            </div>
          );
        })}
      </div>
    </section>
  );
}
