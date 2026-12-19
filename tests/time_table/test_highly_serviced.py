"""TASK-08: highly serviced stops, bus (GTFS) and train (CIF), synthetic fixtures only.

Definition under test (config 06-20, wednesday): a stop is highly serviced if, on the configured
weekday, it has at least one departure in EVERY hour 06..19 (range(early, late)).

API these tests require, all in src/time_table/time_table_utils.py (importable, no import-time IO):

    highly_serviced_ids(departures_df, id_col, early_hour, late_hour) -> set
        departures_df has id_col and "departure_time" (str "HH:MM:SS" or "HHMM"). Returns the ids
        with >= 1 departure in each hour of range(early_hour, late_hour). An hour with no
        departures for ANY id must still count as missing (so nobody is highly serviced).

    bus_highly_serviced_stops(stop_times_df, trips_df, calendar_df, stops_df, config) -> DataFrame
        GTFS frames (stop_times: trip_id, departure_time, stop_id; trips: route_id, service_id,
        trip_id; calendar: service_id, monday..sunday, start_date, end_date), raw NaPTAN stops_df
        (ATCOCode, NaptanCode, Easting, Northing, StopType) and config (early_timetable_hour,
        late_timetable_hour, timetable_day, day_filter == "general").
        Returns one row per kept stop with columns including ATCOCode, NaptanCode, Easting,
        Northing (ATCOCode is added to the existing output because NaptanCode can be blank in
        NaPTAN and so cannot be the join key back to the stops). Stops without coordinates or
        missing from stops_df are dropped.

    dedupe_stations_by_crs(msn_df, serviced_tiplocs) -> DataFrame
        msn_df columns station_name, tiploc_code, crs_code. One row per crs_code; where a CRS has
        several TIPLOCs keep the one in serviced_tiplocs (else the first). Logs (logging INFO or
        higher, any logger) the number of rows dropped and their CRS codes.

    drop_stations_without_coordinates(msn_df, station_locations_df) -> DataFrame
        Left-joins station_locations_df (station_code, latitude, longitude) on crs_code, drops rows
        with missing latitude/longitude, logs the number dropped and their CRS codes. Result has
        latitude and longitude columns.

    train_highly_serviced_stops(msn_file, mca_file, station_locations_df, naptan_df, config)
        -> DataFrame with columns including tiploc_code, crs_code, Easting, Northing. Parses the
        CIF files with extract_msn_data/extract_mca, naptan_df is raw NaPTAN (ATCOCode "9100"+TIPLOC,
        StopType RLY, Easting, Northing).
"""
import logging

import pandas as pd
import pytest
import yaml

from time_table import time_table_utils as ttu
from tests.fixtures import timetable_fixture as fx


@pytest.fixture
def config():
    with open("config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    cfg.update(early_timetable_hour=6, late_timetable_hour=20, timetable_day="wednesday",
               day_filter="general", timetable_date="2026-12-16")
    return cfg


# ---- the shared definition --------------------------------------------------------------------

def _deps(rows):
    return pd.DataFrame(rows, columns=["stop_id", "departure_time"])


def test_highly_serviced_ids_every_hour_kept_and_gap_dropped():
    every = [("A", f"{h:02d}:15:00") for h in range(6, 20)]
    gap = [("B", f"{h:02d}:15:00") for h in range(6, 20) if h != 12]
    assert ttu.highly_serviced_ids(_deps(every + gap), "stop_id", 6, 20) == {"A"}


def test_highly_serviced_ids_hour_window_is_06_to_19_inclusive():
    # 20:xx is outside range(6, 20); 06:xx is inside
    late_only_extra = [("A", f"{h:02d}:00:00") for h in range(6, 20)] + [("A", "20:00:00")]
    missing_06 = [("B", f"{h:02d}:00:00") for h in range(7, 20)] + [("B", "20:30:00")]
    assert ttu.highly_serviced_ids(_deps(late_only_extra + missing_06), "stop_id", 6, 20) == {"A"}


def test_highly_serviced_ids_hour_absent_for_every_stop_means_nobody_qualifies():
    # Nobody departs in hour 06: the pivot-table approach silently loses that column and keeps B.
    rows = [("B", f"{h:02d}:00:00") for h in range(7, 20)]
    assert ttu.highly_serviced_ids(_deps(rows), "stop_id", 6, 20) == set()


def test_highly_serviced_ids_accepts_cif_hhmm_times():
    rows = [("X", f"{h:02d}30") for h in range(6, 20)] + [("Y", "0630")]
    assert ttu.highly_serviced_ids(_deps(rows), "stop_id", 6, 20) == {"X"}


def test_highly_serviced_ids_counts_hours_not_departures():
    # many departures in one hour do not make up for the other hours
    rows = [("A", "06:00:00")] * 40
    assert ttu.highly_serviced_ids(_deps(rows), "stop_id", 6, 20) == set()


# ---- bus (GTFS) -------------------------------------------------------------------------------

def _naptan_bus():
    return pd.DataFrame({
        "ATCOCode": ["BUSHALF", "BUS2HR", "BUSWKND", "BUSNOCOORD", "BUSTHU"],
        "NaptanCode": ["nhalf", "n2hr", "nwknd", "nnocoord", "nthu"],
        "Easting": [100000.0, 100100.0, 100200.0, None, 100400.0],
        "Northing": [200000.0, 200100.0, 200200.0, None, 200400.0],
        "StopType": ["BCT"] * 5,
    })


def _bus_services():
    return [
        ("BUSHALF", "S_WEEKDAY", fx.half_hourly()),    # every 30 min 06-20: kept
        ("BUS2HR", "S_WEEKDAY", fx.two_hourly()),      # every 2 h: dropped
        ("BUSWKND", "S_WEEKEND", fx.half_hourly()),    # frequent but weekends only: dropped
        ("BUSNOCOORD", "S_WEEKDAY", fx.half_hourly()),  # frequent, no coordinates: dropped
        ("BUSTHU", "S_THURSDAY", fx.half_hourly()),    # frequent on Thursdays only
        ("BUSGHOST", "S_WEEKDAY", fx.half_hourly()),   # frequent but not in NaPTAN: dropped
    ]


def test_bus_only_the_half_hourly_weekday_stop_is_kept_on_wednesday(config):
    st, trips, cal = fx.gtfs_frames(_bus_services())
    out = ttu.bus_highly_serviced_stops(st, trips, cal, _naptan_bus(), config)
    assert list(out["ATCOCode"]) == ["BUSHALF"]


def test_bus_kept_stop_carries_naptan_code_and_coordinates(config):
    st, trips, cal = fx.gtfs_frames(_bus_services())
    out = ttu.bus_highly_serviced_stops(st, trips, cal, _naptan_bus(), config)
    row = out.iloc[0]
    assert (row["NaptanCode"], row["Easting"], row["Northing"]) == ("nhalf", 100000.0, 200000.0)


def test_bus_timetable_day_is_configurable(config):
    st, trips, cal = fx.gtfs_frames(_bus_services())
    config["timetable_day"] = "thursday"
    config["timetable_date"] = "2026-12-17"   # a Thursday
    out = ttu.bus_highly_serviced_stops(st, trips, cal, _naptan_bus(), config)
    # Thursday: weekday services also run, plus the Thursday-only one; weekend-only still not
    assert sorted(out["ATCOCode"]) == ["BUSHALF", "BUSTHU"]


def test_bus_departure_after_window_does_not_fill_a_missing_hour(config):
    times = [t for t in fx.half_hourly() if not t.startswith("12")] + ["2000", "2030"]
    st, trips, cal = fx.gtfs_frames([("BUSHALF", "S_WEEKDAY", times)])
    out = ttu.bus_highly_serviced_stops(st, trips, cal, _naptan_bus(), config)
    assert len(out) == 0


def test_bus_early_late_hours_come_from_config(config):
    # Only 08:00-11:59 served; highly serviced iff the window is narrowed to 08-12
    times = [t for t in fx.half_hourly(8, 11)]
    st, trips, cal = fx.gtfs_frames([("BUSHALF", "S_WEEKDAY", times)])
    assert len(ttu.bus_highly_serviced_stops(st, trips, cal, _naptan_bus(), config)) == 0
    config.update(early_timetable_hour=8, late_timetable_hour=12)
    out = ttu.bus_highly_serviced_stops(st, trips, cal, _naptan_bus(), config)
    assert list(out["ATCOCode"]) == ["BUSHALF"]


# ---- train (CIF) ------------------------------------------------------------------------------

STATIONS = [("Alpha Town", "AAAA", "AAA"), ("Bravo Road", "BBBB", "BBB"),
            ("Charlie Cross", "CCCC", "CCC")]
LOCATIONS = pd.DataFrame({"station_code": ["AAA", "BBB", "CCC"],
                          "latitude": [51.0, 51.1, 51.2], "longitude": [-3.0, -3.1, -3.2]})


def _naptan_rail():
    return pd.DataFrame({
        "ATCOCode": ["9100AAAA", "9100BBBB", "9100CCCC", "9100DDDA", "9100DDDB"],
        "NaptanCode": [None] * 5,
        "Easting": [400000.0, 410000.0, 420000.0, 430000.0, 430100.0],
        "Northing": [300000.0, 310000.0, 320000.0, 330000.0, 330100.0],
        "StopType": ["RLY"] * 5,
    })


def test_train_only_the_half_hourly_weekday_station_is_kept(tmp_path, config):
    msn, mca = fx.write_cif(tmp_path, STATIONS, [
        ("AAAA", fx.half_hourly(), fx.WEEKDAYS),   # kept
        ("BBBB", fx.two_hourly(), fx.WEEKDAYS),    # every 2 h: dropped
        ("CCCC", fx.half_hourly(), fx.WEEKEND),    # weekends only: dropped
    ])
    out = ttu.train_highly_serviced_stops(msn, mca, LOCATIONS, _naptan_rail(), config)
    assert list(out["crs_code"]) == ["AAA"]
    row = out.iloc[0]
    assert (row["tiploc_code"], row["Easting"], row["Northing"]) == ("AAAA", 400000.0, 300000.0)


def test_train_station_missing_one_hour_is_dropped(tmp_path, config):
    times = [t for t in fx.half_hourly() if not t.startswith("13")]
    msn, mca = fx.write_cif(tmp_path, STATIONS[:1], [("AAAA", times, fx.WEEKDAYS)])
    out = ttu.train_highly_serviced_stops(msn, mca, LOCATIONS, _naptan_rail(), config)
    assert len(out) == 0


def test_train_station_without_coordinates_is_not_kept(tmp_path, config):
    msn, mca = fx.write_cif(tmp_path, STATIONS[:1], [("AAAA", fx.half_hourly(), fx.WEEKDAYS)])
    no_aaa = LOCATIONS[LOCATIONS.station_code != "AAA"]
    out = ttu.train_highly_serviced_stops(msn, mca, no_aaa, _naptan_rail(), config)
    assert len(out) == 0


def test_crs_with_two_tiplocs_keeps_the_one_with_services(tmp_path, config):
    # DDD has TIPLOCs DDDA (listed first, no services) and DDDB (served every 30 min)
    stations = [("Delta Dual", "DDDA", "DDD"), ("Delta Dual", "DDDB", "DDD")]
    locs = pd.DataFrame({"station_code": ["DDD"], "latitude": [52.0], "longitude": [-2.0]})
    msn, mca = fx.write_cif(tmp_path, stations, [("DDDB", fx.half_hourly(), fx.WEEKDAYS)])
    out = ttu.train_highly_serviced_stops(msn, mca, locs, _naptan_rail(), config)
    assert list(out["crs_code"]) == ["DDD"]
    row = out.iloc[0]
    assert (row["tiploc_code"], row["Easting"], row["Northing"]) == ("DDDB", 430100.0, 330100.0)


# ---- dedupe / coordinates helpers and their logging ---------------------------------------------

def _msn_df(rows):
    return pd.DataFrame(rows, columns=["station_name", "tiploc_code", "crs_code"])


def test_dedupe_prefers_serviced_tiploc_even_when_it_is_second():
    msn = _msn_df([("D", "DDDA", "DDD"), ("D", "DDDB", "DDD"), ("A", "AAAA", "AAA")])
    out = ttu.dedupe_stations_by_crs(msn, {"DDDB", "AAAA"})
    assert sorted(zip(out.crs_code, out.tiploc_code)) == [("AAA", "AAAA"), ("DDD", "DDDB")]


def test_dedupe_falls_back_to_first_when_no_tiploc_has_services():
    msn = _msn_df([("D", "DDDA", "DDD"), ("D", "DDDB", "DDD")])
    out = ttu.dedupe_stations_by_crs(msn, set())
    assert list(out.tiploc_code) == ["DDDA"]


def test_dedupe_logs_count_and_codes_of_dropped_stations(caplog):
    msn = _msn_df([("D", "DDDA", "DDD"), ("D", "DDDB", "DDD"), ("E", "EEEA", "EEE"),
                   ("E", "EEEB", "EEE"), ("E", "EEEC", "EEE"), ("A", "AAAA", "AAA")])
    with caplog.at_level(logging.INFO):
        ttu.dedupe_stations_by_crs(msn, {"DDDB"})
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "3" in text           # DDDA, EEEB, EEEC dropped -> 3 rows
    assert "DDD" in text and "EEE" in text
    assert "AAA" not in text     # a unique CRS is not "dropped"


def test_dedupe_logs_nothing_about_drops_when_no_duplicates(caplog):
    msn = _msn_df([("A", "AAAA", "AAA"), ("B", "BBBB", "BBB")])
    with caplog.at_level(logging.INFO):
        ttu.dedupe_stations_by_crs(msn, {"AAAA"})
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "AAA" not in text and "BBB" not in text


def test_missing_coordinates_dropped_and_logged_with_count_and_codes(caplog):
    msn = _msn_df([("A", "AAAA", "AAA"), ("X", "XXXX", "XXX"), ("Y", "YYYY", "YYY")])
    locs = pd.DataFrame({"station_code": ["AAA", "YYY"], "latitude": [51.0, None],
                         "longitude": [-3.0, -3.0]})
    with caplog.at_level(logging.INFO):
        out = ttu.drop_stations_without_coordinates(msn, locs)
    assert list(out.crs_code) == ["AAA"]
    assert {"latitude", "longitude"} <= set(out.columns)
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "2" in text           # XXX (no row) and YYY (NaN latitude)
    assert "XXX" in text and "YYY" in text
    assert "AAA" not in text


# ---- origin departures count, terminus arrivals do not (user decision 2026-12-11) -----------------

def _ends_cif(tmp_path, origin_services, terminus_services, stations):
    msn = tmp_path / "E.MSN"
    mca = tmp_path / "E.MCA"
    msn.write_text(fx.msn_text(stations))
    mca.write_text(fx.mca_text_ends(origin_services, terminus_services))
    return str(msn), str(mca)


ENDS_STATIONS = [("Origin Only", "OOOO", "OOO"), ("Terminus Only", "TTTT", "TTT")]
ENDS_LOCS = pd.DataFrame({"station_code": ["OOO", "TTT"], "latitude": [51.0, 51.1],
                          "longitude": [-3.0, -3.1]})
ENDS_NAPTAN = pd.DataFrame({"ATCOCode": ["9100OOOO", "9100TTTT"], "NaptanCode": [None, None],
                            "Easting": [400000.0, 410000.0], "Northing": [300000.0, 310000.0],
                            "StopType": ["RLY", "RLY"]})


def test_station_that_is_only_ever_an_origin_lo_tb_is_kept(tmp_path, config):
    msn, mca = _ends_cif(tmp_path, [("OOOO", fx.half_hourly(), fx.WEEKDAYS)], [], ENDS_STATIONS)
    out = ttu.train_highly_serviced_stops(msn, mca, ENDS_LOCS, ENDS_NAPTAN, config)
    assert list(out["crs_code"]) == ["OOO"]


def test_station_that_is_only_ever_a_terminus_lt_tf_is_not_kept(tmp_path, config):
    msn, mca = _ends_cif(tmp_path, [], [("TTTT", fx.half_hourly(), fx.WEEKDAYS)], ENDS_STATIONS)
    out = ttu.train_highly_serviced_stops(msn, mca, ENDS_LOCS, ENDS_NAPTAN, config)
    assert len(out) == 0


def test_origin_station_weekend_only_is_not_kept(tmp_path, config):
    msn, mca = _ends_cif(tmp_path, [("OOOO", fx.half_hourly(), fx.WEEKEND)], [], ENDS_STATIONS)
    out = ttu.train_highly_serviced_stops(msn, mca, ENDS_LOCS, ENDS_NAPTAN, config)
    assert len(out) == 0


def test_origin_departures_combine_with_intermediate_stops_to_fill_hours(tmp_path, config):
    # Origin (LO/TB) 06:00-12:59, intermediate stop (LI/T) 13:00-19:59: every hour covered
    times = fx.half_hourly()
    early = [t for t in times if t < "1300"]
    late = [t for t in times if t >= "1300"]
    lines = (fx.trains("O", "OOOO", early, role="LO")
             + fx.trains("L", "OOOO", late))
    msn, mca = fx.write_cif_lines(tmp_path, ENDS_STATIONS[:1], lines)
    out = ttu.train_highly_serviced_stops(msn, mca, ENDS_LOCS, ENDS_NAPTAN, config)
    assert list(out["crs_code"]) == ["OOO"]


# ---- the hourly test runs on ONE real date: config timetable_date 2026-12-16 (a Wednesday) -----
#
# New API:
#   config["timetable_date"]  ISO string. config.yaml: timetable_date: '2026-12-16'.
#   bus_highly_serviced_stops(stop_times_df, trips_df, calendar_df, stops_df, config,
#                             calendar_dates_df=None)
#       calendar_dates_df: GTFS calendar_dates (service_id, date "YYYYMMDD", exception_type 1/2).
#       A service runs on the date if (calendar start_date <= date <= end_date and the weekday
#       flag is 1, and no exception_type 2 row for that date) or an exception_type 1 row exists
#       for that date (even if the service has no calendar row or its weekday flag is 0).
#   train_highly_serviced_stops: BS record STP indicator (column 79: P/O/N/C) respected per UID on
#       the date: C removes the P with the same UID, O replaces it (only the O's calls count),
#       N counts on its own. A schedule counts only if start <= date <= end and the Wednesday bit
#       is set (CIF spec RSPS5046). Activities T, TB and U are departures, D alone is not.

def test_config_yaml_timetable_date_is_a_wednesday():
    import datetime
    with open("config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    # Moved from 2026-12-16 on 2026-12-19: the BODS regional feeds only hold services from 2026-12-19, so GB bus,
    # GB rail and NI bus share a Wednesday inside them (user decision, TASK-26).
    assert str(cfg["timetable_date"]) == "2027-01-13"
    assert datetime.date.fromisoformat("2027-01-13").strftime("%A").lower() == cfg["timetable_day"]


# -- rail --

NO_14 = [t for t in fx.half_hourly() if not t.startswith("14")]
HOUR_14 = ["1400", "1430"]


def _rail(tmp_path, config, *line_groups, base=True):
    """CRS codes kept for station AAA. base=True: P trains every half hour except hour 14."""
    lines = fx.trains("B", "AAAA", NO_14) if base else []
    for group in line_groups:
        lines += group
    msn, mca = fx.write_cif_lines(tmp_path, STATIONS[:1], lines)
    out = ttu.train_highly_serviced_stops(msn, mca, LOCATIONS, _naptan_rail(), config)
    return list(out["crs_code"])


def test_rail_control_hour_14_missing_is_dropped(tmp_path, config):
    assert _rail(tmp_path, config) == []


def test_rail_control_valid_p_schedule_fills_hour_14(tmp_path, config):
    assert _rail(tmp_path, config, fx.trains("F", "AAAA", HOUR_14)) == ["AAA"]


@pytest.mark.parametrize("start, end", [("261101", "261215"),    # expired the day before
                                        ("261217", "270301")])   # starts the day after
def test_rail_schedule_not_valid_on_the_date_does_not_count(tmp_path, config, start, end):
    filler = fx.trains("F", "AAAA", HOUR_14, start=start, end=end)
    assert _rail(tmp_path, config, filler) == []


def test_rail_schedule_valid_for_exactly_the_date_counts(tmp_path, config):
    filler = fx.trains("F", "AAAA", HOUR_14, start="261216", end="261216")
    assert _rail(tmp_path, config, filler) == ["AAA"]


def test_rail_schedule_in_date_range_but_not_running_on_wednesday_does_not_count(tmp_path, config):
    filler = fx.trains("F", "AAAA", HOUR_14, days="1101100")   # Mon Tue Thu Fri
    assert _rail(tmp_path, config, filler) == []


def test_rail_cancellation_c_removes_the_p_with_same_uid(tmp_path, config):
    filler = fx.trains("F", "AAAA", HOUR_14)                    # uids F00000, F00001
    cancels = (fx.cancel_lines("F00000", "261216", "261216")
               + fx.cancel_lines("F00001", "261216", "261216"))
    assert _rail(tmp_path, config, filler, cancels) == []


def test_rail_cancellation_of_one_uid_leaves_the_other_train(tmp_path, config):
    filler = fx.trains("F", "AAAA", HOUR_14)
    assert _rail(tmp_path, config, filler, fx.cancel_lines("F00000", "261216", "261216")) == ["AAA"]


def test_rail_cancellation_on_another_date_does_not_remove_the_p(tmp_path, config):
    filler = fx.trains("F", "AAAA", HOUR_14)
    cancels = (fx.cancel_lines("F00000", "261217", "261217")
               + fx.cancel_lines("F00001", "261217", "261217"))
    assert _rail(tmp_path, config, filler, cancels) == ["AAA"]


def test_rail_cancellation_of_a_different_uid_does_not_remove_the_p(tmp_path, config):
    filler = fx.trains("F", "AAAA", HOUR_14)
    assert _rail(tmp_path, config, filler, fx.cancel_lines("Z99999", "261216", "261216")) == ["AAA"]


def test_rail_overlay_o_that_moves_the_call_out_of_hour_14_drops_the_station(tmp_path, config):
    p = fx.train_lines("F00000", "AAAA", "1400")
    o = fx.train_lines("F00000", "AAAA", "1500", stp="O", start="261216", end="261216")
    assert _rail(tmp_path, config, p, o) == []


def test_rail_overlay_on_another_date_leaves_the_p_in_force(tmp_path, config):
    p = fx.train_lines("F00000", "AAAA", "1400")
    o = fx.train_lines("F00000", "AAAA", "1500", stp="O", start="261217", end="261217")
    assert _rail(tmp_path, config, p, o) == ["AAA"]


def test_rail_overlay_o_calls_count_in_place_of_the_p(tmp_path, config):
    p = fx.train_lines("F00000", "AAAA", "2100")    # outside the 06-20 window
    o = fx.train_lines("F00000", "AAAA", "1400", stp="O", start="261216", end="261216")
    assert _rail(tmp_path, config, p, o) == ["AAA"]


def test_rail_station_filled_only_by_overlays_is_kept(tmp_path, config):
    # 28 P trains all call at 21:00 (outside the window); their overlays call every half hour
    times = fx.half_hourly()
    p = fx.trains("P", "AAAA", ["2100"] * len(times))
    o = []
    for i, t in enumerate(times):
        o += fx.train_lines(f"P{i:05d}", "AAAA", t, stp="O", start="261216", end="261216")
    assert _rail(tmp_path, config, p, o, base=False) == ["AAA"]


def test_rail_station_whose_p_times_are_all_overlaid_away_is_dropped(tmp_path, config):
    times = fx.half_hourly()
    p = fx.trains("P", "AAAA", times)
    o = []
    for i in range(len(times)):
        o += fx.train_lines(f"P{i:05d}", "AAAA", "2100", stp="O", start="261216", end="261216")
    assert _rail(tmp_path, config, p, o, base=False) == []


def test_rail_new_stp_n_schedule_on_the_date_counts_on_its_own(tmp_path, config):
    filler = fx.trains("N", "AAAA", HOUR_14, stp="N", start="261216", end="261216")
    assert _rail(tmp_path, config, filler) == ["AAA"]


def test_rail_one_day_n_schedule_on_another_date_does_not_fill_a_gap(tmp_path, config):
    filler = fx.trains("N", "AAAA", HOUR_14, stp="N", start="261217", end="261217")
    assert _rail(tmp_path, config, filler) == []


def test_rail_activity_u_counts_as_a_departure(tmp_path, config):
    assert _rail(tmp_path, config, fx.trains("F", "AAAA", HOUR_14, activity="U")) == ["AAA"]


def test_rail_activity_d_only_does_not_count(tmp_path, config):
    assert _rail(tmp_path, config, fx.trains("F", "AAAA", HOUR_14, activity="D")) == []


def test_rail_station_with_d_only_in_every_hour_is_dropped(tmp_path, config):
    lines = fx.trains("D", "AAAA", fx.half_hourly(), activity="D")
    assert _rail(tmp_path, config, lines, base=False) == []


# -- bus --

def _bus(config, services, calendar_dates=None):
    st, trips, cal = fx.gtfs_frames(services)
    return list(ttu.bus_highly_serviced_stops(
        st, trips, cal, _naptan_bus(), config, calendar_dates_df=calendar_dates)["ATCOCode"])


def _gap_services(filler_service):
    """BUSHALF served every half hour except hour 14 (S_WEEKDAY) plus hour 14 on filler_service."""
    return [("BUSHALF", "S_WEEKDAY", NO_14), ("BUSHALF", filler_service, HOUR_14)]


def test_bus_control_valid_service_fills_hour_14(config):
    assert _bus(config, _gap_services("S_WEEKDAY")) == ["BUSHALF"]


@pytest.mark.parametrize("service", ["S_EXPIRED", "S_FUTURE"])
def test_bus_service_whose_calendar_range_excludes_the_date_does_not_count(config, service):
    assert _bus(config, _gap_services(service)) == []


def test_bus_service_running_for_exactly_the_date_counts(config):
    assert _bus(config, _gap_services("S_ONEDAY")) == ["BUSHALF"]


def test_bus_expired_service_alone_does_not_make_a_stop_highly_serviced(config):
    assert _bus(config, [("BUSHALF", "S_EXPIRED", fx.half_hourly())]) == []


def test_bus_exception_type_2_on_the_date_removes_the_service(config):
    cd = fx.calendar_dates(("S_REMOVE", "20261216", 2))
    assert _bus(config, _gap_services("S_REMOVE"), cd) == []


def test_bus_exception_type_2_on_another_date_leaves_the_service(config):
    cd = fx.calendar_dates(("S_REMOVE", "20261217", 2))
    assert _bus(config, _gap_services("S_REMOVE"), cd) == ["BUSHALF"]


def test_bus_exception_type_2_for_another_service_leaves_the_service(config):
    cd = fx.calendar_dates(("S_ONEDAY", "20261216", 2))
    assert _bus(config, _gap_services("S_REMOVE"), cd) == ["BUSHALF"]


def test_bus_exception_type_1_adds_a_service_missing_from_calendar(config):
    services = _gap_services("S_ADDED")                       # S_ADDED has no calendar row
    assert _bus(config, services) == []
    cd = fx.calendar_dates(("S_ADDED", "20261216", 1))
    assert _bus(config, services, cd) == ["BUSHALF"]


def test_bus_exception_type_1_adds_a_service_whose_wednesday_flag_is_0(config):
    services = _gap_services("S_THURSDAY")                    # wednesday = 0
    assert _bus(config, services) == []
    cd = fx.calendar_dates(("S_THURSDAY", "20261216", 1))
    assert _bus(config, services, cd) == ["BUSHALF"]


def test_bus_exception_type_1_on_another_date_does_not_add_the_service(config):
    cd = fx.calendar_dates(("S_ADDED", "20261217", 1))
    assert _bus(config, _gap_services("S_ADDED"), cd) == []


def test_bus_exception_type_1_adds_a_service_outside_its_calendar_range(config):
    cd = fx.calendar_dates(("S_EXPIRED", "20261216", 1))
    assert _bus(config, _gap_services("S_EXPIRED"), cd) == ["BUSHALF"]
