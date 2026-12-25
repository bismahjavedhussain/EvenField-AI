"use client";

// The farm: one extruded block per 40 m patch over the farm's own Sentinel-2 scene, height and colour showing soil
// water used relative to the stress line. One deck.gl instance draws one view, or two synchronised views for the
// compare split; MapLibre draws the satellite scene under each view, desaturated, and the stage masks it into the page.
//
// Motion, all from one animation frame loop: the blocks rise once on first load, staggered from the centre; a change of
// day eases heights and colours (--dur-day); a unit that starts being watered turns water-blue in a wave from the side
// its water enters (the killas' head-to-tail order), then its blocks settle. The camera is fitted to the canvas and
// follows its size; presets and unit focus ease over --dur-camera; a real gesture hands the camera to the user.
// With reduced motion every change is instant.
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import DeckGL, { type DeckGLRef } from "@deck.gl/react";
import { GeoJsonLayer, PolygonLayer } from "@deck.gl/layers";
import { AmbientLight, DirectionalLight, LightingEffect, MapView, WebMercatorViewport, type InteractionState, type MapViewState, type PickingInfo } from "@deck.gl/core";
import { Map as BaseMap } from "react-map-gl/maplibre";
import { setWorkerUrl, type StyleSpecification } from "maplibre-gl";
import { IRRIGATING, hexToRgb, mixRgb, rampColor } from "@/lib/colors";
import { assetUrl } from "@/lib/data";
import { DUR, easeInOut, easeOut } from "@/lib/motion";
import { useTheme } from "@/lib/theme";
import type { PatchV2, SnapshotV2 } from "@/lib/types";
import type { Frame } from "./frames";

// MapLibre resolves its worker next to its own bundled chunk, where the static export has no such file; the build
// copies the worker to public/maplibre (scripts/copy-assets.mjs).
if (typeof window !== "undefined") setWorkerUrl(`${window.location.origin}/maplibre/maplibre-gl-worker.mjs`);

const ELEV = 52; // metres of column per stress line of soil water used
const INSET = 0.9; // block footprint within its 40 m patch: a small gap shows the ground lines
const ARRIVE_SPREAD = 430; // ms: the arrival's stagger from the centre outwards
const ARRIVE_RISE = 420; // ms: each block's own rise (stagger + rise < 1 s)
const WAVE_SPREAD = 620; // ms: water crossing a unit from head to tail
const BLUE = hexToRgb(IRRIGATING);
const LINE = [255, 255, 255] as const;

export type CameraMode = "overview" | "top" | { unit: string };

const EMPTY_STYLE: StyleSpecification = { version: 8, sources: {}, layers: [] };
const SCENE_FADE: React.CSSProperties = { maskImage: "var(--scene-fade)", WebkitMaskImage: "var(--scene-fade)", maskComposite: "intersect", WebkitMaskComposite: "source-in" };

type BaseMapProps = React.ComponentProps<typeof BaseMap>;
/** The satellite map for one view, faded towards the view's edges. deck.gl recognises a map child by its mapStyle prop,
 * hands it the view's state and replaces its style with one that places it under the canvas, so the fade is applied
 * on this wrapper, which takes that style, and the map inside fills it. */
function FadedMap({ style, ...props }: BaseMapProps) {
  return (
    <div style={{ ...style, inset: 0, ...SCENE_FADE }}>
      <BaseMap {...props} style={{ position: "absolute", inset: 0 }} />
    </div>
  );
}

/** Whether the page is in dark mode: the theme switch's choice, else the system setting (lib/theme.ts). */
function useDark(): boolean {
  return useTheme() === "dark";
}

const ViewSlot = MapView as unknown as React.ComponentType<{ id: string; children?: React.ReactNode }>;

function bbox(polys: [number, number][][]): [number, number, number, number] {
  let x0 = Infinity;
  let y0 = Infinity;
  let x1 = -Infinity;
  let y1 = -Infinity;
  for (const p of polys)
    for (const [x, y] of p) {
      x0 = Math.min(x0, x);
      y0 = Math.min(y0, y);
      x1 = Math.max(x1, x);
      y1 = Math.max(y1, y);
    }
  return [x0, y0, x1, y1];
}

type Pt = [number, number];
const PITCH = 50;
const QUARTER = 22; // degrees off square-on: the three-quarter turn

/** The camera's bearing for a farm: looking across its long axis (so a long farm fills a wide stage), turned a
 * quarter towards three-quarter view, choosing the side closer to north-up. */
function farmBearing(centres: Pt[]): number {
  const lat0 = centres.reduce((a, c) => a + c[1], 0) / centres.length;
  const lon0 = centres.reduce((a, c) => a + c[0], 0) / centres.length;
  const k = Math.cos((lat0 * Math.PI) / 180);
  let sxx = 0;
  let syy = 0;
  let sxy = 0;
  for (const [lon, lat] of centres) {
    const x = (lon - lon0) * k;
    const y = lat - lat0;
    sxx += x * x;
    syy += y * y;
    sxy += x * y;
  }
  const phi = 0.5 * Math.atan2(2 * sxy, sxx - syy); // the long axis, from east, anticlockwise
  const axis = (Math.atan2(Math.cos(phi), Math.sin(phi)) * 180) / Math.PI; // as a compass bearing
  const norm = (b: number) => ((((b + 180) % 360) + 360) % 360) - 180;
  const a = norm(axis + 90);
  const b = norm(axis - 90);
  return norm((Math.abs(a) <= Math.abs(b) ? a : b) - QUARTER);
}
const LIFT = 40; // metres: the column height the fit leaves room for
const MARGIN = { x: 0.05, top: 0.13, bottom: 0.1 }; // of the canvas: room for the pills above and the legend below
// a small farm (3 to 10 acres) is framed as if it spanned at least this many metres, about a 25-acre square, so its
// columns keep their scale and the field around it shows, instead of a few giant blocks filling the stage
const MIN_SPAN_M = 320;

/** A stable three-quarter (or top-down) camera that makes the ground points, and columns LIFT metres tall on them, fill
 * the canvas inside MARGIN. It projects with the real perspective and refines zoom and centre, so the fit holds for any
 * canvas shape, from the wide Overview stage to one pane of the compare split. */
function fitView(farmPts: Pt[], w: number, h: number, mode: "tilt" | "top", bearing: number): MapViewState {
  const width = Math.max(w, 120);
  const height = Math.max(h, 120);
  const fx = farmPts.map((p) => p[0]);
  const fy = farmPts.map((p) => p[1]);
  const lon0 = (Math.min(...fx) + Math.max(...fx)) / 2;
  const lat0 = (Math.min(...fy) + Math.max(...fy)) / 2;
  const half = MIN_SPAN_M / 2;
  const dLat = half / 111_320;
  const dLon = half / (111_320 * Math.cos((lat0 * Math.PI) / 180));
  const pts: Pt[] = [...farmPts, [lon0 - dLon, lat0 - dLat], [lon0 + dLon, lat0 + dLat], [lon0 - dLon, lat0 + dLat], [lon0 + dLon, lat0 - dLat]];
  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]);
  let v: MapViewState = {
    longitude: (Math.min(...xs) + Math.max(...xs)) / 2,
    latitude: (Math.min(...ys) + Math.max(...ys)) / 2,
    zoom: 15,
    pitch: mode === "top" ? 0 : PITCH,
    bearing: mode === "top" ? 0 : bearing,
  };
  const zs = mode === "top" ? [0] : [0, LIFT];
  const availW = width * (1 - 2 * MARGIN.x);
  const availH = height * (1 - MARGIN.top - MARGIN.bottom);
  const cy = height * (MARGIN.top + (1 - MARGIN.top - MARGIN.bottom) / 2);
  for (let it = 0; it < 4; it++) {
    const vp = new WebMercatorViewport({ width, height, ...v });
    let x0 = Infinity;
    let y0 = Infinity;
    let x1 = -Infinity;
    let y1 = -Infinity;
    for (const [lng, lat] of pts)
      for (const z of zs) {
        const [x, y] = vp.project([lng, lat, z]);
        x0 = Math.min(x0, x);
        x1 = Math.max(x1, x);
        y0 = Math.min(y0, y);
        y1 = Math.max(y1, y);
      }
    const s = Math.min(availW / Math.max(x1 - x0, 1), availH / Math.max(y1 - y0, 1));
    const [a0, a1] = vp.unproject([(x0 + x1) / 2, (y0 + y1) / 2]);
    const [b0, b1] = vp.unproject([width / 2, cy]);
    v = { ...v, longitude: v.longitude + (a0 - b0), latitude: v.latitude + (a1 - b1), zoom: v.zoom + Math.log2(s) };
  }
  return v;
}

const corners = (b: [number, number, number, number]): Pt[] => [
  [b[0], b[1]],
  [b[2], b[1]],
  [b[2], b[3]],
  [b[0], b[3]],
];

// The scene's surroundings fade from FADE_FROM to FADE_TO metres outside the farm, and to nothing EDGE_GUARD metres
// inside the image's edge whatever the farm's position, so no edge is visible from any camera; outside the farm the
// colour drops to SURROUND_SAT of its saturation.
const FADE_FROM = 40;
const FADE_TO = 380;
const EDGE_GUARD = 120;
const SURROUND_SAT = 0.3;
const smooth = (a: number, b: number, x: number) => {
  const k = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return k * k * (3 - 2 * k);
};

/** The farm's Sentinel-2 scene with its surroundings desaturated and faded out inside the image, as a data URL. */
function useFeatheredScene(snap: SnapshotV2): string | null {
  const [url, setUrl] = useState<string | null>(null);
  const imagery = snap.imagery;
  const boundary = snap.farm.boundary;
  useEffect(() => {
    if (!imagery) return;
    let alive = true;
    const img = new Image();
    // live mode serves the scene from the API's origin: request it with CORS so the canvas can read its pixels
    img.crossOrigin = "anonymous";
    img.onload = () => {
      if (!alive) return;
      const up = Math.max(1, Math.min(4, Math.floor(1024 / Math.max(img.width, img.height))));
      const W = img.width * up;
      const H = img.height * up;
      const c = document.createElement("canvas");
      c.width = W;
      c.height = H;
      const g = c.getContext("2d", { willReadFrequently: true });
      if (!g) return;
      g.imageSmoothingQuality = "high";
      g.drawImage(img, 0, 0, W, H);
      const im = g.getImageData(0, 0, W, H);
      const px = im.data;
      const [w, s, e, n] = imagery.bounds;
      const mx = ((e - w) * 111320 * Math.cos((((s + n) / 2) * Math.PI) / 180)) / W; // metres per pixel
      const my = ((n - s) * 111320) / H;
      const geom = boundary.geometry;
      const outer = (geom.type === "Polygon" ? geom.coordinates[0] : geom.type === "MultiPolygon" ? geom.coordinates[0][0] : []) as number[][];
      const ring = outer.map(([lon, lat]) => [((lon - w) / (e - w)) * W * mx, ((n - lat) / (n - s)) * H * my]);
      const inside = (x: number, y: number) => {
        let k = false;
        for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
          const [xi, yi] = ring[i];
          const [xj, yj] = ring[j];
          if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) k = !k;
        }
        return k;
      };
      const dist = (x: number, y: number) => {
        let d = Infinity;
        for (let i = 0; i < ring.length - 1; i++) {
          const [ax, ay] = ring[i];
          const [bx, by] = ring[i + 1];
          const dx = bx - ax;
          const dy = by - ay;
          const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)));
          d = Math.min(d, Math.hypot(x - ax - t * dx, y - ay - t * dy));
        }
        return d;
      };
      const fullW = W * mx;
      const fullH = H * my;
      for (let yy = 0; yy < H; yy++)
        for (let xx = 0; xx < W; xx++) {
          const x = (xx + 0.5) * mx;
          const y = (yy + 0.5) * my;
          const d = ring.length > 2 && inside(x, y) ? 0 : dist(x, y);
          const edge = Math.min(x, fullW - x, y, fullH - y);
          const alpha = (1 - smooth(FADE_FROM, FADE_TO, d)) * smooth(0, EDGE_GUARD, edge);
          const sat = 1 - (1 - SURROUND_SAT) * smooth(0, FADE_FROM, d);
          const i = (yy * W + xx) * 4;
          const L = 0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2];
          px[i] = L + (px[i] - L) * sat;
          px[i + 1] = L + (px[i + 1] - L) * sat;
          px[i + 2] = L + (px[i + 2] - L) * sat;
          px[i + 3] = Math.round(alpha * 255);
        }
      g.putImageData(im, 0, 0);
      // a data URL: MapLibre's image source does not load blob URLs
      setUrl(c.toDataURL("image/png"));
    };
    img.src = new URL(assetUrl(imagery.url), window.location.href).href;
    return () => {
      alive = false;
    };
  }, [imagery, boundary]);
  return url;
}

function lerpView(a: MapViewState, b: MapViewState, k: number): MapViewState {
  const m = (x = 0, y = 0) => x + (y - x) * k;
  return { ...b, longitude: m(a.longitude, b.longitude), latitude: m(a.latitude, b.latitude), zoom: m(a.zoom, b.zoom), pitch: m(a.pitch, b.pitch), bearing: m(a.bearing, b.bearing) };
}

interface Shown {
  elev: Float32Array;
  rgb: Float32Array; // ramp colour before the water glow
  glow: Float32Array; // 0..1 water-blue
}
interface Anim {
  from: Shown;
  to: Shown;
  start: number;
  delay: Float32Array;
  wave: Uint8Array; // 1 where this block is part of an irrigation wave
  length: number;
}

export interface HoverInfo {
  x: number;
  y: number;
  patch: PatchV2;
  index: number;
  frame: number;
}

export default function FarmScene({
  snap,
  frames,
  units,
  killas,
  split,
  width,
  height,
  camera,
  cameraKey,
  focusUnit,
  onFocusUnit,
  hoverUnit,
  onHoverUnit,
  onHover,
  reduced,
  onArrived,
  pillText,
}: {
  snap: SnapshotV2;
  frames: Frame[]; // one, or two for the compare split (left, right)
  units: GeoJSON.FeatureCollection | null;
  killas: GeoJSON.FeatureCollection | null;
  split: number | null; // the divider's position (0..1) in the compare split, null for one view
  width: number;
  height: number;
  camera: CameraMode;
  cameraKey: number; // increments when the camera should fly to its mode
  focusUnit: string | null;
  onFocusUnit: (u: string | null) => void;
  hoverUnit: string | null;
  onHoverUnit: (u: string | null) => void;
  onHover: (h: HoverInfo | null) => void;
  reduced: boolean;
  onArrived: () => void;
  pillText: (unit: string) => string;
}) {
  const deck = useRef<DeckGLRef | null>(null);
  const n = snap.patches.length;
  const viewIds = split == null ? ["main"] : ["left", "right"];

  // ---------------------------------------------------------------- geometry, computed once per snapshot
  const geo = useMemo(() => {
    const polys = snap.patches.map((p) => {
      const ring = p.poly.slice(0, -1);
      const cx = ring.reduce((a, q) => a + q[0], 0) / ring.length;
      const cy = ring.reduce((a, q) => a + q[1], 0) / ring.length;
      return { poly: p.poly.map(([x, y]) => [cx + (x - cx) * INSET, cy + (y - cy) * INSET] as [number, number]), c: [cx, cy] as [number, number] };
    });
    const box = bbox(snap.patches.map((p) => p.poly));
    const mid = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2];
    const dist = polys.map(({ c }) => Math.hypot((c[0] - mid[0]) * Math.cos((mid[1] * Math.PI) / 180), c[1] - mid[1]));
    const dmax = Math.max(...dist, 1e-9);
    const arrive = Float32Array.from(dist, (d) => (ARRIVE_SPREAD * d) / dmax);
    // the wave's order inside each unit: the killas' head-to-tail rank (water enters at the head)
    const rank = new globalThis.Map<string, number>();
    for (const f of killas?.features ?? []) {
      const pr = f.properties ?? {};
      for (const k of [pr.label, pr.killa_id]) if (k != null) rank.set(String(k), Number(pr.head_rank ?? 0));
    }
    const byUnit = new globalThis.Map<string, number[]>();
    snap.patches.forEach((p, i) => byUnit.set(p.unit_id, [...(byUnit.get(p.unit_id) ?? []), i]));
    const wave = new Float32Array(n);
    for (const idx of byUnit.values()) {
      const r = idx.map((i) => rank.get(snap.patches[i].killa) ?? 0);
      const lo = Math.min(...r);
      const hi = Math.max(...r);
      idx.forEach((i, k) => (wave[i] = hi > lo ? (WAVE_SPREAD * (r[k] - lo)) / (hi - lo) : 0));
    }
    const unitIndex = snap.patches.map((p) => p.unit_id);
    const unitBox = new globalThis.Map<string, [number, number, number, number]>();
    for (const [u, idx] of byUnit) unitBox.set(u, bbox(idx.map((i) => snap.patches[i].poly)));
    const anchors = (units?.features ?? []).map((f) => {
      const id = String(f.properties?.unit_id ?? "");
      const b = unitBox.get(id) ?? box;
      return { id, lnglat: [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2] as [number, number], patches: byUnit.get(id) ?? [] };
    });
    // the outline the camera fits: every patch corner, so a rotated farm is fitted by its real shape
    const outline: Pt[] = snap.patches.flatMap((p) => p.poly.slice(0, -1) as Pt[]);
    const bearing = farmBearing(polys.map((q) => q.c));
    return { polys, box, arrive, wave, unitIndex, unitBox, anchors, outline, bearing };
  }, [snap.patches, killas, units, n]);

  // ---------------------------------------------------------------- the animated state of each view's blocks
  const target = useCallback(
    (f: Frame): Shown => {
      const elev = new Float32Array(n);
      const rgb = new Float32Array(n * 3);
      const glow = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        const r = f.ratio[i];
        elev[i] = (Number.isFinite(r) ? Math.min(Math.max(r, 0), 1.6) : 0) * ELEV;
        const c = rampColor(r);
        rgb.set(c, i * 3);
        glow[i] = f.irrigating.has(geo.unitIndex[i]) ? 1 : 0;
      }
      return { elev, rgb, glow };
    },
    [n, geo.unitIndex],
  );
  const shown = useRef<Shown[]>([]);
  const anims = useRef<(Anim | null)[]>([]);
  const lastKey = useRef<string[]>([]);
  const arrived = useRef(false);
  // the farm counts as arrived once its blocks have risen and its satellite scene is on screen (or there is none)
  const sceneIn = useRef(!snap.imagery);
  const scenePanes = useRef(new Set<string>());
  const reported = useRef(false);
  const report = useCallback(() => {
    if (arrived.current && sceneIn.current && !reported.current) {
      reported.current = true;
      onArrived();
    }
  }, [onArrived]);
  const [version, setVersion] = useState(0);
  const raf = useRef(0);

  const step = useCallback(() => {
    const now = performance.now();
    let running = false;
    anims.current.forEach((a, v) => {
      if (!a) return;
      const s = shown.current[v];
      const t = now - a.start;
      for (let i = 0; i < n; i++) {
        const local = t - a.delay[i];
        const pg = a.wave[i] ? Math.min(1, Math.max(0, local / 260)) : Math.min(1, Math.max(0, local / (DUR.day * 1000)));
        const pe = a.wave[i] ? Math.min(1, Math.max(0, (local - 220) / 420)) : arrived.current ? pg : Math.min(1, Math.max(0, local / ARRIVE_RISE));
        const eg = easeOut(pg);
        const ee = easeOut(pe);
        s.elev[i] = a.from.elev[i] + (a.to.elev[i] - a.from.elev[i]) * ee;
        s.glow[i] = a.from.glow[i] + (a.to.glow[i] - a.from.glow[i]) * eg;
        for (let k = 0; k < 3; k++) s.rgb[i * 3 + k] = a.from.rgb[i * 3 + k] + (a.to.rgb[i * 3 + k] - a.from.rgb[i * 3 + k]) * ee;
      }
      if (t < a.length) running = true;
      else anims.current[v] = null;
    });
    setVersion((x) => x + 1);
    if (running) raf.current = requestAnimationFrame(step);
    else {
      raf.current = 0;
      if (!arrived.current) {
        arrived.current = true;
        report();
      }
    }
  }, [n, report]);

  useLayoutEffect(() => {
    let changed = false;
    frames.forEach((f, v) => {
      if (lastKey.current[v] === f.key) return;
      const to = target(f);
      const prev = shown.current[v];
      const first = !prev;
      const from: Shown = prev
        ? { elev: prev.elev.slice(), rgb: prev.rgb.slice(), glow: prev.glow.slice() }
        : { elev: new Float32Array(n), rgb: to.rgb.slice(), glow: new Float32Array(n) };
      if (!prev) shown.current[v] = { elev: from.elev.slice(), rgb: from.rgb.slice(), glow: from.glow.slice() };
      lastKey.current[v] = f.key;
      changed = true;
      if (reduced || (first && arrived.current && v > 0)) {
        shown.current[v] = to;
        anims.current[v] = null;
        return;
      }
      const delay = new Float32Array(n);
      const wave = new Uint8Array(n);
      let length = DUR.day * 1000;
      if (first && !arrived.current) {
        delay.set(geo.arrive);
        length = ARRIVE_SPREAD + ARRIVE_RISE;
      } else {
        for (let i = 0; i < n; i++)
          if (to.glow[i] > 0 && from.glow[i] < 0.5) {
            wave[i] = 1;
            delay[i] = geo.wave[i];
            length = Math.max(length, geo.wave[i] + 660);
          }
      }
      anims.current[v] = { from, to, start: performance.now(), delay, wave, length };
    });
    if (reduced && changed && !arrived.current) {
      arrived.current = true;
      report();
    }
    if (changed) {
      setVersion((x) => x + 1);
      if (!raf.current && anims.current.some(Boolean)) raf.current = requestAnimationFrame(step);
    }
  }, [frames, target, reduced, n, geo, step, report]);
  useEffect(() => () => cancelAnimationFrame(raf.current), []);

  // ---------------------------------------------------------------- the camera
  // both panes of the split share one camera, fitted to the narrower pane so the two farms stay the same size
  const paneW = split == null ? width : width * Math.min(split, 1 - split);
  const fitFor = useCallback(
    (mode: CameraMode): MapViewState =>
      typeof mode === "object"
        ? fitView(corners(geo.unitBox.get(mode.unit) ?? geo.box), paneW, height, "tilt", geo.bearing)
        : fitView(geo.outline, paneW, height, mode === "top" ? "top" : "tilt", geo.bearing),
    [geo, paneW, height],
  );
  const [view, setView] = useState<MapViewState>(() => fitFor(camera));
  const auto = useRef(true);
  const fly = useRef(0);
  const viewRef = useRef(view);
  viewRef.current = view;
  // a flight reads the latest fit every frame: the stage may still be moving to its new frame while the camera flies
  const fitRef = useRef(fitFor);
  fitRef.current = fitFor;
  const cameraRef = useRef(camera);
  cameraRef.current = camera;
  // follow the canvas's size while the camera is fitted (the stage animates its frame between tabs)
  useLayoutEffect(() => {
    if (auto.current && !fly.current && width > 0) setView(fitFor(camera));
  }, [width, height, split, fitFor, camera]);
  // fly to the camera mode when asked
  useEffect(() => {
    if (!cameraKey) return;
    auto.current = true;
    cancelAnimationFrame(fly.current);
    const from = viewRef.current;
    if (reduced) {
      setView(fitRef.current(cameraRef.current));
      return;
    }
    const t0 = performance.now();
    const go = (now: number) => {
      const k = Math.min(1, (now - t0) / (DUR.camera * 1000));
      setView(lerpView(from, fitRef.current(cameraRef.current), easeInOut(k)));
      fly.current = k < 1 ? requestAnimationFrame(go) : 0;
    };
    fly.current = requestAnimationFrame(go);
    return () => {
      cancelAnimationFrame(fly.current);
      fly.current = 0;
    };
  }, [cameraKey]); // the key alone starts a flight

  // ---------------------------------------------------------------- unit pills, projected after every render
  const pillRefs = useRef<(HTMLDivElement | null)[]>([]);
  const placePills = useCallback(() => {
    const d = deck.current?.deck;
    if (!d) return;
    const vps = d.getViewports();
    const placed: { el: HTMLDivElement; x: number; y: number; w: number }[] = [];
    vps.forEach((vp, v) => {
      const s = shown.current[v];
      geo.anchors.forEach((a, k) => {
        const el = pillRefs.current[v * geo.anchors.length + k];
        if (!el) return;
        const top = Math.max(0, ...a.patches.map((i) => s?.elev[i] ?? 0));
        const [px, py] = vp.project([a.lnglat[0], a.lnglat[1], top + 10]);
        placed.push({ el, x: vp.x + px, y: vp.y + py, w: el.offsetWidth || 36 });
      });
    });
    // never overlap: walk top to bottom and push a pill down past any earlier pill it touches
    placed.sort((a, b) => a.y - b.y);
    for (let i = 0; i < placed.length; i++)
      for (let j = 0; j < i; j++) {
        const a = placed[j];
        const b = placed[i];
        if (Math.abs(a.x - b.x) < (a.w + b.w) / 2 + 4 && Math.abs(a.y - b.y) < 26) b.y = a.y + 26;
      }
    for (const p of placed) p.el.style.transform = `translate(${Math.round(p.x)}px, ${Math.round(p.y)}px) translate(-50%, -100%)`;
  }, [geo]);

  // ---------------------------------------------------------------- layers
  // a warm sun from behind the viewer's left and a cool sky fill from the right, set from the default bearing so the
  // blocks' left and front faces are lit and their right faces fall into shade
  const lighting = useMemo(() => {
    const b = (geo.bearing * Math.PI) / 180;
    const fwd = [Math.sin(b), Math.cos(b)];
    const right = [Math.cos(b), -Math.sin(b)];
    const dir = (r: number, f: number, z: number): [number, number, number] => [r * right[0] + f * fwd[0], r * right[1] + f * fwd[1], z];
    return new LightingEffect({
      ambient: new AmbientLight({ color: [255, 250, 244], intensity: 1.0 }),
      sun: new DirectionalLight({ color: [255, 236, 214], intensity: 1.5, direction: dir(1.0, 0.45, -1.35) }),
      sky: new DirectionalLight({ color: [196, 214, 255], intensity: 0.4, direction: dir(-1.0, -0.3, -0.9) }),
    });
  }, [geo.bearing]);
  const [hoverIdx, setHoverIdx] = useState<{ v: number; i: number } | null>(null);
  const layers = viewIds.flatMap((vid, v) => {
    const s = shown.current[v];
    if (!s) return [];
    return [
      new PolygonLayer<PatchV2>({
        id: `${vid}-blocks`,
        data: snap.patches,
        getPolygon: (_, { index }) => geo.polys[index].poly,
        extruded: true,
        wireframe: false,
        pickable: true,
        getElevation: (_, { index }) => s.elev[index] + (hoverIdx && hoverIdx.v === v && hoverIdx.i === index ? 4 : 0),
        getFillColor: (_, { index }) => {
          const base = mixRgb([s.rgb[index * 3], s.rgb[index * 3 + 1], s.rgb[index * 3 + 2]], BLUE, s.glow[index] * 0.86);
          const lift = hoverIdx && hoverIdx.v === v && hoverIdx.i === index ? mixRgb(base, [255, 255, 255], 0.16) : base;
          const dim = focusUnit && geo.unitIndex[index] !== focusUnit;
          return [...lift, dim ? 70 : 255] as [number, number, number, number];
        },
        material: { ambient: 0.34, diffuse: 0.6, shininess: 24, specularColor: [44, 44, 40] },
        updateTriggers: { getElevation: [version, hoverIdx], getFillColor: [version, hoverIdx, focusUnit] },
        onHover: (info: PickingInfo<PatchV2>) => {
          if (info.object && info.index >= 0) {
            setHoverIdx({ v, i: info.index });
            onHoverUnit(info.object.unit_id);
            onHover({ x: info.x, y: info.y, patch: info.object, index: info.index, frame: v });
          } else {
            setHoverIdx(null);
            onHoverUnit(null);
            onHover(null);
          }
        },
        onClick: (info: PickingInfo<PatchV2>) => {
          if (info.object) onFocusUnit(focusUnit === info.object.unit_id ? null : info.object.unit_id);
        },
      }),
      killas &&
        new GeoJsonLayer({
          id: `${vid}-killas`,
          data: killas,
          filled: false,
          stroked: true,
          material: false,
          getLineColor: [...LINE, 70] as [number, number, number, number],
          lineWidthUnits: "pixels",
          getLineWidth: 1,
        }),
      units &&
        new GeoJsonLayer({
          id: `${vid}-units`,
          data: units,
          filled: false,
          stroked: true,
          material: false,
          getLineColor: (u: GeoJSON.Feature) => [...LINE, focusUnit && u.properties?.unit_id !== focusUnit ? 90 : hoverUnit === u.properties?.unit_id ? 255 : 200] as [number, number, number, number],
          lineWidthUnits: "pixels",
          getLineWidth: (u: GeoJSON.Feature) => (focusUnit === u.properties?.unit_id || hoverUnit === u.properties?.unit_id ? 3 : 1.75),
          updateTriggers: { getLineColor: [focusUnit, hoverUnit], getLineWidth: [focusUnit, hoverUnit] },
        }),
      new GeoJsonLayer({
        id: `${vid}-boundary`,
        data: snap.farm.boundary,
        filled: false,
        stroked: true,
        material: false,
        getLineColor: [...LINE, 230] as [number, number, number, number],
        lineWidthUnits: "pixels",
        getLineWidth: 2,
      }),
    ].filter(Boolean) as never[];
  });

  const views = useMemo(
    () =>
      split == null
        ? [new MapView({ id: "main", controller: { inertia: 260, dragRotate: true, touchRotate: true } })]
        : [
            new MapView({ id: "left", x: 0, width: `${split * 100}%`, controller: { inertia: 260, dragRotate: true } }),
            new MapView({ id: "right", x: `${split * 100}%`, width: `${(1 - split) * 100}%`, controller: { inertia: 260, dragRotate: true } }),
          ],
    [split],
  );
  const viewState = Object.fromEntries(viewIds.map((id) => [id, view]));
  const scene = useFeatheredScene(snap);
  const dark = useDark();
  // the map mounts with an empty style (so it joins the views from the first frame) and takes the scene once ready
  const style = useMemo<StyleSpecification>(() => {
    if (!snap.imagery || !scene) return EMPTY_STYLE;
    const [w, s, e, n2] = snap.imagery.bounds;
    return {
      version: 8,
      sources: {
        farm: {
          type: "image",
          url: scene,
          coordinates: [
            [w, n2],
            [e, n2],
            [e, s],
            [w, s],
          ],
        },
      },
      // on the light page the scene's blacks are lifted a little, on the dark page its highlights are held back
      layers: [
        {
          id: "farm",
          type: "raster",
          source: "farm",
          paint: dark ? { "raster-brightness-max": 0.86, "raster-fade-duration": 0 } : { "raster-brightness-min": 0.12, "raster-contrast": -0.04, "raster-fade-duration": 0 },
        },
      ],
    };
  }, [snap.imagery, scene, dark]);

  return (
    <div className="absolute inset-0">
      <div className="absolute inset-0">
        <DeckGL
          ref={deck}
          views={views}
          viewState={viewState}
          layers={layers}
          effects={[lighting]}
          layerFilter={({ layer, viewport }) => layer.id.startsWith(`${viewport.id}-`)}
          onViewStateChange={({ viewState: vs, interactionState }: { viewState: MapViewState; interactionState: InteractionState }) => {
            if (interactionState.isDragging || interactionState.isPanning || interactionState.isRotating || interactionState.isZooming) {
              auto.current = false;
              cancelAnimationFrame(fly.current);
              fly.current = 0;
            }
            setView(vs);
          }}
          onClick={(info) => {
            if (!info.object && focusUnit) onFocusUnit(null);
          }}
          onAfterRender={placePills}
          getCursor={({ isHovering, isDragging }) => (isDragging ? "grabbing" : isHovering ? "pointer" : "grab")}
          // a vertical swipe over the farm scrolls the tab under it (a phone's column, a short window); a sideways drag
          // pans and two fingers turn or zoom the farm
          touchAction="pan-y"
          style={{ position: "absolute", inset: "0" }}
        >
          {viewIds.map((id) => (
            <ViewSlot key={id} id={id}>
              <FadedMap
                mapStyle={style}
                attributionControl={false}
                onSourceData={(e) => {
                  if (e.sourceId === "farm" && e.isSourceLoaded) {
                    scenePanes.current.add(id);
                    if (viewIds.every((v) => scenePanes.current.has(v))) {
                      sceneIn.current = true;
                      report();
                    }
                  }
                }}
              />
            </ViewSlot>
          ))}
        </DeckGL>
      </div>
      <div className="pointer-events-none absolute inset-0" aria-hidden>
        {viewIds.flatMap((vid, v) =>
          geo.anchors.map((a, k) => (
            <div
              key={`${vid}-${a.id}`}
              ref={(el) => {
                pillRefs.current[v * geo.anchors.length + k] = el;
              }}
              style={{ transform: "translate(-9999px, -9999px)" }}
              className={`absolute top-0 left-0 rounded-pill px-2 py-0.5 text-caption font-semibold shadow-float transition-colors ${focusUnit === a.id || hoverUnit === a.id ? "bg-ink text-page" : "bg-surface/95 text-ink"} ${focusUnit && focusUnit !== a.id ? "opacity-50" : ""}`}
            >
              {pillText(a.id)}
            </div>
          )),
        )}
      </div>
    </div>
  );
}
