// How old the satellite data under a plan is, counted from the plan's own issue date (QA of 25 Dec 2026): every farm
// is a replay, so what matters is the image the plan could use then, not today's date. Green up to 5 days (one
// Sentinel-2 revisit), amber to 10, red beyond, when clouds hid the farm and the plan leant on radar and the forecast.
import { daysBetween } from "./format";
import { t } from "./i18n";
import type { Lang, SnapshotV2 } from "./types";

export type AgeTone = "fresh" | "aging" | "old";

export const AGE_TONE: Record<AgeTone, string> = { fresh: "bg-crop-healthy", aging: "bg-stress-mild", old: "bg-stress-severe" };

export function dataAge(snap: SnapshotV2): { days: number; tone: AgeTone } {
  const days = Math.max(0, daysBetween(snap.imagery?.date ?? snap.farm.t0, snap.farm.t0));
  return { days, tone: days <= 5 ? "fresh" : days <= 10 ? "aging" : "old" };
}

/** "Satellite image 11 days old" (the top bar). */
export function ageLabel(days: number, lang: Lang): string {
  return days === 0 ? t("data_age_zero", lang) : days === 1 ? t("data_age_one", lang) : t("data_age", lang, { n: days });
}

/** "11 days before the plan" (beside a date). */
export function beforeLabel(iso: string | null | undefined, t0: string, lang: Lang): string {
  if (!iso) return "";
  const n = Math.max(0, daysBetween(iso, t0));
  return n === 0 ? t("days_before_zero", lang) : n === 1 ? t("days_before_one", lang) : t("days_before", lang, { n });
}
