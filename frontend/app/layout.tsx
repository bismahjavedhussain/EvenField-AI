import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";
import { THEMES } from "@/lib/colors";
import { THEME_BOOT } from "@/lib/theme-key";

// Apple devices render SF Pro natively (globals.css puts -apple-system before Inter); every other platform gets Inter,
// self-hosted with its optical-size axis. Noto Nastaliq Urdu covers the Arabic script only (its own Latin letters and
// digits are left out with unicode-range), so it can lead every font stack: Urdu always sets in Nastaliq, Latin text
// and digits in SF Pro or Inter, and the file loads only when Urdu text appears.
const inter = localFont({ src: "./fonts/Inter-latin-opsz-wght.woff", variable: "--font-inter", weight: "100 900", display: "swap" });
const nastaliq = localFont({
  src: "./fonts/NotoNastaliqUrdu-wght.ttf",
  variable: "--font-nastaliq",
  weight: "400 700",
  display: "swap",
  preload: false,
  // no generated metric fallback: it would carry no unicode-range and capture every Latin glyph ahead of Inter
  adjustFontFallback: false,
  declarations: [{ prop: "unicode-range", value: "U+0600-06FF, U+0750-077F, U+08A0-08FF, U+FB50-FDFF, U+FE70-FEFF, U+200C-200F" }],
});

// the deployed demo's address makes the link-preview image (app/opengraph-image.png) an absolute URL; the icons
// (app/icon.svg, favicon.ico, apple-icon.png) are picked up from the app folder
const DESCRIPTION =
  "Irrigation planned unit by unit for wheat, cotton and maize farms in Punjab and Sindh: replays of past seasons, scored against flooding on demand.";
export const metadata: Metadata = {
  metadataBase: new URL("https://even-field-ai.vercel.app"),
  title: "EvenField",
  description: DESCRIPTION,
  openGraph: { title: "EvenField", description: DESCRIPTION, url: "/", siteName: "EvenField", type: "website" },
  twitter: { card: "summary_large_image", title: "EvenField", description: DESCRIPTION },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: THEMES.light.page },
    { media: "(prefers-color-scheme: dark)", color: THEMES.dark.page },
  ],
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // data-theme is set by THEME_BOOT before React hydrates, so <html> may differ from the prerendered page
    <html lang="en" className={`${inter.variable} ${nastaliq.variable}`} suppressHydrationWarning>
      <head>
        {/* the viewer's theme choice, applied before the first paint (lib/theme-key.ts) */}
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
