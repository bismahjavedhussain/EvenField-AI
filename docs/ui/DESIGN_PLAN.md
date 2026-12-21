# Design plan: the EvenField command centre

EvenField is about water reaching wheat on canal-colony farms in Punjab. The farm is a grid of killas seen from orbit, a single tube well and a weekly canal turn decide which of them get water tonight, and the season is measured in wheat kept and diesel not burned. The interface takes its colours and its one bold image from that world, and everything else stays quiet.

## Principles

The farm is the one bold object: a field of blocks rising out of its own satellite image, the only deep, saturated surface on the page. Every number around it is set in type, not boxed, and each screen answers one question in the order a farmer or an adviser would ask it: what did EvenField do, what do I do tonight, how did the season go, why is this the better plan, can I trust it. Colour means one of two things, water the farm keeps or wheat at risk of drying, and nothing is coloured for decoration. Motion only ever shows the farm or its numbers changing: a day passing, water moving across a unit, one plan set beside another.

## Colour

Light is the default; dark follows the system setting. Both themes are built from the same tokens.

| Token | Name | Light | Dark | Role |
|---|---|---|---|---|
| `page` | Dust | `#F5F4F1` | `#141411` | The page: a soft, warm grey, never pure white or black |
| `surface` | Paper | `#FFFFFF` | `#1F1E1B` | Floating and grouping surfaces: the tab bar, the "Tonight" panel, popovers, sheets |
| `ink` | Ink | `#1A1916` | `#F1F0ED` | Text and numbers (17.6 : 1 on paper in light, 15.6 : 1 in dark) |
| `muted` | Stone | `#666560` | `#A7A6A2` | Labels and comparison lines (5.8 : 1 on paper, 5.3 : 1 on the page) |
| `water` | Canal blue | `#146EC3` | `#50A0EE` | EvenField and its savings: its lines, its bars, its tube-well water (5.2 : 1 on paper) |
| `neutral` | Silt | `#A4A39E` | `#76746F` | Every comparison: usual practice, the other plans, gridlines |

Supporting tokens: `fill` (`#EDEDEA` / `#2A2926`, the segmented-control track and inner groups), `hairline` (`#E0E0DD` / `#373734`), `gold` (the stress line: `#AA7E1A` / `#D7AE52`, 3.7 : 1 on paper), `canal` (the canal turn's silty jade: `#2F9380` / `#5CB4A1`) and `irrigating` (water on the blocks: `#2193E0` / `#46A6EF`).

**Stress ramp for the blocks.** Soil water used relative to the stress line runs from crop green to wheat gold to pale straw. Lightness rises steadily (OKLCH L 0.43, 0.53, 0.63, 0.72, 0.80, 0.88), so the ramp reads without colour vision, and a drying field looks the way drying wheat looks from orbit: paler.

| Soil water used ÷ stress line | 0 | 0.5 | 0.8 | 1.0 (the stress line) | 1.25 | 1.6 and above |
|---|---|---|---|---|---|---|
| Colour | `#345B35` | `#58773E` | `#8B8F3E` | `#C1A23A` | `#DDB966` | `#EBD69F` |

Blocks being irrigated take `irrigating` blue, a hue the ramp never uses.

**The map** is the one deep, rich surface. The farm's own Sentinel-2 scene sits under the blocks. The surroundings are desaturated and fade into the page through a soft radial mask, so no image edge is ever visible.

## Type

**Families.** The stack starts with `-apple-system, BlinkMacSystemFont`, so Apple devices render SF Pro natively (SF Pro cannot be shipped as a web font). Every other platform gets Inter, self-hosted through `next/font/local` with its optical-size axis and `font-optical-sizing: auto`, so large sizes use Inter's display cut. Urdu is set in Noto Nastaliq Urdu with its own line heights. There is one family for Latin text; no second display face.

**Inter or Geist.** Both were set at hero, number and label sizes in Chromium (`docs/ui/type_specimen.png`).
- Inter's display cut at 44–64 px has tighter, finer numerals and closely tracks SF Pro Display. The interface therefore looks the same on Windows and Android as on a Mac.
- Geist is wider and more geometric. Its voice is that of a developer tool, and it would make Apple devices and the rest diverge.

Inter it is (DECISIONS U01).

**Scale.** Sizes in px; line height after the slash.

| Role | Size | Weight | Tracking | Use |
|---|---|---|---|---|
| `numeral` | 56 / 56 | 700 | −0.035 em | The season's key figures on Overview: the only bold type |
| `display` | 40 / 46 | 600 | −0.022 em | The Overview sentence, the next action in "Tonight" |
| `stat` | 30 / 34 | 600 | −0.02 em | Supporting numbers (plan totals, the two ways EvenField wins) |
| `title` | 19 / 24 | 600 | −0.012 em | An element's name where it needs one |
| `body` | 15 / 22 | 400 | 0 | Sentences |
| `label` | 13 / 18 | 400 or 600 | 0 | Labels, comparison lines, controls |
| `caption` | 12 / 16 | 400 | 0.005 em | Axis ticks and direct labels: the smallest size anywhere |

Urdu uses the same roles with Nastaliq line heights: display 32 / 64, body 15 / 32, label 13 / 28.

**Details.** Every number uses tabular lining figures. Sentence case everywhere, with no all-caps and no small labels above headings. Units sit a size smaller than their number and in `muted`.

## Layout

The grid is 1440 × 900 with 56 px margins and 12 columns of 88.7 px on 24 px gutters. The rhythm is 8 px.
- **Top bar:** 64 px, leaving 836 px for content.
- **Content padding:** 24 px at the top and 32 px at the bottom, so every tab composes into 780 px without scrolling.
- **Hierarchy:** size and space come first.
- **Surfaces:** only where grouping helps (the tab bar, "Tonight", popovers, sheets).
- **Radii follow hierarchy:** sheet 20, panel 16, inner group 12, control 10, chip 8.
- **Shadows:** only on floating elements (popovers, sheets, the tab bar's selected segment).

```
SHELL (all tabs)
+--------------------------------------------------------------------------------------------------+
| EvenField   Jaranwala pilot farm v     [ Overview | This week | Season | Compare | Accuracy ]   o Data 10 Mar  EN | اردو |
+--------------------------------------------------------------------------------------------------+
  farm switcher: popover with district, crop, area, units, issue time      o = freshness, popover
```

```
OVERVIEW: what has EvenField done for this farm?                              1 hero + 4 elements
+-- cols 1-5 -------------------------+  +-- cols 6-12 -----------------------------------------+
| EvenField saved 13,652 m3 of        |  |                                                      |
| water and Rs 88,360 of diesel       |  |          the 3D farm, today, fading into the page    |
| this season, and secured 99.9 %     |  |                                                      |
| of the expected wheat.   (display)  |  |                                                      |
|                                     |  |                                                      |
| Next irrigation  U1, Tuesday 06:00, |  |                                                      |
| 3 hours a killa                     |  |                                                      |
+-------------------------------------+  +------------------------------------------------------+
  13,652 m3          Rs 88,360          754 kg             99.9 %            (numeral row, no boxes)
  Water saved        Diesel saved       CO2 avoided        Yield secured
  20 % less than     281 L less than    less than          this farm's actual
  flooding on demand flooding on demand flooding on demand season: 89.1 %
+-- cols 1-8: water used through the season -------------+   Rs 1,926 a acre        (cols 9-12)
|                               usual practice 68,769 m3 |   ahead of flooding on demand
|                 ____/~~~~~  } saved 13,652 m3          |   [====|=========] Rs 595 to 5,626
|  ______/~~~~~~~~            EvenField 55,117 m3        |   ahead in all 12 assumption runs
+--------------------------------------------------------+
```

```
THIS WEEK: what should the farmer do, and when?                               1 hero + 3 elements
+-- cols 1-8: the 3D farm (hero) ------------------------+  +-- cols 9-12: Tonight -------------+
|                                                        |  | Next                              |
|                                                        |  | U1 starts Tuesday 06:00 (display) |
|                                                        |  | 3 hours a killa, 75 mm            |
|                                                        |  | [ Diesel | Grid | Solar ] canal o |
|  > Play   Tue  Wed  Thu  Fri  Sat  Sun  Mon  Tue       |  | 135 h     283.5 L    Rs 89,019    |
+--------------------------------------------------------+  | Three of four units watered...    |
+-- cols 1-8: the plan, by unit -------------------------+  | ( Farmer's message )   -> sheet   |
| U1 ====                         night shading | now    |  +-----------------------------------+
| U2      ======                                         |  +-- chance of stress this week -----+
| U4               =====                                 |  | U1 ..:::  U2 ...  U3 ....  U4 ::  |
| U3                     ======                          |  +-----------------------------------+
+--------------------------------------------------------+
```

```
SEASON: how did the whole season go?                                          1 hero + 4 elements
+-- cols 1-8: soil water through Rabi 2025-26 (hero) ----+  +-- cols 9-12: the farm -------------+
| stress line ..........................................  |  |                                   |
|        usual practice ---   EvenField ___               |  |   the 3D farm, season mode        |
| irrigation  | | |      |||       | |                    |  |   ( Play the season )             |
+--------------------------------------------------------+  +-----------------------------------+
+-- cols 1-6: water used per month ----+ +-- cols 7-9: diesel cost --+ +-- cols 10-12: CO2 ------+
|  Dec   Jan   Feb   Mar   Apr         | |  cumulative, two lines    | |  cumulative, two lines  |
|  saved 9,679 13,448  (12,837 more) ..| |                           | |                         |
+--------------------------------------+ +---------------------------+ +-------------------------+
```

```
COMPARE: why is this the better plan?                                         1 hero + 3 elements
+-- cols 1-7: water used against wheat at risk (hero) ---+  +-- cols 8-12: two ways it wins -----+
| wheat at risk (log)                                    |  | Against flooding on demand        |
|  o no irrigation                                       |  |   20 %        Rs 88,360           |
|        o actual season                                 |  |   less water  less diesel         |
|            o calendar                                  |  | Against this farm's actual season |
|                     v1 rule o--> * EvenField           |  |   99.9 %      4.17 maunds         |
|  better: less water,          o usual practice         |  |   yield       more wheat an acre  |
|  less wheat at risk  (corner)      water used ->       |  +-----------------------------------+
+--------------------------------------------------------+  +-- scenarios: 3 small panels ------+
+-- cols 1-7: usual practice | EvenField, same day -----+  | Rs 4,544   Rs 775     Rs 2,499    |
|   (one deck.gl instance, two views, draggable divider)  |  +-----------------------------------+
+--------------------------------------------------------+
```

```
ACCURACY: can these numbers be trusted?                                       1 hero + 4 elements
+-- cols 1-7: calibration in never-seen districts (hero) -+ +-- cols 8-12: forecast skill ------+
| 90 % target ..........|.................................| | by model variant, deployed marked |
| surface moisture   o 92 %   Hafizabad o  Sanghar o      | +-----------------------------------+
| canopy water       o 89 %                               | +-- data freshness -----------------+
| root-zone water    o 91 %                               | | Sentinel-1 8 Mar, Sentinel-2      |
+---------------------------------------------------------+ | 5 Mar, forecast 10 Mar 06:00      |
+-- cols 1-7: value per acre across each assumption ------+ | ( All results )      -> sheet     |
|  tornado, all bars right of zero                        | +-----------------------------------+
+---------------------------------------------------------+ +-- assumptions, compact list ------+
```

**The farm across tabs.**
- **One instance:** a single deck.gl canvas lives in the shell and moves between tabs as a shared element: right half on Overview, the large left hero on This week, a right panel on Season, the bottom split view on Compare.
- **Accuracy:** the farm fades out, because that tab has no use for it.
- **Placement:** each tab reserves a slot, and the canvas animates its frame to that slot.

**Copy budget.** At most about 60 words of visible body copy per tab. Explanations open from the term they explain (a dotted underline on "stress line", "yield secured", "flooding on demand"), not from an icon on every title.

## Motion

Durations and easings are tokens, used everywhere:
- `--ease-out` `cubic-bezier(0.22, 1, 0.36, 1)` and `--ease-in-out` `cubic-bezier(0.65, 0, 0.35, 1)`;
- `--dur-hover` 140 ms, `--dur-pop` 180 ms, `--dur-tab` 250 ms, `--dur-day` 350 ms, `--dur-frame` 450 ms, `--dur-data` 500 ms, `--dur-camera` 900 ms.

| Where | What moves | Duration |
|---|---|---|
| Changing tab | the content crossfades with an 8 px shift; the farm moves to its new slot as one element | 250 ms, frame 450 ms |
| Sheets, popovers, tooltips | scale from their origin (0.96 to 1) with a fade | 180 ms |
| A toggle that changes data | lines morph and numbers tween | 500 ms |
| Scrubbing or playing a day | the blocks ease heights and colours; charts move their cursor with the map | 350 ms |
| Irrigation | water-blue passes across the unit's blocks from its head (the side water enters), then heights settle | 900 ms |
| Camera presets and unit focus | an eased move | 900 ms |
| First load only | the blocks rise, staggered from the centre | under 1 s |

Nothing loops, auto-plays or auto-rotates, and no element enters on its own. With reduced motion, changes are instant or a plain fade.

## Review against the generic defaults

The first draft of this plan was checked against the list of generic tells in the brief. These parts read like the default any dashboard would get, and were changed:

1. **Four KPI cards in a row** became a typographic row with no boxes. The numbers are set in the `numeral` role on one baseline, each with its label and its comparison in plain words, separated by space alone.
2. **Apple's system blue** (`#0071E3`) as the accent became canal blue (`#146EC3`), a deeper water tone that belongs to EvenField rather than to iOS or to a stock SaaS theme.
3. **Every chart in a white rounded card with a soft shadow** became charts sitting on the page. Surfaces are kept for the tab bar, "Tonight", popovers and sheets, radii follow hierarchy, and shadows appear only on floating elements.
4. **A small label above every element and a subtitle under every title** became a title only where a chart needs naming, phrased as what it shows ("Water used through the season"), with no subtitles.
5. **An ⓘ on every title** became explanations attached to the term they explain.
6. **Legends under charts** became direct labels at line ends and on bars. No chart emphasises more than two series.
7. **A near-black dark theme with one bright accent** became a warm charcoal theme that keeps both meanings (water and wheat) and lets the satellite map carry the richness.
8. **Staggered fade-up entrances on tab change** became one crossfade for the tab's content, plus the farm moving as a single shared element.
9. **"Open the farmer's message →"** became a plain button, "Farmer's message", with no arrow.
10. **Highlighted numbers inside the hero sentence** became a sentence in one colour and weight. The numbers carry it on their own.
