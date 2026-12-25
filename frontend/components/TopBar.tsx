"use client";

// The top bar: the wordmark, the farm switcher (its details in a popover, instead of a meta string), the tab bar in the
// centre, a quiet data-freshness indicator, and the language switch.
import { ChevronDown } from "lucide-react";
import { useRef, useState } from "react";
import { Popover } from "./ui/Overlay";
import Segmented from "./ui/Segmented";
import { useData } from "@/lib/data-context";
import { dateLabel, fmt, timeLabel, whenLong } from "@/lib/format";
import { localName, t, type Key } from "@/lib/i18n";
import { TABS, useUi, type Tab } from "@/lib/store";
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

export default function TopBar() {
  const { snap } = useData();
  const { lang, setLang, tab, setTab } = useUi();
  const ur = lang === "ur";
  return (
    <header className="relative z-30 grid h-16 shrink-0 grid-cols-[1fr_auto_1fr] items-center gap-6 px-14">
      <div className="flex min-w-0 items-center gap-6">
        <span className="flex items-center gap-2 text-title text-ink" dir="ltr" lang="en">
          <Mark />
          EvenField
        </span>
        <FarmSwitcher />
      </div>
      <Segmented<Tab>
        role="tablist"
        label={t("tabs_label", lang)}
        value={tab}
        onChange={setTab}
        controls={(v) => `panel-${v}`}
        options={TABS.map((v) => ({ value: v, label: t(`tab_${v}` as Key, lang), urdu: ur }))}
      />
      <div className="flex items-center justify-end gap-4">
        <Freshness />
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
      </div>
    </header>
  );
}

function FarmSwitcher() {
  const { snap } = useData();
  const { lang } = useUi();
  const ur = lang === "ur";
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLButtonElement | null>(null);
  const f = snap.farm;
  const rows: [string, string][] = [
    [t("district", lang), localName(f.district, lang)],
    [t("crop", lang), localName(f.crop, lang)],
    [t("area", lang), `${fmt.one(f.acres)} ${t("acres", lang)}`],
    [t("units_label", lang), String(snap.units.length)],
    [t("plan_issued", lang), `${dateLabel(f.issued, lang)}, ${timeLabel(f.issued)}`],
  ];
  return (
    <>
      <button
        ref={ref}
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex h-8 min-w-0 items-center gap-2 rounded-control px-2 text-label font-semibold text-ink transition-colors hover:bg-fill"
      >
        <span className={`truncate ${ur ? "urdu leading-none" : ""}`}>{localName(f.name, lang)}</span>
        <ChevronDown size={14} strokeWidth={2.25} className="shrink-0 text-muted" />
      </button>
      <Popover open={open} onClose={() => setOpen(false)} anchor={ref} label={t("farm_details", lang)} width={300}>
        <dl className="flex flex-col">
          {rows.map(([k, v]) => (
            <div key={k} className="flex items-baseline justify-between gap-4 border-b border-hairline py-2 first:pt-0 last:border-b-0 last:pb-0">
              <dt className={`text-label text-muted ${ur ? "urdu" : ""}`}>{k}</dt>
              <dd className={`text-label font-semibold text-ink ${ur ? "urdu" : ""}`}>{v}</dd>
            </div>
          ))}
        </dl>
      </Popover>
    </>
  );
}

function Freshness() {
  const { snap } = useData();
  const { lang } = useUi();
  const ur = lang === "ur";
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLButtonElement | null>(null);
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
        <span className={ur ? "urdu leading-none" : ""}>{t("data_fresh", lang, { date: dateLabel(snap.farm.issued, lang) })}</span>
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
