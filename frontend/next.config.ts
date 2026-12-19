import type { NextConfig } from "next";

// Static export: the command centre runs from any static host. It reads either the live EvenField API
// (NEXT_PUBLIC_EVENFIELD_API) or the bundled demo snapshot in public/demo, which
// scripts/export_frontend_snapshot.py generates from a real Phase 4 analysis.
const nextConfig: NextConfig = {
  output: "export",
  reactStrictMode: true,
  images: { unoptimized: true },
  transpilePackages: ["@deck.gl/core", "@deck.gl/layers", "@deck.gl/react"],
};

export default nextConfig;
