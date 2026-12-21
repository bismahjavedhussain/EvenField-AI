import type { Metadata, Viewport } from "next";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";
import { TOKENS } from "@/lib/colors";

export const metadata: Metadata = {
  title: "EvenField AI · Command centre",
  description:
    "Hour-by-hour irrigation plans for one tube well and the canal turn, from Sentinel-2, Sentinel-1, weather forecasts and FAO-56 physics, with a season replay against usual practice.",
};

export const viewport: Viewport = {
  themeColor: TOKENS.bg,
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        {/* both Sofia faces are used above the fold: fetch them with the page rather than after the CSS */}
        <link rel="preload" href="/fonts/SofiaSans-wght.ttf" as="font" type="font/ttf" crossOrigin="anonymous" />
        <link rel="preload" href="/fonts/SofiaSansCondensed-wght.ttf" as="font" type="font/ttf" crossOrigin="anonymous" />
      </head>
      <body className="min-h-screen bg-bg text-ink">{children}</body>
    </html>
  );
}
