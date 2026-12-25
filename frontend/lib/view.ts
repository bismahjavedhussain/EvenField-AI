// Camera presets for the 3D farm view. Kept apart from FieldMap so that the page can use them without loading deck.gl
// on the server.
import type { MapViewState } from "@deck.gl/core";
import type { SnapshotV2 } from "./types";

export function initialView(snap: SnapshotV2): MapViewState {
  // aimed about 110 m south of the farm centre, so that the farm sits above the timeline overlay
  return { longitude: snap.farm.center[0], latitude: snap.farm.center[1] - 0.001, zoom: 16.2, pitch: 50, bearing: -20 };
}

export const CAMERAS = {
  overview: (s: SnapshotV2): Partial<MapViewState> => ({ ...initialView(s) }),
  top: (s: SnapshotV2): Partial<MapViewState> => ({ ...initialView(s), latitude: s.farm.center[1] - 0.0007, pitch: 0, bearing: 0, zoom: 16.45 }),
} as const;

export type CameraName = keyof typeof CAMERAS;
