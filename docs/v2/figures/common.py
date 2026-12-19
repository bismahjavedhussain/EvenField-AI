"""Shared style for the v2 figures: the v1 dark tokens, plus the v2 accents for water, savings and cost."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from evenfield.viz.phase1_figure import GRID, INK, INK2, SURFACE, _style  # noqa: E402

UNIT_COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05"]  # validated categorical order (v1 zone palette)
# the interface's accents (frontend/lib/colors.ts), one per quantity and used everywhere
WATER = "#4aa3ff"
SAVINGS = "#5cc98b"
COST = "#c58cf2"
CANAL = "#7ad7c7"
RAW_LINE = "#ffc23f"
RAIN = "#7fb6e0"
GREY = "#b3b3b3"
POLICY_COLORS = {
    "B0": "#6b6b6b",
    "B1": "#8f8f8f",
    "B2": "#b3b3b3",
    "F": "#d9a45b",
    "B3": "#9887ef",
    "B4": "#7fb6e0",
    "B5": SAVINGS,
    "oracle": "#efefef",
}
POLICY_NAMES = {
    "B0": "B0 no irrigation",
    "B1": "B1 calendar",
    "B2": "B2 usual practice",
    "F": "F observed practice",
    "B3": "B3 v1 rule",
    "B4": "B4 deterministic",
    "B5": "B5 EvenField",
    "oracle": "oracle (bound)",
}
ASSETS = ROOT / "docs" / "assets"


def registry():
    """The latest value of every registry key."""
    from evenfield.registry import Registry

    return Registry().latest()


__all__ = [
    "ASSETS",
    "CANAL",
    "COST",
    "GREY",
    "GRID",
    "INK",
    "INK2",
    "POLICY_COLORS",
    "POLICY_NAMES",
    "RAIN",
    "RAW_LINE",
    "ROOT",
    "SAVINGS",
    "SURFACE",
    "UNIT_COLORS",
    "WATER",
    "_style",
    "registry",
]
