"use client";

import { useMemo } from "react";
import DeckGL from "@deck.gl/react";
import { BitmapLayer, GeoJsonLayer, PolygonLayer, TextLayer } from "@deck.gl/layers";
import type { PickingInfo } from "@deck.gl/core";
import { Map } from "react-map-gl/maplibre";
import type { StyleSpecification } from "maplibre-gl";
import { stressColor, STRESS_CLASSES } from "@/lib/colors";
import { assetUrl } from "@/lib/data";
import type { Lang, Patch, Scenario, Snapshot } from "@/lib/types";

const ELEVATION_M_PER_RAW = 55; // vertical exaggeration: one RAW of depletion -> 55 m column

export function patchRatio(p: Patch, lead: number, scenario: Scenario): number {
  if (lead === 0) return p.dr0 / Math.max(p.raw, 1e-3);
  const s = p.scen[scenario] ?? p.scen.no_irrigation;
  return s ? s.ratio[lead - 1] : NaN;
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

export default function FieldMap({
  snap,
  lead,
  scenario,
  lang,
}: {
  snap: Snapshot;
  lead: number;
  scenario: Scenario;
  lang: Lang;
}) {
  const style = useMemo<StyleSpecification>(
    () => ({
      version: 8,
      sources: {
        eox: { type: "raster", tiles: [snap.basemap.tiles], tileSize: 256, attribution: snap.basemap.attribution, maxzoom: 17 },
      },
      layers: [
        {
          id: "eox",
          type: "raster",
          source: "eox",
          paint: { "raster-brightness-max": 0.62, "raster-saturation": -0.35, "raster-contrast": 0.05 },
        },
      ],
    }),
    [snap.basemap],
  );

  const zoneLabels = useMemo(
    () =>
      snap.zones.features.map((f) => ({
        label: String(f.properties?.label ?? ""),
        position: [...centroid(f.geometry), 95] as [number, number, number],
      })),
    [snap.zones],
  );

  const layers = [
    snap.imagery &&
      new BitmapLayer({
        id: "s2-truecolor",
        image: assetUrl(snap.imagery.url),
        bounds: snap.imagery.bounds,
        opacity: 0.92,
      }),
    new GeoJsonLayer({
      id: "field-boundary-floor",
      data: snap.field.boundary,
      filled: true,
      stroked: false,
      getFillColor: [11, 11, 11, 70],
    }),
    new PolygonLayer<Patch>({
      id: "stress-columns",
      data: snap.patches,
      getPolygon: (p) => p.poly,
      extruded: true,
      wireframe: false,
      pickable: true,
      autoHighlight: true,
      highlightColor: [255, 255, 255, 70],
      getElevation: (p) => Math.min(Math.max(patchRatio(p, lead, scenario), 0), 1.6) * ELEVATION_M_PER_RAW,
      getFillColor: (p) => stressColor(patchRatio(p, lead, scenario)),
      material: { ambient: 0.42, diffuse: 0.58, shininess: 18, specularColor: [40, 40, 40] },
      updateTriggers: { getElevation: [lead, scenario], getFillColor: [lead, scenario] },
      transitions: { getElevation: { duration: 650 }, getFillColor: { duration: 650 } },
    }),
    new GeoJsonLayer({
      id: "zones",
      data: snap.zones,
      filled: false,
      stroked: true,
      getLineColor: [239, 239, 239, 200],
      lineWidthUnits: "pixels",
      getLineWidth: 1.6,
    }),
    new GeoJsonLayer({
      id: "field-boundary",
      data: snap.field.boundary,
      filled: false,
      stroked: true,
      getLineColor: [255, 255, 255, 255],
      lineWidthUnits: "pixels",
      getLineWidth: 2.4,
    }),
    new TextLayer({
      id: "zone-labels",
      data: zoneLabels,
      getPosition: (d: { position: [number, number, number] }) => d.position,
      getText: (d: { label: string }) => d.label,
      getSize: 22,
      getColor: [239, 239, 239, 255],
      background: true,
      getBackgroundColor: [11, 11, 11, 210],
      backgroundPadding: [7, 3],
      fontFamily: "Noto Sans, sans-serif",
      fontWeight: 700,
      billboard: true,
    }),
  ].filter(Boolean);

  const dates = snap.field.lead_dates;
  const tooltip = ({ object }: PickingInfo<Patch>) => {
    if (!object) return null;
    const ratio = patchRatio(object, lead, scenario);
    const s = object.scen[scenario] ?? object.scen.no_irrigation;
    const dr = lead === 0 ? object.dr0 : (s?.dr[lead - 1] ?? NaN);
    const p = lead === 0 ? null : (s?.p[lead - 1] ?? null);
    const cls = STRESS_CLASSES.find((c) => ratio < c.max) ?? STRESS_CLASSES[STRESS_CLASSES.length - 1];
    const zone = snap.zones.features.find((f) => String(f.properties?.zone_id) === object.zone);
    const when = lead === 0 ? snap.field.t0 : dates[lead - 1];
    return {
      html: `<div style="font-family:Noto Sans,sans-serif;font-size:12px;line-height:1.5">
        <b>Zone ${zone?.properties?.label ?? "?"} · ${lang === "ur" ? cls.ur : cls.en}</b><br/>
        ${when}: depletion ${dr.toFixed(0)} mm of RAW ${object.raw.toFixed(0)} mm<br/>
        ${p === null ? "current state (model estimate)" : `chance of water stress ${(100 * p).toFixed(0)} %`}</div>`,
      style: { background: "#141414", color: "#efefef", border: "1px solid #303030", borderRadius: "8px", padding: "8px 10px" },
    };
  };

  return (
    <DeckGL
      initialViewState={{ longitude: snap.field.center[0], latitude: snap.field.center[1], zoom: 15.7, pitch: 52, bearing: -20 }}
      controller={{ dragRotate: true, touchRotate: true }}
      layers={layers}
      getTooltip={tooltip}
      style={{ position: "absolute", inset: "0" }}
    >
      <Map mapStyle={style} attributionControl={{ compact: true, customAttribution: snap.attribution }} />
    </DeckGL>
  );
}
