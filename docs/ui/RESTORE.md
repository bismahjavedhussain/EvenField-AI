# Returning to the interface before the redesign

The command centre as it stood before the presentation-layer redesign is preserved in two places that point at the same commit, `a52c191`:

- the annotated tag `ui-before-redesign`;
- the branch `archive/ui-before-redesign`.

That commit is the v2 interface (branch `v2` at `f059581`) plus the restyle that preceded the redesign. Neither the tag nor the branch is ever moved or deleted.

## To look at it

```bash
git fetch origin --tags
git switch --detach ui-before-redesign
cd frontend
npm install
npm run build
python -m http.server 3000 -d out   # then open http://localhost:3000/
```

Return to the redesign with `git switch ui-redesign`.

## To restore it on a branch

```bash
git switch -c restore/ui ui-before-redesign
```

The redesign changes only the presentation layer (`frontend/`, the derived figures added by `scripts/export_snapshot_v2.py` under `derived.*` keys, and the documents in `docs/ui/`). Models, scheduler and season replay are untouched, so the restored interface reads the same snapshot.

Screenshots of the interface before the redesign are in [`docs/ui/before/`](before/).
