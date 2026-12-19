# Restoring EvenField AI v1

v2 is developed only on the `v2` branch. `main` and the tag `v1-final` keep v1 exactly as it was verified on 19 December 2026.

| Item | Value |
|---|---|
| Tag | `v1-final`: annotated tag object `e0e294928a6758d1777e788344d1107dd1f87135`, pointing at commit `f606397956a931a355f85ea2a53567799b2aa624` |
| Branch | `main` at the same commit. v2 never commits to `main` |
| Local backup | `D:\EvenField-backups\v1-2026-12-19\` |

## What the backup holds

| Path in the backup | Content | Check made on 19 Dec 2026 |
|---|---|---|
| `evenfield-v1.bundle` | the whole git history: every branch, the tag and `origin/main` | `git bundle verify` reported a complete history |
| `data\` | the v1 caches, site cubes, checkpoints and field analyses | 1,043 files, 13,775,390,760 bytes, identical to the source |
| `outputs\` | the v1 figures, metrics and reports | 60 files, 12,199,827 bytes, identical to the source |
| `robocopy_*.log` | the copy logs | |

## Return to v1

**1. Code.** Either option works:

```powershell
git switch main        # main is v1 and is never changed by v2
# or, detached at the tag:
git switch --detach v1-final
```

**2. Data.** Restore this only if v1 caches or outputs were changed or lost. v2 writes only to `data\v2\` and `outputs\v2\`.

```powershell
robocopy "D:\EvenField-backups\v1-2026-12-19\data"    "D:\EvenField AI\data"    /E
robocopy "D:\EvenField-backups\v1-2026-12-19\outputs" "D:\EvenField AI\outputs" /E
```

**3. Interface.** Rebuild it:

```powershell
cd frontend; npm install; npm run build; python -m http.server 3000 -d out
```

**4. Checks.** Run them as in the main README:

```powershell
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python scripts\verify_phase4.py
```

## Rebuild from the bundle alone

Use this if the repository itself is lost:

```powershell
git clone "D:\EvenField-backups\v1-2026-12-19\evenfield-v1.bundle" EvenField-AI
cd EvenField-AI; git switch --detach v1-final
```

Then copy `data\` and `outputs\` from the backup into the new clone.
