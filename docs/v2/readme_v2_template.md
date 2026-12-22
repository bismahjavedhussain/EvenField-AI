## v2: hour-by-hour plans in killas, scored over a whole season

![The EvenField command centre: Overview](docs/assets/ui_overview.png)

<p align="center"><img src="docs/assets/ui_week.png" width="49%" alt="This week: the farm, tonight's action and the plan by unit"> <img src="docs/assets/ui_compare.png" width="49%" alt="Compare: water against wheat at risk, and the farm under both plans"></p>
<p align="center"><img src="docs/assets/ui_season.png" width="49%" alt="Season: soil water against the stress line, playing on the farm"> <img src="docs/assets/ui_urdu.png" width="49%" alt="This week in Urdu"></p>

The command centre has five tabs, each answering one question: what EvenField did for this farm (Overview), what to do and when (This week), how the season went (Season), why this is the better plan (Compare), and whether the numbers can be trusted (Accuracy). It works in English and Urdu, in light and dark themes. The design rules are in [DESIGN.md](DESIGN.md), and the redesign record is in [docs/ui/](docs/ui/REDESIGN_REPORT.md).

v2 turns the forecast into a plan a farmer can follow and measures what it is worth. The full write-up is [docs/TECHNICAL_PAPER_V2.md](docs/TECHNICAL_PAPER_V2.md), and the build record is in [docs/v2/](docs/v2/PROGRESS.md).

**What is new**
- **Joint probabilities.** Weather, soil state and soil properties are sampled together and coupled to the calibrated forecasts by ensemble copula coupling, so every named probability agrees with every other. In the two never-seen districts it beats independent and comonotone coupling on both proper scores.
- **Killas and irrigation units.** The farm's {{units.killas.n|int}} killas (one-acre canal-colony plots) form four contiguous units of {{units.k4.U1.acres|f1}}, {{units.k4.U2.acres|f1}}, {{units.k4.U3.acres|f1}} and {{units.k4.U4.acres|f1}} acres.
- **An hour-by-hour plan.** A MILP (HiGHS) schedules one tube well and the weekly canal turn for diesel, grid and solar wells, and the full FAO-56 simulator picks the plan to issue. The farmer gets killas, hours per killa and clock times, in Urdu or English.
- **A season replay.** Rabi 2025-26 is replayed for every policy, against both a usual-practice rule and the farmer's own radar-detected irrigation, with five scenarios, sensitivity runs on five assumptions and repeated sampling seeds. Agronomic rules (a crown-root water, no water in the last two weeks) apply to every planning policy. Every number comes from `results/registry.jsonl`, and every default from `configs/assumptions.yaml`.

**Season result** (pilot farm, diesel well, against usual practice):

| Water saved | Diesel saved | CO₂ avoided | Days with no unit stressed | Wheat protected | Net value |
|---|---|---|---|---|---|
| {{season.b5_vs_b2.water_m3|int}} m³ ({{season.b5_vs_b2.water_pct|f1}} %) | {{season.b5_vs_b2.diesel_l|int}} L ({{season.b5_vs_b2.energy_pkr|pkr}}) | {{season.b5_vs_b2.co2_kg|int}} kg | {{season.b5_vs_b2.days_all_units_served_b5|pct}} (usual practice {{season.b5_vs_b2.days_all_units_served_b2|pct}}) | {{season.b5_vs_b2.wheat_maunds_per_acre|f3}} maunds/acre | {{season.b5_vs_b2.rupees_per_acre|pkr}} per acre |

Across paired sampling seeds the net value ranges from {{season.seeds.b5_vs_b2.rupees_per_acre.min|pkr}} to {{season.seeds.b5_vs_b2.rupees_per_acre.max|pkr}} per acre. Against the farmer's observed practice (radar-detected dates), EvenField uses {{season.b5_vs_f.water_m3|abs_int}} m³ {{season.b5_vs_f.water_m3|lessmore}} water and protects {{season.b5_vs_f.wheat_maunds_per_acre|f2}} maunds/acre, an upper bound because radar can miss events. Every scenario and both ends of the six assumptions varied are in the paper. In the pilot week (10 March 2026), EvenField's plan used the same water as usual practice; the gain was the order of the units.

**Run it**

```bash
python scripts/run_pilot_week.py        # pilot week, six supply variants (about 17 min)
python scripts/run_season.py            # season replay, scenarios, sensitivity (about 50 min on 6 processes)
python scripts/season_outputs.py        # season series, totals and registry entries
python scripts/export_snapshot_v2.py    # snapshot v2 and companion files for the interface
python scripts/render_docs.py           # paper, this section and the model-card addendum from the registry
python scripts/verify_v2.py             # end-to-end checks
cd frontend && npm install && npm run build && python -m http.server 3000 -d out
# views: /?tab=week  /?tab=season  /?tab=compare&cday=90  /?tab=accuracy  /?lang=ur
```

The API serves the same document at `GET /v1/fields/{id}/snapshot?schema=2`; schema 1 is still the default.

**Restore v1.** v1 is the tag `v1-final` on `main`. To rebuild its command centre, see [docs/RESTORE_V1.md](docs/RESTORE_V1.md).
