"""Command line for the farm catalogue.

python -m evenfield.farms list
python -m evenfield.farms demo                              # place the demonstration farms
python -m evenfield.farms demo --survey                     # the farms on fields the crop survey visited
python -m evenfield.farms add --name "My farm" --boundary farm.geojson [--district D --province P] [--energy grid]
python -m evenfield.farms remove FARM                       # a farm you added, with its local data and results
python -m evenfield.farms run FARM [FARM ...] [--date 2026-03-10 ... | --date auto] [--no-season] [--no-export] [--workers 3]
python -m evenfield.farms export                            # dashboard documents and the static farm list
python -m evenfield.farms report [--check]                  # the results table in docs/farms/COVERAGE.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from evenfield.farms.catalogue import Catalogue, Farm, new_farm_id, site_for


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m evenfield.farms", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    demo = sub.add_parser("demo")
    demo.add_argument("--crop", default="wheat", choices=["wheat", "cotton", "maize", "rice"])
    demo.add_argument(
        "--fields", action="store_true", help="place the farms on real field outlines (evenfield.farms.fields)"
    )
    demo.add_argument(
        "--survey",
        action="store_true",
        help="place the farms on fields the crop survey visited (evenfield.farms.surveyed)",
    )
    add = sub.add_parser("add")
    add.add_argument("--name", required=True)
    add.add_argument("--boundary", type=Path, required=True, help="GeoJSON file with the farm polygon (WGS84)")
    add.add_argument("--district")
    add.add_argument("--province")
    add.add_argument("--energy", default="diesel", choices=["diesel", "grid", "solar"])
    add.add_argument("--crop", default="wheat", choices=["wheat", "cotton", "maize", "rice"])
    rm = sub.add_parser("remove")
    rm.add_argument("farm")
    run = sub.add_parser("run")
    run.add_argument("farms", nargs="+")
    run.add_argument(
        "--date",
        action="append",
        default=[],
        help="issue date of a week plan (repeatable); 'auto': three dates across each farm's own season",
    )
    run.add_argument("--no-season", action="store_true")
    run.add_argument("--no-export", action="store_true", help="skip the dashboard documents (run export later)")
    run.add_argument("--workers", type=int, default=3)
    sub.add_parser("export")
    rep = sub.add_parser("report")
    rep.add_argument("--check", action="store_true", help="fail if docs/farms/COVERAGE.md is out of date")
    args = ap.parse_args()

    from evenfield.farms import pipeline

    if args.cmd == "list":
        for f in pipeline.index()["farms"]:
            print(
                f"{f['id']:28s} {f['kind']:5s} {f['district']:18s} {f['acres']:6.1f} ac  {f['status']:12s} {', '.join(f['dates'])}"
            )
    elif args.cmd == "demo":
        if args.survey:
            from evenfield.farms.surveyed import main as surveyed_main

            surveyed_main()
        elif args.fields:
            from evenfield.farms.fields import main as fields_main

            fields_main()
        else:
            from evenfield.farms.demo import main as demo_main

            demo_main(["--crop", args.crop])
        Catalogue()  # seeds the new farms into the live catalogue
    elif args.cmd == "add":
        gj = json.loads(args.boundary.read_text(encoding="utf-8"))
        geom = gj["features"][0]["geometry"] if gj.get("type") == "FeatureCollection" else gj.get("geometry", gj)
        site = site_for(geom)
        if site is None and not (args.district and args.province):
            ap.error(
                "the farm is outside the 30 data sites: give --district and --province (its data will be downloaded)"
            )
        fid = new_farm_id(args.name, geom)
        farm = Farm(
            id=fid,
            name=args.name,
            district=args.district or site["district"],
            province=args.province or site["province"],
            boundary=geom,
            source={"kind": "site", "site_id": site["site_id"]} if site else {"kind": "field", "field_id": fid},
            kind="user",
            profile={"energy": args.energy},
            crop=args.crop,
        )
        Catalogue().add(farm)
        print(f"added {fid} ({farm.acres:.1f} acres, {farm.source})")
    elif args.cmd == "remove":
        try:
            farm = Catalogue().remove(args.farm)
        except (KeyError, PermissionError) as exc:
            ap.error(str(exc))
        print(f"removed {farm.id} ({farm.name}) with its local data and results")
    elif args.cmd == "run":
        dates: dict[str, list[str]] = {f: [d for d in args.date if d != "auto"] for f in args.farms}
        if "auto" in args.date:
            from evenfield.farms.context import FarmContext
            from evenfield.farms.week import auto_dates

            cat = Catalogue()
            for f in args.farms:
                ctx = FarmContext(cat.get(f))
                ctx.ensure_fresh()
                if not ctx.has_data():  # a farm outside the data sites: its data first, then its own season's dates
                    pipeline.prepare(ctx)
                dates[f] = sorted(set(dates[f]) | set(auto_dates(ctx)))
                print(f"{f}: weeks from {', '.join(dates[f])}")
        pipeline.run_farms(
            args.farms, dates, season=not args.no_season, workers=args.workers, export=not args.no_export
        )
    elif args.cmd == "export":
        from evenfield.farms.context import FarmContext
        from evenfield.farms.export import season_ready, weeks, write_static

        for f in Catalogue().list():  # the demo build: the demonstration farms (farms added in live mode stay local)
            ctx = FarmContext(f)
            if f.kind == "demo" and season_ready(ctx) and weeks(ctx):
                print(write_static(ctx, pipeline.STATIC))
        print(pipeline.write_index())
    elif args.cmd == "report":
        from evenfield.farms.report import COVERAGE, write

        ok = write(check=args.check)
        print(f"{COVERAGE}: {'current' if ok else 'OUT OF DATE (python -m evenfield.farms report)'}")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
