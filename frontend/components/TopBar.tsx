"use client";

// The top bar: the wordmark, the farm switcher (every farm the model can run on, and adding one), the issue date of
// the week plan, the tab bar in the centre, a quiet data-freshness indicator, the language switch and the theme switch.
import { CalendarDays, ChevronDown, Moon, Plus, Sun } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Popover } from "./ui/Overlay";
import Segmented from "./ui/Segmented";
import { getJob, isLive, runFarm, type FarmEntry, type FarmJob } from "@/lib/data";
import { useCatalogue, useOptionalData } from "@/lib/data-context";
import { dateLabel, fmt, whenLong } from "@/lib/format";
import { localName, t, type Key } from "@/lib/i18n";
import { TABS, useUi, type Tab } from "@/lib/store";
import { chooseTheme, useTheme } from "@/lib/theme";
import type { Lang } from "@/lib/types";

/** The wordmark's glyph: a killa grid, one killa taking water. */
function Mark() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden>
      <rect x="1" y="1" width="7" height="7" rx="1.5" className="fill-ink" />
      <rect x="10" y="1" width="7" height="7" rx="1.5" className="fill-water" />
      <rect x="1" y="10" width="7" height="7" rx="1.5" className="fill-ink" />
      <rect x="10" y="10" width="7" height="7" rx="1.5" className="fill-ink" />
    </svg>
  );
}

/** A farm's name in the interface's language. */
export function farmName(f: Pick<FarmEntry, "name" | "name_ur">, lang: Lang): string {
  return lang === "ur" && f.name_ur ? f.name_ur : localName(f.name, lang);
}

export default function TopBar() {
  const { lang, setLang, tab, setTab } = useUi();
  const data = useOptionalData();
  const ur = lang === "ur";
  return (
    <header className="relative z-30 grid h-16 shrink-0 grid-cols-[1fr_auto_1fr] items-center gap-6 px-14">
      <div className="flex min-w-0 items-center gap-4">
        <span className="flex shrink-0 items-center gap-2 text-title text-ink" dir="ltr" lang="en">
          <Mark />
          EvenField
        </span>
        <FarmSwitcher />
        <DatePicker />
      </div>
      {data ? (
        <Segmented<Tab>
          role="tablist"
          label={t("tabs_label", lang)}
          value={tab}
          onChange={setTab}
          controls={(v) => `panel-${v}`}
          options={TABS.map((v) => ({ value: v, label: t(`tab_${v}` as Key, lang), urdu: ur }))}
        />
      ) : (
        <span />
      )}
      <div className="flex items-center justify-end gap-4">
        {data && <Freshness />}
        <Segmented<Lang>
          label={t("language", lang)}
          value={lang}
          onChange={setLang}
          size="sm"
          options={[
            { value: "en", label: "EN" },
            { value: "ur", label: "اردو", urdu: true },
          ]}
        />
        <ThemeSwitch lang={lang} />
      </div>
    </header>
  );
}

/** Light or dark, beside the language switch: it shows the theme it leads to (a moon in light, a sun in dark), and the
 * choice is remembered in this browser (lib/theme.ts). Until the viewer picks one, the page follows the system. */
function ThemeSwitch({ lang }: { lang: Lang }) {
  const next = useTheme() === "dark" ? "light" : "dark";
  const label = t(next === "dark" ? "theme_to_dark" : "theme_to_light", lang);
  return (
    <button
      type="button"
      data-shot="theme-toggle"
      onClick={() => chooseTheme(next)}
      aria-label={label}
      title={label}
      className="grid size-8 shrink-0 place-items-center rounded-control bg-fill text-ink transition-colors hover:bg-hairline"
    >
      {next === "dark" ? <Moon size={16} strokeWidth={2} aria-hidden /> : <Sun size={16} strokeWidth={2} aria-hidden />}
    </button>
  );
}

function statusLabel(f: FarmEntry, lang: Lang): string {
  if (f.running) return t("farm_running", lang);
  if (f.status === "ready") return f.dates.length === 1 ? t("farm_ready_one", lang) : t("farm_ready", lang, { n: f.dates.length });
  return t("farm_not_run", lang);
}

/** The farm's name in the top bar: a demonstration farm by its district (the list gives the full name). */
function farmShort(f: FarmEntry, lang: Lang): string {
  if (f.kind !== "demo") return farmName(f, lang);
  return lang === "ur" && f.district_ur ? f.district_ur : localName(f.district, lang);
}

function FarmSwitcher() {
  const { farms, farm } = useCatalogue();
  const { lang, setFarmId, setSheet } = useUi();
  const ur = lang === "ur";
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLButtonElement | null>(null);
  return (
    <>
      <button
        ref={ref}
        type="button"
        aria-expanded={open}
        aria-label={`${t("farms_title", lang)}: ${farmName(farm, lang)}`}
        title={farmName(farm, lang)}
        data-shot="farm-switcher"
        onClick={() => setOpen((v) => !v)}
        className="flex h-8 min-w-0 items-center gap-2 rounded-control px-2 text-label font-semibold text-ink transition-colors hover:bg-fill"
      >
        <span className={`truncate ${ur ? "urdu leading-none" : ""}`}>{farmShort(farm, lang)}</span>
        <ChevronDown size={14} strokeWidth={2.25} className="shrink-0 text-muted" />
      </button>
      <Popover open={open} onClose={() => setOpen(false)} anchor={ref} label={t("farms_title", lang)} width={420}>
        <div className="-m-2 flex max-h-[60vh] flex-col overflow-y-auto">
          {farms.map((f) => {
            const on = f.id === farm.id;
            return (
              <button
                key={f.id}
                type="button"
                aria-current={on}
                onClick={() => {
                  setOpen(false);
                  if (!on) setFarmId(f.id);
                }}
                className={`flex w-full items-center justify-between gap-4 rounded-chip px-3 py-2 text-start transition-colors hover:bg-fill ${on ? "bg-fill" : ""}`}
              >
                <span className="min-w-0">
                  <span className={`block truncate text-label font-semibold text-ink ${ur ? "urdu" : ""}`}>{farmName(f, lang)}</span>
                  <span className={`block text-caption text-muted ${ur ? "urdu" : ""}`}>
                    {t("farm_line", lang, { district: ur && f.district_ur ? f.district_ur : localName(f.district, lang), acres: fmt.one(f.acres) })}
                  </span>
                </span>
                <span className={`shrink-0 text-caption ${f.status === "ready" ? "text-muted" : "text-ink"} ${ur ? "urdu" : ""}`}>{statusLabel(f, lang)}</span>
              </button>
            );
          })}
        </div>
        {isLive && (
          <button
            type="button"
            data-shot="add-farm"
            onClick={() => {
              setOpen(false);
              setSheet("add-farm");
            }}
            className="mt-3 flex h-9 w-full items-center justify-center gap-2 rounded-pill bg-fill text-label font-semibold text-ink transition-colors hover:bg-hairline"
          >
            <Plus size={14} strokeWidth={2.5} />
            <span className={ur ? "urdu leading-none" : ""}>{t("add_farm", lang)}</span>
          </button>
        )}
      </Popover>
    </>
  );
}

/** The issue date of the week plan: the dates already planned, and (live) planning another week. */
function DatePicker() {
  const { farm, date, refreshFarms } = useCatalogue();
  const { lang, setDate } = useUi();
  const ur = lang === "ur";
  const [open, setOpen] = useState(false);
  const [pick, setPick] = useState("");
  const [job, setJob] = useState<FarmJob | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const ref = useRef<HTMLButtonElement | null>(null);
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
  if (!date) return null;
  const running = job && (job.status === "queued" || job.status === "running");
  return (
    <>
      <button
        ref={ref}
        type="button"
        aria-expanded={open}
        data-shot="date-picker"
        onClick={() => setOpen((v) => !v)}
        className="flex h-8 shrink-0 items-center gap-2 rounded-control px-2 text-label text-muted transition-colors hover:bg-fill hover:text-ink"
      >
        <CalendarDays size={14} strokeWidth={2} className="shrink-0" />
        <span className={ur ? "urdu leading-none" : ""}>{t("week_from", lang, { date: dateLabel(date, lang) })}</span>
      </button>
      <Popover open={open} onClose={() => setOpen(false)} anchor={ref} label={t("dates_title", lang)} width={320}>
        <p className={`text-label text-muted ${ur ? "urdu" : ""}`}>{t("dates_lead", lang)}</p>
        <div className="mt-3 flex flex-wrap gap-2" dir="ltr">
          {farm.dates.map((d) => (
            <button
              key={d}
              type="button"
              aria-pressed={d === date}
              onClick={() => {
                setOpen(false);
                setDate(d);
              }}
              className={`h-8 rounded-pill px-3 text-label tabular-nums transition-colors ${d === date ? "bg-ink font-semibold text-page" : "bg-fill text-ink hover:bg-hairline"}`}
            >
              {dateLabel(d, lang)}
            </button>
          ))}
        </div>
        {isLive && farm.kind !== "pilot" && farm.season && (
          <div className="mt-4 border-t border-hairline pt-4">
            <label className={`block text-label text-ink ${ur ? "urdu" : ""}`} htmlFor="plan-date">
              {t("plan_another", lang)}
            </label>
            <div className="mt-2 flex items-center gap-2">
              <input
                id="plan-date"
                type="date"
                min={farm.season[0]}
                max={farm.season[1]}
                value={pick}
                onChange={(e) => setPick(e.target.value)}
                className="h-9 min-w-0 flex-1 rounded-control bg-fill px-3 text-label text-ink"
              />
              <button
                type="button"
                disabled={!pick || Boolean(running)}
                onClick={async () => {
                  setErr(null);
                  try {
                    setJob(await runFarm(farm.id, [pick]));
                  } catch (e) {
                    setErr(e instanceof Error ? e.message : String(e));
                  }
                }}
                className="h-9 shrink-0 rounded-pill bg-ink px-4 text-label font-semibold text-page transition-opacity hover:opacity-90 disabled:opacity-40"
              >
                <span className={ur ? "urdu leading-none" : ""}>{t("plan_week", lang)}</span>
              </button>
            </div>
            {running && <p className={`mt-2 text-caption text-muted ${ur ? "urdu" : ""}`}>{t("planning_now", lang)}</p>}
            {(err || job?.error) && <p className="mt-2 text-caption text-ink">{err ?? job?.error}</p>}
          </div>
        )}
      </Popover>
    </>
  );
}

function Freshness() {
  const data = useOptionalData();
  const { lang } = useUi();
  const ur = lang === "ur";
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLButtonElement | null>(null);
  if (!data) return null;
  const { snap } = data;
  const rows: [string, string][] = [
    [t("s1_pass", lang), snap.sar.date ? dateLabel(snap.sar.date, lang) : "–"],
    [t("s2_view", lang), snap.imagery?.date ? dateLabel(snap.imagery.date, lang) : "–"],
    [t("forecast_issued", lang), whenLong(snap.farm.issued, lang)],
  ];
  return (
    <>
      <button
        ref={ref}
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex h-8 items-center gap-2 rounded-control px-2 text-label text-muted transition-colors hover:bg-fill hover:text-ink"
      >
        <span className="size-1.5 rounded-pill bg-water" aria-hidden />
        <span className={ur ? "urdu leading-none" : ""}>{t("data_fresh", lang, { date: dateLabel(snap.imagery?.date ?? snap.farm.t0, lang) })}</span>
      </button>
      <Popover open={open} onClose={() => setOpen(false)} anchor={ref} label={t("freshness", lang)} width={320} align="end">
        <dl className="flex flex-col">
          {rows.map(([k, v]) => (
            <div key={k} className="flex items-baseline justify-between gap-4 border-b border-hairline py-2 first:pt-0">
              <dt className={`text-label text-muted ${ur ? "urdu" : ""}`}>{k}</dt>
              <dd className="shrink-0 text-label font-semibold text-ink">{v}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-caption text-muted">{[snap.attribution, snap.imagery?.attribution].filter(Boolean).join(". ")}</p>
      </Popover>
    </>
  );
}
