# Interface redesign: progress

Branch `ui-redesign`, started from `v2`. The previous interface is preserved at tag `ui-before-redesign` (see [RESTORE.md](RESTORE.md)). Decisions are in [DECISIONS.md](DECISIONS.md).

current_step: 3

## Step 1. Preserve the current version and capture it
- [x] Commit the uncommitted restyle to `archive/ui-before-redesign` and push it (a52c191)
- [x] Annotated tag `ui-before-redesign` pushed and confirmed with `git ls-remote origin`
- [x] `ui-redesign` created from the tag and pushed; `docs/ui/RESTORE.md` written
- [x] Playwright added; `npm run shots` serves the static export and captures with WebGL available
- [x] The current interface captured into `docs/ui/before/` (3D canvas checked non-blank)

## Step 2. Results review
- [x] Comparison table against usual practice (B2), this farm's actual season (F) and the v1 rule (B3)
- [x] Derived figures added to the exporter under `derived.*` keys, exported and tested
- [x] `docs/ui/RESULTS_REVIEW.md` written (wins, non-wins with causes and backend fixes, inconsistencies)
- [x] Headline set fixed in DECISIONS.md

## Step 3. Design plan
- [x] `docs/ui/DESIGN_PLAN.md` (colour, type, layout wireframes, motion, principles)
- [x] Inter and Geist compared at hero, number and label sizes; choice recorded
- [x] Plan reviewed against the generic defaults; changes recorded

## Step 4. Design system
- [ ] Tokens for both themes, type scale, spacing, radii, elevation, motion
- [ ] Primitives: shell, tab bar, surface, stat, segmented control, toggle, popover, sheet, tooltip
- [ ] Chart primitives: axis, line, area, bar, dot, crosshair, direct label, overflow menu

## Step 5. The five tabs
- [ ] Overview
- [ ] This week
- [ ] Season
- [ ] Compare
- [ ] Accuracy
- [ ] Top bar (wordmark, farm switcher, tabs, language, freshness), Urdu throughout
- [ ] Old components and styles deleted

## Step 6. The 3D farm
- [ ] One persistent deck.gl instance with shared-element moves between tabs
- [ ] Composition: fitted three-quarter view, masked and desaturated surroundings
- [ ] Blocks, lighting, ground lines, non-overlapping unit pills
- [ ] Motion: arrival, day easing, irrigation wave, camera presets
- [ ] Interaction: hover lift and tooltip, unit focus, inertia, arrow keys
- [ ] Compare: two synchronised views with a draggable divider

## Step 7. Motion
- [ ] Tab crossfade, sheet and popover scale, number tweens and line morphs, synced scrubbing, reduced motion

## Step 8. QA rounds
- [ ] Round 1
- [ ] Round 2
- [ ] Round 3 (compared with `docs/ui/before/`; one element removed per tab)

## Step 9. Finish
- [ ] README screenshots updated
- [ ] `docs/ui/REDESIGN_REPORT.md`
- [ ] Run marked complete; branch pushed; draft pull request into `v2`
