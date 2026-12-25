// What the farm shows at one moment: each 40 m block's soil water used relative to its stress line, the units being
// watered, each unit's next watering and its chance of stress. Built from the snapshot (this week) or the season
// replay files (the season, and the compare view). The interface does no result arithmetic here: it picks values.
import { dateLabel, whenLong } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { ActionV2, Lang, SeasonPatches, SeasonSeries, SnapshotV2 } from "@/lib/types";

export interface Frame {
  key: string; // changes whenever the frame's content changes
  label: string; // the pane label in the compare view
  ratio: Float32Array; // soil water used ÷ stress line, by patch index
  depletion: (number | null)[] | null; // mm, when the frame has it
  raw: (number | null)[] | null; // the stress line in mm, when the frame has it
  irrigating: Set<string>; // unit ids watered at this moment
  next: Record<string, string | null>; // unit id -> its next watering, as display text
  probs: Record<string, number | null>; // unit id -> chance of stress (this week)
}

const DAY_MS = 86_400_000;
const overlapsDay = (a: ActionV2, iso: string) => {
  const d0 = Date.parse(`${iso}T00:00:00+05:00`);
  return Date.parse(a.start) < d0 + DAY_MS && Date.parse(a.end) > d0;
};

export const planLabel = (variant: string, policy: "B5" | "B2") => (variant === "diesel" ? policy : `${variant}.${policy}`);

export function weekFrame(snap: SnapshotV2, variant: string, policy: "B5" | "B2", day: number, lang: Lang): Frame {
  const plans = policy === "B5" ? snap.plans : snap.plans_usual;
  const p = plans[variant] ?? plans.diesel;
  const key = `${variant}:${policy}`;
  const iso = snap.farm.plan_days[day] ?? snap.farm.t0;
  const dayStart = Date.parse(`${iso}T00:00:00+05:00`);
  const n = snap.patches.length;
  const ratio = new Float32Array(n);
  const depletion: (number | null)[] = new Array(n);
  const raw: (number | null)[] = new Array(n);
  snap.patches.forEach((q, i) => {
    ratio[i] = day === 0 ? q.dr0_over_raw : (q.dr_over_raw[key]?.[day - 1] ?? NaN);
    depletion[i] = day === 0 ? q.dr0 : (q.dr_mm[key]?.[day - 1] ?? null);
    raw[i] = q.raw[Math.max(day - 1, 0)] ?? null;
  });
  const label = planLabel(variant, policy);
  const next: Record<string, string | null> = {};
  const probs: Record<string, number | null> = {};
  for (const u of snap.units) {
    const a = p.actions.find((x) => x.unit_id === u.id && Date.parse(x.end) > dayStart);
    next[u.id] = a ? whenLong(a.start, lang) : null;
    const pr = snap.probabilities.find((x) => x.name === "unit_average_stressed" && x.plan === label && x.unit_id === u.id && x.lead_day === Math.max(day, 1));
    probs[u.id] = typeof pr?.value === "number" ? pr.value : null;
  }
  return {
    key: `week:${key}:${day}`,
    label: policy === "B5" ? "EvenField" : t("flooding_title", lang),
    ratio,
    depletion,
    raw,
    irrigating: new Set(p.actions.filter((a) => overlapsDay(a, iso)).map((a) => a.unit_id)),
    next,
    probs,
  };
}

export function seasonFrame(snap: SnapshotV2, series: SeasonSeries, sp: SeasonPatches, policy: "B5" | "B2", day: number, lang: Lang): Frame {
  const s = series.policies[policy];
  const d = Math.max(0, Math.min(day, s.date.length - 1));
  const col = new Map(sp.patch_ids.map((id, i) => [id, i]));
  const row = sp.dr_over_raw[policy][d] ?? [];
  const ratio = new Float32Array(snap.patches.length);
  snap.patches.forEach((q, i) => {
    ratio[i] = row[col.get(q.id) ?? -1] ?? NaN;
  });
  const gross = s.unit_gross_mm[d] ?? [];
  const next: Record<string, string | null> = {};
  series.units.forEach((u, i) => {
    let j = d;
    while (j < s.date.length && !((s.unit_gross_mm[j]?.[i] ?? 0) > 0)) j++;
    next[u] = j < s.date.length ? dateLabel(s.date[j], lang) : null;
  });
  return {
    key: `season:${policy}:${d}`,
    label: policy === "B5" ? "EvenField" : t("flooding_title", lang),
    ratio,
    depletion: null,
    raw: null,
    irrigating: new Set(series.units.filter((_, i) => (gross[i] ?? 0) > 0)),
    next,
    probs: {},
  };
}
