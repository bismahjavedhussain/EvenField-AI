"use client";

// The week's plan as a Gantt chart: one row per irrigation unit, pumped water (tube well) in the accent and free
// water (the canal turn) in teal, local time with night hours shaded, a "start here" line, and a status badge saying
// whether every unit is served before its stress day. Totals follow the selected well type. The Diesel / Grid / Solar
// switch and the canal-turn switch select the re-planned variants of WP5. Hovering a row highlights that unit on the
// map and in the water-balance chart, and hovering the map highlights the row.
import Card from "./Card";
import { InfoTip, useWidth } from "../charts/kit";
import Icon from "../ui/Icon";
import Segmented from "../ui/Segmented";
import { CSS } from "@/lib/colors";
import { fmt, hoursSince, whenLabel } from "@/lib/format";
import { CHOSEN_LABEL, t } from "@/lib/i18n";
import { useUi } from "@/lib/state";
import type { SnapshotV2, Variant } from "@/lib/types";

const H = 168; // hours in the plan window

export default function PlanCard({ snap }: { snap: SnapshotV2 }) {
  const ui = useUi();
  const { lang, energy, setEnergy, canal, setCanal, variant, hoverUnit, setHoverUnit, plan, season, day } = ui;
  const ur = lang === "ur";
  const p = (plan === "B2" ? snap.plans_usual[variant] : snap.plans[variant]) ?? snap.plans.diesel;
  const usual = snap.plans_usual[variant] ?? snap.plans_usual.diesel;
  const issued = p.issued;
  const units = snap.units;
  const allServed = Object.values(p.served_before_stress).every((v) => v >= 0.8);
  const cursorH = !season && day > 0 ? hoursSince(`${snap.farm.plan_days[day]}T00:00+05:00`, issued) : 0;
  const tot = p.totals;
  const [box, W] = useWidth();
  const left = 32;
  const rowH = 28;
  const top = 16; // strip above the rows for the "start here" label
  const svgH = top + units.length * rowH + 24;
  const x = (h: number) => left + (Math.max(0, Math.min(h, H)) / H) * (W - left - 4);
  // day boundaries; a label is drawn only where it fits before the right edge
  const dayTicks = snap.farm.plan_days.map((d) => ({ d, h: hoursSince(`${d}T00:00+05:00`, issued) })).filter((v) => v.h >= 0 && v.h <= H);
  const labelFits = (h: number) => x(h) + 44 <= W;
  // a day's width in pixels: when "Wed 11" (or the longer Urdu weekday) does not fit, the label is the date alone
  const fullLabel = x(24) - x(0) >= (ur ? 64 : 46);
  const dayText = (d: string) => (fullLabel ? whenLabel(`${d}T00:00`, lang).split(/[,،]/)[0] : String(Number(d.slice(8, 10))));
  // night hours (18:00 to 06:00 local), shaded so that night runs read at a glance
  const nights = snap.farm.plan_days
    .map((d) => hoursSince(`${d}T18:00+05:00`, issued))
    .map((h0) => [Math.max(0, h0), Math.min(H, h0 + 12)] as const)
    .filter(([a, b]) => b > a);
  const nWell = p.actions.filter((a) => a.source === "tube_well").length;
  const nCanal = p.actions.filter((a) => a.source === "canal").length;

  return (
    <Card
      title={t("plan_title", lang)}
      subtitle={t("plan_sub", lang)}
      urdu={ur}
      right={
        <div className={`flex flex-wrap items-center gap-2 ${ur ? "flex-row-reverse" : ""}`}>
          <Segmented
            lang={lang}
            label={t("energy_source", lang)}
            value={energy}
            onChange={(e) => setEnergy(e as Variant)}
            options={(["diesel", "grid", "solar"] as Variant[]).map((e) => ({ value: e, label: t(e, lang) }))}
          />
          <label className={`flex h-7 cursor-pointer items-center gap-2 text-caption text-ink-2 hover:text-ink ${ur ? "flex-row-reverse urdu leading-none" : ""}`}>
            <input type="checkbox" checked={canal} onChange={(e) => setCanal(e.target.checked)} className="check" />
            {t("canal_switch", lang)}
          </label>
        </div>
      }
    >
      <div
        className={`mb-4 inline-flex items-center gap-2 rounded-control border px-2 py-1 text-caption font-medium ${allServed ? "border-good/40 text-good" : "border-warning/40 text-warning"} ${ur ? "flex-row-reverse" : ""}`}
        role="status"
      >
        <Icon name={allServed ? "check" : "alert"} size={14} />
        <span className={ur ? "urdu leading-none" : ""}>{allServed ? t("served_yes", lang) : t("served_no", lang)}</span>
      </div>
      <div ref={box}>
        <svg viewBox={`0 0 ${W} ${svgH}`} className="block w-full" direction="ltr" role="img" aria-label={`${t("plan_title", lang)}: ${p.actions.length} actions`}>
          {nights.map(([a, b]) => (
            <rect key={a} x={x(a)} y={top} width={x(b) - x(a)} height={units.length * rowH} fill={CSS.surface2} />
          ))}
          {dayTicks.map(({ d, h }) => (
            <g key={d}>
              <line x1={x(h)} x2={x(h)} y1={top} y2={svgH - 18} stroke={CSS.line} strokeWidth={1} />
              {labelFits(h) && (
                <text x={x(h) + 4} y={svgH - 5} fontSize={11} fill={CSS.ink2}>
                  {dayText(d)}
                </text>
              )}
            </g>
          ))}
          {units.map((u, i) => {
            const on = hoverUnit === u.id;
            const y0 = top + i * rowH;
            return (
              <g key={u.id} onMouseEnter={() => setHoverUnit(u.id)} onMouseLeave={() => setHoverUnit(null)}>
                <rect x={0} y={y0 + 1} width={W} height={rowH - 2} fill={on ? CSS.surface3 : "transparent"} rx={4} opacity={on ? 0.7 : 1} />
                <text x={2} y={y0 + 18} fontSize={12} fontWeight={on ? 700 : 620} fill={on ? CSS.ink : CSS.ink2}>
                  {u.id}
                </text>
                {p.actions
                  .filter((a) => a.unit_id === u.id)
                  .sort((a, b) => Number(a.source === "canal") - Number(b.source === "canal")) // canal drawn on top
                  .map((a, k) => {
                    const h0 = hoursSince(a.start, issued);
                    const h1 = hoursSince(a.end, issued);
                    const isCanal = a.source === "canal";
                    // a unit can take pump and canal water in the same hours: canal water is a slimmer bar on top
                    return (
                      <rect
                        key={k}
                        x={x(h0)}
                        y={y0 + (isCanal ? 4 : 6)}
                        width={Math.max(3, x(h1) - x(h0))}
                        height={isCanal ? 8 : rowH - 12}
                        rx={2}
                        fill={isCanal ? CSS.free : CSS.pumped}
                        stroke={isCanal ? CSS.surface1 : on ? CSS.ink : "none"}
                        strokeWidth={isCanal ? 1 : 1.5}
                      >
                        <title>{`${u.id} · ${isCanal ? t("canal", lang) : t("tube_well", lang)} · ${whenLabel(a.start, lang)} → ${whenLabel(a.end, lang)} · ${a.hours_per_killa} ${t("per_killa", lang)} · ${a.gross_mm} mm · ${t("killas", lang)} ${a.killa_labels.join(", ")}`}</title>
                      </rect>
                    );
                  })}
              </g>
            );
          })}
          <line x1={x(cursorH)} x2={x(cursorH)} y1={4} y2={svgH - 18} stroke={CSS.ink} strokeWidth={1.5} />
          <text x={x(cursorH) + 4} y={11} fontSize={11} fontWeight={620} fill={CSS.ink}>
            {cursorH === 0 ? t("start_here", lang) : ""}
          </text>
        </svg>
      </div>
      <div className={`mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-ink-2 ${ur ? "flex-row-reverse urdu leading-snug" : ""}`}>
        <span className="flex items-center gap-2">
          <span className="h-2 w-4 rounded-mark bg-viz-pumped" />
          {t("tube_well", lang)}
        </span>
        <span className="flex items-center gap-2">
          <span className="h-2 w-4 rounded-mark bg-viz-free" />
          {t("canal", lang)}
        </span>
        <span className="flex items-center gap-2">
          <span className="h-2 w-4 rounded-mark border border-line-strong bg-surface-2" />
          {t("night", lang)}
        </span>
      </div>
      {p.policy === "B5" && p.chosen && (
        <p className={`mt-2 text-caption text-ink-2 ${ur ? "urdu text-right leading-snug" : ""}`}>
          {t("plan_chosen", lang)}: <span className="text-ink">{CHOSEN_LABEL[p.chosen]?.[lang] ?? p.chosen.replace(/_/g, " ")}</span>
        </p>
      )}
      <dl className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-control border border-line bg-line">
        {[
          ["pump_hours", `${fmt.one(tot.pump_hours?.value ?? 0)} h`, `${fmt.one(usual.totals.pump_hours?.value ?? 0)} h`],
          [
            "diesel_l",
            energy === "diesel" ? `${fmt.one(tot.fuel_l?.value ?? 0)} L` : `${fmt.int(tot.energy_kwh?.value ?? 0)} kWh`,
            energy === "diesel" ? `${fmt.one(usual.totals.fuel_l?.value ?? 0)} L` : `${fmt.int(usual.totals.energy_kwh?.value ?? 0)} kWh`,
          ],
          ["energy_cost", fmt.pkr(tot.energy_cost_pkr?.value ?? 0), fmt.pkr(usual.totals.energy_cost_pkr?.value ?? 0)],
          ["co2", `${fmt.int(tot.co2_kg?.value ?? 0)} kg`, `${fmt.int(usual.totals.co2_kg?.value ?? 0)} kg`],
        ].map(([k, v, u]) => (
          <div key={k} className={`bg-surface-1 px-2 py-2 ${ur ? "text-right" : ""}`}>
            <dt className={`text-caption text-ink-2 ${ur ? "urdu leading-tight" : ""}`}>{k === "diesel_l" && energy !== "diesel" ? "kWh" : t(k as "pump_hours", lang)}</dt>
            <dd className="mt-1 font-display text-heading font-semibold tracking-display">{v}</dd>
            {plan !== "B2" && (
              <dd className="text-caption text-ink-3">
                <span className={ur ? "urdu" : ""}>{t("usual_short", lang)}</span> {u}
              </dd>
            )}
          </div>
        ))}
      </dl>
      <div className={`mt-2 flex items-center gap-2 text-caption text-ink-2 ${ur ? "flex-row-reverse" : ""}`}>
        <InfoTip
          lang={lang}
          text={
            ur
              ? "منصوبہ: 100 منظرناموں پر MILP تجاویز دیتا ہے اور مکمل FAO-56 سمیولیٹر بہترین منصوبہ چنتا ہے۔ ایک کیوسک ایک گھنٹے میں ایک ایکڑ پر تقریباً 25 ملی میٹر پانی ڈالتا ہے۔"
              : "The stochastic MILP (100 scenarios, HiGHS) proposes plans and the full FAO-56 simulator chooses the one with the lowest expected cost of wheat, energy and stored water. One cusec for an hour puts about 25 mm on an acre."
          }
        />
        <span>
          {nWell} × {t("tube_well", lang)} · {nCanal} × {t("canal", lang)}
        </span>
      </div>
    </Card>
  );
}
