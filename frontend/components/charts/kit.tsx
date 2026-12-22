"use client";

// The chart kit (d3-scale and d3-shape on SVG). Charts draw at their measured pixel size, use two or three light
// gridlines, label their lines directly instead of using legends, emphasise at most two series (EvenField in the water
// colour, comparisons in the neutral), morph when their data changes, and show a crosshair with a compact tooltip on
// hover. Each chart keeps its data table and PNG export in one overflow menu.
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Ellipsis } from "lucide-react";
import { useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { Popover } from "../ui/Overlay";
import { CSSV, THEMES } from "@/lib/colors";
import { rtl, t } from "@/lib/i18n";
import { DUR, EASE_OUT, T } from "@/lib/motion";
import { useUi } from "@/lib/store";

/** The pixel size of a box, measured before paint and followed as it changes. */
export function useBox<T extends HTMLElement = HTMLDivElement>(): [RefObject<T | null>, { w: number; h: number }] {
  const ref = useRef<T | null>(null);
  const [box, setBox] = useState({ w: 0, h: 0 });
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => {
      const r = el.getBoundingClientRect();
      setBox((b) => (Math.abs(b.w - r.width) < 0.5 && Math.abs(b.h - r.height) < 0.5 ? b : { w: Math.round(r.width), h: Math.round(r.height) }));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, box];
}

/** A path that morphs to its new shape when the data changes (instantly with reduced motion). */
export function MorphPath({ d, ...rest }: { d: string } & React.SVGProps<SVGPathElement>) {
  const reduced = useReducedMotion();
  return (
    <motion.path
      initial={false}
      animate={{ d }}
      transition={reduced ? { duration: 0 } : { duration: DUR.data, ease: EASE_OUT }}
      fill="none"
      vectorEffect="non-scaling-stroke"
      {...(rest as object)}
    />
  );
}

/** A horizontal bar anchored at x0: square at its baseline, with r px corners at its data end. */
export function barRight(x0: number, y: number, w: number, h: number, r = 4): string {
  const k = Math.max(0, Math.min(r, w, h / 2));
  return `M${x0} ${y}H${x0 + w - k}Q${x0 + w} ${y} ${x0 + w} ${y + k}V${y + h - k}Q${x0 + w} ${y + h} ${x0 + w - k} ${y + h}H${x0}Z`;
}

/** A vertical bar standing on the baseline y0: square at its foot, with r px corners at its top. */
export function barUp(x: number, y: number, w: number, y0: number, r = 4): string {
  const h = Math.max(0, y0 - y);
  const k = Math.max(0, Math.min(r, h, w / 2));
  return `M${x} ${y0}V${y + k}Q${x} ${y} ${x + k} ${y}H${x + w - k}Q${x + w} ${y} ${x + w} ${y + k}V${y0}Z`;
}

/** Three ticks for a linear scale that starts at zero: zero, the middle and the (nice) top. */
export function ticks3(scale: { domain: () => number[] }): number[] {
  const top = scale.domain()[1];
  return [0, top / 2, top];
}

/** Horizontal gridlines with their values, at most three. */
export function GridY({ ticks, y, x0, x1, format, side = "left" }: { ticks: number[]; y: (v: number) => number; x0: number; x1: number; format: (v: number) => string; side?: "left" | "right" }) {
  return (
    <g>
      {ticks.map((v) => (
        <g key={v}>
          <line x1={x0} x2={x1} y1={y(v)} y2={y(v)} stroke={CSSV.hairline} strokeWidth={1} shapeRendering="crispEdges" />
          <text x={side === "left" ? x0 : x1} y={y(v) - 6} textAnchor={side === "left" ? "start" : "end"} className="fill-muted text-caption tabular-nums">
            {format(v)}
          </text>
        </g>
      ))}
    </g>
  );
}

/** A direct label: text with a halo in the page colour, so it stays legible over gridlines. */
export function Label({ x, y, children, anchor = "start", tone = "muted", weight = 400, size = "caption" }: { x: number; y: number; children: ReactNode; anchor?: "start" | "middle" | "end"; tone?: "ink" | "muted" | "water"; weight?: 400 | 600; size?: "caption" | "label" }) {
  return (
    <text
      x={x}
      y={y}
      textAnchor={anchor}
      className={`tabular-nums ${size === "label" ? "text-label" : "text-caption"} ${tone === "ink" ? "fill-ink" : tone === "water" ? "fill-water-text" : "fill-muted"}`}
      fontWeight={weight}
      stroke={CSSV.page}
      strokeWidth={4}
      strokeLinejoin="round"
      paintOrder="stroke"
    >
      {typeof children === "string" ? rtl(children) : children}
    </text>
  );
}

/** Month labels on a daily axis: each month's first day, and the series' first day only when there is room before the
 * next label (a season that starts on 26 November would otherwise print "Nov" over "Dec"). */
export function monthTicks(dates: string[], x: (i: number) => number, minGap = 36): { i: number; m: string }[] {
  const starts = dates.flatMap((d, i) => (i > 0 && d.slice(5, 7) !== dates[i - 1].slice(5, 7) ? [{ i, m: d.slice(0, 7) }] : []));
  const lead = dates.length > 0 && (starts.length === 0 || x(starts[0].i) - x(0) >= minGap) ? [{ i: 0, m: dates[0].slice(0, 7) }] : [];
  return [...lead, ...starts];
}

/** Spread end labels apart so none overlap (min gap in px), keeping their order. */
export function spread(ys: number[], gap: number, lo: number, hi: number): number[] {
  const order = ys.map((y, i) => [y, i] as const).sort((a, b) => a[0] - b[0]);
  const out = new Array<number>(ys.length);
  let prev = -Infinity;
  for (const [y, i] of order) {
    const v = Math.max(y, prev + gap);
    out[i] = v;
    prev = v;
  }
  const over = Math.max(0, prev - hi);
  return out.map((v) => Math.max(lo, v - over));
}

/** The hover layer: tracks the pointer, reports the nearest index, and draws the crosshair. */
export function Hover({ x0, x1, y0, y1, n, xOf, active, onIndex }: { x0: number; x1: number; y0: number; y1: number; n: number; xOf: (i: number) => number; active: number | null; onIndex: (i: number | null) => void }) {
  return (
    <g>
      {active != null && <line x1={xOf(active)} x2={xOf(active)} y1={y0} y2={y1} stroke={CSSV.muted} strokeWidth={1} strokeDasharray="2 3" />}
      <rect
        x={x0}
        y={y0}
        width={Math.max(0, x1 - x0)}
        height={Math.max(0, y1 - y0)}
        fill="transparent"
        onPointerMove={(e) => {
          const r = (e.currentTarget as SVGRectElement).getBoundingClientRect();
          const px = x0 + ((e.clientX - r.left) / r.width) * (x1 - x0);
          let best = 0;
          let bd = Infinity;
          for (let i = 0; i < n; i++) {
            const d = Math.abs(xOf(i) - px);
            if (d < bd) {
              bd = d;
              best = i;
            }
          }
          onIndex(best);
        }}
        onPointerLeave={() => onIndex(null)}
      />
    </g>
  );
}

/** A compact tooltip placed beside the crosshair, inside the chart's box. */
export function Tip({ show, x, y, w, children }: { show: boolean; x: number; y: number; w: number; children: ReactNode }) {
  const flip = x > w * 0.62;
  return (
    <AnimatePresence>
      {show && (
        <motion.div
          initial={{ opacity: 0, scale: 0.96 }}
          animate={{ opacity: 1, scale: 1, x: flip ? x - 12 : x + 12, y }}
          exit={{ opacity: 0 }}
          transition={T.pop}
          style={{ translateX: flip ? "-100%" : "0%", transformOrigin: flip ? "100% 0%" : "0% 0%" }}
          className="pointer-events-none absolute top-0 left-0 z-20 min-w-36 rounded-chip bg-surface px-3 py-2 text-caption shadow-float ring-1 ring-hairline"
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function TipRow({ color, label, value }: { color?: string; label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <span className="flex items-center gap-2 text-muted">
        {color && <span className="size-2 rounded-pill" style={{ background: color }} />}
        {label}
      </span>
      <span dir="ltr" className="font-semibold text-ink tabular-nums">
        {value}
      </span>
    </div>
  );
}

// The PNG export draws the SVG as an image, where page CSS does not apply: every element's computed paint and font
// are written inline first, so the picture matches the screen in either theme.
function downloadPng(svg: SVGSVGElement | null, name: string) {
  if (!svg) return;
  const cs = getComputedStyle(document.documentElement);
  const clone = svg.cloneNode(true) as SVGSVGElement;
  const src = svg.querySelectorAll<SVGElement>("*");
  const dst = clone.querySelectorAll<SVGElement>("*");
  src.forEach((el, i) => {
    const s = getComputedStyle(el);
    dst[i]?.setAttribute(
      "style",
      `fill:${s.fill};stroke:${s.stroke};stroke-width:${s.strokeWidth};stroke-dasharray:${s.strokeDasharray};opacity:${s.opacity};font-size:${s.fontSize};font-weight:${s.fontWeight};paint-order:${s.paintOrder}`,
    );
  });
  const xml = new XMLSerializer()
    .serializeToString(clone)
    .replace(/var\((--[\w-]+)\)/g, (_, v: string) => cs.getPropertyValue(v).trim() || THEMES.light.muted)
    .replace("<svg", `<svg font-family="Inter, -apple-system, sans-serif"`);
  const { width, height } = svg.getBoundingClientRect();
  const img = new Image();
  img.onload = () => {
    const c = document.createElement("canvas");
    c.width = width * 2;
    c.height = height * 2;
    const g = c.getContext("2d");
    if (!g) return;
    g.fillStyle = cs.getPropertyValue("--page").trim() || THEMES.light.page;
    g.fillRect(0, 0, c.width, c.height);
    g.drawImage(img, 0, 0, c.width, c.height);
    const a = document.createElement("a");
    a.download = `${name}.png`;
    a.href = c.toDataURL("image/png");
    a.click();
  };
  img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(xml)}`;
}

/** One overflow menu per chart: its data table (in a sheet) and a PNG of the chart. */
export function ChartMenu({ title, table, svg, name }: { title: string; table: { columns: string[]; rows: (string | number)[][] }; svg: RefObject<SVGSVGElement | null>; name: string }) {
  const { lang, setSheet } = useUi();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLButtonElement | null>(null);
  const item = "flex w-full items-center rounded-chip px-3 py-2 text-start text-label text-ink transition-colors hover:bg-fill";
  return (
    <>
      <button
        ref={ref}
        type="button"
        aria-label={t("chart_menu", lang)}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="grid size-8 shrink-0 place-items-center rounded-pill text-muted transition-colors hover:bg-fill hover:text-ink"
      >
        <Ellipsis size={18} strokeWidth={2} />
      </button>
      <Popover open={open} onClose={() => setOpen(false)} anchor={ref} label={t("chart_menu", lang)} width={200} align="end">
        <div className="-m-2 flex flex-col">
          <button type="button" className={item} onClick={() => (setOpen(false), setSheet({ kind: "table", title, ...table }))}>
            {t("data_table", lang)}
          </button>
          <button type="button" className={item} onClick={() => (setOpen(false), downloadPng(svg.current, name))}>
            {t("download_png", lang)}
          </button>
        </div>
      </Popover>
    </>
  );
}

/** A chart's frame: its title (only where it needs one) and its overflow menu, an optional line under the title, the
 * drawing, and an optional footer (a key or the end values). */
export function ChartFrame({
  title,
  menu,
  sub,
  footer,
  children,
  className = "",
}: {
  title?: ReactNode;
  menu?: ReactNode;
  sub?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const { lang } = useUi();
  return (
    <figure className={`flex min-h-0 min-w-0 flex-col ${className}`}>
      {(title || menu) && (
        <figcaption className="flex items-center justify-between gap-4">
          <span className={`text-title ${lang === "ur" ? "urdu" : ""}`}>{title}</span>
          {menu}
        </figcaption>
      )}
      {sub}
      <div className="relative min-h-0 flex-1">{children}</div>
      {footer}
    </figure>
  );
}
