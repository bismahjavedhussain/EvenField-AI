"use client";

// Season: how did the whole season go? Soil water through Rabi 2025–26 under EvenField and under flooding on demand,
// with the stress line and both plans' waterings; water used per month, each month's saving labelled; cumulative
// diesel cost and CO2; "Play the season" on the farm. The chart's cursor and the farm move together.
import { scaleBand, scaleLinear } from "d3-scale";
import { line } from "d3-shape";
import { Pause, Play } from "lucide-react";
import { useRef, useState } from "react";
import { ChartFrame, ChartMenu, GridY, Hover, Label, MorphPath, Tip, TipRow, barUp, monthTicks, spread, ticks3, useBox } from "../charts/kit";
import { FarmSlot } from "../farm/FarmStage";
import { Term } from "../ui/Overlay";
import { CSSV } from "@/lib/colors";
import { cropId, cropWords } from "@/lib/crop";
import { useData } from "@/lib/data-context";
import { dateLabel, dateYear, fmt, monthLabel } from "@/lib/format";
import { localName, t } from "@/lib/i18n";
import { useUi } from "@/lib/store";
import type { Lang, SeasonSeries } from "@/lib/types";

export default function Season() {
  const { series } = useData();
  return (
    // two rows sharing the window's height 1.25 : 0.75, each at least as tall as its content, so a short window scrolls
    // the tab rather than squeezing it (DESIGN.md, Layout). Under 1024 px the rows dissolve into one column: soil water,
    // the farm with its season slider, water per month, cost and CO2
    <div className="flex flex-col gap-y-8 lg:min-h-(--tab-h)">
      <div className="grid grid-cols-12 gap-x-6 lg:flex-[1.25_1_0px] max-lg:contents">
        <div className="col-span-8 lg:min-h-72 max-lg:h-80">{series && <SoilWater series={series} />}</div>
        <div className="col-span-4 flex flex-col gap-3">
          <FarmSlot tab="season" className="flex-1 lg:min-h-56 max-lg:h-64 max-lg:flex-none md:max-lg:h-96" />
          {series && <SeasonControls series={series} />}
        </div>
      </div>
      <div className="grid grid-cols-12 gap-x-6 lg:flex-[0.75_1_0px] max-lg:contents">
        <div className="col-span-7 lg:min-h-48 max-lg:h-64">
          <MonthlyBars />
        </div>
        <div className="col-span-5 lg:min-h-48 max-lg:h-72">{series && <DieselAndCo2 series={series} />}</div>
      </div>
    </div>
  );
}

function SoilWater({ series }: { series: SeasonSeries }) {
  const { lang, seasonDay, setSeasonDay, setPlaying } = useUi();
  const { snap } = useData();
  const [box, { w, h }] = useBox<HTMLDivElement>();
  const svg = useRef<SVGSVGElement | null>(null);
  const [hi, setHi] = useState<number | null>(null);
  const a = series.policies.B2;
  const b = series.policies.B5;
  const n = b.date.length;
  const lanes = 30;
  const m = { l: 4, r: w < 480 ? 128 : 168, t: 24, b: 34 + lanes }; // the end labels need less room on a phone
  const x = scaleLinear().domain([0, n - 1]).range([m.l, Math.max(m.l + 10, w - m.r)]);
  const top = Math.max(...a.dr_mean, ...b.dr_mean, ...b.raw_mean) * 1.06;
  const y = scaleLinear().domain([0, top]).nice(3).range([Math.max(m.t + 10, h - m.b), m.t]);
  const path = (v: number[]) => line<number>().x((_, i) => x(i)).y((d) => y(d))(v) ?? "";
  const ex = x(n - 1);
  const ends = spread([y(a.dr_mean[n - 1]), y(b.dr_mean[n - 1]), y(b.raw_mean[n - 1])], 22, m.t, h - m.b);
  const months = monthTicks(b.date, x);
  const cur = Math.min(seasonDay, n - 1);
  const laneY = (k: number) => h - 26 - lanes + 6 + k * 13;
  const title = t("soil_title", lang);
  return (
    <ChartFrame
      title={title}
      className="h-full"
      menu={
        <ChartMenu
          title={title}
          name="soil-water-through-the-season"
          svg={svg}
          table={{
            columns: ["date", `${t("flooding_title", lang)} (mm)`, "EvenField (mm)", `${t("stress_line", lang)} (mm)`, `${t("waterings", lang)}, ${t("flooding", lang)} (mm)`, `${t("waterings", lang)}, EvenField (mm)`],
            rows: b.date.map((d, i) => [d, a.dr_mean[i], b.dr_mean[i], b.raw_mean[i], a.irrigation_mm[i], b.irrigation_mm[i]]),
          }}
        />
      }
    >
      <div ref={box} className="absolute inset-0">
        {w > 0 && (
          <svg
            ref={svg}
            width={w}
            height={h}
            role="img"
            aria-label={title}
            direction="ltr"
            onClick={() => {
              if (hi != null) {
                setPlaying(null);
                setSeasonDay(hi);
              }
            }}
          >
            <GridY ticks={ticks3(y)} y={y} x0={m.l} x1={ex} format={(v) => (v === 0 ? "" : v === y.domain()[1] ? `${fmt.int(v)} mm` : fmt.int(v))} />
            {months.map(({ i, m: ym }) => (
              <text key={ym} x={x(i)} y={h - 6} className="fill-muted text-caption">
                {monthLabel(ym, lang)}
              </text>
            ))}
            {/* the waterings, one lane per plan */}
            {[
              [a.irrigation_mm, CSSV.neutral],
              [b.irrigation_mm, CSSV.water],
            ].map(([vals, c], k) =>
              (vals as number[]).map((v, i) => (v > 0 ? <rect key={`${k}-${i}`} x={x(i) - 1.5} y={laneY(k)} width={3} height={9} rx={1.5} fill={c as string} /> : null)),
            )}
            <MorphPath d={path(b.raw_mean)} stroke={CSSV.gold} strokeWidth={1.5} strokeDasharray="5 4" />
            <MorphPath d={path(a.dr_mean)} stroke={CSSV.neutral} strokeWidth={2} />
            <MorphPath d={path(b.dr_mean)} stroke={CSSV.water} strokeWidth={2.5} />
            <line x1={x(cur)} x2={x(cur)} y1={m.t} y2={laneY(1) + 9} stroke={CSSV.ink} strokeWidth={1.25} />
            <circle cx={x(cur)} cy={y(b.dr_mean[cur])} r={4} fill={CSSV.water} stroke={CSSV.page} strokeWidth={2} />
            <Label x={ex + 12} y={ends[0] + 4}>
              {t("flooding_title", lang)}
            </Label>
            <Label x={ex + 12} y={ends[1] + 4} tone="ink" weight={600}>
              EvenField
            </Label>
            <Label x={ex + 12} y={laneY(0) + 13}>
              {t("waterings", lang)}
            </Label>
            <Hover x0={m.l} x1={ex} y0={m.t} y1={h - m.b} n={n} xOf={x} active={hi} onIndex={setHi} />
          </svg>
        )}
        {w > 0 && (
          <div className={`absolute flex items-center gap-2 text-caption text-muted ${lang === "ur" ? "urdu" : ""}`} style={{ left: ex + 12, top: ends[2] - 9 }}>
            <span className="w-3 border-t-2 border-dashed border-gold" aria-hidden />
            <Term label={t("more_about", lang, { term: t("stress_line", lang) })} about={t(cropId(snap) === "rice" ? "stress_line_about_rice" : "stress_line_about", lang, cropWords(snap, lang))}>
              {t("stress_line", lang)}
            </Term>
          </div>
        )}
        <Tip show={hi != null} x={hi != null ? x(hi) : 0} y={8} w={w}>
          {hi != null && (
            <>
              <div className="mb-1 font-semibold text-ink">{dateYear(b.date[hi], lang)}</div>
              <TipRow color={CSSV.water} label="EvenField" value={`${fmt.int(b.dr_mean[hi])} mm`} />
              <TipRow color={CSSV.neutral} label={t("flooding_title", lang)} value={`${fmt.int(a.dr_mean[hi])} mm`} />
              <TipRow color={CSSV.gold} label={t("stress_line", lang)} value={`${fmt.int(b.raw_mean[hi])} mm`} />
            </>
          )}
        </Tip>
      </div>
    </ChartFrame>
  );
}

function SeasonControls({ series }: { series: SeasonSeries }) {
  const { snap } = useData();
  const { lang, seasonDay, setSeasonDay, playing, setPlaying } = useUi();
  const ur = lang === "ur";
  const n = series.policies.B5.date.length;
  const d = Math.min(seasonDay, n - 1);
  const on = playing === "season";
  return (
    <div className="flex items-center gap-4">
      <button
        type="button"
        data-shot="play-season"
        onClick={() => {
          if (!on && d >= n - 1) setSeasonDay(0);
          setPlaying(on ? null : "season");
        }}
        className="flex h-9 shrink-0 items-center gap-2 rounded-pill bg-ink px-4 text-label font-semibold text-page transition-opacity hover:opacity-90"
      >
        {on ? <Pause size={14} strokeWidth={2.5} /> : <Play size={14} strokeWidth={2.5} />}
        <span className={ur ? "urdu leading-none" : ""}>{on ? t("pause", lang) : t("play_season", lang)}</span>
      </button>
      <input
        type="range"
        min={0}
        max={n - 1}
        value={d}
        onChange={(e) => {
          setPlaying(null);
          setSeasonDay(Number(e.target.value));
        }}
        aria-label={localName(snap.farm.season, lang)}
        aria-valuetext={dateLabel(series.policies.B5.date[d], lang)}
        className="h-1 min-w-0 flex-1 accent-[var(--water)]"
        dir="ltr"
      />
      <span className="w-14 shrink-0 text-end text-label font-semibold text-ink tabular-nums">{dateLabel(series.policies.B5.date[d], lang)}</span>
    </div>
  );
}

function MonthlyBars() {
  const { snap } = useData();
  const { lang } = useUi();
  const [box, { w, h }] = useBox<HTMLDivElement>();
  const svg = useRef<SVGSVGElement | null>(null);
  const [hi, setHi] = useState<number | null>(null);
  const mon = snap.derived.season.monthly;
  const rows = mon.months.value
    .map((m, i) => ({ m, a: mon.water_m3.B2.value[i], b: mon.water_m3.B5.value[i], s: mon.saving_m3.value[i] }))
    .filter((r) => r.a > 0 || r.b > 0);
  const m = { l: 4, r: 4, t: 30, b: 22 };
  const x = scaleBand<string>().domain(rows.map((r) => r.m)).range([m.l, Math.max(m.l + 10, w - m.r)]).paddingInner(0.32).paddingOuter(0.1);
  const top = Math.max(...rows.flatMap((r) => [r.a, r.b]));
  const y = scaleLinear().domain([0, top]).nice(2).range([Math.max(m.t + 10, h - m.b), m.t]);
  const bw = Math.min(56, x.bandwidth() / 2 - 1);
  const off = (x.bandwidth() - (2 * bw + 2)) / 2; // the pair sits in the middle of its month
  // a phone's months are narrow: each label goes on two lines, the amount over its words ("7,099 m³" over "saved")
  const narrow = w > 0 && x.step() < 96;
  const words = (s: number) => (s >= 0 ? t("month_saved", lang, { v: "" }) : t("month_more", lang, { v: "" })).trim();
  const title = t("per_month", lang);
  return (
    <ChartFrame
      title={title}
      className="h-full"
      footer={<Key lang={lang} />}
      menu={
        <ChartMenu
          title={title}
          name="water-used-per-month"
          svg={svg}
          table={{ columns: ["month", `${t("flooding_title", lang)} (m³)`, "EvenField (m³)", "saving (m³)"], rows: rows.map((r) => [r.m, r.a, r.b, r.s]) }}
        />
      }
    >
      <div ref={box} className="absolute inset-0">
        {w > 0 && (
          <svg ref={svg} width={w} height={h} role="img" aria-label={title} direction="ltr">
            <line x1={m.l} x2={w - m.r} y1={y(0)} y2={y(0)} stroke={CSSV.hairline} />
            {rows.map((r, i) => {
              const x0 = x(r.m) ?? 0;
              return (
                <g key={r.m} onPointerEnter={() => setHi(i)} onPointerLeave={() => setHi(null)} opacity={hi != null && hi !== i ? 0.55 : 1}>
                  <path d={barUp(x0 + off, y(r.a), bw, y(0))} fill={CSSV.neutral} />
                  <path d={barUp(x0 + off + bw + 2, y(r.b), bw, y(0))} fill={CSSV.water} />
                  {narrow ? (
                    <>
                      <Label x={x0 + x.bandwidth() / 2} y={Math.min(y(r.a), y(r.b)) - 22} anchor="middle" tone={r.s >= 0 ? "ink" : "muted"} weight={r.s >= 0 ? 600 : 400}>
                        {fmt.m3(Math.abs(r.s))}
                      </Label>
                      <Label x={x0 + x.bandwidth() / 2} y={Math.min(y(r.a), y(r.b)) - 8} anchor="middle" tone="muted">
                        {words(r.s)}
                      </Label>
                    </>
                  ) : (
                    <Label x={x0 + x.bandwidth() / 2} y={Math.min(y(r.a), y(r.b)) - 8} anchor="middle" tone={r.s >= 0 ? "ink" : "muted"} weight={r.s >= 0 ? 600 : 400}>
                      {r.s >= 0 ? t("month_saved", lang, { v: fmt.m3(r.s) }) : t("month_more", lang, { v: fmt.m3(-r.s) })}
                    </Label>
                  )}
                  <text x={x0 + x.bandwidth() / 2} y={h - 6} textAnchor="middle" className="fill-muted text-caption">
                    {monthLabel(r.m, lang)}
                  </text>
                </g>
              );
            })}
          </svg>
        )}
        <Tip show={hi != null} x={hi != null ? (x(rows[hi].m) ?? 0) + x.bandwidth() : 0} y={24} w={w}>
          {hi != null && (
            <>
              <div className="mb-1 font-semibold text-ink">{monthLabel(rows[hi].m, lang)}</div>
              <TipRow color={CSSV.neutral} label={t("flooding_title", lang)} value={fmt.m3(rows[hi].a)} />
              <TipRow color={CSSV.water} label="EvenField" value={fmt.m3(rows[hi].b)} />
            </>
          )}
        </Tip>
      </div>
    </ChartFrame>
  );
}

function Key({ lang }: { lang: Lang }) {
  const ur = lang === "ur";
  return (
    <div className="mt-2 flex items-center gap-4 text-caption text-muted">
      <span className="flex items-center gap-2">
        <span className="size-2 rounded-pill bg-neutral" />
        <span className={ur ? "urdu" : ""}>{t("flooding_title", lang)}</span>
      </span>
      <span className="flex items-center gap-2">
        <span className="size-2 rounded-pill bg-water" />
        EvenField
      </span>
    </div>
  );
}

// CO2 here is the diesel burned times its emission factor, so the two run as one curve: the chart draws the cost and its
// footer and tooltip carry the CO2 beside it.
function DieselAndCo2({ series }: { series: SeasonSeries }) {
  const { lang, seasonDay } = useUi();
  const [box, { w, h }] = useBox<HTMLDivElement>();
  const svg = useRef<SVGSVGElement | null>(null);
  const [hi, setHi] = useState<number | null>(null);
  const A = series.policies.B2;
  const B = series.policies.B5;
  const dates = B.date;
  const n = dates.length;
  const ur = lang === "ur";
  const m = { l: 4, r: 4, t: 24, b: 8 };
  const x = scaleLinear().domain([0, n - 1]).range([m.l, Math.max(m.l + 10, w - m.r)]);
  const y = scaleLinear().domain([0, Math.max(...A.cum_pkr, ...B.cum_pkr)]).nice(2).range([Math.max(m.t + 10, h - m.b), m.t]);
  const path = (v: number[]) => line<number>().x((_, i) => x(i)).y((d) => y(d))(v) ?? "";
  const title = t("cost_co2", lang);
  const cur = Math.min(seasonDay, n - 1);
  const item = (swatch: string, name: React.ReactNode, pkr: number, kg: number, strong: boolean) => (
    <span className={`flex items-center gap-2 ${strong ? "font-semibold text-ink" : "text-muted"}`}>
      <span className={`size-2 shrink-0 rounded-pill ${swatch}`} aria-hidden />
      <span className={ur ? "urdu" : ""}>{name}</span>
      <span dir="ltr">{fmt.pkr(pkr)}</span>
      <span dir="ltr">{fmt.kg(kg)} CO₂</span>
    </span>
  );
  return (
    <ChartFrame
      title={title}
      className="h-full"
      menu={
        <ChartMenu
          title={title}
          name="diesel-cost-and-co2"
          svg={svg}
          table={{
            columns: ["date", `${t("flooding_title", lang)} (Rs)`, "EvenField (Rs)", `${t("flooding_title", lang)} (kg CO₂)`, "EvenField (kg CO₂)"],
            rows: dates.map((d, i) => [d, A.cum_pkr[i], B.cum_pkr[i], A.cum_co2_kg[i], B.cum_co2_kg[i]]),
          }}
        />
      }
      footer={
        <div className="mt-2 flex flex-col gap-1 text-caption">
          {item("bg-water", "EvenField", B.cum_pkr[n - 1], B.cum_co2_kg[n - 1], true)}
          {item("bg-neutral", t("flooding_title", lang), A.cum_pkr[n - 1], A.cum_co2_kg[n - 1], false)}
        </div>
      }
    >
      <div ref={box} className="absolute inset-0">
        {w > 0 && (
          <svg ref={svg} width={w} height={h} role="img" aria-label={title} direction="ltr">
            <GridY ticks={ticks3(y).slice(1)} y={y} x0={m.l} x1={w - m.r} format={(v) => `Rs ${fmt.tick(v)}`} />
            <MorphPath d={path(A.cum_pkr)} stroke={CSSV.neutral} strokeWidth={2} />
            <MorphPath d={path(B.cum_pkr)} stroke={CSSV.water} strokeWidth={2.5} />
            <line x1={x(cur)} x2={x(cur)} y1={m.t} y2={h - m.b} stroke={CSSV.hairline} strokeWidth={1} />
            <Hover x0={m.l} x1={w - m.r} y0={m.t} y1={h - m.b} n={n} xOf={x} active={hi} onIndex={setHi} />
          </svg>
        )}
        <Tip show={hi != null} x={hi != null ? x(hi) : 0} y={8} w={w}>
          {hi != null && (
            <>
              <div className="mb-1 font-semibold text-ink">{dateYear(dates[hi], lang)}</div>
              <TipRow color={CSSV.water} label="EvenField" value={`${fmt.pkr(B.cum_pkr[hi])}, ${fmt.kg(B.cum_co2_kg[hi])}`} />
              <TipRow color={CSSV.neutral} label={t("flooding_title", lang)} value={`${fmt.pkr(A.cum_pkr[hi])}, ${fmt.kg(A.cum_co2_kg[hi])}`} />
            </>
          )}
        </Tip>
      </div>
    </ChartFrame>
  );
}
