"""Farmer advisories in English and Urdu: WhatsApp text plus audio-ready SSML scripts.

Design rules for advice read on a phone in a field:
* one line per zone, ordered by urgency; numbers rounded to what a farmer can act on (5 mm, 10 L/acre,
  0.25 h); dates written as weekday plus day number;
* the uncertainty stated as the chance of crop water stress, not hidden;
* the water and money saved compared with the usual 75 mm flood, stated only when positive;
* the audio script uses W3C SSML 1.1 (https://www.w3.org/TR/speech-synthesis11/) with ``xml:lang``
  "ur-PK" or "en-PK", short sentences and pauses, so any SSML text-to-speech engine can voice it.
"""

from __future__ import annotations

from datetime import date
from xml.sax.saxutils import escape

from evenfield.engine.prescription_engine import FieldPlan, ZonePrescription

WEEKDAY_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
WEEKDAY_UR = ("پیر", "منگل", "بدھ", "جمعرات", "جمعہ", "ہفتہ", "اتوار")


def day_label(iso: str | None, lang: str) -> str:
    if not iso:
        return ""
    d = date.fromisoformat(iso[:10])
    return f"{WEEKDAY_UR[d.weekday()]} {d.day}" if lang == "ur" else f"{WEEKDAY_EN[d.weekday()]} {d.day}"


def _hours(h: float) -> str:
    q = round(h * 4) / 4
    return f"{q:g}"


def _thousands(x: float) -> str:
    return f"{round(x):,}"


def zone_line(z: ZonePrescription, lang: str = "en", energy: str | None = None) -> str:
    p = max(z.stress_probability) if z.stress_probability else 0.0
    solar_days = energy == "solar" and z.source != "canal" and z.pump_days > 1.0
    split = z.irrigate and z.deficit_mm - z.net_mm >= 5.0  # deficit deeper than one capped irrigation refills
    if lang == "ur":
        if not z.irrigate:
            extra = " زمین گیلی ہے، ابھی پانی نہ دیں۔" if any("wet" in n for n in z.notes) else ""
            return f"حصہ {z.label} ({z.area_acres:g} ایکڑ): اس ہفتے پانی کی ضرورت نہیں۔{extra}"
        src = "نہری باری پر" if z.source == "canal" else f"ٹیوب ویل {_hours(z.pump_hours)} گھنٹے چلائیں"
        if solar_days:
            src += f" (دن کی دھوپ میں تقریباً {round(z.pump_days)} دن)"
        return (
            f"حصہ {z.label} ({z.area_acres:g} ایکڑ): {day_label(z.irrigate_by_date, 'ur')} تک پانی دیں، "
            f"{z.gross_mm:.0f} ملی میٹر (تقریباً {_thousands(z.litres_per_acre)} لیٹر فی ایکڑ)، {src}۔ "
            + (f"کل کمی {z.deficit_mm:.0f} ملی میٹر ہے، باقی پانی اگلی باری پر۔ " if split else "")
            + f"پانی کی کمی کا امکان {round(100 * p)} فیصد۔"
        )
    if not z.irrigate:
        extra = " Soil is wet: do not irrigate now." if any("wet" in n for n in z.notes) else ""
        return f"Zone {z.label} ({z.area_acres:g} ac): no irrigation needed this week.{extra}"
    src = "on your canal turn" if z.source == "canal" else f"run the tube well {_hours(z.pump_hours)} h"
    if solar_days:
        src += f" (about {round(z.pump_days)} days of daylight pumping)"
    return (
        f"Zone {z.label} ({z.area_acres:g} ac): irrigate by {day_label(z.irrigate_by_date, 'en')}, {z.gross_mm:.0f} mm "
        f"(~{_thousands(z.litres_per_acre)} L/acre), {src}. "
        + (f"The deficit is {z.deficit_mm:.0f} mm: the rest follows on a later turn. " if split else "")
        + f"Stress risk {round(100 * p)}%."
    )


def advisory_text(plan: FieldPlan, lang: str = "en") -> str:
    lines: list[str] = []
    if lang == "ur":
        lines.append(f"ایون فیلڈ آبپاشی مشورہ: {plan.field_name}")
        lines.append(f"تاریخ: {day_label(plan.issue_date, 'ur')} ({plan.issue_date})")
    else:
        lines.append(f"EvenField irrigation advice: {plan.field_name}")
        lines.append(f"Issued {day_label(plan.issue_date, 'en')} ({plan.issue_date})")
    lines += [zone_line(z, lang, plan.energy) for z in plan.zones]
    lines += summary_lines(plan, lang)
    return "\n".join(lines)


def summary_lines(plan: FieldPlan, lang: str = "en") -> list[str]:
    """Plan-level lines: savings against the usual flood and the solar guardrail."""
    t = plan.totals
    lines: list[str] = []
    if t.get("zones_to_irrigate", 0) and t.get("saved_m3", 0) > 0:
        if lang == "ur":
            money = f" اور {_thousands(t['saved_pkr'])} روپے" if t.get("saved_pkr", 0) > 0 else ""
            lines.append(
                f"75 ملی میٹر کی عام آبپاشی کے مقابلے میں بچت: {_thousands(t['saved_m3'])} مکعب میٹر پانی{money}۔"
            )
        else:
            money = f" and Rs {_thousands(t['saved_pkr'])}" if t.get("saved_pkr", 0) > 0 else ""
            lines.append(f"Saving vs the usual 75 mm flood: {_thousands(t['saved_m3'])} m³ of water{money}.")
    cap = plan.capacity or {}
    if cap and not cap.get("feasible", True):
        lines.append(
            f"تمام حصوں کے لیے ٹیوب ویل تقریباً {cap['days_of_pumping']:g} دن چلانا ہوگا: آج ہی حصہ "
            f"{cap['start_with']} سے شروع کریں، اور نہری باری اس ہفتے ہو تو پہلے وہ پانی لگائیں۔"
            if lang == "ur"
            else f"All zones need about {cap['days_of_pumping']:g} days of pumping: start today with zone "
            f"{cap['start_with']}, and use your canal turn first if it falls this week."
        )
    if plan.energy == "solar" and t.get("zones_to_irrigate", 0):
        lines.append(
            "سولر ٹیوب ویل: پانی مفت ہے مگر زیادہ پانی دینے سے سیم و تھور کا خطرہ بڑھتا ہے۔"
            if lang == "ur"
            else "Solar well: the water is free, but extra water raises waterlogging and salinity risk."
        )
    return lines


def advisory_ssml(plan: FieldPlan, lang: str = "ur") -> str:
    """Audio-ready script: one sentence per zone with pauses (SSML 1.1)."""
    xml_lang = "ur-PK" if lang == "ur" else "en-PK"
    sentences = [escape(s) for s in advisory_text(plan, lang).split("\n") if s.strip()]
    body = '<break time="500ms"/>'.join(f"<s>{s}</s>" for s in sentences)
    return (
        f'<speak version="1.1" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{xml_lang}">'
        f'<p><prosody rate="95%">{body}</prosody></p></speak>'
    )
