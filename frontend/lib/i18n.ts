// Interface strings for v2, English and Urdu (Latin digits, as in v1). Components call t(key, lang).
import type { Lang } from "./types";

const S = {
  brand_sub: { en: "spatial intelligence command centre", ur: "مکانی ذہانت کا مرکز" },
  issued: { en: "issued", ur: "جاری" },
  pilot_snapshot: { en: "pilot snapshot", ur: "پائلٹ ڈیٹا" },
  live_api: { en: "live API", ur: "براہ راست" },
  acres: { en: "ac", ur: "ایکڑ" },
  // KPI strip
  kpi_title: { en: "Rabi 2025-26 season replay: EvenField against usual practice", ur: "ربیع 2025-26 کا موسم: ایون فیلڈ بمقابلہ عام طریقہ" },
  kpi_vs: { en: "vs usual practice, same well and weather", ur: "عام طریقے کے مقابلے میں، وہی ٹیوب ویل اور موسم" },
  kpi_how: { en: "How it is computed", ur: "یہ کیسے نکالا گیا" },
  per_acre: { en: "per acre", ur: "فی ایکڑ" },
  // map
  legend_title: { en: "root-zone depletion ÷ stress line (RAW)", ur: "جڑوں کی نمی کی کمی ÷ دباؤ کی حد (RAW)" },
  legend_irrigating: { en: "being irrigated", ur: "پانی لگ رہا ہے" },
  current_state: { en: "current state", ur: "آج کی حالت" },
  forecast: { en: "forecast", ur: "پیشگوئی" },
  season_day: { en: "season replay", ur: "موسم کا دوبارہ جائزہ" },
  usual_practice: { en: "Usual practice", ur: "عام طریقہ" },
  usual_short: { en: "usual", ur: "عام" },
  evenfield: { en: "EvenField", ur: "ایون فیلڈ" },
  if_unirrigated: { en: "if un-irrigated", ur: "اگر پانی نہ دیا" },
  following_evenfield: { en: "following EvenField", ur: "ایون فیلڈ کے مشورے پر" },
  following_usual: { en: "usual practice (75 mm flood)", ur: "عام طریقہ (75 ملی میٹر)" },
  compare: { en: "Compare", ur: "موازنہ" },
  compare_on: { en: "Usual practice | EvenField", ur: "عام طریقہ | ایون فیلڈ" },
  day_diff: { en: "This day: EvenField against usual practice", ur: "آج: ایون فیلڈ بمقابلہ عام طریقہ" },
  stress_share: { en: "field under stress", ur: "کمی والا حصہ" },
  share_above: { en: "field above the stress line", ur: "دباؤ کی حد سے اوپر حصہ" },
  water_applied: { en: "water applied", ur: "لگایا گیا پانی" },
  wheat_at_risk: { en: "wheat at risk", ur: "خطرے میں گندم" },
  view_overview: { en: "Overview", ur: "مجموعی منظر" },
  view_top: { en: "Top-down", ur: "اوپر سے" },
  view_unit: { en: "Focus unit", ur: "حصہ پر توجہ" },
  // tooltip
  tt_killa: { en: "killa", ur: "کلہ" },
  tt_unit: { en: "unit", ur: "حصہ" },
  tt_depletion: { en: "depletion", ur: "نمی کی کمی" },
  tt_of_raw: { en: "stress line", ur: "دباؤ کی حد" },
  tt_ratio: { en: "share of the stress line used", ur: "دباؤ کی حد کا استعمال" },
  tt_next: { en: "next irrigation", ur: "اگلا پانی" },
  tt_none: { en: "none planned this week", ur: "اس ہفتے نہیں" },
  tt_none_season: { en: "none later in the season", ur: "موسم میں مزید نہیں" },
  // timeline
  today: { en: "Today", ur: "آج" },
  week: { en: "7 days", ur: "7 دن" },
  season: { en: "Season", ur: "پورا موسم" },
  play: { en: "Play", ur: "چلائیں" },
  pause: { en: "Pause", ur: "روکیں" },
  chance_stress: { en: "bars: share of the field likely to be stressed", ur: "پٹیاں: کھیت کا وہ حصہ جس میں کمی کا امکان ہے" },
  stress_share_season: { en: "bars: share of the field above the stress line", ur: "پٹیاں: دباؤ کی حد سے اوپر کھیت کا حصہ" },
  irrigation_marker: { en: "planned irrigation", ur: "منصوبہ بند آبپاشی" },
  // plan card
  plan_title: { en: "Irrigation plan · this week", ur: "آبپاشی کا منصوبہ · اس ہفتے" },
  plan_sub: { en: "One tube well and the canal turn, hour by hour, in local time", ur: "ایک ٹیوب ویل اور نہری باری، گھنٹہ وار، مقامی وقت" },
  tube_well: { en: "tube well", ur: "ٹیوب ویل" },
  canal: { en: "canal turn", ur: "نہری باری" },
  canal_switch: { en: "Canal turn", ur: "نہری باری" },
  with_turn: { en: "with turn", ur: "باری کے ساتھ" },
  without_turn: { en: "no turn", ur: "باری کے بغیر" },
  start_here: { en: "start here", ur: "یہاں سے شروع" },
  served_yes: { en: "every unit served before its stress day", ur: "ہر حصے کو کمی سے پہلے پانی" },
  served_no: { en: "not every unit can be served before its stress day", ur: "ہر حصے کو کمی سے پہلے پانی ممکن نہیں" },
  pump_hours: { en: "pump hours", ur: "ٹیوب ویل گھنٹے" },
  diesel_l: { en: "diesel", ur: "ڈیزل" },
  energy_cost: { en: "energy cost", ur: "توانائی کا خرچ" },
  co2: { en: "CO₂", ur: "کاربن" },
  per_killa: { en: "h per killa", ur: "گھنٹے فی کلہ" },
  killas: { en: "killas", ur: "کلے" },
  diesel: { en: "Diesel", ur: "ڈیزل" },
  grid: { en: "Grid", ur: "بجلی" },
  solar: { en: "Solar", ur: "سولر" },
  plan_chosen: { en: "plan chosen by the simulator", ur: "سمیولیٹر کا منتخب منصوبہ" },
  // cards
  week_value_title: { en: "This week's value", ur: "اس ہفتے کا فائدہ" },
  week_value_sub: { en: "EvenField against usual practice, expected over 400 joint samples", ur: "ایون فیلڈ بمقابلہ عام طریقہ، 400 نمونوں کی اوسط" },
  water_stored: { en: "stored", ur: "ذخیرہ" },
  water_lost: { en: "lost", ur: "ضائع" },
  wheat_protected: { en: "wheat protected", ur: "گندم کا تحفظ" },
  stress_days_avoided: { en: "stress-days avoided", ur: "کمی کے دنوں میں کمی" },
  cost_by_well: { en: "Energy cost by well type", ur: "ٹیوب ویل کی قسم کے لحاظ سے خرچ" },
  water_balance_title: { en: "Water balance by unit", ur: "حصہ وار پانی کا توازن" },
  water_balance_sub: { en: "Depletion with its 5–95 % band, RAW and TAW, irrigation, rain and ET₀", ur: "نمی کی کمی 5 تا 95 فیصد حد کے ساتھ، RAW اور TAW، آبپاشی، بارش اور ET₀" },
  stress_title: { en: "Stress outlook", ur: "کمی کا امکان" },
  stress_sub: { en: "Named probabilities from one joint sample set", ur: "ایک ہی نمونہ سیٹ سے نکالے گئے امکانات" },
  days_until: { en: "days until first stress", ur: "کمی شروع ہونے میں دن" },
  no_stress: { en: "none", ur: "نہیں" },
  confidence_title: { en: "Model confidence", ur: "ماڈل پر اعتماد" },
  confidence_sub: { en: "Calibration in never-seen districts (Hafizabad, Sanghar)", ur: "نئے اضلاع (حافظ آباد، سانگھڑ) میں درستگی" },
  nominal: { en: "nominal", ur: "ہدف" },
  empirical: { en: "observed", ur: "حاصل" },
  assumptions_title: { en: "Assumptions", ur: "مفروضے" },
  assumptions_sub: { en: "Every default with its range, and its effect on the season's value", ur: "ہر مفروضہ اپنی حد اور موسم کے فائدے پر اثر کے ساتھ" },
  message_title: { en: "Farmer message", ur: "کسان کا پیغام" },
  message_sub: { en: "WhatsApp, in hours per killa", ur: "واٹس ایپ، گھنٹے فی کلہ" },
  // analytics
  analytics_title: { en: "Season analytics", ur: "موسم کا تجزیہ" },
  chart_season_wb: { en: "Season water balance", ur: "موسم کا پانی کا توازن" },
  chart_savings: { en: "Cumulative savings", ur: "مجموعی بچت" },
  chart_policies: { en: "Policy comparison", ur: "طریقوں کا موازنہ" },
  chart_scenarios: { en: "Scenarios", ur: "منظرنامے" },
  chart_sensitivity: { en: "Sensitivity of the season's value", ur: "موسم کے فائدے کی حساسیت" },
  chart_model: { en: "Model performance in never-seen districts", ur: "نئے اضلاع میں ماڈل کی کارکردگی" },
  show_table: { en: "Data", ur: "ڈیٹا" },
  hide_table: { en: "Chart", ur: "چارٹ" },
  download: { en: "PNG", ur: "PNG" },
  lead_day: { en: "lead day", ur: "دن" },
  skill: { en: "skill vs persistence", ur: "مہارت" },
  coverage: { en: "90 % interval coverage", ur: "90 فیصد حد میں" },
  value_per_acre: { en: "value, Rs per acre", ur: "فائدہ، روپے فی ایکڑ" },
  low: { en: "low", ur: "کم" },
  high: { en: "high", ur: "زیادہ" },
  base: { en: "base", ur: "بنیاد" },
  baseline: { en: "baseline", ur: "بنیاد" },
  scenario: { en: "scenario", ur: "منظرنامہ" },
  rain: { en: "rain", ur: "بارش" },
  et0: { en: "ET₀", ur: "ET₀" },
  depletion_mm: { en: "depletion (mm)", ur: "نمی کی کمی (ملی میٹر)" },
  raw_line: { en: "stress line (RAW)", ur: "دباؤ کی حد (RAW)" },
  taw_line: { en: "wilting point (TAW)", ur: "مرجھانے کی حد (TAW)" },
  irrigation: { en: "irrigation", ur: "آبپاشی" },
  attribution_foot: { en: "FAO-56 (Allen et al. 1998); FAO-33 yield response", ur: "FAO-56 اور FAO-33" },
} as const;

export type Key = keyof typeof S;

export function t(key: Key, lang: Lang): string {
  return S[key][lang];
}

// Place and crop names that arrive in the snapshot in English
const NAMES: Record<string, { en: string; ur: string }> = {
  "Jaranwala pilot farm": { en: "Jaranwala pilot farm", ur: "جڑانوالہ پائلٹ فارم" },
  Faisalabad: { en: "Faisalabad", ur: "فیصل آباد" },
  wheat: { en: "wheat", ur: "گندم" },
};

export function localName(v: string, lang: Lang): string {
  return NAMES[v]?.[lang] ?? v;
}

// The plan EvenField's simulator chose, in words (docs/v2/DECISIONS.md, D30)
export const CHOSEN_LABEL: Record<string, { en: string; ur: string }> = {
  milp: { en: "optimised plan (MILP)", ur: "بہترین منصوبہ (MILP)" },
  milp_no_terminal: { en: "optimised plan without stored-water credit", ur: "ذخیرہ پانی کے بغیر بہترین منصوبہ" },
  full_refill: { en: "full refill, most urgent unit first", ur: "مکمل بھرائی، پہلے سب سے ضرورت مند حصہ" },
  needed_units: { en: "only the units that need water", ur: "صرف ضرورت والے حصے" },
  lighter_first: { en: "lighter irrigation first", ur: "پہلے ہلکا پانی" },
};

export const POLICY_SHORT: Record<string, { en: string; ur: string }> = {
  B0: { en: "B0 none", ur: "B0 کوئی نہیں" },
  B1: { en: "B1 calendar", ur: "B1 کیلنڈر" },
  B2: { en: "B2 usual", ur: "B2 عام" },
  F: { en: "F observed", ur: "F اصل طریقہ" },
  B3: { en: "B3 v1 rule", ur: "B3 پرانا اصول" },
  B4: { en: "B4 deterministic", ur: "B4 یقینی" },
  B5: { en: "B5 EvenField", ur: "B5 ایون فیلڈ" },
  oracle: { en: "oracle", ur: "کامل علم" },
};

export const POLICY_LABEL: Record<string, { en: string; ur: string }> = {
  B0: { en: "No irrigation", ur: "کوئی پانی نہیں" },
  B1: { en: "Calendar", ur: "کیلنڈر" },
  B2: { en: "Usual practice", ur: "عام طریقہ" },
  F: { en: "Observed practice (radar)", ur: "اصل طریقہ (ریڈار)" },
  B3: { en: "v1 rule", ur: "پرانا اصول" },
  B4: { en: "Deterministic plan", ur: "یقینی منصوبہ" },
  B5: { en: "EvenField", ur: "ایون فیلڈ" },
  oracle: { en: "Oracle (knows the weather)", ur: "کامل علم" },
};
