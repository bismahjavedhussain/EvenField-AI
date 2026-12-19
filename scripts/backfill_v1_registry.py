"""Backfill the v1 headline numbers into results/registry.jsonl from the artefacts the v1 checks wrote.

Equivalent to the registry step at the end of ``verify_phase3.py`` and ``verify_phase4.py``. Unchanged values
are not appended again.
"""

from __future__ import annotations

from evenfield.registry import Registry
from evenfield.registry.v1_backfill import record_phase3, record_phase4


def main() -> int:
    reg = Registry()
    n3 = record_phase3(reg)
    n4 = record_phase4(reg)
    keys = [k for k in reg.latest() if k.startswith("v1.")]
    print(f"appended {n3} phase-3 and {n4} phase-4 entries; registry holds {len(keys)} v1 keys")
    return 0 if keys else 1


if __name__ == "__main__":
    raise SystemExit(main())
