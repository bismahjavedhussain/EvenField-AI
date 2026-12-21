// Motion tokens for JavaScript (motion and deck.gl). They mirror the --dur-* and --ease-* variables in
// app/globals.css; `npm run lint` checks that the two agree. Durations in seconds.
export const DUR = {
  hover: 0.14,
  pop: 0.18,
  tab: 0.25,
  day: 0.35,
  frame: 0.45,
  data: 0.5,
  camera: 0.9,
} as const;

export const EASE_OUT = [0.22, 1, 0.36, 1] as const;
export const EASE_IN_OUT = [0.65, 0, 0.35, 1] as const;

/** A CSS cubic-bezier as a function of t in [0, 1] (for deck.gl transitions and the camera). */
export function cubicBezier(x1: number, y1: number, x2: number, y2: number): (t: number) => number {
  const cx = 3 * x1;
  const bx = 3 * (x2 - x1) - cx;
  const ax = 1 - cx - bx;
  const cy = 3 * y1;
  const by = 3 * (y2 - y1) - cy;
  const ay = 1 - cy - by;
  const sx = (t: number) => ((ax * t + bx) * t + cx) * t;
  const sy = (t: number) => ((ay * t + by) * t + cy) * t;
  const dx = (t: number) => (3 * ax * t + 2 * bx) * t + cx;
  return (x: number) => {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    let t = x;
    for (let i = 0; i < 6; i++) {
      const d = dx(t);
      if (Math.abs(d) < 1e-6) break;
      t -= (sx(t) - x) / d;
    }
    return sy(Math.max(0, Math.min(1, t)));
  };
}

export const easeOut = cubicBezier(...EASE_OUT);
export const easeInOut = cubicBezier(...EASE_IN_OUT);

/** Motion transitions built from the tokens. */
export const T = {
  pop: { duration: DUR.pop, ease: EASE_OUT },
  tab: { duration: DUR.tab, ease: EASE_OUT },
  frame: { duration: DUR.frame, ease: EASE_IN_OUT },
  data: { duration: DUR.data, ease: EASE_OUT },
} as const;
