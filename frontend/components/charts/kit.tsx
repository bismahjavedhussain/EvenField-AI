"use client";

// A small SVG chart kit (d3-scale, d3-shape). Every chart: axis labels with units, a legend, a hover tooltip, an ⓘ
// note on how it is computed, and a data table for screen readers and checking. Marks are thin, text uses the ink
// tokens (never the series colour), and grids are recessive.
import { area, line } from "d3-shape";
import { scaleBand, scaleLinear } from "d3-scale";
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { TOKENS } from "@/lib/colors";
import { t } from "@/lib/i18n";
import type { Lang } from "@/lib/types";

/** The rendered width of a chart's box, so that charts draw at their real pixel width: text keeps its size on any
 * screen and wide charts do not grow tall. Falls back to 360 until measured (and in non-browser renders). */
function useWidth(fallback = 360): [React.RefObject<HTMLDivElement | null>, number] {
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
  const [open, setOpen] = useState(false);
  return (
    <span className="relative inline-flex">
      <button
        type="button"
        aria-describedby={id}
        aria-label={t("kpi_how", lang)}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        className="grid h-4 w-4 place-items-center rounded-full border border-white/20 text-[10px] leading-none text-ink2 hover:text-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        i
      </button>
      <span
        role="tooltip"
        id={id}
        className={`pointer-events-none absolute right-0 top-5 z-50 w-64 rounded-lg border border-white/10 bg-page/95 p-2.5 text-[11px] leading-snug text-ink shadow-xl transition-opacity ${open ? "opacity-100" : "opacity-0"} ${lang === "ur" ? "urdu text-right" : ""}`}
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
    <ul className={`flex flex-wrap gap-x-3 gap-y-1 text-[10.5px] text-ink2 ${lang === "ur" ? "flex-row-reverse" : ""}`}>
      {items.map((it) => (
        <li key={it.label} className="flex items-center gap-1.5">
          {it.kind === "box" ? (
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: it.color }} />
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
    <div className="max-h-64 overflow-auto rounded-lg border border-white/10">
      <table className="w-full text-[11px] tabular">
        <thead className="sticky top-0 bg-surface text-ink2">
          <tr>
            {data.columns.map((c) => (
              <th key={c} className="px-2 py-1 text-left font-medium">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((r, i) => (
            <tr key={i} className="border-t border-white/5">
              {r.map((v, j) => (
                <td key={j} className="px-2 py-1">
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

function downloadSvg(svg: SVGSVGElement | null, name: string) {
  if (!svg) return;
  const xml = new XMLSerializer().serializeToString(svg);
  const img = new Image();
  const w = svg.viewBox.baseVal.width || svg.clientWidth;
  const h = svg.viewBox.baseVal.height || svg.clientHeight;
  img.onload = () => {
    const c = document.createElement("canvas");
    c.width = w * 2;
    c.height = h * 2;
    const g = c.getContext("2d");
    if (!g) return;
    g.fillStyle = TOKENS.card;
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
  return (
    <figure id={id} className="flex flex-col gap-2 scroll-mt-24">
      <figcaption className={`flex items-center gap-2 ${lang === "ur" ? "flex-row-reverse" : ""}`}>
        <span className={`text-[12.5px] font-semibold text-ink ${lang === "ur" ? "urdu leading-tight" : ""}`}>{title}</span>
        <InfoTip text={info} lang={lang} />
        <span className="flex-1" />
        {right}
        {table && (
          <button
            type="button"
            onClick={() => setShowTable((v) => !v)}
            className="rounded-full border border-white/10 px-2 py-0.5 text-[10.5px] text-ink2 hover:text-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            {showTable ? t("hide_table", lang) : t("show_table", lang)}
          </button>
        )}
        {download && !showTable && (
          <button
            type="button"
            onClick={() => downloadSvg(ref.current, (id ?? "chart").replace(/[^a-z0-9-]/gi, ""))}
            className="rounded-full border border-white/10 px-2 py-0.5 text-[10.5px] text-ink2 hover:text-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            {t("download", lang)}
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
      className="pointer-events-none absolute z-40 min-w-[150px] max-w-[220px] rounded-lg border border-white/10 bg-page/95 px-2.5 py-1.5 text-[11px] leading-snug text-ink shadow-xl"
      style={{ left: `${leftPct}%`, top: Math.max(y, 0), transform: flip ? "translateX(calc(-100% - 10px))" : "translateX(10px)" }}
    >
      {children}
    </div>
  );
}

// ---------------------------------------------------------------- sparkline
export function Sparkline({
  values,
  color,
  cursor,
  w = 110,
  h = 26,
  label,
}: {
  values: number[];
  color: string;
  cursor?: number | null;
  w?: number;
  h?: number;
  label: string;
}) {
  const path = useMemo(() => {
    if (values.length < 2) return "";
    const x = scaleLinear().domain([0, values.length - 1]).range([1, w - 1]);
    const lo = Math.min(0, ...values);
    const hi = Math.max(1e-9, ...values);
    const y = scaleLinear().domain([lo, hi]).range([h - 2, 2]);
    return line<number>()
      .x((_, i) => x(i))
      .y((v) => y(v))(values) ?? "";
  }, [values, w, h]);
  const cx = cursor != null && values.length > 1 ? (cursor / (values.length - 1)) * (w - 2) + 1 : null;
  return (
    <svg width={w} height={h} role="img" aria-label={label} className="overflow-visible">
      <path d={path} fill="none" stroke={color} strokeWidth={1.6} strokeLinejoin="round" />
      {cx != null && <line x1={cx} x2={cx} y1={0} y2={h} stroke={TOKENS.ink2} strokeWidth={1} strokeDasharray="2 2" />}
    </svg>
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
  const H = height + lanes.length * 9 + (yLabel ? 6 : 0);
  const m = { l: 38, r: 8, t: yLabel ? 16 : 10, b: 22 + lanes.length * 9 };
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
  const step = Math.max(1, Math.ceil(n / Math.max(3, Math.floor((W - 44) / 58)))); // a date label every ~58 px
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
      <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={yLabel} direction="ltr">
        {ticks.map((v) => (
          <g key={v}>
            <line x1={m.l} x2={W - m.r} y1={y(v)} y2={y(v)} stroke={TOKENS.grid} strokeWidth={0.6} />
            <text x={m.l - 5} y={y(v) + 3} textAnchor="end" fontSize={9} fill={TOKENS.ink2} className="tabular">
              {tickFmt(v)}
            </text>
          </g>
        ))}
        <text x={4} y={9} fontSize={9} fill={TOKENS.ink2}>
          {yLabel}
        </text>
        {bars.map((b, bi) => {
          if (b.axis === "lane") {
            const li = lanes.indexOf(b);
            const y0 = H - m.b + 3 + li * 9;
            return (
              <g key={`lane-${bi}`}>
                {b.short && (
                  <text x={m.l - 5} y={y0 + 6} textAnchor="end" fontSize={8} fill={TOKENS.ink2}>
                    {b.short}
                  </text>
                )}
                <rect x={m.l} y={y0} width={W - m.l - m.r} height={7} rx={2} fill={TOKENS.grid} opacity={0.35} />
                {b.values.map((v, i) =>
                  v > 0 ? <rect key={i} x={x(i) - Math.max(bw, 2) / 2} y={y0} width={Math.max(bw, 2)} height={7} rx={1.5} fill={b.color} opacity={0.35 + 0.65 * (v / maxOf.lane)} /> : null,
                )}
              </g>
            );
          }
          const mx = maxOf[b.axis];
          if (b.kind === "line") {
            const pts = b.values.map((v, i) => `${x(i)},${b.axis === "top" ? m.t + (v / mx) * bh : H - m.b - (v / mx) * bh}`);
            return <polyline key={`bl-${bi}`} points={pts.join(" ")} fill="none" stroke={b.color} strokeWidth={1.2} strokeLinejoin="round" opacity={0.9} />;
          }
          const { k, n: ns } = slot(b);
          return b.values.map((v, i) => {
            if (!v) return null;
            const hgt = (v / mx) * bh;
            const xx = x(i) - bw / 2 + (ns > 1 ? (k - (ns - 1) / 2) * (bw + 1) : 0);
            return b.axis === "top" ? (
              <rect key={`${bi}-${i}`} x={xx} y={m.t} width={bw} height={hgt} rx={2} fill={b.color} opacity={0.75} />
            ) : (
              <rect key={`${bi}-${i}`} x={xx} y={H - m.b - hgt} width={bw} height={hgt} rx={2} fill={b.color} opacity={0.85} />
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
            strokeWidth={s.highlight ? 2.6 : (s.width ?? 2)}
            strokeDasharray={s.dash ? "4 3" : undefined}
            opacity={s.highlight === false ? 0.35 : 1}
          />
        ))}
        {labels.map((lab, i) =>
          i % step === 0 || i === n - 1 ? (
            <text key={i} x={x(i)} y={H - 6} textAnchor="middle" fontSize={9} fill={TOKENS.ink2}>
              {fmtX(lab, i)}
            </text>
          ) : null,
        )}
        {barLabel && (
          <text x={W - m.r} y={m.t + 8} textAnchor="end" fontSize={9} fill={TOKENS.ink2}>
            {barLabel}
          </text>
        )}
        {active != null && <line x1={x(active)} x2={x(active)} y1={m.t} y2={H - m.b} stroke={TOKENS.ink2} strokeDasharray="2 2" />}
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
          <div className="mb-0.5 text-ink2">{fmtX(labels[hover], hover)}</div>
          {lines.map((s) =>
            s.values[hover] != null ? (
              <div key={s.label} className="flex justify-between gap-3 tabular">
                <span className={lang === "ur" ? "urdu leading-tight" : ""} style={{ color: TOKENS.ink }}>
                  <span className="mr-1 inline-block h-2 w-2 rounded-sm" style={{ background: s.color }} />
                  {s.label}
                </span>
                <span>{(s.values[hover] as number).toFixed(1)}</span>
              </div>
            ) : null,
          )}
          {bars.map((b) => (
            <div key={b.label} className="flex justify-between gap-3 tabular text-ink2">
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
  const rowH = 22;
  const H = height ?? rows.length * rowH + 8;
  const max = Math.max(1e-9, ...rows.map((r) => Math.abs(r.value)));
  // label column sized to the longest label (about 5.7 px a character at 10 px), the value text after the bar
  const labelW = Math.min(180, Math.max(56, Math.max(...rows.map((r) => r.label.length)) * 5.7 + 10));
  const x = scaleLinear().domain([0, max]).range([0, Math.max(40, W - labelW - 70)]);
  return (
    <div ref={box}>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="w-full" direction="ltr" role="img" aria-label={rows.map((r) => `${r.label} ${fmtV(r.value)}`).join(", ")}>
        {rows.map((r, i) => (
          <g key={r.label} transform={`translate(0 ${4 + i * rowH})`}>
            <text x={0} y={13} fontSize={10} fill={highlight === r.label ? TOKENS.ink : TOKENS.ink2} fontWeight={highlight === r.label ? 700 : 400}>
              {r.label}
            </text>
            <rect x={labelW} y={3} width={Math.max(1, x(Math.abs(r.value)))} height={rowH - 8} rx={3} fill={r.color} opacity={highlight && highlight !== r.label ? 0.55 : 1} />
            <text x={labelW + 4 + x(Math.abs(r.value))} y={13} fontSize={10} fill={TOKENS.ink} className="tabular">
              {fmtV(r.value)}
            </text>
          </g>
        ))}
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
  const rowH = 30;
  const H = rows.length * rowH + 30;
  const sorted = [...rows].sort((a, b) => Math.abs(b.high - b.low) - Math.abs(a.high - a.low));
  const ext = Math.max(1e-9, ...sorted.flatMap((r) => [Math.abs(r.low - base), Math.abs(r.high - base)]));
  const labelW = Math.min(200, Math.max(110, Math.max(...rows.map((r) => r.label.length)) * 5.6 + 12));
  const x = scaleLinear().domain([base - ext, base + ext]).range([labelW + 52, W - 52]);
  return (
    <div ref={box}>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="w-full" direction="ltr" role="img" aria-label="sensitivity">
        <line x1={x(base)} x2={x(base)} y1={14} y2={H - 4} stroke={TOKENS.ink2} strokeDasharray="2 2" />
        <text x={x(base)} y={10} textAnchor="middle" fontSize={9} fill={TOKENS.ink2} className="tabular">
          {fmtV(base)}
        </text>
        {sorted.map((r, i) => {
          const y0 = 18 + i * rowH;
          return (
            <g key={r.label}>
              <text x={0} y={y0 + 10} fontSize={9.5} fill={TOKENS.ink}>
                {r.label}
              </text>
              <text x={0} y={y0 + 21} fontSize={8.5} fill={TOKENS.ink2} className="tabular">
                {lowLabel} {r.lowValue} · {highLabel} {r.highValue}
              </text>
              {[
                ["low", r.low, r.lowValue, "#7fb6e0", 0],
                ["high", r.high, r.highValue, "#e9a23b", 1],
              ].map(([k, v, txt, col, sub]) => {
                const xv = x(v as number);
                const left = Math.min(xv, x(base));
                const right = xv >= x(base);
                const yb = y0 + 3 + (sub as number) * 11;
                return (
                  <g key={k as string}>
                    <rect x={left} y={yb} width={Math.max(1, Math.abs(xv - x(base)))} height={9} rx={2} fill={col as string} opacity={0.9} />
                    <text x={right ? xv + 3 : xv - 3} y={yb + 8} textAnchor={right ? "start" : "end"} fontSize={8.5} fill={TOKENS.ink} className="tabular">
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
  const rowH = 20;
  const H = rows.length * rowH + 16;
  const x = scaleBand<number>().domain(cols.map((_, i) => i)).range([34, W]).padding(0.08);
  return (
    <div ref={box}>
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" direction="ltr" role="img" aria-label="stress heat strip">
      {rows.map((r, ri) => (
        <g key={r} onMouseEnter={() => onHoverRow?.(r)} onMouseLeave={() => onHoverRow?.(null)}>
          <text x={0} y={ri * rowH + 14} fontSize={10} fill={highlightRow === r ? TOKENS.ink : TOKENS.ink2} fontWeight={highlightRow === r ? 700 : 400}>
            {r}
          </text>
          {cols.map((c, ci) => {
            const v = values[ri][ci];
            return (
              <g key={c}>
                <rect x={x(ci)} y={ri * rowH + 2} width={x.bandwidth()} height={rowH - 4} rx={3} fill={color(v)} stroke={highlightRow === r ? TOKENS.ink : "none"} strokeWidth={1} />
                <text x={(x(ci) ?? 0) + x.bandwidth() / 2} y={ri * rowH + 14} textAnchor="middle" fontSize={8.5} fill={v > 0.55 ? "#111" : TOKENS.ink} className="tabular">
                  {fmtV(v)}
                </text>
              </g>
            );
          })}
        </g>
      ))}
      {cols.map((c, ci) => (
        <text key={c} x={(x(ci) ?? 0) + x.bandwidth() / 2} y={H - 2} textAnchor="middle" fontSize={8.5} fill={TOKENS.ink2}>
          {c}
        </text>
      ))}
    </svg>
    </div>
  );
}

export function Histogram({ bins, values, color, fmtV }: { bins: string[]; values: number[]; color: string; fmtV: (v: number) => string }) {
  const [box, W] = useWidth();
  const H = 96;
  const x = scaleBand<number>().domain(bins.map((_, i) => i)).range([4, W - 4]).padding(0.16);
  const y = scaleLinear().domain([0, Math.max(1e-9, ...values)]).range([H - 18, 12]);
  return (
    <div ref={box}>
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" direction="ltr" role="img" aria-label="histogram">
      {values.map((v, i) => (
        <g key={bins[i]}>
          <rect x={x(i)} y={y(v)} width={x.bandwidth()} height={H - 18 - y(v)} rx={3} fill={color} />
          <text x={(x(i) ?? 0) + x.bandwidth() / 2} y={y(v) - 3} textAnchor="middle" fontSize={8.5} fill={TOKENS.ink} className="tabular">
            {fmtV(v)}
          </text>
          <text x={(x(i) ?? 0) + x.bandwidth() / 2} y={H - 5} textAnchor="middle" fontSize={8.5} fill={TOKENS.ink2}>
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
  const H = 150;
  const m = { l: 30, r: 8, t: 8, b: 22 };
  const x = scaleLinear().domain([0.4, 1]).range([m.l, W - m.r]);
  const y = scaleLinear().domain([0.4, 1]).range([H - m.b, m.t]);
  return (
    <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="w-full" direction="ltr" role="img" aria-label="reliability">
      {[0.5, 0.8, 0.9].map((v) => (
        <g key={v}>
          <line x1={x(v)} x2={x(v)} y1={m.t} y2={H - m.b} stroke={TOKENS.grid} strokeWidth={0.6} />
          <text x={x(v)} y={H - 8} textAnchor="middle" fontSize={8.5} fill={TOKENS.ink2}>
            {Math.round(v * 100)}
          </text>
          <text x={m.l - 4} y={y(v) + 3} textAnchor="end" fontSize={8.5} fill={TOKENS.ink2}>
            {Math.round(v * 100)}
          </text>
        </g>
      ))}
      <line x1={x(0.4)} x2={x(1)} y1={y(0.4)} y2={y(1)} stroke={TOKENS.ink2} strokeDasharray="3 2" />
      {series.map((s) => (
        <g key={s.label}>
          <path d={line<number>().x((_, i) => x(s.nominal[i])).y((v) => y(v))(s.empirical) ?? ""} fill="none" stroke={s.color} strokeWidth={2} />
          {s.empirical.map((v, i) => (
            <circle key={i} cx={x(s.nominal[i])} cy={y(v)} r={3.2} fill={s.color} stroke={TOKENS.card} strokeWidth={1.5}>
              <title>{`${s.label}: ${Math.round(s.nominal[i] * 100)} % nominal → ${(v * 100).toFixed(1)} % observed`}</title>
            </circle>
          ))}
        </g>
      ))}
    </svg>
  );
}
