"use client";

// The block-style farm: one extruded column per 40 m patch over the farm's own Sentinel-2 scene. Height and colour
// show depletion relative to the stress line (Dr / RAW). v2 adds the killa grid and the irrigation-unit outlines on
// the ground, a water-blue glow on the blocks of a unit while it is irrigated, a richer tooltip, camera presets, and a
// compare mode: two synchronised 3D views of the same day (usual practice | EvenField).
import { useMemo, useState } from "react";
import DeckGL from "@deck.gl/react";
import { BitmapLayer, GeoJsonLayer, PolygonLayer, TextLayer } from "@deck.gl/layers";
import type { MapViewState, PickingInfo } from "@deck.gl/core";
import { Map } from "react-map-gl/maplibre";
import type { StyleSpecification } from "maplibre-gl";
import { glow, hexToRgb, stressColor, STRESS_CLASSES, UNIT_COLORS } from "@/lib/colors";
import { assetUrl } from "@/lib/data";
import { fmt } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { Lang, PatchV2, SnapshotV2 } from "@/lib/types";
import { initialView } from "@/lib/view";

const ELEVATION_M_PER_RAW = 55; // one stress line of depletion -> a 55 m column
const INSET = 0.94; // block footprint relative to the 40 m patch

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
  label,
}: {
  snap: SnapshotV2;
  frame: MapFrame;
  units: GeoJSON.FeatureCollection | null;
  killas: GeoJSON.FeatureCollection | null;
  lang: Lang;
  view: MapViewState;
  onView: (v: MapViewState) => void;
  hoverUnit: string | null;
  setHoverUnit: (u: string | null) => void;
  reducedMotion: boolean;
  label?: string;
}) {
  const style = useMemo<StyleSpecification>(
    () => ({
      version: 8,
      sources: {
        eox: { type: "raster", tiles: [snap.basemap.tiles], tileSize: 256, attribution: snap.basemap.attribution, maxzoom: 17 },
      },
      layers: [
        { id: "eox", type: "raster", source: "eox", paint: { "raster-brightness-max": 0.62, "raster-saturation": -0.35, "raster-contrast": 0.05 } },
      ],
    }),
    [snap.basemap],
  );
  const unitIndex = useMemo(() => Object.fromEntries(snap.units.map((u) => [u.id, u.color_index])), [snap.units]);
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
  const unitColor = (f: GeoJSON.Feature) => UNIT_COLORS[unitIndex[String(f.properties?.unit_id)] % 4] ?? "#888888";
  const trig = [frame.key, frame.version, Array.from(frame.irrigating).join(","), hoverUnit];
  const dur = reducedMotion ? 0 : 600;
  // Draw order matters: the blocks tile the farm, so the ground layers come after them. Deck's per-layer depth offset
  // lets a later layer win ties at the same height, so killa lines and unit outlines show on the ground wherever the
  // blocks are low (after an irrigation) and in the thin gaps between blocks, and are hidden behind tall blocks.
  const layers = [
    snap.imagery && new BitmapLayer({ id: "s2-truecolor", image: assetUrl(snap.imagery.url), bounds: snap.imagery.bounds, opacity: 0.92 }),
    new PolygonLayer<PatchV2>({
      id: "stress-columns",
      data: snap.patches,
      getPolygon: (p) => inset[p.id] ?? p.poly,
      extruded: true,
      wireframe: false,
      pickable: true,
      autoHighlight: true,
      highlightColor: [255, 255, 255, 60],
      getElevation: (p) => {
        const r = frame.ratio(p, patchIdx[p.id]);
        return Number.isFinite(r) ? Math.min(Math.max(r, 0), 1.6) * ELEVATION_M_PER_RAW : 0;
      },
      getFillColor: (p) => {
        const base = stressColor(frame.ratio(p, patchIdx[p.id]), hoverUnit && hoverUnit !== p.unit_id ? 120 : 235);
        return frame.irrigating.has(p.unit_id) ? glow(base, 0.85) : base;
      },
      material: { ambient: 0.42, diffuse: 0.58, shininess: 18, specularColor: [40, 40, 40] },
      updateTriggers: { getElevation: trig, getFillColor: trig },
      transitions: { getElevation: { duration: dur }, getFillColor: { duration: dur } },
      onHover: (info: PickingInfo<PatchV2>) => setHoverUnit(info.object ? info.object.unit_id : null),
    }),
    units &&
      new GeoJsonLayer({
        id: "unit-ground",
        data: units,
        filled: true,
        stroked: false,
        getFillColor: (f: GeoJSON.Feature) => hexToRgb(unitColor(f), hoverUnit === f.properties?.unit_id ? 80 : 34),
        updateTriggers: { getFillColor: [hoverUnit] },
      }),
    killas &&
      new GeoJsonLayer({ id: "killa-grid", data: killas, filled: false, stroked: true, getLineColor: [255, 255, 255, 90], lineWidthUnits: "pixels", getLineWidth: 0.8 }),
    units &&
      new GeoJsonLayer({
        id: "unit-outlines",
        data: units,
        filled: false,
        stroked: true,
        getLineColor: (f: GeoJSON.Feature) => hexToRgb(unitColor(f), 245),
        lineWidthUnits: "pixels",
        getLineWidth: (f: GeoJSON.Feature) => (hoverUnit === f.properties?.unit_id ? 4 : 2.4),
        updateTriggers: { getLineWidth: [hoverUnit] },
      }),
    new GeoJsonLayer({ id: "field-boundary", data: snap.farm.boundary, filled: false, stroked: true, getLineColor: [255, 255, 255, 255], lineWidthUnits: "pixels", getLineWidth: 2.2 }),
    new TextLayer({
      id: "unit-labels",
      data: unitLabels,
      getPosition: (d: { position: [number, number, number] }) => d.position,
      getText: (d: { id: string }) => d.id,
      getSize: 17,
      getColor: [239, 239, 239, 255],
      background: true,
      getBackgroundColor: (d: { id: string }) => hexToRgb(UNIT_COLORS[unitIndex[d.id] % 4], 230),
      backgroundPadding: [7, 3],
      fontFamily: "Noto Sans, sans-serif",
      fontWeight: 700,
      billboard: true,
      parameters: { depthCompare: "always" }, // labels float above the tallest block and are never hidden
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
    const dir = ur ? "rtl" : "ltr";
    const font = ur ? "Noto Nastaliq Urdu, Noto Sans" : "Noto Sans, sans-serif";
    return {
      html: `<div dir="${dir}" style="font-family:${font};font-size:12px;line-height:${ur ? 1.9 : 1.5}">
        <b>${t("tt_killa", lang)} ${object.killa} · ${t("tt_unit", lang)} ${object.unit_id}</b> · ${ur ? cls.ur : cls.en}<br/>
        ${dr != null && raw != null ? `${t("tt_depletion", lang)} <bdi>${fmt.int(dr)} mm</bdi> · ${t("tt_of_raw", lang)} <bdi>${fmt.int(raw)} mm</bdi><br/>` : ""}
        ${t("tt_ratio", lang)} <bdi>${Number.isFinite(ratio) ? fmt.pct(ratio) : "–"}</bdi><br/>
        ${p != null ? `${snap.probability_names.unit_average_stressed[ur ? "ur_short" : "en_short"]}: <bdi>${fmt.prob(p)}</bdi><br/>` : ""}
        ${t("tt_next", lang)}: <bdi>${nxt ?? t("tt_none", lang)}</bdi></div>`,
      style: { background: "#141414", color: "#efefef", border: "1px solid #303030", borderRadius: "8px", padding: "8px 10px" },
    };
  };

  return (
    <div className="absolute inset-0">
      <DeckGL
        viewState={view}
        onViewStateChange={({ viewState }) => onView(viewState as MapViewState)}
        controller={{ dragRotate: true, touchRotate: true }}
        layers={layers}
        getTooltip={tooltip}
        style={{ position: "absolute", inset: "0" }}
      >
        <Map mapStyle={style} attributionControl={{ compact: true, customAttribution: snap.attribution }} />
      </DeckGL>
      {label && (
        <div className={`pointer-events-none absolute bottom-48 left-1/2 -translate-x-1/2 rounded-full border border-white/15 bg-page/80 px-3 py-1 text-[12px] font-semibold backdrop-blur ${lang === "ur" ? "urdu" : ""}`}>
          {label}
        </div>
      )}
    </div>
  );
}

export default function FieldMap({
  snap,
  frames,
  units,
  killas,
  lang,
  hoverUnit,
  setHoverUnit,
  reducedMotion,
  camera,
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
  camera?: Partial<MapViewState> | null;
  cameraKey?: number; // increments on each camera-preset click
}) {
  const [view, setView] = useState<MapViewState>(initialView(snap));
  const [lastKey, setLastKey] = useState(0);
  if (camera && cameraKey !== undefined && cameraKey !== lastKey) {
    setLastKey(cameraKey);
    setView((v) => ({ ...v, ...camera, transitionDuration: reducedMotion ? 0 : 900 }) as MapViewState);
  }
  if (frames.length === 1) {
    return (
      <Scene snap={snap} frame={frames[0]} units={units} killas={killas} lang={lang} view={view} onView={setView}
        hoverUnit={hoverUnit} setHoverUnit={setHoverUnit} reducedMotion={reducedMotion} />
    );
  }
  return (
    <div className="absolute inset-0 grid grid-cols-2 gap-px bg-white/10">
      {frames.map((f) => (
        <div key={f.key} className="relative overflow-hidden">
          <Scene snap={snap} frame={f} units={units} killas={killas} lang={lang} view={view} onView={setView}
            hoverUnit={hoverUnit} setHoverUnit={setHoverUnit} reducedMotion={reducedMotion} label={f.label} />
        </div>
      ))}
    </div>
  );
}
