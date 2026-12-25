"use client";

// The farm as one shared element across tabs. Each tab reserves a FarmSlot; the stage, which lives in the shell and is
// never remounted, animates its frame to the active tab's slot (--dur-frame), and fades away on a tab without one.
// It holds the deck.gl scene, the hover card, the legend, the camera presets and, on Compare, the split divider.
import dynamic from "next/dynamic";
import { motion } from "motion/react";
import { Box, Rotate3d } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from "react";
import { useBox } from "../charts/kit";
import type { CameraMode, HoverInfo } from "./FarmScene";
import { seasonFrame, weekFrame, type Frame } from "./frames";
import { RAMP, STRESS_BANDS, rampColor, rgbCss } from "@/lib/colors";
import { fmt } from "@/lib/format";
import { t } from "@/lib/i18n";
import { T } from "@/lib/motion";
import { useUi, type Tab } from "@/lib/store";
import type { SeasonPatches, SeasonSeries, SnapshotV2 } from "@/lib/types";

const FarmScene = dynamic(() => import("./FarmScene"), { ssr: false });

// ---------------------------------------------------------------- slots
type Rect = { x: number; y: number; w: number; h: number };
interface SlotApi {
  register: (tab: Tab, el: HTMLElement | null) => void;
}
const SlotCtx = createContext<SlotApi | null>(null);

/** Where the farm sits on a tab. */
export function FarmSlot({ tab, className = "" }: { tab: Tab; className?: string }) {
  const api = useContext(SlotCtx);
  const ref = useRef<HTMLDivElement | null>(null);
  useLayoutEffect(() => {
    api?.register(tab, ref.current);
    return () => api?.register(tab, null);
  }, [api, tab]);
  return <div ref={ref} className={className} data-farm-slot={tab} />;
}

/** An element's layout box relative to root, ignoring CSS transforms (the tab crossfade shifts content). */
function layoutRect(el: HTMLElement, root: HTMLElement): Rect {
  let x = 0;
  let y = 0;
  let n: HTMLElement | null = el;
  while (n && n !== root) {
    x += n.offsetLeft;
    y += n.offsetTop;
    n = n.offsetParent as HTMLElement | null;
  }
  return { x, y, w: el.offsetWidth, h: el.offsetHeight };
}

export function FarmSlotProvider({ root, children }: { root: RefObject<HTMLElement | null>; children: (rect: Rect | null) => ReactNode }) {
  const { tab } = useUi();
  const slots = useRef(new Map<Tab, HTMLElement>());
  const [rect, setRect] = useState<Rect | null>(null);
  const measure = useCallback(() => {
    const el = slots.current.get(tab);
    const r = root.current;
    setRect(el && r ? layoutRect(el, r) : null);
  }, [tab, root]);
  const api = useMemo<SlotApi>(
    () => ({
      register: (t2, el) => {
        if (el) slots.current.set(t2, el);
        else slots.current.delete(t2);
        requestAnimationFrame(measure);
      },
    }),
    [measure],
  );
  useLayoutEffect(() => {
    measure();
    const el = slots.current.get(tab);
    const ro = new ResizeObserver(measure);
    if (el) ro.observe(el);
    if (root.current) ro.observe(root.current);
    // a tab grows with its content (one column under 1024 px; on a desktop, rows at least the window's height): content
    // above the slot that grows (a font arriving, a chart's data) moves the slot without resizing it, but it does resize
    // the column
    const column = el?.closest("[role=tabpanel]")?.firstElementChild;
    if (column) ro.observe(column);
    document.fonts?.ready.then(measure);
    return () => ro.disconnect();
  }, [tab, measure, root]);
  return <SlotCtx.Provider value={api}>{children(rect)}</SlotCtx.Provider>;
}

// ---------------------------------------------------------------- the stage
export default function FarmStage({
  rect,
  snap,
  series,
  spatches,
  units,
  killas,
  onArrived,
}: {
  rect: Rect | null;
  snap: SnapshotV2;
  series: SeasonSeries | null;
  spatches: SeasonPatches | null;
  units: GeoJSON.FeatureCollection | null;
  killas: GeoJSON.FeatureCollection | null;
  onArrived: () => void;
}) {
  const ui = useUi();
  const { tab, lang, variant, day, seasonDay, compareDay, split, setSplit, focusUnit, setFocusUnit, hoverUnit, setHoverUnit, reduced } = ui;
  const ur = lang === "ur";
  const last = useRef<Rect | null>(null);
  if (rect) last.current = rect;
  const shown = rect ?? last.current;
  const [box, size] = useBox<HTMLDivElement>();
  const [hover, setHover] = useState<HoverInfo | null>(null);
  const [preset, setPreset] = useState<"overview" | "top">("overview");
  const [cameraKey, setCameraKey] = useState(0);
  const compare = tab === "compare" && series && spatches;

  const frames = useMemo<Frame[]>(() => {
    // the split mirrors in Urdu like the rest of the layout: the usual practice sits on the reading side first
    if (compare) return (ur ? (["B5", "B2"] as const) : (["B2", "B5"] as const)).map((p) => seasonFrame(snap, series, spatches, p, compareDay, lang));
    if (tab === "season" && series && spatches) return [seasonFrame(snap, series, spatches, "B5", seasonDay, lang)];
    return [weekFrame(snap, variant, "B5", tab === "week" ? day : 0, lang)];
  }, [compare, tab, snap, series, spatches, compareDay, seasonDay, day, variant, lang]);

  // a new tab, a preset or a unit focus flies the camera to its fitted view
  const camera: CameraMode = focusUnit ? { unit: focusUnit } : preset;
  useEffect(() => {
    setCameraKey((k) => k + 1);
  }, [tab, preset, focusUnit]);
  useEffect(() => {
    if (tab !== "week" && tab !== "season") setPreset("overview");
  }, [tab]);

  // on a tab that scrolls, the wheel over the farm scrolls the tab, as it does everywhere else on the page; the farm still
  // zooms with ctrl and the wheel, or a trackpad's pinch, which the browser sends as a wheel event with ctrl. (Touch: the
  // scene lets a vertical swipe scroll the page, FarmScene's touchAction.)
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey || e.metaKey) return;
      const scroller = el.closest("main");
      if (scroller && scroller.scrollHeight - scroller.clientHeight > 1) e.stopPropagation();
    };
    el.addEventListener("wheel", onWheel, { capture: true, passive: true });
    return () => el.removeEventListener("wheel", onWheel, { capture: true });
  }, [box]);

  // a first visit to the one tab without the farm (Accuracy) has nothing to wait for
  useEffect(() => {
    if (tab === "accuracy" && !last.current) onArrived();
  }, [tab, onArrived]);

  const visible = Boolean(rect);
  const h = hover && frames[hover.frame];
  const tipUnit = hover?.patch.unit_id ?? "";
  const narrow = size.w < 560;
  return (
    <motion.div
      className="absolute z-10"
      initial={false}
      animate={shown ? { left: shown.x, top: shown.y, width: shown.w, height: shown.h, opacity: visible ? 1 : 0 } : { opacity: 0 }}
      transition={{ ...T.frame, opacity: T.tab }}
      style={{ pointerEvents: visible ? "auto" : "none" }}
      aria-hidden={!visible}
    >
      <div ref={box} className="relative size-full" role="img" aria-label={snap.farm.name}>
        {size.w > 0 && (
          <FarmScene
            snap={snap}
            frames={frames}
            units={units}
            killas={killas}
            split={compare ? split : null}
            width={size.w}
            height={size.h}
            camera={camera}
            cameraKey={cameraKey}
            focusUnit={focusUnit}
            onFocusUnit={setFocusUnit}
            hoverUnit={hoverUnit}
            onHoverUnit={setHoverUnit}
            onHover={setHover}
            reduced={reduced}
            onArrived={onArrived}
            pillText={(u) => u}
          />
        )}

        {/* the hover card */}
        {hover && h && (
          <div
            className="pointer-events-none absolute z-20 min-w-48 rounded-chip bg-surface px-3 py-2 text-caption shadow-float ring-1 ring-hairline"
            style={{ left: Math.min(hover.x + 14, size.w - 220), top: Math.max(8, hover.y - 12) }}
            dir={ur ? "rtl" : "ltr"}
          >
            <div className="flex items-center gap-2 text-label font-semibold text-ink">
              <span className="size-2.5 rounded-pill" style={{ background: rgbCss(rampColor(h.ratio[hover.index])) }} />
              <span className={ur ? "urdu" : ""}>
                {t("tt_killa", lang, { k: hover.patch.killa })}, {t("tt_unit", lang, { u: tipUnit })}
              </span>
            </div>
            <div className={`mt-1 text-muted ${ur ? "urdu" : ""}`}>
              {h.depletion?.[hover.index] != null && h.raw?.[hover.index] != null
                ? t("tt_soil", lang, { dr: fmt.int(h.depletion[hover.index]!), raw: fmt.int(h.raw[hover.index]!) })
                : t("tt_ratio", lang, { p: fmt.pct(h.ratio[hover.index]) })}
            </div>
            {h.probs[tipUnit] != null && <div className={`text-muted ${ur ? "urdu" : ""}`}>{t("tt_chance", lang, { p: fmt.prob(h.probs[tipUnit]!) })}</div>}
            <div className={`text-ink ${ur ? "urdu" : ""}`}>{h.next[tipUnit] ? t("tt_next", lang, { when: h.next[tipUnit]! }) : t("tt_none", lang)}</div>
          </div>
        )}

        {/* the legend: the ramp, its bands, and water (the title only where there is room) */}
        {visible && tab !== "overview" && (
          <div className={`pointer-events-none absolute bottom-3 flex items-center gap-3 rounded-chip bg-surface/90 px-3 py-2 text-caption text-muted shadow-float ${ur ? "right-3" : "left-3"}`}>
            {!narrow && tab !== "compare" && <span className={`font-semibold text-ink ${ur ? "urdu" : ""}`}>{t("legend_title", lang)}</span>}
            <span className={ur ? "urdu" : ""}>{t(`b_${STRESS_BANDS[0].key}`, lang)}</span>
            <span className={`flex h-2 overflow-hidden rounded-pill ${narrow ? "w-14" : "w-20"}`} aria-hidden>
              {RAMP.map(([, c]) => (
                <span key={c} className="flex-1" style={{ background: c }} />
              ))}
            </span>
            <span className={ur ? "urdu" : ""}>{t(`b_${STRESS_BANDS[4].key}`, lang)}</span>
            <span className="flex items-center gap-2">
              <span className="size-2.5 rounded-pill bg-irrigating" />
              <span className={ur ? "urdu" : ""}>{t("being_watered", lang)}</span>
            </span>
          </div>
        )}

        {/* camera presets, top corner (the legend owns the bottom) */}
        {visible && (tab === "week" || tab === "season") && (
          <div className={`absolute top-3 flex gap-1 rounded-control bg-surface/90 p-1 shadow-float ${ur ? "left-3" : "right-3"}`}>
            {(
              [
                ["overview", Rotate3d, "view_overview"],
                ["top", Box, "view_top"],
              ] as const
            ).map(([p, Icon, k]) => (
              <button
                key={p}
                type="button"
                aria-label={t(k, lang)}
                title={t(k, lang)}
                aria-pressed={preset === p && !focusUnit}
                onClick={() => {
                  setFocusUnit(null);
                  setPreset(p);
                  setCameraKey((x) => x + 1);
                }}
                className={`grid size-8 place-items-center rounded-chip transition-colors ${preset === p && !focusUnit ? "bg-fill text-ink" : "text-muted hover:text-ink"}`}
              >
                <Icon size={16} strokeWidth={2} />
              </button>
            ))}
          </div>
        )}

        {/* the compare split: corner labels and the divider */}
        {compare && <Divider split={split} setSplit={setSplit} width={size.w} lang={lang} />}
      </div>
    </motion.div>
  );
}

function Divider({ split, setSplit, width, lang }: { split: number; setSplit: (s: number) => void; width: number; lang: "en" | "ur" }) {
  const drag = useRef(false);
  const ur = lang === "ur";
  const move = (clientX: number, el: HTMLElement) => {
    const r = el.parentElement!.getBoundingClientRect();
    setSplit(Math.min(0.78, Math.max(0.22, (clientX - r.left) / r.width)));
  };
  return (
    <>
      <span className={`pointer-events-none absolute top-3 rounded-pill bg-surface/90 px-3 py-1 text-label font-semibold text-ink shadow-float ${ur ? "urdu right-3" : "left-3"}`}>{t("flooding_title", lang)}</span>
      <span className={`pointer-events-none absolute top-3 rounded-pill bg-surface/90 px-3 py-1 text-label font-semibold text-ink shadow-float ${ur ? "left-3" : "right-3"}`}>EvenField</span>
      <div
        role="slider"
        data-shot="divider"
        tabIndex={0}
        aria-label={t("split_hint", lang)}
        aria-valuemin={22}
        aria-valuemax={78}
        aria-valuenow={Math.round(split * 100)}
        className="group absolute top-0 bottom-0 z-10 w-8 -translate-x-1/2 cursor-ew-resize touch-none"
        style={{ left: split * width }}
        onPointerDown={(e) => {
          drag.current = true;
          e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerMove={(e) => drag.current && move(e.clientX, e.currentTarget)}
        onPointerUp={() => (drag.current = false)}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft") setSplit(Math.max(0.22, split - 0.04));
          if (e.key === "ArrowRight") setSplit(Math.min(0.78, split + 0.04));
        }}
      >
        <span className="absolute top-0 bottom-0 left-1/2 w-0.5 -translate-x-1/2 bg-surface/90 shadow-float" />
        <span className="absolute top-1/2 left-1/2 grid h-10 w-6 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-pill bg-surface shadow-float transition-transform group-hover:scale-105">
          <span className="h-4 w-0.5 rounded-pill bg-neutral" />
        </span>
      </div>
    </>
  );
}
