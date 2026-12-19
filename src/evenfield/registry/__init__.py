"""Results registry and assumed inputs (v2).

* :mod:`evenfield.registry.store`: the append-only results registry (``results/registry.jsonl``). Every number
  the API, the interface and the documents show is read from it.
* :mod:`evenfield.registry.assumptions`: the validated assumed inputs (``configs/assumptions.yaml``).
"""

from evenfield.registry.assumptions import Assumption, Assumptions, load, write_sensitivity
from evenfield.registry.store import REGISTRY_PATH, Entry, Registry, config_hash, git_sha

__all__ = [
    "REGISTRY_PATH",
    "Assumption",
    "Assumptions",
    "Entry",
    "Registry",
    "config_hash",
    "git_sha",
    "load",
    "write_sensitivity",
]
