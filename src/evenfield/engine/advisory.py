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


# ================================================================== v2: hour-by-hour plans in killas
ENERGY_UR = {"diesel": "ڈیزل", "grid": "بجلی", "solar": "سولر"}


def when_label(iso: str, lang: str) -> str:
    """'Tue 10, 06:00' from an ISO local time ('2026-03-10T06:00+05:00')."""
    d = date.fromisoformat(iso[:10])
    hhmm = iso[11:16]
    wd = WEEKDAY_UR[d.weekday()] if lang == "ur" else WEEKDAY_EN[d.weekday()][:3]
    return f"{wd} {d.day}، {hhmm}" if lang == "ur" else f"{wd} {d.day}, {hhmm}"


def killa_span(labels: list[str], lang: str) -> str:
    """Killa labels as a farmer reads them: up to four listed, otherwise the first three ... the last (count)."""
    sep = "، " if lang == "ur" else ", "
    if len(labels) <= 4:
        return sep.join(labels)
    return f"{sep.join(labels[:3])} … {labels[-1]} ({len(labels)})"


def _when_note(act: dict, lang: str) -> str:
    """' (night)' for a run of up to 12 h that falls mostly between 18:00 and 06:00, ' (day and night)' for a longer
    run, which pumps through the night; empty otherwise."""
    if act["hours"] > 12:
        return " (دن رات)" if lang == "ur" else " (day and night)"
    h0, h1 = int(act["start"][11:13]), int(act["end"][11:13])
    if h0 >= 18 or h0 < 6 or h1 <= 6:
        return " (رات)" if lang == "ur" else " (night)"
    return ""


def _inches(mm: float) -> str:
    return f"{mm / 25.4:.1f}".rstrip("0").rstrip(".")


def action_line(i: int, act: dict, lang: str) -> str:
    killas = killa_span(act["killa_labels"], lang)
    start, end = when_label(act["start"], lang), when_label(act["end"], lang)
    note = _when_note(act, lang)
    if lang == "ur":
        src = "نہری باری" if act["source"] == "canal" else "ٹیوب ویل"
        return (
            f"{i}. حصہ {act['unit_id']} · کلے {killas}: {src} {start} سے {end} تک{note}، "
            f"پورے کلے کو تقریباً {act['hours_per_killa']:g} گھنٹے ({_inches(act['gross_mm'])} انچ)۔"
        )
    src = "canal turn" if act["source"] == "canal" else "tube well"
    return (
        f"{i}. {act['unit_id']} · killas {killas}: {src} {start} → {end}{note}, "
        f"about {act['hours_per_killa']:g} h per full killa ({act['gross_mm']:.0f} mm, {_inches(act['gross_mm'])} in)."
    )


def advisory_text_v2(plan: dict, lang: str = "en", max_actions: int = 8) -> str:
    """WhatsApp text for a v2 plan (one entry of the snapshot's ``plans``)."""
    lines: list[str] = []
    issued = plan["issued"]
    energy = plan["energy"]
    if lang == "ur":
        lines.append(f"ایون فیلڈ آبپاشی منصوبہ: {plan['field_name']}")
        lines.append(f"{when_label(issued, 'ur')} · {ENERGY_UR.get(energy, energy)} ٹیوب ویل · 1 کیوسک")
    else:
        lines.append(f"EvenField irrigation plan: {plan['field_name']}")
        lines.append(f"Issued {when_label(issued, 'en')} · {energy} tube well · 1 cusec")
    acts = plan.get("actions", [])
    canal = [a for a in acts if a["source"] == "canal"]
    if canal:
        c = canal[0]
        units = ", ".join(sorted({a["unit_id"] for a in canal}))
        lines.append(
            f"نہری باری {when_label(c['start'], 'ur')} سے {when_label(c['end'], 'ur')} تک: پہلے یہ پانی حصہ {units} پر لگائیں۔"
            if lang == "ur"
            else f"Canal turn {when_label(c['start'], 'en')} → {when_label(c['end'], 'en')}: use it first, on {units}."
        )
    for i, a in enumerate([a for a in acts if a["source"] != "canal"][:max_actions], start=1):
        lines.append(action_line(i, a, lang))
    rest = len([a for a in acts if a["source"] != "canal"]) - max_actions
    if rest > 0:
        lines.append(f"… مزید {rest} مرحلے ایپ میں دیکھیں۔" if lang == "ur" else f"… {rest} more steps in the app.")
    if not acts:
        lines.append("اس ہفتے پانی کی ضرورت نہیں۔" if lang == "ur" else "No irrigation needed this week.")
    nxt = plan.get("next_canal_turn")
    if nxt:
        lines.append(
            f"اگلی نہری باری: {when_label(nxt, 'ur')}۔"
            if lang == "ur"
            else f"Next canal turn: {when_label(nxt, 'en')}."
        )
    # totals arrive as registry-keyed values ({"value": ..., "registry_key": ...}) in the snapshot, plain numbers in tests
    t = {k: (v.get("value") if isinstance(v, dict) else v) for k, v in plan.get("totals", {}).items()}
    usual = plan.get("usual", {})
    if t.get("pump_hours", 0):
        fuel = f"، تقریباً {t['fuel_l']:g} لیٹر ڈیزل" if lang == "ur" and t.get("fuel_l") else ""
        fuel_en = f", about {t['fuel_l']:g} L diesel" if lang == "en" and t.get("fuel_l") else ""
        if lang == "ur":
            lines.append(f"اس ہفتے: ٹیوب ویل {t['pump_hours']:g} گھنٹے{fuel}، {_thousands(t['energy_cost_pkr'])} روپے۔")
            if usual:
                lines.append(f"عام طریقہ: {usual['pump_hours']:g} گھنٹے، {_thousands(usual['energy_cost_pkr'])} روپے۔")
        else:
            lines.append(f"This week: {t['pump_hours']:g} pump hours{fuel_en}, Rs {_thousands(t['energy_cost_pkr'])}.")
            if usual:
                lines.append(f"Usual practice: {usual['pump_hours']:g} h, Rs {_thousands(usual['energy_cost_pkr'])}.")
    risk = plan.get("stress_by_unit")
    if risk:
        parts = [f"{u} {_pct(p, lang)}" for u, p in risk.items()]
        lines.append(
            f"منصوبے پر عمل کریں تو اس ہفتے پانی کی کمی کا امکان: {'، '.join(parts)}۔"
            if lang == "ur"
            else f"Chance of crop water stress this week if you follow the plan: {', '.join(parts)}."
        )
    if acts:
        lines.append(
            "اگر آدھ انچ سے زیادہ بارش ہو یا تیز ہوا چلے تو پانی روک دیں اور اگلے حصے پر جائیں۔"
            if lang == "ur"
            else "If more than half an inch of rain falls or a strong wind blows, stop and move to the next unit."
        )
    if energy == "solar" and acts:
        lines.append(
            "سولر ٹیوب ویل: پانی مفت ہے مگر زیادہ پانی دینے سے سیم و تھور کا خطرہ بڑھتا ہے۔"
            if lang == "ur"
            else "Solar well: the water is free, but extra water raises waterlogging and salinity risk."
        )
    return "\n".join(lines)


def _pct(p: float, lang: str) -> str:
    """A sample frequency as a percentage; below 1 % or above 99 % it is a bound, not a certainty."""
    unit = " فیصد" if lang == "ur" else "%"
    if p < 0.01:
        return f"<1{unit}" if lang == "en" else f"1{unit} سے کم"
    if p > 0.99:
        return f">99{unit}" if lang == "en" else f"99{unit} سے زیادہ"
    return f"{round(100 * p)}{unit}"


def advisory_ssml_v2(plan: dict, lang: str = "ur") -> str:
    xml_lang = "ur-PK" if lang == "ur" else "en-PK"
    sentences = [escape(s) for s in advisory_text_v2(plan, lang).split("\n") if s.strip()]
    body = '<break time="500ms"/>'.join(f"<s>{s}</s>" for s in sentences)
    return (
        f'<speak version="1.1" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{xml_lang}">'
        f'<p><prosody rate="95%">{body}</prosody></p></speak>'
    )
