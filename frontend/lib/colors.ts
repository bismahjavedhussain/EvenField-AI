// Literal colours for the places that cannot read CSS variables (deck.gl's WebGL layers, the chart PNG export).
// They mirror app/globals.css; `npm run lint` checks that the two agree. Interface code uses the Tailwind classes
// or the CSS variables in CSSV, never these hex values directly.
export const THEMES = {
  light: {
    page: "#f5f4f1",
    surface: "#ffffff",
    fill: "#ededea",
    hairline: "#e0e0dd",
    ink: "#1a1916",
    muted: "#666560",
    water: "#146ec3",
    neutral: "#a4a39e",
    gold: "#aa7e1a",
    canal: "#2f9380",
    irrigating: "#2193e0",
  },
  dark: {
    page: "#141411",
    surface: "#1f1e1b",
    fill: "#2a2926",
    hairline: "#373734",
    ink: "#f1f0ed",
    muted: "#a7a6a2",
    water: "#50a0ee",
    neutral: "#76746f",
    gold: "#d7ae52",
    canal: "#5cb4a1",
    irrigating: "#46a6ef",
  },
} as const;

export type ThemeName = keyof typeof THEMES;
export type Token = keyof (typeof THEMES)["light"];

/** CSS-variable references for SVG (presentation attributes resolve var()). */
export const CSSV = Object.fromEntries(Object.keys(THEMES.light).map((k) => [k, `var(--${k})`])) as Record<Token, string>;

// The blocks' stress ramp: soil water used relative to the stress line, from crop green through wheat gold to pale
// straw. OKLCH lightness rises in even steps (0.43, 0.53, 0.63, 0.72, 0.80, 0.88), so it reads without colour vision.
export const RAMP: [number, string][] = [
  [0.0, "#345b35"],
  [0.5, "#58773e"],
  [0.8, "#8b8f3e"],
  [1.0, "#c1a23a"],
  [1.25, "#ddb966"],
  [1.6, "#ebd69f"],
];
const RAMP_RGB = RAMP.map(([x, h]) => [x, hexToRgb(h)] as const);

/** The irrigating blue used on the blocks while water reaches them (theme-independent: the map is the same). */
export const IRRIGATING = "#2193e0";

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
