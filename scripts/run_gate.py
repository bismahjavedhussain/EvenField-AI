"""Run the repository's quality gate and record how long each step takes.

Steps, in order:
* ``--fast``: pytest, ``ruff check``, ``ruff format --check``;
* ``--frontend``: the fast steps plus ``npm run typecheck`` and ``npm run build`` in ``frontend/``;
* ``--full`` (default): the fast steps, ``verify_phase1.py`` to ``verify_phase4.py`` (phase 3 with
  ``--reuse``, which scores the saved runs instead of retraining), ``verify_v2.py`` when it exists, and
  the frontend steps.

Each step's console output goes to ``outputs/v2/gate/<timestamp>/<step>.log``. A summary JSON with the exit
codes and durations is written next to the logs. The script exits non-zero if any step fails, and it keeps
running the remaining steps so one failure does not hide another.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def steps(mode: str) -> list[tuple[str, list[str], Path]]:
    npm = shutil.which("npm") or "npm"
    fast = [
        ("pytest", [PY, "-m", "pytest", "-q"], ROOT),
        ("ruff_check", [PY, "-m", "ruff", "check", "."], ROOT),
        ("ruff_format", [PY, "-m", "ruff", "format", "--check", "."], ROOT),
    ]
    frontend = [
        ("npm_typecheck", [npm, "run", "typecheck"], ROOT / "frontend"),
        ("npm_build", [npm, "run", "build"], ROOT / "frontend"),
    ]
    verify = [
        ("verify_phase1", [PY, "scripts/verify_phase1.py"], ROOT),
        ("verify_phase2", [PY, "scripts/verify_phase2.py"], ROOT),
        ("verify_phase3", [PY, "scripts/verify_phase3.py", "--reuse"], ROOT),
        ("verify_phase4", [PY, "scripts/verify_phase4.py"], ROOT),
    ]
    if (ROOT / "scripts" / "verify_v2.py").exists():
        verify.append(("verify_v2", [PY, "scripts/verify_v2.py"], ROOT))
    if mode == "fast":
        return fast
    if mode == "frontend":
        return fast + frontend
    return fast + verify + frontend


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--fast", action="store_const", dest="mode", const="fast")
    group.add_argument("--frontend", action="store_const", dest="mode", const="frontend")
    group.add_argument("--full", action="store_const", dest="mode", const="full")
    ap.add_argument("--only", nargs="*", help="run only these step names")
    args = ap.parse_args()
    mode = args.mode or "full"

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_dir = ROOT / "outputs" / "v2" / "gate" / stamp
    out_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ | {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}

    results = []
    for name, cmd, cwd in steps(mode):
        if args.only and name not in args.only:
            continue
        t = time.perf_counter()
        with open(out_dir / f"{name}.log", "w", encoding="utf-8", errors="replace") as log:
            proc = subprocess.run(cmd, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
        dt = time.perf_counter() - t
        results.append({"step": name, "exit_code": proc.returncode, "seconds": round(dt, 1)})
        status = "PASS" if proc.returncode == 0 else f"FAIL ({proc.returncode})"
        print(f"{name:<15} {status:<10} {dt:7.1f} s", flush=True)

    summary = {
        "mode": mode,
        "timestamp_utc": stamp,
        "python": sys.version.split()[0],
        "steps": results,
        "total_seconds": round(sum(r["seconds"] for r in results), 1),
        "passed": all(r["exit_code"] == 0 for r in results),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(
        f"{'total':<15} {'PASS' if summary['passed'] else 'FAIL':<10} {summary['total_seconds']:7.1f} s  -> {out_dir}"
    )
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
