// Literal colour values for the places that cannot read CSS variables: deck.gl's WebGL layers and the PNG export of
// a chart. They mirror the tokens in app/globals.css (DESIGN.md explains every role); `npm run lint` checks that the
// two files agree. Interface code uses the Tailwind classes or the CSS variables, never these hex values directly.
export const TOKENS = {
  bg: "#110f0e",
  surface1: "#191715",
  surface2: "#22201d",
  surface3: "#2e2b28",
  line: "#302d2b",
  lineStrong: "#47433f",
  ink: "#ece9e4",
  ink2: "#b6b0a9",
  ink3: "#89847d",
  accent: "#4c8edf",
} as const;

// Data colours, used only in charts and on the map. One meaning each, everywhere:
//   pumped  tube-well water, EvenField's plan and the irrigation glow (the interface accent)
//   free    water the farm does not pump: rain and the canal turn
//   soil    the soil side of the balance: depletion, ET0, the farmer's observed practice
// Validated with the dataviz checker on surface-1, all pairs: worst colour-blind delta E 10.4, normal vision 18.5,
// contrast >= 3 : 1. Greys are context (usual practice and the other policies), not identity colours.
export const VIZ = {
  pumped: "#4c8edf",
  free: "#3bb693",
  soil: "#cf8f43",
  baseline: "#b5b0aa",
  muted: "#6c6863",
  threshold: "#d66a1c", // the stress line (RAW): the stress ramp's colour at depletion = RAW
} as const;

// CSS-variable references for SVG charts (presentation attributes resolve var()); the PNG export substitutes the
// computed values before rasterising.
export const CSS = {
  ink: "var(--color-ink)",
  ink2: "var(--color-ink-2)",
  ink3: "var(--color-ink-3)",
  line: "var(--color-line)",
  lineStrong: "var(--color-line-strong)",
  surface1: "var(--color-surface-1)",
  surface2: "var(--color-surface-2)",
  surface3: "var(--color-surface-3)",
  bg: "var(--color-bg)",
  pumped: "var(--color-viz-pumped)",
  free: "var(--color-viz-free)",
  soil: "var(--color-viz-soil)",
  baseline: "var(--color-viz-baseline)",
  muted: "var(--color-viz-muted)",
  threshold: "var(--color-viz-threshold)",
} as const;

// Stress ramp: depletion / RAW. One warm hue family with strictly increasing lightness and chroma, so more stress
// reads hotter and more saturated, and the ramp stays legible to colour-blind readers (adjacent steps ΔE >= 9.8
// under protan/deutan/tritan simulation). Below 0.5 comfortable, 1.0 = the stress line, above 1.25 severe.
const RAMP: [number, [number, number, number]][] = [
  [0.0, [44, 37, 32]],
  [0.5, [90, 58, 40]],
  [0.8, [154, 79, 34]],
  [1.0, [214, 106, 28]],
  [1.25, [245, 144, 42]],
  [1.6, [255, 194, 63]],
];

export function stressColor(ratio: number, alpha = 245): [number, number, number, number] {
  const r = Number.isFinite(ratio) ? Math.max(0, Math.min(ratio, 1.6)) : 0;
  for (let i = 1; i < RAMP.length; i++) {
    const [x1, c1] = RAMP[i];
    const [x0, c0] = RAMP[i - 1];
    if (r <= x1) {
      const f = (r - x0) / (x1 - x0);
      return [0, 1, 2].map((k) => Math.round(c0[k] + f * (c1[k] - c0[k]))).concat(alpha) as [number, number, number, number];
    }
  }
  return [...RAMP[RAMP.length - 1][1], alpha] as [number, number, number, number];
}

export function rgb([r, g, b]: number[]): string {
  return `rgb(${r}, ${g}, ${b})`;
}

export function hexToRgb(hex: string, alpha = 255): [number, number, number, number] {
  const h = hex.replace("#", "");
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16), alpha];
}

// Irrigation glow: the pumped-water accent blended over the stress colour while a unit is being watered.
const GLOW = hexToRgb(VIZ.pumped);
export function glow(base: [number, number, number, number], amount: number): [number, number, number, number] {
  const a = Math.max(0, Math.min(amount, 1)) * 0.88;
  return [0, 1, 2].map((k) => Math.round(base[k] * (1 - a) + GLOW[k] * a)).concat(base[3]) as [number, number, number, number];
}

export const STRESS_CLASSES = [
  { max: 0.5, stop: 0.25, en: "comfortable", ur: "مناسب نمی" },
  { max: 0.8, stop: 0.65, en: "drying", ur: "خشک ہو رہا ہے" },
  { max: 1.0, stop: 0.9, en: "irrigate soon", ur: "جلد پانی دیں" },
  { max: 1.25, stop: 1.12, en: "stressed", ur: "پانی کی کمی" },
  { max: Infinity, stop: 1.45, en: "severe stress", ur: "شدید کمی" },
] as const;

// Policies in the analytics: EvenField in the accent, the farmer's observed practice in the soil colour, usual
// practice as the light baseline grey, everything else muted. Every bar is labelled, so colour only ranks attention.
export const POLICY_COLORS: Record<string, string> = {
  B0: CSS.muted,
  B1: CSS.muted,
  B2: CSS.baseline,
  F: CSS.soil,
  B3: CSS.muted,
  B4: CSS.muted,
  B5: CSS.pumped,
  oracle: CSS.muted,
};
