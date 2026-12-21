"use client";

// The timeline, docked under the map. Week mode: Today plus 7 days, each with two thin bars (chance of stress under
// usual practice and under EvenField) and a droplet with the unit's name for each planned irrigation (pumped water in
// the accent, the canal turn in teal). Season mode: the whole Rabi 2025-26 replay, day by day, with the stressed share
// under both plans and month ticks. Keyboard: the slider takes arrow keys; Space plays or pauses.
import Icon from "./ui/Icon";
import Segmented from "./ui/Segmented";
import { dateLabel, dayLabel, fmt } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useUi } from "@/lib/state";
import type { ActionV2, PlanView, SeasonSeries, SnapshotV2 } from "@/lib/types";

export function weekShare(snap: SnapshotV2, variant: string, plan: "B0" | "B2" | "B5"): number[] {
  const label = plan === "B0" ? "B0" : variant === "diesel" ? plan : `${variant}.${plan}`;
  const out: number[] = [];
  for (let d = 1; d <= 7; d++) {
    const p = snap.probabilities.find((x) => x.name === "share_of_field_stressed" && x.plan === label && x.lead_day === d);
    out.push(typeof p?.value === "number" ? p.value : NaN);
  }
  return out;
}

export function actionsOnDay(actions: ActionV2[], day: number): ActionV2[] {
  return actions.filter((a) => a.day === day);
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export default function TimeScrubber({ snap, series, seriesFailed = false }: { snap: SnapshotV2; series: SeasonSeries | null; seriesFailed?: boolean }) {
  const ui = useUi();
  const { lang, season, day, setDay, playing, setPlaying, plan, setPlan, compare, variant } = ui;
  const ur = lang === "ur";
  const plans = snap.plans[variant] ?? snap.plans.diesel;
  const usual = snap.plans_usual[variant] ?? snap.plans_usual.diesel;
  const shown = plan === "B2" ? usual : plans;
  const s2 = weekShare(snap, variant, "B2");
  const s5 = weekShare(snap, variant, "B5");
  const nSeason = series?.policies.B5.date.length ?? 0;
  const max = season ? Math.max(nSeason - 1, 0) : 7;
  const dayLabels = [snap.farm.t0, ...snap.farm.lead_dates];
  const wd = Math.min(day, 7); // week-mode index, safe while a shared season link waits for the season series
  const seasonDate = series ? (series.policies.B5.date[Math.min(day, nSeason - 1)] ?? series.policies.B5.date[0]) : null;
  const at = Math.min(day, max);
  const pct = max > 0 ? (100 * at) / max : 0;
  const months = series
    ? series.policies.B5.date.flatMap((d, i, a) => (i === 0 || d.slice(5, 7) !== a[i - 1].slice(5, 7) ? [{ i, m: MONTHS[Number(d.slice(5, 7)) - 1] }] : []))
    : [];

  return (
    <div
      className="border-t border-line bg-surface-1 px-4 pb-2 pt-2"
      role="group"
      aria-label={t("timeline", lang)}
      onKeyDown={(e) => {
        if (e.key === " " && (e.target as HTMLElement).tagName !== "BUTTON") {
          e.preventDefault();
          setPlaying(!playing);
        }
      }}
    >
      <div className={`flex flex-wrap items-center gap-2 ${ur ? "flex-row-reverse" : ""}`}>
        <button type="button" onClick={() => setPlaying(!playing)} className="btn btn-primary" aria-pressed={playing} aria-label={playing ? t("pause", lang) : t("play", lang)}>
          <Icon name={playing ? "pause" : "play"} size={14} />
          <span className={ur ? "urdu leading-none" : ""}>{playing ? t("pause", lang) : t("play", lang)}</span>
        </button>
        <Segmented
          lang={lang}
          label={t("timeline", lang)}
          value={season}
          onChange={(s) => {
            ui.setSeason(s);
            setDay(s ? Math.max(nSeason - 30, 0) : 3);
            setPlaying(false);
          }}
          options={[
            { value: false, label: t("week", lang) },
            { value: true, label: t("season", lang), disabled: !series, title: series ? undefined : t("season_unavailable", lang) },
          ]}
        />
        {!compare && (
          <Segmented
            lang={lang}
            label={t("plan_shown", lang)}
            value={season && plan === "B0" ? "B5" : plan}
            onChange={(p) => setPlan(p as PlanView)}
            options={[
              ...(season ? [] : [{ value: "B0" as PlanView, label: t("if_unirrigated", lang) }]),
              { value: "B2" as PlanView, label: t("usual_practice", lang) },
              { value: "B5" as PlanView, label: t("evenfield", lang) },
            ]}
          />
        )}
        <span className="flex-1" />
        <span className={`text-caption text-ink-2 ${ur ? "urdu leading-none" : ""}`}>
          {/* without the season series the map shows this week, so the label does too */}
          {season && seasonDate ? `${dateLabel(seasonDate, lang)} · ${snap.season.season}` : `${dayLabel(dayLabels[wd], lang)} · ${dayLabels[wd]}`}
        </span>
      </div>
      <input
        type="range"
        className="scrubber mt-1 w-full"
        style={{ "--p": `${pct}%` } as React.CSSProperties}
        min={0}
        max={max}
        step={1}
        value={at}
        onChange={(e) => {
          setPlaying(false);
          setDay(Number(e.target.value));
        }}
        aria-label={season ? t("season_day", lang) : t("forecast", lang)}
        aria-valuetext={season ? (seasonDate ?? "") : dayLabels[wd]}
        dir="ltr"
      />
      {!season ? (
        <div className="grid grid-cols-8 gap-1" dir="ltr">
          {dayLabels.map((iso, i) => {
            const acts = actionsOnDay(shown.actions, i);
            const tags = Array.from(new Map(acts.map((a) => [`${a.unit_id}:${a.source}`, a])).values());
            const [wkday, date] = dayLabel(iso, lang).split(" ");
            const on = i === day;
            return (
              <button
                key={iso}
                type="button"
                onClick={() => setDay(i)}
                onMouseEnter={() => ui.setHoverDay(i)}
                onMouseLeave={() => ui.setHoverDay(null)}
                aria-pressed={on}
                className={`min-w-0 rounded-control border px-1 py-1 text-left transition-colors md:px-2 ${on ? "border-line-strong bg-surface-2" : "border-transparent hover:bg-surface-2"}`}
                aria-label={`${dayLabel(iso, lang)}: ${t("usual_practice", lang)} ${i ? fmt.prob(s2[i - 1]) : "–"}, ${t("evenfield", lang)} ${i ? fmt.prob(s5[i - 1]) : "–"}`}
              >
                <div className={`flex flex-col leading-none md:flex-row md:items-baseline md:gap-1 ${on ? "text-ink" : "text-ink-2"}`}>
                  <span className={`truncate text-micro ${ur ? "urdu leading-tight" : ""}`}>
                    {/* narrow columns show the weekday; "Today" appears from tablet width up (the cell also says "now") */}
                    {i === 0 ? (
                      <>
                        <span className="md:hidden">{wkday}</span>
                        <span className="max-md:hidden">{t("today", lang)}</span>
                      </>
                    ) : (
                      wkday
                    )}
                  </span>
                  <span className="mt-1 font-display text-title font-semibold md:mt-0">{date}</span>
                </div>
                {i > 0 ? (
                  <div className="mt-2 flex flex-col gap-1">
                    {[
                      [s2[i - 1], "bg-viz-baseline"],
                      [s5[i - 1], "bg-viz-pumped"],
                    ].map(([v, c], k) => (
                      <div key={k} className="h-1 w-full rounded-mark bg-line">
                        <div className={`h-full rounded-mark ${c as string}`} style={{ width: `${Math.round(100 * (v as number))}%` }} />
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className={`mt-2 h-3 truncate text-micro leading-3 text-ink-3 ${ur ? "urdu" : ""}`}>{t("current_state", lang)}</div>
                )}
                <div className="mt-1 flex min-h-4 flex-wrap items-center gap-x-1">
                  {tags.slice(0, 2).map((a) => (
                    <span key={`${a.unit_id}:${a.source}`} className="inline-flex items-center text-micro text-ink-2">
                      <Icon name="drop" size={10} className={a.source === "canal" ? "text-viz-free" : "text-viz-pumped"} />
                      {a.unit_id}
                    </span>
                  ))}
                  {tags.length > 2 && <span className="text-micro text-ink-3">+{tags.length - 2}</span>}
                </div>
              </button>
            );
          })}
        </div>
      ) : !series ? (
        // a season link opened before (or without) the season replay: say which, and offer the week
        seriesFailed ? (
          <div className={`flex flex-wrap items-center gap-x-4 gap-y-2 py-2 text-caption text-ink-2 ${ur ? "flex-row-reverse urdu leading-relaxed" : ""}`} role="status">
            <span className={`flex items-center gap-2 ${ur ? "flex-row-reverse" : ""}`}>
              <Icon name="alert" size={14} className="flex-none text-warning" />
              {t("season_unavailable", lang)}
            </span>
            <button
              type="button"
              className="btn"
              onClick={() => {
                ui.setSeason(false);
                setDay(3);
              }}
            >
              <span className={ur ? "urdu leading-none" : ""}>{t("show_week", lang)}</span>
            </button>
          </div>
        ) : (
          <div className="flex h-12 items-center" role="status">
            <div className="skeleton h-8 w-full" />
          </div>
        )
      ) : (
        series && (
          <div className="relative" dir="ltr">
            <svg viewBox={`0 0 ${nSeason} 28`} preserveAspectRatio="none" className="block h-8 w-full" aria-hidden>
              {series.policies.B2.share_stressed.map((v, i) => (
                <rect key={`a${i}`} x={i} y={13 - v * 12} width={0.86} height={v * 12} fill="var(--color-viz-baseline)" opacity={0.75} />
              ))}
              {series.policies.B5.share_stressed.map((v, i) => (
                <rect key={`b${i}`} x={i} y={14} width={0.86} height={v * 12} fill="var(--color-viz-pumped)" />
              ))}
              {series.policies[plan === "B2" ? "B2" : "B5"].water_m3.map((v, i) =>
                v > 0 ? <rect key={`w${i}`} x={i} y={26} width={0.86} height={2} fill="var(--color-ink-3)" /> : null,
              )}
              <line x1={0} x2={nSeason} y1={13.5} y2={13.5} stroke="var(--color-line-strong)" strokeWidth={0.5} vectorEffect="non-scaling-stroke" />
              <rect x={at} y={0} width={0.9} height={28} fill="var(--color-ink)" />
            </svg>
            <div className="relative mt-1 h-4">
              {months.map(({ i, m }) => (
                <span key={m + i} className="absolute top-0 border-l border-line-strong pl-1 text-micro text-ink-3" style={{ left: `${(100 * i) / nSeason}%` }}>
                  {m}
                </span>
              ))}
            </div>
          </div>
        )
      )}
      <div className={`mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-ink-2 ${ur ? "flex-row-reverse urdu leading-snug" : ""}`}>
        <span className="flex items-center gap-2">
          <span className="inline-block h-1 w-4 rounded-mark bg-viz-baseline" />
          {t("usual_practice", lang)}
        </span>
        <span className="flex items-center gap-2">
          <span className="inline-block h-1 w-4 rounded-mark bg-viz-pumped" />
          {t("evenfield", lang)}
        </span>
        <span className="text-ink-3">{season ? t("stress_share_season", lang) : t("chance_stress", lang)}</span>
        <span className="flex items-center gap-1">
          <Icon name="drop" size={12} className={season ? "text-ink-3" : "text-viz-pumped"} />
          {season ? t("irrigation_days", lang) : t("irrigation_marker", lang)}
        </span>
      </div>
    </div>
  );
}
