"""Stable names and plain-language labels (English and Urdu) for every probability EvenField reports.

The API, the snapshot and the interface use these names; the labels are what a farmer or agronomist reads.
"""

from __future__ import annotations

from typing import TypedDict


class Label(TypedDict):
    en: str
    ur: str
    en_short: str
    ur_short: str
    unit: str


PROBABILITY_NAMES: dict[str, Label] = {
    "unit_stressed": {
        "en": "Chance that the unit is stressed: at least a tenth of its area past the stress line (RAW)",
        "ur": "امکان کہ اس حصے میں پانی کی کمی ہو: اس کے کم از کم دسویں حصے کی نمی دباؤ کی حد (RAW) سے نیچے چلی جائے",
        "en_short": "chance this unit is stressed",
        "ur_short": "اس حصے میں پانی کی کمی کا امکان",
        "unit": "probability",
    },
    "unit_average_stressed": {
        "en": "Chance that the unit's average root-zone depletion passes the stress line (RAW)",
        "ur": "امکان کہ اس حصے کی اوسط جڑوں کی نمی کی کمی دباؤ کی حد (RAW) سے بڑھ جائے",
        "en_short": "chance this unit's average is stressed",
        "ur_short": "اس حصے کی اوسط میں پانی کی کمی کا امکان",
        "unit": "probability",
    },
    "any_patch_stressed": {
        "en": "Chance that some part of the unit (any 40 m patch) passes the stress line",
        "ur": "امکان کہ حصے کا کوئی بھی ٹکڑا (40 میٹر) دباؤ کی حد سے بڑھ جائے",
        "en_short": "chance part of this unit is stressed",
        "ur_short": "حصے کے کسی ٹکڑے میں کمی کا امکان",
        "unit": "probability",
    },
    "share_of_field_stressed": {
        "en": "Expected share of the field above the stress line",
        "ur": "کھیت کا متوقع حصہ جو دباؤ کی حد سے اوپر ہو",
        "en_short": "share of the field stressed",
        "ur_short": "کھیت کا کمی والا حصہ",
        "unit": "share",
    },
    "field_average_stressed": {
        "en": "Chance that the field's average depletion passes the stress line",
        "ur": "امکان کہ پورے کھیت کی اوسط کمی دباؤ کی حد سے بڑھ جائے",
        "en_short": "chance the field average is stressed",
        "ur_short": "کھیت کی اوسط میں کمی کا امکان",
        "unit": "probability",
    },
    "days_until_first_stress": {
        "en": "Days until the unit is first stressed (a tenth of its area past the stress line)",
        "ur": "حصے میں پہلی بار پانی کی کمی ہونے میں دن (اس کے دسویں حصے کا دباؤ کی حد سے گزرنا)",
        "en_short": "days until stress",
        "ur_short": "کمی شروع ہونے میں دن",
        "unit": "days",
    },
    "expected_stress_days": {
        "en": "Expected stress-days (days units spend stressed, weighted by their share of the farm)",
        "ur": "متوقع کمی کے دن (حصوں میں کمی کے دن، فارم میں ان کے رقبے کے تناسب سے)",
        "en_short": "expected stress-days",
        "ur_short": "کمی کے متوقع دن",
        "unit": "days",
    },
}
