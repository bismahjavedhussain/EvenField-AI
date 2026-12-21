"use client";

// Right-hand cards of the v2 command centre. Every number comes from the snapshot (registry values); the cards only
// format and arrange them. Inside a card, content is separated by hairlines and spacing, never by nested cards.
import { useEffect, useMemo, useState } from "react";
import Card from "./Card";
import { ChartFrame, DayChart, HBars, HeatStrip, Histogram, InfoTip, Reliability, Tornado } from "../charts/kit";
import Icon from "../ui/Icon";
import Segmented from "../ui/Segmented";
import { Bar } from "../ui/Skeleton";
import { CSS, rgb, stressColor } from "@/lib/colors";
import { assetUrl, loadAssumptions } from "@/lib/data";
import { dayLabel, fmt } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useUi } from "@/lib/state";
import type { AssumptionRow, Lang, SnapshotV2 } from "@/lib/types";

// model targets, one validated identity colour each (water, canopy water, soil)
const TARGET_COLORS: Record<string, string> = { ssm: CSS.pumped, ndmi: CSS.free, dr: CSS.soil };

/** A row of headline figures separated by hairlines (the replacement for tiles nested inside a card). */
function Stats({ items, lang }: { items: { label: string; value: string; note?: string }[]; lang: Lang }) {
  const ur = lang === "ur";
  return (
    <dl className="grid gap-px overflow-hidden rounded-control border border-line bg-line" style={{ gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))` }}>
      {items.map((it) => (
        <div key={it.label} className={`bg-surface-1 px-2 py-2 ${ur ? "text-right" : ""}`}>
          <dt className={`text-caption text-ink-2 ${ur ? "urdu leading-tight" : ""}`}>{it.label}</dt>
          <dd className="mt-1 font-display text-heading font-semibold tracking-display">{it.value}</dd>
          {it.note && <dd className="text-caption text-ink-3">{it.note}</dd>}
        </div>
      ))}
    </dl>
  );
}

// ---------------------------------------------------------------- this week's value
export function WeekValueCard({ snap }: { snap: SnapshotV2 }) {
  const { lang } = useUi();
  const ur = lang === "ur";
  const w = snap.week_value;
  const m = w.metrics;
  const rows: [string, string][] = [
    ["water_applied_m3", t("water_applied", lang)],
    ["water_stored_m3", t("water_stored", lang)],
    ["water_lost_m3", t("water_lost", lang)],
  ];
  return (
    <Card title={t("week_value_title", lang)} subtitle={t("week_value_sub", lang)} urdu={ur}>
      <Stats
        lang={lang}
        items={[
          { label: t("wheat_protected", lang), value: `${fmt.signed(w.wheat_protected_maunds_per_acre.value, 2)} md/ac`, note: `${fmt.pkr(w.wheat_protected_pkr_per_acre.value)} ${t("per_acre", lang)}` },
          { label: t("stress_days_avoided", lang), value: `${fmt.signed(w.stress_days_avoided.value, 2)} d` },
          { label: ur ? "پانی کی بچت" : "water saved", value: `${fmt.int(w.water_saved_m3.value)} m³` },
        ]}
      />
      <table className="mt-4 w-full text-caption">
        <thead>
          <tr className="text-ink-3">
            <th className="pb-1 text-left font-medium" />
            <th className={`pb-1 text-right font-medium ${ur ? "urdu leading-tight" : ""}`}>{t("evenfield", lang)}</th>
            <th className={`pb-1 text-right font-medium ${ur ? "urdu leading-tight" : ""}`}>{t("usual_practice", lang)}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([k, label]) => (
            <tr key={k} className="border-t border-line">
              <td className={`py-1 text-ink-2 ${ur ? "urdu leading-tight" : ""}`}>{label} (m³)</td>
              <td className="py-1 text-right font-semibold text-ink">{fmt.int(m[k].B5.value)}</td>
              <td className="py-1 text-right text-ink-2">{fmt.int(m[k].B2.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-4">
        <ChartFrame
          lang={lang}
          title={t("cost_by_well", lang)}
          info={ur ? "ہر قسم کے ٹیوب ویل کا اپنا منصوبہ اور اسی ٹیوب ویل پر عام طریقہ۔ سولر پر خرچ صفر ہے: فائدہ پانی کی بچت ہے۔" : "Each well type has its own re-planned schedule; usual practice runs on the same well. Solar costs nothing at the margin: its value is water discipline."}
          legend={[
            { label: t("evenfield", lang), color: CSS.pumped, kind: "box" },
            { label: t("usual_practice", lang), color: CSS.baseline, kind: "box" },
          ]}
          table={{ columns: ["well", "EvenField (Rs)", "usual practice (Rs)"], rows: Object.entries(w.cost_by_well).map(([k, v]) => [k, v.B5.value, v.B2.value]) }}
        >
          {() => (
            <HBars
              fmtV={(v) => fmt.pkr(v)}
              rows={Object.entries(w.cost_by_well).flatMap(([k, v]) => [
                { label: `${t(k as "diesel", lang)} · EF`, value: v.B5.value, color: CSS.pumped },
                { label: `${t(k as "diesel", lang)} · B2`, value: v.B2.value, color: CSS.baseline },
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
      urdu={ur}
      right={
        <Segmented
          lang={lang}
          label={t("plan_shown", lang)}
          value={view}
          onChange={(p) => setPlan(p as "B2" | "B5")}
          options={[
            { value: "B2", label: t("usual_practice", lang) },
            { value: "B5", label: t("evenfield", lang) },
          ]}
        />
      }
    >
      <div className={`mb-4 flex ${ur ? "justify-end" : ""}`} onMouseLeave={() => setHoverUnit(null)}>
        <Segmented
          lang={lang}
          label={t("tt_unit", lang)}
          value={snap.units[u].id}
          onChange={(id) => setUnit(Math.max(0, snap.units.findIndex((x) => x.id === id)))}
          options={snap.units.map((x) => ({ value: x.id, label: x.id }))}
        />
      </div>
      <ChartFrame
        lang={lang}
        title={`${snap.units[u].id} · ${snap.units[u].acres} ${t("acres", lang)}`}
        info={ur ? "حصے کی اوسط نمی کی کمی: درمیانی لکیر اور 5 تا 95 فیصد حد، 400 مشترکہ نمونوں سے (ECC)۔ RAW دباؤ کی حد ہے اور TAW مرجھانے کی۔" : "Unit-average root-zone depletion: the median and the 5–95 % band of the 400 joint samples (ECC-coupled forecasts). RAW is the stress line, TAW the wilting point. Bars: the plan's gross irrigation (bottom; its own mm scale) and the issued rain and ET₀ forecasts (top, mm/day)."}
        legend={[
          { label: t("depletion_mm", lang), color: CSS.ink },
          { label: t("raw_line", lang), color: CSS.threshold, dash: true },
          { label: t("taw_line", lang), color: CSS.ink3, dash: true },
          { label: t("irrigation", lang), color: CSS.pumped, kind: "box" },
          { label: t("rain", lang), color: CSS.free, kind: "box" },
          { label: "ET₀", color: CSS.soil, kind: "box" },
        ]}
        table={{
          columns: ["day", "p05", "median", "p95", "RAW", "TAW", "irrigation mm", "rain mm", "ET0 mm"],
          rows: labels.map((d, i) => [d, band.p05[u][i], band.p50[u][i], band.p95[u][i], band.raw[u][i], band.taw[u][i], irr[i], snap.weather.rain_mm[i], snap.weather.et0_mm[i]]),
        }}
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
              { label: t("depletion_mm", lang), color: CSS.ink, values: band.p50[u], lo: band.p05[u], hi: band.p95[u] },
              { label: "RAW", color: CSS.threshold, values: band.raw[u], dash: true, width: 1.5 },
              { label: "TAW", color: CSS.ink3, values: band.taw[u], dash: true, width: 1.25 },
            ]}
            bars={[
              { label: `${t("irrigation", lang)} (mm)`, color: CSS.pumped, values: irr, axis: "bottom" },
              { label: `${t("rain", lang)} (mm)`, color: CSS.free, values: snap.weather.rain_mm, axis: "top" },
              { label: "ET₀ (mm)", color: CSS.soil, values: snap.weather.et0_mm, axis: "top" },
            ]}
          />
        )}
      </ChartFrame>
      <p className={`mt-2 text-caption text-ink-3 ${ur ? "urdu leading-relaxed" : ""}`}>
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
    <Card title={t("stress_title", lang)} subtitle={t("stress_sub", lang)} urdu={ur}>
      <ChartFrame
        lang={lang}
        title={names.unit_average_stressed[ur ? "ur_short" : "en_short"]}
        info={names.unit_average_stressed[lang]}
        table={{ columns: ["unit", ...snap.farm.lead_dates], rows: units.map((u, i) => [u, ...values[i].map((v) => Math.round(v * 100) / 100)]) }}
      >
        {() => (
          <HeatStrip
            rows={units}
            cols={snap.farm.lead_dates.map((d) => dayLabel(d, lang))}
            values={values}
            color={(v) => rgb(stressColor(0.5 + v * 1.1))}
            fmtV={(v) => (Number.isFinite(v) ? `${Math.round(v * 100)}` : "–")}
            highlightRow={hoverUnit ?? units[uSel]}
            onHoverRow={(r) => {
              setHoverUnit(r);
              if (r) setHu(units.indexOf(r));
            }}
          />
        )}
      </ChartFrame>
      <div className={`mt-2 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-t border-line pt-2 text-caption ${ur ? "flex-row-reverse" : ""}`}>
        <span className={`text-ink-2 ${ur ? "urdu" : ""}`}>{names.share_of_field_stressed[ur ? "ur_short" : "en_short"]}</span>
        <span className="text-ink">{share.map((v) => fmt.prob(v)).join(" · ")}</span>
      </div>
      <div className="mt-4">
        <ChartFrame
          lang={lang}
          title={`${t("days_until", lang)} · ${units[uSel]}`}
          info={names.days_until_first_stress[lang]}
          table={{ columns: ["day", "probability"], rows: distArr.map((v, i) => [i < distArr.length - 1 ? String(i + 1) : t("no_stress", lang), v]) }}
        >
          {() =>
            distArr.length ? (
              <Histogram
                bins={distArr.map((_, i) => (i < distArr.length - 1 ? String(i + 1) : t("no_stress", lang)))}
                values={distArr}
                color={CSS.baseline}
                fmtV={(v) => (v >= 0.01 ? `${Math.round(v * 100)}` : "")}
              />
            ) : (
              <p className="text-caption text-ink-3">{t("not_available", lang)}</p>
            )
          }
        </ChartFrame>
      </div>
      <p className={`mt-2 flex items-center gap-2 text-caption text-ink-2 ${ur ? "flex-row-reverse" : ""}`}>
        <InfoTip
          lang={lang}
          text={
            ur
              ? "ہر امکان ایک ہی 400 نمونوں کے سیٹ سے: حصے کی اوسط، کسی بھی ٹکڑے کی کمی اور کھیت کا متوقع حصہ آپس میں مطابقت رکھتے ہیں۔"
              : "Every probability is a frequency over the same 400 joint samples, so the unit, patch and field views agree: any patch ≥ unit average, and the expected share equals the mean patch probability."
          }
        />
        <span className={ur ? "urdu" : ""}>{names.expected_stress_days[ur ? "ur_short" : "en_short"]}:</span>
        <span className="text-ink">{fmt.one(Number(snap.probabilities.find((x) => x.name === "expected_stress_days" && x.plan === label)?.value ?? NaN))} d</span>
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
    <Card title={ur ? "ریڈار سے سطحی نمی" : "Radar soil moisture"} subtitle={ur ? `آخری سینٹینل-1: ${s.date ?? "–"}` : `Sentinel-1, last pass ${s.date ?? "–"}`} urdu={ur}>
      <Stats
        lang={lang}
        items={[
          { label: ur ? "نسبتی نمی" : "relative surface moisture", value: s.ssm != null ? s.ssm.toFixed(2) : "–" },
          { label: ur ? "مٹی تک سگنل (τ²)" : "signal reaching the soil (τ²)", value: s.tau2 != null ? fmt.pct(s.tau2) : "–" },
        ]}
      />
      {med.length > 0 && (
        <div className="mt-4">
          <DayChart
            lang={lang}
            labels={labels}
            fmtX={(d) => dayLabel(d, lang)}
            yLabel="SSM"
            height={120}
            yMax={1}
            lines={[{ label: "SSM", color: TARGET_COLORS.ssm, values: med, lo: s.ssm_forecast_p05, hi: s.ssm_forecast_p95 }]}
          />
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
  const names: Record<string, string> = ur ? { ssm: "سطحی نمی", ndmi: "پتوں کا پانی", dr: "جڑوں کی کمی" } : { ssm: "SSM", ndmi: "canopy water", dr: "depletion" };
  return (
    <Card title={t("confidence_title", lang)} subtitle={t("confidence_sub", lang)} urdu={ur}>
      <div className="grid grid-cols-1 items-center gap-4 sm:grid-cols-[1fr_1.1fr]">
        <ChartFrame
          lang={lang}
          title={ur ? "اعتماد کی جانچ" : "Reliability"}
          info={ur ? "ہدف کی حد بمقابلہ حاصل شدہ کوریج، ایسے اضلاع میں جو ماڈل نے کبھی نہیں دیکھے۔ ترچھی لکیر کامل توازن ہے۔" : "Nominal interval level against the share of outcomes actually inside the interval, in districts the model never saw. The diagonal is perfect calibration."}
          legend={Object.keys(TARGET_COLORS).map((k) => ({ label: names[k], color: TARGET_COLORS[k] }))}
          table={{ columns: ["target", "nominal", "observed"], rows: Object.entries(m.reliability).flatMap(([k, v]) => v.nominal.value.map((n, i) => [k, n, v.empirical.value[i]])) }}
        >
          {(ref) => <Reliability svgRef={ref} series={Object.entries(m.reliability).map(([k, v]) => ({ label: names[k], color: TARGET_COLORS[k], nominal: v.nominal.value, empirical: v.empirical.value }))} />}
        </ChartFrame>
        <dl className="text-caption">
          {Object.entries(m.coverage).map(([k, v]) => (
            <div key={k} className="flex justify-between gap-2 border-b border-line py-1">
              <dt className={`text-ink-2 ${ur ? "urdu leading-tight" : ""}`}>{names[k]} · 90 %</dt>
              <dd className="font-semibold">{fmt.pct(v.value)}</dd>
            </div>
          ))}
          <div className="flex justify-between gap-2 border-b border-line py-1">
            <dt className={`text-ink-2 ${ur ? "urdu leading-tight" : ""}`}>{t("skill", lang)}</dt>
            <dd className="font-semibold">{fmt.signed(m.ssm_skill.value, 2)}</dd>
          </div>
          {Object.entries(m.coverage_by_district.dr).map(([d, v]) => (
            <div key={d} className="flex justify-between gap-2 border-b border-line py-1 last:border-b-0">
              <dt className="text-ink-2">
                {d} · {names.dr}
              </dt>
              <dd>{fmt.pct(v.value)}</dd>
            </div>
          ))}
        </dl>
      </div>
      <p className="mt-4 text-caption text-ink-3">
        {m.name} · {fmt.int(m.parameters.value)} {ur ? "پیرامیٹرز" : "parameters"} · Water Cloud A {m.wcm.A.value.toFixed(3)}, B {m.wcm.B.value.toFixed(3)}
      </p>
    </Card>
  );
}

// ---------------------------------------------------------------- assumptions
export function AssumptionsCard({ snap }: { snap: SnapshotV2 }) {
  const { lang } = useUi();
  const ur = lang === "ur";
  const [rows, setRows] = useState<AssumptionRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const c = new AbortController();
    loadAssumptions(snap, c.signal)
      .then(setRows)
      .catch(() => {
        if (!c.signal.aborted) setFailed(true);
      });
    return () => c.abort();
  }, [snap]);
  const sens = snap.sensitivity;
  const base = sens[0]?.base.value ?? 0;
  return (
    <Card title={t("assumptions_title", lang)} subtitle={t("assumptions_sub", lang)} urdu={ur}>
      {sens.length > 0 ? (
        <ChartFrame
          lang={lang}
          title={t("value_per_acre", lang)}
          info={ur ? "ہر مفروضے کو اس کی کم اور زیادہ حد پر رکھ کر پورا موسم دوبارہ چلایا گیا: ایون فیلڈ کا فائدہ (بچائی گئی توانائی اور گندم) روپے فی ایکڑ۔" : "The season replayed at each assumption's low and high end (every second day, 50 scenarios): EvenField's value against usual practice, energy saved plus wheat protected, in rupees per acre."}
          legend={[
            { label: t("low", lang), color: CSS.free, kind: "box" },
            { label: t("high", lang), color: CSS.soil, kind: "box" },
          ]}
          table={{ columns: ["assumption", "low", "high", "value at low", "value at high"], rows: sens.map((s) => [s.label[lang], s.low_value, s.high_value, s.low.value, s.high.value]) }}
        >
          {(ref) => (
            <Tornado
              svgRef={ref}
              base={base}
              fmtV={(v) => fmt.pkr(v)}
              lowLabel={t("low", lang)}
              highLabel={t("high", lang)}
              rows={sens.map((s) => ({ label: s.label[lang], low: s.low.value, high: s.high.value, lowValue: String(s.low_value), highValue: String(s.high_value) }))}
            />
          )}
        </ChartFrame>
      ) : (
        <p className="text-caption text-ink-3">{t("not_available", lang)}</p>
      )}
      <div className="mt-4 border-t border-line pt-2">
        {failed ? (
          <p className={`flex items-start gap-2 text-caption text-ink-2 ${ur ? "urdu flex-row-reverse leading-relaxed" : ""}`} role="status">
            <Icon name="alert" size={14} className="mt-px flex-none text-warning" />
            {t("assumptions_error", lang)}
          </p>
        ) : rows == null ? (
          <div className="flex items-center gap-2" role="status">
            <Bar className="h-4 w-40" />
            <span className="sr-only">{t("assumptions_loading", lang)}</span>
          </div>
        ) : (
          <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="btn btn-quiet -mx-2">
            <Icon name="chevron" size={14} className={`transition-transform duration-150 ${open ? "rotate-180" : ""}`} />
            <span className={ur ? "urdu leading-none" : ""}>{open ? t("assumptions_hide", lang) : t("assumptions_show", lang)}</span>
            <span className="text-ink-3">{rows.length}</span>
          </button>
        )}
        {open && rows && (
          <div className="mt-2 max-h-64 overflow-auto rounded-control border border-line">
            <table className="w-full text-caption">
              <tbody>
                {rows.map((r) => (
                  <tr key={r.name} className="border-t border-line align-top first:border-t-0">
                    <td className="px-2 py-1 font-medium">{r.name.replace(/_/g, " ")}</td>
                    <td className="px-2 py-1">{Array.isArray(r.value) ? (r.value as unknown[]).join(", ") : String(r.value)}</td>
                    <td className="px-2 py-1 text-ink-2">{r.range ? `${r.range[0]}–${r.range[1]}` : ""}</td>
                    <td className="px-2 py-1 text-ink-2">{r.rationale}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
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
    <Card title={t("message_title", lang)} subtitle={t("message_sub", lang)} urdu={ur}>
      <div className="rounded-control border border-line bg-surface-2 p-2" dir={ur ? "rtl" : "ltr"}>
        {/* the cards are 1080 × 1350 (WhatsApp portrait); the size reserves the space, so nothing jumps when it loads */}
        <img src={assetUrl(card)} alt={ur ? "نقشہ کارڈ" : "map card"} width={1080} height={1350} className="mb-2 h-auto w-full rounded-control" loading="lazy" />
        <div className="px-2 pb-1 text-body text-ink">
          {lines.map((ln, i) => (
            <p key={i} className={`${ur ? "urdu leading-[2.1]" : ""} ${i === 0 ? "font-semibold" : "text-ink-2"} ${i > 0 && !ur ? "mt-1" : ""}`}>
              {ln}
            </p>
          ))}
        </div>
      </div>
      <ul className="mt-2 grid grid-cols-3 gap-2" aria-label={t("reply_buttons", lang)}>
        {buttons.map((b) => (
          <li key={b} className={`rounded-control border border-line py-1 text-center text-caption text-ink-2 ${ur ? "urdu leading-normal" : ""}`}>
            {b}
          </li>
        ))}
      </ul>
    </Card>
  );
}
