"""Annotated field map cards (PNG) for WhatsApp: zones coloured by urgency, with Urdu or English actions.

The card is 1080 x 1350 px (4:5 portrait), which displays uncropped in WhatsApp chat previews. Urdu is
set in Noto Nastaliq Urdu and shaped by Pillow's libraqm layout (right-to-left, ``language="ur"``),
so ligatures and the Nastaliq baseline render correctly; ``PIL.features.check("raqm")`` must be True.
Colours follow the EvenField dark tokens: an ordinal urgency ramp (brown, then orange, then light
orange), with blue reserved for wet or waterlogging-risk zones. Identity is never carried by colour
alone, because every zone also carries a direct text label.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, features
from shapely.geometry import shape

from evenfield.core.config import PROJECT_ROOT
from evenfield.core.projection import reproject
from evenfield.engine.advisory import day_label, summary_lines, zone_line
from evenfield.engine.prescription_engine import FieldPlan, ZonePrescription

FONT_DIR = PROJECT_ROOT / "assets" / "fonts"
URDU_FONT = FONT_DIR / "NotoNastaliqUrdu-wght.ttf"
LATIN_FONT = FONT_DIR / "NotoSans-wdth-wght.ttf"

PAGE, SURFACE, INK, INK2, GRID = "#0b0b0b", "#191919", "#efefef", "#9c9c9c", "#303030"
URGENCY = {"now": "#ffa156", "week": "#cd632d", "none": "#75442e", "wet": "#338ced"}
LEGEND = {
    "en": {
        "now": "irrigate within 2 days",
        "week": "irrigate this week",
        "none": "no irrigation needed",
        "wet": "wet soil: do not irrigate",
    },
    "ur": {
        "now": "دو دن میں پانی دیں",
        "week": "اس ہفتے پانی دیں",
        "none": "پانی کی ضرورت نہیں",
        "wet": "زمین گیلی ہے: پانی نہ دیں",
    },
}
W, H = 1080, 1350


def urgency(z: ZonePrescription) -> str:
    if not z.irrigate:
        return "wet" if any("wet" in n for n in z.notes) else "none"
    return "now" if (z.irrigate_by_lead or 99) <= 2 else "week"


def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    layout = ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
    return ImageFont.truetype(str(path), size, layout_engine=layout)


def _text(
    draw: ImageDraw.ImageDraw, xy: tuple[float, float], s: str, lang: str, size: int, fill: str, anchor_ltr: str = "la"
) -> None:
    if lang == "ur":
        draw.text(
            (W - xy[0], xy[1]), s, font=_font(URDU_FONT, size), fill=fill, direction="rtl", language="ur", anchor="ra"
        )
    else:
        draw.text(xy, s, font=_font(LATIN_FONT, size), fill=fill, anchor=anchor_ltr)


def _wrap(s: str, font: ImageFont.FreeTypeFont, width: int, lang: str) -> list[str]:
    words, lines, cur = s.split(" "), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        kw = {"direction": "rtl", "language": "ur"} if lang == "ur" else {}
        if font.getlength(trial, **kw) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render_card(plan: FieldPlan, zones_geojson: dict[str, Any], lang: str = "ur") -> bytes:
    """PNG bytes of the advisory card. ``zones_geojson`` features carry ``zone_id`` matching the plan."""
    im = Image.new("RGB", (W, H), PAGE)
    d = ImageDraw.Draw(im)
    pad = 56
    # header
    if lang == "ur":
        _text(d, (pad, 44), f"ایون فیلڈ آبپاشی مشورہ: {plan.field_name}", "ur", 40, INK)
        _text(d, (pad, 112), f"{day_label(plan.issue_date, 'ur')} · اگلے 7 دن کی پیشگوئی", "ur", 28, INK2)
    else:
        _text(d, (pad, 48), f"EvenField irrigation advice: {plan.field_name}", "en", 38, INK)
        _text(d, (pad, 106), f"Issued {day_label(plan.issue_date, 'en')} · 7-day forecast", "en", 28, INK2)

    # map panel
    box = (pad, 214, W - pad, 214 + 560)
    d.rounded_rectangle(box, radius=18, fill=SURFACE)
    feats = zones_geojson.get("features", [])
    by_id = {z.zone_id: z for z in plan.zones}
    if feats:
        geoms = [shape(f["geometry"]) for f in feats]
        lon, lat = geoms[0].representative_point().coords[0]
        epsg = 32600 + int((lon + 180) // 6) + 1 if lat >= 0 else 32700 + int((lon + 180) // 6) + 1
        utm = [reproject(g, 4326, epsg) for g in geoms]
        minx = min(g.bounds[0] for g in utm)
        miny = min(g.bounds[1] for g in utm)
        maxx = max(g.bounds[2] for g in utm)
        maxy = max(g.bounds[3] for g in utm)
        inner = 36
        sx = (box[2] - box[0] - 2 * inner) / max(maxx - minx, 1e-6)
        sy = (box[3] - box[1] - 2 * inner) / max(maxy - miny, 1e-6)
        s = min(sx, sy)
        ox = box[0] + inner + ((box[2] - box[0] - 2 * inner) - s * (maxx - minx)) / 2
        oy = box[1] + inner + ((box[3] - box[1] - 2 * inner) - s * (maxy - miny)) / 2

        def px(x: float, y: float) -> tuple[float, float]:
            return ox + (x - minx) * s, oy + (maxy - y) * s

        anchors: list[tuple[float, float, str]] = []
        for f, g in zip(feats, utm, strict=True):
            z = by_id.get(str(f["properties"].get("zone_id")))
            color = URGENCY[urgency(z)] if z else GRID
            polys = g.geoms if g.geom_type == "MultiPolygon" else [g]
            for p in polys:
                d.polygon([px(*c) for c in p.exterior.coords], fill=color, outline=PAGE, width=4)
                for hole in p.interiors:
                    d.polygon([px(*c) for c in hole.coords], fill=SURFACE)
            if z:
                label = f"{z.label} · {z.gross_mm:.0f} mm" if z.irrigate else z.label
                anchors.append((*px(*g.representative_point().coords[0]), label))
        f_lab = _font(LATIN_FONT, 30)
        placed: list[tuple[float, float, float, float]] = []
        for cx, cy, label in anchors:  # labels after all polygons, nudged to the nearest free slot in the map box
            hw = f_lab.getlength(label) / 2 + 12
            for dx, dy in ((0, 0), (0, 56), (0, -56), (0, 112), (0, -112), (hw, 0), (-hw, 0), (hw, 56), (-hw, -56)):
                x, y = cx + dx, cy + dy
                rect = (x - hw, y - 24, x + hw, y + 24)
                inside = (
                    rect[0] >= box[0] + 8 and rect[2] <= box[2] - 8 and rect[1] >= box[1] + 8 and rect[3] <= box[3] - 8
                )
                clear = all(
                    rect[2] + 6 < q[0] or q[2] + 6 < rect[0] or rect[3] + 6 < q[1] or q[3] + 6 < rect[1] for q in placed
                )
                if inside and clear:
                    break
            placed.append(rect)
            d.rounded_rectangle(rect, radius=10, fill=PAGE)
            d.text((x, y), label, font=f_lab, fill=INK, anchor="mm")

    # legend (only the classes present)
    y = box[3] + 26
    present = [k for k in ("now", "week", "none", "wet") if any(urgency(z) == k for z in plan.zones)]
    x = pad
    for k in present:
        label = LEGEND[lang][k]
        if lang == "ur":
            f_leg = _font(URDU_FONT, 24)
            tw = f_leg.getlength(label, direction="rtl", language="ur")
            d.rounded_rectangle((W - x - 26, y + 8, W - x, y + 34), radius=6, fill=URGENCY[k])
            d.text((W - x - 38, y), label, font=f_leg, fill=INK2, direction="rtl", language="ur", anchor="ra")
            x += int(tw) + 80
        else:
            f_leg = _font(LATIN_FONT, 24)
            d.rounded_rectangle((x, y + 6, x + 26, y + 32), radius=6, fill=URGENCY[k])
            d.text((x + 38, y), label, font=f_leg, fill=INK2)
            x += int(f_leg.getlength(label)) + 80

    # zone actions
    y += 70
    size = 30 if lang == "ur" else 28
    f_body = _font(URDU_FONT if lang == "ur" else LATIN_FONT, size)
    line_h = int(size * (2.05 if lang == "ur" else 1.45))
    for z in plan.zones:
        for ln in _wrap(zone_line(z, lang, plan.energy), f_body, W - 2 * pad, lang):
            if y > H - 130:
                break
            _text(d, (pad, y), ln, lang, size, INK)
            y += line_h
        y += 10
    f_small = _font(URDU_FONT if lang == "ur" else LATIN_FONT, size - 4)
    for s in summary_lines(plan, lang):
        for ln in _wrap(s, f_small, W - 2 * pad, lang):
            if y > H - 110:
                break
            _text(d, (pad, y), ln, lang, size - 4, INK2)
            y += int(line_h * 0.9)

    foot = "Contains modified Copernicus Sentinel data 2026 · Weather: Open-Meteo.com (CC BY 4.0) · EvenField AI"
    d.text((pad, H - 48), foot, font=_font(LATIN_FONT, 18), fill=INK2)
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


# ================================================================== v2: units with their times
UNIT_COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05"]  # validated categorical order (v1 palette)


def render_card_v2(
    plan: dict, units_geojson: dict[str, Any], killas_geojson: dict[str, Any], lang: str = "ur"
) -> bytes:
    """1080 x 1350 PNG: irrigation units coloured by identity, each labelled with its first start time and depth,
    the killa grid, and the hour-by-hour actions below (the v2 advisory text)."""
    from evenfield.engine.advisory import advisory_text_v2

    im = Image.new("RGB", (W, H), PAGE)
    d = ImageDraw.Draw(im)
    pad = 56
    text = advisory_text_v2(plan, lang, max_actions=6).split("\n")
    _text(d, (pad, 44 if lang == "ur" else 48), text[0], lang, 38, INK)
    _text(d, (pad, 108), text[1], lang, 26, INK2)
    box = (pad, 200, W - pad, 200 + 560)
    d.rounded_rectangle(box, radius=18, fill=SURFACE)
    feats = units_geojson.get("features", [])
    geoms = [shape(f["geometry"]) for f in feats]
    kgeoms = [shape(f["geometry"]) for f in killas_geojson.get("features", [])]
    if geoms:
        lon, _ = geoms[0].representative_point().coords[0]
        epsg = 32600 + int((lon + 180) // 6) + 1
        utm = [reproject(g, 4326, epsg) for g in geoms]
        kutm = [reproject(g, 4326, epsg) for g in kgeoms]
        minx = min(g.bounds[0] for g in utm)
        miny = min(g.bounds[1] for g in utm)
        maxx = max(g.bounds[2] for g in utm)
        maxy = max(g.bounds[3] for g in utm)
        inner = 30
        s = min((box[2] - box[0] - 2 * inner) / (maxx - minx), (box[3] - box[1] - 2 * inner) / (maxy - miny))
        ox = box[0] + inner + ((box[2] - box[0] - 2 * inner) - s * (maxx - minx)) / 2
        oy = box[1] + inner + ((box[3] - box[1] - 2 * inner) - s * (maxy - miny)) / 2

        def px(x: float, y: float) -> tuple[float, float]:
            return ox + (x - minx) * s, oy + (maxy - y) * s

        first = {}
        for a in plan.get("actions", []):
            first.setdefault(a["unit_id"], a)
        for i, g in enumerate(utm):
            polys = g.geoms if g.geom_type == "MultiPolygon" else [g]
            for p in polys:
                d.polygon([px(*c) for c in p.exterior.coords], fill=UNIT_COLORS[i % 4], outline=PAGE, width=4)
                for hole in p.interiors:
                    d.polygon([px(*c) for c in hole.coords], fill=SURFACE)
        for kg in kutm:  # the killa grid on top, thin
            for p in kg.geoms if kg.geom_type == "MultiPolygon" else [kg]:
                d.line([px(*c) for c in p.exterior.coords], fill="#0b0b0b", width=1)
        f_lab = _font(LATIN_FONT, 27)
        placed: list[tuple[float, float, float, float]] = []
        for f, g in zip(feats, utm, strict=True):
            uid = f["properties"]["unit_id"]
            a = first.get(uid)
            label = f"{uid} · {a['start'][11:16]} · {a['gross_mm']:.0f} mm" if a else f"{uid} · —"
            cx, cy = px(*g.representative_point().coords[0])
            hw = f_lab.getlength(label) / 2 + 12
            for dx, dy in ((0, 0), (0, 52), (0, -52), (hw, 0), (-hw, 0), (0, 104), (0, -104)):
                x, y = cx + dx, cy + dy
                rect = (x - hw, y - 22, x + hw, y + 22)
                inside = (
                    rect[0] >= box[0] + 6 and rect[2] <= box[2] - 6 and rect[1] >= box[1] + 6 and rect[3] <= box[3] - 6
                )
                clear = all(
                    rect[2] + 6 < q[0] or q[2] + 6 < rect[0] or rect[3] + 6 < q[1] or q[3] + 6 < rect[1] for q in placed
                )
                if inside and clear:
                    break
            placed.append(rect)
            d.rounded_rectangle(rect, radius=10, fill=PAGE)
            d.text((x, y), label, font=f_lab, fill=INK, anchor="mm")
    y = box[3] + 30
    size = 27 if lang == "ur" else 25
    f_body = _font(URDU_FONT if lang == "ur" else LATIN_FONT, size)
    line_h = int(size * (2.0 if lang == "ur" else 1.42))
    for s_line in text[2:]:
        for ln in _wrap(s_line, f_body, W - 2 * pad, lang):
            if y > H - 100:
                break
            _text(d, (pad, y), ln, lang, size, INK if s_line[:1].isdigit() else INK2)
            y += line_h
        y += 6
    foot = "Contains modified Copernicus Sentinel data 2026 · Weather: Open-Meteo.com (CC BY 4.0) · EvenField AI"
    d.text((pad, H - 48), foot, font=_font(LATIN_FONT, 18), fill=INK2)
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
