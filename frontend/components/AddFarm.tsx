"use client";

// Adding a farm (live mode): pick one of the 30 data sites, place the farm on its satellite image at one of three
// canal-colony sizes, name it and give its well. A farm inside a site reads the site's data, so the first run needs
// no download. The new farm opens on its "run the model" view.
import { useEffect, useMemo, useState } from "react";
import { addFarm, assetUrl, loadSites, type Site } from "@/lib/data";
import { useCatalogue } from "@/lib/data-context";
import { localName, t } from "@/lib/i18n";
import { useUi } from "@/lib/store";

const SIZES = [
  { acres: 12.5, w: 225, h: 225 },
  { acres: 25, w: 318, h: 318 },
  { acres: 50, w: 450, h: 225 },
] as const;
const BOX = 400; // px: the site image's side
const M_PER_DEG = 111320;

export default function AddFarm() {
  const { refreshFarms } = useCatalogue();
  const { lang, setFarmId, setSheet } = useUi();
  const ur = lang === "ur";
  const [sites, setSites] = useState<Site[] | null>(null);
  const [siteId, setSiteId] = useState("");
  const [img, setImg] = useState<{ url: string; bounds: [number, number, number, number] } | null>(null);
  const [size, setSize] = useState(1);
  const [centre, setCentre] = useState<[number, number] | null>(null);
  const [name, setName] = useState("");
  const [energy, setEnergy] = useState("diesel");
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

  // the farm rectangle around the chosen centre, north-south aligned like the killa grid
  const poly = useMemo(() => {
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
      [lon - dx, lat - dy],
    ] as [number, number][];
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

  const byDistrict = useMemo(() => {
    const m = new Map<string, Site[]>();
    for (const s of sites ?? []) m.set(s.district, [...(m.get(s.district) ?? []), s]);
    return [...m.entries()];
  }, [sites]);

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
            className="absolute inset-0 size-full cursor-crosshair object-fill"
            onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              const [w, s, ea, n] = img.bounds;
              setCentre([w + ((e.clientX - r.left) / r.width) * (ea - w), n - ((e.clientY - r.top) / r.height) * (n - s)]);
            }}
          />
        )}
        <svg className="pointer-events-none absolute inset-0" width={BOX} height={BOX} aria-hidden>
          {interior && <rect {...{ x: interior.x, y: interior.y, width: interior.w, height: interior.h }} fill="none" stroke="var(--surface)" strokeDasharray="4 4" strokeWidth={1.5} />}
          {poly && img && <polygon points={poly.map(([lo, la]) => toPx(lo, la).join(",")).join(" ")} fill="color-mix(in oklab, var(--water) 25%, transparent)" stroke="var(--surface)" strokeWidth={2} />}
        </svg>
      </div>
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
      <label className="flex flex-col gap-2">
        <span className={`text-label text-ink ${ur ? "urdu" : ""}`}>{t("add_name", lang)}</span>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} className="h-10 rounded-control bg-fill px-3 text-label text-ink" />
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
        disabled={!poly || !name.trim() || busy}
        onClick={async () => {
          if (!poly) return;
          setBusy(true);
          setErr(null);
          try {
            const f = await addFarm({ name: name.trim(), boundary: { type: "Polygon", coordinates: [poly] }, energy });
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
