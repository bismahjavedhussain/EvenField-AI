// EvenField dark tokens (shared with the Python figures and the WhatsApp cards).
export const TOKENS = {
  page: "#0b0b0b",
  surface: "#191919",
  card: "#141414",
  ink: "#efefef",
  ink2: "#a3a3a3",
  grid: "#303030",
  axis: "#474747",
  accent: "#338ced",
} as const;

// v2 semantic accents, one per quantity and used everywhere: water, savings, cost.
// Checked with the dataviz validator on the card surface: CVD separation >= 16, normal vision >= 22,
// contrast >= 3:1; each always appears with a text label.
export const WATER = "#4aa3ff";
export const SAVINGS = "#5cc98b";
export const COST = "#c58cf2";
export const CANAL = "#7ad7c7";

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

export function stressColor(ratio: number, alpha = 235): [number, number, number, number] {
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

// Irrigation glow: water-blue blended over the stress colour while a unit is being watered.
export function glow(base: [number, number, number, number], amount: number): [number, number, number, number] {
  const w = [74, 163, 255];
  const a = Math.max(0, Math.min(amount, 1)) * 0.85;
  return [0, 1, 2].map((k) => Math.round(base[k] * (1 - a) + w[k] * a)).concat(base[3]) as [number, number, number, number];
}

export function rgb([r, g, b]: number[]): string {
  return `rgb(${r}, ${g}, ${b})`;
}

export function hexToRgb(hex: string, alpha = 255): [number, number, number, number] {
  const h = hex.replace("#", "");
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16), alpha];
}

export const STRESS_CLASSES = [
  { max: 0.5, stop: 0.25, en: "comfortable", ur: "مناسب نمی" },
  { max: 0.8, stop: 0.65, en: "drying", ur: "خشک ہو رہا ہے" },
  { max: 1.0, stop: 0.9, en: "irrigate soon", ur: "جلد پانی دیں" },
  { max: 1.25, stop: 1.12, en: "stressed", ur: "پانی کی کمی" },
  { max: Infinity, stop: 1.45, en: "severe stress", ur: "شدید کمی" },
] as const;

// Unit identity colours: the validated categorical order of the Phase 1-4 figures (fixed order, never cycled).
export const UNIT_COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05"];
export const ZONE_COLORS = UNIT_COLORS;
export const POLICY_COLORS: Record<string, string> = {
  B0: "#6b6b6b",
  B1: "#8f8f8f",
  B2: "#b3b3b3",
  F: "#d9a45b",
  B3: "#9887ef",
  B4: "#7fb6e0",
  B5: SAVINGS,
  oracle: "#efefef",
};
