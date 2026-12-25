// Design-system check for the command centre (docs/ui/DESIGN_PLAN.md, DESIGN.md at the repository root).
// Fails on colours defined outside the token files, Tailwind's default palette, arbitrary or sub-12 px type, spacing
// off the 4 and 8 px rhythm, radii and shadows other than the tokens, blur, gradients, looping animation, all-caps,
// the generated-interface tells listed in the brief (arrows on buttons, ⓘ icons, middle-dot strings), and any drift
// between app/globals.css and lib/colors.ts or lib/motion.ts.
// Usage: node scripts/check-design.mjs   (npm run lint)
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = join(import.meta.dirname, "..");
const TOKEN_FILES = new Set(["app/globals.css", "lib/colors.ts"]);
const walk = (dir) =>
  readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    return statSync(p).isDirectory() ? walk(p) : /\.(tsx?|css)$/.test(name) ? [p] : [];
  });

const PALETTE = "white|black|gray|slate|zinc|neutral-\\d|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose";
const RULES = [
  { id: "raw-colour", re: /#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b(?![\w-])/g, why: "colours come from the tokens (globals.css, lib/colors.ts)" },
  { id: "tailwind-palette", re: new RegExp(`\\b(?:bg|text|border|fill|stroke|ring|outline|accent|divide|from|via|to)-(?:${PALETTE})(?:-\\d{2,3})?(?:\\/\\d+)?\\b`, "g"), why: "use the EvenField colour tokens" },
  { id: "arbitrary-type", re: /\btext-\[\d/g, why: "use the type scale (text-caption … text-numeral)" },
  { id: "small-svg-type", re: /fontSize=\{(?:[0-9]|1[01])(?:\.\d+)?\}/g, why: "nothing below 12 px" },
  { id: "off-rhythm", re: /(?<![\w-])-?(?:p|px|py|pt|pb|ps|pe|m|mx|my|mt|mb|ms|me|gap|gap-x|gap-y|space-x|space-y)-(?:1\.5|2\.5|3\.5)(?![\w.-])/g, why: "spacing is on the 4 and 8 px rhythm (0.5 only for control insets)" },
  { id: "radius", re: /(?<![\w-])rounded(?:-(?:t|b|l|r|s|e|tl|tr|bl|br))?(?:-(?:none|xs|sm|md|lg|xl|2xl|3xl|4xl|full|\[[^\]]*\]))?(?![\w-])/g, why: "radii are the tokens: rounded-sheet, -panel, -group, -control, -chip, -pill" },
  { id: "shadow", re: /\b(?:drop-shadow|shadow-(?:xs|sm|md|lg|xl|2xl|inner|\[))/g, why: "two elevation tokens only: shadow-float, shadow-sheet" },
  { id: "blur", re: /\b(?:backdrop-blur|blur-(?:sm|md|lg|xl|2xl|3xl|\[))/g, why: "no blur or glass" },
  { id: "gradient", re: /\bbg-(?:gradient|linear|radial|conic)-/g, why: "no decorative gradients" },
  { id: "loop", re: /\banimate-(?:pulse|spin|ping|bounce)\b/g, why: "nothing loops" },
  { id: "all-caps", re: /\b(?:uppercase|tracking-wider|tracking-widest)\b/g, why: "sentence case everywhere" },
  { id: "tell", re: /→|ⓘ| · /g, why: "no arrows on buttons, ⓘ icons or middle-dot strings" },
];
const CLASS_RULES = new Set(["tailwind-palette", "arbitrary-type", "off-rhythm", "radius", "shadow", "blur", "gradient", "loop", "all-caps"]);

const problems = [];
for (const file of ["app", "components", "lib"].flatMap((d) => walk(join(ROOT, d)))) {
  const rel = relative(ROOT, file).replace(/\\/g, "/");
  const css = rel.endsWith(".css");
  readFileSync(file, "utf8")
    .split(/\r?\n/)
    .forEach((line, i) => {
      const code = css ? line.replace(/\/\*.*?\*\//g, "").replace(/\/\*.*$/, "") : line.replace(/\/\/.*$/, "").replace(/\{\/\*.*?\*\/\}/g, "");
      for (const r of RULES) {
        if (TOKEN_FILES.has(rel) && r.id === "raw-colour") continue;
        if (css && CLASS_RULES.has(r.id)) continue;
        for (const m of code.matchAll(r.re)) problems.push(`${rel}:${i + 1}  ${r.id}  "${m[0]}"  (${r.why})`);
      }
    });
}

// token parity: lib/colors.ts and lib/motion.ts mirror app/globals.css
const css = readFileSync(join(ROOT, "app/globals.css"), "utf8");
const ts = readFileSync(join(ROOT, "lib/colors.ts"), "utf8");
const mo = readFileSync(join(ROOT, "lib/motion.ts"), "utf8");
const block = (src, start) => src.slice(src.indexOf(start), src.indexOf("}", src.indexOf(start)));
const lightCss = block(css, ":root {");
const darkCss = block(css, "@media (prefers-color-scheme: dark)");
// the dark values appear twice: for the system setting, and for the viewer's choice with the theme switch
const chosenDarkCss = block(css, ':root[data-theme="dark"] {');
const tsTheme = (name) => block(ts, `  ${name}: {`);
for (const [theme, cssBlock, tsName] of [
  ["light", lightCss, "light"],
  ["dark", darkCss, "dark"],
  ["dark, chosen", chosenDarkCss, "dark"],
]) {
  for (const m of tsTheme(tsName).matchAll(/"?([\w-]+)"?: "(#[0-9a-f]{6})"/g)) {
    const v = cssBlock.match(new RegExp(`--${m[1]}:\\s*(#[0-9a-f]{6})`))?.[1];
    if (v !== m[2]) problems.push(`token drift (${theme}): lib/colors.ts ${m[1]} = ${m[2]}, app/globals.css --${m[1]} = ${v ?? "missing"}`);
  }
}
for (const m of block(mo, "export const DUR").matchAll(/(\w+): ([\d.]+)/g)) {
  const v = css.match(new RegExp(`--dur-${m[1]}:\\s*(\\d+)ms`))?.[1];
  if (Number(v) !== Math.round(Number(m[2]) * 1000)) problems.push(`motion drift: lib/motion.ts DUR.${m[1]} = ${m[2]} s, app/globals.css --dur-${m[1]} = ${v ?? "missing"} ms`);
}
for (const [name, cssName] of [
  ["EASE_OUT", "--ease-out-x"],
  ["EASE_IN_OUT", "--ease-in-out-x"],
]) {
  const a = mo.match(new RegExp(`${name} = \\[([^\\]]+)\\]`))?.[1].replace(/\s/g, "");
  const b = css.match(new RegExp(`${cssName}:\\s*cubic-bezier\\(([^)]+)\\)`))?.[1].replace(/\s/g, "");
  if (a !== b) problems.push(`motion drift: lib/motion.ts ${name} = [${a}], app/globals.css ${cssName} = cubic-bezier(${b})`);
}

if (problems.length) {
  console.error(`design check: ${problems.length} problem(s)\n${problems.map((p) => `  ${p}`).join("\n")}`);
  process.exit(1);
}
console.log(`design check: OK (${RULES.length} rules, colour and motion token parity)`);
