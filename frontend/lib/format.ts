const WEEKDAY_EN = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const WEEKDAY_UR = ["اتوار", "پیر", "منگل", "بدھ", "جمعرات", "جمعہ", "ہفتہ"];

export function dayLabel(iso: string, lang: "en" | "ur" = "en"): string {
  const d = new Date(`${iso}T00:00:00Z`);
  const wd = (lang === "ur" ? WEEKDAY_UR : WEEKDAY_EN)[d.getUTCDay()];
  return `${wd} ${d.getUTCDate()}`;
}

export const fmt = {
  int: (x: number) => Math.round(x).toLocaleString("en-US"),
  one: (x: number) => x.toLocaleString("en-US", { maximumFractionDigits: 1, minimumFractionDigits: 1 }),
  pct: (x: number) => `${Math.round(100 * x)} %`,
  pkr: (x: number) => `Rs ${Math.round(x).toLocaleString("en-US")}`,
};
