// Screenshots of the command centre with Playwright's Chromium (software WebGL through SwiftShader).
//
//   npm run shots                       every tab x 3 sizes x EN/UR x light/dark, every tab on a phone (390 x 844, the
//                                       whole scrolled column) and on a tablet (768 x 1024, 1024 x 768), plus the
//                                       interaction states
//   npm run shots -- --quick            1440 x 900 only, English, light and dark
//   npm run shots -- --before           the interface before the redesign (no tabs), into docs/ui/before
//   npm run shots -- --out <dir>        output folder (default: ../outputs/ui/shots/latest, which git ignores)
//   npm run shots -- --farms a-demo,b-demo   capture these demonstration farms on every tab
//   npm run shots -- --live http://127.0.0.1:3000 [--run-farm ID] [--new-farm ID]
//                                       a live build (NEXT_PUBLIC_EVENFIELD_API) served elsewhere: the farm list with
//                                       "Add a farm", the add-farm sheet, planning another week, a farm's run view and
//                                       the dashboard of a farm run through the API
//
// The script serves the static export in out/ itself, records console errors, and checks that every capture's
// 3D canvas is not blank by decoding the screenshot's pixels. It exits non-zero on a blank canvas or a console error.
import { createServer } from "node:http";
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { extname, join, normalize, resolve } from "node:path";
import { inflateSync } from "node:zlib";
import { chromium } from "@playwright/test";

const ROOT = resolve(import.meta.dirname, "..");
const OUT_DIR = join(ROOT, "out");
const args = process.argv.slice(2);
const flag = (name) => args.includes(`--${name}`);
const opt = (name, fallback) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 && args[i + 1] ? args[i + 1] : fallback;
};
const BEFORE = flag("before");
const QUICK = flag("quick");
const ONLY = opt("only", null); // a substring filter on shot names
const LIVE = opt("live", null); // base URL of a live build served elsewhere
const RUN_FARM = opt("run-farm", null); // live: a farm with no week plan yet (the run view)
const NEW_FARM = opt("new-farm", null); // live: a farm run through the API (its dashboard)
const FARMS = opt("farms", null)?.split(","); // the demonstration farms to capture on every tab (default: four, three crops)
const DEST = resolve(ROOT, opt("out", BEFORE ? "../docs/ui/before" : "../outputs/ui/shots/latest"));

// ---------------------------------------------------------------- a small static server for out/
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".mjs": "text/javascript",
  ".css": "text/css",
  ".json": "application/json",
  ".geojson": "application/geo+json",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".ttf": "font/ttf",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
  ".txt": "text/plain; charset=utf-8",
  ".ico": "image/x-icon",
};
function serve() {
  if (!existsSync(join(OUT_DIR, "index.html"))) throw new Error("no static export in frontend/out: run npm run build first");
  const server = createServer((req, res) => {
    const path = decodeURIComponent(new URL(req.url, "http://x").pathname);
    let file = normalize(join(OUT_DIR, path));
    if (!file.startsWith(OUT_DIR)) return res.writeHead(403).end();
    if (existsSync(file) && statSync(file).isDirectory()) file = join(file, "index.html");
    if (!existsSync(file) && existsSync(`${file}.html`)) file = `${file}.html`;
    if (!existsSync(file)) return res.writeHead(404).end("not found");
    res.writeHead(200, { "content-type": TYPES[extname(file)] ?? "application/octet-stream" });
    res.end(readFileSync(file));
  });
  return new Promise((ok) => server.listen(0, "127.0.0.1", () => ok(server)));
}

// ---------------------------------------------------------------- PNG decoding, for the blank-canvas check
function decodePng(buf) {
  let pos = 8;
  let width = 0;
  let height = 0;
  let colorType = 0;
  const idat = [];
  while (pos < buf.length) {
    const len = buf.readUInt32BE(pos);
    const type = buf.toString("ascii", pos + 4, pos + 8);
    const data = buf.subarray(pos + 8, pos + 8 + len);
    if (type === "IHDR") {
      width = data.readUInt32BE(0);
      height = data.readUInt32BE(4);
      colorType = data[9];
    } else if (type === "IDAT") idat.push(data);
    pos += 12 + len;
  }
  const bpp = colorType === 6 ? 4 : 3;
  const raw = inflateSync(Buffer.concat(idat));
  const stride = width * bpp;
  const px = Buffer.alloc(height * stride);
  for (let y = 0; y < height; y++) {
    const f = raw[y * (stride + 1)];
    const row = raw.subarray(y * (stride + 1) + 1, (y + 1) * (stride + 1));
    for (let x = 0; x < stride; x++) {
      const a = x >= bpp ? px[y * stride + x - bpp] : 0;
      const b = y > 0 ? px[(y - 1) * stride + x] : 0;
      const c = x >= bpp && y > 0 ? px[(y - 1) * stride + x - bpp] : 0;
      let v = row[x];
      if (f === 1) v += a;
      else if (f === 2) v += b;
      else if (f === 3) v += (a + b) >> 1;
      else if (f === 4) {
        const p = a + b - c;
        const pa = Math.abs(p - a);
        const pb = Math.abs(p - b);
        const pc = Math.abs(p - c);
        v += pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
      }
      px[y * stride + x] = v & 255;
    }
  }
  return { width, height, bpp, px };
}

/** Share of pixels in a region that differ clearly from the region's most common colour (0 = blank). */
function variety(png, box) {
  const { width, bpp, px } = png;
  const counts = new Map();
  const samples = [];
  for (let y = Math.max(0, box.y); y < Math.min(png.height, box.y + box.height); y += 4)
    for (let x = Math.max(0, box.x); x < Math.min(width, box.x + box.width); x += 4) {
      const i = (y * width + x) * bpp;
      const key = ((px[i] >> 3) << 10) | ((px[i + 1] >> 3) << 5) | (px[i + 2] >> 3);
      counts.set(key, (counts.get(key) ?? 0) + 1);
      samples.push(key);
    }
  if (!samples.length) return 0;
  const top = Math.max(...counts.values());
  return 1 - top / samples.length;
}

// ---------------------------------------------------------------- what to capture
const SIZES = QUICK ? [[1440, 900]] : [[1440, 900], [1920, 1080], [1366, 768]];
// browser windows on common laptops: a 1080p screen at 100 % and at 125 % scaling, and a 1366 x 768 screen
const SHORT = [[1920, 870], [1536, 730], [1366, 650]];
const LANGS = QUICK ? ["en"] : ["en", "ur"];
const THEMES = ["light", "dark"];
const TABS = ["overview", "week", "season", "compare", "accuracy"];

function plan() {
  if (BEFORE) {
    const at = (name, query, extra = {}) => ({ name, query, w: 1440, h: 900, theme: "dark", lang: "en", ...extra });
    return [
      at("default", "/"),
      at("compare", "/?compare=1&season=1&day=90"),
      at("season", "/?season=1&day=91"),
      at("analytics", "/", { scrollTo: "#analytics" }),
      at("urdu", "/?lang=ur"),
      at("mobile", "/", { w: 390, h: 844 }),
    ];
  }
  const shots = [];
  for (const [w, h] of SIZES)
    for (const lang of LANGS)
      for (const theme of THEMES)
        for (const tab of TABS)
          shots.push({ name: `${tab}_${w}x${h}_${lang}_${theme}`, query: `/?tab=${tab}${lang === "ur" ? "&lang=ur" : ""}`, w, h, theme, lang });
  // farms of the catalogue: a demonstration farm on every tab (and one in Urdu), from the static farm list
  for (const farm of FARMS ?? (QUICK ? ["hafizabad-demo"] : ["hafizabad-demo", "sanghar-demo", "sanghar-cotton-demo", "vihari-maize-demo"]))
    for (const tab of TABS)
      shots.push({ name: `farm_${farm}_${tab}`, query: `/?farm=${farm}&tab=${tab}`, w: 1440, h: 900, theme: "light", lang: "en" });
  if (!QUICK) {
    // a phone: each tab is one scrolling column, captured whole (tall); English and Urdu, light and dark
    for (const [lang, theme] of [["en", "light"], ["ur", "light"], ["en", "dark"]])
      for (const tab of TABS)
        shots.push({ name: `phone_${tab}_390x844_${lang}_${theme}`, query: `/?tab=${tab}${lang === "ur" ? "&lang=ur" : ""}`, w: 390, h: 844, theme, lang, mobile: true, tall: true });
    // a tablet: upright (the scrolling column, captured whole) and sideways (the desktop grid)
    for (const tab of TABS) {
      shots.push({ name: `tablet_${tab}_768x1024_en_light`, query: `/?tab=${tab}`, w: 768, h: 1024, theme: "light", lang: "en", mobile: true, tall: true });
      shots.push({ name: `tablet_${tab}_1024x768_en_light`, query: `/?tab=${tab}`, w: 1024, h: 768, theme: "light", lang: "en", mobile: true });
    }
    // a laptop's browser window, shorter than the screen (tabs, toolbar, taskbar): a tab that does not fit scrolls under
    // the top bar; each is captured at its first screen (where the fold falls) and scrolled to its end
    for (const [w, h] of SHORT)
      for (const tab of TABS)
        for (const end of [false, true])
          shots.push({ name: `short_${tab}_${w}x${h}_en_light${end ? "_end" : ""}`, query: `/?tab=${tab}`, w, h, theme: "light", lang: "en", scrollEnd: end });
    for (const tab of TABS) {
      shots.push({ name: `short_${tab}_1536x730_ur_light`, query: `/?tab=${tab}&lang=ur`, w: 1536, h: 730, theme: "light", lang: "ur" });
      shots.push({ name: `short_${tab}_1920x870_en_dark`, query: `/?tab=${tab}`, w: 1920, h: 870, theme: "dark", lang: "en" });
    }
    shots.push({ name: "farm_hafizabad-demo_week_ur", query: "/?farm=hafizabad-demo&tab=week&lang=ur", w: 1440, h: 900, theme: "light", lang: "ur" });
    // a cotton farm in Urdu: the crop's words (کپاس, پھٹی) and the Kharif season's name
    shots.push({ name: "farm_sanghar-cotton-demo_overview_ur", query: "/?farm=sanghar-cotton-demo&tab=overview&lang=ur", w: 1440, h: 900, theme: "light", lang: "ur" });
  }
  const state = (name, query, actions) => ({ name: `state_${name}`, query, w: 1440, h: 900, theme: "light", lang: "en", actions });
  if (LIVE) {
    const live = [
      state("live_farm_list", "/?farm=hafizabad-demo&tab=overview", [{ click: "[data-shot=farm-switcher]" }]),
      state("live_add_farm", "/?farm=hafizabad-demo&tab=overview", [{ click: "[data-shot=farm-switcher]" }, { click: "[data-shot=add-farm]", wait: 3000 }]),
      state("live_date_picker", "/?farm=hafizabad-demo&tab=week", [{ click: "[data-shot=date-picker]" }]),
    ];
    if (RUN_FARM) live.push({ ...state("live_run_view", `/?farm=${RUN_FARM}`, []), ready: "[data-shot=run-model]" });
    if (NEW_FARM) for (const tab of TABS) live.push(state(`live_new_farm_${tab}`, `/?farm=${NEW_FARM}&tab=${tab}`, []));
    return ONLY ? live.filter((s) => s.name.includes(ONLY)) : live;
  }
  shots.push(
    // Compare always opens split; the state shot drags the divider to a new place and picks another day.
    state("compare_open", "/?tab=compare&cday=60", [{ drag: "[data-shot=divider]", dx: -120 }]),
    state("tonight_in_use", "/?tab=week", [{ click: "[data-shot=energy-grid]" }, { click: "[data-shot=canal-toggle]" }]),
    state("message_sheet", "/?tab=week", [{ click: "[data-shot=open-message]" }]),
    state("season_playing", "/?tab=season", [{ click: "[data-shot=play-season]" }, { wait: 2600 }]),
    state("farm_list_open", "/?farm=hafizabad-demo&tab=overview", [{ click: "[data-shot=farm-switcher]" }]),
    state("date_picker_open", "/?farm=hafizabad-demo&tab=week", [{ click: "[data-shot=date-picker]" }]),
    // the farm panel filtered to one area
    state("farm_panel_sindh", "/?farm=sanghar-demo&tab=overview", [{ click: "[data-shot=farm-switcher]" }, { click: "[data-shot=filter-province-Sindh]" }]),
    // the farm panel filtered to one crop
    state("farm_panel_cotton", "/?farm=sanghar-cotton-demo&tab=overview", [{ click: "[data-shot=farm-switcher]" }, { click: "[data-shot=filter-crop-cotton]" }]),
    // the theme switch in a light browser: the page and the 3D farm should both turn dark
    state("theme_switched", "/?tab=overview", [{ click: "[data-shot=theme-toggle]" }, { wait: 800 }]),
    // what the data are, and the farm's printable report (QA of 25 Dec 2026)
    state("about_sheet", "/?tab=accuracy", [{ click: "[data-shot=open-about]" }]),
    state("report_sheet", "/?farm=bahawalnagar-cotton-demo&tab=accuracy", [{ click: "[data-shot=open-report]" }]),
    // a farm on a field the crop survey visited: what the survey recorded, in English and Urdu (M28, U14)
    state("survey_pill", "/?farm=sanghar-survey-demo&tab=overview", [{ click: "text=Surveyed field" }]),
    { ...state("survey_pill_ur", "/?farm=sanghar-survey-demo&tab=overview&lang=ur", [{ click: "text=سروے شدہ کھیت" }]), lang: "ur" },
    // the farm panel on a phone: every row's name in full, its badges below it
    { ...state("phone_farm_panel", "/?farm=sanghar-cotton-demo&tab=overview", [{ click: "[data-shot=farm-switcher]" }]), w: 390, h: 844, mobile: true },
  );
  return ONLY ? shots.filter((s) => s.name.includes(ONLY)) : shots;
}

// ---------------------------------------------------------------- run
async function main() {
  mkdirSync(DEST, { recursive: true });
  const server = LIVE ? null : await serve();
  const base = LIVE ? LIVE.replace(/\/$/, "") : `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"],
  });
  const report = [];
  let failures = 0;
  for (const s of plan()) {
    const mobile = Boolean(s.mobile); // a phone or tablet: touch, and the page's own viewport width
    const context = await browser.newContext({ viewport: { width: s.w, height: s.h }, colorScheme: s.theme, deviceScaleFactor: 1, isMobile: mobile, hasTouch: mobile });
    const page = await context.newPage();
    const errors = [];
    page.on("console", (m) => m.type() === "error" && errors.push(m.text().slice(0, 240)));
    page.on("pageerror", (e) => errors.push(`pageerror: ${String(e).slice(0, 240)}`));
    await page.goto(base + s.query, { waitUntil: "load" });
    if (BEFORE) await page.waitForTimeout(9000);
    else if (s.ready) {
      // a view without the 3D farm (the run view): wait for its main control
      await page.waitForSelector(s.ready, { timeout: 30000 }).catch(() => errors.push(`${s.ready} not shown`));
      await page.waitForTimeout(800);
    } else {
      // the app marks the document once the snapshot is in and the farm has arrived
      await page.waitForFunction(() => document.documentElement.dataset.ready === "1", null, { timeout: 30000 }).catch(() => errors.push("ready flag not set"));
      await page.waitForTimeout(1200);
    }
    for (const a of s.actions ?? []) {
      if (a.click) await page.click(a.click, { timeout: 5000 }).catch((e) => errors.push(`click ${a.click}: ${String(e).slice(0, 120)}`));
      if (a.drag) {
        const box = await page.locator(a.drag).boundingBox().catch(() => null);
        if (!box) errors.push(`drag ${a.drag}: not found`);
        else {
          const cx = box.x + box.width / 2;
          const cy = box.y + box.height / 2;
          await page.mouse.move(cx, cy);
          await page.mouse.down();
          await page.mouse.move(cx + a.dx, cy, { steps: 8 });
          await page.mouse.up();
        }
      }
      await page.waitForTimeout(a.wait ?? 700);
    }
    if (s.tall) {
      // the whole scrolled column: on a phone the heights are fixed, so a taller window shows the same layout, all of it
      const full = await page.evaluate(() => (document.querySelector("header")?.offsetHeight ?? 0) + (document.querySelector("main")?.scrollHeight ?? 0));
      if (full > s.h) {
        await page.setViewportSize({ width: s.w, height: full });
        await page.waitForTimeout(1500);
      }
    }
    if (s.scrollEnd) {
      // the end of a tab that scrolls (instant, so the farm stage has settled where its slot is)
      await page.evaluate(() => {
        const m = document.querySelector("main");
        m?.scrollTo({ top: m.scrollHeight, behavior: "instant" });
      });
      await page.waitForTimeout(900);
    }
    if (s.scrollTo) {
      for (let i = 0; i < 2; i++) {
        await page.evaluate((sel) => document.querySelector(sel)?.scrollIntoView({ block: "start" }), s.scrollTo);
        await page.waitForTimeout(3000);
      }
    }
    const file = join(DEST, `${s.name}.png`);
    const buf = await page.screenshot({ path: file });
    // blank check on every visible WebGL canvas
    const boxes = await page.evaluate(() =>
      [...document.querySelectorAll("canvas")]
        .map((c) => c.getBoundingClientRect())
        .filter((r) => r.width > 80 && r.height > 80 && r.bottom > 0 && r.top < innerHeight)
        .map((r) => ({ x: Math.round(r.x), y: Math.round(r.y), width: Math.round(r.width), height: Math.round(r.height) })),
    );
    const png = decodePng(buf);
    const canvas = boxes.map((b) => Math.round(variety(png, b) * 1000) / 1000);
    const blank = canvas.some((v) => v < 0.05);
    const scroll = await page.evaluate(() => {
      const m = document.querySelector("main");
      return { x: document.documentElement.scrollWidth > innerWidth, y: document.documentElement.scrollHeight > innerHeight, main: m ? m.scrollHeight - m.clientHeight : 0 };
    });
    if (blank || errors.length) failures++;
    report.push({ shot: s.name, canvas, blank, scrollX: scroll.x, scrollY: scroll.y, mainScroll: scroll.main, errors });
    console.log(`${s.name.padEnd(36)} canvas ${JSON.stringify(canvas).padEnd(16)} ${blank ? "BLANK " : ""}${scroll.y ? "scrollY " : ""}${scroll.main > 1 ? `tab scrolls ${scroll.main}px ` : ""}${errors.length ? `errors ${errors.length}` : ""}`);
    await context.close();
  }
  await browser.close();
  server?.close();
  writeFileSync(join(DEST, "report.json"), JSON.stringify(report, null, 1));
  console.log(`${report.length} shots -> ${DEST}${failures ? `, ${failures} with a blank canvas or console errors` : ""}`);
  process.exit(failures ? 1 : 0);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
