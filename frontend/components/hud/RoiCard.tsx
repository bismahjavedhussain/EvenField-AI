"use client";

import Card from "./Card";
import { fmt } from "@/lib/format";
import type { Energy, FieldPlan, Lang } from "@/lib/types";

export default function RoiCard({ plans, energy, lang }: { plans: Record<Energy, FieldPlan>; energy: Energy; lang: Lang }) {
  const plan = plans[energy];
  const t = plan.totals;
  const pctWater = t.baseline_volume_m3 > 0 ? t.saved_m3 / t.baseline_volume_m3 : 0;
  const energies = Object.keys(plans) as Energy[];
  const maxCost = Math.max(1, ...energies.map((e) => plans[e].totals.baseline_cost_pkr));
  const ur = lang === "ur";
  const name = { diesel: ur ? "ڈیزل" : "diesel", grid: ur ? "بجلی" : "grid", solar: ur ? "سولر" : "solar" };
  return (
    <Card
      title={ur ? "پانی اور روپے کی بچت" : "Water & PKR return"}
      subtitle={
        ur
          ? "پورے کھیت میں 75 ملی میٹر کی عام آبپاشی کے مقابلے میں"
          : "vs the usual uniform 75 mm flood of the whole field · live OGRA diesel and NEPRA tariff"
      }
    >
      <div className="grid grid-cols-3 gap-2 tabular">
        <div className="rounded-xl bg-surface/70 p-3">
          <p className="text-[10px] text-ink2">{t.saved_m3 >= 0 ? (ur ? "پانی بچا" : "water saved") : ur ? "اضافی پانی" : "extra water"}</p>
          <p className="text-[19px] font-semibold leading-tight">{fmt.int(Math.abs(t.saved_m3))} m³</p>
          <p className="text-[10.5px] text-ink2">
            {t.baseline_volume_m3 <= 0
              ? ur ? "اس ہفتے آبپاشی نہیں" : "no flood due"
              : t.saved_m3 >= 0
                ? `${fmt.pct(pctWater)} ${ur ? "کم" : "less"}`
                : ur ? "کمی 75 ملی میٹر سے زیادہ" : "deficit beyond a 75 mm flood"}
          </p>
        </div>
        <div className="rounded-xl bg-surface/70 p-3">
          <p className="text-[10px] text-ink2">{t.saved_pkr >= 0 ? (ur ? "روپے بچے" : "energy cost saved") : ur ? "اضافی خرچ" : "extra energy cost"}</p>
          <p className="text-[19px] font-semibold leading-tight">{fmt.pkr(Math.abs(t.saved_pkr))}</p>
          <p className="text-[10.5px] text-ink2">{name[energy]}</p>
        </div>
        <div className="rounded-xl bg-surface/70 p-3">
          <p className="text-[10px] text-ink2">CO₂</p>
          <p className="text-[19px] font-semibold leading-tight">{fmt.int(Math.abs(t.saved_co2_kg))} kg</p>
          <p className="text-[10.5px] text-ink2">{t.saved_co2_kg >= 0 ? (ur ? "کم اخراج" : "avoided") : ur ? "اضافی اخراج" : "extra"}</p>
        </div>
      </div>
      <div className="mt-3 space-y-1.5">
        {energies.map((e) => {
          const p = plans[e].totals;
          return (
            <div key={e} className="grid grid-cols-[52px_1fr] items-center gap-2 text-[11px]">
              <span className={`text-ink2 ${ur ? "urdu leading-tight" : ""}`}>{name[e]}</span>
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <div className="h-2 rounded-sm bg-[#6b6b6b]" style={{ width: `${(100 * p.baseline_cost_pkr) / maxCost}%` }} />
                  <span className="tabular text-ink2">{fmt.int(p.baseline_cost_pkr)}</span>
                </div>
                <div className="flex items-center gap-2">
                  <div className="h-2 rounded-sm bg-accent" style={{ width: `${(100 * p.energy_cost_pkr) / maxCost}%` }} />
                  <span className="tabular">{fmt.int(p.energy_cost_pkr)}</span>
                </div>
              </div>
            </div>
          );
        })}
        <p className="pt-1 text-[10.5px] text-ink2">
          {ur ? "سرمئی = عام آبپاشی · نیلا = ایون فیلڈ (روپے)" : "grey = usual flood · blue = EvenField (PKR this week) · solar: free at the margin, value is water discipline"}
        </p>
      </div>
    </Card>
  );
}
