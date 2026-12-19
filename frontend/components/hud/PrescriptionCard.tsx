"use client";

import Card from "./Card";
import { dayLabel, fmt } from "@/lib/format";
import type { Energy, FieldPlan, Lang, ZonePrescription } from "@/lib/types";

const URGENCY_COLOR = { now: "#ffa156", week: "#cd632d", none: "#75442e", wet: "#338ced" } as const;

function urgency(z: ZonePrescription): keyof typeof URGENCY_COLOR {
  if (!z.irrigate) return z.notes.some((n) => n.includes("wet")) ? "wet" : "none";
  return (z.irrigate_by_lead ?? 99) <= 2 ? "now" : "week";
}

const T = {
  en: {
    title: "Field prescription",
    sub: "per-zone timing, depth and tube-well hours · FAO-56 scheduling on calibrated forecasts",
    none: "no irrigation needed this week",
    wet: "soil is wet: do not irrigate",
    by: "irrigate by",
    total: "This week",
    hours: "pump h",
    energy: { diesel: "Diesel", grid: "Grid", solar: "Solar" },
  },
  ur: {
    title: "کھیت کا نسخہ",
    sub: "ہر حصے کے لیے وقت، مقدار اور ٹیوب ویل کے گھنٹے",
    none: "اس ہفتے پانی کی ضرورت نہیں",
    wet: "زمین گیلی ہے: پانی نہ دیں",
    by: "تک پانی دیں",
    total: "اس ہفتے",
    hours: "گھنٹے",
    energy: { diesel: "ڈیزل", grid: "بجلی", solar: "سولر" },
  },
};

export default function PrescriptionCard({
  plans,
  energy,
  setEnergy,
  lang,
}: {
  plans: Record<Energy, FieldPlan>;
  energy: Energy;
  setEnergy: (e: Energy) => void;
  lang: Lang;
}) {
  const t = T[lang];
  const plan = plans[energy];
  const zones = [...plan.zones].sort((a, b) => (a.irrigate_by_lead ?? 99) - (b.irrigate_by_lead ?? 99));
  const ur = lang === "ur";
  return (
    <Card
      title={t.title}
      subtitle={t.sub}
      right={
        <div className="flex shrink-0 rounded-full border border-white/10 bg-surface p-0.5 text-[11px]">
          {(Object.keys(plans) as Energy[]).map((e) => (
            <button
              key={e}
              type="button"
              onClick={() => setEnergy(e)}
              className={`rounded-full px-2.5 py-1 ${energy === e ? "bg-ink text-page" : "text-ink2 hover:text-ink"} ${ur ? "urdu leading-normal" : ""}`}
            >
              {t.energy[e]}
            </button>
          ))}
        </div>
      }
    >
      <ul className="space-y-2">
        {zones.map((z) => {
          const u = urgency(z);
          return (
            <li key={z.zone_id} className="rounded-xl border border-white/5 bg-surface/70 p-3">
              <div className="flex items-center gap-2">
                <span className="grid h-7 w-7 place-items-center rounded-lg text-[13px] font-bold text-page" style={{ background: URGENCY_COLOR[u] }}>
                  {z.label}
                </span>
                <span className="text-[12px] text-ink2 tabular">{z.area_acres} ac</span>
                <span className={`ml-auto text-[12px] ${ur ? "urdu" : ""}`}>
                  {z.irrigate
                    ? ur
                      ? `${dayLabel(z.irrigate_by_date!, "ur")} ${t.by}`
                      : `${t.by} ${dayLabel(z.irrigate_by_date!, "en")}`
                    : u === "wet"
                      ? t.wet
                      : t.none}
                </span>
              </div>
              {z.irrigate && (
                <dl className="mt-2 grid grid-cols-4 gap-2 text-center tabular">
                  <div>
                    <dt className="text-[10px] text-ink2">mm</dt>
                    <dd className="text-[14px] font-semibold">{z.gross_mm.toFixed(0)}</dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-ink2">L / acre</dt>
                    <dd className="text-[14px] font-semibold">{fmt.int(z.litres_per_acre)}</dd>
                  </div>
                  <div>
                    <dt className={`text-[10px] text-ink2 ${ur ? "urdu leading-none" : ""}`}>{t.hours}</dt>
                    <dd className="text-[14px] font-semibold">{z.source === "canal" ? "canal" : z.pump_hours.toFixed(1)}</dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-ink2">PKR</dt>
                    <dd className="text-[14px] font-semibold">{fmt.int(z.energy_cost_pkr)}</dd>
                  </div>
                </dl>
              )}
              {z.irrigate && (
                <p className={`mt-1.5 text-[10.5px] text-ink2 tabular ${ur ? "urdu text-right leading-relaxed" : ""}`}>
                  {ur ? (
                    <>
                      دن {z.irrigate_by_lead} تک پانی کی کمی کا امکان{" "}
                      <bdi>{fmt.pct(z.stress_probability[(z.irrigate_by_lead ?? 1) - 1])}</bdi>
                      {z.deficit_mm - z.net_mm >= 5 && (
                        <>
                          {" · "}کمی <bdi>{z.deficit_mm.toFixed(0)}</bdi> ملی میٹر میں سے <bdi>{z.net_mm.toFixed(0)}</bdi>{" "}
                          پوری ہو گی، باقی اگلی باری پر
                        </>
                      )}
                    </>
                  ) : (
                    <>
                      stress risk by day {z.irrigate_by_lead}: {fmt.pct(z.stress_probability[(z.irrigate_by_lead ?? 1) - 1])}
                      {z.deficit_mm - z.net_mm >= 5
                        ? ` · refills ${z.net_mm.toFixed(0)} of ${z.deficit_mm.toFixed(0)} mm; rest on a later turn`
                        : z.saved_m3 < 0
                          ? " · deeper than a 75 mm flood"
                          : ""}
                    </>
                  )}
                </p>
              )}
            </li>
          );
        })}
      </ul>
      <p className={`mt-3 text-[11px] text-ink2 tabular ${ur ? "urdu text-right" : ""}`}>
        {t.total}:{" "}
        <bdi dir="ltr">
          {fmt.int(plan.totals.volume_m3)} m³ · {plan.totals.pump_hours.toFixed(1)} h · {fmt.pkr(plan.totals.energy_cost_pkr)}
        </bdi>
      </p>
      {plan.capacity && !plan.capacity.feasible && (
        <p className={`mt-1 text-[11px] text-stress-high tabular ${ur ? "urdu text-right" : ""}`}>
          {ur
            ? `ایک ٹیوب ویل پر تقریباً ${plan.capacity.days_of_pumping} دن: حصہ ${plan.capacity.start_with} سے شروع کریں`
            : `one well needs ~${plan.capacity.days_of_pumping} days: start with zone ${plan.capacity.start_with}, canal turn first`}
        </p>
      )}
    </Card>
  );
}
