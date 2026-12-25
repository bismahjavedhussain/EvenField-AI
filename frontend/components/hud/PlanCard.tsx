"use client";

// The week's plan as a Gantt chart: one row per irrigation unit, a colour per water source (tube well, canal), local
// time, a "start here" line, and a badge saying whether every unit is served before its stress day. Totals follow the
// selected well type. The Diesel / Grid / Solar toggle and the canal-turn switch select the re-planned variants of WP5.
// Hovering a bar highlights that unit on the map and in the water-balance chart, and hovering the map highlights the row.
import Card from "./Card";
import { InfoTip } from "../charts/kit";
import { CANAL, UNIT_COLORS, WATER } from "@/lib/colors";
import { fmt, hoursSince, whenLabel } from "@/lib/format";
import { CHOSEN_LABEL, t } from "@/lib/i18n";
import { useUi } from "@/lib/state";
import type { SnapshotV2, Variant } from "@/lib/types";

export default function PlanCard({ snap }: { snap: SnapshotV2 }) {
  const ui = useUi();
  const { lang, energy, setEnergy, canal, setCanal, variant, hoverUnit, setHoverUnit, plan, season, day } = ui;
  const ur = lang === "ur";
  const p = (plan === "B2" ? snap.plans_usual[variant] : snap.plans[variant]) ?? snap.plans.diesel;
  const usual = snap.plans_usual[variant] ?? snap.plans_usual.diesel;
  const H = 168;
  const issued = p.issued;
  const units = snap.units;
  const allServed = Object.values(p.served_before_stress).every((v) => v >= 0.8);
  const cursorH = !season && day > 0 ? hoursSince(`${snap.farm.plan_days[day]}T00:00+05:00`, issued) : 0;
  const tot = p.totals;
  const W = 360;
  const left = 34;
  const rowH = 22;
  const top = 12; // strip above the rows for the "start here" label
  const svgH = top + units.length * rowH + 22;
  const x = (h: number) => left + (Math.max(0, Math.min(h, H)) / H) * (W - left - 6);
  const dayTicks = snap.farm.plan_days.map((d) => ({ d, h: hoursSince(`${d}T00:00+05:00`, issued) })).filter((v) => v.h >= 0 && v.h <= H);

  return (
    <Card
      title={t("plan_title", lang)}
      subtitle={t("plan_sub", lang)}
      right={
        <div className="flex flex-col items-end gap-1">
          <div className="flex rounded-full border border-white/10 bg-surface p-0.5 text-[11px]" role="group" aria-label="energy">
            {(["diesel", "grid", "solar"] as Variant[]).map((e) => (
              <button
                key={e}
                type="button"
                aria-pressed={energy === e}
                onClick={() => setEnergy(e)}
                className={`rounded-full px-2 py-0.5 ${energy === e ? "bg-ink text-page" : "text-ink2 hover:text-ink"} ${ur ? "urdu leading-normal" : ""}`}
              >
                {t(e, lang)}
              </button>
            ))}
          </div>
          <label className={`flex cursor-pointer items-center gap-1.5 text-[10.5px] text-ink2 ${ur ? "urdu" : ""}`}>
            <input type="checkbox" checked={canal} onChange={(e) => setCanal(e.target.checked)} className="accent-[#7ad7c7]" />
            {t("canal_switch", lang)}
          </label>
        </div>
      }
    >
      <div className={`mb-2 inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium ${allServed ? "bg-[#5cc98b]/15 text-[#8fe0ae]" : "bg-[#f5902a]/15 text-[#ffc27a]"} ${ur ? "urdu leading-normal" : ""}`}>
        {allServed ? "✓" : "!"} {allServed ? t("served_yes", lang) : t("served_no", lang)}
      </div>
      <svg viewBox={`0 0 ${W} ${svgH}`} className="w-full" direction="ltr" role="img" aria-label={`${t("plan_title", lang)}: ${p.actions.length} actions`}>
        {dayTicks.map(({ d, h }) => (
          <g key={d}>
            <line x1={x(h)} x2={x(h)} y1={top} y2={svgH - 14} stroke="#303030" strokeWidth={0.6} />
            <text x={x(h) + 2} y={svgH - 4} fontSize={8.5} fill="#a3a3a3">
              {whenLabel(`${d}T00:00`, lang).split(/[,،]/)[0]}
            </text>
          </g>
        ))}
        {units.map((u, i) => (
          <g key={u.id} onMouseEnter={() => setHoverUnit(u.id)} onMouseLeave={() => setHoverUnit(null)}>
            <rect x={0} y={top + i * rowH + 1} width={W} height={rowH - 2} fill={hoverUnit === u.id ? "rgba(255,255,255,0.06)" : "transparent"} rx={4} />
            <text x={2} y={top + i * rowH + 14} fontSize={10.5} fontWeight={700} fill={UNIT_COLORS[u.color_index % 4]}>
              {u.id}
            </text>
            {p.actions
              .filter((a) => a.unit_id === u.id)
              .sort((a, b) => Number(a.source === "canal") - Number(b.source === "canal")) // canal drawn on top
              .map((a, k) => {
                const h0 = hoursSince(a.start, issued);
                const h1 = hoursSince(a.end, issued);
                const canal = a.source === "canal";
                // a unit can take pump and canal water in the same hours: canal water is a slimmer bar on top
                return (
                  <rect key={k} x={x(h0)} y={top + i * rowH + (canal ? 3 : 4)} width={Math.max(2, x(h1) - x(h0))} height={canal ? 7 : rowH - 8} rx={canal ? 2 : 3}
                    fill={canal ? CANAL : WATER} stroke={canal ? "#141414" : hoverUnit === u.id ? "#efefef" : "none"} strokeWidth={canal ? 0.8 : 1}>
                    <title>{`${u.id} · ${a.source === "canal" ? t("canal", lang) : t("tube_well", lang)} · ${whenLabel(a.start, lang)} → ${whenLabel(a.end, lang)} · ${a.hours_per_killa} ${t("per_killa", lang)} · ${a.gross_mm} mm · ${t("killas", lang)} ${a.killa_labels.join(", ")}`}</title>
                  </rect>
                );
              })}
          </g>
        ))}
        <line x1={x(cursorH)} x2={x(cursorH)} y1={3} y2={svgH - 14} stroke="#efefef" strokeWidth={1.5} />
        <text x={x(cursorH) + 3} y={9} fontSize={8.5} fill="#efefef">
          {cursorH === 0 ? t("start_here", lang) : ""}
        </text>
      </svg>
      <div className={`mt-1 flex gap-3 text-[10.5px] text-ink2 ${ur ? "flex-row-reverse urdu" : ""}`}>
        <span><span className="mr-1 inline-block h-2 w-3 rounded-sm align-middle" style={{ background: WATER }} />{t("tube_well", lang)}</span>
        <span><span className="mr-1 inline-block h-2 w-3 rounded-sm align-middle" style={{ background: CANAL }} />{t("canal", lang)}</span>
        {p.policy === "B5" && p.chosen && (
          <span className={ur ? "mr-auto" : "ml-auto"}>
            {t("plan_chosen", lang)}: {CHOSEN_LABEL[p.chosen]?.[lang] ?? p.chosen.replace(/_/g, " ")}
          </span>
        )}
      </div>
      <dl className="mt-3 grid grid-cols-4 gap-2 border-t border-white/10 pt-2.5 text-[11px]">
        {[
          ["pump_hours", `${fmt.one(tot.pump_hours?.value ?? 0)} h`, `${fmt.one(usual.totals.pump_hours?.value ?? 0)} h`],
          ["diesel_l", energy === "diesel" ? `${fmt.one(tot.fuel_l?.value ?? 0)} L` : `${fmt.int(tot.energy_kwh?.value ?? 0)} kWh`,
            energy === "diesel" ? `${fmt.one(usual.totals.fuel_l?.value ?? 0)} L` : `${fmt.int(usual.totals.energy_kwh?.value ?? 0)} kWh`],
          ["energy_cost", fmt.pkr(tot.energy_cost_pkr?.value ?? 0), fmt.pkr(usual.totals.energy_cost_pkr?.value ?? 0)],
          ["co2", `${fmt.int(tot.co2_kg?.value ?? 0)} kg`, `${fmt.int(usual.totals.co2_kg?.value ?? 0)} kg`],
        ].map(([k, v, u]) => (
          <div key={k}>
            <dt className={`text-ink2 ${ur ? "urdu leading-tight" : ""}`}>{k === "diesel_l" && energy !== "diesel" ? "kWh" : t(k as "pump_hours", lang)}</dt>
            <dd className="tabular text-[13.5px] font-semibold">{v}</dd>
            {plan !== "B2" && (
              <dd className="tabular text-[10px] text-ink2">
                <span className={ur ? "urdu" : ""}>{t("usual_short", lang)}</span> {u}
              </dd>
            )}
          </div>
        ))}
      </dl>
      <div className="mt-2 flex items-center gap-1.5 text-[10.5px] text-ink2">
        <InfoTip
          lang={lang}
          text={
            ur
              ? "منصوبہ: 100 منظرناموں پر MILP تجاویز دیتا ہے اور مکمل FAO-56 سمیولیٹر بہترین منصوبہ چنتا ہے۔ ایک کیوسک ایک گھنٹے میں ایک ایکڑ پر تقریباً 25 ملی میٹر پانی ڈالتا ہے۔"
              : "The stochastic MILP (100 scenarios, HiGHS) proposes plans and the full FAO-56 simulator chooses the one with the lowest expected cost of wheat, energy and stored water. One cusec for an hour puts about 25 mm on an acre."
          }
        />
        <span className="tabular">
          {p.actions.filter((a) => a.source === "tube_well").length} × {t("tube_well", lang)} · {p.actions.filter((a) => a.source === "canal").length} × {t("canal", lang)}
        </span>
      </div>
    </Card>
  );
}
