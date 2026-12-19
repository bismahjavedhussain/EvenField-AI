"use client";

import Card from "./Card";
import { fmt } from "@/lib/format";
import type { Lang, Scenario, Snapshot } from "@/lib/types";

function Meter({ label, value, nominal = 0.9 }: { label: string; value?: number; nominal?: number }) {
  const v = value ?? NaN;
  const ok = Number.isFinite(v) && Math.abs(v - nominal) <= 0.05;
  return (
    <div>
      <div className="flex items-baseline justify-between text-[11px]">
        <span className="text-ink2">{label}</span>
        <span className={`tabular font-semibold ${ok ? "text-ink" : "text-stress-high"}`}>{Number.isFinite(v) ? fmt.pct(v) : "–"}</span>
      </div>
      <div className="relative mt-1 h-1.5 rounded-full bg-surface">
        <div className="absolute inset-y-0 left-0 rounded-full bg-accent/80" style={{ width: `${Number.isFinite(v) ? 100 * v : 0}%` }} />
        <div className="absolute -top-0.5 h-2.5 w-px bg-ink" style={{ left: `${100 * nominal}%` }} />
      </div>
    </div>
  );
}

export default function ConfidenceCard({ snap, lead, scenario, lang }: { snap: Snapshot; lead: number; scenario: Scenario; lang: Lang }) {
  const m = snap.model;
  const cov = m.cross_conformal_coverage90 ?? m.coverage90 ?? {};
  const zid = String(snap.zones.features[0]?.properties?.zone_id ?? "");
  const z = snap.scenarios.zones[zid];
  const band = z?.[scenario] ?? z?.no_irrigation;
  const ur = lang === "ur";
  return (
    <Card
      title={ur ? "قابلِ اعتماد حدود" : "Calibrated confidence"}
      subtitle={
        ur
          ? "نئے اضلاع میں جانچ: 90 فیصد حدود کتنی بار درست نکلیں"
          : `conformalised 90 % intervals, empirical coverage in never-seen districts (${m.test_districts.join(", ")})`
      }
    >
      <div className="space-y-2.5">
        <Meter label={ur ? "سطحی نمی (SSM)" : "S1 surface soil moisture"} value={cov.ssm} />
        <Meter label={ur ? "فصل میں پانی (NDMI)" : "S2 canopy water (NDMI residual)"} value={cov.ndmi} />
        <Meter label={ur ? "جڑوں میں پانی کی کمی" : "root-zone depletion"} value={cov.dr} />
      </div>
      <dl className="mt-3 grid grid-cols-3 gap-2 text-center tabular">
        <div className="rounded-lg bg-surface/70 p-2">
          <dt className="text-[10px] text-ink2">{ur ? "مہارت" : "SSM skill"}</dt>
          <dd className="text-[14px] font-semibold">{m.ssm_skill_vs_persistence !== undefined ? `+${m.ssm_skill_vs_persistence.toFixed(2)}` : "–"}</dd>
        </div>
        <div className="rounded-lg bg-surface/70 p-2">
          <dt className="text-[10px] text-ink2">{ur ? "توازن کی غلطی" : "water-balance gap"}</dt>
          <dd className="text-[14px] font-semibold">{m.water_balance_residual_mm !== undefined ? `${m.water_balance_residual_mm.toFixed(2)} mm` : "–"}</dd>
        </div>
        <div className="rounded-lg bg-surface/70 p-2">
          <dt className="text-[10px] text-ink2">{ur ? "حصہ A، اس دن" : "zone A, this day"}</dt>
          <dd className="text-[13px] font-semibold">
            {band && lead > 0 ? `${band.p05_mm[lead - 1].toFixed(0)}–${band.p95_mm[lead - 1].toFixed(0)} mm` : "–"}
          </dd>
        </div>
      </dl>
      <p className="mt-2 text-[10.5px] text-ink2">
        {m.name}
        {m.parameters ? ` · ${fmt.int(m.parameters)} parameters` : ""}
        {m.wcm ? ` · learned Water Cloud A ${m.wcm.A.toFixed(3)}, B ${m.wcm.B.toFixed(3)}` : ""}
      </p>
    </Card>
  );
}
