"""Build the 2011 highly serviced bus and rail stop files from the NPTDR October 2011 CIF (TASK-29).

Streams the national bus CIF and the rail CIF (never read whole), finds the stops with a boardable
departure in every hour 06:00-19:59 on the date, and writes feather and csv files plus a report.

Usage (from the repo root):
    python scripts/build_nptdr_2011_timetables.py [--date 2011-10-05] [--bus-zip PATH] [--rail-zip PATH]
"""

import argparse
import datetime as dt
import logging
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import join_coverage as jc  # noqa: E402
from nptdr.highly_serviced_2011 import build_bus_highly_serviced, build_rail_highly_serviced  # noqa: E402

logger = logging.getLogger("build_nptdr_2011_timetables")

NATIONAL = "data/nptdr_2011/extracted/October-2011/National Files"
BUS_ZIP = f"{NATIONAL}/national_bus_excluding_SouthamptonHantsPoortsmouth_ATCOPT.zip"
RAIL_ZIP = f"{NATIONAL}/nationa_rail_ATCORAIL.zip"


def _parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--date", type=dt.date.fromisoformat, default=dt.date(2011, 10, 5))
    p.add_argument("--bus-zip", default=BUS_ZIP)
    p.add_argument("--rail-zip", default=RAIL_ZIP)
    p.add_argument("--stops", default="data/nptdr_2011/stops/Stops.feather")
    p.add_argument("--out-dir", default="data/nptdr_2011")
    return p.parse_args(argv)


def _write(frame, out_dir, name):
    frame.to_feather(out_dir / f"{name}.feather")
    frame.to_csv(out_dir / f"{name}.csv", index=False)


def main(argv=None):
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stops = pd.read_feather(args.stops)
    with open(Path(__file__).resolve().parents[1] / "config.yaml") as f:
        config = yaml.safe_load(f)
    reports = []

    bus_activities, rail_activities = Counter(), Counter()
    try:
        rail, rail_report = build_rail_highly_serviced(args.rail_zip, args.date, activity_counts=rail_activities,
                                                       reports=reports, config=config)
        logger.info("rail: %s", rail_report)
        _write(rail, out_dir, "train_highly_serviced_stops")
        bus, bus_report = build_bus_highly_serviced(args.bus_zip, stops, args.date, activity_counts=bus_activities,
                                                    reports=reports, config=config)
        logger.info("bus: %s", bus_report)
        _write(bus, out_dir, "bus_highly_serviced_stops")
    finally:
        # written even when a minimum rate is missed (JoinCoverageError), so the rate can be read
        if reports:
            jc.write_reports(reports, out_dir / "join_coverage_2011.csv",
                             {"timetable_date": args.date.isoformat(),
                              "input_files": {"nptdr_bus_locations_to_stops": [args.bus_zip, args.stops],
                                              "nptdr_rail_locations_to_qb": [args.rail_zip]}})
            for r in reports:
                logger.info("join %s: observed rate %.6f (%d of %d), minimum %s", r.name, r.match_rate,
                            r.n_matched, r.n_left, r.min_rate)

    rows = [("bus", k, v) for k, v in bus_report.items()] + [("rail", k, v) for k, v in rail_report.items()]
    rows += [("bus", f"qi_activity[{k!r}]", v) for k, v in sorted(bus_activities.items())]
    rows += [("rail", f"qi_activity[{k!r}]", v) for k, v in sorted(rail_activities.items())]
    pd.DataFrame(rows, columns=["file", "measure", "value"]).to_csv(
        out_dir / "highly_serviced_report.csv", index=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
