"use client";

// Compare: why is this the better plan? Water used against wheat at risk for every plan, EvenField highlighted, the
// better corner marked and the step from the v1 rule drawn as an arrow; the two ways EvenField wins, two numbers each;
// the scenarios as small panels; the split 3D view of flooding on demand against EvenField on a chosen day.
import { scaleLinear, scaleLog } from "d3-scale";
import { useMemo, useRef, useState } from "react";
import { ChartFrame, ChartMenu, Label, Tip, TipRow, useBox } from "../charts/kit";
import { placeLabels } from "../charts/place";
import { FarmSlot } from "../farm/FarmStage";
import { Stat } from "../ui/Bits";
import { Term } from "../ui/Overlay";
import { CSSV } from "@/lib/colors";
import { cropId, cropWords } from "@/lib/crop";
import { useData } from "@/lib/data-context";
import { dateLabel, fmt } from "@/lib/format";
import { POLICY_NAME, t } from "@/lib/i18n";
import { useUi } from "@/lib/store";

const ORDER = ["B0", "B1", "F", "oracle", "B4", "B3", "B5", "B2"] as const;
// where each plan's label is tried first, relative to its point; placeLabels moves it where the plans cluster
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
  const { snap } = useData();
  const scen = snap.scenarios.length > 0; // scenarios are run on the pilot farm
  return (
    // two rows sharing the window's height 1.05 : 0.95, each at least as tall as its content, so a short window scrolls
    // the tab rather than squeezing it (DESIGN.md, Layout). Under 1024 px the rows dissolve into one column: the plans
    // chart, the two ways EvenField wins, the split farm with its day, the scenarios
    <div className="flex flex-col gap-y-8 lg:min-h-(--tab-h)">
      <div className="grid grid-cols-12 gap-x-6 lg:flex-[1.05_1_0px] max-lg:contents">
        <div className="col-span-7 lg:min-h-72 max-lg:h-80">
          <Frontier />
        </div>
        <div className={`col-span-5 flex flex-col ${scen ? "justify-center" : "justify-start pt-12 max-lg:pt-0"}`}>
          <TwoWays />
        </div>
      </div>
      <div className="grid grid-cols-12 gap-x-6 lg:flex-[0.95_1_0px] max-lg:contents">
        <div className="col-span-7 flex flex-col gap-3">
          <FarmSlot tab="compare" className="flex-1 lg:min-h-64 max-lg:h-64 max-lg:flex-none md:max-lg:h-96" />
          <CompareDay />
        </div>
        {scen && (
          <div className="col-span-5">
            <Scenarios />
          </div>
        )}
      </div>
    </div>
  );
}

function Frontier() {
  const { snap } = useData();
  const { lang } = useUi();
  const ur = lang === "ur";
  const cw = cropWords(snap, lang);
  const [box, { w, h }] = useBox<HTMLDivElement>();
  const svg = useRef<SVGSVGElement | null>(null);
  const [hi, setHi] = useState<string | null>(null);
  const tot = snap.season.totals;
  const pts = ORDER.filter((p) => tot[p]).map((p) => ({ p, x: tot[p].water_m3.value, y: tot[p].wheat_loss_maunds_per_acre.value }));
  const m = { l: 44, r: 24, t: 16, b: 40 };
  const x = scaleLinear().domain([0, Math.max(...pts.map((q) => q.x)) * 1.1]).range([m.l, Math.max(m.l + 10, w - m.r)]);
  // the log axis starts just below the smallest loss (a plan can lose almost nothing); zero sits on the floor
  const positive = pts.map((q) => q.y).filter((v) => v > 0);
  const floor = Math.max(0.0005, Math.min(0.008, (positive.length ? Math.min(...positive) : 0.008) * 0.6));
  const yRaw = scaleLog().domain([floor, Math.max(...pts.map((q) => q.y)) * 1.8]).range([Math.max(m.t + 10, h - m.b), m.t]);
  const y = (v: number) => yRaw(Math.max(v, floor));
  const grid = [0.001, 0.01, 0.1, 1].filter((v) => v >= floor && v <= yRaw.domain()[1]);
  const b3 = pts.find((q) => q.p === "B3");
  const b5 = pts.find((q) => q.p === "B5");
  // the step from the v1 rule to EvenField, mirrored when EvenField uses more water than the v1 rule, so the arrow always
  // leaves the v1 point toward it
  const arrow = (() => {
    if (!b3 || !b5) return null;
    const dir = b5.x < b3.x ? 1 : -1;
    return { a: [x(b3.x) - 4 * dir, y(b3.y) + 6], c: [x(b3.x) + 26 * dir, (y(b3.y) + y(b5.y)) / 2], b: [x(b5.x) + 7 * dir, y(b5.y) - 6] };
  })();
  const along = (s: number) => (arrow ? [0, 1].map((k) => (1 - s) ** 2 * arrow.a[k] + 2 * (1 - s) * s * arrow.c[k] + s ** 2 * arrow.b[k]) : [0, 0]);
  // labels: every farm's plans cluster differently, so they are placed around the points (components/charts/place.ts),
  // off the axis title, the corner note and the arrow; placed again only when the chart's size, language or farm changes
  const labels = useMemo(
    () =>
      placeLabels(
        pts.map((q) => ({ id: q.p, px: x(q.x), py: y(q.y), r: q.p === "B5" ? 7 : 5, width: POLICY_NAME[q.p][lang].length * (q.p === "B5" ? 7.6 : 6.4), ...PLACE[q.p], strong: q.p === "B5" })),
        { x0: 2, x1: w - 2, y0: 0, y1: h - m.b + 8 },
        [
          { x0: 0, x1: m.l - 36 + t("axis_risk", lang, cw).length * 6.4, y0: 0, y1: 18 },
          { x0: m.l + 8, x1: m.l + 30 + t("better_corner", lang, cw).length * 6.4, y0: h - m.b - 28, y1: h - m.b - 12 },
          ...(arrow ? Array.from({ length: 11 }, (_, i) => along((i + 1) / 12)).map(([ax, ay]) => ({ x0: ax - 3, x1: ax + 3, y0: ay - 3, y1: ay + 3 })) : []),
        ],
      ),
    // the points, the scales and the arrow all follow from these
    [w, h, lang, tot],
  );
  const ys = snap.derived.yield_secured;
  const title = t("frontier_title", lang, cw);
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
                {t("better_corner", lang, cw)}
              </Label>
            </g>
            {grid.map((v) => (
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
            {arrow && (
              <g>
                <defs>
                  <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                    <path d="M0 0 L10 5 L0 10 Z" fill={CSSV.water} />
                  </marker>
                </defs>
                <path d={`M${arrow.a[0]} ${arrow.a[1]} Q ${arrow.c[0]} ${arrow.c[1]} ${arrow.b[0]} ${arrow.b[1]}`} fill="none" stroke={CSSV.water} strokeWidth={1.75} markerEnd="url(#arrow)" />
              </g>
            )}
            {pts.map((q) => {
              const ef = q.p === "B5";
              const lead = labels[q.p].leader;
              return (
                <g key={q.p} onPointerEnter={() => setHi(q.p)} onPointerLeave={() => setHi(null)} className="cursor-default">
                  <circle cx={x(q.x)} cy={y(q.y)} r={14} fill="transparent" />
                  {/* a label placed away from its point, in a cluster, leads to it */}
                  {lead && <line x1={lead[0]} y1={lead[1]} x2={lead[2]} y2={lead[3]} stroke={CSSV.muted} strokeWidth={1} />}
                  <circle
                    cx={x(q.x)}
                    cy={y(q.y)}
                    r={ef ? 7 : 5}
                    fill={q.p === "oracle" ? CSSV.page : ef ? CSSV.water : CSSV.neutral}
                    stroke={q.p === "oracle" ? CSSV.neutral : CSSV.page}
                    strokeWidth={2}
                  />
                  <Label x={labels[q.p].x} y={labels[q.p].y} anchor={labels[q.p].anchor} tone={ef ? "ink" : "muted"} weight={ef ? 600 : 400} size={ef ? "label" : "caption"}>
                    {POLICY_NAME[q.p][lang]}
                  </Label>
                </g>
              );
            })}
          </svg>
        )}
        {w > 0 && (
          <div className={`absolute top-0 text-caption text-muted ${ur ? "urdu" : ""}`} style={{ left: m.l - 36 }}>
            <Term label={t("more_about", lang, { term: t("axis_risk", lang, cw) })} about={t("risk_about", lang, cw)}>
              {t("axis_risk", lang, cw)}
            </Term>
          </div>
        )}
        <Tip show={hi != null} x={hi ? x(pts.find((q) => q.p === hi)!.x) : 0} y={hi ? y(pts.find((q) => q.p === hi)!.y) + 12 : 0} w={w}>
          {hi && (
            <>
              <div className="mb-1 font-semibold text-ink">{POLICY_NAME[hi][lang]}</div>
              <TipRow label={t("tip_water", lang)} value={fmt.m3(tot[hi].water_m3.value)} />
              <TipRow label={t("tip_risk", lang, cw)} value={fmt.num(tot[hi].wheat_loss_maunds_per_acre.value, 3)} />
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
  const cw = cropWords(snap, lang);
  const d = snap.derived;
  const notDiesel = Boolean(snap.farm.energy && snap.farm.energy !== "diesel");
  // the farm's radar-detected season is a headline comparison only where it was reviewed: the pilot (D36, M17)
  const reviewed = snap.farm.kind === "pilot" || !snap.farm.kind;
  const block = (title: string, about: string, children: React.ReactNode, note?: React.ReactNode) => (
    <div className="border-t border-hairline pt-6 first:border-t-0 first:pt-0">
      <h3 className={`text-label font-semibold text-ink ${ur ? "urdu" : ""}`}>
        <Term label={t("more_about", lang, { term: title })} about={about}>
          {title}
        </Term>
      </h3>
      <div className="mt-4 grid grid-cols-2 gap-6">{children}</div>
      {note && <p className={`mt-3 text-caption text-muted ${ur ? "urdu" : ""}`}>{note}</p>}
    </div>
  );
  // what drives the saving (QA 7): how often usual practice flooded, how deep, and how much of it drained away
  const b2t = snap.season.totals.B2;
  // irrigation_events counts the days with any water pumped (decision/replay.py), not separate floods
  const drivers =
    b2t?.irrigation_events && b2t?.water_mm
      ? t(b2t.deep_percolation_mm ? (cropId(snap) === "rice" ? "drivers_line_rice" : "drivers_line") : "drivers_line_nodp", lang, {
          n: fmt.int(b2t.irrigation_events.value as number),
          mm: `${fmt.int(b2t.water_mm.value as number)} mm`,
          dp: b2t.deep_percolation_mm ? `${fmt.int(b2t.deep_percolation_mm.value as number)} mm` : "",
        })
      : undefined;
  return (
    <div className="flex flex-col gap-6">
      {block(
        t("against_flooding", lang),
        t("flooding_about", lang),
        <>
          <Stat
            number={fmt.pctOf(Math.abs(d.vs.B2.water_saved_pct.value))}
            label={t(d.vs.B2.water_saved_pct.value >= 0 ? "less_water" : "more_water", lang)}
            note={<span dir="ltr">{fmt.m3(Math.abs(d.vs.B2.water_saved_m3.value))}</span>}
            urdu={ur}
          />
          <Stat
            number={fmt.pkr(Math.abs(d.vs.B2.energy_saved_pkr.value))}
            label={t(d.vs.B2.energy_saved_pkr.value >= 0 ? (notDiesel ? "less_energy" : "less_diesel") : notDiesel ? "more_energy" : "more_diesel", lang)}
            note={notDiesel ? undefined : <span dir="ltr">{fmt.int(Math.abs(d.vs.B2.diesel_saved_l.value))} L</span>}
            urdu={ur}
          />
        </>,
        drivers,
      )}
      {/* one comparison on every farm (QA 6): flooding on demand; the pilot's radar-detected season, reviewed only
          there (D36, M17), is one labelled line under it */}
      {block(
        t("wheat_against_flooding", lang, cw),
        t("wheat_flooding_about", lang, cw),
        <>
          <Stat number={fmt.pct(d.yield_secured.B5.value, 1)} label={t("yield_secured", lang)} note={t("yield_vs", lang, { ...cw, v: fmt.pct(d.yield_secured.B2.value, 1) })} urdu={ur} />
          <Stat
            number={fmt.two(Math.abs(d.vs.B2.wheat_protected_maunds_per_acre.value))}
            label={t(d.vs.B2.wheat_protected_maunds_per_acre.value >= 0 ? "more_wheat" : "less_wheat", lang, cw)}
            urdu={ur}
          />
        </>,
        reviewed ? (
          <Term label={t("more_about", lang, { term: t("against_actual", lang) })} about={t("actual_about", lang)}>
            {t("actual_line", lang, { ...cw, f: fmt.pct(d.yield_secured.F.value, 1), b5: fmt.pct(d.yield_secured.B5.value, 1) })}
          </Term>
        ) : undefined,
      )}
    </div>
  );
}

function Scenarios() {
  const { snap } = useData();
  const { lang } = useUi();
  const ur = lang === "ur";
  return (
    <section className="flex h-full flex-col max-lg:h-auto" aria-label={t("scenarios_title", lang)}>
      <h3 className={`text-title ${ur ? "urdu" : ""}`}>{t("scenarios_title", lang)}</h3>
      <div className="mt-2 flex flex-1 flex-col justify-around">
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
