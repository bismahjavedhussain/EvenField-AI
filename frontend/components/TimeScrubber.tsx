"use client";

// Bottom timeline. Week mode: Today plus 7 days, each with two thin bars (chance of stress under usual practice and
// under EvenField) and droplets for planned irrigations by unit. Season mode: the whole Rabi 2025-26 replay, day by
// day, with the stressed share under both plans. Keyboard: the slider takes arrow keys; Space plays or pauses.
import { UNIT_COLORS, WATER } from "@/lib/colors";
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

export default function TimeScrubber({ snap, series }: { snap: SnapshotV2; series: SeasonSeries | null }) {
  const ui = useUi();
  const { lang, season, day, setDay, playing, setPlaying, plan, setPlan, compare, variant } = ui;
  const ur = lang === "ur";
  const plans = snap.plans[variant] ?? snap.plans.diesel;
  const usual = snap.plans_usual[variant] ?? snap.plans_usual.diesel;
  const shown = plan === "B2" ? usual : plans;
  const unitIdx = Object.fromEntries(snap.units.map((u) => [u.id, u.color_index]));
  const s2 = weekShare(snap, variant, "B2");
  const s5 = weekShare(snap, variant, "B5");
  const nSeason = series?.policies.B5.date.length ?? 0;
  const max = season ? Math.max(nSeason - 1, 0) : 7;
  const dayLabels = [snap.farm.t0, ...snap.farm.lead_dates];
  const wd = Math.min(day, 7); // week-mode index, safe while a shared season link waits for the season series
  const seasonDate = series ? (series.policies.B5.date[Math.min(day, nSeason - 1)] ?? series.policies.B5.date[0]) : null;

  const Toggle = ({ value, label }: { value: PlanView; label: string }) => (
    <button
      type="button"
      onClick={() => setPlan(value)}
      aria-pressed={plan === value}
      className={`rounded-full px-2.5 py-0.5 text-[11px] ${plan === value ? "bg-ink text-page" : "text-ink2 hover:text-ink"} ${ur ? "urdu leading-normal" : ""}`}
    >
      {label}
    </button>
  );

  return (
    <div
      className="pointer-events-auto rounded-2xl border border-white/10 bg-page/85 p-3 backdrop-blur-md"
      onKeyDown={(e) => {
        if (e.key === " " && (e.target as HTMLElement).tagName !== "BUTTON") {
          e.preventDefault();
          setPlaying(!playing);
        }
      }}
    >
      <div className={`mb-2 flex flex-wrap items-center gap-2 ${ur ? "flex-row-reverse" : ""}`}>
        <button
          type="button"
          onClick={() => setPlaying(!playing)}
          className="rounded-full border border-white/15 px-3 py-1 text-[11.5px] font-semibold hover:bg-white/5 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          aria-label={playing ? t("pause", lang) : t("play", lang)}
        >
          {playing ? "❚❚" : "▶"} <span className={ur ? "urdu" : ""}>{playing ? t("pause", lang) : t("play", lang)}</span>
        </button>
        <div className="flex rounded-full border border-white/10 bg-surface p-0.5">
          {[false, true].map((s) => (
            <button
              key={String(s)}
              type="button"
              aria-pressed={season === s}
              onClick={() => {
                ui.setSeason(s);
                setDay(s ? Math.max(nSeason - 30, 0) : 3);
                setPlaying(false);
              }}
              className={`rounded-full px-2.5 py-0.5 text-[11px] ${season === s ? "bg-ink text-page" : "text-ink2 hover:text-ink"} ${ur ? "urdu leading-normal" : ""}`}
            >
              {s ? t("season", lang) : t("week", lang)}
            </button>
          ))}
        </div>
        {!compare && (
          <div className="flex rounded-full border border-white/10 bg-surface p-0.5">
            {!season && <Toggle value="B0" label={t("if_unirrigated", lang)} />}
            <Toggle value="B2" label={t("usual_practice", lang)} />
            <Toggle value="B5" label={t("evenfield", lang)} />
          </div>
        )}
        <span className="flex-1" />
        <span className={`text-[11px] text-ink2 ${ur ? "urdu" : ""}`}>
          {season ? (seasonDate ? `${dateLabel(seasonDate, lang)} · ${snap.season.season}` : "…") : `${dayLabel(dayLabels[wd], lang)} · ${dayLabels[wd]}`}
        </span>
      </div>
      <input
        type="range"
        className="scrubber w-full"
        min={0}
        max={max}
        step={1}
        value={Math.min(day, max)}
        onChange={(e) => {
          setPlaying(false);
          setDay(Number(e.target.value));
        }}
        aria-label={season ? t("season_day", lang) : t("forecast", lang)}
        aria-valuetext={season ? (seasonDate ?? "") : dayLabels[wd]}
        dir="ltr"
      />
      {!season ? (
        <div className="mt-2 grid grid-cols-8 gap-1" dir="ltr">
          {dayLabels.map((iso, i) => {
            const acts = actionsOnDay(shown.actions, i);
            return (
              <button
                key={iso}
                type="button"
                onClick={() => setDay(i)}
                onMouseEnter={() => ui.setHoverDay(i)}
                onMouseLeave={() => ui.setHoverDay(null)}
                className={`rounded-lg px-1 py-1 text-left transition ${i === day ? "bg-white/10" : "hover:bg-white/5"}`}
                aria-label={`${dayLabel(iso, lang)}: ${t("usual_practice", lang)} ${i ? fmt.prob(s2[i - 1]) : "–"}, ${t("evenfield", lang)} ${i ? fmt.prob(s5[i - 1]) : "–"}`}
              >
                <div className={`text-[10.5px] ${i === day ? "text-ink" : "text-ink2"} ${ur ? "urdu leading-tight" : ""}`}>
                  {i === 0 ? t("today", lang) : dayLabel(iso, lang)}
                </div>
                {i > 0 ? (
                  <div className="mt-1 space-y-[3px]">
                    {[
                      [s2[i - 1], "#b3b3b3"],
                      [s5[i - 1], "#5cc98b"],
                    ].map(([v, c], k) => (
                      <div key={k} className="h-[4px] w-full rounded-full bg-white/10">
                        <div className="h-full rounded-full" style={{ width: `${Math.round(100 * (v as number))}%`, background: c as string }} />
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="mt-1 h-[11px] text-[9px] text-ink2">{t("current_state", lang)}</div>
                )}
                <div className="mt-1 flex h-3 items-center gap-0.5">
                  {acts.slice(0, 5).map((a, k) => (
                    <svg key={k} width="8" height="11" viewBox="0 0 8 11" aria-hidden>
                      <path d="M4 0 C4 0 0 5 0 7.2 A4 3.8 0 0 0 8 7.2 C8 5 4 0 4 0 Z" fill={a.source === "canal" ? "#7ad7c7" : UNIT_COLORS[unitIdx[a.unit_id] % 4]} />
                    </svg>
                  ))}
                </div>
              </button>
            );
          })}
        </div>
      ) : (
        series && (
          <svg viewBox={`0 0 ${nSeason} 24`} preserveAspectRatio="none" className="mt-2 h-8 w-full" direction="ltr" aria-hidden>
            {series.policies.B2.share_stressed.map((v, i) => (
              <rect key={`a${i}`} x={i} y={12 - v * 11} width={0.9} height={v * 11} fill="#b3b3b3" opacity={0.6} />
            ))}
            {series.policies.B5.share_stressed.map((v, i) => (
              <rect key={`b${i}`} x={i} y={12} width={0.9} height={v * 11} fill="#5cc98b" opacity={0.85} />
            ))}
            {series.policies[plan === "B2" ? "B2" : "B5"].water_m3.map((v, i) =>
              v > 0 ? <rect key={`w${i}`} x={i} y={22} width={0.9} height={2} fill={WATER} /> : null,
            )}
            <rect x={day} y={0} width={1} height={24} fill="#efefef" />
          </svg>
        )
      )}
      <div className={`mt-1 flex gap-3 text-[10px] text-ink2 ${ur ? "flex-row-reverse urdu" : ""}`}>
        <span className="flex items-center gap-1"><span className="inline-block h-1 w-3 rounded-full" style={{ background: "#b3b3b3" }} />{t("usual_practice", lang)}</span>
        <span className="flex items-center gap-1"><span className="inline-block h-1 w-3 rounded-full" style={{ background: "#5cc98b" }} />{t("evenfield", lang)}</span>
        <span>{season ? t("stress_share_season", lang) : t("chance_stress", lang)}</span>
        <span className="flex items-center gap-1">
          <svg width="8" height="11" viewBox="0 0 8 11" aria-hidden><path d="M4 0 C4 0 0 5 0 7.2 A4 3.8 0 0 0 8 7.2 C8 5 4 0 4 0 Z" fill={WATER} /></svg>
          {t("irrigation_marker", lang)}
        </span>
      </div>
    </div>
  );
}
