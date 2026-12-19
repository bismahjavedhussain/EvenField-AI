"use client";

import Card from "./Card";
import type { Lang, Snapshot } from "@/lib/types";

export default function SarCard({ snap, lead, lang }: { snap: Snapshot; lead: number; lang: Lang }) {
  const s = snap.sar;
  const tau = s.tau2 ?? NaN;
  const med = s.ssm_forecast_median ?? [];
  const lo = s.ssm_forecast_p05 ?? [];
  const hi = s.ssm_forecast_p95 ?? [];
  const W = 300;
  const H = 70;
  const n = med.length + 1;
  const x = (i: number) => 8 + (i / (n - 1)) * (W - 16);
  const y = (v: number) => 6 + (1 - Math.max(0, Math.min(v, 1))) * (H - 12);
  const series = [s.ssm ?? NaN, ...med];
  const line = series.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const bandTop = [s.ssm ?? 0, ...hi].map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const bandBottom = [s.ssm ?? 0, ...lo]
    .map((v, i) => [i, v] as const)
    .reverse()
    .map(([i, v]) => `L${x(i).toFixed(1)},${y(v).toFixed(1)}`)
    .join(" ");
  const ur = lang === "ur";
  return (
    <Card
      title={ur ? "ریڈار سے زمین کی نمی" : "SAR soil moisture · canopy penetration"}
      subtitle={
        ur
          ? "سینٹینل-1 سی بینڈ ریڈار · τ² = فصل کے پار مٹی تک پہنچنے والا سگنل"
          : `Sentinel-1 C-band · last pass ${s.date ?? "n/a"} · τ² = two-way canopy transmissivity (Water Cloud Model)`
      }
    >
      <div className="grid grid-cols-3 gap-3 tabular">
        <div>
          <p className="text-[10px] text-ink2">{ur ? "نمی (نسبتی)" : "relative SSM"}</p>
          <p className="text-[22px] font-semibold leading-tight">{Number.isFinite(s.ssm ?? NaN) ? (s.ssm as number).toFixed(2) : "–"}</p>
        </div>
        <div className="col-span-2">
          <p className="text-[10px] text-ink2">{ur ? "مٹی تک سگنل" : "signal reaching the soil (τ²)"}</p>
          <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-surface">
            <div className="h-full rounded-full bg-accent" style={{ width: `${Number.isFinite(tau) ? Math.round(100 * tau) : 0}%` }} />
          </div>
          <p className="mt-1 text-[11px] text-ink2">
            {Number.isFinite(tau) ? `${Math.round(100 * tau)} %` : "–"}{" "}
            {Number.isFinite(tau) && tau < 0.5 ? (ur ? "· گھنی فصل: ریڈار کم دیکھتا ہے" : "· dense canopy: SAR evidence down-weighted") : ""}
          </p>
        </div>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full" role="img" aria-label="surface soil moisture forecast">
        <path d={`${bandTop} ${bandBottom} Z`} fill="#9887ef" fillOpacity={0.16} />
        <path d={line} fill="none" stroke="#9887ef" strokeWidth={1.8} />
        <line x1={x(lead)} x2={x(lead)} y1={2} y2={H - 2} stroke="#efefef" strokeOpacity={0.35} strokeDasharray="2 3" />
      </svg>
      <p className="text-[10.5px] text-ink2">
        {ur ? "اگلے 7 دن: درمیانی اندازہ اور 90 فیصد حد" : "next 7 days: median and calibrated 5–95 % band of relative SSM (0 = dry, 1 = wet reference)"}
      </p>
    </Card>
  );
}
