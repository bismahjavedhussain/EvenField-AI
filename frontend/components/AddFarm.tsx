"use client";

// Adding a farm (live mode): pick one of the 30 data sites, mark the farm on its satellite image, name it and give its
// well. The farm is marked by drawing its real boundary, corner by corner, or by placing a square of a canal-colony
// size. A farm inside a site reads the site's data, so the first run needs no download. The new farm opens on its
// "run the model" view.
import { useEffect, useMemo, useState, type MouseEvent } from "react";
import Segmented from "./ui/Segmented";
import { addFarm, assetUrl, loadSites, type Site } from "@/lib/data";
import { useCatalogue } from "@/lib/data-context";
import { fmt } from "@/lib/format";
import { localName, t } from "@/lib/i18n";
import { useUi } from "@/lib/store";

const SIZES = [
  { acres: 12.5, w: 225, h: 225 },
  { acres: 25, w: 318, h: 318 },
  { acres: 50, w: 450, h: 225 },
] as const;
const BOX = 400; // px: the site image's side
const M_PER_DEG = 111320;
const SQ_M_PER_ACRE = 4046.856;
const MIN_ACRES = 2; // the range the API accepts (src/evenfield/api/farms_api.py)
const MAX_ACRES = 500;
const ONE_WELL_ACRES = 100; // beyond this, one well often cannot water every unit in a week (docs/farms/COVERAGE.md)
const CLOSE_PX = 10; // a click this near the first corner closes the boundary

type LonLat = [number, number];
type Mode = "draw" | "square";

/** Metres per degree of longitude and of latitude at a latitude (WGS84). */
function metresPerDegree(lat: number): [number, number] {
  const p = (lat * Math.PI) / 180;
  return [111412.84 * Math.cos(p) - 93.5 * Math.cos(3 * p), 111132.92 - 559.82 * Math.cos(2 * p) + 1.175 * Math.cos(4 * p)];
}

/** A polygon's area in acres: the shoelace formula on a flat projection around the polygon, which at farm scale is
 * within a fraction of a percent of the server's figure (it projects to UTM). */
function acresOf(pts: LonLat[]): number {
  if (pts.length < 3) return 0;
  const [lon0, lat0] = pts[0];
  const [mx, my] = metresPerDegree(lat0);
  const xy = pts.map(([lon, lat]) => [(lon - lon0) * mx, (lat - lat0) * my]);
  let a = 0;
  for (let i = 0; i < xy.length; i++) {
    const [x1, y1] = xy[i];
    const [x2, y2] = xy[(i + 1) % xy.length];
    a += x1 * y2 - x2 * y1;
  }
  return Math.abs(a) / 2 / SQ_M_PER_ACRE;
}

/** Whether a closed boundary crosses itself: any two edges that do not share a corner intersect. */
function crossesItself(pts: LonLat[]): boolean {
  const n = pts.length;
  const side = (a: LonLat, b: LonLat, c: LonLat) => Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));
  for (let i = 0; i < n; i++) {
    for (let j = i + 2; j < n; j++) {
      if (i === 0 && j === n - 1) continue; // the closing edge shares the first corner
      const [a, b, c, d] = [pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n]];
      if (side(a, b, c) !== side(a, b, d) && side(c, d, a) !== side(c, d, b)) return true;
    }
  }
  return false;
}

export default function AddFarm() {
  const { refreshFarms } = useCatalogue();
  const { lang, setFarmId, setSheet } = useUi();
  const ur = lang === "ur";
  const [sites, setSites] = useState<Site[] | null>(null);
  const [siteId, setSiteId] = useState("");
  const [img, setImg] = useState<{ url: string; bounds: [number, number, number, number] } | null>(null);
  const [mode, setMode] = useState<Mode>("draw");
  const [size, setSize] = useState(1);
  const [centre, setCentre] = useState<LonLat | null>(null);
  const [corners, setCorners] = useState<LonLat[]>([]);
  const [closed, setClosed] = useState(false);
  const [hover, setHover] = useState<LonLat | null>(null);
  const [outside, setOutside] = useState(false);
  const [name, setName] = useState("");
  const [energy, setEnergy] = useState("diesel");
  const [crop, setCrop] = useState("wheat");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    loadSites()
      .then((s) => {
        setSites(s);
        setSiteId((v) => v || s[0]?.site_id || "");
      })
      .catch((e) => setErr(e instanceof Error ? e.message : String(e)));
  }, []);
  const site = sites?.find((s) => s.site_id === siteId) ?? null;
  useEffect(() => {
    if (!site) return;
    let url = "";
    setImg(null);
    setCentre([site.lon, site.lat]);
    setCorners([]);
    setClosed(false);
    fetch(assetUrl(site.truecolor))
      .then(async (r) => {
        if (!r.ok) throw new Error(await r.text());
        const bounds = JSON.parse(r.headers.get("X-Bounds") ?? "null") as [number, number, number, number];
        url = URL.createObjectURL(await r.blob());
        setImg({ url, bounds });
      })
      .catch((e) => setErr(e instanceof Error ? e.message : String(e)));
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [site]);

  // the square around the chosen centre, north-south aligned like the killa grid
  const square = useMemo(() => {
    if (!centre || !site) return null;
    const [lon, lat] = centre;
    const s = SIZES[size];
    const dx = s.w / 2 / (M_PER_DEG * Math.cos((lat * Math.PI) / 180));
    const dy = s.h / 2 / M_PER_DEG;
    return [
      [lon - dx, lat - dy],
      [lon + dx, lat - dy],
      [lon + dx, lat + dy],
      [lon - dx, lat + dy],
    ] as LonLat[];
  }, [centre, size, site]);
  const toPx = (lon: number, lat: number): [number, number] => {
    if (!img) return [0, 0];
    const [w, s, e, n] = img.bounds;
    return [((lon - w) / (e - w)) * BOX, ((n - lat) / (n - s)) * BOX];
  };
  const interior = site && img ? (() => {
    const half = site.chip_m / 2 - 40;
    const dx = half / (M_PER_DEG * Math.cos((site.lat * Math.PI) / 180));
    const dy = half / M_PER_DEG;
    const [x0, y0] = toPx(site.lon - dx, site.lat + dy);
    const [x1, y1] = toPx(site.lon + dx, site.lat - dy);
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
  })() : null;

  // a click or a pointer on the image, in the image's pixels and in degrees
  const at = (e: MouseEvent<HTMLImageElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const [x, y] = [((e.clientX - r.left) / r.width) * BOX, ((e.clientY - r.top) / r.height) * BOX];
    const [w, s, ea, n] = img!.bounds;
    const ll: LonLat = [w + (x / BOX) * (ea - w), n - (y / BOX) * (n - s)];
    const inside = !!interior && x > interior.x + 1 && x < interior.x + interior.w - 1 && y > interior.y + 1 && y < interior.y + interior.h - 1;
    return { x, y, ll, inside };
  };
  const click = (e: MouseEvent<HTMLImageElement>) => {
    const p = at(e);
    if (mode === "square") return setCentre(p.ll);
    if (closed) return;
    setOutside(!p.inside);
    if (!p.inside) return;
    if (corners.length >= 3) {
      const [fx, fy] = toPx(...corners[0]);
      if (Math.hypot(fx - p.x, fy - p.y) <= CLOSE_PX) return setClosed(true);
    }
    if (corners.length) {
      const [lx, ly] = toPx(...corners[corners.length - 1]);
      if (Math.hypot(lx - p.x, ly - p.y) < 4) return; // the second click of a double click
    }
    setCorners([...corners, p.ll]);
  };

  const shape = mode === "draw" ? corners : (square ?? []);
  const acres = acresOf(shape);
  const problem = mode === "draw" && closed ? (crossesItself(corners) ? "crosses" : acres < MIN_ACRES ? "small" : acres > MAX_ACRES ? "large" : null) : null;
  const ready = mode === "square" ? shape.length > 0 : closed && !problem;
  const ring = (pts: LonLat[]) => pts.map(([lo, la]) => toPx(lo, la).join(",")).join(" ");
  // the next edge, from the last corner to the pointer, while the boundary is open
  const tail = mode === "draw" && !closed && hover && corners.length ? [...toPx(...corners[corners.length - 1]), ...toPx(...hover)] : null;

  const byDistrict = useMemo(() => {
    const m = new Map<string, Site[]>();
    for (const s of sites ?? []) m.set(s.district, [...(m.get(s.district) ?? []), s]);
    return [...m.entries()];
  }, [sites]);
  const chip = "h-9 rounded-pill bg-fill px-4 text-label text-ink transition-colors hover:bg-hairline disabled:opacity-40";

  return (
    <div className="flex flex-col gap-6">
      <p className={`text-body text-muted ${ur ? "urdu" : ""}`}>{t("add_lead", lang)}</p>
      <label className="flex flex-col gap-2">
        <span className={`text-label text-ink ${ur ? "urdu" : ""}`}>{t("add_site", lang)}</span>
        <select value={siteId} onChange={(e) => setSiteId(e.target.value)} className="h-10 rounded-control bg-fill px-3 text-label text-ink">
          {byDistrict.map(([d, ss]) => (
            <optgroup key={d} label={localName(d, lang)}>
              {ss.map((s) => (
                <option key={s.site_id} value={s.site_id}>
                  {s.site_id}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
      </label>
      <Segmented<Mode>
        label={t("add_mode", lang)}
        value={mode}
        onChange={setMode}
        size="sm"
        options={[
          { value: "draw", label: t("add_draw", lang), urdu: ur, shot: "mode-draw" },
          { value: "square", label: t("add_square", lang), urdu: ur, shot: "mode-square" },
        ]}
      />
      <div className="relative self-start overflow-hidden rounded-group bg-fill" style={{ width: BOX, height: BOX }} dir="ltr">
        {!img && !err && site && (
          <p className={`absolute inset-0 grid place-items-center px-6 text-center text-label text-muted ${ur ? "urdu" : ""}`} role="status">
            {t("add_loading_site", lang)}
          </p>
        )}
        {img && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={img.url}
            alt={t("add_site_image", lang)}
            width={BOX}
            height={BOX}
            data-shot="site-image"
            className="absolute inset-0 size-full cursor-crosshair object-fill"
            onClick={click}
            onMouseMove={(e) => mode === "draw" && !closed && setHover(at(e).ll)}
            onMouseLeave={() => setHover(null)}
          />
        )}
        <svg className="pointer-events-none absolute inset-0" width={BOX} height={BOX} aria-hidden>
          {interior && <rect {...{ x: interior.x, y: interior.y, width: interior.w, height: interior.h }} fill="none" stroke="var(--surface)" strokeDasharray="4 4" strokeWidth={1.5} />}
          {img && mode === "square" && square && <polygon points={ring(square)} fill="color-mix(in oklab, var(--water) 25%, transparent)" stroke="var(--surface)" strokeWidth={2} />}
          {img && mode === "draw" && closed && <polygon points={ring(corners)} fill="color-mix(in oklab, var(--water) 25%, transparent)" stroke="var(--surface)" strokeWidth={2} />}
          {img && mode === "draw" && !closed && corners.length > 0 && (
            <>
              <polyline points={ring(corners)} fill="none" stroke="var(--surface)" strokeWidth={2} />
              {tail && <line x1={tail[0]} y1={tail[1]} x2={tail[2]} y2={tail[3]} stroke="var(--surface)" strokeWidth={1.5} strokeDasharray="4 4" />}
            </>
          )}
          {img &&
            mode === "draw" &&
            corners.map((c, i) => {
              const [x, y] = toPx(...c);
              // the first corner is larger while the boundary is open: clicking it closes the boundary
              return <circle key={i} cx={x} cy={y} r={i === 0 && !closed && corners.length >= 3 ? 6 : 3.5} fill="var(--surface)" stroke="var(--water)" strokeWidth={1.5} />;
            })}
        </svg>
      </div>
      {mode === "draw" ? (
        <div className="flex flex-col gap-3">
          <p className={`text-caption text-muted ${ur ? "urdu" : ""}`}>{t(outside ? "add_outside" : "add_draw_hint", lang)}</p>
          <div className="flex flex-wrap items-center gap-2">
            <span className={`min-w-32 text-label font-semibold text-ink ${ur ? "urdu" : ""}`} role="status" data-shot="farm-acres">
              {corners.length >= 3 ? t("add_area", lang, { n: fmt.one(acres) }) : ""}
            </span>
            <button
              type="button"
              className={chip}
              disabled={!corners.length}
              onClick={() => (closed ? setClosed(false) : setCorners(corners.slice(0, -1)))}
            >
              <span className={ur ? "urdu leading-none" : ""}>{t("add_undo", lang)}</span>
            </button>
            <button
              type="button"
              className={chip}
              disabled={!corners.length}
              onClick={() => {
                setCorners([]);
                setClosed(false);
              }}
            >
              <span className={ur ? "urdu leading-none" : ""}>{t("add_clear", lang)}</span>
            </button>
          </div>
          {problem && (
            <p className={`text-label text-ink ${ur ? "urdu" : ""}`} role="alert">
              {problem === "crosses"
                ? t("add_crosses", lang)
                : problem === "small"
                  ? t("add_too_small", lang, { n: fmt.one(acres), min: MIN_ACRES })
                  : t("add_too_large", lang, { n: fmt.one(acres), max: MAX_ACRES })}
            </p>
          )}
          {closed && !problem && acres > ONE_WELL_ACRES && <p className={`text-caption text-muted ${ur ? "urdu" : ""}`}>{t("add_one_well", lang, { n: ONE_WELL_ACRES })}</p>}
        </div>
      ) : (
        <>
          <p className={`text-caption text-muted ${ur ? "urdu" : ""}`}>{t("add_place_hint", lang)}</p>
          <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={t("add_size", lang)}>
            {SIZES.map((s, i) => (
              <button
                key={s.acres}
                type="button"
                role="radio"
                aria-checked={size === i}
                onClick={() => setSize(i)}
                className={`h-9 rounded-pill px-4 text-label transition-colors ${size === i ? "bg-ink font-semibold text-page" : "bg-fill text-ink hover:bg-hairline"}`}
              >
                {t("acres_n", lang, { n: s.acres })}
              </button>
            ))}
          </div>
        </>
      )}
      <label className="flex flex-col gap-2">
        <span className={`text-label text-ink ${ur ? "urdu" : ""}`}>{t("add_name", lang)}</span>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} data-shot="farm-name" className="h-10 rounded-control bg-fill px-3 text-label text-ink" />
      </label>
      <label className="flex flex-col gap-2">
        <span className={`text-label text-ink ${ur ? "urdu" : ""}`}>{t("crop", lang)}</span>
        <select value={crop} onChange={(e) => setCrop(e.target.value)} data-shot="farm-crop" className="h-10 rounded-control bg-fill px-3 text-label text-ink">
          {(["wheat", "cotton", "maize", "rice"] as const).map((c) => (
            <option key={c} value={c}>
              {localName(c, lang)}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-2">
        <span className={`text-label text-ink ${ur ? "urdu" : ""}`}>{t("energy_source", lang)}</span>
        <select value={energy} onChange={(e) => setEnergy(e.target.value)} className="h-10 rounded-control bg-fill px-3 text-label text-ink">
          {(["diesel", "grid", "solar"] as const).map((e) => (
            <option key={e} value={e}>
              {t(e, lang)}
            </option>
          ))}
        </select>
      </label>
      {err && <p className="text-label text-ink">{err}</p>}
      <button
        type="button"
        data-shot="add-submit"
        disabled={!ready || !name.trim() || busy}
        onClick={async () => {
          if (!ready) return;
          setBusy(true);
          setErr(null);
          try {
            const f = await addFarm({ name: name.trim(), boundary: { type: "Polygon", coordinates: [[...shape, shape[0]]] }, energy, crop });
            await refreshFarms();
            setFarmId(f.id);
            setSheet(null);
          } catch (e) {
            setErr(e instanceof Error ? e.message : String(e));
          } finally {
            setBusy(false);
          }
        }}
        className="h-10 self-start rounded-pill bg-ink px-5 text-label font-semibold text-page transition-opacity hover:opacity-90 disabled:opacity-40"
      >
        <span className={ur ? "urdu leading-none" : ""}>{t("add_submit", lang)}</span>
      </button>
    </div>
  );
}
