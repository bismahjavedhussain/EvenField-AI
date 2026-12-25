// Runs before `next build` (npm "prebuild"): copies MapLibre's module worker into public/maplibre, because MapLibre
// resolves its worker next to its own bundled chunk, where the static export has no such file (docs/ui/DECISIONS.md, R07).
import { copyFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const root = join(import.meta.dirname, "..");
const from = join(root, "node_modules", "maplibre-gl", "dist", "maplibre-gl-worker.mjs");
const dir = join(root, "public", "maplibre");
mkdirSync(dir, { recursive: true });
copyFileSync(from, join(dir, "maplibre-gl-worker.mjs"));
console.log("copied maplibre-gl-worker.mjs to public/maplibre");
