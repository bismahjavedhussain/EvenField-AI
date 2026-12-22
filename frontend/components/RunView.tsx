"use client";

// A farm the model has not run on yet: what it is, and (with the EvenField server) running the model on it for an
// issue date. The stages report as they finish; when the run is done the dashboard opens on the farm's results.
import { Check } from "lucide-react";
import { useEffect, useState } from "react";
import { farmName } from "./TopBar";
import { getJob, isLive, runFarm, type FarmJob } from "@/lib/data";
import { useCatalogue } from "@/lib/data-context";
import { dateLabel, fmt } from "@/lib/format";
import { localName, t, type Key } from "@/lib/i18n";
import { useUi } from "@/lib/store";

const STAGES = ["data", "phenology", "units", "season", "week", "export"] as const;

export default function RunView() {
  const { farm, refreshFarms } = useCatalogue();
  const { lang, setDate } = useUi();
  const ur = lang === "ur";
  // the latest week the model can plan for this farm, changeable within its season
  const [pick, setPick] = useState(farm.season?.[1] ?? "");
  const [job, setJob] = useState<FarmJob | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (!job || job.status === "done" || job.status === "failed") return;
    const id = window.setInterval(async () => {
      try {
        const j = await getJob(job.job_id);
        setJob(j);
        if (j.status === "done") {
          await refreshFarms();
          setDate(j.dates[0] ?? null);
        }
      } catch (e) {
        setErr(e instanceof Error ? e.message : String(e));
      }
    }, 1500);
    return () => window.clearInterval(id);
  }, [job, refreshFarms, setDate]);
  const running = job && (job.status === "queued" || job.status === "running");
  const reached = job ? (job.status === "done" ? STAGES.length : Math.max(0, STAGES.indexOf(job.stage as (typeof STAGES)[number]))) : -1;
  const district = ur && farm.district_ur ? farm.district_ur : localName(farm.district, lang);
  return (
    <main className="min-h-0 flex-1 overflow-y-auto px-14 pt-10 pb-8">
      <div className="mx-auto w-full max-w-[720px]">
        <h1 className={`text-display text-ink ${ur ? "urdu" : ""}`}>{farmName(farm, lang)}</h1>
        <p className={`mt-3 text-body text-muted ${ur ? "urdu" : ""}`}>{t("farm_line", lang, { district, acres: fmt.one(farm.acres) })}</p>
        <p className={`mt-6 text-body text-ink ${ur ? "urdu" : ""}`}>{t("run_lead", lang)}</p>
        {isLive ? (
          <div className="mt-6">
            <label className={`block text-label text-ink ${ur ? "urdu" : ""}`} htmlFor="run-date">
              {t("run_date", lang)}
            </label>
            <div className="mt-2 flex items-center gap-3">
              <input
                id="run-date"
                type="date"
                min={farm.season?.[0]}
                max={farm.season?.[1]}
                value={pick}
                onChange={(e) => setPick(e.target.value)}
                className="h-10 w-48 rounded-control bg-fill px-3 text-label text-ink"
              />
              <button
                type="button"
                data-shot="run-model"
                disabled={!pick || Boolean(running)}
                onClick={async () => {
                  setErr(null);
                  try {
                    setJob(await runFarm(farm.id, [pick]));
                  } catch (e) {
                    setErr(e instanceof Error ? e.message : String(e));
                  }
                }}
                className="h-10 rounded-pill bg-ink px-5 text-label font-semibold text-page transition-opacity hover:opacity-90 disabled:opacity-40"
              >
                <span className={ur ? "urdu leading-none" : ""}>{t("run_model", lang)}</span>
              </button>
            </div>
            {farm.season && <p className={`mt-2 text-caption text-muted ${ur ? "urdu" : ""}`}>{t("run_window", lang, { from: dateLabel(farm.season[0], lang), to: dateLabel(farm.season[1], lang) })}</p>}
            {job && (
              <ol className="mt-8 flex flex-col gap-3" aria-live="polite">
                {STAGES.map((s, i) => (
                  <li key={s} className="flex items-center gap-3">
                    <span className="grid size-6 shrink-0 place-items-center rounded-pill bg-fill text-ink">
                      {i < reached ? <Check size={14} strokeWidth={2.5} /> : i === reached && running ? <span className="size-2 rounded-pill bg-water" /> : null}
                    </span>
                    <span className={`text-label ${i <= reached ? "text-ink" : "text-muted"} ${ur ? "urdu" : ""}`}>{t(`stage_${s}` as Key, lang)}</span>
                  </li>
                ))}
              </ol>
            )}
            {job?.log.length ? <p className="mt-4 text-caption text-muted">{job.log.at(-1)}</p> : null}
            {(err || job?.error) && <p className="mt-4 text-label text-ink">{err ?? job?.error}</p>}
          </div>
        ) : (
          <p className={`mt-6 text-label text-muted ${ur ? "urdu" : ""}`}>{t("run_needs_server", lang)}</p>
        )}
      </div>
    </main>
  );
}
