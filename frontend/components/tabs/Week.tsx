"use client";

// This week: what should the farmer do, and when? The farm with the 7-day scrubber and Play; the plan as a timeline per
// unit (tube well and canal colours, night shading, a "now" line; a bar focuses its unit on the farm); the "Tonight"
// panel with the next action, the energy and canal controls and the week's pump hours, diesel and cost; each unit's
// chance of stress as a compact strip; the farmer's WhatsApp message in a sheet.
import { scaleLinear } from "d3-scale";
import { MessageCircle, Pause, Play } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { ChartFrame, ChartMenu, Tip, TipRow, useBox } from "../charts/kit";
import { FarmSlot } from "../farm/FarmStage";
import { planLabel } from "../farm/frames";
import { Toggle, Tween } from "../ui/Bits";
import { Term } from "../ui/Overlay";
import Segmented from "../ui/Segmented";
import { CSSV } from "@/lib/colors";
import { assumption, useData } from "@/lib/data-context";
import { NB, addDays, dayLabel, fmt, hoursSince, listLabel, timeLabel, weekdayLong, weekdayShort, whenDay, whenFull } from "@/lib/format";
import { count, rtl, t } from "@/lib/i18n";
import { useUi } from "@/lib/store";
import type { ActionV2, Lang, Variant } from "@/lib/types";

const H = 168; // the plan's window, in hours from the issue time

/** A chance-of-stress cell's colour: the amber of mild stress, mixed into the fill by the chance. */
const chanceColour = (p: number) => `color-mix(in oklab, var(--stress-mild) ${Math.round(Math.min(1, p * 1.2) * 100)}%, var(--fill))`;

/** The farmer's message, ready to send from WhatsApp (wa.me opens the app on a phone, WhatsApp Web elsewhere). */
const whatsappLink = (text: string) => `https://wa.me/?text=${encodeURIComponent(text)}`;

export default function Week() {
  const { snap } = useData();
  // on a phone the plan is as tall as its units need (title, a 30 px row per unit, day names, legend)
  const planH = { "--plan-h": `${Math.max(176, 100 + 30 * snap.units.length)}px` } as React.CSSProperties;
  return (
    // the farm's row takes the window's height left over by the plan's row, and is at least as tall as "Tonight", so a
    // short window scrolls the tab rather than squeezing it (DESIGN.md, Layout). Under 1024 px the rows dissolve into
    // one column: the farm and its days, "Tonight", the plan, the chance of stress
    <div className="flex flex-col gap-y-6 lg:min-h-(--tab-h)">
      <div className="grid grid-cols-12 gap-x-6 lg:flex-[1_1_0px] max-lg:contents">
        <div className="col-span-8 flex flex-col gap-3">
          <FarmSlot tab="week" className="flex-1 lg:min-h-72 max-lg:h-72 max-lg:flex-none md:max-lg:h-96" />
          <DayScrubber />
        </div>
        {/* "Tonight" fills the row beside the farm; the chance strip sits beside the plan, both read per unit and day */}
        <div className="col-span-4 max-lg:order-first">
          <Tonight />
        </div>
      </div>
      <div className="grid grid-cols-12 gap-x-6 lg:flex-none max-lg:contents">
        <div className="col-span-8 h-48 max-lg:h-(--plan-h)" style={planH}>
          <PlanTimeline />
        </div>
        <div className="col-span-4 flex flex-col justify-end">
          <ChanceStrip />
        </div>
      </div>
    </div>
  );
}

function DayScrubber() {
  const { snap } = useData();
  const { lang, day, setDay, playing, setPlaying } = useUi();
  const ur = lang === "ur";
  const days = [snap.farm.t0, ...snap.farm.lead_dates];
  const on = playing === "week";
  // the plan runs 168 hours from its issue time; the chance grid and these chips are its 7 forecast days (QA 8)
  const issued = snap.farm.issued;
  const end = `${addDays(snap.farm.t0, 7)}${issued.slice(10)}`;
  return (
    <div className="flex flex-col gap-2">
    <p className={`text-caption text-muted ${ur ? "urdu" : ""}`}>{t("week_window", lang, { when: whenFull(issued, lang), end: whenFull(end, lang) })}</p>
    {snap.farm.water === "rain-fed" && <p className={`text-caption font-semibold text-badge-warn-text ${ur ? "urdu" : ""}`}>{t("rainfed_week", lang)}</p>}
    <div className="flex items-center gap-4 max-lg:flex-wrap max-lg:gap-3">
      <button
        type="button"
        onClick={() => setPlaying(on ? null : "week")}
        className="flex h-9 shrink-0 items-center gap-2 rounded-pill bg-ink px-4 text-label font-semibold text-page transition-opacity hover:opacity-90"
      >
        {on ? <Pause size={14} strokeWidth={2.5} /> : <Play size={14} strokeWidth={2.5} />}
        <span className={ur ? "urdu leading-none" : ""}>{on ? t("pause", lang) : t("play", lang)}</span>
      </button>
      <div className="grid flex-1 grid-cols-8 gap-1 max-lg:basis-full" role="group" aria-label={t("tab_week", lang)} dir="ltr">
        {days.map((iso, i) => (
          <button
            key={iso}
            type="button"
            aria-pressed={day === i}
            onClick={() => {
              setPlaying(null);
              setDay(i);
            }}
            className={`flex h-9 items-center justify-center gap-2 rounded-control text-label transition-colors max-md:h-12 max-md:flex-col max-md:gap-0 max-md:text-caption ${day === i ? "bg-surface font-semibold text-ink shadow-float" : "text-muted hover:bg-fill hover:text-ink"}`}
          >
            <span className={ur ? "urdu leading-none" : ""}>{i === 0 ? t("now", lang) : weekdayShort(iso, lang)}</span>
            {i > 0 && <span className="font-semibold">{Number(iso.slice(8, 10))}</span>}
          </button>
        ))}
      </div>
    </div>
    </div>
  );
}

function Tonight() {
  const { snap, assumptions } = useData();
  const { lang, energy, setEnergy, canal, setCanal, variant, setSheet } = useUi();
  const ur = lang === "ur";
  const plan = snap.plans[variant] ?? snap.plans.diesel;
  const acts = useMemo(() => [...plan.actions].sort((a, b) => Date.parse(a.start) - Date.parse(b.start)), [plan]);
  const first = acts[0];
  const issued = plan.issued;
  const today = first ? first.start.slice(0, 10) === issued.slice(0, 10) : true;
  const when = first ? (hoursSince(first.start, issued) < 1 ? t("now", lang) : today && Number(timeLabel(first.start).slice(0, 2)) >= 18 ? t("tonight", lang) : weekdayLong(first.start, lang)) : "";
  const tot = plan.totals;
  const onTime = snap.derived.week.units_on_time[variant]?.B5.value ?? 0;
  const nUnits = snap.derived.week.units.value;
  // units not watered before they stress (the one served threshold, M05), in the order the plan starts them
  const served = assumption(assumptions, "served_threshold") ?? 0.5;
  const startOf = (id: string) => Date.parse(acts.find((x) => x.unit_id === id)?.start ?? "") || Infinity;
  const late = snap.units.filter((u) => (plan.served_before_stress[u.id] ?? 1) < served).sort((a, b) => startOf(a.id) - startOf(b.id) || 0);
  const diesel = energy === "diesel";
  return (
    <section className="flex h-full flex-col justify-between gap-6 rounded-panel bg-surface p-6 shadow-float" aria-label={when}>
      {first && (
        <div>
          <div className={`text-ink ${ur ? "urdu text-stat" : "text-display"}`}>
            {t("starts_at", lang, { unit: first.unit_id, time: today ? timeLabel(first.start) : whenDay(first.start, lang) })}
          </div>
          {/* the message buttons go under the hours where the panel is too narrow for both (1024 to about 1300 px) */}
          <div className="mt-2 flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
            <div className="min-w-40 flex-1">
              <div className={`text-body text-ink ${ur ? "urdu" : ""}`}>{t("per_killa", lang, { h: fmt.num(first.hours_per_killa, first.hours_per_killa % 1 ? 1 : 0) })}</div>
              <div className={`text-label text-muted ${ur ? "urdu" : ""}`}>{t("depth", lang, { mm: fmt.int(first.gross_mm), killas: first.killa_labels.length > 4 ? `${first.killa_labels.slice(0, 3).join(", ")} …` : first.killa_labels.join(", ") })}</div>
            </div>
            <div className="ms-auto flex shrink-0 flex-col items-end gap-2">
              <button
                type="button"
                data-shot="open-message"
                onClick={() => setSheet("message")}
                className="h-9 shrink-0 rounded-pill bg-fill px-4 text-label font-semibold text-ink transition-colors hover:bg-hairline"
              >
                <span className={ur ? "urdu leading-none" : ""}>{t("message", lang)}</span>
              </button>
              {snap.advisory[lang] && (
                <a
                  href={whatsappLink(snap.advisory[lang]!)}
                  target="_blank"
                  rel="noopener noreferrer"
                  data-shot="share-whatsapp"
                  className="flex h-8 items-center gap-2 rounded-pill px-3 text-label font-semibold text-water-text transition-colors hover:bg-water-soft"
                >
                  <MessageCircle size={14} strokeWidth={2.25} aria-hidden />
                  <span className={ur ? "urdu leading-none" : ""}>{t("share_whatsapp", lang)}</span>
                </a>
              )}
            </div>
          </div>
          <p className={`mt-6 text-body text-ink ${ur ? "urdu" : ""}`}>
            <Term label={t("tab_week", lang)} about={t("on_time_about", lang, { hours: fmt.int(snap.plans_usual.diesel.totals.pump_hours?.value ?? 0), share: fmt.pct(assumption(assumptions, "unit_stress_area_share") ?? 0.1, 0) })}>
              {nUnits === 1
                ? t(onTime >= 1 ? "one_on_time" : "one_late", lang)
                : onTime >= nUnits
                  ? nUnits === 2
                    ? t("both_on_time", lang)
                    : t("all_on_time", lang, { n: count(nUnits, lang) })
                  : onTime === 1
                    ? t("some_on_time_one", lang, { n: count(nUnits, lang) })
                    : onTime === 0
                      ? t("some_on_time_none", lang, { n: count(nUnits, lang) })
                      : t("some_on_time", lang, { k: count(onTime, lang, true), n: count(nUnits, lang) })}
            </Term>{" "}
            {late.length > 0 && nUnits > 1 && <span>{t("one_at_a_time", lang)} </span>}
            {late.map((u) => {
              const a = acts.find((x) => x.unit_id === u.id);
              if (!a) return null;
              const prev = [...new Set(acts.filter((x) => Date.parse(x.start) < Date.parse(a.start)).map((x) => x.unit_id))];
              return (
                <span key={u.id}>
                  {/* a late unit that starts first has no units before it to name */}
                  {prev.length
                    ? t("late_unit", lang, { unit: u.id, when: whenDay(a.start, lang), prev: listLabel(prev, lang) })
                    : t("late_unit_first", lang, { unit: u.id, when: whenDay(a.start, lang) })}{" "}
                </span>
              );
            })}
          </p>
        </div>
      )}
      <div className="flex flex-col gap-6">
        <div className="flex flex-wrap items-center gap-4">
          <Segmented
            label={t("energy_source", lang)}
            value={energy}
            onChange={(e) => setEnergy(e as Variant)}
            options={(["diesel", "grid", "solar"] as Variant[]).map((e) => ({ value: e, label: t(e, lang), urdu: ur, shot: `energy-${e}`, dot: `var(--energy-${e})` }))}
          />
          <label className="flex items-center gap-2">
            <Toggle checked={canal} onChange={setCanal} label={t("canal_turn", lang)} shot="canal-toggle" />
            <span className={`text-label text-ink ${ur ? "urdu" : ""}`}>{t("canal_turn", lang)}</span>
          </label>
        </div>
        {/* three figures to a row, two where the panel is narrow (1024 to about 1200 px) */}
        <dl className="grid grid-cols-[repeat(auto-fit,minmax(6rem,1fr))] gap-4">
          {[
            [t("pump_hours", lang), <Tween key="h" value={tot.pump_hours?.value ?? 0} format={(v) => `${fmt.int(v)} h`} />],
            diesel
              ? [t("fuel", lang), <Tween key="f" value={tot.fuel_l?.value ?? 0} format={(v) => `${fmt.int(v)} L`} />]
              : [t("electricity", lang), <Tween key="e" value={tot.energy_kwh?.value ?? 0} format={(v) => `${fmt.int(v)} kWh`} />],
            [t("energy_cost", lang), <Tween key="c" value={tot.energy_cost_pkr?.value ?? 0} format={(v) => fmt.pkr(v)} />],
          ].map(([label, value], i) => (
            <div key={i} className="min-w-0">
              <dt className={`text-label text-muted ${ur ? "urdu" : ""}`}>{label}</dt>
              <dd className="mt-1 text-title text-ink">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

function ChanceStrip() {
  const { snap } = useData();
  const { lang, variant, day } = useUi();
  const ur = lang === "ur";
  const [cell, setCell] = useState<{ u: string; d: number; p: number; x: number; y: number } | null>(null);
  const label = planLabel(variant, "B5");
  const get = (u: string, d: number) => {
    const p = snap.probabilities.find((x) => x.name === "unit_stressed" && x.plan === label && x.unit_id === u && x.lead_day === d)?.value;
    return typeof p === "number" ? p : NaN;
  };
  return (
    <section className="relative flex flex-col" aria-label={t("chance_title", lang)}>
      <h3 className={`text-label font-semibold text-ink ${ur ? "urdu" : ""}`}>{t("chance_title", lang)}</h3>
      <div className="mt-3 grid grid-cols-[2.5rem_repeat(7,minmax(0,1fr))] gap-1" dir="ltr">
        <span />
        {snap.farm.lead_dates.map((d, i) => (
          <span key={d} className={`flex flex-col text-center text-caption ${day === i + 1 ? "font-semibold text-ink" : "text-muted"} ${ur ? "urdu leading-tight" : ""}`}>
            {weekdayShort(d, lang)} <span className="tabular-nums">{Number(d.slice(8, 10))}</span>
          </span>
        ))}
        {snap.units.map((u) => (
          <div key={u.id} className="contents">
            <span className="self-center text-label font-semibold text-ink">{u.id}</span>
            {snap.farm.lead_dates.map((d, i) => {
              const p = get(u.id, i + 1);
              return (
                <span
                  key={d}
                  className="h-6 rounded-chip ring-1 ring-hairline ring-inset"
                  style={{ background: Number.isFinite(p) ? chanceColour(p) : undefined }}
                  onPointerEnter={(e) => {
                    const r = (e.currentTarget.parentElement as HTMLElement).getBoundingClientRect();
                    const c = e.currentTarget.getBoundingClientRect();
                    setCell({ u: u.id, d: i, p, x: c.left - r.left + c.width / 2, y: c.top - r.top + 30 });
                  }}
                  onPointerLeave={() => setCell(null)}
                />
              );
            })}
          </div>
        ))}
      </div>
      {/* the scale: the cells' colour from no chance to certain stress, as the cells are drawn */}
      <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-caption text-muted" dir="ltr">
        <span className="tabular-nums">0{NB}%</span>
        <span className="flex h-2 w-24 overflow-hidden rounded-pill ring-1 ring-hairline ring-inset" aria-hidden>
          {[0, 0.2, 0.4, 0.6, 0.8, 1].map((p) => (
            <span key={p} className="flex-1" style={{ background: chanceColour(p) }} />
          ))}
        </span>
        <span className="tabular-nums">100{NB}%</span>
        <span className={`ms-2 max-md:ms-0 max-md:basis-full ${ur ? "urdu" : ""}`} dir={ur ? "rtl" : "ltr"}>
          {t("chance_scale", lang)}
        </span>
      </div>
      <Tip show={cell != null} x={cell?.x ?? 0} y={cell?.y ?? 0} w={360}>
        {cell && <div className="text-ink">{t("chance_cell", lang, { unit: cell.u, day: dayLabel(snap.farm.lead_dates[cell.d], lang), p: fmt.prob(cell.p) })}</div>}
      </Tip>
    </section>
  );
}

function PlanTimeline() {
  const { snap } = useData();
  const { lang, variant, day, setFocusUnit, focusUnit } = useUi();
  const [box, { w, h }] = useBox<HTMLDivElement>();
  const svg = useRef<SVGSVGElement | null>(null);
  const [tip, setTip] = useState<{ a: ActionV2; x: number; y: number } | null>(null);
  const plan = snap.plans[variant] ?? snap.plans.diesel;
  const issued = plan.issued;
  const order = useMemo(() => {
    const first = new Map<string, number>();
    for (const a of plan.actions) first.set(a.unit_id, Math.min(first.get(a.unit_id) ?? Infinity, Date.parse(a.start)));
    return [...snap.units].sort((a, b) => (first.get(a.id) ?? Infinity) - (first.get(b.id) ?? Infinity)).map((u) => u.id);
  }, [plan, snap.units]);
  const m = { l: 40, r: 8, t: 22, b: 22 };
  const x = scaleLinear().domain([0, H]).range([m.l, Math.max(m.l + 10, w - m.r)]);
  const rowH = Math.max(18, Math.min(30, (h - m.t - m.b) / Math.max(order.length, 1)));
  const nights = snap.farm.plan_days.map((d) => hoursSince(`${d}T18:00+05:00`, issued)).map((a) => [Math.max(0, a), Math.min(H, a + 12)] as const).filter(([a, b]) => b > a);
  const ticks = snap.farm.plan_days.map((d) => ({ d, hr: hoursSince(`${d}T00:00+05:00`, issued) })).filter((v) => v.hr > 0 && v.hr < H);
  // each day is named at the middle of the part of it the window shows, where there is room
  const dayNames = snap.farm.plan_days
    .map((d) => {
      const a = Math.max(0, hoursSince(`${d}T00:00+05:00`, issued));
      const b = Math.min(H, hoursSince(`${d}T00:00+05:00`, issued) + 24);
      return { d, a, b };
    })
    .filter(({ a, b }) => b > a && x(b) - x(a) >= (w < 480 ? 36 : 48)); // a phone's days are narrower
  const nowH = day === 0 ? 0 : hoursSince(`${snap.farm.plan_days[day]}T00:00+05:00`, issued);
  const title = t("plan_title", lang);
  return (
    <ChartFrame
      title={title}
      className="h-full"
      footer={<Legend lang={lang} canal={plan.actions.some((a) => a.source === "canal")} />}
      menu={
        <ChartMenu
          title={title}
          name="this-weeks-plan"
          svg={svg}
          table={{ columns: ["unit", "source", "start", "end", "hours per killa", "mm"], rows: plan.actions.map((a) => [a.unit_id, a.source, a.start, a.end, a.hours_per_killa, a.gross_mm]) }}
        />
      }
    >
      <div ref={box} className="absolute inset-0">
        {w > 0 && (
          <svg ref={svg} width={w} height={h} role="img" aria-label={title} direction="ltr">
            {nights.map(([a, b]) => (
              <rect key={a} x={x(a)} y={m.t} width={x(b) - x(a)} height={order.length * rowH} fill={CSSV["night-idle"]} fillOpacity={0.5} />
            ))}
            {ticks.map(({ d, hr }) => (
              <line key={d} x1={x(hr)} x2={x(hr)} y1={m.t} y2={m.t + order.length * rowH} stroke={CSSV.hairline} />
            ))}
            {dayNames.map(({ d, a, b }) => (
              <text key={d} x={(x(a) + x(b)) / 2} y={m.t + order.length * rowH + 16} textAnchor="middle" className={`text-caption ${d === snap.farm.plan_days[day] ? "fill-ink" : "fill-muted"}`}>
                {rtl(dayLabel(d, lang))}
              </text>
            ))}
            {order.map((u, r) => (
              <g key={u} opacity={focusUnit && focusUnit !== u ? 0.4 : 1}>
                <text x={0} y={m.t + r * rowH + rowH / 2 + 4} className="fill-ink text-label" fontWeight={600}>
                  {u}
                </text>
                {plan.actions
                  .filter((a) => a.unit_id === u)
                  .sort((a, b) => Number(a.source === "canal") - Number(b.source === "canal"))
                  .map((a, k) => {
                    const x0 = x(hoursSince(a.start, issued));
                    const x1 = x(hoursSince(a.end, issued));
                    const canal = a.source === "canal";
                    const bh = canal ? rowH * 0.32 : rowH * 0.56;
                    return (
                      <rect
                        key={k}
                        x={x0}
                        y={m.t + r * rowH + (rowH - bh) / 2}
                        width={Math.max(3, x1 - x0)}
                        height={bh}
                        rx={bh / 2}
                        fill={canal ? CSSV.canal : CSSV.water}
                        stroke={canal ? CSSV.page : "none"}
                        strokeWidth={canal ? 1.5 : 0}
                        className="cursor-pointer"
                        onClick={() => setFocusUnit(focusUnit === u ? null : u)}
                        onPointerEnter={() => setTip({ a, x: (x0 + x1) / 2, y: m.t + r * rowH + rowH })}
                        onPointerLeave={() => setTip(null)}
                      >
                        <title>{t("focus_hint", lang, { unit: u })}</title>
                      </rect>
                    );
                  })}
              </g>
            ))}
            <line x1={x(nowH)} x2={x(nowH)} y1={m.t - 4} y2={m.t + order.length * rowH} stroke={CSSV.ink} strokeWidth={1.5} />
            {day === 0 && (
              <text x={x(nowH)} y={m.t - 8} textAnchor="middle" className="fill-ink text-caption" fontWeight={600}>
                {t("now", lang)}
              </text>
            )}
          </svg>
        )}
        <Tip show={tip != null} x={tip?.x ?? 0} y={tip?.y ?? 0} w={w}>
          {tip && (
            <>
              <div className="mb-1 font-semibold text-ink">
                {tip.a.unit_id}, {tip.a.source === "canal" ? t("canal_turn", lang) : t("tube_well", lang)}
              </div>
              <TipRow label={whenDay(tip.a.start, lang)} value={timeLabel(tip.a.end)} />
              <TipRow label={t("per_killa", lang, { h: fmt.num(tip.a.hours_per_killa, 1) })} value={`${fmt.int(tip.a.gross_mm)} mm`} />
            </>
          )}
        </Tip>
      </div>
    </ChartFrame>
  );
}

function Legend({ lang, canal }: { lang: Lang; canal: boolean }) {
  const ur = lang === "ur";
  const item = (swatch: string, label: string) => (
    <span className="flex items-center gap-2">
      <span className={`h-2 w-4 rounded-pill ${swatch}`} />
      <span className={ur ? "urdu" : ""}>{label}</span>
    </span>
  );
  return (
    <div className="mt-2 flex items-center gap-4 text-caption text-muted">
      {item("bg-water", t("tube_well", lang))}
      {canal && item("bg-canal", t("canal_turn", lang))}
      {item("bg-night-idle/50", t("night", lang))}
    </div>
  );
}
