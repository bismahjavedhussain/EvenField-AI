// Every visible string, in English and Urdu (Latin digits, as elsewhere in EvenField). Templates take {name}
// parameters: t("next_line", lang, { unit: "U1" }). Comparisons use the names fixed in docs/ui/DECISIONS.md (R10).
import type { Lang } from "./types";

const S = {
  // shell
  tab_overview: { en: "Overview", ur: "خلاصہ" },
  tab_week: { en: "This week", ur: "یہ ہفتہ" },
  tab_season: { en: "Season", ur: "موسم" },
  tab_compare: { en: "Compare", ur: "موازنہ" },
  tab_accuracy: { en: "Accuracy", ur: "درستگی" },
  tabs_label: { en: "Sections", ur: "حصے" },
  language: { en: "Language", ur: "زبان" },
  theme_to_dark: { en: "Switch to dark mode", ur: "ڈارک موڈ پر جائیں" },
  theme_to_light: { en: "Switch to light mode", ur: "لائٹ موڈ پر جائیں" },
  farm_details: { en: "About this farm", ur: "اس فارم کے بارے میں" },
  district: { en: "District", ur: "ضلع" },
  crop: { en: "Crop", ur: "فصل" },
  area: { en: "Area", ur: "رقبہ" },
  units_label: { en: "Irrigation units", ur: "آبپاشی کے حصے" },
  plan_issued: { en: "Plan issued", ur: "منصوبہ جاری ہوا" },
  acres: { en: "acres", ur: "ایکڑ" },
  data_fresh: { en: "Data {date}", ur: "ڈیٹا {date}" },
  freshness: { en: "How fresh the data is", ur: "ڈیٹا کتنا تازہ ہے" },
  s1_pass: { en: "Last radar pass, Sentinel-1", ur: "آخری ریڈار پاس، سینٹینل-1" },
  s2_view: { en: "Last clear satellite view, Sentinel-2", ur: "آخری صاف سیٹلائٹ منظر، سینٹینل-2" },
  forecast_issued: { en: "Weather forecast issued", ur: "موسمی پیشگوئی جاری ہوئی" },
  loading: { en: "Loading the farm", ur: "فارم لوڈ ہو رہا ہے" },
  error_title: { en: "The farm's data didn't load", ur: "فارم کا ڈیٹا لوڈ نہیں ہوا" },
  retry: { en: "Try again", ur: "دوبارہ کوشش کریں" },
  close: { en: "Close", ur: "بند کریں" },

  // farms and dates
  farms_title: { en: "Farms", ur: "فارم" },
  filter_crop: { en: "Crop", ur: "فصل" },
  filter_area: { en: "Area", ur: "علاقہ" },
  filter_all: { en: "All", ur: "سب" },
  filter_all_districts: { en: "All districts", ur: "تمام اضلاع" },
  filter_count: { en: "{n} of {total} farms", ur: "{total} میں سے {n} فارم" },
  filter_none: { en: "No farm matches these filters.", ur: "ان شرائط پر کوئی فارم نہیں۔" },
  filter_clear: { en: "Clear the filters", ur: "فلٹر ہٹائیں" },
  farm_line: { en: "{district}, {acres} acres", ur: "{district}، {acres} ایکڑ" },
  farm_line_sim: { en: "{district}, {acres} acres, simulated", ur: "{district}، {acres} ایکڑ، فرضی" },
  farm_line_survey: { en: "{district}, {acres} acres, surveyed field, simulated", ur: "{district}، {acres} ایکڑ، سروے شدہ کھیت، فرضی" },
  farm_ready: { en: "{n} weeks planned", ur: "{n} ہفتوں کا منصوبہ" },
  farm_ready_one: { en: "1 week planned", ur: "1 ہفتے کا منصوبہ" },
  farm_not_run: { en: "Not run yet", ur: "ابھی نہیں چلایا" },
  farm_running: { en: "Running", ur: "چل رہا ہے" },
  add_farm: { en: "Add a farm", ur: "فارم شامل کریں" },
  week_from: { en: "Week from {date}", ur: "{date} سے ہفتہ" },
  dates_title: { en: "Plan dates", ur: "منصوبے کی تاریخیں" },
  dates_lead: {
    en: "Each date has its own week plan, made with what was known that morning.",
    ur: "ہر تاریخ کا اپنا ہفتہ وار منصوبہ ہے، جو اس صبح کی معلومات سے بنا۔",
  },
  plan_another: { en: "Plan the week from another date", ur: "کسی اور تاریخ سے ہفتے کا منصوبہ" },
  plan_week: { en: "Plan", ur: "منصوبہ بنائیں" },
  planning_now: { en: "Planning the week: about two minutes.", ur: "ہفتے کا منصوبہ بن رہا ہے: تقریباً دو منٹ۔" },
  run_lead: {
    en: "The model has not run on this farm yet. Running it reads the farm's own satellite record, replays the whole season for every plan, and plans the week from the date you choose.",
    ur: "اس فارم پر ابھی ماڈل نہیں چلا۔ چلانے پر یہ فارم کا اپنا سیٹلائٹ ریکارڈ پڑھتا ہے، ہر منصوبے کے لیے پورا موسم دوبارہ چلاتا ہے، اور آپ کی چنی ہوئی تاریخ سے ہفتے کا منصوبہ بناتا ہے۔",
  },
  run_date: { en: "Plan the week from", ur: "ہفتے کا منصوبہ اس تاریخ سے" },
  run_model: { en: "Run the model", ur: "ماڈل چلائیں" },
  run_window: { en: "Any date from {from} to {to}.", ur: "{from} سے {to} تک کوئی بھی تاریخ۔" },
  run_needs_server: {
    en: "Running the model needs the EvenField server. Start it with uvicorn evenfield.api.main:app and open the dashboard with NEXT_PUBLIC_EVENFIELD_API set.",
    ur: "ماڈل چلانے کے لیے ایون فیلڈ سرور درکار ہے۔ اسے uvicorn evenfield.api.main:app سے چلائیں اور NEXT_PUBLIC_EVENFIELD_API کے ساتھ ڈیش بورڈ کھولیں۔",
  },
  stage_data: { en: "Satellite, weather and soil data", ur: "سیٹلائٹ، موسم اور مٹی کا ڈیٹا" },
  stage_phenology: { en: "The crop's season, from its own satellite record", ur: "فصل کا موسم، اس کے اپنے سیٹلائٹ ریکارڈ سے" },
  stage_units: { en: "Killas and irrigation units", ur: "کلے اور آبپاشی کے حصے" },
  stage_season: { en: "The season, replayed for every plan", ur: "ہر منصوبے کے لیے پورا موسم" },
  stage_week: { en: "The week's plan", ur: "ہفتے کا منصوبہ" },
  stage_export: { en: "The dashboard", ur: "ڈیش بورڈ" },
  add_lead: {
    en: "Place a farm on one of the 30 data sites. Their satellite, weather and soil data are already here, so the first run needs no download.",
    ur: "30 ڈیٹا سائٹس میں سے کسی ایک پر فارم رکھیں۔ ان کا سیٹلائٹ، موسم اور مٹی کا ڈیٹا پہلے سے موجود ہے، اس لیے پہلی بار چلانے میں کچھ ڈاؤن لوڈ نہیں ہوتا۔",
  },
  add_site: { en: "Data site", ur: "ڈیٹا سائٹ" },
  add_site_image: { en: "Satellite image of the data site", ur: "ڈیٹا سائٹ کی سیٹلائٹ تصویر" },
  add_loading_site: { en: "Loading the site's satellite view…", ur: "سائٹ کا سیٹلائٹ منظر لوڈ ہو رہا ہے…" },
  add_place_hint: { en: "Click the image to place the farm inside the dashed square.", ur: "فارم رکھنے کے لیے نقطہ دار مربع کے اندر تصویر پر کلک کریں۔" },
  add_size: { en: "Farm size", ur: "فارم کا رقبہ" },
  acres_n: { en: "{n} acres", ur: "{n} ایکڑ" },
  add_name: { en: "Farm name", ur: "فارم کا نام" },
  add_submit: { en: "Add the farm", ur: "فارم شامل کریں" },
  farm_remove: { en: "Remove {name}", ur: "{name} ہٹائیں" },
  farm_remove_yes: { en: "Remove", ur: "ہٹائیں" },
  farm_remove_no: { en: "Keep", ur: "رکھیں" },
  add_mode: { en: "How to mark the farm", ur: "فارم کی نشان دہی" },
  add_draw: { en: "Draw the boundary", ur: "حد کھینچیں" },
  add_square: { en: "Place a square", ur: "مربع رکھیں" },
  add_draw_hint: {
    en: "Click each corner of the field in turn, inside the dashed square, then click the first corner again to close the boundary.",
    ur: "نقطہ دار مربع کے اندر کھیت کے ہر کونے پر باری باری کلک کریں، پھر حد بند کرنے کے لیے پہلے کونے پر دوبارہ کلک کریں۔",
  },
  add_outside: { en: "Click inside the dashed square: the site's data stop at its edge.", ur: "نقطہ دار مربع کے اندر کلک کریں: سائٹ کا ڈیٹا اس کے کنارے تک ہے۔" },
  add_area: { en: "About {n} acres", ur: "تقریباً {n} ایکڑ" },
  add_undo: { en: "Undo", ur: "واپس" },
  add_clear: { en: "Clear", ur: "صاف کریں" },
  add_crosses: { en: "The boundary crosses itself. Undo, then click the corners in order around the field.", ur: "حد خود کو کاٹتی ہے۔ واپس لیں، پھر کھیت کے گرد ترتیب سے کونوں پر کلک کریں۔" },
  add_too_small: { en: "The farm is {n} acres; at least {min} are needed.", ur: "فارم {n} ایکڑ کا ہے؛ کم از کم {min} ایکڑ درکار ہیں۔" },
  add_too_large: { en: "The farm is {n} acres; at most {max} are supported.", ur: "فارم {n} ایکڑ کا ہے؛ زیادہ سے زیادہ {max} ایکڑ ممکن ہیں۔" },
  add_one_well: { en: "Over {n} acres, one tube well often cannot water every unit within a week.", ur: "{n} ایکڑ سے بڑے فارم پر ایک ٹیوب ویل اکثر ایک ہفتے میں ہر حصے کو پانی نہیں دے پاتا۔" },

  // comparisons
  flooding: { en: "flooding on demand", ur: "ہر بار پورے کھیت کو پانی" },
  flooding_title: { en: "Flooding on demand", ur: "ہر بار پورے کھیت کو پانی" },
  flooding_about: {
    en: "Usual practice: every unit is flooded with 75 mm whenever any part of the farm reaches its stress line, on the same tube well and the same weather.",
    ur: "عام طریقہ: جب بھی کھیت کا کوئی حصہ دباؤ کی حد کو پہنچے، ہر حصے کو 75 ملی میٹر پانی، اسی ٹیوب ویل اور اسی موسم میں۔",
  },
  actual: { en: "this farm's actual season", ur: "اس فارم کا اصل موسم" },
  actual_title: { en: "This farm's actual season", ur: "اس فارم کا اصل موسم" },
  actual_about: {
    en: "The farmer's own watering this season, as detected by radar, each watering a 75 mm flood. Radar can miss a watering, so this season's water is a lower bound.",
    ur: "اس موسم میں کسان کا اپنا پانی، جیسا ریڈار نے دیکھا، ہر بار 75 ملی میٹر۔ ریڈار کوئی پانی چھوڑ بھی سکتا ہے، اس لیے یہ پانی کم از کم ہے۔",
  },
  v1_rule: { en: "the v1 rule", ur: "پرانا اصول (v1)" },

  // overview
  hero: {
    en: "Over {season}, EvenField used {pct} less water than {flooding} and still secured {yield} of the expected {harvest}.",
    ur: "{season} میں ایون فیلڈ نے {flooding} سے {pct} کم پانی استعمال کیا اور پھر بھی متوقع {harvest} کا {yield} محفوظ رکھا۔",
  },
  hero_yield: {
    en: "Over {season}, EvenField secured {yield} of the expected {harvest}, {points} points more than {flooding}, using {pct} more water.",
    ur: "{season} میں ایون فیلڈ نے متوقع {harvest} کا {yield} محفوظ رکھا، {flooding} سے {points} پوائنٹ زیادہ، {pct} زیادہ پانی کے ساتھ۔",
  },
  hero_value: {
    en: "Over {season}, EvenField's plans were worth {value} an acre more than {flooding}, in energy and {harvest}.",
    ur: "{season} میں ایون فیلڈ کے منصوبے {flooding} سے فی ایکڑ {value} زیادہ قیمتی رہے، توانائی اور {harvest} میں۔",
  },
  hero_even: {
    en: "Over {season}, {flooding} did as well as EvenField on this farm.",
    ur: "{season} میں اس فارم پر {flooding} ایون فیلڈ جتنا ہی اچھا رہا۔",
  },
  yield_about: {
    en: "Yield secured is the share of the expected {harvest}, {ym} maunds an acre, that the season replay does not lose to water stress.",
    ur: "محفوظ پیداوار متوقع {harvest} ({ym} من فی ایکڑ) کا وہ حصہ ہے جو موسم کے جائزے میں پانی کی کمی سے ضائع نہیں ہوتا۔",
  },
  next_irrigation: { en: "Next irrigation in this replay", ur: "اس ری پلے میں اگلا پانی" },
  next_line: { en: "{unit} starts {when}, {hours} hours per killa", ur: "{unit}، {when} سے، فی کلہ {hours} گھنٹے" },
  water_saved: { en: "Water saved", ur: "پانی کی بچت" },
  water_more: { en: "More water", ur: "زیادہ پانی" },
  energy_saved: { en: "Energy cost saved", ur: "توانائی کے خرچ کی بچت" },
  energy_more: { en: "More energy cost", ur: "توانائی کا زیادہ خرچ" },
  co2_more: { en: "More CO₂", ur: "زیادہ کاربن" },
  vs_co2_more: { en: "from the extra diesel burnt", ur: "اضافی جلنے والے ڈیزل سے" },
  more_amount: { en: "{v} more", ur: "{v} زیادہ" },
  value_behind: { en: "behind flooding on demand, in energy and {harvest}", ur: "ہر بار پورے کھیت کو پانی سے پیچھے، توانائی اور {harvest} میں" },
  value_range_mixed: { en: "Across {n} assumption runs, from {min} to {max}", ur: "{n} مفروضاتی جائزوں میں، {min} سے {max} تک" },
  diesel_saved: { en: "Diesel saved", ur: "ڈیزل کی بچت" },
  co2_avoided: { en: "CO₂ avoided", ur: "کاربن کا کم اخراج" },
  yield_secured: { en: "Yield secured", ur: "محفوظ پیداوار" },
  vs_water: { en: "against flooding on demand", ur: "ہر بار پورے کھیت کو پانی کے مقابلے میں" },
  vs_diesel: { en: "{litres} litres, against flooding on demand", ur: "{litres} لیٹر، ہر بار پورے کھیت کو پانی کے مقابلے میں" },
  vs_co2: { en: "from the diesel not burnt", ur: "نہ جلنے والے ڈیزل سے" },
  vs_yield: { en: "this farm's actual season secured {v}", ur: "اس فارم کے اصل موسم میں {v}" },
  vs_yield_flooding: { en: "flooding on demand secured {v}", ur: "ہر بار پورے کھیت کو پانی دینے سے {v}" },
  wheat_against_flooding: { en: "{Harvest}, against flooding on demand", ur: "{harvest}، ہر بار پورے کھیت کو پانی کے مقابلے میں" },
  wheat_flooding_about: {
    en: "The {harvest} each plan lost to water stress over the season replay (FAO-33). Flooding on demand waters the whole farm whenever any part nears its stress line, so it rarely loses {harvest}; EvenField uses less water and can give up a little.",
    ur: "موسم کے دوبارہ جائزے میں ہر منصوبے نے پانی کی کمی سے جتنی {harvest} کھوئی (FAO-33)۔ ہر بار پورے کھیت کو پانی دینے سے {harvest} کم ہی ضائع ہوتی ہے؛ EvenField کم پانی استعمال کرتا ہے اور کبھی تھوڑی {harvest} چھوڑ دیتا ہے۔",
  },
  water_through: { en: "Water used through the season", ur: "موسم بھر استعمال ہونے والا پانی" },
  saved_amount: { en: "{v} saved", ur: "{v} کی بچت" },
  value_per_acre: { en: "Value per acre", ur: "فی ایکڑ فائدہ" },
  value_ahead: { en: "ahead of flooding on demand, in energy and {harvest}", ur: "ہر بار پورے کھیت کو پانی کے مقابلے میں، توانائی اور {harvest} میں" },
  value_range: { en: "Ahead in all {n} assumption runs, from {min} to {max}", ur: "تمام {n} مفروضاتی جائزوں میں آگے، {min} سے {max} تک" },
  value_range_about: {
    en: "Each tested assumption was set to the low and the high end of its range and the season replayed with the main run's settings: daily planning over 100 scenarios. A weekly canal turn is a scenario, in Compare.",
    ur: "ہر مفروضے کو اس کی کم اور زیادہ حد پر رکھ کر پورا موسم مرکزی جائزے کی ترتیب سے دوبارہ چلایا گیا: روزانہ منصوبہ، 100 منظرنامے۔ ہفتہ وار نہری باری ایک منظرنامہ ہے، موازنے میں۔",
  },

  // this week
  play: { en: "Play", ur: "چلائیں" },
  pause: { en: "Pause", ur: "روکیں" },
  today: { en: "Today", ur: "آج" },
  now: { en: "Now", ur: "ابھی" },
  tonight: { en: "Tonight", ur: "آج رات" },
  starts_at: { en: "{unit} starts {time}", ur: "{unit} {time} بجے سے" },
  per_killa: { en: "{h} hours per killa", ur: "فی کلہ {h} گھنٹے" },
  depth: { en: "{mm}\u00a0mm on killas {killas}", ur: "کلے {killas} پر {mm} ملی میٹر" },
  diesel: { en: "Diesel", ur: "ڈیزل" },
  grid: { en: "Grid", ur: "بجلی" },
  solar: { en: "Solar", ur: "سولر" },
  energy_source: { en: "Energy source", ur: "توانائی کا ذریعہ" },
  canal_turn: { en: "Canal turn", ur: "نہری باری" },
  pump_hours: { en: "Pump hours", ur: "ٹیوب ویل گھنٹے" },
  fuel: { en: "Diesel", ur: "ڈیزل" },
  electricity: { en: "Electricity", ur: "بجلی" },
  energy_cost: { en: "Energy cost", ur: "توانائی کا خرچ" },
  all_on_time: { en: "All {n} units get water before they are stressed.", ur: "تمام {n} حصوں کو کمی سے پہلے پانی ملتا ہے۔" },
  both_on_time: { en: "Both units get water before they are stressed.", ur: "دونوں حصوں کو کمی سے پہلے پانی ملتا ہے۔" },
  some_on_time: { en: "{k} of the {n} units get water before they are stressed.", ur: "{n} میں سے {k} حصوں کو کمی سے پہلے پانی ملتا ہے۔" },
  some_on_time_one: { en: "One of the {n} units gets water before it is stressed.", ur: "{n} میں سے ایک حصے کو کمی سے پہلے پانی ملتا ہے۔" },
  some_on_time_none: { en: "None of the {n} units gets water before it is stressed.", ur: "{n} میں سے کسی حصے کو کمی سے پہلے پانی نہیں ملتا۔" },
  one_at_a_time: { en: "The well waters one unit at a time:", ur: "ٹیوب ویل ایک وقت میں ایک حصے کو پانی دیتا ہے:" },
  one_on_time: { en: "The farm's one unit gets water before it is stressed.", ur: "فارم کے واحد حصے کو کمی سے پہلے پانی ملتا ہے۔" },
  one_late: { en: "The farm's one unit does not get water before it is stressed.", ur: "فارم کے واحد حصے کو کمی سے پہلے پانی نہیں ملتا۔" },
  late_unit: { en: "{unit} starts {when}, after {prev}.", ur: "{unit} {when} سے، {prev} کے بعد۔" },
  late_unit_first: { en: "{unit} starts {when}.", ur: "{unit} {when} سے۔" },
  on_time_about: {
    en: "A unit is stressed once {share} of its area is past its stress line. It counts as watered before that when this is more likely than not. The farm's one well needs about {hours} hours to water every unit once.",
    ur: "حصے میں کمی تب مانی جاتی ہے جب اس کا {share} رقبہ دباؤ کی حد سے گزر جائے۔ اس سے پہلے پانی ملنا تب شمار ہوتا ہے جب اس کا امکان آدھے سے زیادہ ہو۔ فارم کا ایک ٹیوب ویل ہر حصے کو ایک بار پانی دینے میں تقریباً {hours} گھنٹے لیتا ہے۔",
  },
  message: { en: "Farmer's message", ur: "کسان کا پیغام" },
  message_title: { en: "This week's WhatsApp message", ur: "اس ہفتے کا واٹس ایپ پیغام" },
  plan_title: { en: "This week's plan", ur: "اس ہفتے کا منصوبہ" },
  tube_well: { en: "Tube well", ur: "ٹیوب ویل" },
  night: { en: "Night", ur: "رات" },
  chance_title: { en: "Chance of stress", ur: "کمی کا امکان" },
  chance_cell: { en: "{unit}, {day}: {p} chance of stress", ur: "{unit}، {day}: کمی کا امکان {p}" },
  replies: { en: "Irrigated|Remind me|Help", ur: "پانی دے دیا|یاد دلائیں|مدد" },
  focus_hint: { en: "Show {unit} on the farm", ur: "فارم پر {unit} دکھائیں" },

  // season
  soil_title: { en: "Soil water through the season", ur: "موسم بھر مٹی کا پانی" },
  soil_axis: { en: "soil water used, mm", ur: "استعمال شدہ پانی، ملی میٹر" },
  stress_line: { en: "stress line", ur: "دباؤ کی حد" },
  stress_line_about: {
    en: "The stress line is the readily available water (RAW, FAO-56): once the roots have used this much, {crop} starts to lose yield. Higher on the chart is drier.",
    ur: "دباؤ کی حد آسانی سے دستیاب پانی ہے (RAW، FAO-56): جڑیں اتنا پانی استعمال کر لیں تو {crop} کی پیداوار کم ہونے لگتی ہے۔ چارٹ پر اوپر کا مطلب زیادہ خشک ہے۔",
  },
  stress_line_about_rice: {
    en: "On a paddy the chart counts from a full pond: the first 100 mm is the standing water, then the soil drains. The stress line is FAO-56's for rice: once the soil has lost a fifth of its water between saturation and wilting, rice starts to lose yield. Higher on the chart is drier.",
    ur: "دھان کے کھیت میں چارٹ بھرے ہوئے کھڑے پانی سے گنتا ہے: پہلے 100 ملی میٹر کھڑا پانی ہے، پھر مٹی سوکھتی ہے۔ دباؤ کی حد دھان کے لیے FAO-56 کی ہے: جب مٹی سیر شدہ اور مرجھانے کی حد کے درمیان کے پانی کا پانچواں حصہ کھو دے تو دھان کی پیداوار کم ہونے لگتی ہے۔ چارٹ پر اوپر کا مطلب زیادہ خشک ہے۔",
  },
  waterings: { en: "waterings", ur: "پانی" },
  per_month: { en: "Water used per month", ur: "ماہانہ پانی" },
  month_saved: { en: "{v} saved", ur: "{v} بچت" },
  month_more: { en: "{v} more", ur: "{v} زیادہ" },
  cost_co2: { en: "Diesel cost and CO₂", ur: "ڈیزل کا خرچ اور کاربن" },
  play_season: { en: "Play the season", ur: "پورا موسم چلائیں" },

  // compare
  frontier_title: { en: "Water used against {harvest} at risk", ur: "پانی بمقابلہ خطرے میں {harvest}" },
  axis_water: { en: "water used over the season, m³", ur: "موسم بھر کا پانی، مکعب میٹر" },
  axis_risk: { en: "{harvest} at risk, maunds per acre", ur: "خطرے میں {harvest}، من فی ایکڑ" },
  better_corner: { en: "less water, less {harvest} at risk", ur: "کم پانی، کم خطرہ" },
  tip_water: { en: "Water used", ur: "استعمال شدہ پانی" },
  tip_risk: { en: "{Harvest} at risk, maunds/acre", ur: "خطرے میں {harvest}، من فی ایکڑ" },
  risk_about: {
    en: "{Harvest} at risk is the yield the season replay loses to water stress (FAO-33, seasonal Ky). The scale is logarithmic so that small losses stay visible.",
    ur: "خطرے میں {harvest} وہ پیداوار ہے جو موسم کے جائزے میں پانی کی کمی سے ضائع ہوتی ہے (FAO-33)۔ پیمانہ لاگرتھمی ہے تاکہ چھوٹے نقصان بھی نظر آئیں۔",
  },
  against_flooding: { en: "Against flooding on demand", ur: "ہر بار پورے کھیت کو پانی کے مقابلے میں" },
  against_actual: { en: "Against this farm's actual season", ur: "اس فارم کے اصل موسم کے مقابلے میں" },
  less_water: { en: "less water", ur: "کم پانی" },
  less_diesel: { en: "less diesel", ur: "کم ڈیزل" },
  more_water: { en: "more water", ur: "زیادہ پانی" },
  more_diesel: { en: "more diesel", ur: "زیادہ ڈیزل" },
  less_energy: { en: "less energy cost", ur: "توانائی کا کم خرچ" },
  more_energy: { en: "more energy cost", ur: "توانائی کا زیادہ خرچ" },
  less_wheat: { en: "maunds less {harvest} per acre", ur: "من فی ایکڑ کم {harvest}" },
  yield_vs: { en: "of the expected {harvest}, against {v}", ur: "متوقع {harvest} کا، بمقابلہ {v}" },
  more_wheat: { en: "maunds more {harvest} per acre", ur: "من فی ایکڑ زیادہ {harvest}" },
  scenarios_title: { en: "In other conditions", ur: "دوسرے حالات میں" },
  per_acre_short: { en: "per acre", ur: "فی ایکڑ" },
  water_saved_short: { en: "water saved", ur: "پانی کی بچت" },
  split_hint: { en: "Drag to compare", ur: "موازنے کے لیے کھینچیں" },
  compare_day: { en: "Day", ur: "دن" },

  // accuracy
  calib_title: { en: "Calibration in districts the model never saw", ur: "ان اضلاع میں درستگی جو ماڈل نے نہیں دیکھے" },
  calib_about: {
    en: "Each forecast comes with a 90 % range. In Hafizabad and Sanghar, which the model never saw in training, this is how often the measured value fell inside that range. 90 % is perfect calibration.",
    ur: "ہر پیشگوئی کے ساتھ 90 فیصد حد ہوتی ہے۔ حافظ آباد اور سانگھڑ میں، جو ماڈل نے تربیت میں نہیں دیکھے، یہ ہے کہ ناپی گئی قدر کتنی بار اس حد کے اندر رہی۔ 90 فیصد کامل درستگی ہے۔",
  },
  target_90: { en: "90 % target", ur: "90 فیصد ہدف" },
  t_ssm: { en: "Surface moisture", ur: "سطحی نمی" },
  t_ndmi: { en: "Canopy water", ur: "پتوں کا پانی" },
  t_dr: { en: "Root-zone water", ur: "جڑوں کا پانی" },
  all_districts: { en: "both districts", ur: "دونوں اضلاع" },
  skill_title: { en: "Forecast skill by model", ur: "ماڈل کے لحاظ سے پیشگوئی کی مہارت" },
  skill_about: {
    en: "Surface-moisture skill against persistence (tomorrow equals today) in the never-seen districts: 0 is no better than persistence, 1 is perfect.",
    ur: "نئے اضلاع میں سطحی نمی کی مہارت، اس مفروضے کے مقابلے میں کہ کل آج جیسا ہوگا: 0 کا مطلب کوئی بہتری نہیں، 1 کامل۔",
  },
  deployed: { en: "in use", ur: "استعمال میں" },
  tornado_title: { en: "Value per acre across each assumption", ur: "ہر مفروضے پر فی ایکڑ فائدہ" },
  low: { en: "low", ur: "کم" },
  high: { en: "high", ur: "زیادہ" },
  assumptions: { en: "Assumptions tested", ur: "جانچے گئے مفروضے" },
  assumption_line: { en: "assumed {v}, tested {lo} to {hi}", ur: "مفروضہ {v}، {lo} سے {hi} تک جانچا گیا" },
  all_results: { en: "All results", ur: "تمام نتائج" },
  f_title: { en: "This farm's own inputs", ur: "اس فارم کی اپنی معلومات" },
  f_lead: {
    en: "The season dates come from this farm's own Sentinel-2 record; the assumption runs are on the pilot farm.",
    ur: "موسم کی تاریخیں اس فارم کے اپنے سینٹینل-2 ریکارڈ سے ہیں؛ مفروضاتی جائزے پائلٹ فارم پر ہیں۔",
  },
  f_lead_kharif: {
    en: "The season dates come from this farm's own Sentinel-2 record. Its season replay uses a model trained on data before May 2025, so this season was new to it; the assumption runs are on the pilot farm.",
    ur: "موسم کی تاریخیں اس فارم کے اپنے سینٹینل-2 ریکارڈ سے ہیں۔ موسمی جائزہ مئی 2025 سے پہلے کے ڈیٹا پر سکھائے گئے ماڈل سے ہے، اس لیے یہ موسم اس کے لیے نیا تھا؛ مفروضاتی جائزے پائلٹ فارم پر ہیں۔",
  },
  f_lead_fallback: {
    en: "This farm's satellite record shows no clear wheat season, so the pilot farm's dates are used; the assumption runs are on the pilot farm.",
    ur: "اس فارم کے سیٹلائٹ ریکارڈ میں گندم کا واضح موسم نہیں، اس لیے پائلٹ فارم کی تاریخیں لی گئیں؛ مفروضاتی جائزے پائلٹ فارم پر ہیں۔",
  },
  f_lead_fallback_crop: {
    en: "This farm's satellite record shows no clear {crop} season, so typical {crop} dates are used; the assumption runs are on the pilot farm.",
    ur: "اس فارم کے سیٹلائٹ ریکارڈ میں {crop} کا واضح موسم نہیں، اس لیے {crop} کی عام تاریخیں لی گئیں؛ مفروضاتی جائزے پائلٹ فارم پر ہیں۔",
  },
  f_patches: { en: "Patches of 40 m", ur: "40 میٹر کے ٹکڑے" },
  f_patches_v: { en: "{n} ({acres} acres)", ur: "{n} ({acres} ایکڑ)" },
  f_units: { en: "Irrigation units", ur: "آبپاشی کے حصے" },
  f_emergence: { en: "Emergence (NDVI green-up)", ur: "اگاؤ (سبزہ بڑھنا)" },
  f_transplant: { en: "Transplanting (flooded field)", ur: "پنیری کی منتقلی (پانی بھرا کھیت)" },
  f_peak: { en: "Crop peak (heading)", ur: "فصل کا عروج (بالیاں)" },
  f_peak_green: { en: "Crop peak (greenest canopy)", ur: "فصل کا عروج (سب سے زیادہ سبزہ)" },
  f_maturity: { en: "Maturity", ur: "پکنا" },
  f_wheat: { en: "{Crop} in the crop map", ur: "فصلی نقشے میں {crop}" },
  f_note_survey: {
    en: "The crop is the one the survey recorded on this field, and the field's greenness this season passes the {crop} test. The crop map, labelled by rules from greenness and radar, can disagree on a single field.",
    ur: "فصل وہی ہے جو سروے نے اس کھیت پر درج کی، اور اس موسم میں کھیت کی ہریالی {crop} کے معیار پر پوری اترتی ہے۔ فصلی نقشہ، جو ہریالی اور ریڈار سے اصولوں کے تحت بنا ہے، کسی ایک کھیت پر مختلف ہو سکتا ہے۔",
  },
  f_note_demo: {
    en: "A demonstration farm: its boundary is placed on {crop} inside a data site, not a surveyed holding. The data under it are real.",
    ur: "نمائشی فارم: اس کی حد ڈیٹا سائٹ کے اندر {crop} پر رکھی گئی ہے، کسی ناپے ہوئے رقبے پر نہیں۔ اس کے نیچے کا ڈیٹا اصلی ہے۔",
  },
  f_note_user: { en: "A farm added by its boundary.", ur: "اپنی حد سے شامل کیا گیا فارم۔" },
  f_not_wheat: {
    en: "This season's satellite record does not look like wheat here: no full canopy in February, or a second crop greening up in April. The figures assume wheat.",
    ur: "اس موسم کا سیٹلائٹ ریکارڈ یہاں گندم جیسا نہیں: فروری میں پوری فصل نہیں، یا اپریل میں دوسری فصل سبز ہو رہی ہے۔ اعداد و شمار گندم مان کر ہیں۔",
  },
  f_not_crop: {
    en: "This season's satellite record does not look like {crop} here. The figures assume {crop}.",
    ur: "اس موسم کا سیٹلائٹ ریکارڈ یہاں {crop} جیسا نہیں۔ اعداد و شمار {crop} مان کر ہیں۔",
  },
  results_title: { en: "Every plan, every result", ur: "ہر منصوبہ، ہر نتیجہ" },
  results_note: {
    en: "The season replay on the diesel well, {season}. Stress-days add up, day by day, the share of the farm above its stress line.",
    ur: "ڈیزل ٹیوب ویل پر {season} کا موسمی جائزہ۔ کمی کے دن روزانہ دباؤ کی حد سے اوپر کھیت کے حصے کا مجموعہ ہیں۔",
  },
  freshness_title: { en: "How fresh the data is", ur: "ڈیٹا کتنا تازہ ہے" },
  col_water: { en: "Water, m³", ur: "پانی، مکعب میٹر" },
  col_diesel: { en: "Diesel, L", ur: "ڈیزل، لیٹر" },
  col_cost: { en: "Energy cost, Rs", ur: "توانائی کا خرچ، روپے" },
  col_co2: { en: "CO₂, kg", ur: "کاربن، کلوگرام" },
  col_risk: { en: "{Harvest} at risk, maunds/acre", ur: "خطرے میں {harvest}، من فی ایکڑ" },
  col_stress: { en: "Stress-days", ur: "کمی کے دن" },
  col_unstressed: { en: "Days with no unit average above the stress line", ur: "دن جب کسی حصے کی اوسط دباؤ کی حد سے اوپر نہ تھی" },

  // the farm
  legend_title: { en: "Soil water used", ur: "استعمال شدہ پانی" },
  b_comfortable: { en: "comfortable", ur: "مناسب" },
  b_drying: { en: "drying", ur: "خشک ہو رہا" },
  b_soon: { en: "water soon", ur: "جلد پانی" },
  b_stressed: { en: "stressed", ur: "کمی" },
  b_severe: { en: "severe", ur: "شدید کمی" },
  being_watered: { en: "being watered", ur: "پانی لگ رہا ہے" },
  tt_killa: { en: "Killa {k}", ur: "کلہ {k}" },
  tt_unit: { en: "unit {u}", ur: "حصہ {u}" },
  tt_soil: { en: "{dr}\u00a0mm used of {raw}\u00a0mm", ur: "{raw} میں سے {dr} ملی میٹر استعمال" },
  tt_ratio: { en: "{p} of the stress line used", ur: "دباؤ کی حد کا {p} استعمال" },
  tt_chance: { en: "{p} chance of stress this week", ur: "اس ہفتے کمی کا امکان {p}" },
  tt_next: { en: "Next water {when}", ur: "اگلا پانی {when}" },
  tt_none: { en: "No water planned this week", ur: "اس ہفتے پانی نہیں" },
  view_overview: { en: "Whole farm", ur: "پورا فارم" },
  view_top: { en: "From above", ur: "اوپر سے" },

  // charts
  chart_menu: { en: "Chart options", ur: "چارٹ کے اختیارات" },
  data_table: { en: "Data table", ur: "ڈیٹا جدول" },
  download_png: { en: "Download PNG", ur: "PNG ڈاؤن لوڈ" },
  more_about: { en: "About {term}", ur: "{term} کے بارے میں" },

  // the replay, the farm's kind, data age (QA of 25 Dec 2026)
  replay_pill: { en: "Replay of {season}", ur: "{season} کا ری پلے" },
  replay_about: {
    en: "A replay: EvenField planned this past season day by day, using only what it could have known each morning, and its plans are scored against what then happened. Nothing here is current advice.",
    ur: "ری پلے: ایون فیلڈ نے یہ گزرا ہوا موسم دن بہ دن دوبارہ چلایا، ہر صبح صرف وہی معلومات استعمال کیں جو اس وقت دستیاب ہو سکتی تھیں، اور اس کے منصوبوں کو بعد کے اصل حالات سے جانچا گیا۔ یہاں کچھ بھی موجودہ مشورہ نہیں۔",
  },
  sim_pill: { en: "Simulated farm", ur: "فرضی فارم" },
  sim_about: {
    en: "A simulated farm: its satellite, weather and soil data are real, but its boundary was placed on the crop inside a data site, and its well and management are simulated.",
    ur: "فرضی فارم: اس کا سیٹلائٹ، موسم اور مٹی کا ڈیٹا اصل ہے، لیکن اس کی حد ڈیٹا سائٹ کے اندر فصل پر رکھی گئی ہے، اور اس کا ٹیوب ویل اور انتظام فرضی ہیں۔",
  },
  sim_about_fields: {
    en: "A simulated farm on real field outlines, predicted from Sentinel-2 by Fields of The World (CC BY 4.0). Its data are real; its well and management are simulated.",
    ur: "اصل کھیتوں کی حدود پر فرضی فارم، جو فیلڈز آف دی ورلڈ (CC BY 4.0) نے سینٹینل-2 سے اخذ کیں۔ اس کا ڈیٹا اصل ہے؛ اس کا ٹیوب ویل اور انتظام فرضی ہیں۔",
  },
  survey_pill: { en: "Surveyed field", ur: "سروے شدہ کھیت" },
  survey_about: {
    en: "Surveyors of the provincial Crop Reporting Service visited this field in {month} and recorded {crop} (the ground-truthing survey published by the Asian Development Bank, CC BY 4.0). The farm is that field and its neighbours that grow the same crop this season; their outlines were mapped from Sentinel-2 by the Fields of The World model (CC BY 4.0). The well and its management are simulated.",
    ur: "صوبائی کراپ رپورٹنگ سروس کے سروے کاروں نے {month} میں اس کھیت کا دورہ کیا اور یہاں کی فصل {crop} درج کی (ایشیائی ترقیاتی بینک کا شائع کردہ زمینی تصدیقی سروے، CC BY 4.0)۔ یہ فارم وہی کھیت اور اس کے ساتھ کے وہ کھیت ہیں جن میں اس موسم میں یہی فصل ہے؛ ان کی حدود فیلڈز آف دی ورلڈ ماڈل (CC BY 4.0) نے سینٹینل-2 سے بنائیں۔ ٹیوب ویل اور اس کا انتظام فرضی ہیں۔",
  },
  pilot_pill: { en: "Pilot farm", ur: "پائلٹ فارم" },
  pilot_about: {
    en: "The pilot farm: a real farm whose own irrigation over the season was detected by radar.",
    ur: "پائلٹ فارم: ایک اصل فارم جس کی اپنی آبپاشی موسم بھر ریڈار سے معلوم کی گئی۔",
  },
  pilot_short: { en: "Jaranwala", ur: "جڑانوالہ" },
  rainfed_pill: { en: "Rain-fed: no well or canal", ur: "بارانی: نہ ٹیوب ویل نہ نہر" },
  rainfed_about: {
    en: "A barani farm lives on rain. Its own season is the no-irrigation line; the plans show what a tube well run by EvenField would change.",
    ur: "بارانی فارم بارش پر چلتا ہے۔ اس کا اپنا موسم بغیر آبپاشی کی لکیر ہے؛ منصوبے دکھاتے ہیں کہ ایون فیلڈ کے تحت چلنے والا ٹیوب ویل کیا بدلتا۔",
  },
  awd_pill: { en: "Paddy: safe wetting and drying", ur: "دھان: محفوظ گیلا اور خشک" },
  awd_about: {
    en: "On rice, EvenField plans safe alternate wetting and drying (AWD). It lets the standing water go and floods the field again before the water falls 15 cm below the surface, and keeps it flooded for two weeks after transplanting and from a week before to a week after flowering. Usual practice keeps standing water all season, flooding again as soon as it has gone.",
    ur: "دھان پر ایون فیلڈ محفوظ AWD (باری باری گیلا اور خشک کرنا) کا منصوبہ بناتا ہے: کھڑا پانی ختم ہونے دیتا ہے اور پانی سطح سے 15 سینٹی میٹر نیچے جانے سے پہلے کھیت کو دوبارہ پانی لگاتا ہے، اور پنیری لگانے کے بعد دو ہفتے اور پھول آنے سے ایک ہفتہ پہلے سے ایک ہفتہ بعد تک کھیت میں پانی کھڑا رکھتا ہے۔ عام طریقہ پورا موسم پانی کھڑا رکھتا ہے اور پانی ختم ہوتے ہی دوبارہ لگاتا ہے۔",
  },
  outside_pill: { en: "Outside the tested districts", ur: "جانچے گئے اضلاع سے باہر" },
  outside_about: {
    en: "The model was trained, calibrated and tested in ten districts of Punjab and Sindh. This farm is outside them, so its accuracy here has not been measured.",
    ur: "ماڈل کو پنجاب اور سندھ کے دس اضلاع میں تربیت دی گئی، پرکھا اور جانچا گیا۔ یہ فارم ان سے باہر ہے، اس لیے یہاں اس کی درستگی نہیں ماپی گئی۔",
  },
  hero_rainfed: {
    en: "Over {season}, rain alone secured {b0} of the expected {harvest} on this rain-fed farm; a tube well run by EvenField would have secured {b5}.",
    ur: "{season} میں اس بارانی فارم پر صرف بارش سے متوقع {harvest} کا {b0} محفوظ رہا؛ ایون فیلڈ کے تحت چلنے والے ٹیوب ویل سے {b5} محفوظ ہوتا۔",
  },
  week_plan: { en: "Week plan, {range}", ur: "ہفتے کا منصوبہ، {range}" },
  week_window: { en: "Replay of the plan issued {when}, for the 7 days to {end}.", ur: "{when} کو جاری منصوبے کا ری پلے، {end} تک کے 7 دن۔" },
  rainfed_week: {
    en: "This farm has no well or canal: the plan shows what a tube well run by EvenField would do this week.",
    ur: "اس فارم پر نہ ٹیوب ویل ہے نہ نہر: منصوبہ دکھاتا ہے کہ ایون فیلڈ کے تحت چلنے والا ٹیوب ویل اس ہفتے کیا کرتا۔",
  },
  data_age: { en: "Satellite image {n} days old", ur: "سیٹلائٹ تصویر {n} دن پرانی" },
  data_age_one: { en: "Satellite image 1 day old", ur: "سیٹلائٹ تصویر 1 دن پرانی" },
  data_age_zero: { en: "Satellite image of the plan's day", ur: "منصوبے کے دن کی سیٹلائٹ تصویر" },
  days_before: { en: "{n} days before the plan", ur: "منصوبے سے {n} دن پہلے" },
  days_before_one: { en: "1 day before the plan", ur: "منصوبے سے 1 دن پہلے" },
  days_before_zero: { en: "the plan's day", ur: "منصوبے کا دن" },
  age_note: {
    en: "Ages are counted from the plan's issue date, {date}. Green: up to 5 days, one Sentinel-2 revisit. Amber: 6 to 10 days. Red: older, when clouds have hidden the farm and the plan leans on radar and the weather forecast.",
    ur: "عمر منصوبہ جاری ہونے کی تاریخ، {date}، سے گنی جاتی ہے۔ سبز: 5 دن تک، یعنی سینٹینل-2 کا ایک چکر۔ نارنجی: 6 سے 10 دن۔ سرخ: اس سے پرانی، جب بادلوں نے فارم کو چھپا رکھا ہو اور منصوبہ ریڈار اور موسمی پیشگوئی پر چلے۔",
  },
  chance_scale: { en: "Chance that the unit is stressed that day", ur: "اس دن حصے میں کمی کا امکان" },
  drivers_line: {
    en: "Flooding on demand pumped on {n} days of the season: {mm} of water, {dp} of it drained below the roots.",
    ur: "ہر بار پورے کھیت کو پانی دینے کے طریقے میں موسم کے {n} دن پانی چلایا گیا: {mm} پانی، جس میں سے {dp} جڑوں سے نیچے بہہ گیا۔",
  },
  drivers_line_rice: {
    en: "Continuous flooding pumped on {n} days of the season: {mm} of water, {dp} of it lost to seepage through the bunds and percolation below the roots.",
    ur: "مسلسل کھڑے پانی کے طریقے میں موسم کے {n} دن پانی چلایا گیا: {mm} پانی، جس میں سے {dp} وٹوں سے رساؤ اور جڑوں سے نیچے بہاؤ میں ضائع ہوا۔",
  },
  drivers_line_nodp: {
    en: "Flooding on demand pumped on {n} days of the season: {mm} of water.",
    ur: "ہر بار پورے کھیت کو پانی دینے کے طریقے میں موسم کے {n} دن پانی چلایا گیا: {mm} پانی۔",
  },
  actual_line: {
    en: "This farm's actual season, detected by radar, secured {f} of the expected {harvest}; EvenField {b5}.",
    ur: "ریڈار سے معلوم اس فارم کے اصل موسم میں متوقع {harvest} کا {f} محفوظ رہا؛ ایون فیلڈ سے {b5}۔",
  },
  skill_in_use: {
    en: "In use: the physics-informed model, four copies trained on different districts and averaged ({v} on surface moisture).",
    ur: "استعمال میں: طبیعیات پر مبنی ماڈل، مختلف اضلاع پر تربیت یافتہ چار نسخوں کی اوسط (سطحی نمی پر {v})۔",
  },
  skill_clay_note: {
    en: "Plus Clay embeddings: frozen features from the Clay satellite model did not help at 40 m, so they are not used.",
    ur: "Clay ایمبیڈنگز: Clay سیٹلائٹ ماڈل کی خصوصیات سے 40 میٹر پر فائدہ نہیں ہوا، اس لیے یہ استعمال نہیں ہوتیں۔",
  },
  skill_forecast_note: {
    en: "Without the weather forecast: the same on surface moisture, which irrigation drives, but worse in the root zone ({a} against {b} mm error), so the forecast is used.",
    ur: "موسمی پیشگوئی کے بغیر: سطحی نمی پر برابر، جو آبپاشی سے بدلتی ہے، لیکن جڑوں کے حصے میں کمزور ({a} بمقابلہ {b} ملی میٹر غلطی)، اس لیے پیشگوئی استعمال ہوتی ہے۔",
  },
  share_whatsapp: { en: "Share on WhatsApp", ur: "واٹس ایپ پر بھیجیں" },

  // about this data, and the printable report
  about_button: { en: "About this data", ur: "اس ڈیٹا کے بارے میں" },
  about_what_t: { en: "What you are looking at", ur: "آپ کیا دیکھ رہے ہیں" },
  about_what: {
    en: "Each farm is a replay of a past season: Rabi 2025–26 for wheat, Kharif 2025 for cotton, maize and rice. EvenField planned it day by day from the satellite, weather and soil data it would have had each morning, and the plans were scored against what then happened. Nothing here is current advice.",
    ur: "ہر فارم ایک گزرے ہوئے موسم کا ری پلے ہے: گندم کے لیے ربیع 2025–26، کپاس، مکئی اور دھان کے لیے خریف 2025۔ ایون فیلڈ نے اسے دن بہ دن اُسی سیٹلائٹ، موسم اور مٹی کے ڈیٹا سے چلایا جو ہر صبح دستیاب ہوتا، اور منصوبوں کو بعد کے اصل حالات سے جانچا گیا۔ یہاں کچھ بھی موجودہ مشورہ نہیں۔",
  },
  about_compare_t: { en: "The comparison", ur: "موازنہ" },
  about_compare: {
    en: "Usual practice is flooding on demand: when any part of the farm is likely to need water, every unit is flooded with 75 mm, one after another, on the same well. On rice it keeps standing water, flooding again as soon as it has gone, and EvenField plans safe alternate wetting and drying. EvenField plans the same well and canal turns unit by unit, hour by hour. Both are replayed on the same farm, weather and well.",
    ur: "عام طریقہ ہر بار پورے کھیت کو پانی دینا ہے: جب فارم کے کسی حصے کو پانی کی ضرورت کا امکان ہو تو ہر حصے کو باری باری اسی ٹیوب ویل سے 75 ملی میٹر پانی دیا جاتا ہے۔ دھان پر یہ کھڑا پانی رکھتا ہے اور پانی ختم ہوتے ہی دوبارہ لگاتا ہے، اور ایون فیلڈ محفوظ AWD (باری باری گیلا اور خشک کرنا) کا منصوبہ بناتا ہے۔ ایون فیلڈ اسی ٹیوب ویل اور نہری باری کو حصہ بہ حصہ، گھنٹہ بہ گھنٹہ ترتیب دیتا ہے۔ دونوں کو ایک ہی فارم، موسم اور ٹیوب ویل پر دوبارہ چلایا جاتا ہے۔",
  },
  about_data_t: { en: "The data", ur: "ڈیٹا" },
  about_data: {
    en: "Sentinel-2 optical and Sentinel-1 radar images (Copernicus, through Microsoft Planetary Computer); weather from Open-Meteo (ECMWF forecasts and reanalysis); soil texture from SoilGrids; a crop map labelled from each field's own greenness and radar flood signal; the satellite basemap from EOX (Sentinel-2 cloudless). Twenty demonstration farms sit on field outlines from Fields of The World (CC BY 4.0), ten of them on fields that the provincial Crop Reporting Services surveyed in 2022-23 (the ground-truthing survey published by the Asian Development Bank, CC BY 4.0).",
    ur: "سینٹینل-2 آپٹیکل اور سینٹینل-1 ریڈار تصاویر (کوپرنیکس، مائیکروسافٹ پلینیٹری کمپیوٹر کے ذریعے)؛ اوپن میٹیو سے موسم (ECMWF پیشگوئیاں اور ری اینالیسس)؛ سوائل گرڈز سے مٹی کی ساخت؛ ہر کھیت کی اپنی ہریالی اور ریڈار پر پانی کے نشان سے بنا فصلوں کا نقشہ؛ EOX سے سیٹلائٹ نقشہ (سینٹینل-2 کلاؤڈ لیس)۔ بیس نمائشی فارم فیلڈز آف دی ورلڈ (CC BY 4.0) کی کھیتوں کی حدود پر ہیں، جن میں سے دس ان کھیتوں پر ہیں جن کا صوبائی کراپ رپورٹنگ سروس نے 2022-23 میں سروے کیا (ایشیائی ترقیاتی بینک کا شائع کردہ زمینی تصدیقی سروے، CC BY 4.0)۔",
  },
  about_model_t: { en: "The model", ur: "ماڈل" },
  about_model: {
    en: "ST-FusionNet, a physics-informed network, forecasts soil water 7 days ahead with calibrated ranges. Four copies trained on different districts are averaged. It was tested in Hafizabad and Sanghar, two districts it never saw; its accuracy is on the Accuracy tab.",
    ur: "ST-FusionNet، طبیعیات پر مبنی نیٹ ورک، مٹی کے پانی کی 7 دن آگے کی پیشگوئی پرکھی ہوئی حدود کے ساتھ کرتا ہے۔ مختلف اضلاع پر تربیت یافتہ چار نسخوں کی اوسط لی جاتی ہے۔ اسے حافظ آباد اور سانگھڑ میں جانچا گیا، جو اس نے کبھی نہیں دیکھے تھے؛ اس کی درستگی درستگی والے حصے میں ہے۔",
  },
  about_assume_t: { en: "Assumptions", ur: "مفروضے" },
  about_assume: {
    en: "Prices, yields, pump discharge and the crop's response to water are listed with their sources under All results.",
    ur: "قیمتیں، پیداوار، پمپ کا بہاؤ اور فصل کا پانی پر ردعمل اپنے ذرائع کے ساتھ تمام نتائج میں درج ہیں۔",
  },
  about_limits_t: { en: "Limits", ur: "حدود" },
  about_limits: {
    en: "The demonstration farms' wells and management are simulated, and the model is unproven outside its ten districts. Field trials on real farms are the next step.",
    ur: "نمائشی فارموں کے ٹیوب ویل اور انتظام فرضی ہیں، اور ماڈل اپنے دس اضلاع سے باہر ثابت شدہ نہیں۔ اصل فارموں پر تجربات اگلا قدم ہیں۔",
  },
  about_update: { en: "This farm's figures were exported on {date} (version {sha}).", ur: "اس فارم کے اعداد {date} کو برآمد کیے گئے (ورژن {sha})۔" },
  report_button: { en: "Report (PDF)", ur: "رپورٹ (PDF)" },
  report_print: { en: "Print or save as PDF", ur: "پرنٹ کریں یا PDF محفوظ کریں" },
  report_title: { en: "{name}: replay of {season}", ur: "{name}: {season} کا ری پلے" },
  report_figures: { en: "The season, against flooding on demand", ur: "موسم، ہر بار پورے کھیت کو پانی کے مقابلے میں" },
  report_plan: { en: "The week's plan", ur: "ہفتے کا منصوبہ" },
  report_cols: { en: "Unit|Start|End|Hours per killa|Depth, mm", ur: "حصہ|آغاز|اختتام|فی کلہ گھنٹے|گہرائی، ملی میٹر" },
  report_footer: {
    en: "From the EvenField dashboard, even-field-ai.vercel.app. A replay of a past season, not current advice.",
    ur: "ایون فیلڈ ڈیش بورڈ سے، even-field-ai.vercel.app۔ ایک گزرے ہوئے موسم کا ری پلے، موجودہ مشورہ نہیں۔",
  },
} as const;

export type Key = keyof typeof S;

const ARABIC = /[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]/;

/** In Urdu, a value with digits and no Arabic script (a number with its unit, a killa list) is wrapped in Unicode
 * isolates, so it reads left to right as one piece ("135 h", "99.9 %") inside the right-to-left sentence. */
export function iso(v: string | number, lang: Lang): string {
  const s = String(v);
  return lang === "ur" && /\d/.test(s) && !ARABIC.test(s) ? `\u2066${s}\u2069` : s;
}

/** Urdu inside an SVG chart, whose text runs left to right: wrapped in a right-to-left isolate, so a label that mixes
 * words and numbers keeps its Urdu order while the chart anchors it as one piece. */
export function rtl(s: string): string {
  return ARABIC.test(s) ? `\u2067${s}\u2069` : s;
}

export function t(key: Key, lang: Lang, params: Record<string, string | number> = {}): string {
  let s: string = S[key][lang];
  for (const [k, v] of Object.entries(params)) s = s.replaceAll(`{${k}}`, iso(v, lang));
  return s;
}

/** The raw template, for sentences assembled with React nodes in their placeholders. */
export const tpl = (key: Key, lang: Lang): string => S[key][lang];

const WORDS_EN = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
/** Small counts in words in English ("three of four"), digits in Urdu. */
export function count(n: number, lang: Lang, capital = false): string {
  if (lang === "ur" || n > 10) return String(n);
  const w = WORDS_EN[n];
  return capital ? w[0].toUpperCase() + w.slice(1) : w;
}

// names that arrive in the snapshot in English
const NAMES: Record<string, { en: string; ur: string }> = {
  "Jaranwala pilot farm": { en: "Jaranwala pilot farm", ur: "جڑانوالہ پائلٹ فارم" },
  Faisalabad: { en: "Faisalabad", ur: "فیصل آباد" },
  wheat: { en: "Wheat", ur: "گندم" },
  cotton: { en: "Cotton", ur: "کپاس" },
  maize: { en: "Maize", ur: "مکئی" },
  rice: { en: "Rice", ur: "دھان" },
  Punjab: { en: "Punjab", ur: "پنجاب" },
  Sindh: { en: "Sindh", ur: "سندھ" },
  "Khyber Pakhtunkhwa": { en: "Khyber Pakhtunkhwa", ur: "خیبر پختونخوا" },
  Balochistan: { en: "Balochistan", ur: "بلوچستان" },
  "Dera Ismail Khan": { en: "Dera Ismail Khan", ur: "ڈیرہ اسماعیل خان" },
  Nasirabad: { en: "Nasirabad", ur: "نصیر آباد" },
  Chakwal: { en: "Chakwal", ur: "چکوال" },
  Hafizabad: { en: "Hafizabad", ur: "حافظ آباد" },
  Sanghar: { en: "Sanghar", ur: "سانگھڑ" },
  "Rabi 2025-26": { en: "Rabi 2025–26", ur: "ربیع 2025–26" },
  "Kharif 2025": { en: "Kharif 2025", ur: "خریف 2025" },
};
export const localName = (v: string, lang: Lang) => NAMES[v]?.[lang] ?? v;

export const POLICY_NAME: Record<string, { en: string; ur: string }> = {
  B0: { en: "No irrigation", ur: "پانی نہیں" },
  B1: { en: "Calendar", ur: "کیلنڈر" },
  B2: { en: "Flooding on demand", ur: "ہر بار پورا کھیت" },
  F: { en: "This farm's actual season", ur: "اس فارم کا اصل موسم" },
  B3: { en: "v1 rule", ur: "پرانا اصول" },
  B4: { en: "Deterministic plan", ur: "یقینی منصوبہ" },
  B5: { en: "EvenField", ur: "ایون فیلڈ" },
  oracle: { en: "Perfect foresight", ur: "کامل علم" },
};

export const VARIANT_NAME: Record<string, { en: string; ur: string }> = {
  optical: { en: "Optical only", ur: "صرف آپٹیکل" },
  optical_sar: { en: "Optical and radar", ur: "آپٹیکل اور ریڈار" },
  fusion_data: { en: "Plus weather and soil", ur: "موسم اور مٹی کے ساتھ" },
  pi_fusion: { en: "Plus physics", ur: "طبیعیات کے ساتھ" },
  pi_fusion_clay: { en: "Plus Clay embeddings", ur: "Clay ایمبیڈنگز کے ساتھ" },
  pi_fusion_noforecast: { en: "Without the weather forecast", ur: "موسمی پیشگوئی کے بغیر" },
};
