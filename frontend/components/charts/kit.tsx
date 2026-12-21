"use client";

// A small SVG chart kit (d3-scale, d3-shape). Every chart: axis labels with units, a legend, a hover tooltip, an ⓘ
// note on how it is computed, and a data table for screen readers and checking. Marks are thin, text uses the ink
// tokens (never the series colour), grids are recessive hairlines, and chart text never drops below 11 px.
import { area, line } from "d3-shape";
import { scaleBand, scaleLinear } from "d3-scale";
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import Icon from "../ui/Icon";
import { CSS, TOKENS } from "@/lib/colors";
import { t } from "@/lib/i18n";
import type { Lang } from "@/lib/types";

const FS = 11; // chart text size (px): ticks, labels, values

/** The rendered width of a chart's box, so that charts draw at their real pixel width: text keeps its size on any
 * screen and wide charts do not grow tall. Falls back to 360 until measured (and in non-browser renders). */
export function useWidth(fallback = 360): [React.RefObject<HTMLDivElement | null>, number] {
  const ref = useRef<HTMLDivElement | null>(null);
  const [w, setW] = useState(fallback);
  // measure once synchronously after mount (before paint), then follow size changes
  useLayoutEffect(() => {
    const cw = Math.round(ref.current?.getBoundingClientRect().width ?? 0);
    if (cw > 40) setW(cw);
  }, []);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver((entries) => {
      const cw = Math.round(entries[0]?.contentRect.width ?? 0);
      if (cw > 40) setW(cw);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

// ---------------------------------------------------------------- frame, info, tooltip, legend, table
export function InfoTip({ text, lang }: { text: string; lang: Lang }) {
  const id = useId();
  const btn = useRef<HTMLButtonElement | null>(null);
  const [open, setOpen] = useState(false);
  const [alignStart, setAlignStart] = useState(true);
  const show = () => {
    const r = btn.current?.getBoundingClientRect();
    // open towards the side of the screen with more room, so the note never runs off the edge
    if (r) setAlignStart(r.left + r.width / 2 < window.innerWidth / 2);
    setOpen(true);
  };
  return (
    <span className="relative inline-flex">
      <button
        ref={btn}
        type="button"
        aria-describedby={id}
        aria-label={t("kpi_how", lang)}
        onMouseEnter={show}
        onMouseLeave={() => setOpen(false)}
        onFocus={show}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
        className="-m-1 inline-grid place-items-center rounded-control p-1 text-ink-3 transition-colors hover:text-ink"
      >
        <Icon name="info" size={14} />
      </button>
      <span
        role="tooltip"
        id={id}
        className={`pointer-events-none absolute top-6 z-50 w-[min(18rem,calc(100vw-2rem))] rounded-control border border-line-strong bg-surface-3 p-2 text-caption text-ink shadow-pop ${alignStart ? "left-0" : "right-0"} ${open ? "block animate-fade-in" : "hidden"} ${lang === "ur" ? "urdu text-right" : ""}`}
      >
        {text}
      </span>
    </span>
  );
}

export interface LegendItem {
  label: string;
  color: string;
  dash?: boolean;
  kind?: "line" | "box";
}

export function Legend({ items, lang }: { items: LegendItem[]; lang: Lang }) {
  return (
    <ul className={`flex flex-wrap gap-x-4 gap-y-1 text-caption text-ink-2 ${lang === "ur" ? "flex-row-reverse" : ""}`}>
      {items.map((it) => (
        <li key={it.label} className="flex items-center gap-2">
          {it.kind === "box" ? (
            <span className="h-2 w-2 rounded-mark" style={{ background: it.color }} />
          ) : (
            <svg width="16" height="6" aria-hidden>
              <line x1="0" x2="16" y1="3" y2="3" stroke={it.color} strokeWidth="2" strokeDasharray={it.dash ? "3 2" : undefined} />
            </svg>
          )}
          <span className={lang === "ur" ? "urdu leading-tight" : ""}>{it.label}</span>
        </li>
      ))}
    </ul>
  );
}

export interface TableData {
  columns: string[];
  rows: (string | number)[][];
}

export function DataTable({ data }: { data: TableData }) {
  return (
    <div className="max-h-64 overflow-auto rounded-control border border-line">
      <table className="w-full text-caption">
        <thead className="sticky top-0 bg-surface-2 text-ink-2">
          <tr>
            {data.columns.map((c, j) => (
              <th key={c} className={`px-2 py-1 font-medium ${j === 0 ? "text-left" : "text-right"}`}>
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((r, i) => (
            <tr key={i} className="border-t border-line">
              {r.map((v, j) => (
                <td key={j} className={`px-2 py-1 ${typeof v === "number" ? "text-right" : j === 0 ? "text-left" : "text-right"}`}>
                  {typeof v === "number" ? (Number.isInteger(v) ? v.toLocaleString("en-US") : v.toFixed(2)) : v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// The PNG export draws the SVG as an image, where page CSS does not apply: substitute the token values first.
function downloadSvg(svg: SVGSVGElement | null, name: string) {
  if (!svg) return;
  const cs = getComputedStyle(document.documentElement);
  const xml = new XMLSerializer()
    .serializeToString(svg)
    .replace(/var\((--[\w-]+)\)/g, (_, v: string) => cs.getPropertyValue(v).trim() || TOKENS.ink2)
    .replace("<svg", '<svg font-family="Sofia Sans, Noto Sans, Segoe UI, sans-serif"');
  const img = new Image();
  const w = svg.viewBox.baseVal.width || svg.clientWidth;
  const h = svg.viewBox.baseVal.height || svg.clientHeight;
  img.onload = () => {
    const c = document.createElement("canvas");
    c.width = w * 2;
    c.height = h * 2;
    const g = c.getContext("2d");
    if (!g) return;
    g.fillStyle = TOKENS.surface1;
    g.fillRect(0, 0, c.width, c.height);
    g.drawImage(img, 0, 0, c.width, c.height);
    const a = document.createElement("a");
    a.download = `${name}.png`;
    a.href = c.toDataURL("image/png");
    a.click();
  };
  img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(xml)}`;
}

export function ChartFrame({
  id,
  title,
  info,
  legend,
  table,
  lang,
  children,
  right,
  download = false,
}: {
  id?: string;
  title: string;
  info: string;
  legend?: LegendItem[];
  table?: TableData;
  lang: Lang;
  children: (svgRef: React.RefObject<SVGSVGElement | null>) => ReactNode;
  right?: ReactNode;
  download?: boolean;
}) {
  const [showTable, setShowTable] = useState(false);
  const ref = useRef<SVGSVGElement | null>(null);
  const ur = lang === "ur";
  return (
    <figure id={id} className="flex scroll-mt-24 flex-col gap-2">
      <figcaption className={`flex min-h-7 items-center gap-2 ${ur ? "flex-row-reverse" : ""}`}>
        <span className={`font-display text-title font-semibold tracking-display text-ink ${ur ? "urdu leading-tight" : ""}`}>{title}</span>
        <InfoTip text={info} lang={lang} />
        <span className="flex-1" />
        {right}
        {table && (
          <button type="button" onClick={() => setShowTable((v) => !v)} aria-pressed={showTable} className="btn btn-quiet">
            <Icon name={showTable ? "chart" : "table"} size={14} />
            <span className={ur ? "urdu leading-none" : ""}>{showTable ? t("hide_table", lang) : t("show_table", lang)}</span>
          </button>
        )}
        {download && !showTable && (
          <button
            type="button"
            onClick={() => downloadSvg(ref.current, (id ?? "chart").replace(/[^a-z0-9-]/gi, ""))}
            className="btn btn-quiet"
            aria-label={`${t("download", lang)}: ${title}`}
          >
            <Icon name="download" size={14} />
            <span className={`max-sm:hidden ${ur ? "urdu leading-none" : ""}`}>{t("download", lang)}</span>
          </button>
        )}
      </figcaption>
      {showTable && table ? <DataTable data={table} /> : children(ref)}
      {legend && legend.length > 0 && <Legend items={legend} lang={lang} />}
    </figure>
  );
}

export function Tip({ leftPct, y, children }: { leftPct: number; y: number; children: ReactNode }) {
  const flip = leftPct > 58;
  return (
    <div
      className="pointer-events-none absolute z-40 min-w-40 max-w-60 rounded-control border border-line-strong bg-surface-3 px-2 py-1 text-caption text-ink shadow-pop"
      style={{ left: `${leftPct}%`, top: Math.max(y, 0), transform: flip ? "translateX(calc(-100% - 8px))" : "translateX(8px)" }}
    >
      {children}
    </div>
  );
}

// ---------------------------------------------------------------- sparkline
export function Sparkline({
  values,
  color = CSS.pumped,
  cursor,
  w = 110,
  h = 28,
  label,
  fluid = false,
}: {
  values: number[];
  color?: string;
  cursor?: number | null;
  w?: number;
  h?: number;
  label: string;
  fluid?: boolean; // stretch to the container's width
}) {
  const [box, measured] = useWidth(w);
  const W = fluid ? measured : w;
  const geo = useMemo(() => {
    if (values.length < 2) return null;
    const x = scaleLinear().domain([0, values.length - 1]).range([1, W - 3]);
    const lo = Math.min(0, ...values);
    const hi = Math.max(1e-9, ...values);
    const y = scaleLinear().domain([lo, hi]).range([h - 3, 3]);
    const d =
      line<number>()
        .x((_, i) => x(i))
        .y((v) => y(v))(values) ?? "";
    return { x, y, d };
  }, [values, W, h]);
  const ci = cursor != null && values.length > 1 ? Math.max(0, Math.min(cursor, values.length - 1)) : values.length - 1;
  return (
    <div ref={box} className={fluid ? "w-full" : ""}>
      <svg width={W} height={h} role="img" aria-label={label} className="block overflow-visible">
        {geo && (
          <>
            <line x1={0} x2={W} y1={geo.y(0)} y2={geo.y(0)} stroke={CSS.lineStrong} strokeWidth={1} strokeDasharray="2 3" />
            <path d={geo.d} fill="none" stroke={color} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
            {cursor != null && <line x1={geo.x(ci)} x2={geo.x(ci)} y1={0} y2={h} stroke={CSS.ink3} strokeWidth={1} />}
            <circle cx={geo.x(ci)} cy={geo.y(values[ci])} r={2.5} fill={color} stroke={CSS.surface1} strokeWidth={1.5} />
          </>
        )}
      </svg>
    </div>
  );
}

// ---------------------------------------------------------------- line + band + bars over days
export interface LineSeries {
  label: string;
  color: string;
  values: (number | null)[];
  dash?: boolean;
  lo?: (number | null)[];
  hi?: (number | null)[];
  width?: number;
  highlight?: boolean;
}

export interface BarSeries {
  label: string;
  color: string;
  values: number[];
  // bottom: grows up from the baseline; top: hangs from the top (rain); lane: a strip of event marks under the plot.
  // Bars on the same axis share one scale, so they must share a unit.
  axis: "bottom" | "top" | "lane";
  kind?: "bar" | "line"; // line: a step line in the bar band, e.g. ET0 next to the rain bars
  short?: string; // lane caption
}

export function DayChart({
  labels,
  lines,
  bars = [],
  yLabel,
  barLabel,
  height = 190,
  cursor,
  onHover,
  fmtX,
  lang,
  svgRef,
  yMax,
}: {
  labels: string[];
  lines: LineSeries[];
  bars?: BarSeries[];
  yLabel: string;
  barLabel?: string;
  height?: number;
  cursor?: number | null;
  onHover?: (i: number | null) => void;
  fmtX: (s: string, i: number) => string;
  lang: Lang;
  svgRef?: React.RefObject<SVGSVGElement | null>;
  yMax?: number;
}) {
  const [box, W] = useWidth();
  const lanes = bars.filter((b) => b.axis === "lane");
  const laneH = 10;
  const H = height + lanes.length * laneH + (yLabel ? 8 : 0);
  const m = { l: 40, r: 8, t: yLabel ? 20 : 8, b: 24 + lanes.length * laneH };
  const [hover, setHover] = useState<number | null>(null);
  const n = labels.length;
  const x = scaleLinear().domain([0, Math.max(n - 1, 1)]).range([m.l, W - m.r]);
  const allY = lines.flatMap((s) => [...s.values, ...(s.hi ?? [])]).filter((v): v is number => v != null && Number.isFinite(v));
  const y = scaleLinear()
    .domain([0, yMax ?? Math.max(10, ...allY) * 1.08])
    .nice()
    .range([H - m.b, m.t]);
  const axisMax = (ax: BarSeries["axis"]) => Math.max(1e-9, ...bars.filter((b) => b.axis === ax).flatMap((b) => b.values));
  const maxOf = { top: axisMax("top"), bottom: axisMax("bottom"), lane: axisMax("lane") };
  const bh = (H - m.b - m.t) * 0.28;
  const bw = Math.max(2, Math.min(10, ((W - m.l - m.r) / Math.max(n, 1)) * 0.36));
  const slot = (b: BarSeries) => {
    const same = bars.filter((x) => x.axis === b.axis && (x.kind ?? "bar") === "bar");
    return { k: same.indexOf(b), n: same.length };
  };
  const mk = (vals: (number | null)[]) =>
    line<number | null>()
      .defined((v) => v != null && Number.isFinite(v))
      .x((_, i) => x(i))
      .y((v) => y(v as number))(vals) ?? "";
  const band = (lo: (number | null)[], hi: (number | null)[]) =>
    area<number>()
      .defined((i) => lo[i] != null && hi[i] != null)
      .x((i) => x(i))
      .y0((i) => y(lo[i] as number))
      .y1((i) => y(hi[i] as number))(lo.map((_, i) => i)) ?? "";
  const ticks = y.ticks(4);
  const big = Math.max(...ticks.map(Math.abs)) >= 10000;
  const tickFmt = (v: number) => (big && v !== 0 ? `${v / 1000}k` : String(v));
  const step = Math.max(1, Math.ceil(n / Math.max(3, Math.floor((W - 48) / 60)))); // a date label every ~60 px
  const active = hover ?? cursor ?? null;
  const move = (e: React.MouseEvent<SVGRectElement>) => {
    const r = (e.currentTarget as SVGRectElement).getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * (W - m.l - m.r) + m.l;
    const i = Math.max(0, Math.min(n - 1, Math.round(x.invert(px))));
    setHover(i);
    onHover?.(i);
  };
  return (
    <div className="relative" ref={box}>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="block w-full" role="img" aria-label={yLabel} direction="ltr">
        {ticks.map((v) => (
          <g key={v}>
            <line x1={m.l} x2={W - m.r} y1={y(v)} y2={y(v)} stroke={CSS.line} strokeWidth={1} />
            <text x={m.l - 6} y={y(v) + 4} textAnchor="end" fontSize={FS} fill={CSS.ink2}>
              {tickFmt(v)}
            </text>
          </g>
        ))}
        <text x={0} y={11} fontSize={FS} fill={CSS.ink2}>
          {yLabel}
        </text>
        {bars.map((b, bi) => {
          if (b.axis === "lane") {
            const li = lanes.indexOf(b);
            const y0 = H - m.b + 4 + li * laneH;
            return (
              <g key={`lane-${bi}`}>
                {b.short && (
                  <text x={m.l - 6} y={y0 + 7} textAnchor="end" fontSize={FS - 1} fill={CSS.ink3}>
                    {b.short}
                  </text>
                )}
                <rect x={m.l} y={y0} width={W - m.l - m.r} height={7} rx={2} fill={CSS.surface2} />
                {b.values.map((v, i) =>
                  v > 0 ? <rect key={i} x={x(i) - Math.max(bw, 2) / 2} y={y0} width={Math.max(bw, 2)} height={7} rx={1.5} fill={b.color} opacity={0.4 + 0.6 * (v / maxOf.lane)} /> : null,
                )}
              </g>
            );
          }
          const mx = maxOf[b.axis];
          if (b.kind === "line") {
            const pts = b.values.map((v, i) => `${x(i)},${b.axis === "top" ? m.t + (v / mx) * bh : H - m.b - (v / mx) * bh}`);
            return <polyline key={`bl-${bi}`} points={pts.join(" ")} fill="none" stroke={b.color} strokeWidth={1.25} strokeLinejoin="round" opacity={0.9} />;
          }
          const { k, n: ns } = slot(b);
          return b.values.map((v, i) => {
            if (!v) return null;
            const hgt = (v / mx) * bh;
            const xx = x(i) - bw / 2 + (ns > 1 ? (k - (ns - 1) / 2) * (bw + 1) : 0);
            return b.axis === "top" ? (
              <rect key={`${bi}-${i}`} x={xx} y={m.t} width={bw} height={hgt} rx={2} fill={b.color} opacity={0.8} />
            ) : (
              <rect key={`${bi}-${i}`} x={xx} y={H - m.b - hgt} width={bw} height={hgt} rx={2} fill={b.color} opacity={0.9} />
            );
          });
        })}
        {lines.map((s) => s.lo && s.hi && <path key={`${s.label}-band`} d={band(s.lo, s.hi)} fill={s.color} opacity={0.16} />)}
        {lines.map((s) => (
          <path
            key={s.label}
            d={mk(s.values)}
            fill="none"
            stroke={s.color}
            strokeWidth={s.highlight ? 2.5 : (s.width ?? 2)}
            strokeDasharray={s.dash ? "4 3" : undefined}
            strokeLinejoin="round"
            opacity={s.highlight === false ? 0.35 : 1}
          />
        ))}
        {labels.map((lab, i) =>
          // every step-th date, plus the last one; a regular label too close to the last is dropped so they never collide
          (i % step === 0 && n - 1 - i >= Math.ceil(step * 0.6)) || i === n - 1 ? (
            <text key={i} x={x(i)} y={H - 6} textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"} fontSize={FS} fill={CSS.ink2}>
              {fmtX(lab, i)}
            </text>
          ) : null,
        )}
        {barLabel && (
          <text x={W - m.r} y={m.t + 10} textAnchor="end" fontSize={FS} fill={CSS.ink2}>
            {barLabel}
          </text>
        )}
        {active != null && <line x1={x(active)} x2={x(active)} y1={m.t} y2={H - m.b} stroke={CSS.ink3} strokeDasharray="2 2" />}
        <rect
          x={m.l}
          y={m.t}
          width={W - m.l - m.r}
          height={H - m.b - m.t}
          fill="transparent"
          onMouseMove={move}
          onMouseLeave={() => {
            setHover(null);
            onHover?.(null);
          }}
        />
      </svg>
      {hover != null && (
        <Tip leftPct={(x(hover) / W) * 100} y={4}>
          <div className="mb-1 text-ink-2">{fmtX(labels[hover], hover)}</div>
          {lines.map((s) =>
            s.values[hover] != null ? (
              <div key={s.label} className="flex justify-between gap-4">
                <span className={`flex items-center gap-1 ${lang === "ur" ? "urdu leading-tight" : ""}`}>
                  <span className="inline-block h-2 w-2 rounded-mark" style={{ background: s.color }} />
                  {s.label}
                </span>
                <span>{(s.values[hover] as number).toFixed(1)}</span>
              </div>
            ) : null,
          )}
          {bars.map((b) => (
            <div key={b.label} className="flex justify-between gap-4 text-ink-2">
              <span>{b.label}</span>
              <span>{(b.values[hover] ?? 0).toFixed(1)}</span>
            </div>
          ))}
        </Tip>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- horizontal bars and tornado
export function HBars({
  rows,
  fmtV,
  highlight,
  height,
  svgRef,
}: {
  rows: { label: string; value: number; color: string }[];
  fmtV: (v: number) => string;
  highlight?: string;
  height?: number;
  svgRef?: React.RefObject<SVGSVGElement | null>;
}) {
  const [box, W] = useWidth();
  const rowH = 24;
  const H = height ?? rows.length * rowH + 4;
  const max = Math.max(1e-9, ...rows.map((r) => Math.abs(r.value)));
  // label column sized to the longest label (about 6.2 px a character at 11 px), the value text after the bar
  const labelW = Math.min(180, Math.max(56, Math.max(...rows.map((r) => r.label.length)) * 6.2 + 12));
  const x = scaleLinear().domain([0, max]).range([0, Math.max(40, W - labelW - 76)]);
  return (
    <div ref={box}>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="block w-full" direction="ltr" role="img" aria-label={rows.map((r) => `${r.label} ${fmtV(r.value)}`).join(", ")}>
        {rows.map((r, i) => {
          const on = highlight === r.label;
          return (
            <g key={r.label} transform={`translate(0 ${2 + i * rowH})`}>
              <text x={0} y={15} fontSize={FS} fill={on ? CSS.ink : CSS.ink2} fontWeight={on ? 620 : 430}>
                {r.label}
              </text>
              <rect x={labelW} y={5} width={Math.max(1, x(Math.abs(r.value)))} height={rowH - 10} rx={2} fill={r.color} opacity={highlight && !on ? 0.8 : 1} />
              <text x={labelW + 6 + x(Math.abs(r.value))} y={15} fontSize={FS} fill={on ? CSS.ink : CSS.ink2} fontWeight={on ? 620 : 430}>
                {fmtV(r.value)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function Tornado({
  rows,
  base,
  fmtV,
  lowLabel,
  highLabel,
  svgRef,
}: {
  rows: { label: string; low: number; high: number; lowValue: string; highValue: string }[];
  base: number;
  fmtV: (v: number) => string;
  lowLabel: string;
  highLabel: string;
  svgRef?: React.RefObject<SVGSVGElement | null>;
}) {
  const [box, W] = useWidth();
  const rowH = 36;
  const H = rows.length * rowH + 28;
  const sorted = [...rows].sort((a, b) => Math.abs(b.high - b.low) - Math.abs(a.high - a.low));
  const ext = Math.max(1e-9, ...sorted.flatMap((r) => [Math.abs(r.low - base), Math.abs(r.high - base)]));
  const labelW = Math.min(210, Math.max(116, Math.max(...rows.map((r) => r.label.length)) * 6.2 + 12));
  const x = scaleLinear().domain([base - ext, base + ext]).range([labelW + 56, W - 56]);
  return (
    <div ref={box}>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="block w-full" direction="ltr" role="img" aria-label="sensitivity">
        <line x1={x(base)} x2={x(base)} y1={16} y2={H - 4} stroke={CSS.ink3} strokeDasharray="2 2" />
        <text x={x(base)} y={11} textAnchor="middle" fontSize={FS} fill={CSS.ink2}>
          {fmtV(base)}
        </text>
        {sorted.map((r, i) => {
          const y0 = 22 + i * rowH;
          return (
            <g key={r.label}>
              <text x={0} y={y0 + 11} fontSize={FS} fill={CSS.ink}>
                {r.label}
              </text>
              <text x={0} y={y0 + 25} fontSize={FS} fill={CSS.ink3}>
                {lowLabel} {r.lowValue} · {highLabel} {r.highValue}
              </text>
              {[
                ["low", r.low, r.lowValue, CSS.free, 0],
                ["high", r.high, r.highValue, CSS.soil, 1],
              ].map(([k, v, txt, col, sub]) => {
                const xv = x(v as number);
                const left = Math.min(xv, x(base));
                const right = xv >= x(base);
                const yb = y0 + 3 + (sub as number) * 13;
                return (
                  <g key={k as string}>
                    <rect x={left} y={yb} width={Math.max(1, Math.abs(xv - x(base)))} height={10} rx={2} fill={col as string} />
                    <text x={right ? xv + 4 : xv - 4} y={yb + 9} textAnchor={right ? "start" : "end"} fontSize={FS} fill={CSS.ink2}>
                      {fmtV(v as number)}
                    </text>
                    <title>{`${k === "low" ? lowLabel : highLabel} (${txt as string}): ${fmtV(v as number)}`}</title>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

// ---------------------------------------------------------------- heat strip, histogram, reliability
export function HeatStrip({
  rows,
  cols,
  values,
  color,
  fmtV,
  highlightRow,
  onHoverRow,
}: {
  rows: string[];
  cols: string[];
  values: number[][];
  color: (v: number) => string;
  fmtV: (v: number) => string;
  highlightRow?: string | null;
  onHoverRow?: (r: string | null) => void;
}) {
  const [box, W] = useWidth();
  const rowH = 24;
  const H = rows.length * rowH + 20;
  const x = scaleBand<number>().domain(cols.map((_, i) => i)).range([32, W]).padding(0.08);
  return (
    <div ref={box}>
      <svg viewBox={`0 0 ${W} ${H}`} className="block w-full" direction="ltr" role="img" aria-label="stress heat strip">
        {rows.map((r, ri) => (
          <g key={r} onMouseEnter={() => onHoverRow?.(r)} onMouseLeave={() => onHoverRow?.(null)}>
            <text x={0} y={ri * rowH + 16} fontSize={FS} fill={highlightRow === r ? CSS.ink : CSS.ink2} fontWeight={highlightRow === r ? 620 : 430}>
              {r}
            </text>
            {cols.map((c, ci) => {
              const v = values[ri][ci];
              return (
                <g key={c}>
                  <rect x={x(ci)} y={ri * rowH + 2} width={x.bandwidth()} height={rowH - 4} rx={2} fill={color(v)} stroke={highlightRow === r ? CSS.ink : "none"} strokeWidth={1} />
                  <text x={(x(ci) ?? 0) + x.bandwidth() / 2} y={ri * rowH + 16} textAnchor="middle" fontSize={FS} fill={v > 0.55 ? CSS.bg : CSS.ink}>
                    {fmtV(v)}
                  </text>
                </g>
              );
            })}
          </g>
        ))}
        {cols.map((c, ci) => (
          <text key={c} x={(x(ci) ?? 0) + x.bandwidth() / 2} y={H - 3} textAnchor="middle" fontSize={FS} fill={CSS.ink2}>
            {c}
          </text>
        ))}
      </svg>
    </div>
  );
}

export function Histogram({ bins, values, color, fmtV }: { bins: string[]; values: number[]; color: string; fmtV: (v: number) => string }) {
  const [box, W] = useWidth();
  const H = 104;
  const x = scaleBand<number>().domain(bins.map((_, i) => i)).range([4, W - 4]).padding(0.18);
  const y = scaleLinear().domain([0, Math.max(1e-9, ...values)]).range([H - 20, 14]);
  return (
    <div ref={box}>
      <svg viewBox={`0 0 ${W} ${H}`} className="block w-full" direction="ltr" role="img" aria-label="histogram">
        <line x1={4} x2={W - 4} y1={H - 20} y2={H - 20} stroke={CSS.line} />
        {values.map((v, i) => (
          <g key={bins[i]}>
            <rect x={x(i)} y={y(v)} width={x.bandwidth()} height={H - 20 - y(v)} rx={2} fill={color} />
            <text x={(x(i) ?? 0) + x.bandwidth() / 2} y={y(v) - 4} textAnchor="middle" fontSize={FS} fill={CSS.ink2}>
              {fmtV(v)}
            </text>
            <text x={(x(i) ?? 0) + x.bandwidth() / 2} y={H - 5} textAnchor="middle" fontSize={FS} fill={CSS.ink2}>
              {bins[i]}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

export function Reliability({
  series,
  svgRef,
}: {
  series: { label: string; color: string; nominal: number[]; empirical: number[] }[];
  svgRef?: React.RefObject<SVGSVGElement | null>;
}) {
  const W = 200;
  const H = 156;
  const m = { l: 28, r: 8, t: 8, b: 24 };
  const x = scaleLinear().domain([0.4, 1]).range([m.l, W - m.r]);
  const y = scaleLinear().domain([0.4, 1]).range([H - m.b, m.t]);
  return (
    <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="block w-full" direction="ltr" role="img" aria-label="reliability">
      {[0.5, 0.8, 0.9].map((v) => (
        <g key={v}>
          <line x1={x(v)} x2={x(v)} y1={m.t} y2={H - m.b} stroke={CSS.line} />
          <line x1={m.l} x2={W - m.r} y1={y(v)} y2={y(v)} stroke={CSS.line} />
          <text x={x(v)} y={H - 8} textAnchor="middle" fontSize={FS} fill={CSS.ink2}>
            {Math.round(v * 100)}
          </text>
          <text x={m.l - 4} y={y(v) + 4} textAnchor="end" fontSize={FS} fill={CSS.ink2}>
            {Math.round(v * 100)}
          </text>
        </g>
      ))}
      <line x1={x(0.4)} x2={x(1)} y1={y(0.4)} y2={y(1)} stroke={CSS.ink3} strokeDasharray="3 2" />
      {series.map((s) => (
        <g key={s.label}>
          <path d={line<number>().x((_, i) => x(s.nominal[i])).y((v) => y(v))(s.empirical) ?? ""} fill="none" stroke={s.color} strokeWidth={2} />
          {s.empirical.map((v, i) => (
            <circle key={i} cx={x(s.nominal[i])} cy={y(v)} r={3.5} fill={s.color} stroke={CSS.surface1} strokeWidth={2}>
              <title>{`${s.label}: ${Math.round(s.nominal[i] * 100)} % nominal → ${(v * 100).toFixed(1)} % observed`}</title>
            </circle>
          ))}
        </g>
      ))}
    </svg>
  );
}
