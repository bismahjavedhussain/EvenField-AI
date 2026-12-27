"use client";

// Two sheets asked for by the QA review of 25 Dec 2026: "About this data" (what the page shows, the comparison, the
// data and their licences, the model, the assumptions, the limits, when the farm's figures were exported), and a
// one-page report of the farm that prints or saves as a PDF. Every number comes from the farm's snapshot.
import { Printer } from "lucide-react";
import { useRef } from "react";
import { isFieldOutlineFarm } from "./FarmFacts";
import { useOptionalData } from "@/lib/data-context";
import { cropWords } from "@/lib/crop";
import { dateYear, fmt, whenDay, whenFull } from "@/lib/format";
import { beforeLabel } from "@/lib/freshness";
import { localName, t, type Key } from "@/lib/i18n";
import { useUi } from "@/lib/store";

export function About() {
  const data = useOptionalData();
  const { lang } = useUi();
  if (!data) return null;
  const { snap } = data;
  const ur = lang === "ur";
  const sections: [Key, Key][] = [
    ["about_what_t", "about_what"],
    ["about_compare_t", "about_compare"],
    ["about_data_t", "about_data"],
    ["about_model_t", "about_model"],
    ["about_assume_t", "about_assume"],
    ["about_limits_t", "about_limits"],
  ];
  return (
    <div className={`flex flex-col gap-6 ${ur ? "urdu" : ""}`} dir={ur ? "rtl" : "ltr"}>
      {sections.map(([h, p]) => (
        <section key={h}>
          <h3 className="text-label font-semibold text-ink">{t(h, lang)}</h3>
          <p className="mt-1 text-label text-muted">{t(p, lang)}</p>
        </section>
      ))}
      <p className="border-t border-hairline pt-4 text-caption text-muted">
        {t("about_update", lang, { date: dateYear(snap.generated.slice(0, 10), lang), sha: snap.git_sha.slice(0, 7) })}
      </p>
      <p className="text-caption text-muted" dir="ltr">
        {snap.attribution}
        {snap.farm.survey?.season
          ? ". Surveyed field: Ground Truthing Survey Data of Crop Type in Pakistan (Rabi 2022–Kharif 2023), Asian Development Bank, CC BY 4.0. Field outlines: the Fields of The World model (Taylor Geospatial, Microsoft AI for Good), CC BY 4.0"
          : isFieldOutlineFarm(snap)
            ? ". Field outlines: Fields of The World 2025 (Taylor Geospatial, Microsoft AI for Good), CC BY 4.0"
            : ""}
      </p>
    </div>
  );
}

/** Open the report in its own window with the page's own stylesheets (absolute URLs, light theme) and print it. */
function printReport(el: HTMLElement, title: string, lang: string) {
  const w = window.open("", "_blank");
  if (!w) return;
  const links = [...document.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"]')].map((l) => `<link rel="stylesheet" href="${l.href}">`).join("");
  const styles = [...document.querySelectorAll("style")].map((s) => s.outerHTML).join("");
  w.document.write(
    `<!doctype html><html lang="${lang}" dir="${lang === "ur" ? "rtl" : "ltr"}" data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">${links}${styles}<style>@page{margin:14mm}body{background:var(--page);padding:0;margin:0}</style></head><body>${el.outerHTML}</body></html>`,
  );
  w.document.close();
  w.document.title = title;
  w.addEventListener("load", () => {
    w.focus();
    w.print();
  });
}

export function Report() {
  const data = useOptionalData();
  const { lang } = useUi();
  const box = useRef<HTMLDivElement | null>(null);
  if (!data) return null;
  const { snap } = data;
  const ur = lang === "ur";
  const f = snap.farm;
  const cw = cropWords(snap, lang);
  const d = snap.derived;
  const b2 = d.vs.B2;
  const tot = snap.season.totals;
  const range = d.value_per_acre?.range;
  const plan = snap.plans[f.energy ?? "diesel"] ?? snap.plans.diesel;
  const acts = [...plan.actions].sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
  const name = ur && f.name_ur ? f.name_ur : localName(f.name, lang);
  const title = t("report_title", lang, { name, season: localName(f.season, lang) });
  const kind = f.kind === "pilot" || !f.kind ? t("pilot_about", lang) : t(isFieldOutlineFarm(snap) ? "sim_about_fields" : "sim_about", lang);
  const figures: [string, string, string][] = [
    [t("col_water", lang), fmt.int(tot.B5.water_m3.value), fmt.int(tot.B2.water_m3.value)],
    [t("col_cost", lang), fmt.int(tot.B5.energy_cost_pkr.value), fmt.int(tot.B2.energy_cost_pkr.value)],
    [t("col_diesel", lang), fmt.int(tot.B5.fuel_l.value), fmt.int(tot.B2.fuel_l.value)],
    [t("col_co2", lang), fmt.int(tot.B5.co2_kg.value), fmt.int(tot.B2.co2_kg.value)],
    [t("yield_secured", lang), fmt.pct(d.yield_secured.B5.value, 1), fmt.pct(d.yield_secured.B2.value, 1)],
  ];
  const cols = t("report_cols", lang).split("|");
  return (
    <div className="flex flex-col gap-4">
      <button
        type="button"
        data-shot="print-report"
        onClick={() => box.current && printReport(box.current, title, lang)}
        className="flex h-9 items-center gap-2 self-start rounded-pill bg-ink px-4 text-label font-semibold text-page transition-opacity hover:opacity-90"
      >
        <Printer size={14} strokeWidth={2.25} aria-hidden />
        <span className={ur ? "urdu leading-none" : ""}>{t("report_print", lang)}</span>
      </button>
      <div ref={box} className={`flex flex-col gap-4 bg-surface p-1 text-ink ${ur ? "urdu" : ""}`} dir={ur ? "rtl" : "ltr"}>
        <header>
          <h2 className="text-title">{title}</h2>
          <p className="text-label text-muted">
            {t("farm_line", lang, { district: ur && f.district_ur ? f.district_ur : localName(f.district, lang), acres: fmt.one(f.acres) })}, {cw.Crop}. {t("plan_issued", lang)}: {whenFull(f.issued, lang)}.
          </p>
          <p className="mt-2 text-caption text-muted">
            {t("replay_about", lang)} {kind}
            {f.water === "rain-fed" ? ` ${t("rainfed_about", lang)}` : ""}
            {f.outside ? ` ${t("outside_about", lang)}` : ""}
          </p>
        </header>
        <section>
          <h3 className="text-label font-semibold">{t("report_figures", lang)}</h3>
          <table className="mt-2 w-full text-label">
            <thead className="text-muted">
              <tr>
                <th className="py-1 text-start font-semibold" />
                <th className="py-1 text-end font-semibold">EvenField</th>
                <th className="py-1 text-end font-semibold">{t("flooding_title", lang)}</th>
              </tr>
            </thead>
            <tbody>
              {figures.map(([k, a, b]) => (
                <tr key={k} className="border-t border-hairline">
                  <td className="py-1 text-start">{k}</td>
                  <td className="py-1 text-end font-semibold tabular-nums" dir="ltr">
                    {a}
                  </td>
                  <td className="py-1 text-end tabular-nums" dir="ltr">
                    {b}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-label">
            <span className="font-semibold">{t("value_per_acre", lang)}: </span>
            <span dir="ltr">
              {fmt.pkr(b2.value_pkr_per_acre.value)}
              {range ? ` (${fmt.pkr(range.min.value)}–${fmt.int(range.max.value)})` : ""}
            </span>{" "}
            <span className="text-muted">{t(b2.value_pkr_per_acre.value >= 0 ? "value_ahead" : "value_behind", lang, cw)}</span>
          </p>
        </section>
        <section>
          <h3 className="text-label font-semibold">{t("report_plan", lang)}</h3>
          <table className="mt-2 w-full text-label">
            <thead className="text-muted">
              <tr>
                {cols.map((c, j) => (
                  <th key={c} className={`py-1 font-semibold ${j > 2 ? "text-end" : "text-start"}`}>
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {acts.map((a, i) => (
                <tr key={i} className="border-t border-hairline">
                  <td className="py-1 font-semibold">{a.unit_id}</td>
                  <td className="py-1">{whenDay(a.start, lang)}</td>
                  <td className="py-1">{whenDay(a.end, lang)}</td>
                  <td className="py-1 text-end tabular-nums" dir="ltr">
                    {fmt.num(a.hours_per_killa, 1)}
                  </td>
                  <td className="py-1 text-end tabular-nums" dir="ltr">
                    {fmt.int(a.gross_mm)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="text-caption text-muted">
          <p>
            {t("s2_view", lang)}: {snap.imagery?.date ? `${dateYear(snap.imagery.date, lang)} (${beforeLabel(snap.imagery.date, f.t0, lang)})` : "–"}.{" "}
            {t("s1_pass", lang)}: {snap.sar.date ? `${dateYear(snap.sar.date, lang)} (${beforeLabel(snap.sar.date, f.t0, lang)})` : "–"}.
          </p>
          <p className="mt-1">{t("report_footer", lang)}</p>
          <p className="mt-1" dir="ltr">
            {snap.attribution}
          </p>
        </section>
      </div>
    </div>
  );
}
