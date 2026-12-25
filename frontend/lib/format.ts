import type { Lang } from "./types";

const WEEKDAY_EN = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const WEEKDAY_UR = ["اتوار", "پیر", "منگل", "بدھ", "جمعرات", "جمعہ", "ہفتہ"];
const MONTH_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTH_UR = ["جنوری", "فروری", "مارچ", "اپریل", "مئی", "جون", "جولائی", "اگست", "ستمبر", "اکتوبر", "نومبر", "دسمبر"];

const utc = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`);

/** "Tue 10" (week cells). */
export function dayLabel(iso: string, lang: Lang = "en"): string {
  const d = utc(iso);
  return lang === "ur" ? `${WEEKDAY_UR[d.getUTCDay()]} ${d.getUTCDate()}` : `${WEEKDAY_EN[d.getUTCDay()].slice(0, 3)} ${d.getUTCDate()}`;
}

/** "Tue" or the Urdu weekday. */
export function weekdayShort(iso: string, lang: Lang = "en"): string {
  const d = utc(iso);
  return lang === "ur" ? WEEKDAY_UR[d.getUTCDay()] : WEEKDAY_EN[d.getUTCDay()].slice(0, 3);
}

/** "Tuesday". */
export function weekdayLong(iso: string, lang: Lang = "en"): string {
  const d = utc(iso);
  return (lang === "ur" ? WEEKDAY_UR : WEEKDAY_EN)[d.getUTCDay()];
}

/** "10 Mar". */
export function dateLabel(iso: string, lang: Lang = "en"): string {
  const d = utc(iso);
  return `${d.getUTCDate()} ${(lang === "ur" ? MONTH_UR : MONTH_EN)[d.getUTCMonth()]}`;
}

/** "10 Mar 2026": every date that stands on its own shows its year, because each farm is a replay of a past season. */
export function dateYear(iso: string, lang: Lang = "en"): string {
  return `${dateLabel(iso, lang)} ${iso.slice(0, 4)}`;
}

/** "10–17 Mar 2026", "28 Feb–6 Mar 2026", "28 Dec 2025–3 Jan 2026": a span of days, the year once at the end. */
export function dateRange(from: string, to: string, lang: Lang = "en"): string {
  const a = utc(from);
  const b = utc(to);
  const months = lang === "ur" ? MONTH_UR : MONTH_EN;
  const dash = "–";
  if (a.getUTCFullYear() !== b.getUTCFullYear()) return `${dateYear(from, lang)}${dash}${dateYear(to, lang)}`;
  if (a.getUTCMonth() !== b.getUTCMonth()) return `${dateLabel(from, lang)}${dash}${dateYear(to, lang)}`;
  return `${a.getUTCDate()}${dash}${b.getUTCDate()} ${months[b.getUTCMonth()]} ${b.getUTCFullYear()}`;
}

/** "Wednesday 11 Mar, 18:00": a time inside a week whose year is already on the page. */
export const whenDay = (iso: string, lang: Lang = "en") => `${weekdayLong(iso, lang)} ${dateLabel(iso, lang)}, ${timeLabel(iso)}`;

/** "Tuesday 10 Mar 2026, 06:00". */
export const whenFull = (iso: string, lang: Lang = "en") => `${weekdayLong(iso, lang)} ${dateYear(iso, lang)}, ${timeLabel(iso)}`;

/** The date n days after an ISO date ("2026-03-10", 7 -> "2026-03-17"). */
export function addDays(iso: string, n: number): string {
  const d = utc(iso);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

/** Whole days from one date to another (dates only). */
export function daysBetween(from: string, to: string): number {
  return Math.round((utc(to).getTime() - utc(from).getTime()) / 86_400_000);
}

/** "Mar" for "2026-03". */
export function monthLabel(ym: string, lang: Lang = "en"): string {
  return (lang === "ur" ? MONTH_UR : MONTH_EN)[Number(ym.slice(5, 7)) - 1];
}

/** "06:00" from a local ISO time with offset ("2026-03-10T06:00+05:00"). */
export const timeLabel = (iso: string) => iso.slice(11, 16);

/** "Friday 09:00". */
export const whenLong = (iso: string, lang: Lang = "en") => `${weekdayLong(iso, lang)} ${timeLabel(iso)}`;

/** "U1", "U1 and U2", "U1, U2 and U4" (Urdu: the Arabic comma and اور). */
export function listLabel(items: string[], lang: Lang = "en"): string {
  if (items.length < 2) return items[0] ?? "";
  const [comma, and] = lang === "ur" ? ["، ", " اور "] : [", ", " and "];
  return `${items.slice(0, -1).join(comma)}${and}${items[items.length - 1]}`;
}

/** Hours between two local ISO times. */
export function hoursSince(iso: string, from: string): number {
  return (Date.parse(iso) - Date.parse(from)) / 3_600_000;
}

const minus = (s: string) => s.replace(/^-/, "−"); // a true minus sign
const n = (x: number, d = 0) => minus(x.toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }));

/** A no-break space between a number and its unit, so that a sentence never ends a line on "4" and starts the next on "%". */
export const NB = "\u00a0";

export const fmt = {
  int: (x: number) => n(Math.round(x)),
  one: (x: number) => n(x, 1),
  two: (x: number) => n(x, 2),
  num: (x: number, d = 0) => n(x, d),
  pct: (share: number, d = 0) => `${n(100 * share, d)}${NB}%`,
  pctOf: (pct: number, d = 0) => `${n(pct, d)}${NB}%`,
  pkr: (x: number) => `Rs${NB}${n(Math.round(x))}`,
  m3: (x: number) => `${n(Math.round(x))}${NB}m³`,
  kg: (x: number) => `${n(Math.round(x))}${NB}kg`,
  /** a frequency over the joint samples: beyond 1 % and 99 % it is a bound, not a certainty */
  prob: (x: number) => (x < 0.01 ? `<${NB}1${NB}%` : x > 0.99 ? `>${NB}99${NB}%` : `${Math.round(100 * x)}${NB}%`),
  /** axis ticks: 60k */
  tick: (x: number) => (Math.abs(x) >= 10000 ? `${n(x / 1000)}k` : n(x)),
};
