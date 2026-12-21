"use client";

// The block-style farm: one extruded column per 40 m patch over the farm's own Sentinel-2 scene. Height and colour
// show depletion relative to the stress line (Dr / RAW). The killa grid and the irrigation-unit outlines lie on the
// ground in neutral ink, so that colour on the map always means stress (warm) or water (the accent). Units being
// irrigated glow water-blue and settle as their depletion falls. Compare mode shows two synchronised 3D views of the
// same day (usual practice | EvenField).
//
// Motion: on first load the camera flies in while the columns rise in a sweep from north to south, the direction of
// the satellite's pass; the scene is lit by a low winter sun and a cool sky fill; day changes ease out; hover dimming
// has its own fast transition. With reduced motion the scene appears in its final state and nothing animates.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import DeckGL from "@deck.gl/react";
import { BitmapLayer, GeoJsonLayer, PolygonLayer, TextLayer } from "@deck.gl/layers";
import { AmbientLight, DirectionalLight, LightingEffect, WebMercatorViewport, type InteractionState, type MapViewState, type PickingInfo } from "@deck.gl/core";
import { Map } from "react-map-gl/maplibre";
import type { StyleSpecification } from "maplibre-gl";
import { glow, hexToRgb, rgb, stressColor, STRESS_CLASSES, TOKENS } from "@/lib/colors";
import { assetUrl } from "@/lib/data";
import { fmt } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { Lang, PatchV2, SnapshotV2 } from "@/lib/types";
import { CAMERAS, initialView, type CameraName } from "@/lib/view";

const ELEVATION_M_PER_RAW = 55; // one stress line of depletion -> a 55 m column
const INSET = 0.94; // block footprint relative to the 40 m patch
const SWEEP_MS = 1100; // the rise travels across the farm from north to south
const RISE_MS = 900; // each column's own rise
const INTRO_CAMERA_MS = 2600;
const HOVER_MS = 140;
const CAMERA_MS = 1100;

// interface tokens as WebGL colours (lib/colors.ts mirrors app/globals.css)
const rgb3 = (hex: string) => hexToRgb(hex).slice(0, 3) as [number, number, number];
const INK = rgb3(TOKENS.ink);
const SURFACE = rgb3(TOKENS.surface1);
const BG = rgb3(TOKENS.bg);
const LINE_STRONG = hexToRgb(TOKENS.lineStrong);

const easeOutCubic = (x: number) => 1 - (1 - x) ** 3;
const easeInOutCubic = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2);

/** A camera part-way between two views (k from 0 to 1). */
function lerpView(a: MapViewState, b: MapViewState, k: number): MapViewState {
  const mix = (x: number | undefined, y: number | undefined) => (x ?? 0) + ((y ?? 0) - (x ?? 0)) * k;
  return {
    ...b,
    longitude: mix(a.longitude, b.longitude),
    latitude: mix(a.latitude, b.latitude),
    zoom: mix(a.zoom, b.zoom),
    pitch: mix(a.pitch, b.pitch),
    bearing: mix(a.bearing, b.bearing),
  };
}

export interface MapFrame {
  key: string; // stable identity of the view ("B2", "B5", ...)
  version: string; // changes whenever the frame's data changes (plan key and day): drives the layer updates
  label: string;
  ratio: (p: PatchV2, idx: number) => number; // depletion / RAW
  depletion: (p: PatchV2, idx: number) => number | null; // mm, when the frame has it
  raw: (p: PatchV2, idx: number) => number | null; // the patch's stress line in mm, when the frame has it
  irrigating: Set<string>; // unit ids watered at this moment
  nextIrrigation: Record<string, string | null>; // unit -> display label of its next planned irrigation
  probs: Record<string, number | null>; // unit -> unit_average_stressed at this moment
}

function centroid(geom: GeoJSON.Geometry): [number, number] {
  const ring =
    geom.type === "Polygon"
      ? (geom.coordinates[0] as number[][])
      : geom.type === "MultiPolygon"
        ? (geom.coordinates.slice().sort((a, b) => b[0].length - a[0].length)[0][0] as number[][])
        : [];
  const n = Math.max(ring.length - 1, 1);
  let x = 0;
  let y = 0;
  for (let i = 0; i < n; i++) {
    x += ring[i][0];
    y += ring[i][1];
  }
  return [x / n, y / n];
}

const prefersReduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function Scene({
  snap,
  frame,
  units,
  killas,
  lang,
  view,
  onView,
  hoverUnit,
  setHoverUnit,
  reducedMotion,
  transitionMs,
  introT,
  fontReady,
  lighting,
  label,
}: {
  snap: SnapshotV2;
  frame: MapFrame;
  units: GeoJSON.FeatureCollection | null;
  killas: GeoJSON.FeatureCollection | null;
  lang: Lang;
  view: MapViewState;
  onView: (v: MapViewState, s?: InteractionState) => void;
  hoverUnit: string | null;
  setHoverUnit: (u: string | null) => void;
  reducedMotion: boolean;
  transitionMs: number;
  introT: number | null;
  fontReady: boolean;
  lighting: LightingEffect;
  label?: string;
}) {
  const style = useMemo<StyleSpecification>(
    () => ({
      version: 8,
      sources: {
        eox: { type: "raster", tiles: [snap.basemap.tiles], tileSize: 256, attribution: snap.basemap.attribution, maxzoom: 17 },
      },
      layers: [{ id: "eox", type: "raster", source: "eox", paint: { "raster-brightness-max": 0.58, "raster-saturation": -0.4, "raster-contrast": 0.05 } }],
    }),
    [snap.basemap],
  );
  const unitLabels = useMemo(
    () =>
      (units?.features ?? []).map((f) => ({
        id: String(f.properties?.unit_id ?? ""),
        position: [...centroid(f.geometry), 1.7 * ELEVATION_M_PER_RAW] as [number, number, number],
      })),
    [units],
  );
  const patchIdx = useMemo(() => Object.fromEntries(snap.patches.map((p, i) => [p.id, i])), [snap.patches]);
  // each 40 m block shrunk by about 1.2 m a side, leaving a thin gap that shows the ground lines between blocks
  const inset = useMemo(
    () =>
      Object.fromEntries(
        snap.patches.map((p) => {
          const n = p.poly.length - 1;
          const cx = p.poly.slice(0, n).reduce((a, q) => a + q[0], 0) / n;
          const cy = p.poly.slice(0, n).reduce((a, q) => a + q[1], 0) / n;
          return [p.id, p.poly.map(([x, y]) => [cx + (x - cx) * INSET, cy + (y - cy) * INSET] as [number, number])];
        }),
      ),
    [snap.patches],
  );
  // the intro's start delay for each block: northern blocks rise first
  const delay = useMemo(() => {
    const lat = Object.fromEntries(snap.patches.map((p) => [p.id, p.poly.reduce((a, q) => a + q[1], 0) / p.poly.length]));
    const vals = Object.values(lat);
    const hi = Math.max(...vals);
    const span = Math.max(hi - Math.min(...vals), 1e-9);
    return Object.fromEntries(Object.entries(lat).map(([id, y]) => [id, (SWEEP_MS * (hi - y)) / span]));
  }, [snap.patches]);
  const rise = (id: string) => (introT == null ? 1 : easeOutCubic(Math.min(1, Math.max(0, (introT - (delay[id] ?? 0)) / RISE_MS))));

  // a change of day or plan eases over transitionMs; a change of the hovered unit alone uses the fast hover timing
  const dataKey = `${frame.version}|${Array.from(frame.irrigating).join(",")}`;
  const lastKey = useRef(dataKey);
  const hoverOnly = lastKey.current === dataKey;
  useEffect(() => {
    lastKey.current = dataKey;
  }, [dataKey]);
  const dayMs = reducedMotion ? 0 : transitionMs;
  const colorMs = reducedMotion ? 0 : hoverOnly ? HOVER_MS : transitionMs;
  const trig = [frame.key, frame.version, Array.from(frame.irrigating).join(","), hoverUnit];
  const intro = introT != null;
  const labelOpacity = intro ? Math.min(1, Math.max(0, (introT - SWEEP_MS) / RISE_MS)) : 1;

  // Draw order matters: the blocks tile the farm, so the ground layers come after them. Deck's per-layer depth offset
  // lets a later layer win ties at the same height, so killa lines and unit outlines show on the ground wherever the
  // blocks are low (after an irrigation) and in the thin gaps between blocks, and are hidden behind tall blocks.
  const layers = [
    snap.imagery && new BitmapLayer({ id: "s2-truecolor", image: assetUrl(snap.imagery.url), bounds: snap.imagery.bounds, opacity: 0.9 }),
    new PolygonLayer<PatchV2>({
      id: "stress-columns",
      data: snap.patches,
      getPolygon: (p) => inset[p.id] ?? p.poly,
      extruded: true,
      wireframe: false,
      pickable: true,
      autoHighlight: true,
      highlightColor: [255, 250, 240, 56],
      getElevation: (p) => {
        const r = frame.ratio(p, patchIdx[p.id]);
        return (Number.isFinite(r) ? Math.min(Math.max(r, 0), 1.6) * ELEVATION_M_PER_RAW : 0) * rise(p.id);
      },
      getFillColor: (p) => {
        const base = stressColor(frame.ratio(p, patchIdx[p.id]), hoverUnit && hoverUnit !== p.unit_id ? 110 : 245);
        return frame.irrigating.has(p.unit_id) ? glow(base, 0.9) : base;
      },
      material: { ambient: 0.32, diffuse: 0.62, shininess: 28, specularColor: [58, 54, 50] },
      updateTriggers: { getElevation: [trig, introT], getFillColor: trig },
      transitions: intro
        ? {}
        : { getElevation: { duration: dayMs, easing: easeOutCubic }, getFillColor: { duration: colorMs, easing: easeOutCubic } },
      onHover: (info: PickingInfo<PatchV2>) => setHoverUnit(info.object ? info.object.unit_id : null),
    }),
    units &&
      new GeoJsonLayer({
        id: "unit-ground",
        data: units,
        filled: true,
        stroked: false,
        material: false,
        getFillColor: (f: GeoJSON.Feature) => [...INK, hoverUnit === f.properties?.unit_id ? 34 : 8] as [number, number, number, number],
        updateTriggers: { getFillColor: [hoverUnit] },
      }),
    killas &&
      new GeoJsonLayer({
        id: "killa-grid",
        data: killas,
        filled: false,
        stroked: true,
        material: false,
        getLineColor: [...INK, 64] as [number, number, number, number],
        lineWidthUnits: "pixels",
        getLineWidth: 1,
      }),
    units &&
      new GeoJsonLayer({
        id: "unit-outlines",
        data: units,
        filled: false,
        stroked: true,
        material: false,
        getLineColor: (f: GeoJSON.Feature) => [...INK, hoverUnit === f.properties?.unit_id ? 255 : 190] as [number, number, number, number],
        lineWidthUnits: "pixels",
        getLineWidth: (f: GeoJSON.Feature) => (hoverUnit === f.properties?.unit_id ? 3.5 : 2),
        updateTriggers: { getLineColor: [hoverUnit], getLineWidth: [hoverUnit] },
      }),
    new GeoJsonLayer({
      id: "field-boundary",
      data: snap.farm.boundary,
      filled: false,
      stroked: true,
      material: false,
      getLineColor: [...INK, 255] as [number, number, number, number],
      lineWidthUnits: "pixels",
      getLineWidth: 2,
    }),
    new TextLayer({
      // the id changes once the display face has loaded, so the glyph atlas is rebuilt in Sofia Sans Condensed
      id: `unit-labels-${fontReady ? "display" : "fallback"}`,
      data: unitLabels,
      getPosition: (d: { position: [number, number, number] }) => d.position,
      getText: (d: { id: string }) => d.id,
      getSize: 15,
      getColor: (d: { id: string }) => (hoverUnit === d.id ? [...BG, 255] : [...INK, 255]) as [number, number, number, number],
      background: true,
      getBackgroundColor: (d: { id: string }) => (hoverUnit === d.id ? [...INK, 250] : [...SURFACE, 235]) as [number, number, number, number],
      getBorderColor: LINE_STRONG,
      getBorderWidth: 1,
      backgroundBorderRadius: 6,
      backgroundPadding: [8, 4],
      fontFamily: "Sofia Sans Condensed, Sofia Sans, sans-serif",
      fontWeight: 650,
      billboard: true,
      opacity: labelOpacity,
      parameters: { depthCompare: "always" }, // labels float above the tallest block and are never hidden
      updateTriggers: { getColor: [hoverUnit], getBackgroundColor: [hoverUnit] },
    }),
  ].filter(Boolean);

  const tooltip = ({ object }: PickingInfo<PatchV2>) => {
    if (!object) return null;
    const i = patchIdx[object.id];
    const ratio = frame.ratio(object, i);
    const dr = frame.depletion(object, i);
    const raw = frame.raw(object, i);
    const cls = STRESS_CLASSES.find((c) => ratio < c.max) ?? STRESS_CLASSES[STRESS_CLASSES.length - 1];
    const p = frame.probs[object.unit_id];
    const nxt = frame.nextIrrigation[object.unit_id];
    const ur = lang === "ur";
    const font = ur ? "'Noto Nastaliq Urdu', 'Sofia Sans', serif" : "'Sofia Sans', sans-serif";
    const row = (k: string, v: string) =>
      `<div style="display:flex;justify-content:space-between;gap:16px"><span style="color:var(--color-ink-2)">${k}</span><bdi style="font-variant-numeric:tabular-nums">${v}</bdi></div>`;
    return {
      html: `<div dir="${ur ? "rtl" : "ltr"}" style="font-family:${font};font-size:12px;line-height:${ur ? 1.9 : 1.5};min-width:208px">
        <div style="font-family:'Sofia Sans Condensed','Sofia Sans',sans-serif;font-size:16px;font-weight:620;letter-spacing:-0.01em">${t("tt_killa", lang)} ${object.killa} · ${t("tt_unit", lang)} ${object.unit_id}</div>
        <div style="display:flex;align-items:center;gap:8px;margin:4px 0 8px"><span style="width:8px;height:8px;border-radius:2px;background:${rgb(stressColor(ratio))}"></span>${ur ? cls.ur : cls.en}</div>
        ${dr != null && raw != null ? row(t("tt_depletion", lang), `${fmt.int(dr)} mm / ${fmt.int(raw)} mm`) : ""}
        ${row(t("tt_ratio", lang), Number.isFinite(ratio) ? fmt.pct(ratio) : "–")}
        ${p != null ? row(snap.probability_names.unit_average_stressed[ur ? "ur_short" : "en_short"], fmt.prob(p)) : ""}
        ${row(t("tt_next", lang), nxt ?? t("tt_none", lang))}</div>`,
      style: {
        background: "var(--color-surface-3)",
        color: "var(--color-ink)",
        border: "1px solid var(--color-line-strong)",
        borderRadius: "6px",
        padding: "8px",
        boxShadow: "0 12px 32px -12px rgb(0 0 0 / 0.65)",
      },
    };
  };

  return (
    <div className="absolute inset-0">
      <DeckGL
        viewState={view}
        onViewStateChange={({ viewState, interactionState }) => onView(viewState as MapViewState, interactionState)}
        controller={{ dragRotate: true, touchRotate: true }}
        layers={layers}
        effects={[lighting]}
        getTooltip={tooltip}
        style={{ position: "absolute", inset: "0" }}
      >
        {/* attribution: the map's credits button (CommandCenter) and the page footer carry the full text */}
        <Map mapStyle={style} attributionControl={false} />
      </DeckGL>
      {label && (
        <div className="pointer-events-none absolute inset-x-0 top-0 flex h-8 items-center justify-center border-b border-line bg-surface-1">
          <span className={`font-display text-title font-semibold tracking-display ${lang === "ur" ? "urdu leading-none" : ""}`}>{label}</span>
        </div>
      )}
    </div>
  );
}

/** The farm's overview camera for a map box of w × h pixels: the patches' extent fitted with room to spare, pitched
 * and turned, aimed a little north so the rising columns keep headroom, and a little west so that on wide screens the
 * farm clears the readout and the legend on the left. */
function fitView(snap: SnapshotV2, w: number, h: number): MapViewState {
  let x0 = Infinity;
  let y0 = Infinity;
  let x1 = -Infinity;
  let y1 = -Infinity;
  for (const p of snap.patches)
    for (const [x, y] of p.poly) {
      x0 = Math.min(x0, x);
      y0 = Math.min(y0, y);
      x1 = Math.max(x1, x);
      y1 = Math.max(y1, y);
    }
  const width = Math.max(w, 240);
  const height = Math.max(h, 240);
  const fit = new WebMercatorViewport({ width, height }).fitBounds(
    [
      [x0, y0],
      [x1, y1],
    ],
    { padding: Math.round(Math.min(width, height) * 0.06) },
  );
  const wide = width / height > 1.25;
  return {
    longitude: fit.longitude - (wide ? (x1 - x0) * 0.08 : 0),
    latitude: fit.latitude + (y1 - y0) * 0.07,
    zoom: fit.zoom - 0.1,
    pitch: 50,
    bearing: -20,
  };
}

/** Where the intro starts: wider, lower and turned. */
const introStart = (v: MapViewState): MapViewState => ({ ...v, zoom: v.zoom - 1.3, pitch: 14, bearing: (v.bearing ?? 0) - 58 });

export default function FieldMap({
  snap,
  frames,
  units,
  killas,
  lang,
  hoverUnit,
  setHoverUnit,
  reducedMotion,
  transitionMs = 450,
  cameraName,
  cameraKey,
}: {
  snap: SnapshotV2;
  frames: MapFrame[]; // one frame, or two in the compare view (left: usual practice, right: EvenField)
  units: GeoJSON.FeatureCollection | null;
  killas: GeoJSON.FeatureCollection | null;
  lang: Lang;
  hoverUnit: string | null;
  setHoverUnit: (u: string | null) => void;
  reducedMotion: boolean;
  transitionMs?: number; // how long a change of day eases (shorter while the timeline plays)
  cameraName?: CameraName | null;
  cameraKey?: number; // increments on each camera-preset click
}) {
  const reduced = reducedMotion || prefersReduced();
  const panes = frames.length;
  const box = useRef<HTMLDivElement | null>(null);
  // the overview for the map's current size (each pane's size in the compare view, under its 32 px header)
  const measure = (): MapViewState => {
    const r = box.current?.getBoundingClientRect();
    return r && r.width > 0 ? fitView(snap, r.width / panes, r.height - (panes > 1 ? 32 : 0)) : initialView(snap);
  };
  const [view, setView] = useState<MapViewState | null>(null);
  const [introT, setIntroT] = useState<number | null>(reduced ? null : 0);
  const [fontReady, setFontReady] = useState(false);
  // The camera is animated here, frame by frame, rather than with deck's controlled-view transitions: those restart
  // whenever React re-renders mid-flight (the intro, playback and hover all re-render), which stalls the camera.
  const viewRef = useRef(view);
  viewRef.current = view;
  const introTarget = useRef<MapViewState | null>(null);
  const camRaf = useRef(0);
  const userMoved = useRef(false);
  const stopCamera = () => {
    cancelAnimationFrame(camRaf.current);
    camRaf.current = 0;
  };
  /** An eased camera move from wherever the camera is now; it ends the intro's camera move. */
  const flyTo = (to: MapViewState) => {
    stopCamera();
    userMoved.current = true;
    const from = viewRef.current ?? to;
    if (reduced) {
      setView(to);
      return;
    }
    const t0 = performance.now();
    const step = (now: number) => {
      const k = Math.min(1, (now - t0) / CAMERA_MS);
      setView(lerpView(from, to, easeInOutCubic(k)));
      camRaf.current = k < 1 ? requestAnimationFrame(step) : 0;
    };
    camRaf.current = requestAnimationFrame(step);
  };
  // deck also reports view changes it makes itself (on start-up and resize); only a real gesture ends an animation
  const onUserView = (v: MapViewState, s?: InteractionState) => {
    if (s && (s.isDragging || s.isPanning || s.isRotating || s.isZooming)) {
      userMoved.current = true;
      stopCamera();
    }
    setView(v);
  };
  // a low winter sun from the south-west and a cool sky fill, so the blocks read as solid columns
  const lighting = useMemo(
    () =>
      new LightingEffect({
        ambient: new AmbientLight({ color: [255, 246, 236], intensity: 0.9 }),
        sun: new DirectionalLight({ color: [255, 228, 196], intensity: 1.9, direction: [1.4, 1.1, -1.2] }),
        sky: new DirectionalLight({ color: [170, 196, 255], intensity: 0.5, direction: [-1.2, -0.8, -1] }),
      }),
    [],
  );

  useEffect(() => {
    let alive = true;
    const done = () => alive && setFontReady(true);
    if (typeof document !== "undefined" && document.fonts) document.fonts.load('650 15px "Sofia Sans Condensed"').then(done, done);
    else done();
    return () => {
      alive = false;
    };
  }, []);

  // frame the farm for the map's size before the first paint
  useLayoutEffect(() => {
    const target = measure();
    introTarget.current = target;
    setView(reduced ? target : introStart(target));
  }, []); // measured once on mount; the presets and the compare view measure again when used

  // the intro: the camera flies in (eased in and out) while the columns rise; one animation frame drives both
  useEffect(() => {
    if (reduced) {
      setIntroT(null);
      return;
    }
    const target = introTarget.current ?? measure();
    const start = introStart(target);
    let raf = 0;
    let t0 = 0;
    const tick = (now: number) => {
      if (!t0) t0 = now;
      const el = now - t0;
      const camOn = el < INTRO_CAMERA_MS && !userMoved.current;
      if (!userMoved.current) setView(lerpView(start, target, easeInOutCubic(Math.min(1, el / INTRO_CAMERA_MS))));
      const riseDone = el >= SWEEP_MS + RISE_MS;
      setIntroT(riseDone ? null : el);
      if (camOn || !riseDone) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []); // the intro plays once, on first load

  // camera presets, fitted to the map's size at the moment of the click
  useEffect(() => {
    if (!cameraName || !cameraKey) return;
    flyTo(CAMERAS[cameraName](measure(), snap.farm.center));
    return stopCamera;
  }, [cameraKey]); // the key marks a new click

  // entering or leaving the compare view re-frames the farm for the new pane width
  const lastPanes = useRef(panes);
  useEffect(() => {
    if (lastPanes.current === panes) return;
    lastPanes.current = panes;
    flyTo(measure());
    return stopCamera;
  }, [panes]);

  const scenes =
    view &&
    (panes === 1 ? (
      <Scene {...{ snap, units, killas, lang, view, onView: onUserView, hoverUnit, setHoverUnit, reducedMotion: reduced, transitionMs, introT, fontReady, lighting }} frame={frames[0]} />
    ) : (
      <div className="absolute inset-0 grid grid-cols-2 gap-px bg-line">
        {frames.map((f) => (
          <div key={f.key} className="relative overflow-hidden">
            <Scene
              {...{ snap, units, killas, lang, view, onView: onUserView, hoverUnit, setHoverUnit, reducedMotion: reduced, transitionMs, introT, fontReady, lighting }}
              frame={f}
              label={f.label}
            />
          </div>
        ))}
      </div>
    ));
  return (
    <div ref={box} className="absolute inset-0">
      {scenes}
    </div>
  );
}
