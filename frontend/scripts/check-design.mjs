// Design-system check for the command centre (the rules are in DESIGN.md at the repository root).
// Fails on: colours defined outside the two token files, Tailwind's default palette, arbitrary font sizes,
// spacing off the 4/8/16/24/32/48 px scale, radii other than the four tokens, blur, glass, drop shadows, decorative
// gradients, emoji or glyph icons, and any drift between app/globals.css and lib/colors.ts.
// Usage: node scripts/check-design.mjs   (npm run lint)
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = join(import.meta.dirname, "..");
const TOKEN_FILES = new Set(["app/globals.css", "lib/colors.ts"]);

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    return statSync(p).isDirectory() ? walk(p) : /\.(tsx?|css)$/.test(name) ? [p] : [];
  });
}

const PALETTE = "white|black|gray|slate|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose";
const RULES = [
  { id: "raw-colour", re: /#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b(?![\w-])/g, why: "colours come from the tokens (globals.css, lib/colors.ts)" },
  { id: "tailwind-palette", re: new RegExp(`\\b(?:bg|text|border|fill|stroke|ring|outline|accent|divide|from|via|to)-(?:${PALETTE})(?:-\\d{2,3})?(?:\\/\\d+)?\\b`, "g"), why: "use the EvenField colour tokens" },
  { id: "arbitrary-font-size", re: /\btext-\[\d/g, why: "use the type scale (text-micro … text-hero)" },
  {
    id: "off-scale-spacing",
    re: /(?<![\w-])-?(?:p|px|py|pt|pb|ps|pe|pl|pr|m|mx|my|mt|mb|ms|me|ml|mr|gap|gap-x|gap-y|space-x|space-y)-(?:0\.5|1\.5|2\.5|3\.5|3|5|7|9|10|11|14|16|20|24)(?![\w.-])/g,
    why: "spacing is 4, 8, 16, 24, 32 or 48 px (Tailwind 1, 2, 4, 6, 8, 12)",
  },
  { id: "arbitrary-spacing", re: /(?<![\w-])-?(?:p|px|py|pt|pb|ps|pe|m|mx|my|mt|mb|ms|me|gap|gap-x|gap-y)-\[/g, why: "spacing uses the scale, not arbitrary values" },
  { id: "radius", re: /(?<![\w-])rounded(?:-(?:t|b|l|r|s|e|tl|tr|bl|br|ss|se|es|ee))?(?:-(?:sm|md|lg|xl|2xl|3xl|full|\[[^\]]*\]))?(?![\w-])/g, why: "radii are rounded-mark, rounded-control, rounded-panel or rounded-dot" },
  { id: "blur-glass", re: /\b(?:backdrop-blur|blur-(?:sm|md|lg|xl|2xl|3xl|\[))/g, why: "no blur or glassmorphism: overlays are solid surfaces" },
  { id: "shadow", re: /\b(?:drop-shadow|shadow-(?:sm|md|lg|xl|2xl|inner|\[))/g, why: "one elevation token only: shadow-pop, for popovers" },
  { id: "gradient", re: /\bbg-(?:gradient|linear|radial|conic)-/g, why: "no decorative gradients" },
  { id: "glyph-icon", re: /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{25B6}\u{275A}]/gu, why: "icons come from components/ui/Icon.tsx" },
];

const CLASS_RULES = new Set(["tailwind-palette", "arbitrary-font-size", "off-scale-spacing", "arbitrary-spacing", "radius", "blur-glass", "shadow", "gradient"]);
const problems = [];
for (const file of ["app", "components", "lib"].flatMap((d) => walk(join(ROOT, d)))) {
  const rel = relative(ROOT, file).replace(/\\/g, "/");
  const isCss = rel.endsWith(".css");
  const lines = readFileSync(file, "utf8").split(/\r?\n/);
  lines.forEach((line, i) => {
    // comments may name a colour or a rule
    const code = isCss ? line.replace(/\/\*.*?\*\//g, "").replace(/\/\*.*$/, "") : line.replace(/\/\/.*$/, "");
    for (const r of RULES) {
      if (TOKEN_FILES.has(rel) && (r.id === "raw-colour" || r.id === "gradient")) continue;
      if (isCss && CLASS_RULES.has(r.id)) continue; // Tailwind class rules apply to markup
      for (const m of code.matchAll(r.re)) problems.push(`${rel}:${i + 1}  ${r.id}  "${m[0]}"  (${r.why})`);
    }
  });
}

// token parity: every literal in lib/colors.ts must equal its CSS variable
const css = readFileSync(join(ROOT, "app/globals.css"), "utf8");
const ts = readFileSync(join(ROOT, "lib/colors.ts"), "utf8");
const cssVar = (name) => css.match(new RegExp(`--color-${name}:\\s*(#[0-9a-fA-F]{6})`))?.[1]?.toLowerCase();
const tsVal = (obj, key) => ts.match(new RegExp(`export const ${obj} = \\{[\\s\\S]*?\\b${key}: "(#[0-9a-fA-F]{6})"`))?.[1]?.toLowerCase();
const PAIRS = [
  ["TOKENS", "bg", "bg"],
  ["TOKENS", "surface1", "surface-1"],
  ["TOKENS", "surface2", "surface-2"],
  ["TOKENS", "surface3", "surface-3"],
  ["TOKENS", "line", "line"],
  ["TOKENS", "lineStrong", "line-strong"],
  ["TOKENS", "ink", "ink"],
  ["TOKENS", "ink2", "ink-2"],
  ["TOKENS", "ink3", "ink-3"],
  ["TOKENS", "accent", "accent"],
  ["VIZ", "pumped", "viz-pumped"],
  ["VIZ", "free", "viz-free"],
  ["VIZ", "soil", "viz-soil"],
  ["VIZ", "baseline", "viz-baseline"],
  ["VIZ", "muted", "viz-muted"],
  ["VIZ", "threshold", "viz-threshold"],
];
for (const [obj, key, name] of PAIRS) {
  const a = tsVal(obj, key);
  const b = cssVar(name);
  if (!a || !b || a !== b) problems.push(`token drift: lib/colors.ts ${obj}.${key} = ${a ?? "missing"}, app/globals.css --color-${name} = ${b ?? "missing"}`);
}
if (cssVar("accent") !== cssVar("viz-pumped")) problems.push("token drift: the accent and viz-pumped must be the same colour (one accent)");

if (problems.length) {
  console.error(`design check: ${problems.length} problem(s)\n` + problems.map((p) => `  ${p}`).join("\n"));
  process.exit(1);
}
console.log(`design check: OK (${RULES.length} rules, ${PAIRS.length} token pairs)`);
