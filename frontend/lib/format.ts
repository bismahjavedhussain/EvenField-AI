import type { Lang } from "./types";

const WEEKDAY_EN = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const WEEKDAY_UR = ["اتوار", "پیر", "منگل", "بدھ", "جمعرات", "جمعہ", "ہفتہ"];
const MONTH_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTH_UR = ["جنوری", "فروری", "مارچ", "اپریل", "مئی", "جون", "جولائی", "اگست", "ستمبر", "اکتوبر", "نومبر", "دسمبر"];

export function dayLabel(iso: string, lang: Lang = "en"): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
  const wd = (lang === "ur" ? WEEKDAY_UR : WEEKDAY_EN)[d.getUTCDay()];
  return `${wd} ${d.getUTCDate()}`;
}

export function dateLabel(iso: string, lang: Lang = "en"): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
  return `${d.getUTCDate()} ${(lang === "ur" ? MONTH_UR : MONTH_EN)[d.getUTCMonth()]}`;
}

/** "Tue 10, 06:00" from an ISO local time with offset ("2026-03-10T06:00+05:00"). */
export function whenLabel(iso: string, lang: Lang = "en"): string {
  return `${dayLabel(iso, lang)}${lang === "ur" ? "،" : ","} ${iso.slice(11, 16)}`;
}

/** Hours since the issue time for an ISO local time (both in the same +05:00 offset). */
export function hoursSince(iso: string, issued: string): number {
  return (Date.parse(iso) - Date.parse(issued)) / 3_600_000;
}

const minus = (s: string) => s.replace(/^-/, "−"); // a true minus sign for negative values

export const fmt = {
  int: (x: number) => minus(Math.round(x).toLocaleString("en-US")),
  one: (x: number) => minus(x.toLocaleString("en-US", { maximumFractionDigits: 1, minimumFractionDigits: 1 })),
  two: (x: number) => minus(x.toLocaleString("en-US", { maximumFractionDigits: 2, minimumFractionDigits: 2 })),
  pct: (x: number) => `${minus(String(Math.round(100 * x)))} %`,
  pkr: (x: number) => `${x < 0 ? "−" : ""}Rs ${Math.abs(Math.round(x)).toLocaleString("en-US")}`,
  signed: (x: number, digits = 0) =>
    `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits })}`,
  /** a frequency over the joint samples: below 1 % or above 99 % it is shown as a bound, not a false certainty */
  prob: (x: number) => (x < 0.01 ? "< 1 %" : x > 0.99 ? "> 99 %" : `${Math.round(100 * x)} %`),
};
