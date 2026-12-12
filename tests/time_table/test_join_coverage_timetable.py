"""TASK-20: the bus and rail pipeline functions record join coverage reports.

Seam under test (backward compatible, default None = old behaviour exactly, no thresholds
enforced):

    bus_highly_serviced_stops(..., calendar_dates_df=None, reports=None)
    train_highly_serviced_stops(msn_file, mca_file, station_locations_df, naptan_df, config,
                                reports=None)

When ``reports`` is a list, each function appends one join_coverage.JoinReport per join (below),
and enforces config["join_coverage"][name] as min_rate, raising JoinCoverageError naming the join.

Bus (left = distinct keys):
  bus_stop_times_to_naptan: stop_id of the hour-filtered stop_times -> NaPTAN ATCOCode. The report
      has .breakdown = coverage_by_group by ATCO area code (first 3 characters of stop_id), since
      an unmatched stop has no local authority.
  bus_trips_to_stop_times: trip_id of trips whose service runs on the date -> stop_times trip_id.
Rail (left = distinct keys):
  rail_mca_to_msn_tiploc: TIPLOCs of the in-window MCA departures (origin LO/TB included) -> MSN tiploc_code.
  rail_msn_to_station_locations: CRS of the serviced stations (MSN) -> station_locations station_code.
  rail_station_to_naptan: TIPLOC of the serviced stations with coordinates -> NaPTAN RLY ATCOCode
      minus the "9100" prefix.
"""
import pandas as pd
import pytest
import yaml

import join_coverage as jc
from time_table import time_table_utils as ttu
from tests.fixtures import timetable_fixture as fx


@pytest.fixture
def config():
    with open("config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    cfg.update(early_timetable_hour=6, late_timetable_hour=20, timetable_day="wednesday",
               day_filter="general", timetable_date="2026-12-16")
    cfg["join_coverage"] = {n: 0.0 for n in jc.JOIN_NAMES}
    return cfg


def _by_name(reports):
    out = {r.name: r for r in reports}
    assert len(out) == len(reports), "one report per join, no duplicates"
    return out


# ---- bus --------------------------------------------------------------------------------------

def _bus_inputs():
    naptan = pd.DataFrame({
        "ATCOCode": ["0100AAA", "0100BBB", "2900CCC"],
        "NaptanCode": ["a", "b", "c"],
        "Easting": [1.0, 2.0, 3.0], "Northing": [1.0, 2.0, 3.0], "StopType": ["BCT"] * 3})
    st, trips, cal = fx.gtfs_frames([
        ("0100AAA", "S_WEEKDAY", fx.half_hourly()),
        ("0100BBB", "S_WEEKDAY", fx.two_hourly()),
        ("2900CCC", "S_WEEKDAY", fx.half_hourly()),
        ("2900GHOST", "S_WEEKDAY", fx.two_hourly()),      # in stop_times, not in NaPTAN
        ("0100AAA", "S_WEEKEND", fx.two_hourly()),        # does not run on the Wednesday
    ])
    # a running trip with no stop_times row at all
    trips = pd.concat([trips, pd.DataFrame([{"route_id": "R1", "service_id": "S_WEEKDAY",
                                             "trip_id": "T_NOSTOPS"}])], ignore_index=True)
    return st, trips, cal, naptan


def test_bus_records_stop_times_to_naptan_report(config):
    st, trips, cal, naptan = _bus_inputs()
    reports = []
    ttu.bus_highly_serviced_stops(st, trips, cal, naptan, config, reports=reports)
    r = _by_name(reports)["bus_stop_times_to_naptan"]
    assert (r.n_left, r.n_matched, r.n_dropped) == (4, 3, 1)   # 0100AAA 0100BBB 2900CCC | GHOST
    assert r.match_rate == 0.75
    assert r.examples == ["2900GHOST"]


def test_bus_per_la_breakdown_by_atco_area_code(config):
    st, trips, cal, naptan = _bus_inputs()
    reports = []
    ttu.bus_highly_serviced_stops(st, trips, cal, naptan, config, reports=reports)
    bd = _by_name(reports)["bus_stop_times_to_naptan"].breakdown.set_index("group")
    assert bd.loc["010", ["n_left", "n_matched", "n_dropped"]].tolist() == [2, 2, 0]
    assert bd.loc["290", ["n_left", "n_matched", "n_dropped"]].tolist() == [2, 1, 1]


def test_bus_records_trips_to_stop_times_report(config):
    st, trips, cal, naptan = _bus_inputs()
    reports = []
    ttu.bus_highly_serviced_stops(st, trips, cal, naptan, config, reports=reports)
    r = _by_name(reports)["bus_trips_to_stop_times"]
    weekday_trips = int((trips["service_id"] == "S_WEEKDAY").sum())   # weekend trip not running
    assert r.n_left == weekday_trips
    assert (r.n_matched, r.n_dropped) == (weekday_trips - 1, 1)
    assert r.examples == ["T_NOSTOPS"]


def test_bus_below_threshold_raises_naming_join(config):
    st, trips, cal, naptan = _bus_inputs()
    config["join_coverage"]["bus_stop_times_to_naptan"] = 0.9
    with pytest.raises(jc.JoinCoverageError, match="bus_stop_times_to_naptan"):
        ttu.bus_highly_serviced_stops(st, trips, cal, naptan, config, reports=[])


def test_bus_at_or_above_threshold_does_not_raise(config):
    st, trips, cal, naptan = _bus_inputs()
    config["join_coverage"]["bus_stop_times_to_naptan"] = 0.75
    ttu.bus_highly_serviced_stops(st, trips, cal, naptan, config, reports=[])


def test_bus_without_reports_ignores_thresholds_and_output_unchanged(config):
    st, trips, cal, naptan = _bus_inputs()
    config["join_coverage"]["bus_stop_times_to_naptan"] = 1.0
    out = ttu.bus_highly_serviced_stops(st, trips, cal, naptan, config)
    assert list(out["ATCOCode"]) == ["0100AAA", "2900CCC"]


def test_bus_leading_zero_loss_is_reported_as_near_miss_not_fixed(config):
    st, trips, cal, naptan = _bus_inputs()
    naptan["ATCOCode"] = naptan["ATCOCode"].str.lstrip("0")    # "100AAA" etc.
    reports = []
    out = ttu.bus_highly_serviced_stops(st, trips, cal, naptan, config, reports=reports)
    r = _by_name(reports)["bus_stop_times_to_naptan"]
    assert r.n_matched == 1                    # only 2900CCC
    assert r.n_near_miss == 2                  # 0100AAA, 0100BBB
    assert list(out["ATCOCode"]) == ["2900CCC"]


# ---- rail -------------------------------------------------------------------------------------

STATIONS = [("Alpha Town", "AAAA", "AAA"), ("Bravo Road", "BBBB", "BBB"),
            ("Charlie Cross", "CCCC", "CCC")]
LOCATIONS = pd.DataFrame({"station_code": ["AAA", "BBB"],           # CCC has no location
                          "latitude": [51.0, 51.1], "longitude": [-3.0, -3.1]})
NAPTAN = pd.DataFrame({"ATCOCode": ["9100AAAA"], "NaptanCode": [None],       # BBBB missing
                       "Easting": [400000.0], "Northing": [300000.0], "StopType": ["RLY"]})


def _rail(tmp_path, config, reports):
    msn, mca = fx.write_cif(tmp_path, STATIONS, [
        ("AAAA", fx.half_hourly(), fx.WEEKDAYS),
        ("BBBB", fx.half_hourly(), fx.WEEKDAYS),
        ("CCCC", fx.half_hourly(), fx.WEEKDAYS),
        ("ZZZZ", fx.half_hourly(), fx.WEEKDAYS),     # in the MCA, not in the MSN
    ])
    return ttu.train_highly_serviced_stops(msn, mca, LOCATIONS, NAPTAN, config, reports=reports)


def test_rail_records_mca_to_msn_report(tmp_path, config):
    reports = []
    _rail(tmp_path, config, reports)
    r = _by_name(reports)["rail_mca_to_msn_tiploc"]
    # Origin departures (LO record, activity TB) count as departures (TASK-08), and every fixture
    # schedule starts at the LO "ORIGIN", which is not in the MSN. So the distinct in-window
    # departure TIPLOCs are AAAA, BBBB, CCCC, ZZZZ and ORIGIN (LT/TF terminus ENDX is not a
    # departure); 3 are in the MSN. Examples are in order of first appearance: LO precedes LI.
    assert (r.n_left, r.n_matched, r.n_dropped, r.examples) == (5, 3, 2, ["ORIGIN", "ZZZZ"])


def test_rail_records_msn_to_station_locations_report(tmp_path, config):
    reports = []
    _rail(tmp_path, config, reports)
    r = _by_name(reports)["rail_msn_to_station_locations"]
    assert (r.n_left, r.n_matched, r.n_dropped, r.examples) == (3, 2, 1, ["CCC"])


def test_rail_records_station_to_naptan_report(tmp_path, config):
    reports = []
    out = _rail(tmp_path, config, reports)
    r = _by_name(reports)["rail_station_to_naptan"]
    assert (r.n_left, r.n_matched, r.n_dropped, r.examples) == (2, 1, 1, ["BBBB"])
    assert list(out["tiploc_code"]) == ["AAAA"]


@pytest.mark.parametrize("name", ["rail_mca_to_msn_tiploc", "rail_msn_to_station_locations",
                                  "rail_station_to_naptan"])
def test_rail_below_threshold_raises_naming_join(tmp_path, config, name):
    config["join_coverage"][name] = 0.99
    with pytest.raises(jc.JoinCoverageError, match=name):
        _rail(tmp_path, config, [])


def test_rail_without_reports_unchanged(tmp_path, config):
    config["join_coverage"]["rail_station_to_naptan"] = 1.0
    msn, mca = fx.write_cif(tmp_path, STATIONS, [("AAAA", fx.half_hourly(), fx.WEEKDAYS)])
    out = ttu.train_highly_serviced_stops(msn, mca, LOCATIONS, NAPTAN, config)
    assert list(out["crs_code"]) == ["AAA"]
