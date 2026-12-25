"""Assumed inputs: the validated contents of ``configs/assumptions.yaml``.

Every default that v2 code uses lives in that file, with a value, a plausible range, a rationale and a source.
:func:`load` parses and validates it; :class:`Assumptions` gives typed access and supports overrides, so a
sensitivity run can change one value without touching the file. :func:`write_sensitivity` writes the WP6
sensitivity result back into an entry's ``sensitivity:`` line, editing that line only, so the file's comments
survive.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, field_validator

from evenfield.registry.store import ASSUMPTIONS_PATH


class Assumption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    value: float | int | str | bool | list[Any] | dict[str, Any]
    range: list[Any] | None = None
    rationale: str
    source: str
    used_by: list[str]
    sensitivity: dict[str, Any] | None = None

    @field_validator("range")
    @classmethod
    def _range_pair(cls, v: list[Any] | None) -> list[Any] | None:
        if v is not None and len(v) != 2:
            raise ValueError("range must be [low, high]")
        return v

    def in_range(self) -> bool:
        if self.range is None or not isinstance(self.value, (int, float)) or isinstance(self.value, bool):
            return True
        lo, hi = self.range
        return float(lo) <= float(self.value) <= float(hi)


def load(path: Path = ASSUMPTIONS_PATH) -> dict[str, Assumption]:
    """Parse and validate the assumptions file; names must be unique and numeric values inside their range."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    out: dict[str, Assumption] = {}
    for item in raw:
        a = Assumption(**item)
        if a.name in out:
            raise ValueError(f"duplicate assumption {a.name!r}")
        if not a.in_range():
            raise ValueError(f"assumption {a.name!r}: value {a.value} outside its range {a.range}")
        out[a.name] = a
    return out


class Assumptions(Mapping[str, Any]):
    """Read-only view of assumption values, with optional overrides (used by sensitivity runs)."""

    def __init__(self, items: dict[str, Assumption] | None = None, overrides: dict[str, Any] | None = None) -> None:
        self.items_ = items if items is not None else load()
        unknown = set(overrides or {}) - set(self.items_)
        if unknown:
            raise KeyError(f"unknown assumptions in overrides: {sorted(unknown)}")
        self.overrides = dict(overrides or {})

    def __getitem__(self, name: str) -> Any:
        if name in self.overrides:
            return self.overrides[name]
        return self.items_[name].value

    def __iter__(self) -> Iterator[str]:
        return iter(self.items_)

    def __len__(self) -> int:
        return len(self.items_)

    def meta(self, name: str) -> Assumption:
        return self.items_[name]

    def with_overrides(self, **values: Any) -> Assumptions:
        return Assumptions(self.items_, self.overrides | values)

    def as_config(self) -> dict[str, Any]:
        """Effective values, for the registry's config hash and run records."""
        return {k: self[k] for k in self.items_}


def write_sensitivity(name: str, payload: dict[str, Any], path: Path = ASSUMPTIONS_PATH) -> None:
    """Replace the ``sensitivity:`` line of entry ``name`` with ``payload`` in JSON flow style."""
    text = Path(path).read_text(encoding="utf-8")
    lines = text.split("\n")
    start = next((i for i, ln in enumerate(lines) if re.fullmatch(rf"- name: {re.escape(name)}\s*", ln)), None)
    if start is None:
        raise KeyError(f"no assumption named {name!r} in {path}")
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("- name:"):
            break
        if re.match(r"\s+sensitivity:", lines[i]):
            indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
            lines[i] = f"{indent}sensitivity: {json.dumps(payload, ensure_ascii=False)}"
            Path(path).write_text("\n".join(lines), encoding="utf-8")
            load(path)  # the edited file must still validate
            return
    raise KeyError(f"assumption {name!r} has no sensitivity line")
