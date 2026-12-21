// A small icon set drawn for EvenField: 16 px grid, 1.5 px strokes in currentColor, decorative (aria-hidden), so
// every control still carries a text label or an aria-label. Replaces the text glyphs (▶ ❚❚ ✓ ! +) used before.
import type { SVGProps } from "react";

const PATHS = {
  play: <path d="M5 3.5v9l7.5-4.5z" fill="currentColor" stroke="none" />,
  pause: (
    <g fill="currentColor" stroke="none">
      <rect x="4" y="3.5" width="2.75" height="9" rx="0.75" />
      <rect x="9.25" y="3.5" width="2.75" height="9" rx="0.75" />
    </g>
  ),
  info: (
    <g>
      <circle cx="8" cy="8" r="6.25" />
      <path d="M8 7.25v4" />
      <circle cx="8" cy="5" r="0.4" fill="currentColor" />
    </g>
  ),
  check: <path d="M3.5 8.5l3 3 6-6.5" />,
  alert: (
    <g>
      <path d="M8 2.5l6 10.5H2z" strokeLinejoin="round" />
      <path d="M8 6.5v3" />
      <circle cx="8" cy="11.25" r="0.4" fill="currentColor" />
    </g>
  ),
  chevron: <path d="M4.5 6.25L8 9.75l3.5-3.5" />,
  table: (
    <g>
      <rect x="2.5" y="3" width="11" height="10" rx="1.5" />
      <path d="M2.5 6.5h11M2.5 9.75h11M6.5 6.5V13" />
    </g>
  ),
  chart: <path d="M2.5 13.5h11M4.5 11V8M8 11V4.5M11.5 11V7" />,
  download: <path d="M8 2.75v7M5 7l3 3 3-3M3 13.25h10" />,
  compare: (
    <g>
      <rect x="2.5" y="3" width="11" height="10" rx="1.5" />
      <path d="M8 3v10" />
    </g>
  ),
  retry: <path d="M12.75 8A4.75 4.75 0 1 1 11.3 4.6M12.5 2.75v2.5H10" />,
  drop: <path d="M8 2.25S4.25 6.4 4.25 9.1a3.75 3.75 0 0 0 7.5 0C11.75 6.4 8 2.25 8 2.25z" fill="currentColor" stroke="none" />,
  layers: <path d="M8 2.75l5.5 3L8 8.75l-5.5-3zM2.5 9.25l5.5 3 5.5-3" strokeLinejoin="round" />,
} as const;

export type IconName = keyof typeof PATHS;

export default function Icon({ name, size = 16, ...rest }: { name: IconName; size?: number } & SVGProps<SVGSVGElement>) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      aria-hidden="true"
      focusable="false"
      {...rest}
    >
      {PATHS[name]}
    </svg>
  );
}
