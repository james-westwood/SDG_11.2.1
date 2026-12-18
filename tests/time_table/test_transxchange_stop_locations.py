"""FIX-10: NI bus stop locations come from the TXC StopPoints, not only the bus stops CSV.

API these tests require (src/time_table/transxchange.py, src/join_coverage.py, config.yaml):

    ni_highly_serviced_stops(xml_paths, date, bus_stops_df, config, reports=None)
    build_ni_outputs(config, bus_paths, rail_paths, bus_stops_df, reports=None)
        reports: optional list; when given, a join_coverage.JoinReport named
        'ni_bus_stop_locations' is appended (via join_coverage.record_join, so the minimum comes
        from config['join_coverage']['ni_bus_stop_locations'] and a JoinCoverageError is raised
        below it). n_left = distinct non-rail (not starting '9000') stop refs with departures on
        the date; n_matched = those with a location (TXC StopPoint Location or CSV row with
        non-null Latitude/Longitude); examples = the refs without one. Rail refs are never part
        of this join; build_ni_outputs appends exactly one such report (the bus one).
        reports=None keeps the old behaviour.

    Location rule for a bus stop ref: the TXC StopPoint Location (WGS84) wins; the CSV
    (PTI_REF_GIS, Latitude/Longitude WGS84) is only the fallback; both are converted to
    EPSG:27700. A highly serviced ref with no location anywhere is not in the output, is logged
    at WARNING or above with the count and the example refs (any logger), and is counted in the
    report as dropped.

    config.yaml join_coverage has a numeric 'ni_bus_stop_locations' minimum in (0, 1].
    (JOIN_NAMES in join_coverage.py will need the name too; tests/test_join_coverage.py pins it
    to 11 names today and must be updated with the implementation.)
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

import pandas as pd
import pytest
import yaml

from tests.time_table.test_transxchange import (CONFIG, WED, call, profile, service, stop_point, vj,
                               write_txc, _bng)  # noqa: F401
from tests.time_table.test_transxchange import txc  # noqa: F401  (fixture)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

IN_BOTH = "700000000011"     # TXC location and CSV row, different coordinates
TXC_ONLY = "700000000012"    # TXC location, absent from the CSV (the FIX-10 bug)
CSV_ONLY = "700000000013"    # no TXC StopPoint, CSV row
NOWHERE = "700000000014"     # no location anywhere
NOWHERE2 = "700000000015"
RAIL = "9000XY1"

TXC_BOTH = (-5.93012, 54.597285)
CSV_BOTH = (-6.2, 54.7)
TXC_NEW = (-5.673075, 54.658215)        # Millisle-ish
CSV_FALL = (-5.8, 54.5)


def _file(tmp_path):
    stops = [IN_BOTH, TXC_ONLY, CSV_ONLY, NOWHERE, NOWHERE2]
    calls = [call(s) for s in stops[:-1]] + [call(stops[-1], "pickUp")]
    sections = {"JPS_1": (calls, ["PT1M"] * 4)}
    js = [vj(f"J{h}", f"{h:02d}:10:00") for h in range(6, 20)]
    points = [stop_point(IN_BOTH, *TXC_BOTH), stop_point(TXC_ONLY, *TXC_NEW)]
    return write_txc(tmp_path / "bus.xml", sections,
                     [service(prof=profile("<MondayToSunday />"))], js, stop_points=points)


def _csv():
    return pd.DataFrame({
        "PTI_REF_GIS": [IN_BOTH, CSV_ONLY],
        "Longitude": [CSV_BOTH[0], CSV_FALL[0]],
        "Latitude": [CSV_BOTH[1], CSV_FALL[1]],
        "Easting": [0, 0], "Northing": [0, 0],
    })


def _run(txc, tmp_path, reports=None, config=dict(CONFIG, max_unlocated=0.5)):  # FIX-11: 2 of 5 unlocated here
    kw = {} if reports is None else {"reports": reports}
    return txc.ni_highly_serviced_stops([_file(tmp_path)], WED, _csv(), config, **kw)


def _xy(res, ref):
    row = res[res["ATCOCode"] == ref]
    assert len(row) == 1, f"{ref} missing from {list(res['ATCOCode'])}"
    return row["Easting"].iloc[0], row["Northing"].iloc[0]


def test_stop_in_txc_but_absent_from_csv_is_kept_with_txc_coordinates(txc, tmp_path):
    res = _run(txc, tmp_path)
    e, n = _xy(res, TXC_ONLY)
    ee, nn = _bng(*TXC_NEW)
    assert e == pytest.approx(ee, abs=1.0) and n == pytest.approx(nn, abs=1.0)
    # independent hand sanity: Millisle, Co Down is roughly E 15x,xxx N 5xx,xxx in the NI-wide
    # BNG frame used here (Belfast is E ~146k, N ~529k, Millisle is a little east and north)
    assert 150_000 < e < 170_000 and 530_000 < n < 550_000


def test_stop_in_both_prefers_txc_location_over_csv(txc, tmp_path):
    res = _run(txc, tmp_path)
    e, n = _xy(res, IN_BOTH)
    te, tn = _bng(*TXC_BOTH)
    ce, cn = _bng(*CSV_BOTH)
    assert abs(te - ce) > 1000        # the fixture really distinguishes the two
    assert e == pytest.approx(te, abs=1.0) and n == pytest.approx(tn, abs=1.0)


def test_stop_with_no_txc_location_falls_back_to_csv(txc, tmp_path):
    res = _run(txc, tmp_path)
    e, n = _xy(res, CSV_ONLY)
    ee, nn = _bng(*CSV_FALL)
    assert e == pytest.approx(ee, abs=1.0) and n == pytest.approx(nn, abs=1.0)


def test_stop_with_no_location_anywhere_is_not_output(txc, tmp_path):
    res = _run(txc, tmp_path)
    assert sorted(res["ATCOCode"]) == sorted([IN_BOTH, TXC_ONLY, CSV_ONLY])


def test_stops_with_no_location_are_logged_with_count_and_examples(txc, tmp_path, caplog):
    with caplog.at_level(logging.INFO):
        _run(txc, tmp_path)
    hits = [r for r in caplog.records if NOWHERE in r.getMessage() and r.levelno >= logging.WARNING]
    assert hits, [r.getMessage() for r in caplog.records]
    msg = hits[0].getMessage()
    assert NOWHERE2 in msg and re.search(r"\b2\b", msg)
    assert IN_BOTH not in msg and TXC_ONLY not in msg


def test_join_report_ni_bus_stop_locations(txc, tmp_path):
    reports = []
    _run(txc, tmp_path, reports=reports)
    rs = [r for r in reports if r.name == "ni_bus_stop_locations"]
    assert len(rs) == 1
    r = rs[0]
    assert (r.n_left, r.n_matched, r.n_dropped) == (5, 3, 2)
    assert r.match_rate == pytest.approx(0.6)
    assert sorted(r.examples) == [NOWHERE, NOWHERE2]


def test_join_report_excludes_rail_refs(txc, tmp_path):
    sections = {"JPS_1": ([call(RAIL), call(TXC_ONLY, "pickUp")], ["PT5M"])}
    js = [vj(f"J{h}", f"{h:02d}:10:00") for h in range(6, 20)]
    p = write_txc(tmp_path / "mixed.xml", sections,
                  [service(prof=profile("<MondayToSunday />"))], js,
                  stop_points=[stop_point(RAIL, -5.7, 54.6), stop_point(TXC_ONLY, *TXC_NEW)])
    reports = []
    txc.ni_highly_serviced_stops([p], WED, _csv(), CONFIG, reports=reports)
    r = [r for r in reports if r.name == "ni_bus_stop_locations"][0]
    assert (r.n_left, r.n_matched) == (1, 1)


def test_reports_none_keeps_old_behaviour(txc, tmp_path):
    assert len(_run(txc, tmp_path, reports=None)) == 3


def test_below_minimum_raises_and_still_records(txc, tmp_path):
    import join_coverage as jc
    cfg = dict(CONFIG, max_unlocated=0.5, join_coverage={"ni_bus_stop_locations": 0.9})
    reports = []
    with pytest.raises(jc.JoinCoverageError, match="ni_bus_stop_locations"):
        _run(txc, tmp_path, reports=reports, config=cfg)
    assert [r.name for r in reports] == ["ni_bus_stop_locations"]


def test_build_ni_outputs_accepts_reports_and_records_one_bus_join(txc, tmp_path):
    rail_sections = {"JPS_1": ([call(RAIL), call("9000XY2", "setDown")], ["PT5M"])}
    rail = write_txc(tmp_path / "rail.xml", rail_sections,
                     [service(prof=profile("<MondayToSunday />"))],
                     [vj(f"R{h}", f"{h:02d}:10:00") for h in range(6, 20)],
                     stop_points=[stop_point(RAIL, -5.7, 54.6)])
    cfg = dict(CONFIG, timetable_date="2026-12-09", ni_rail_timetable_date="2026-12-09",
               max_unlocated=0.5)
    reports = []
    bus, rail_df = txc.build_ni_outputs(cfg, [_file(tmp_path)], [rail], _csv(), reports=reports)
    assert sorted(bus["ATCOCode"]) == sorted([IN_BOTH, TXC_ONLY, CSV_ONLY])
    assert list(rail_df["ATCOCode"]) == [RAIL]
    rs = [r for r in reports if r.name == "ni_bus_stop_locations"]  # FIX-11 adds a rail row too
    assert len(rs) == 1 and (rs[0].n_left, rs[0].n_matched) == (5, 3)


def test_config_has_ni_bus_stop_locations_minimum():
    cfg = yaml.safe_load((REPO_ROOT / "config.yaml").read_text())
    minimum = cfg["join_coverage"]["ni_bus_stop_locations"]
    assert isinstance(minimum, (int, float)) and 0 < minimum <= 1
