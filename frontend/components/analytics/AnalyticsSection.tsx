"use client";

// Season analytics, loaded when scrolled into view: six charts, each with a data-table view, an ⓘ note, and a PNG
// download. Season water balance, cumulative savings, policy comparison, scenarios, sensitivity, and model
// performance in never-seen districts. All values come from the snapshot and the season series (registry-backed).
// Colour carries one meaning everywhere: EvenField and pumped water in the accent, usual practice as the light grey
// baseline, rain in teal, ET0 and the soil side in sand, the stress line in the stress ramp's orange.
import { useEffect } from "react";
import { ChartFrame, DayChart, HBars, Tornado } from "../charts/kit";
import Icon from "../ui/Icon";
import { CSS, POLICY_COLORS } from "@/lib/colors";
import { dateLabel, fmt } from "@/lib/format";
import { POLICY_LABEL, POLICY_SHORT, t } from "@/lib/i18n";
import { useUi } from "@/lib/state";
import type { KeyedValue, Lang, SeasonSeries, SnapshotV2 } from "@/lib/types";

const ORDER = ["B0", "B1", "B2", "F", "B3", "B4", "B5", "oracle"];
const TARGET_COLORS: Record<string, string> = { ssm: CSS.pumped, ndmi: CSS.free, dr: CSS.soil };

// span: "full" across the section, "two" columns, or one column
function Panel({ children, span = "one" }: { children: React.ReactNode; span?: "full" | "two" | "one" }) {
  const cls = span === "full" ? "lg:col-span-2 2xl:col-span-3" : span === "two" ? "lg:col-span-2" : "";
  return <div className={`panel min-w-0 p-4 ${cls}`}>{children}</div>;
}

function SubTitle({ children, ur }: { children: React.ReactNode; ur: boolean }) {
  return <p className={`mb-1 mt-2 text-caption text-ink-2 ${ur ? "urdu leading-tight" : ""}`}>{children}</p>;
}

function Empty({ text, lang }: { text: string; lang: Lang }) {
  return (
    <p className={`flex items-center gap-2 py-8 text-caption text-ink-3 ${lang === "ur" ? "urdu flex-row-reverse" : ""}`}>
      <Icon name="info" size={14} />
      {text}
    </p>
  );
}

export default function AnalyticsSection({
  snap,
  series,
  target,
  onTargetDone,
}: {
  snap: SnapshotV2;
  series: SeasonSeries | null;
  target: string | null;
  onTargetDone: () => void;
}) {
  const { lang, season, day } = useUi();
  const ur = lang === "ur";
  useEffect(() => {
    if (!target) return;
    const id = window.setTimeout(() => {
      const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      document.getElementById(target)?.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: target === "analytics" ? "start" : "center" });
      onTargetDone();
    }, 120);
    return () => window.clearTimeout(id);
  }, [target, onTargetDone]);

  const pl = (p: string) => POLICY_LABEL[p]?.[lang] ?? p;
  const ps = (p: string) => POLICY_SHORT[p]?.[lang] ?? p; // compact labels for the bar charts
  const s2 = series?.policies.B2;
  const s5 = series?.policies.B5;
  const dates = s5?.date ?? [];
  const cursor = season ? day : null;
  const fx = (s: string) => dateLabel(s, lang);
  const tot = snap.season.totals;
  const val = snap.season.value;
  const NA = <Empty text={t("season_unavailable", lang)} lang={lang} />;

  // scenarios: each against its own usual-practice run, plus the main replay for reference
  const scen: { id: string; label: string; m: Record<string, KeyedValue | undefined> }[] = [
    {
      id: "main",
      label: ur ? "مرکزی جائزہ (ڈیزل)" : "Main replay (diesel)",
      m: {
        rupees_per_acre: val.rupees_per_acre,
        water_m3: val.water_m3,
        wheat_maunds_per_acre: val.wheat_maunds_per_acre,
        served_b5: tot.B5?.days_all_units_served,
        served_b2: tot.B2?.days_all_units_served,
      },
    },
    ...snap.scenarios.map((s) => ({
      id: s.id,
      label: `${s.id} · ${s.label[lang]}`,
      m: {
        rupees_per_acre: s.metrics["b5_vs_b2.rupees_per_acre"],
        water_m3: s.metrics["b5_vs_b2.water_m3"],
        wheat_maunds_per_acre: s.metrics["b5_vs_b2.wheat_maunds_per_acre"],
        served_b5: s.metrics["b5_days_all_units_served"],
        served_b2: s.metrics["b2_days_all_units_served"],
      },
    })),
  ];
  const scenShort = (id: string) => (id === "main" ? (ur ? "مرکزی" : "main") : id);

  const policyMetrics: { key: string; label: string; f: (v: number) => string }[] = [
    { key: "water_m3", label: ur ? "پانی (m³)" : "water applied (m³)", f: (v) => fmt.int(v) },
    { key: "energy_cost_pkr", label: ur ? "توانائی کا خرچ (روپے)" : "energy cost (Rs)", f: (v) => fmt.pkr(v) },
    { key: "wheat_loss_maunds_per_acre", label: ur ? "خطرے میں گندم (من فی ایکڑ)" : "wheat at risk (maunds/acre)", f: (v) => fmt.two(v) },
    { key: "stress_days", label: ur ? "کمی کے دن (پورا کھیت)" : "stress-days (whole field)", f: (v) => fmt.one(v) },
  ];

  const leads = ["1", "2", "3", "4", "5", "6", "7"];
  const tNames: Record<string, string> = ur
    ? { ssm: "سطحی نمی", ndmi: "پتوں کا پانی", dr: "جڑوں کی کمی" }
    : { ssm: "surface soil moisture", ndmi: "canopy water (NDMI)", dr: "root-zone depletion" };
  const VARIANTS: Record<string, { en: string; ur: string }> = {
    optical: { en: "optical only", ur: "صرف آپٹیکل" },
    optical_sar: { en: "optical + radar", ur: "آپٹیکل + ریڈار" },
    fusion_data: { en: "+ weather and soil", ur: "+ موسم اور مٹی" },
    pi_fusion: { en: "+ physics (deployed)", ur: "+ طبیعیات (استعمال شدہ)" },
    pi_fusion_clay: { en: "+ clay input", ur: "+ چکنی مٹی" },
    pi_fusion_noforecast: { en: "no weather forecast", ur: "موسمی پیشگوئی کے بغیر" },
  };
  const abl = Object.entries(snap.model.ablation);
  const sens = snap.sensitivity;
  const wells = series ? Object.entries(series.cost_by_well ?? {}) : [];

  return (
    <section aria-labelledby="analytics-title" className="mt-4">
      <div className={`mb-4 flex flex-wrap items-baseline gap-x-2 ${ur ? "flex-row-reverse" : ""}`}>
        <h2 id="analytics-title" className={`text-heading ${ur ? "urdu leading-snug" : ""}`}>
          {t("analytics_title", lang)}
        </h2>
        <span className={`text-caption text-ink-2 ${ur ? "urdu" : ""}`}>
          {snap.season.season}, {fmt.int(snap.season.n_days.value)} {ur ? "دن، روزانہ نیا منصوبہ" : "decision days, re-planned daily"}
        </span>
      </div>
      <div className="grid grid-flow-dense grid-cols-1 gap-4 lg:grid-cols-2 2xl:grid-cols-3">
        {/* 1. season water balance */}
        <Panel span="full">
          <ChartFrame
            id="chart-season-wb"
            lang={lang}
            download
            title={t("chart_season_wb", lang)}
            info={
              ur
                ? "پورے موسم میں کھیت کی اوسط نمی کی کمی: عام طریقہ اور ایون فیلڈ، ایک ہی ٹیوب ویل، اصل موسم اور سیٹلائٹ فصل کے ساتھ۔ نیچے دو قطاریں آبپاشی کے دن، اوپر بارش اور ET₀۔ بینڈ: ایون فیلڈ کے منصوبہ ساز کا اگلے دن کا 5 تا 95 فیصد اندازہ۔"
                : "Farm-average root-zone depletion through Rabi 2025-26 under usual practice and under EvenField, each simulated from the same starting state with the actual weather and satellite canopy. The band is EvenField's planner's 5–95 % range for the next day before irrigating. Lanes: irrigation days (shade = farm-average depth); top: rain and ET₀ bars (mm/day, one scale)."
            }
            legend={[
              { label: t("usual_practice", lang), color: CSS.baseline },
              { label: t("evenfield", lang), color: CSS.pumped },
              { label: t("raw_line", lang), color: CSS.threshold, dash: true },
              { label: t("rain", lang), color: CSS.free, kind: "box" },
              { label: "ET₀", color: CSS.soil, kind: "box" },
              { label: `${t("irrigation", lang)}: B2 / B5`, color: CSS.pumped, kind: "box" },
            ]}
            table={
              s2 && s5
                ? {
                    columns: ["date", "usual practice Dr (mm)", "EvenField Dr (mm)", "EvenField band p05", "EvenField band p95", "RAW (mm)", "rain (mm)", "ET0 (mm)", "irrigation usual (mm)", "irrigation EvenField (mm)"],
                    rows: dates.map((d, i) => [d, s2.dr_mean[i], s5.dr_mean[i], s5.band_lo[i] ?? "", s5.band_hi[i] ?? "", s5.raw_mean[i], s5.rain_mm[i], s5.et0_mm[i], s2.irrigation_mm[i], s5.irrigation_mm[i]]),
                  }
                : undefined
            }
          >
            {(ref) =>
              s2 && s5 ? (
                <DayChart
                  svgRef={ref}
                  lang={lang}
                  labels={dates}
                  fmtX={fx}
                  yLabel={t("depletion_mm", lang)}
                  height={240}
                  cursor={cursor}
                  lines={[
                    { label: t("usual_practice", lang), color: CSS.baseline, values: s2.dr_mean, width: 1.5 },
                    { label: t("evenfield", lang), color: CSS.pumped, values: s5.dr_mean, lo: s5.band_lo, hi: s5.band_hi },
                    { label: "RAW", color: CSS.threshold, values: s5.raw_mean, dash: true, width: 1.5 },
                  ]}
                  bars={[
                    { label: `${t("rain", lang)} (mm)`, color: CSS.free, values: s5.rain_mm, axis: "top" },
                    { label: "ET₀ (mm)", color: CSS.soil, values: s5.et0_mm, axis: "top" },
                    { label: `${t("irrigation", lang)} B2 (mm)`, color: CSS.baseline, values: s2.irrigation_mm, axis: "lane", short: "B2" },
                    { label: `${t("irrigation", lang)} B5 (mm)`, color: CSS.pumped, values: s5.irrigation_mm, axis: "lane", short: "B5" },
                  ]}
                />
              ) : (
                NA
              )
            }
          </ChartFrame>
        </Panel>

        {/* 2. cumulative savings */}
        <Panel span="two">
          <ChartFrame
            id="chart-savings"
            lang={lang}
            title={t("chart_savings", lang)}
            info={
              ur
                ? "موسم کے دوران مجموعی پانی، توانائی کا خرچ اور کاربن: عام طریقہ (سرمئی) اور ایون فیلڈ (نیلا)۔ بجلی کا خرچ 8 گھنٹے بجلی والے الگ جائزے (S08) سے ہے؛ سولر کا اضافی خرچ صفر ہے۔"
                : "Running totals through the season, usual practice (grey) against EvenField (blue): water applied, energy cost and CO₂. The grid lines come from the separate replay with 8 hours of grid supply a day (S08); a solar well has no marginal energy cost. Each panel has its own scale."
            }
            legend={[
              { label: t("usual_practice", lang), color: CSS.baseline },
              { label: t("evenfield", lang), color: CSS.pumped },
              ...(wells.some(([w]) => w === "grid") ? [{ label: ur ? "بجلی (S08)" : "grid well (S08)", color: CSS.baseline, dash: true }] : []),
            ]}
            table={
              s2 && s5
                ? {
                    columns: ["date", "water B2 (m³)", "water B5 (m³)", ...wells.flatMap(([w]) => [`${w} Rs B2`, `${w} Rs B5`]), "CO2 B2 (kg)", "CO2 B5 (kg)"],
                    rows: dates.map((d, i) => [d, s2.cum_water_m3[i], s5.cum_water_m3[i], ...wells.flatMap(([, v]) => [v.B2[i] ?? "", v.B5[i] ?? ""]), s2.cum_co2_kg[i], s5.cum_co2_kg[i]]),
                  }
                : undefined
            }
          >
            {(ref) =>
              s2 && s5 ? (
                <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-3">
                  <div className="min-w-0">
                    <SubTitle ur={ur}>{ur ? "پانی" : "water"}</SubTitle>
                    <DayChart
                      svgRef={ref}
                      lang={lang}
                      labels={dates}
                      fmtX={fx}
                      yLabel="m³"
                      height={140}
                      cursor={cursor}
                      lines={[
                        { label: t("usual_practice", lang), color: CSS.baseline, values: s2.cum_water_m3, width: 1.5 },
                        { label: t("evenfield", lang), color: CSS.pumped, values: s5.cum_water_m3 },
                      ]}
                    />
                  </div>
                  <div className="min-w-0">
                    <SubTitle ur={ur}>{ur ? "توانائی کا خرچ" : "energy cost"}</SubTitle>
                    <DayChart
                      lang={lang}
                      labels={dates}
                      fmtX={fx}
                      yLabel="Rs"
                      height={140}
                      cursor={cursor}
                      lines={wells.flatMap(([w, v]) => [
                        { label: `${w} · ${t("usual_practice", lang)}`, color: CSS.baseline, values: v.B2, width: 1.5, dash: w !== "diesel" },
                        { label: `${w} · ${t("evenfield", lang)}`, color: CSS.pumped, values: v.B5, dash: w !== "diesel" },
                      ])}
                    />
                  </div>
                  <div className="min-w-0">
                    <SubTitle ur={ur}>CO₂</SubTitle>
                    <DayChart
                      lang={lang}
                      labels={dates}
                      fmtX={fx}
                      yLabel="kg"
                      height={140}
                      cursor={cursor}
                      lines={[
                        { label: t("usual_practice", lang), color: CSS.baseline, values: s2.cum_co2_kg, width: 1.5 },
                        { label: t("evenfield", lang), color: CSS.pumped, values: s5.cum_co2_kg },
                      ]}
                    />
                  </div>
                </div>
              ) : (
                NA
              )
            }
          </ChartFrame>
        </Panel>

        {/* 3. policy comparison */}
        <Panel span="two">
          <ChartFrame
            id="chart-policies"
            lang={lang}
            download
            title={t("chart_policies", lang)}
            info={
              ur
                ? "ہر طریقہ اسی ٹیوب ویل پر پورے موسم میں۔ F کسان کے ریڈار سے پہچانے گئے آبپاشی کے دن ہیں، ہر بار 75 ملی میٹر۔ 'کامل علم' اصل موسم اور مٹی کی اصل حالت پہلے سے جانتا ہے: یہ ایک حد ہے، قابل حصول منصوبہ نہیں۔"
                : "Every policy replayed through the whole season on the same diesel well. F is the farmer's own irrigation as detected by radar, each event a 75 mm flood (radar can miss events, so its water is a lower bound). The oracle knows the actual weather and the true soil state in advance, so it is a bound, not an achievable plan. The data table adds the pilot week (expected over 400 joint samples)."
            }
            table={{
              columns: ["policy", "water (m³)", "energy (Rs)", "wheat at risk (md/ac)", "stress-days", "days with no unit stressed", "pilot week: wheat at risk (md/ac)", "pilot week: water (m³)"],
              rows: ORDER.map((p) => [
                pl(p),
                tot[p]?.water_m3?.value ?? "",
                tot[p]?.energy_cost_pkr?.value ?? "",
                tot[p]?.wheat_loss_maunds_per_acre?.value ?? "",
                tot[p]?.stress_days?.value ?? "",
                tot[p]?.days_all_units_served?.value ?? "",
                snap.policy_table[p]?.wheat_loss_maunds_per_acre?.value ?? "",
                snap.policy_table[p]?.water_applied_m3?.value ?? "",
              ]),
            }}
          >
            {(ref) => (
              <div className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
                {policyMetrics.map((pm, i) => (
                  <div key={pm.key} className="min-w-0">
                    <SubTitle ur={ur}>{pm.label}</SubTitle>
                    <HBars
                      svgRef={i === 0 ? ref : undefined}
                      fmtV={pm.f}
                      highlight={ps("B5")}
                      rows={ORDER.filter((p) => tot[p]?.[pm.key] != null).map((p) => ({ label: ps(p), value: tot[p][pm.key].value, color: POLICY_COLORS[p] }))}
                    />
                  </div>
                ))}
              </div>
            )}
          </ChartFrame>
        </Panel>

        {/* 4. scenarios */}
        <Panel>
          <ChartFrame
            id="chart-scenarios"
            lang={lang}
            title={t("chart_scenarios", lang)}
            info={
              ur
                ? "ہر منظرنامے میں پورا موسم دوبارہ چلایا گیا، ایون فیلڈ بمقابلہ اسی منظرنامے میں عام طریقہ: فائدہ (بچایا گیا خرچ اور گندم) روپے فی ایکڑ، اور بچایا گیا پانی۔ S04 میں صرف منصوبہ ساز کی معلومات کم کی گئیں۔"
                : "The whole season replayed in each scenario, EvenField against usual practice in the same scenario: value (energy saved plus wheat protected) in rupees per acre, water saved, and the share of days on which no unit's average depletion was above its stress line. S04 removes the December–January Sentinel-2 scenes from the planner only; the soil truth is unchanged."
            }
            table={{
              columns: ["scenario", "value (Rs/acre)", "water saved (m³)", "wheat protected (md/ac)", "days with no unit stressed, EvenField", "days with no unit stressed, usual practice"],
              rows: scen.map((s) => [s.label, s.m.rupees_per_acre?.value ?? "", s.m.water_m3?.value ?? "", s.m.wheat_maunds_per_acre?.value ?? "", s.m.served_b5?.value ?? "", s.m.served_b2?.value ?? ""]),
            }}
          >
            {(ref) => (
              <div>
                <SubTitle ur={ur}>{t("value_per_acre", lang)}</SubTitle>
                <HBars
                  svgRef={ref}
                  fmtV={(v) => fmt.pkr(v)}
                  highlight={scenShort("main")}
                  rows={scen.filter((s) => s.m.rupees_per_acre).map((s) => ({ label: scenShort(s.id), value: s.m.rupees_per_acre!.value, color: CSS.pumped }))}
                />
                <SubTitle ur={ur}>{ur ? "بچایا گیا پانی (m³)" : "water saved (m³)"}</SubTitle>
                <HBars
                  fmtV={(v) => fmt.int(v)}
                  highlight={scenShort("main")}
                  rows={scen.filter((s) => s.m.water_m3).map((s) => ({ label: scenShort(s.id), value: s.m.water_m3!.value, color: CSS.pumped }))}
                />
                <table className="mt-4 w-full text-caption">
                  <thead>
                    <tr className="text-ink-3">
                      <th className="pb-1 text-left font-medium">{ur ? "منظرنامہ" : "scenario"}</th>
                      <th className={`pb-1 text-right font-medium ${ur ? "urdu" : ""}`} colSpan={2}>
                        {ur ? "دن جب کسی حصے میں کمی نہیں تھی" : "days with no unit stressed: EvenField / usual"}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {scen.map((s) => (
                      <tr key={s.id} className="border-t border-line">
                        <td className={`py-1 ${ur ? "urdu leading-tight" : ""}`}>{s.label}</td>
                        <td className="py-1 text-right font-semibold">{s.m.served_b5 ? fmt.pct(s.m.served_b5.value) : "–"}</td>
                        <td className="py-1 ps-2 text-right text-ink-2">{s.m.served_b2 ? fmt.pct(s.m.served_b2.value) : "–"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </ChartFrame>
        </Panel>

        {/* 5. sensitivity */}
        <Panel>
          <ChartFrame
            id="chart-sensitivity"
            lang={lang}
            download
            title={t("chart_sensitivity", lang)}
            info={
              ur
                ? "ہر مفروضہ اپنی کم اور زیادہ حد پر، باقی سب بنیاد پر: پورے موسم میں ایون فیلڈ کا فائدہ، روپے فی ایکڑ (ہر دوسرے دن نیا منصوبہ، 50 منظرنامے)۔"
                : "Each assumption set to the low and high end of its range with everything else at its default: EvenField's season value against usual practice in rupees per acre (re-planned every second day with 50 scenarios, against a base run at the same settings)."
            }
            legend={[
              { label: t("low", lang), color: CSS.free, kind: "box" },
              { label: t("high", lang), color: CSS.soil, kind: "box" },
            ]}
            table={{ columns: ["assumption", "low", "high", "value at low (Rs/acre)", "value at high (Rs/acre)", "base (Rs/acre)"], rows: sens.map((s) => [s.label[lang], s.low_value, s.high_value, s.low.value, s.high.value, s.base.value]) }}
          >
            {(ref) =>
              sens.length ? (
                <Tornado
                  svgRef={ref}
                  base={sens[0].base.value}
                  fmtV={(v) => fmt.pkr(v)}
                  lowLabel={t("low", lang)}
                  highLabel={t("high", lang)}
                  rows={sens.map((s) => ({ label: s.label[lang], low: s.low.value, high: s.high.value, lowValue: String(s.low_value), highValue: String(s.high_value) }))}
                />
              ) : (
                <Empty text={t("not_available", lang)} lang={lang} />
              )
            }
          </ChartFrame>
        </Panel>

        {/* 6. model performance */}
        <Panel span="full">
          <ChartFrame
            id="chart-model"
            lang={lang}
            title={t("chart_model", lang)}
            info={
              ur
                ? "حافظ آباد اور سانگھڑ میں، جو ماڈل نے تربیت میں نہیں دیکھے: ہر دن کی مہارت اور 90 فیصد حد کی کوریج، اور ماڈل کی ہر قسم کی سطحی نمی پر مہارت۔"
                : "In Hafizabad and Sanghar, which the model never saw in training: skill by lead day against persistence (depletion: against the FAO-56 forecast), the share of outcomes inside the 90 % interval, and surface-soil-moisture skill for each model variant of the v1 ablation."
            }
            legend={Object.keys(TARGET_COLORS).map((k) => ({ label: tNames[k], color: TARGET_COLORS[k] }))}
            table={{
              columns: ["row", ...leads.map((l) => `skill d${l}`), ...leads.map((l) => `cov90 d${l}`)],
              rows: [
                ...Object.entries(snap.model.by_lead).map(([k, v]) => [tNames[k] ?? k, ...v.skill.value, ...v.coverage90.value]),
                ...abl.map(([k, v]) => [`${VARIANTS[k]?.en ?? k}: SSM skill ${v.ssm_skill?.value ?? ""}, NDMI skill ${v.ndmi_skill?.value ?? ""}, Dr skill ${v.dr_skill_vs_fao56?.value ?? ""}, Dr cov90 ${v.dr_cov90?.value ?? ""}`]),
              ],
            }}
          >
            {(ref) => (
              <div className="grid grid-cols-1 gap-x-6 md:grid-cols-3">
                <div className="min-w-0">
                  <SubTitle ur={ur}>{t("skill", lang)}</SubTitle>
                  <DayChart
                    svgRef={ref}
                    lang={lang}
                    labels={leads}
                    fmtX={(s) => `d${s}`}
                    yLabel={ur ? "مہارت" : "skill"}
                    height={130}
                    yMax={1}
                    lines={Object.entries(snap.model.by_lead).map(([k, v]) => ({ label: tNames[k] ?? k, color: TARGET_COLORS[k] ?? CSS.baseline, values: v.skill.value }))}
                  />
                </div>
                <div className="min-w-0">
                  <SubTitle ur={ur}>{t("coverage", lang)}</SubTitle>
                  <DayChart
                    lang={lang}
                    labels={leads}
                    fmtX={(s) => `d${s}`}
                    yLabel={ur ? "حصہ" : "share"}
                    height={130}
                    yMax={1}
                    lines={[
                      ...Object.entries(snap.model.by_lead).map(([k, v]) => ({ label: tNames[k] ?? k, color: TARGET_COLORS[k] ?? CSS.baseline, values: v.coverage90.value })),
                      { label: "90 %", color: CSS.ink3, values: leads.map(() => 0.9), dash: true, width: 1 },
                    ]}
                  />
                </div>
                <div className="min-w-0">
                  <SubTitle ur={ur}>{ur ? "ماڈل کی قسم کے لحاظ سے سطحی نمی کی مہارت" : "Surface-soil-moisture skill by model variant"}</SubTitle>
                  <HBars
                    fmtV={(v) => fmt.two(v)}
                    highlight={VARIANTS.pi_fusion[lang]}
                    rows={abl.filter(([, v]) => v.ssm_skill).map(([k, v]) => ({ label: VARIANTS[k]?.[lang] ?? k, value: v.ssm_skill.value, color: k === "pi_fusion" ? CSS.pumped : CSS.muted }))}
                  />
                </div>
              </div>
            )}
          </ChartFrame>
        </Panel>
      </div>
    </section>
  );
}
