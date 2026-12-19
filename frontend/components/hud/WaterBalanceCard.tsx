"use client";

import Card from "./Card";
import { ZONE_COLORS } from "@/lib/colors";
import { dayLabel } from "@/lib/format";
import type { Lang, Scenario, Snapshot } from "@/lib/types";

const W = 340;
const H = 190;
const PAD = { l: 34, r: 56, t: 18, b: 58 };

export default function WaterBalanceCard({
  snap,
  lead,
  scenario,
  lang,
}: {
  snap: Snapshot;
  lead: number;
  scenario: Scenario;
  lang: Lang;
}) {
  const zones = snap.zones.features.map((f) => ({ id: String(f.properties?.zone_id), label: String(f.properties?.label) }));
  const dr0 = (zid: string) => {
    const ps = snap.patches.filter((p) => p.zone === zid);
    return ps.length ? ps.reduce((a, p) => a + p.dr0, 0) / ps.length : NaN;
  };
  const series = zones
    .map((z, i) => {
      const s = snap.scenarios.zones[z.id];
      if (!s?.no_irrigation) return null;
      const start = dr0(z.id);
      return {
        ...z,
        color: ZONE_COLORS[i % ZONE_COLORS.length],
        raw: s.raw_mm,
        none: [start, ...s.no_irrigation.median_mm],
        lo: [start, ...s.no_irrigation.p05_mm],
        hi: [start, ...s.no_irrigation.p95_mm],
        pres: s.prescription ? [start, ...s.prescription.median_mm] : null,
      };
    })
    .filter(Boolean) as {
    id: string;
    label: string;
    color: string;
    raw: number;
    none: number[];
    lo: number[];
    hi: number[];
    pres: number[] | null;
  }[];
  const n = snap.field.lead_dates.length + 1;
  const ymax = Math.max(10, ...series.flatMap((s) => [...s.hi, s.raw * 1.15]));
  const x = (i: number) => PAD.l + (i / (n - 1)) * (W - PAD.l - PAD.r);
  const y = (v: number) => PAD.t + (1 - v / ymax) * (H - PAD.t - PAD.b - 28);
  const path = (vals: number[]) => vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const band = (lo: number[], hi: number[]) =>
    `${path(hi)} ${lo
      .map((v, i) => [i, v] as const)
      .reverse()
      .map(([i, v]) => `L${x(i).toFixed(1)},${y(v).toFixed(1)}`)
      .join(" ")} Z`;
  const et0 = snap.weather.et0_mm ?? [];
  const rain = snap.weather.rain_mm ?? [];
  const barMax = Math.max(6, ...et0, ...rain);
  const barBase = H - PAD.b + 26;
  const bar = (v: number) => (v / barMax) * 22;
  const ticks = [0, Math.round(ymax / 2), Math.round(ymax)];
  // direct labels at line ends, spread so they never overlap (12 px apart)
  const labelY: Record<string, number> = {};
  [...series]
    .sort((a, b) => y(a.none[n - 1]) - y(b.none[n - 1]))
    .forEach((s, i, arr) => {
      const want = y(s.none[n - 1]);
      const prev = i ? labelY[arr[i - 1].id] : -Infinity;
      labelY[s.id] = Math.max(want, prev + 12);
    });

  return (
    <Card
      title={lang === "ur" ? "پانی کا توازن (FAO-56)" : "ETc water balance"}
      subtitle={
        lang === "ur"
          ? "جڑوں میں پانی کی کمی، ہر حصے کے لیے · نقطے دار لکیر = دباؤ کی حد"
          : "root-zone depletion per zone · solid = no irrigation (5–95 % band) · dashed = following EvenField · dotted = RAW"
      }
    >
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="depletion forecast per zone">
        {ticks.map((tv) => (
          <g key={tv}>
            <line x1={PAD.l} x2={W - PAD.r} y1={y(tv)} y2={y(tv)} stroke="#303030" strokeWidth={0.6} />
            <text x={PAD.l - 6} y={y(tv) + 3} textAnchor="end" fontSize={9} fill="#9c9c9c">
              {tv}
            </text>
          </g>
        ))}
        <text x={4} y={10} fontSize={8.5} fill="#9c9c9c">
          depletion (mm)
        </text>
        <line x1={x(lead)} x2={x(lead)} y1={PAD.t} y2={H - PAD.b + 26} stroke="#efefef" strokeOpacity={0.35} strokeDasharray="2 3" />
        {series.map((s) => (
          <g key={s.id}>
            <path d={band(s.lo, s.hi)} fill={s.color} fillOpacity={scenario === "no_irrigation" ? 0.13 : 0.06} />
            <line x1={PAD.l} x2={W - PAD.r} y1={y(s.raw)} y2={y(s.raw)} stroke={s.color} strokeWidth={0.8} strokeDasharray="1.5 2.5" />
            <path d={path(s.none)} fill="none" stroke={s.color} strokeWidth={scenario === "no_irrigation" ? 2 : 1.2} strokeOpacity={scenario === "no_irrigation" ? 1 : 0.55} />
            {s.pres && (
              <path d={path(s.pres)} fill="none" stroke={s.color} strokeWidth={scenario === "prescription" ? 2 : 1.2} strokeDasharray="5 3" />
            )}
            <circle cx={x(lead)} cy={y((scenario === "prescription" && s.pres ? s.pres : s.none)[lead])} r={3.2} fill={s.color} stroke="#0b0b0b" strokeWidth={1.2} />
            <text x={W - PAD.r + 4} y={labelY[s.id] + 3} fontSize={9.5} fill={s.color}>
              {lang === "ur" ? `حصہ ${s.label}` : `zone ${s.label}`}
            </text>
          </g>
        ))}
        {et0.map((v, i) => (
          <rect key={`e${i}`} x={x(i + 1) - 5} y={barBase - bar(v)} width={4.5} height={bar(v)} fill="#d28e05" />
        ))}
        {rain.map((v, i) => (
          <rect key={`r${i}`} x={x(i + 1) + 0.5} y={barBase - bar(v)} width={4.5} height={bar(v)} fill="#338ced" />
        ))}
        <line x1={PAD.l} x2={W - PAD.r} y1={barBase} y2={barBase} stroke="#474747" strokeWidth={0.6} />
        {[snap.field.t0, ...snap.field.lead_dates].map((d, i) => (
          <text key={d} x={x(i)} y={H - 6} textAnchor="middle" fontSize={8.5} fill={i === lead ? "#efefef" : "#9c9c9c"}>
            {i === 0 ? (lang === "ur" ? "آج" : "today") : dayLabel(d, "en").split(" ")[1]}
          </text>
        ))}
      </svg>
      <p className="mt-1 text-[10.5px] text-ink2">
        <span style={{ color: "#d28e05" }}>■</span> ET₀ &nbsp;<span style={{ color: "#338ced" }}>■</span> rain (mm/day) · {snap.weather.source ?? ""}
      </p>
    </Card>
  );
}
