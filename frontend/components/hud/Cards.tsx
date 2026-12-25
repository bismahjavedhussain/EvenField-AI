"use client";

// Right-hand cards of the v2 command centre. Every number comes from the snapshot (registry values); the cards only
// format and arrange them.
import { useEffect, useMemo, useState } from "react";
import Card from "./Card";
import { ChartFrame, DayChart, HBars, HeatStrip, Histogram, InfoTip, Reliability, Tornado } from "../charts/kit";
import { CANAL, COST, rgb, SAVINGS, stressColor, UNIT_COLORS, WATER } from "@/lib/colors";
import { assetUrl, loadAssumptions } from "@/lib/data";
import { dayLabel, fmt } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useUi } from "@/lib/state";
import type { AssumptionRow, SnapshotV2 } from "@/lib/types";

// ---------------------------------------------------------------- this week's value
export function WeekValueCard({ snap }: { snap: SnapshotV2 }) {
  const { lang } = useUi();
  const ur = lang === "ur";
  const w = snap.week_value;
  const m = w.metrics;
  const Row = ({ k, label, unit }: { k: string; label: string; unit: string }) => (
    <div className="flex items-baseline justify-between gap-2 text-[11.5px]">
      <span className={`text-ink2 ${ur ? "urdu leading-tight" : ""}`}>{label}</span>
      <span className="tabular">
        <span className="font-semibold text-ink">{fmt.int(m[k].B5.value)}</span>
        <span className="text-ink2"> / {fmt.int(m[k].B2.value)} {unit}</span>
      </span>
    </div>
  );
  return (
    <Card title={t("week_value_title", lang)} subtitle={t("week_value_sub", lang)}>
      <div className="grid grid-cols-3 gap-2">
        {[
          [t("wheat_protected", lang), `${fmt.signed(w.wheat_protected_maunds_per_acre.value, 2)} md/ac`, fmt.pkr(w.wheat_protected_pkr_per_acre.value) + ` / ${t("acres", lang)}`],
          [t("stress_days_avoided", lang), fmt.signed(w.stress_days_avoided.value, 2), "d"],
          [ur ? "پانی کی بچت" : "water saved", `${fmt.int(w.water_saved_m3.value)} m³`, ""],
        ].map(([a, b, c]) => (
          <div key={a} className="rounded-xl bg-surface/70 p-2">
            <p className={`text-[10.5px] text-ink2 ${ur ? "urdu leading-tight" : ""}`}>{a}</p>
            <p className="tabular text-[16px] font-semibold leading-tight">{b}</p>
            <p className="tabular text-[10px] text-ink2">{c}</p>
          </div>
        ))}
      </div>
      <div className="mt-3 space-y-1">
        <p className={`text-[10.5px] text-ink2 ${ur ? "urdu" : ""}`}>{t("evenfield", lang)} / {t("usual_practice", lang)}</p>
        <Row k="water_applied_m3" label={t("water_applied", lang)} unit="m³" />
        <Row k="water_stored_m3" label={t("water_stored", lang)} unit="m³" />
        <Row k="water_lost_m3" label={t("water_lost", lang)} unit="m³" />
      </div>
      <div className="mt-3">
        <ChartFrame
          lang={lang}
          title={t("cost_by_well", lang)}
          info={ur ? "ہر قسم کے ٹیوب ویل کا اپنا منصوبہ اور اسی ٹیوب ویل پر عام طریقہ۔ سولر پر خرچ صفر ہے: فائدہ پانی کی بچت ہے۔" : "Each well type has its own re-planned schedule; usual practice runs on the same well. Solar costs nothing at the margin: its value is water discipline."}
          legend={[{ label: t("evenfield", lang), color: SAVINGS, kind: "box" }, { label: t("usual_practice", lang), color: "#8f8f8f", kind: "box" }]}
          table={{ columns: ["well", "EvenField (Rs)", "usual practice (Rs)"], rows: Object.entries(w.cost_by_well).map(([k, v]) => [k, v.B5.value, v.B2.value]) }}
        >
          {() => (
            <HBars
              fmtV={(v) => fmt.pkr(v)}
              rows={Object.entries(w.cost_by_well).flatMap(([k, v]) => [
                { label: `${t(k as "diesel", lang)} · EF`, value: v.B5.value, color: SAVINGS },
                { label: `${t(k as "diesel", lang)} · B2`, value: v.B2.value, color: "#8f8f8f" },
              ])}
            />
          )}
        </ChartFrame>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------- water balance by unit
export function WaterBalanceCard({ snap }: { snap: SnapshotV2 }) {
  const { lang, variant, hoverUnit, setHoverUnit, plan, setPlan, day, season } = useUi();
  const ur = lang === "ur";
  const view = plan === "B0" ? "B5" : plan;
  const key = `${variant}__${view}`;
  const band = snap.water_balance[key] ?? snap.water_balance[`diesel__${view}`];
  const [unit, setUnit] = useState(0);
  const u = hoverUnit ? Math.max(0, snap.units.findIndex((x) => x.id === hoverUnit)) : unit;
  const labels = snap.farm.lead_dates;
  if (!band) return null;
  const gross = band.gross_mm[u] ?? [];
  const irr = labels.map((_, i) => gross[i + 1] ?? 0);
  irr[0] += gross[0] ?? 0;
  return (
    <Card
      title={t("water_balance_title", lang)}
      subtitle={t("water_balance_sub", lang)}
      right={
        <div className="flex rounded-full border border-white/10 bg-surface p-0.5 text-[11px]">
          {(["B2", "B5"] as const).map((p) => (
            <button key={p} type="button" aria-pressed={view === p} onClick={() => setPlan(p)}
              className={`rounded-full px-2 py-0.5 ${view === p ? "bg-ink text-page" : "text-ink2 hover:text-ink"} ${ur ? "urdu leading-normal" : ""}`}>
              {p === "B2" ? t("usual_practice", lang) : t("evenfield", lang)}
            </button>
          ))}
        </div>
      }
    >
      <div className="mb-2 flex gap-1" role="group" aria-label="unit">
        {snap.units.map((x, i) => (
          <button key={x.id} type="button" onClick={() => setUnit(i)} onMouseEnter={() => setHoverUnit(x.id)} onMouseLeave={() => setHoverUnit(null)}
            className={`rounded-md border px-2 py-0.5 text-[11px] font-semibold ${u === i ? "border-white/40" : "border-white/10 text-ink2"}`}
            style={{ color: u === i ? UNIT_COLORS[x.color_index % 4] : undefined }}>
            {x.id}
          </button>
        ))}
      </div>
      <ChartFrame
        lang={lang}
        title={`${snap.units[u].id} · ${snap.units[u].acres} ${t("acres", lang)}`}
        info={ur ? "حصے کی اوسط نمی کی کمی: درمیانی لکیر اور 5 تا 95 فیصد حد، 400 مشترکہ نمونوں سے (ECC)۔ RAW دباؤ کی حد ہے اور TAW مرجھانے کی۔" : "Unit-average root-zone depletion: the median and the 5–95 % band of the 400 joint samples (ECC-coupled forecasts). RAW is the stress line, TAW the wilting point. Bars: the plan's gross irrigation (bottom; its own mm scale) and the issued rain and ET₀ forecasts (top, mm/day)."}
        legend={[
          { label: t("depletion_mm", lang), color: UNIT_COLORS[snap.units[u].color_index % 4] },
          { label: t("raw_line", lang), color: "#ffc23f", dash: true },
          { label: t("taw_line", lang), color: "#a3a3a3", dash: true },
          { label: t("irrigation", lang), color: WATER, kind: "box" },
          { label: t("rain", lang), color: "#7fb6e0", kind: "box" },
          { label: "ET₀", color: "#c9a97a", kind: "box" },
        ]}
        table={{ columns: ["day", "p05", "median", "p95", "RAW", "TAW", "irrigation mm", "rain mm", "ET0 mm"],
          rows: labels.map((d, i) => [d, band.p05[u][i], band.p50[u][i], band.p95[u][i], band.raw[u][i], band.taw[u][i], irr[i], snap.weather.rain_mm[i], snap.weather.et0_mm[i]]) }}
      >
        {(ref) => (
          <DayChart
            svgRef={ref}
            lang={lang}
            labels={labels}
            fmtX={(s) => dayLabel(s, lang)}
            yLabel="mm"
            cursor={!season && day > 0 ? Math.min(day, 7) - 1 : null}
            lines={[
              { label: t("depletion_mm", lang), color: UNIT_COLORS[snap.units[u].color_index % 4], values: band.p50[u], lo: band.p05[u], hi: band.p95[u] },
              { label: "RAW", color: "#ffc23f", values: band.raw[u], dash: true, width: 1.4 },
              { label: "TAW", color: "#a3a3a3", values: band.taw[u], dash: true, width: 1.2 },
            ]}
            bars={[
              { label: `${t("irrigation", lang)} (mm)`, color: WATER, values: irr, axis: "bottom" },
              { label: `${t("rain", lang)} (mm)`, color: "#7fb6e0", values: snap.weather.rain_mm, axis: "top" },
              { label: "ET₀ (mm)", color: "#c9a97a", values: snap.weather.et0_mm, axis: "top" },
            ]}
          />
        )}
      </ChartFrame>
      <p className={`mt-1 text-[10px] text-ink2 ${ur ? "urdu" : ""}`}>
        ET₀ {snap.weather.et0_mm.map((v) => v.toFixed(1)).join(" · ")} mm · {ur ? "بارش کا امکان" : "P(rain ≥ 1 mm)"} {snap.weather.p_rain_1mm.map((v) => fmt.pct(v)).join(" · ")}
      </p>
    </Card>
  );
}

// ---------------------------------------------------------------- stress outlook
export function StressOutlookCard({ snap }: { snap: SnapshotV2 }) {
  const { lang, variant, plan, hoverUnit, setHoverUnit } = useUi();
  const ur = lang === "ur";
  const label = plan === "B0" ? "B0" : variant === "diesel" ? plan : `${variant}.${plan}`;
  const get = (name: string, unit: string | null, d: number | null) =>
    snap.probabilities.find((x) => x.name === name && x.plan === label && x.unit_id === unit && x.lead_day === d)?.value;
  const units = snap.units.map((u) => u.id);
  const values = units.map((u) => snap.farm.lead_dates.map((_, i) => Number(get("unit_average_stressed", u, i + 1) ?? NaN)));
  const share = snap.farm.lead_dates.map((_, i) => Number(get("share_of_field_stressed", null, i + 1) ?? NaN));
  const [hu, setHu] = useState(0);
  const uSel = hoverUnit ? Math.max(0, units.indexOf(hoverUnit)) : hu;
  const dist = get("days_until_first_stress", units[uSel], null);
  const distArr = Array.isArray(dist) ? dist : [];
  const names = snap.probability_names;
  return (
    <Card title={t("stress_title", lang)} subtitle={t("stress_sub", lang)}>
      <ChartFrame
        lang={lang}
        title={names.unit_average_stressed[ur ? "ur_short" : "en_short"]}
        info={names.unit_average_stressed[lang]}
        table={{ columns: ["unit", ...snap.farm.lead_dates], rows: units.map((u, i) => [u, ...values[i].map((v) => Math.round(v * 100) / 100)]) }}
      >
        {() => (
          <HeatStrip rows={units} cols={snap.farm.lead_dates.map((d) => dayLabel(d, lang))} values={values}
            color={(v) => rgb(stressColor(0.5 + v * 1.1))} fmtV={(v) => (Number.isFinite(v) ? `${Math.round(v * 100)}` : "–")}
            highlightRow={hoverUnit ?? units[uSel]} onHoverRow={(r) => { setHoverUnit(r); if (r) setHu(units.indexOf(r)); }} />
        )}
      </ChartFrame>
      <div className="mt-2 flex items-center justify-between text-[11px]">
        <span className={`text-ink2 ${ur ? "urdu" : ""}`}>{names.share_of_field_stressed[ur ? "ur_short" : "en_short"]}</span>
        <span className="tabular">{share.map((v) => fmt.prob(v)).join(" · ")}</span>
      </div>
      <div className="mt-3">
        <ChartFrame
          lang={lang}
          title={`${t("days_until", lang)} · ${units[uSel]}`}
          info={names.days_until_first_stress[lang]}
          table={{ columns: ["day", "probability"], rows: distArr.map((v, i) => [i < distArr.length - 1 ? String(i + 1) : t("no_stress", lang), v]) }}
        >
          {() => (
            <Histogram bins={distArr.map((_, i) => (i < distArr.length - 1 ? String(i + 1) : t("no_stress", lang)))} values={distArr} color={COST} fmtV={(v) => (v >= 0.01 ? `${Math.round(v * 100)}` : "")} />
          )}
        </ChartFrame>
      </div>
      <p className="mt-1 flex items-center gap-1 text-[10px] text-ink2">
        <InfoTip lang={lang} text={ur ? "ہر امکان ایک ہی 400 نمونوں کے سیٹ سے: حصے کی اوسط، کسی بھی ٹکڑے کی کمی اور کھیت کا متوقع حصہ آپس میں مطابقت رکھتے ہیں۔" : "Every probability is a frequency over the same 400 joint samples, so the unit, patch and field views agree: any patch ≥ unit average, and the expected share equals the mean patch probability."} />
        {names.expected_stress_days[ur ? "ur_short" : "en_short"]}: {fmt.one(Number(snap.probabilities.find((x) => x.name === "expected_stress_days" && x.plan === label)?.value ?? NaN))} d
      </p>
    </Card>
  );
}

// ---------------------------------------------------------------- radar soil moisture (kept from v1)
export function SarCard({ snap }: { snap: SnapshotV2 }) {
  const { lang } = useUi();
  const ur = lang === "ur";
  const s = snap.sar;
  const med = s.ssm_forecast_median ?? [];
  const labels = snap.farm.lead_dates;
  return (
    <Card title={ur ? "ریڈار سے سطحی نمی" : "Radar soil moisture · canopy penetration"}
      subtitle={ur ? `آخری سینٹینل-1: ${s.date ?? "–"}` : `Last Sentinel-1 pass ${s.date ?? "–"}`}>
      <div className="grid grid-cols-2 gap-2 text-[11px]">
        <div className="rounded-xl bg-surface/70 p-2">
          <p className={`text-ink2 ${ur ? "urdu" : ""}`}>{ur ? "نسبتی نمی" : "relative SSM"}</p>
          <p className="tabular text-[18px] font-semibold">{s.ssm != null ? s.ssm.toFixed(2) : "–"}</p>
        </div>
        <div className="rounded-xl bg-surface/70 p-2">
          <p className={`text-ink2 ${ur ? "urdu" : ""}`}>{ur ? "مٹی تک سگنل (τ²)" : "signal reaching soil (τ²)"}</p>
          <p className="tabular text-[18px] font-semibold">{s.tau2 != null ? fmt.pct(s.tau2) : "–"}</p>
        </div>
      </div>
      {med.length > 0 && (
        <div className="mt-2">
          <DayChart lang={lang} labels={labels} fmtX={(d) => dayLabel(d, lang)} yLabel="SSM" height={120} yMax={1}
            lines={[{ label: "SSM", color: WATER, values: med, lo: s.ssm_forecast_p05, hi: s.ssm_forecast_p95 }]} />
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- model confidence
export function ConfidenceCard({ snap }: { snap: SnapshotV2 }) {
  const { lang } = useUi();
  const ur = lang === "ur";
  const m = snap.model;
  const colors: Record<string, string> = { ssm: WATER, ndmi: SAVINGS, dr: "#e9a23b" };
  const names: Record<string, string> = ur ? { ssm: "سطحی نمی", ndmi: "پتوں کا پانی", dr: "جڑوں کی کمی" } : { ssm: "SSM", ndmi: "canopy water", dr: "depletion" };
  return (
    <Card title={t("confidence_title", lang)} subtitle={t("confidence_sub", lang)}>
      <div className="grid grid-cols-[1fr_1.1fr] items-center gap-3">
        <ChartFrame lang={lang} title={ur ? "اعتماد کی جانچ" : "Reliability"}
          info={ur ? "ہدف کی حد بمقابلہ حاصل شدہ کوریج، ایسے اضلاع میں جو ماڈل نے کبھی نہیں دیکھے۔ ترچھی لکیر کامل توازن ہے۔" : "Nominal interval level against the share of outcomes actually inside the interval, in districts the model never saw. The diagonal is perfect calibration."}
          legend={Object.keys(colors).map((k) => ({ label: names[k], color: colors[k] }))}
          table={{ columns: ["target", "nominal", "observed"], rows: Object.entries(m.reliability).flatMap(([k, v]) => v.nominal.value.map((n, i) => [k, n, v.empirical.value[i]])) }}>
          {(ref) => (
            <Reliability svgRef={ref} series={Object.entries(m.reliability).map(([k, v]) => ({ label: names[k], color: colors[k], nominal: v.nominal.value, empirical: v.empirical.value }))} />
          )}
        </ChartFrame>
        <dl className="space-y-1.5 text-[11px]">
          {Object.entries(m.coverage).map(([k, v]) => (
            <div key={k} className="flex justify-between gap-2">
              <dt className={`text-ink2 ${ur ? "urdu leading-tight" : ""}`}>{names[k]} · 90 %</dt>
              <dd className="tabular font-semibold">{fmt.pct(v.value)}</dd>
            </div>
          ))}
          <div className="flex justify-between gap-2 border-t border-white/10 pt-1.5">
            <dt className={`text-ink2 ${ur ? "urdu leading-tight" : ""}`}>{t("skill", lang)}</dt>
            <dd className="tabular font-semibold">{fmt.signed(m.ssm_skill.value, 2)}</dd>
          </div>
          {Object.entries(m.coverage_by_district.dr).map(([d, v]) => (
            <div key={d} className="flex justify-between gap-2">
              <dt className="text-ink2">{d} · {names.dr}</dt>
              <dd className="tabular">{fmt.pct(v.value)}</dd>
            </div>
          ))}
        </dl>
      </div>
      <p className="mt-2 text-[10px] text-ink2">
        {m.name} · {fmt.int(m.parameters.value)} {ur ? "پیرامیٹرز" : "parameters"} · Water Cloud A {m.wcm.A.value.toFixed(3)}, B {m.wcm.B.value.toFixed(3)}
      </p>
    </Card>
  );
}

// ---------------------------------------------------------------- assumptions
export function AssumptionsCard({ snap }: { snap: SnapshotV2 }) {
  const { lang } = useUi();
  const ur = lang === "ur";
  const [rows, setRows] = useState<AssumptionRow[]>([]);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const c = new AbortController();
    loadAssumptions(snap, c.signal).then(setRows).catch(() => undefined);
    return () => c.abort();
  }, [snap]);
  const sens = snap.sensitivity;
  const base = sens[0]?.base.value ?? 0;
  return (
    <Card title={t("assumptions_title", lang)} subtitle={t("assumptions_sub", lang)}>
      {sens.length > 0 && (
        <ChartFrame lang={lang} title={t("value_per_acre", lang)}
          info={ur ? "ہر مفروضے کو اس کی کم اور زیادہ حد پر رکھ کر پورا موسم دوبارہ چلایا گیا: ایون فیلڈ کا فائدہ (بچائی گئی توانائی اور گندم) روپے فی ایکڑ۔" : "The season replayed at each assumption's low and high end (every second day, 50 scenarios): EvenField's value against usual practice, energy saved plus wheat protected, in rupees per acre."}
          legend={[{ label: t("low", lang), color: "#7fb6e0", kind: "box" }, { label: t("high", lang), color: "#e9a23b", kind: "box" }]}
          table={{ columns: ["assumption", "low", "high", "value at low", "value at high"], rows: sens.map((s) => [s.label[lang], s.low_value, s.high_value, s.low.value, s.high.value]) }}>
          {(ref) => (
            <Tornado svgRef={ref} base={base} fmtV={(v) => fmt.pkr(v)} lowLabel={t("low", lang)} highLabel={t("high", lang)}
              rows={sens.map((s) => ({ label: s.label[lang], low: s.low.value, high: s.high.value, lowValue: String(s.low_value), highValue: String(s.high_value) }))} />
          )}
        </ChartFrame>
      )}
      <button type="button" onClick={() => setOpen((v) => !v)} className={`mt-2 text-[11px] text-accent hover:underline ${ur ? "urdu" : ""}`}>
        {open ? "−" : "+"} {rows.length} {ur ? "مفروضے" : "assumptions"}
      </button>
      {open && (
        <div className="mt-1 max-h-60 overflow-auto rounded-lg border border-white/10">
          <table className="w-full text-[10.5px]">
            <tbody>
              {rows.map((r) => (
                <tr key={r.name} className="border-t border-white/5 align-top">
                  <td className="px-2 py-1 font-medium">{r.name.replace(/_/g, " ")}</td>
                  <td className="px-2 py-1 tabular">{Array.isArray(r.value) ? (r.value as unknown[]).join(", ") : String(r.value)}</td>
                  <td className="px-2 py-1 tabular text-ink2">{r.range ? `${r.range[0]}–${r.range[1]}` : ""}</td>
                  <td className="px-2 py-1 text-ink2">{r.rationale}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- farmer message (WhatsApp preview)
export function MessageCard({ snap }: { snap: SnapshotV2 }) {
  const { lang } = useUi();
  const ur = lang === "ur";
  const text = snap.advisory[lang];
  const card = snap.cards[lang];
  const buttons = ur ? ["پانی دے دیا", "یاد دلائیں", "مدد"] : ["Irrigated", "Remind me", "Help"];
  const lines = useMemo(() => text.split("\n"), [text]);
  return (
    <Card title={t("message_title", lang)} subtitle={t("message_sub", lang)}>
      <div className="mx-auto max-w-[330px] rounded-[26px] border border-white/15 bg-[#0e1512] p-3">
        <div className="rounded-xl bg-[#1d2a24] p-2.5 text-[11.5px] leading-relaxed text-[#e9f1ec]" dir={ur ? "rtl" : "ltr"}>
          <img src={assetUrl(card)} alt={ur ? "نقشہ کارڈ" : "map card"} className="mb-2 w-full rounded-lg" loading="lazy" />
          {lines.map((ln, i) => (
            <p key={i} className={`${ur ? "urdu leading-[2.1]" : ""} ${i === 0 ? "font-semibold" : ""}`}>
              {ln}
            </p>
          ))}
        </div>
        <div className="mt-2 grid grid-cols-3 gap-1.5">
          {buttons.map((b) => (
            <span key={b} className={`rounded-lg bg-[#1d2a24] py-1 text-center text-[11px] text-[#7ad7c7] ${ur ? "urdu leading-normal" : ""}`}>
              {b}
            </span>
          ))}
        </div>
      </div>
      <p className="mt-2 text-center text-[10px] text-ink2">{CANAL ? "SSML 1.1 audio script: ur-PK / en-PK" : ""}</p>
    </Card>
  );
}
