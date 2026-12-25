"use client";

// Overview: what has EvenField done for this farm? One sentence from the confirmed wins beside the farm in today's
// state; the season's key figures as a typographic row; water used through the season with the gap labelled as the
// saving; value per acre and the range it holds; the next irrigation. Claims follow docs/ui/DECISIONS.md (R09).
import { scaleLinear } from "d3-scale";
import { Fragment, useRef, useState, type ReactNode } from "react";
import { area, line } from "d3-shape";
import { ChartFrame, ChartMenu, GridY, Hover, Label, MorphPath, Tip, TipRow, monthTicks, spread, ticks3, useBox } from "../charts/kit";
import FarmFacts from "../FarmFacts";
import { FarmSlot } from "../farm/FarmStage";
import { Stat } from "../ui/Bits";
import { Term } from "../ui/Overlay";
import { CSSV } from "@/lib/colors";
import { cropWords } from "@/lib/crop";
import { dateYear, fmt, monthLabel, whenFull } from "@/lib/format";
import { localName, t, tpl } from "@/lib/i18n";
import { assumption, useData } from "@/lib/data-context";
import { useUi } from "@/lib/store";
import type { Lang, SeasonSeries, SnapshotV2 } from "@/lib/types";

/** A template whose {placeholders} become React nodes. */
function fill(template: string, parts: Record<string, ReactNode>): ReactNode[] {
  return template.split(/(\{\w+\})/g).map((s, i) => {
    const m = s.match(/^\{(\w+)\}$/);
    return <Fragment key={i}>{m ? parts[m[1]] : s}</Fragment>;
  });
}

export default function Overview() {
  const { snap, series, assumptions } = useData();
  const { lang, variant, setTab } = useUi();
  const ur = lang === "ur";
  const d = snap.derived;
  const b2 = d.vs.B2;
  const plan = snap.plans[variant] ?? snap.plans.diesel;
  // the headline follows this farm's own results: never a negative number, always the comparison named
  const wPct = b2.water_saved_pct.value;
  const yPts = b2.yield_secured_points.value;
  const valuePa = b2.value_pkr_per_acre.value;
  // a rain-fed (barani) farm has no well: its headline is what rain alone secured, against what a well would add
  const rainfed = snap.farm.water === "rain-fed";
  const heroKey = rainfed ? "hero_rainfed" : wPct >= 1 ? "hero" : yPts >= 0.1 ? "hero_yield" : valuePa > 0 ? "hero_value" : "hero_even";
  const more = (v: number) => v < 0;
  const notDiesel = Boolean(snap.farm.energy && snap.farm.energy !== "diesel");
  const first = [...plan.actions].sort((a, b) => Date.parse(a.start) - Date.parse(b.start))[0];
  const ym = assumption(assumptions, "expected_yield_maunds_per_acre");
  const cw = cropWords(snap, lang);
  return (
    // three rows: the sentence and the farm, the figures, the season's water; the first and last share the window's height
    // left over 1 : 0.7, each at least as tall as its content, so a short window scrolls the tab rather than squeezing it
    // (DESIGN.md, Layout). Under 1024 px the rows dissolve into one column: sentence, farm, figures two to a row, the
    // season's water, value per acre
    <div className="flex flex-col gap-y-8 lg:min-h-(--tab-h) max-lg:gap-y-6 [@media(max-height:820px)]:gap-y-6">
      <div className="grid grid-cols-12 gap-x-6 lg:flex-[1_1_0px] max-lg:contents">
        <div className="col-span-6 flex flex-col justify-between gap-4 pt-2 pb-2 max-lg:gap-6 max-lg:pt-0">
          <div className="flex flex-col gap-4">
          <FarmFacts snap={snap} lang={lang} />
          <p className={`text-display text-ink proportional-nums ${ur ? "urdu" : ""}`}>
            {fill(tpl(heroKey, lang), {
              season: localName(snap.farm.season, lang),
              harvest: cw.harvest,
              pct: <span dir="ltr">{fmt.pctOf(Math.abs(wPct))}</span>,
              points: <span dir="ltr">{fmt.one(yPts)}</span>,
              value: <span dir="ltr">{fmt.pkr(valuePa)}</span>,
              b0: <span dir="ltr">{fmt.pct(d.yield_secured.B0.value, 1)}</span>,
              b5: <span dir="ltr">{fmt.pct(d.yield_secured.B5.value, 1)}</span>,
              flooding: (
                <Term label={t("more_about", lang, { term: t("flooding", lang) })} about={t("flooding_about", lang)}>
                  {t("flooding", lang)}
                </Term>
              ),
              yield: (
                <Term label={t("more_about", lang, { term: t("yield_secured", lang) })} about={t("yield_about", lang, { ...cw, ym: ym != null ? fmt.one(ym) : "…" })}>
                  <span dir="ltr">{fmt.pct(d.yield_secured.B5.value, 1)}</span>
                </Term>
              ),
            })}
          </p>
          </div>
          {first && (
            <button type="button" onClick={() => setTab("week")} className="group flex flex-col items-start gap-1 text-start">
              <span className={`text-label text-muted ${ur ? "urdu" : ""}`}>{t("next_irrigation", lang)}</span>
              <span className={`text-title text-ink underline-offset-4 group-hover:underline ${ur ? "urdu" : ""}`}>
                {t("next_line", lang, { unit: first.unit_id, when: whenFull(first.start, lang), hours: fmt.num(first.hours_per_killa, first.hours_per_killa % 1 ? 1 : 0) })}
              </span>
            </button>
          )}
        </div>
        <FarmSlot tab="overview" className="col-span-6 lg:min-h-64 max-lg:h-72 md:max-lg:h-96" />
      </div>

      <div className="grid grid-cols-4 gap-6 border-t border-hairline pt-6 lg:flex-none max-lg:grid-cols-2 max-lg:gap-x-4">
        <Stat
          size="numeral"
          number={fmt.int(Math.abs(b2.water_saved_m3.value))}
          unit="m³"
          label={t(more(b2.water_saved_m3.value) ? "water_more" : "water_saved", lang)}
          note={t("vs_water", lang)}
          urdu={ur}
        />
        <Stat
          size="numeral"
          number={fmt.pkr(Math.abs(b2.energy_saved_pkr.value))}
          label={t(more(b2.energy_saved_pkr.value) ? "energy_more" : notDiesel ? "energy_saved" : "diesel_saved", lang)}
          note={notDiesel ? t("vs_water", lang) : t("vs_diesel", lang, { litres: fmt.int(Math.abs(b2.diesel_saved_l.value)) })}
          urdu={ur}
        />
        <Stat
          size="numeral"
          number={fmt.int(Math.abs(b2.co2_avoided_kg.value))}
          unit="kg"
          label={t(more(b2.co2_avoided_kg.value) ? "co2_more" : "co2_avoided", lang)}
          note={t(more(b2.co2_avoided_kg.value) ? "vs_co2_more" : notDiesel ? "vs_water" : "vs_co2", lang)}
          urdu={ur}
        />
        {/* one comparison on every farm, the pilot too: flooding on demand (QA of 25 Dec 2026); the pilot's
            radar-detected season stays in Compare, labelled (docs/farms/DECISIONS.md, M17, M25) */}
        <Stat
          size="numeral"
          number={fmt.pct(d.yield_secured.B5.value, 1)}
          label={t("yield_secured", lang)}
          note={t("vs_yield_flooding", lang, { v: fmt.pct(d.yield_secured.B2.value, 1) })}
          urdu={ur}
        />
      </div>

      <div className="grid grid-cols-12 gap-x-6 lg:flex-[0.7_1_0px] max-lg:contents">
        <div className="col-span-8 lg:min-h-48 max-lg:h-72">{series && <CumulativeWater series={series} saved={b2.water_saved_m3.value} lang={lang} />}</div>
        <ValuePerAcre snap={snap} lang={lang} />
      </div>
    </div>
  );
}

function CumulativeWater({ series, saved, lang }: { series: SeasonSeries; saved: number; lang: Lang }) {
  const [box, { w, h }] = useBox<HTMLDivElement>();
  const svg = useRef<SVGSVGElement | null>(null);
  const [hi, setHi] = useState<number | null>(null);
  const a = series.policies.B2;
  const b = series.policies.B5;
  const n = b.date.length;
  const m = { l: 4, r: w < 480 ? 140 : 150, t: 24, b: 26 }; // a phone keeps just the end labels' width
  const x = scaleLinear().domain([0, n - 1]).range([m.l, Math.max(m.l + 10, w - m.r)]);
  const top = Math.max(...a.cum_water_m3, ...b.cum_water_m3);
  const y = scaleLinear().domain([0, top]).nice(2).range([Math.max(m.t + 10, h - m.b), m.t]);
  const path = (v: number[]) => line<number>().x((_, i) => x(i)).y((d) => y(d))(v) ?? "";
  // the saving, shaded between the two lines
  const gap =
    area<number>()
      .x((_, i) => x(i))
      .y0((_, i) => y(a.cum_water_m3[i]))
      .y1((_, i) => y(b.cum_water_m3[i]))(b.cum_water_m3) ?? "";
  const ya = y(a.cum_water_m3[n - 1]);
  const yb = y(b.cum_water_m3[n - 1]);
  // two-line end labels (name, then amount), kept apart
  const ends = spread([ya - 8, yb - 8], 38, m.t - 6, h - m.b - 30);
  const months = monthTicks(b.date, x);
  const ex = x(n - 1);
  const lx = w < 480 ? 18 : 20; // the end labels' offset from the bracket
  const title = t("water_through", lang);
  return (
    <ChartFrame
      title={title}
      className="h-full"
      menu={
        <ChartMenu
          title={title}
          name="water-through-the-season"
          svg={svg}
          table={{ columns: ["date", `${t("flooding_title", lang)} (m³)`, "EvenField (m³)"], rows: b.date.map((d, i) => [d, a.cum_water_m3[i], b.cum_water_m3[i]]) }}
        />
      }
    >
      <div ref={box} className="absolute inset-0">
        {w > 0 && (
          <svg ref={svg} width={w} height={h} role="img" aria-label={title} direction="ltr">
            <GridY ticks={ticks3(y)} y={y} x0={m.l} x1={ex} format={(v) => fmt.tick(v)} />
            {months.map(({ i, m: ym }) => (
              <text key={ym} x={x(i)} y={h - 6} className="fill-muted text-caption">
                {monthLabel(ym, lang)}
              </text>
            ))}
            <path d={gap} fill={CSSV["water-soft"]} />
            <MorphPath d={path(a.cum_water_m3)} stroke={CSSV.neutral} strokeWidth={2} />
            <MorphPath d={path(b.cum_water_m3)} stroke={CSSV.water} strokeWidth={2.5} />
            {/* the saving: the gap at the season's end, bracketed and labelled */}
            <line x1={ex + 8} x2={ex + 8} y1={ya} y2={yb} stroke={CSSV.water} strokeWidth={1.5} />
            <line x1={ex + 4} x2={ex + 12} y1={ya} y2={ya} stroke={CSSV.water} strokeWidth={1.5} />
            <line x1={ex + 4} x2={ex + 12} y1={yb} y2={yb} stroke={CSSV.water} strokeWidth={1.5} />
            {/* between the curves when there is room; above the upper curve (where nothing is drawn: both only rise) when not */}
            <Label x={ex - 10} y={Math.abs(yb - ya) < 30 ? Math.min(ya, yb) - 8 : (ya + yb) / 2 + 5} anchor="end" tone="ink" weight={600} size="label">
              {t(saved >= 0 ? "saved_amount" : "more_amount", lang, { v: fmt.m3(Math.abs(saved)) })}
            </Label>
            <Label x={ex + lx} y={ends[0] + 4}>{t("flooding_title", lang)}</Label>
            <Label x={ex + lx} y={ends[0] + 21} tone="ink" size="label">
              {fmt.m3(a.cum_water_m3[n - 1])}
            </Label>
            <Label x={ex + lx} y={ends[1] + 4} tone="ink" weight={600}>
              EvenField
            </Label>
            <Label x={ex + lx} y={ends[1] + 21} tone="ink" weight={600} size="label">
              {fmt.m3(b.cum_water_m3[n - 1])}
            </Label>
            <Hover x0={m.l} x1={ex} y0={m.t} y1={h - m.b} n={n} xOf={x} active={hi} onIndex={setHi} />
            {hi != null && (
              <>
                <circle cx={x(hi)} cy={y(a.cum_water_m3[hi])} r={3.5} fill={CSSV.neutral} stroke={CSSV.page} strokeWidth={2} />
                <circle cx={x(hi)} cy={y(b.cum_water_m3[hi])} r={3.5} fill={CSSV.water} stroke={CSSV.page} strokeWidth={2} />
              </>
            )}
          </svg>
        )}
        <Tip show={hi != null} x={hi != null ? x(hi) : 0} y={8} w={w}>
          {hi != null && (
            <>
              <div className="mb-1 font-semibold text-ink">{dateYear(b.date[hi], lang)}</div>
              <TipRow color={CSSV.neutral} label={t("flooding_title", lang)} value={fmt.m3(a.cum_water_m3[hi])} />
              <TipRow color={CSSV.water} label="EvenField" value={fmt.m3(b.cum_water_m3[hi])} />
            </>
          )}
        </Tip>
      </div>
    </ChartFrame>
  );
}

function ValuePerAcre({ snap, lang }: { snap: SnapshotV2; lang: Lang }) {
  const d = snap.derived;
  const v = d.vs.B2.value_pkr_per_acre.value;
  const range = d.value_per_acre?.range;
  const ur = lang === "ur";
  return (
    <div className="col-span-4 flex flex-col justify-center max-lg:border-t max-lg:border-hairline max-lg:pt-6">
      <Stat
        size="numeral"
        number={fmt.pkr(Math.abs(v))}
        unit={range ? `(${fmt.pkr(range.min.value)}–${fmt.int(range.max.value)})` : undefined}
        label={t("value_per_acre", lang)}
        note={t(v >= 0 ? "value_ahead" : "value_behind", lang, cropWords(snap, lang))}
        urdu={ur}
      />
      {range && (
        <div className={`mt-4 text-label text-ink ${ur ? "urdu" : ""}`}>
          <Term label={t("more_about", lang, { term: t("value_per_acre", lang) })} about={t("value_range_about", lang)}>
            {t(range.min.value > 0 ? "value_range" : "value_range_mixed", lang, { n: range.runs.value, min: fmt.pkr(range.min.value), max: fmt.pkr(range.max.value) })}
          </Term>
        </div>
      )}
    </div>
  );
}
