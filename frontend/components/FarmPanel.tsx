"use client";

// The farm panel, opened from the farm's name in the top bar: every farm the model can run on, filtered by crop and by
// area (province, then district) and grouped by district. Each farm shows its crop and what has been run for it. In
// live mode, farms added there can be removed (one click asks, the second removes the farm with its local data and
// results), and new ones added.
import { Plus, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { farmName, statusLabel } from "./TopBar";
import Segmented from "./ui/Segmented";
import { isLive, removeFarm, type FarmEntry } from "@/lib/data";
import { useCatalogue } from "@/lib/data-context";
import { fmt } from "@/lib/format";
import { localName, t } from "@/lib/i18n";
import { useUi } from "@/lib/store";

const ALL = "all";
const cropOf = (f: FarmEntry) => f.crop ?? "wheat";
const KIND_ORDER = { pilot: 0, demo: 1, user: 2 } as const;
const CROP_ORDER = ["wheat", "cotton", "maize", "rice"]; // configs/crops.yaml
const cropRank = (c: string) => (CROP_ORDER.includes(c) ? CROP_ORDER.indexOf(c) : CROP_ORDER.length);

export default function FarmPanel() {
  const { farms, farm, refreshFarms } = useCatalogue();
  const { lang, setFarmId, setSheet } = useUi();
  const ur = lang === "ur";
  const [crop, setCrop] = useState(ALL);
  const [province, setProvince] = useState(ALL);
  const [district, setDistrict] = useState(ALL);
  const [asking, setAsking] = useState<string | null>(null);
  const [removing, setRemoving] = useState(false);
  const [removeErr, setRemoveErr] = useState<string | null>(null);

  const crops = useMemo(() => [...new Set(farms.map(cropOf))].sort((a, b) => cropRank(a) - cropRank(b) || a.localeCompare(b)), [farms]);
  const provinces = useMemo(() => [...new Set(farms.map((f) => f.province))].sort(), [farms]);
  const districts = useMemo(() => [...new Set(farms.filter((f) => province === ALL || f.province === province).map((f) => f.district))].sort(), [farms, province]);
  const shown = farms
    .filter((f) => (crop === ALL || cropOf(f) === crop) && (province === ALL || f.province === province) && (district === ALL || f.district === district))
    .sort((a, b) => a.province.localeCompare(b.province) || a.district.localeCompare(b.district) || KIND_ORDER[a.kind] - KIND_ORDER[b.kind] || cropRank(cropOf(a)) - cropRank(cropOf(b)) || a.name.localeCompare(b.name));
  const byArea = new Map<string, FarmEntry[]>();
  for (const f of shown) byArea.set(`${f.province}|${f.district}`, [...(byArea.get(`${f.province}|${f.district}`) ?? []), f]);
  const groups = [...byArea.entries()];
  const count = (pred: (f: FarmEntry) => boolean) => farms.filter(pred).length;
  const districtName = (f: FarmEntry) => (ur && f.district_ur ? f.district_ur : localName(f.district, lang));

  const remove = async (f: FarmEntry) => {
    setRemoving(true);
    setRemoveErr(null);
    try {
      await removeFarm(f.id);
      setAsking(null);
      if (f.id === farm.id) setFarmId(farms.find((x) => x.id !== f.id)?.id ?? "");
      await refreshFarms();
    } catch (e) {
      setRemoveErr(e instanceof Error ? e.message : String(e));
    } finally {
      setRemoving(false);
    }
  };
  const badge = (f: FarmEntry) =>
    f.running ? "bg-water-soft text-water-text" : f.status === "ready" ? "bg-badge-ok-bg text-badge-ok-text" : "bg-badge-warn-bg text-badge-warn-text";

  return (
    <div className="flex flex-col gap-5" data-shot="farm-panel">
      {/* the filters: crop, then area (province, district) */}
      <div className="flex flex-col gap-3">
        <span className={`text-label font-semibold text-ink ${ur ? "urdu" : ""}`}>{t("filter_crop", lang)}</span>
        <Segmented<string>
          label={t("filter_crop", lang)}
          value={crop}
          onChange={setCrop}
          size="sm"
          options={[ALL, ...crops].map((c) => ({
            value: c,
            label: `${c === ALL ? t("filter_all", lang) : localName(c, lang)} ${count((f) => c === ALL || cropOf(f) === c)}`,
            urdu: ur,
            shot: `filter-crop-${c}`,
          }))}
        />
        <span className={`mt-1 text-label font-semibold text-ink ${ur ? "urdu" : ""}`}>{t("filter_area", lang)}</span>
        <div className="flex flex-wrap items-center gap-3">
          {/* four provinces since the KP and Balochistan farms: the control scrolls sideways where it does not fit */}
          <div className="no-scrollbar max-w-full overflow-x-auto">
          <Segmented<string>
            label={t("filter_area", lang)}
            value={province}
            onChange={(p) => {
              setProvince(p);
              setDistrict(ALL);
            }}
            size="sm"
            options={[ALL, ...provinces].map((p) => ({ value: p, label: p === ALL ? t("filter_all", lang) : localName(p, lang), urdu: ur, shot: `filter-province-${p}` }))}
          />
          </div>
          <select
            value={district}
            onChange={(e) => setDistrict(e.target.value)}
            aria-label={t("filter_all_districts", lang)}
            data-shot="filter-district"
            className={`h-8 min-w-40 rounded-control bg-fill px-3 text-label text-ink ${ur ? "urdu" : ""}`}
          >
            <option value={ALL}>{t("filter_all_districts", lang)}</option>
            {districts.map((d) => (
              <option key={d} value={d}>
                {localName(d, lang)}
              </option>
            ))}
          </select>
        </div>
        <p className={`text-caption text-muted ${ur ? "urdu" : ""}`} role="status">
          {t("filter_count", lang, { n: shown.length, total: farms.length })}
        </p>
      </div>

      {/* the farms, grouped by district */}
      <div className="-mx-3 flex flex-col">
        {groups.map(([key, list]) => (
          <section key={key} aria-label={`${districtName(list[0])}, ${localName(list[0].province, lang)}`}>
            <h3 className={`px-3 pb-1 pt-3 text-caption font-semibold text-muted ${ur ? "urdu" : ""}`}>
              {districtName(list[0])}, {localName(list[0].province, lang)}
            </h3>
            {list.map((f) => {
              const on = f.id === farm.id;
              const removable = isLive && f.kind === "user";
              return (
                <div key={f.id} className={`flex items-center rounded-chip transition-colors hover:bg-fill ${on ? "bg-fill" : ""}`}>
                  <button
                    type="button"
                    aria-current={on}
                    data-shot="farm-row"
                    onClick={() => {
                      setFarmId(f.id);
                      setSheet(null);
                    }}
                    className="flex min-w-0 flex-1 items-center justify-between gap-3 px-3 py-2 text-start max-md:flex-col max-md:items-start max-md:gap-2"
                  >
                    <span className="min-w-0 max-md:w-full">
                      <span className={`block truncate text-label font-semibold text-ink ${ur ? "urdu" : ""}`}>{farmName(f, lang)}</span>
                      {/* a demonstration farm is simulated, and the list says so (QA of 25 Dec 2026) */}
                      <span className={`block text-caption text-muted ${ur ? "urdu" : ""}`}>{t(f.kind === "demo" ? (f.survey?.season ? "farm_line_survey" : "farm_line_sim") : "farm_line", lang, { district: districtName(f), acres: fmt.one(f.acres) })}</span>
                    </span>
                    {asking !== f.id && (
                      <span className="flex shrink-0 items-center gap-2">
                        <span className={`rounded-pill bg-fill px-2 py-0.5 text-caption text-ink ring-1 ring-hairline ring-inset ${ur ? "urdu leading-none" : ""}`}>{localName(cropOf(f), lang)}</span>
                        <span className={`rounded-pill px-2 py-0.5 text-caption ${badge(f)} ${ur ? "urdu leading-none" : ""}`}>{statusLabel(f, lang)}</span>
                      </span>
                    )}
                  </button>
                  {removable &&
                    (asking === f.id ? (
                      <span className="flex shrink-0 items-center gap-1 pe-2">
                        <button
                          type="button"
                          data-shot="remove-confirm"
                          disabled={removing}
                          onClick={() => remove(f)}
                          className="h-7 rounded-pill bg-ink px-3 text-caption font-semibold text-page transition-opacity hover:opacity-90 disabled:opacity-40"
                        >
                          <span className={ur ? "urdu leading-none" : ""}>{t("farm_remove_yes", lang)}</span>
                        </button>
                        <button type="button" onClick={() => setAsking(null)} className="h-7 rounded-pill px-3 text-caption text-ink transition-colors hover:bg-hairline">
                          <span className={ur ? "urdu leading-none" : ""}>{t("farm_remove_no", lang)}</span>
                        </button>
                      </span>
                    ) : (
                      <button
                        type="button"
                        data-shot="remove-farm"
                        aria-label={t("farm_remove", lang, { name: farmName(f, lang) })}
                        title={t("farm_remove", lang, { name: farmName(f, lang) })}
                        onClick={() => {
                          setRemoveErr(null);
                          setAsking(f.id);
                        }}
                        className="me-2 grid size-7 shrink-0 place-items-center rounded-control text-muted transition-colors hover:bg-hairline hover:text-ink"
                      >
                        <Trash2 size={14} strokeWidth={2} aria-hidden />
                      </button>
                    ))}
                </div>
              );
            })}
          </section>
        ))}
        {!groups.length && (
          <div className="flex flex-col items-start gap-3 px-3 py-6">
            <p className={`text-label text-muted ${ur ? "urdu" : ""}`}>{t("filter_none", lang)}</p>
            <button
              type="button"
              onClick={() => {
                setCrop(ALL);
                setProvince(ALL);
                setDistrict(ALL);
              }}
              className="h-9 rounded-pill bg-fill px-4 text-label text-ink transition-colors hover:bg-hairline"
            >
              <span className={ur ? "urdu leading-none" : ""}>{t("filter_clear", lang)}</span>
            </button>
          </div>
        )}
      </div>
      {removeErr && <p className={`text-caption text-ink ${ur ? "urdu" : ""}`}>{removeErr}</p>}
      {isLive && (
        <button
          type="button"
          data-shot="add-farm"
          onClick={() => setSheet("add-farm")}
          className="flex h-9 w-full items-center justify-center gap-2 rounded-pill bg-fill text-label font-semibold text-ink transition-colors hover:bg-hairline"
        >
          <Plus size={14} strokeWidth={2.5} />
          <span className={ur ? "urdu leading-none" : ""}>{t("add_farm", lang)}</span>
        </button>
      )}
    </div>
  );
}
