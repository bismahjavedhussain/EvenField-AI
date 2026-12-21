"use client";

// Compare: why is this the better plan? Water used against wheat at risk for every plan, EvenField highlighted, the
// better corner marked and the step from the v1 rule drawn as an arrow; the two ways EvenField wins, two numbers each;
// the scenarios as small panels; the split 3D view of flooding on demand against EvenField on a chosen day.
import { scaleLinear, scaleLog } from "d3-scale";
import { useRef, useState } from "react";
import { ChartFrame, ChartMenu, Label, Tip, TipRow, useBox } from "../charts/kit";
import { FarmSlot } from "../farm/FarmStage";
import { Stat } from "../ui/Bits";
import { Term } from "../ui/Overlay";
import { CSSV } from "@/lib/colors";
import { useData } from "@/lib/data-context";
import { dateLabel, fmt } from "@/lib/format";
import { POLICY_NAME, t } from "@/lib/i18n";
import { useUi } from "@/lib/store";

const ORDER = ["B0", "B1", "F", "oracle", "B4", "B3", "B5", "B2"] as const;
// where each plan's label sits relative to its point (the cluster near the better corner needs hand placement)
const PLACE: Record<string, { dx: number; dy: number; anchor: "start" | "end" }> = {
  B0: { dx: 12, dy: 4, anchor: "start" },
  B1: { dx: 12, dy: 4, anchor: "start" },
  F: { dx: 12, dy: 4, anchor: "start" },
  oracle: { dx: -12, dy: -6, anchor: "end" },
  B4: { dx: -12, dy: 14, anchor: "end" },
  B3: { dx: 12, dy: -8, anchor: "start" },
  B5: { dx: 14, dy: 18, anchor: "start" },
  B2: { dx: -12, dy: 18, anchor: "end" },
};

export default function Compare() {
  return (
    <div className="grid h-full grid-cols-12 grid-rows-[minmax(0,1.05fr)_minmax(0,0.95fr)] gap-x-6 gap-y-8">
      <div className="col-span-7 min-h-0">
        <Frontier />
      </div>
      <div className="col-span-5 flex min-h-0 flex-col justify-center">
        <TwoWays />
      </div>
      <div className="col-span-7 flex min-h-0 flex-col gap-3">
        <FarmSlot tab="compare" className="min-h-0 flex-1" />
        <CompareDay />
      </div>
      <div className="col-span-5 min-h-0">
        <Scenarios />
      </div>
    </div>
  );
}

function Frontier() {
  const { snap } = useData();
  const { lang } = useUi();
  const ur = lang === "ur";
  const [box, { w, h }] = useBox<HTMLDivElement>();
  const svg = useRef<SVGSVGElement | null>(null);
  const [hi, setHi] = useState<string | null>(null);
  const tot = snap.season.totals;
  const pts = ORDER.filter((p) => tot[p]).map((p) => ({ p, x: tot[p].water_m3.value, y: tot[p].wheat_loss_maunds_per_acre.value }));
  const m = { l: 44, r: 24, t: 16, b: 40 };
  const x = scaleLinear().domain([0, Math.max(...pts.map((q) => q.x)) * 1.1]).range([m.l, Math.max(m.l + 10, w - m.r)]);
  const y = scaleLog().domain([0.008, Math.max(...pts.map((q) => q.y)) * 1.8]).range([Math.max(m.t + 10, h - m.b), m.t]);
  const b3 = pts.find((q) => q.p === "B3");
  const b5 = pts.find((q) => q.p === "B5");
  const ys = snap.derived.yield_secured;
  const title = t("frontier_title", lang);
  return (
    <ChartFrame
      title={title}
      className="h-full"
      menu={
        <ChartMenu
          title={title}
          name="water-against-wheat-at-risk"
          svg={svg}
          table={{ columns: ["plan", "water (m³)", "wheat at risk (maunds/acre)", "yield secured (%)"], rows: pts.map((q) => [POLICY_NAME[q.p][lang], q.x, q.y, Math.round(ys[q.p].value * 10000) / 100]) }}
        />
      }
    >
      <div ref={box} className="absolute inset-0">
        {w > 0 && (
          <svg ref={svg} width={w} height={h} role="img" aria-label={title} direction="ltr">
            {/* the better corner: less water and less wheat at risk */}
            <g transform={`translate(${m.l + 8} ${h - m.b - 12})`}>
              <path d="M14 -14 L2 -2 M2 -10 V-2 H10" fill="none" stroke={CSSV.muted} strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round" />
              <Label x={22} y={-4}>
                {t("better_corner", lang)}
              </Label>
            </g>
            {[0.01, 0.1, 1].map((v) => (
              <g key={v}>
                <line x1={m.l} x2={w - m.r} y1={y(v)} y2={y(v)} stroke={CSSV.hairline} shapeRendering="crispEdges" />
                <text x={m.l - 8} y={y(v) + 4} textAnchor="end" className="fill-muted text-caption">
                  {v < 1 ? String(v) : fmt.int(v)}
                </text>
              </g>
            ))}
            {x.ticks(4).map((v) => (
              <text key={v} x={x(v)} y={h - m.b + 18} textAnchor="middle" className="fill-muted text-caption">
                {fmt.tick(v)}
              </text>
            ))}
            <text x={w - m.r} y={h - 4} textAnchor="end" className="fill-muted text-caption">
              {t("axis_water", lang)}
            </text>
            {/* the step from the v1 rule to EvenField */}
            {b3 && b5 && (
              <g>
                <defs>
                  <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                    <path d="M0 0 L10 5 L0 10 Z" fill={CSSV.water} />
                  </marker>
                </defs>
                <path
                  d={`M${x(b3.x) - 4} ${y(b3.y) + 6} Q ${x(b3.x) + 26} ${(y(b3.y) + y(b5.y)) / 2} ${x(b5.x) + 7} ${y(b5.y) - 6}`}
                  fill="none"
                  stroke={CSSV.water}
                  strokeWidth={1.75}
                  markerEnd="url(#arrow)"
                />
              </g>
            )}
            {pts.map((q) => {
              const ef = q.p === "B5";
              const pl = PLACE[q.p];
              return (
                <g key={q.p} onPointerEnter={() => setHi(q.p)} onPointerLeave={() => setHi(null)} className="cursor-default">
                  <circle cx={x(q.x)} cy={y(q.y)} r={14} fill="transparent" />
                  <circle
                    cx={x(q.x)}
                    cy={y(q.y)}
                    r={ef ? 7 : 5}
                    fill={q.p === "oracle" ? CSSV.page : ef ? CSSV.water : CSSV.neutral}
                    stroke={q.p === "oracle" ? CSSV.neutral : CSSV.page}
                    strokeWidth={2}
                  />
                  <Label x={x(q.x) + pl.dx} y={y(q.y) + pl.dy} anchor={pl.anchor} tone={ef ? "ink" : "muted"} weight={ef ? 600 : 400} size={ef ? "label" : "caption"}>
                    {POLICY_NAME[q.p][lang]}
                  </Label>
                </g>
              );
            })}
          </svg>
        )}
        {w > 0 && (
          <div className={`absolute top-0 text-caption text-muted ${ur ? "urdu" : ""}`} style={{ left: m.l - 36 }}>
            <Term label={t("more_about", lang, { term: t("axis_risk", lang) })} about={t("risk_about", lang)}>
              {t("axis_risk", lang)}
            </Term>
          </div>
        )}
        <Tip show={hi != null} x={hi ? x(pts.find((q) => q.p === hi)!.x) : 0} y={hi ? y(pts.find((q) => q.p === hi)!.y) + 12 : 0} w={w}>
          {hi && (
            <>
              <div className="mb-1 font-semibold text-ink">{POLICY_NAME[hi][lang]}</div>
              <TipRow label={t("tip_water", lang)} value={fmt.m3(tot[hi].water_m3.value)} />
              <TipRow label={t("tip_risk", lang)} value={fmt.num(tot[hi].wheat_loss_maunds_per_acre.value, 3)} />
              <TipRow label={t("yield_secured", lang)} value={fmt.pct(ys[hi].value, 1)} />
            </>
          )}
        </Tip>
      </div>
    </ChartFrame>
  );
}

function TwoWays() {
  const { snap } = useData();
  const { lang } = useUi();
  const ur = lang === "ur";
  const d = snap.derived;
  const block = (title: string, about: string, children: React.ReactNode) => (
    <div className="border-t border-hairline pt-6 first:border-t-0 first:pt-0">
      <h3 className={`text-label font-semibold text-ink ${ur ? "urdu" : ""}`}>
        <Term label={t("more_about", lang, { term: title })} about={about}>
          {title}
        </Term>
      </h3>
      <div className="mt-4 grid grid-cols-2 gap-6">{children}</div>
    </div>
  );
  return (
    <div className="flex flex-col gap-6">
      {block(
        t("against_flooding", lang),
        t("flooding_about", lang),
        <>
          <Stat number={fmt.pctOf(d.vs.B2.water_saved_pct.value)} label={t("less_water", lang)} note={<span dir="ltr">{fmt.m3(d.vs.B2.water_saved_m3.value)}</span>} urdu={ur} />
          <Stat number={fmt.pkr(d.vs.B2.energy_saved_pkr.value)} label={t("less_diesel", lang)} note={<span dir="ltr">{fmt.int(d.vs.B2.diesel_saved_l.value)} L</span>} urdu={ur} />
        </>,
      )}
      {block(
        t("against_actual", lang),
        t("actual_about", lang),
        <>
          <Stat number={fmt.pct(d.yield_secured.B5.value, 1)} label={t("yield_secured", lang)} note={t("yield_vs", lang, { v: fmt.pct(d.yield_secured.F.value, 1) })} urdu={ur} />
          <Stat number={fmt.two(d.vs.F.wheat_protected_maunds_per_acre.value)} label={t("more_wheat", lang)} urdu={ur} />
        </>,
      )}
    </div>
  );
}

function Scenarios() {
  const { snap } = useData();
  const { lang } = useUi();
  const ur = lang === "ur";
  return (
    <section className="flex h-full min-h-0 flex-col" aria-label={t("scenarios_title", lang)}>
      <h3 className={`text-title ${ur ? "urdu" : ""}`}>{t("scenarios_title", lang)}</h3>
      <div className="mt-2 flex min-h-0 flex-1 flex-col justify-around">
        {snap.scenarios.map((s) => (
          <div key={s.id} className="flex items-center justify-between gap-4 border-b border-hairline py-4 last:border-b-0">
            <span className={`min-w-0 text-label text-ink ${ur ? "urdu" : ""}`}>{s.label[lang]}</span>
            <span className="flex shrink-0 items-baseline gap-4 text-end">
              <span>
                <span dir="ltr" className="block text-title text-ink tabular-nums">
                  {fmt.pkr(s.metrics["b5_vs_b2.rupees_per_acre"].value)}
                </span>
                <span className={`block text-caption text-muted ${ur ? "urdu" : ""}`}>{t("per_acre_short", lang)}</span>
              </span>
              <span>
                <span dir="ltr" className="block text-title text-ink tabular-nums">
                  {fmt.m3(s.metrics["b5_vs_b2.water_m3"].value)}
                </span>
                <span className={`block text-caption text-muted ${ur ? "urdu" : ""}`}>{t("water_saved_short", lang)}</span>
              </span>
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}

function CompareDay() {
  const { series } = useData();
  const { lang, compareDay, setCompareDay } = useUi();
  if (!series) return null;
  const dates = series.policies.B5.date;
  const d = Math.min(compareDay, dates.length - 1);
  return (
    <div className="flex items-center gap-4">
      <span className={`text-label text-muted ${lang === "ur" ? "urdu" : ""}`}>{t("compare_day", lang)}</span>
      <input
        type="range"
        min={0}
        max={dates.length - 1}
        value={d}
        onChange={(e) => setCompareDay(Number(e.target.value))}
        aria-label={t("compare_day", lang)}
        aria-valuetext={dateLabel(dates[d], lang)}
        className="h-1 min-w-0 flex-1 accent-[var(--water)]"
        dir="ltr"
      />
      <span className="w-14 shrink-0 text-end text-label font-semibold text-ink tabular-nums">{dateLabel(dates[d], lang)}</span>
    </div>
  );
}
