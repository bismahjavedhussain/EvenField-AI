// Camera presets for the 3D farm view. Kept apart from FieldMap (and free of deck.gl runtime imports) so that the
// page can use them without loading deck.gl on the server. FieldMap fits the farm to the map's size and applies a
// preset to that fitted overview.
import type { MapViewState } from "@deck.gl/core";
import type { SnapshotV2 } from "./types";

/** A fallback camera for before the map's size is known: the farm centre, pitched and turned. */
export function initialView(snap: SnapshotV2): MapViewState {
  return { longitude: snap.farm.center[0], latitude: snap.farm.center[1], zoom: 15.8, pitch: 50, bearing: -20 };
}

export type CameraName = "overview" | "top";

export const CAMERAS: Record<CameraName, (overview: MapViewState, center: [number, number]) => MapViewState> = {
  overview: (v) => v,
  // straight down on the farm centre, north up
  top: (v, c) => ({ ...v, longitude: c[0], latitude: c[1], pitch: 0, bearing: 0, zoom: v.zoom + 0.1 }),
};
