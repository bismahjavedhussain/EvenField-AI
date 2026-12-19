"use client";

import { dayLabel, fmt } from "@/lib/format";
import type { Lang, Scenario } from "@/lib/types";

const TEXT = {
  en: { none: "If un-irrigated", pres: "Following EvenField", today: "Today", risk: "field-mean chance of stress", play: "Play", pause: "Pause" },
  ur: { none: "اگر پانی نہ دیا", pres: "ایون فیلڈ مشورے پر عمل", today: "آج", risk: "کھیت میں پانی کی کمی کا اوسط امکان", play: "چلائیں", pause: "روکیں" },
};

export default function TimeScrubber({
  lead,
  setLead,
  scenario,
  setScenario,
  playing,
  setPlaying,
  t0,
  dates,
  risk,
  hasPrescription,
  lang,
}: {
  lead: number;
  setLead: (n: number) => void;
  scenario: Scenario;
  setScenario: (s: Scenario) => void;
  playing: boolean;
  setPlaying: (b: boolean) => void;
  t0: string;
  dates: string[];
  risk: number[]; // per lead 0..7 field-mean P(stress) under the active scenario (NaN for today)
  hasPrescription: boolean;
  lang: Lang;
}) {
  const t = TEXT[lang];
  const labels = [t0, ...dates];
  return (
    <div className="pointer-events-auto w-full rounded-2xl border border-white/10 bg-page/80 p-4 backdrop-blur-md">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="flex rounded-full border border-white/10 bg-surface p-0.5 text-[12px]">
          {(["no_irrigation", "prescription"] as Scenario[]).map((s) => (
            <button
              key={s}
              type="button"
              disabled={s === "prescription" && !hasPrescription}
              onClick={() => setScenario(s)}
              className={`rounded-full px-3 py-1.5 transition ${
                scenario === s ? "bg-ink text-page" : "text-ink2 hover:text-ink disabled:opacity-40"
              } ${lang === "ur" ? "urdu leading-normal" : ""}`}
            >
              {s === "no_irrigation" ? t.none : t.pres}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => setPlaying(!playing)}
          className="ml-auto rounded-full border border-white/15 px-3 py-1.5 text-[12px] text-ink hover:bg-white/5"
          aria-label={playing ? t.pause : t.play}
        >
          {playing ? "❚❚" : "▶"} <span className={lang === "ur" ? "urdu" : ""}>{playing ? t.pause : t.play}</span>
        </button>
      </div>
      <input
        type="range"
        min={0}
        max={labels.length - 1}
        step={1}
        value={lead}
        onChange={(e) => {
          setPlaying(false);
          setLead(Number(e.target.value));
        }}
        className="scrubber w-full"
        aria-label="forecast day"
      />
      <div className="mt-2 grid text-center text-[10.5px] text-ink2" style={{ gridTemplateColumns: `repeat(${labels.length}, minmax(0, 1fr))` }}>
        {labels.map((d, i) => (
          <button
            key={d}
            type="button"
            onClick={() => {
              setPlaying(false);
              setLead(i);
            }}
            className={`flex flex-col items-center gap-1 rounded-md py-1 ${i === lead ? "text-ink" : "hover:text-ink"}`}
          >
            <span className={lang === "ur" ? "urdu leading-tight" : ""}>{i === 0 ? t.today : dayLabel(d, lang)}</span>
            <span className="tabular text-[10px]">{i === 0 || !Number.isFinite(risk[i]) ? "·" : fmt.pct(risk[i])}</span>
          </button>
        ))}
      </div>
      <p className={`mt-1 text-[10.5px] text-ink2 ${lang === "ur" ? "urdu text-right" : ""}`}>{t.risk}</p>
    </div>
  );
}
