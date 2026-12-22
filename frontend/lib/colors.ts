// Literal colours for the places that cannot read CSS variables (deck.gl's WebGL layers, the chart PNG export).
// They mirror app/globals.css; `npm run lint` checks that the two agree. Interface code uses the Tailwind classes
// or the CSS variables in CSSV, never these hex values directly.
export const THEMES = {
  light: {
    page: "#f6f7f2",
    surface: "#ffffff",
    fill: "#edf0ea",
    hairline: "#e2e8e2",
    ink: "#14231c",
    muted: "#526058",
    water: "#0284c7",
    neutral: "#94a3b8",
    gold: "#b45309",
    canal: "#2f9380",
    irrigating: "#0ea5e9",
    "water-soft": "#e0f2fe",
    "water-text": "#0369a1",
    "crop-healthy": "#16a34a",
    "badge-ok-bg": "#dcfce7",
    "badge-ok-text": "#166534",
    "stress-mild": "#f59e0b",
    "stress-severe": "#ea580c",
    "badge-warn-bg": "#ffedd5",
    "badge-warn-text": "#c2410c",
    "night-idle": "#cbd5e1",
    "slate-muted": "#94a3b8",
    "energy-solar": "#d97706",
    "energy-grid": "#0d9488",
    "energy-diesel": "#475569",
  },
  dark: {
    page: "#111611",
    surface: "#1a201b",
    fill: "#242b25",
    hairline: "#313a33",
    ink: "#edf2ee",
    muted: "#9aa8a0",
    water: "#38bdf8",
    neutral: "#64748b",
    gold: "#fbbf24",
    canal: "#5cb4a1",
    irrigating: "#38bdf8",
    "water-soft": "#0c3a52",
    "water-text": "#7dd3fc",
    "crop-healthy": "#22c55e",
    "badge-ok-bg": "#143a24",
    "badge-ok-text": "#86efac",
    "stress-mild": "#fbbf24",
    "stress-severe": "#fb923c",
    "badge-warn-bg": "#432612",
    "badge-warn-text": "#fdba74",
    "night-idle": "#334155",
    "slate-muted": "#64748b",
    "energy-solar": "#f59e0b",
    "energy-grid": "#2dd4bf",
    "energy-diesel": "#94a3b8",
  },
} as const;

export type ThemeName = keyof typeof THEMES;
export type Token = keyof (typeof THEMES)["light"];

/** CSS-variable references for SVG (presentation attributes resolve var()). */
export const CSSV = Object.fromEntries(Object.keys(THEMES.light).map((k) => [k, `var(--${k})`])) as Record<Token, string>;

// The blocks' stress ramp: soil water used relative to the stress line, from deep crop green through lime and
// marigold (at the stress line) to terracotta. Comfortable soil is dark and stressed soil bright, so the two read apart
// without colour vision too; height carries the same reading on the farm.
export const RAMP: [number, string][] = [
  [0.0, "#166534"],
  [0.5, "#16a34a"],
  [0.8, "#65a30d"],
  [1.0, "#f59e0b"],
  [1.25, "#f97316"],
  [1.6, "#ea580c"],
];
const RAMP_RGB = RAMP.map(([x, h]) => [x, hexToRgb(h)] as const);

/** The irrigating blue used on the blocks while water reaches them (theme-independent: the map is the same). */
export const IRRIGATING = "#0ea5e9";

export function hexToRgb(hex: string): [number, number, number] {
  const h = hex.replace("#", "");
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

export function rampColor(ratio: number): [number, number, number] {
  const r = Number.isFinite(ratio) ? Math.max(0, Math.min(ratio, 1.6)) : 0;
  for (let i = 1; i < RAMP_RGB.length; i++) {
    const [x1, c1] = RAMP_RGB[i];
    const [x0, c0] = RAMP_RGB[i - 1];
    if (r <= x1) {
      const f = (r - x0) / (x1 - x0);
      return [0, 1, 2].map((k) => Math.round(c0[k] + f * (c1[k] - c0[k]))) as [number, number, number];
    }
  }
  return RAMP_RGB[RAMP_RGB.length - 1][1] as [number, number, number];
}

export function mixRgb(a: readonly number[], b: readonly number[], t: number): [number, number, number] {
  const k = Math.max(0, Math.min(1, t));
  return [0, 1, 2].map((i) => Math.round(a[i] + (b[i] - a[i]) * k)) as [number, number, number];
}

export const rgbCss = ([r, g, b]: readonly number[]) => `rgb(${r} ${g} ${b})`;

/** The legend's bands, by soil water used ÷ stress line. */
export const STRESS_BANDS = [
  { key: "comfortable", stop: 0.25 },
  { key: "drying", stop: 0.65 },
  { key: "soon", stop: 0.9 },
  { key: "stressed", stop: 1.12 },
  { key: "severe", stop: 1.45 },
] as const;
