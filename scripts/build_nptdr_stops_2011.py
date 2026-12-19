"""Build the 2011 stop list from the NPTDR October 2011 NaPTAN CSV zip (TASK-28).

Usage (from the repo root, under a memory cap):
    python scripts/build_nptdr_stops_2011.py [--zip PATH] [--out data/nptdr_2011/stops/Stops.feather]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

DEFAULT_ZIP = "data/nptdr_2011/extracted/October-2011/Single Zips/NaPTANcsv.zip"
DEFAULT_OUT = "data/nptdr_2011/stops/Stops.feather"


def main(argv=None) -> int:
    from nptdr import stops_2011

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--zip", default=DEFAULT_ZIP)
    parser.add_argument("--out", default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO)
    df = stops_2011.write_stops_2011(args.zip, args.out)
    print(stops_2011.build_stops_2011.last_report)
    print(df.groupby(["StopType", "Status"], observed=True).size().to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
