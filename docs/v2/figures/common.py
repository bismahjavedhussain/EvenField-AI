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
WATER = "#3fb6e8"
SAVINGS = "#5cc98b"
COST = "#e9a23b"
ASSETS = ROOT / "docs" / "assets"

__all__ = ["ASSETS", "COST", "GRID", "INK", "INK2", "ROOT", "SAVINGS", "SURFACE", "UNIT_COLORS", "WATER", "_style"]
