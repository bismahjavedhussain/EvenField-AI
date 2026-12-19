// EvenField dark tokens (shared with the Python figures and the WhatsApp cards).
export const TOKENS = {
  page: "#0b0b0b",
  surface: "#191919",
  card: "#141414",
  ink: "#efefef",
  ink2: "#9c9c9c",
  grid: "#303030",
  axis: "#474747",
  accent: "#338ced",
} as const;

// Ordinal stress ramp (dark brown -> light orange), one hue family, light at the stressed end.
// Positions are depletion / RAW: below 0.5 comfortable, 1.0 = stress threshold, above 1.25 severe.
const RAMP: [number, [number, number, number]][] = [
  [0.0, [42, 31, 24]],
  [0.5, [117, 68, 46]],
  [0.8, [168, 85, 42]],
  [1.0, [205, 99, 45]],
  [1.25, [255, 161, 86]],
  [1.6, [255, 205, 160]],
];

export function stressColor(ratio: number, alpha = 235): [number, number, number, number] {
  const r = Number.isFinite(ratio) ? Math.max(0, Math.min(ratio, 1.6)) : 0;
  for (let i = 1; i < RAMP.length; i++) {
    const [x1, c1] = RAMP[i];
    const [x0, c0] = RAMP[i - 1];
    if (r <= x1) {
      const t = (r - x0) / (x1 - x0);
      return [0, 1, 2].map((k) => Math.round(c0[k] + t * (c1[k] - c0[k]))).concat(alpha) as [number, number, number, number];
    }
  }
  return [...RAMP[RAMP.length - 1][1], alpha] as [number, number, number, number];
}

export function rgb([r, g, b]: number[]): string {
  return `rgb(${r}, ${g}, ${b})`;
}

export const STRESS_CLASSES = [
  { max: 0.5, en: "comfortable", ur: "مناسب نمی" },
  { max: 0.8, en: "drying", ur: "خشک ہو رہا ہے" },
  { max: 1.0, en: "irrigate soon", ur: "جلد پانی دیں" },
  { max: 1.25, en: "stressed", ur: "پانی کی کمی" },
  { max: Infinity, en: "severe stress", ur: "شدید کمی" },
] as const;

// Zone identity colours: the validated categorical order of the Phase 1-4 figures.
export const ZONE_COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05", "#9887ef"];
