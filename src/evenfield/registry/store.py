"""Results registry: an append-only JSON Lines file of every number EvenField reports.

Each line of ``results/registry.jsonl`` is one :class:`Entry`:
* ``key``, a dotted name such as ``season.b5_vs_b2.water_m3``;
* ``value``, plus an optional ``interval``;
* ``unit`` and a one-line ``description``;
* the ``run_id`` that produced it, the ``git_sha`` of the code (a ``-dirty`` suffix when tracked files had
  uncommitted changes), a ``config_hash`` of ``configs/assumptions.yaml`` plus the run's own configuration,
  and a ``timestamp`` in Pakistan time (UTC+5).

Entries are never edited or deleted. When a key is recorded again, the latest entry wins, so re-running a
pipeline step simply supersedes the earlier value while keeping the history. The snapshot, the API and the
documents read numbers only through :meth:`Registry.get` and :meth:`Registry.lookup`.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from evenfield.core.config import PROJECT_ROOT

REGISTRY_PATH = PROJECT_ROOT / "results" / "registry.jsonl"
ASSUMPTIONS_PATH = PROJECT_ROOT / "configs" / "assumptions.yaml"
PKT = timezone(timedelta(hours=5), "PKT")
KEY_RE = re.compile(r"^[a-z0-9_]+(\.[A-Za-z0-9_\-]+)+$")
Value = float | int | str | bool | list | None


@dataclass(frozen=True)
class Entry:
    key: str
    value: Value
    unit: str
    description: str
    interval: list[float] | None
    run_id: str
    git_sha: str
    config_hash: str
    timestamp: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, separators=(",", ":"))


def _clean(value: Any) -> Value:
    """JSON-safe value: numpy scalars to Python, floats checked finite, sequences to lists."""
    if hasattr(value, "item") and not isinstance(value, (list, tuple)):
        value = value.item() if getattr(value, "ndim", 0) == 0 else value.tolist()
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"registry values must be finite, got {value!r}")
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    raise TypeError(f"unsupported registry value type {type(value).__name__}")


@lru_cache(maxsize=1)
def git_sha() -> str:
    """HEAD commit, with ``-dirty`` when tracked files differ from it (untracked files are ignored)."""
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        return f"{sha}-dirty" if dirty else sha
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def config_hash(config: dict[str, Any] | None = None, assumptions_path: Path = ASSUMPTIONS_PATH) -> str:
    """12-hex digest of the assumptions file plus a run's own configuration (sorted JSON)."""
    h = hashlib.sha256()
    if assumptions_path.exists():
        h.update(assumptions_path.read_bytes())
    h.update(json.dumps(config or {}, sort_keys=True, default=str).encode("utf-8"))
    return h.hexdigest()[:12]


def now_pkt() -> str:
    return datetime.now(UTC).astimezone(PKT).isoformat(timespec="seconds")


def default_run_id() -> str:
    script = Path(sys.argv[0]).stem if sys.argv and sys.argv[0] else "python"
    return f"{script}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"


class Registry:
    """Append, look up and export registry entries (see the module docstring)."""

    def __init__(self, path: Path = REGISTRY_PATH) -> None:
        self.path = Path(path)

    # ------------------------------------------------------------------ writing
    @contextmanager
    def _lock(self, timeout_s: float = 60.0) -> Iterator[None]:
        """Exclusive lock file next to the registry, so parallel runs append whole lines."""
        lock = self.path.with_suffix(self.path.suffix + ".lock")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        while True:
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                break
            except (FileExistsError, PermissionError):
                # held by another writer; on Windows a lock file that another writer is deleting raises
                # PermissionError rather than FileExistsError, so both mean "busy, try again"
                if time.monotonic() - start > timeout_s:
                    try:  # a lock older than the timeout was left by a crashed process
                        if time.time() - lock.stat().st_mtime > timeout_s:
                            lock.unlink(missing_ok=True)
                            continue
                    except OSError:
                        continue
                    raise TimeoutError(f"registry lock {lock} held for more than {timeout_s:.0f} s") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            os.close(fd)
            lock.unlink(missing_ok=True)

    def record_many(
        self,
        items: Iterable[dict[str, Any]],
        run_id: str | None = None,
        config: dict[str, Any] | None = None,
        skip_unchanged: bool = True,
    ) -> list[Entry]:
        """Append several entries under one lock. Each item has key, value, unit, description[, interval].

        With ``skip_unchanged`` (the default), an item whose value, interval, unit and description equal the
        key's latest entry is not appended again, so re-running a verification does not bloat the history.
        """
        run = run_id or default_run_id()
        sha, chash, ts = git_sha(), config_hash(config), now_pkt()
        latest = self.latest() if skip_unchanged else {}
        entries = []
        for it in items:
            key = str(it["key"])
            if not KEY_RE.match(key):
                raise ValueError(f"invalid registry key {key!r}: use dotted lower-case names")
            interval = it.get("interval")
            e = Entry(
                key=key,
                value=_clean(it["value"]),
                unit=str(it.get("unit", "")),
                description=str(it.get("description", "")),
                interval=[float(_clean(v)) for v in interval] if interval is not None else None,
                run_id=run,
                git_sha=sha,
                config_hash=chash,
                timestamp=ts,
            )
            prev = latest.get(key)
            if prev is not None and (prev.value, prev.interval, prev.unit, prev.description) == (
                e.value,
                e.interval,
                e.unit,
                e.description,
            ):
                continue
            entries.append(e)
        if not entries:
            return []
        with self._lock(), open(self.path, "a", encoding="utf-8", newline="\n") as f:
            for e in entries:
                f.write(e.to_json() + "\n")
        return entries

    def record(
        self,
        key: str,
        value: Any,
        unit: str,
        description: str,
        interval: list[float] | tuple[float, float] | None = None,
        run_id: str | None = None,
        config: dict[str, Any] | None = None,
    ) -> Entry:
        item = {"key": key, "value": value, "unit": unit, "description": description, "interval": interval}
        written = self.record_many([item], run_id=run_id, config=config)
        return written[0] if written else self.get(key)  # unchanged: the existing entry stands

    # ------------------------------------------------------------------ reading
    def entries(self) -> list[Entry]:
        if not self.path.exists():
            return []
        out = []
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    out.append(Entry(**json.loads(line)))
        return out

    def latest(self) -> dict[str, Entry]:
        """The most recent entry for every key (file order, later lines win)."""
        out: dict[str, Entry] = {}
        for e in self.entries():
            out[e.key] = e
        return out

    def get(self, key: str) -> Entry:
        try:
            return self.latest()[key]
        except KeyError:
            raise KeyError(f"registry has no key {key!r}") from None

    def value(self, key: str) -> Value:
        return self.get(key).value

    def lookup(self, prefix: str) -> dict[str, Entry]:
        """Latest entries whose key equals ``prefix`` or starts with ``prefix.``."""
        p = prefix.rstrip(".")
        return {k: e for k, e in self.latest().items() if k == p or k.startswith(p + ".")}

    def export(self, prefixes: Iterable[str] | None = None, path: Path | None = None) -> dict[str, dict[str, Any]]:
        """``{key: {value, unit, interval, description, run_id, git_sha}}`` for the given prefixes (all if None)."""
        latest = self.latest()
        if prefixes is not None:
            keep: dict[str, Entry] = {}
            for p in prefixes:
                keep |= self.lookup(p)
            latest = keep
        out = {
            k: {
                "value": e.value,
                "unit": e.unit,
                "interval": e.interval,
                "description": e.description,
                "run_id": e.run_id,
                "git_sha": e.git_sha,
            }
            for k, e in sorted(latest.items())
        }
        if path is not None:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        return out
