"use client";

// Accuracy: can these numbers be trusted? Calibration in the districts the model never saw (interval coverage
// against the 90 % target); forecast skill by model variant with the deployed model highlighted; value per acre across
// each assumption's range, each row naming the assumption's value and the range tested; data freshness, with the full
// results table in a sheet.
import { scaleBand, scaleLinear } from "d3-scale";
import { useRef, useState } from "react";
import { ChartFrame, ChartMenu, Label, Tip, TipRow, barRight, useBox } from "../charts/kit";
import { isFieldOutlineFarm } from "../FarmFacts";
import { Term } from "../ui/Overlay";
import { CSSV } from "@/lib/colors";
import { cropId, cropWords } from "@/lib/crop";
import { assumption, useData } from "@/lib/data-context";
import { dateYear, fmt, timeLabel } from "@/lib/format";
import { AGE_TONE, beforeLabel, dataAge } from "@/lib/freshness";
import { VARIANT_NAME, localName, rtl, t } from "@/lib/i18n";
import { useUi } from "@/lib/store";

const TARGETS = ["ssm", "ndmi", "dr"] as const;

export default function Accuracy() {
  const { snap } = useData();
  return (
    // two rows sharing the window's height equally, each at least as tall as its content, so a short window scrolls the
    // tab rather than squeezing it (DESIGN.md, Layout). Under 1024 px the rows dissolve into one column: calibration,
    // skill, value across assumptions (or this farm's inputs), data freshness
    <div className="flex flex-col gap-y-8 lg:min-h-(--tab-h)">
      <div className="grid grid-cols-12 gap-x-6 lg:flex-[1_1_0px] max-lg:contents">
        <div className="col-span-7 lg:min-h-56 max-lg:h-60">
          <Calibration />
        </div>
        <div className="col-span-5 lg:min-h-56 max-lg:h-80">
          <Skill />
        </div>
      </div>
      <div className="grid grid-cols-12 gap-x-6 lg:flex-[1_1_0px] max-lg:contents">
        <div className={`col-span-7 ${snap.sensitivity.length ? "lg:min-h-60 max-lg:h-[34rem]" : ""}`}>{snap.sensitivity.length ? <ValueAcross /> : <FarmInputs />}</div>
        <div className="col-span-5">
          <Freshness />
        </div>
      </div>
    </div>
  );
}

function Calibration() {
  const { snap } = useData();
  const { lang } = useUi();
  const ur = lang === "ur";
  const [box, { w, h }] = useBox<HTMLDivElement>();
  const svg = useRef<SVGSVGElement | null>(null);
  const [hi, setHi] = useState<{ t: string; d: string | null } | null>(null);
  const model = snap.model;
  const narrow = w > 0 && w < 480; // a phone: shorter label column, labels at label size
  const m = { l: narrow ? 120 : 168, r: narrow ? 24 : 56, t: 34, b: 24 };
  const x = scaleLinear().domain([0.8, 1]).range([m.l, Math.max(m.l + 10, w - m.r)]);
  const y = scaleBand<string>().domain([...TARGETS]).range([m.t, Math.max(m.t + 10, h - m.b)]).padding(0.3);
  const districts = model.test_districts;
  const title = t("calib_title", lang);
  return (
    <ChartFrame
      title={
        <Term label={t("more_about", lang, { term: title })} about={t("calib_about", lang)}>
          {title}
        </Term>
      }
      className="h-full"
      menu={
        <ChartMenu
          title={title}
          name="calibration"
          svg={svg}
          table={{ columns: ["target", "both districts", ...districts], rows: TARGETS.map((k) => [t(`t_${k}`, lang), model.coverage[k].value, ...districts.map((d) => model.coverage_by_district[k][d].value)]) }}
        />
      }
    >
      <div ref={box} className="absolute inset-0">
        {w > 0 && (
          <svg ref={svg} width={w} height={h} role="img" aria-label={title} direction="ltr">
            {[0.8, 0.85, 0.95, 1].map((v) => (
              <text key={v} x={x(v)} y={h - 6} textAnchor="middle" className="fill-muted text-caption">
                {fmt.pct(v)}
              </text>
            ))}
            <line x1={x(0.9)} x2={x(0.9)} y1={m.t - 8} y2={h - m.b} stroke={CSSV.gold} strokeWidth={1.5} strokeDasharray="5 4" />
            <Label x={x(0.9)} y={m.t - 14} anchor="middle" tone="muted">
              {t("target_90", lang)}
            </Label>
            {TARGETS.map((k) => {
              const cy = (y(k) ?? 0) + y.bandwidth() / 2;
              const all = model.coverage[k].value;
              return (
                <g key={k}>
                  <line x1={m.l} x2={w - m.r} y1={cy} y2={cy} stroke={CSSV.hairline} />
                  <text x={ur ? m.l - 16 : 0} y={cy + 5} textAnchor={ur ? "end" : "start"} className={`fill-ink ${narrow ? "text-label" : "text-body"} ${ur ? "urdu" : ""}`} fontWeight={600}>
                    {rtl(t(`t_${k}`, lang))}
                  </text>
                  {districts.map((d) => {
                    const v = model.coverage_by_district[k][d].value;
                    return (
                      <circle key={d} cx={x(v)} cy={cy} r={5} fill={CSSV.neutral} stroke={CSSV.page} strokeWidth={2} onPointerEnter={() => setHi({ t: k, d })} onPointerLeave={() => setHi(null)} />
                    );
                  })}
                  <circle cx={x(all)} cy={cy} r={8} fill={CSSV.water} stroke={CSSV.page} strokeWidth={2} onPointerEnter={() => setHi({ t: k, d: null })} onPointerLeave={() => setHi(null)} />
                  <Label x={x(all)} y={cy - 14} anchor="middle" tone="ink" weight={600} size="label">
                    {fmt.pct(all)}
                  </Label>
                </g>
              );
            })}
          </svg>
        )}
        <Tip show={hi != null} x={hi ? x(hi.d ? model.coverage_by_district[hi.t][hi.d].value : model.coverage[hi.t].value) : 0} y={hi ? (y(hi.t) ?? 0) + y.bandwidth() : 0} w={w}>
          {hi && (
            <>
              <div className="mb-1 font-semibold text-ink">{t(`t_${hi.t}` as "t_ssm", lang)}</div>
              <TipRow color={CSSV.water} label={t("all_districts", lang)} value={fmt.pct(model.coverage[hi.t].value, 1)} />
              {districts.map((d) => (
                <TipRow key={d} color={CSSV.neutral} label={localName(d, lang)} value={fmt.pct(model.coverage_by_district[hi.t][d].value, 1)} />
              ))}
            </>
          )}
        </Tip>
      </div>
    </ChartFrame>
  );
}

function Skill() {
  const { snap } = useData();
  const { lang } = useUi();
  const [box, { w, h }] = useBox<HTMLDivElement>();
  const svg = useRef<SVGSVGElement | null>(null);
  const rows = Object.entries(snap.model.ablation)
    .filter(([, v]) => v.ssm_skill)
    .map(([k, v]) => ({ k, v: v.ssm_skill.value }));
  // a phone: each model's name above its bar, so the bars get the full width
  const narrow = w > 0 && w < 480;
  const m = { l: narrow ? 0 : 190, r: 104, t: narrow ? 20 : 6, b: 6 };
  const x = scaleLinear().domain([0, Math.max(...rows.map((r) => r.v)) * 1.05]).range([m.l, Math.max(m.l + 10, w - m.r)]);
  const y = scaleBand<string>().domain(rows.map((r) => r.k)).range([m.t, Math.max(m.t + 10, h - m.b)]).padding(narrow ? 0.2 : 0.38);
  const barY = (cy: number) => (narrow ? cy + 2 : cy - 8);
  const barH = narrow ? 12 : 16;
  const title = t("skill_title", lang);
  const ab = snap.model.ablation;
  const ur = lang === "ur";
  // QA 13: the clay row is the Clay foundation model's features (not clay soil), and the no-forecast row ties on the
  // surface but loses in the root zone; both are said under the chart, from the snapshot's own figures
  const notes = [
    t("skill_in_use", lang, { v: fmt.two(snap.model.ssm_skill.value) }),
    ab.pi_fusion_clay ? t("skill_clay_note", lang) : null,
    ab.pi_fusion_noforecast?.dr_rmse && ab.pi_fusion?.dr_rmse
      ? t("skill_forecast_note", lang, { a: fmt.one(ab.pi_fusion_noforecast.dr_rmse.value), b: fmt.one(ab.pi_fusion.dr_rmse.value) })
      : null,
  ].filter(Boolean) as string[];
  return (
    <ChartFrame
      title={
        <Term label={t("more_about", lang, { term: title })} about={t("skill_about", lang)}>
          {title}
        </Term>
      }
      className="h-full"
      menu={<ChartMenu title={title} name="forecast-skill" svg={svg} table={{ columns: ["model", "surface-moisture skill"], rows: rows.map((r) => [VARIANT_NAME[r.k]?.[lang] ?? r.k, r.v]) }} />}
      footer={
        <div className={`mt-2 flex flex-col gap-1 text-caption text-muted ${ur ? "urdu" : ""}`}>
          {notes.map((n) => (
            <p key={n}>{n}</p>
          ))}
        </div>
      }
    >
      <div ref={box} className="absolute inset-0">
        {w > 0 && (
          <svg ref={svg} width={w} height={h} role="img" aria-label={title} direction="ltr">
            {rows.map((r) => {
              const on = r.k === "pi_fusion";
              const cy = (y(r.k) ?? 0) + y.bandwidth() / 2;
              return (
                <g key={r.k}>
                  <text
                    x={lang === "ur" ? (narrow ? w : m.l - 12) : 0}
                    y={narrow ? cy - 6 : cy + 4}
                    textAnchor={lang === "ur" ? "end" : "start"}
                    className={`text-label ${on ? "fill-ink" : "fill-muted"}`}
                    fontWeight={on ? 600 : 400}
                  >
                    {rtl(VARIANT_NAME[r.k]?.[lang] ?? r.k)}
                  </text>
                  <path d={barRight(m.l, barY(cy), Math.max(2, x(r.v) - m.l), barH)} fill={on ? CSSV.water : CSSV.neutral} />
                  <Label x={x(r.v) + 8} y={barY(cy) + barH / 2 + 4} tone={on ? "ink" : "muted"} weight={on ? 600 : 400}>
                    {fmt.two(r.v)}
                  </Label>
                  {on && (
                    <Label x={x(r.v) + 44} y={barY(cy) + barH / 2 + 4} tone="ink" weight={600}>
                      {t("deployed", lang)}
                    </Label>
                  )}
                </g>
              );
            })}
          </svg>
        )}
      </div>
    </ChartFrame>
  );
}

function ValueAcross() {
  const { snap, assumptions } = useData();
  const { lang } = useUi();
  const [box, { w, h }] = useBox<HTMLDivElement>();
  const svg = useRef<SVGSVGElement | null>(null);
  const [hi, setHi] = useState<number | null>(null);
  const rows = [...snap.sensitivity].sort((a, b) => Math.abs(b.high.value - b.low.value) - Math.abs(a.high.value - a.low.value));
  // a phone: each assumption's two lines above its range, so the ranges get the full width
  const narrow = w > 0 && w < 480;
  const m = { l: narrow ? 1 : 232, r: 70, t: 22, b: 6 };
  const max = Math.max(...rows.flatMap((r) => [r.low.value, r.high.value]));
  const x = scaleLinear().domain([0, max * 1.04]).range([m.l, Math.max(m.l + 10, w - m.r)]);
  const y = scaleBand<number>().domain(rows.map((_, i) => i)).range([m.t, Math.max(m.t + 10, h - m.b)]).padding(narrow ? 0.08 : 0.2);
  // where a row's words start: on a phone just clear of the zero line, which then runs down the left edge
  const lx = lang === "ur" ? (narrow ? w : m.l - 16) : narrow ? 12 : 0;
  const ly = (cy: number) => (narrow ? cy - 20 : cy - 3); // the assumption's name; its value and range one line below
  const by = (cy: number) => (narrow ? cy + 14 : cy); // the range's middle
  const title = t("tornado_title", lang);
  return (
    <ChartFrame
      title={title}
      className="h-full"
      menu={
        <ChartMenu
          title={title}
          name="value-across-assumptions"
          svg={svg}
          table={{ columns: ["assumption", "low setting", "high setting", "value at low (Rs/acre)", "value at high (Rs/acre)"], rows: rows.map((r) => [r.label[lang], r.low_value, r.high_value, r.low.value, r.high.value]) }}
        />
      }
    >
      <div ref={box} className="absolute inset-0">
        {w > 0 && (
          <svg ref={svg} width={w} height={h} role="img" aria-label={title} direction="ltr">
            <line x1={x(0)} x2={x(0)} y1={m.t - 6} y2={h - m.b} stroke={CSSV.muted} strokeWidth={1} />
            <Label x={narrow ? x(0) + 4 : x(0)} y={m.t - 10} anchor={narrow ? "start" : "middle"}>
              Rs 0
            </Label>
            {rows.map((r, i) => {
              const a = Math.min(r.low.value, r.high.value);
              const b = Math.max(r.low.value, r.high.value);
              const cy = (y(i) ?? 0) + y.bandwidth() / 2;
              return (
                <g key={r.assumption} onPointerEnter={() => setHi(i)} onPointerLeave={() => setHi(null)}>
                  {/* each row is also the assumption itself: its value in the replay and the range tested */}
                  <text x={lx} y={ly(cy)} textAnchor={lang === "ur" ? "end" : "start"} className="fill-ink text-label">
                    {rtl(r.label[lang])}
                  </text>
                  <text x={lx} y={ly(cy) + 16} textAnchor={lang === "ur" ? "end" : "start"} className="fill-muted text-caption">
                    {rtl(t("assumption_line", lang, { v: assumption(assumptions, r.assumption) ?? "…", lo: r.low_value, hi: r.high_value }))}
                  </text>
                  <rect x={x(a)} y={by(cy) - 4} width={Math.max(2, x(b) - x(a))} height={8} rx={4} fill={CSSV.water} opacity={0.32} />
                  <circle cx={x(r.low.value)} cy={by(cy)} r={4.5} fill={CSSV.water} stroke={CSSV.page} strokeWidth={2} />
                  <circle cx={x(r.high.value)} cy={by(cy)} r={4.5} fill={CSSV.water} stroke={CSSV.page} strokeWidth={2} />
                  <Label x={x(b) + 10} y={by(cy) + 4} tone="ink" weight={600}>
                    {fmt.pkr(b)}
                  </Label>
                </g>
              );
            })}
          </svg>
        )}
        <Tip show={hi != null} x={hi != null ? x(Math.max(rows[hi].low.value, rows[hi].high.value)) : 0} y={hi != null ? (y(hi) ?? 0) + y.bandwidth() : 0} w={w}>
          {hi != null && (
            <>
              <div className="mb-1 font-semibold text-ink">{rows[hi].label[lang]}</div>
              <TipRow label={`${t("low", lang)} ${rows[hi].low_value}`} value={fmt.pkr(rows[hi].low.value)} />
              <TipRow label={`${t("high", lang)} ${rows[hi].high_value}`} value={fmt.pkr(rows[hi].high.value)} />
            </>
          )}
        </Tip>
      </div>
    </ChartFrame>
  );
}

function Freshness() {
  const { snap } = useData();
  const { lang, setSheet } = useUi();
  const ur = lang === "ur";
  const age = dataAge(snap);
  const rows: [string, string, string][] = [
    [t("s1_pass", lang), snap.sar.date ? dateYear(snap.sar.date, lang) : "–", beforeLabel(snap.sar.date, snap.farm.t0, lang)],
    [t("s2_view", lang), snap.imagery?.date ? dateYear(snap.imagery.date, lang) : "–", beforeLabel(snap.imagery?.date, snap.farm.t0, lang)],
    [t("forecast_issued", lang), `${dateYear(snap.farm.issued, lang)}, ${timeLabel(snap.farm.issued)}`, ""],
  ];
  return (
    <section aria-label={t("freshness_title", lang)}>
      <h3 className={`text-title ${ur ? "urdu" : ""}`}>{t("freshness_title", lang)}</h3>
      <dl className="mt-3 flex flex-col">
        {rows.map(([label, value, before], i) => (
          <div key={label} className="flex items-center justify-between gap-4 border-b border-hairline py-3 last:border-b-0">
            <dt className={`text-label text-muted ${ur ? "urdu" : ""}`}>{label}</dt>
            <dd className="flex items-center gap-2 text-end text-label font-semibold text-ink">
              {i === 1 && <span className={`size-2 shrink-0 rounded-pill ${AGE_TONE[age.tone]}`} aria-hidden />}
              <span>
                {value}
                {before && <span className={`block text-caption font-normal text-muted ${ur ? "urdu" : ""}`}>{before}</span>}
              </span>
            </dd>
          </div>
        ))}
      </dl>
      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" onClick={() => setSheet("results")} className="h-9 rounded-pill bg-ink px-4 text-label font-semibold text-page transition-opacity hover:opacity-90">
          <span className={ur ? "urdu leading-none" : ""}>{t("all_results", lang)}</span>
        </button>
        <button type="button" data-shot="open-about" onClick={() => setSheet("about")} className="h-9 rounded-pill bg-fill px-4 text-label font-semibold text-ink transition-colors hover:bg-hairline">
          <span className={ur ? "urdu leading-none" : ""}>{t("about_button", lang)}</span>
        </button>
        <button type="button" data-shot="open-report" onClick={() => setSheet("report")} className="h-9 rounded-pill bg-fill px-4 text-label font-semibold text-ink transition-colors hover:bg-hairline">
          <span className={ur ? "urdu leading-none" : ""}>{t("report_button", lang)}</span>
        </button>
      </div>
    </section>
  );
}


/** A farm without assumption runs: what its numbers rest on that is its own (its satellite record, its crop map). */
function FarmInputs() {
  const { snap } = useData();
  const { lang } = useUi();
  const ur = lang === "ur";
  const ph = snap.farm.phenology;
  const cw = cropWords(snap, lang);
  const id = cropId(snap);
  const wheat = id === "wheat";
  const share = ph?.crop_share ?? ph?.wheat_share;
  const unlike = ph?.crop_like === false || ph?.wheat_like === false;
  const rows: [string, string][] = [
    [t("f_patches", lang), t("f_patches_v", lang, { n: snap.patches.length, acres: fmt.one(snap.farm.acres) })],
    [t("f_units", lang), String(snap.units.length)],
    ...(ph
      ? ([
          [t(id === "rice" ? "f_transplant" : "f_emergence", lang), dateYear(ph.emergence_date, lang)],
          [t(wheat || id === "rice" ? "f_peak" : "f_peak_green", lang), dateYear(ph.peak_date, lang)],
          [t("f_maturity", lang), dateYear(ph.maturity_date, lang)],
          ...(share != null ? ([[t("f_wheat", lang, cw), fmt.pct(share, 0)]] as [string, string][]) : []),
        ] as [string, string][])
      : []),
  ];
  return (
    <section className="flex h-full flex-col" aria-label={t("f_title", lang)}>
      <h3 className={`text-title ${ur ? "urdu" : ""}`}>{t("f_title", lang)}</h3>
      <p className={`mt-2 text-label text-muted ${ur ? "urdu" : ""}`}>{t(ph && !ph.reliable ? (wheat ? "f_lead_fallback" : "f_lead_fallback_crop") : wheat ? "f_lead" : "f_lead_kharif", lang, cw)}</p>
      <dl className="mt-3 flex flex-col">
        {rows.map(([k, v]) => (
          <div key={k} className="flex items-center justify-between gap-4 border-b border-hairline py-3 last:border-b-0">
            <dt className={`text-label text-muted ${ur ? "urdu" : ""}`}>{k}</dt>
            <dd className="text-label font-semibold text-ink tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>
      {unlike && <p className={`mt-3 rounded-chip bg-badge-warn-bg px-3 py-2 text-label text-badge-warn-text ${ur ? "urdu" : ""}`}>{t(wheat ? "f_not_wheat" : "f_not_crop", lang, cw)}</p>}
      {snap.farm.outside && <p className={`mt-3 rounded-chip bg-badge-warn-bg px-3 py-2 text-label text-badge-warn-text ${ur ? "urdu" : ""}`}>{t("outside_about", lang)}</p>}
      {/* a farm on real field outlines (and the outside ones) is not "placed on the crop inside a data site" */}
      {snap.farm.note && (
        <p className={`mt-3 text-caption text-muted ${ur ? "urdu" : ""}`}>
          {snap.farm.kind === "demo"
            ? snap.farm.survey?.season
              ? t("f_note_survey", lang, cw)
              : isFieldOutlineFarm(snap)
                ? t("sim_about_fields", lang)
                : t("f_note_demo", lang, cw)
            : t("f_note_user", lang, cw)}
        </p>
      )}
    </section>
  );
}
