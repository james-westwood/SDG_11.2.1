"""TASK-08: streaming reader for the 6.4 GB GTFS stop_times.txt (whole-file load was OOM-killed).

API these tests require:

    time_table_utils.read_stop_times_filtered(path, trip_ids, early_hour, late_hour,
                                              chunksize=1_000_000) -> pd.DataFrame
        Reads stop_times.txt in chunks of `chunksize` rows with pd.read_csv(usecols=[trip_id,
        stop_id, departure_time], dtype=str, chunksize=...), keeps rows whose trip_id is in
        trip_ids and whose departure hour (first two characters before the first colon,
        so '25:10:00' is hour 25) is in range(early_hour, late_hour). Rows with an empty
        departure_time are dropped. Returns columns exactly [trip_id, stop_id, departure_time],
        as strings (leading zeros kept), in file order.

    time_table.SDG_bus_timetable.main() must not load stop_times whole: it works out the trip_ids
    running on config timetable_date from trips/calendar/calendar_dates, then calls
    ttu.read_stop_times_filtered(<data/england_bus_timetable/stop_times.txt>, trip_ids, early, late).
"""
import pandas as pd
import pytest
import yaml

from time_table import time_table_utils as ttu

HEADER = "trip_id,arrival_time,stop_id,departure_time,stop_sequence,pickup_type"

# (trip_id, stop_id, departure_time); extra columns are written around them
ROWS = [
    ("007", "00123", "05:59:59"),    # before the window
    ("007", "00123", "06:00:00"),    # first second of the window: kept
    ("007", "00456", "06:30:00"),
    ("008", "00123", "07:15:00"),    # trip not wanted
    ("007", "00456", "19:59:59"),    # last second of the window: kept
    ("007", "00456", "20:00:00"),    # window is range(6, 20): excluded
    ("009", "00789", "12:00:00"),
    ("007", "00789", "25:10:00"),    # after midnight GTFS time: hour 25, excluded
    ("009", "00123", ""),            # no departure time: dropped
    ("009", "00123", "13:45:00"),
    ("010", "00999", "09:00:00"),    # trip not wanted
    ("007", "00123", "14:00:00"),
]
WANTED = {"007", "009"}


def _write(tmp_path, rows=ROWS):
    path = tmp_path / "stop_times.txt"
    lines = [HEADER] + [f"{t},XX:XX:XX,{s},{d},{i},0" for i, (t, s, d) in enumerate(rows)]
    path.write_text("\n".join(lines) + "\n")
    return str(path)


EXPECTED = [("007", "00123", "06:00:00"), ("007", "00456", "06:30:00"),
            ("007", "00456", "19:59:59"), ("009", "00789", "12:00:00"),
            ("009", "00123", "13:45:00"), ("007", "00123", "14:00:00")]


def _tuples(df):
    return list(zip(df["trip_id"].astype(str), df["stop_id"].astype(str),
                    df["departure_time"].astype(str)))


def test_result_has_exactly_the_three_columns_in_order(tmp_path):
    out = ttu.read_stop_times_filtered(_write(tmp_path), WANTED, 6, 20)
    assert list(out.columns) == ["trip_id", "stop_id", "departure_time"]


def test_result_matches_hand_worked_rows(tmp_path):
    out = ttu.read_stop_times_filtered(_write(tmp_path), WANTED, 6, 20)
    assert _tuples(out) == EXPECTED


def test_result_equals_filtering_a_full_read_csv(tmp_path):
    path = _write(tmp_path)
    full = pd.read_csv(path, dtype=str)
    hour = pd.to_numeric(full["departure_time"].str.split(":").str[0], errors="coerce")
    ref = full[full["trip_id"].isin(WANTED) & hour.between(6, 19)]
    out = ttu.read_stop_times_filtered(path, WANTED, 6, 20)
    assert _tuples(out) == _tuples(ref)


def test_leading_zeros_in_ids_are_kept(tmp_path):
    out = ttu.read_stop_times_filtered(_write(tmp_path), WANTED, 6, 20)
    assert set(out["trip_id"]) == {"007", "009"}
    assert "00123" in set(out["stop_id"])


def test_hour_window_follows_the_arguments(tmp_path):
    out = ttu.read_stop_times_filtered(_write(tmp_path), WANTED, 12, 14)
    assert _tuples(out) == [("009", "00789", "12:00:00"), ("009", "00123", "13:45:00")]


def test_times_past_24_hours_are_excluded_even_in_a_wide_window(tmp_path):
    out = ttu.read_stop_times_filtered(_write(tmp_path), WANTED, 6, 24)
    assert "25:10:00" not in set(out["departure_time"])


@pytest.mark.parametrize("chunksize", [1, 2, 3, 5, 11, 12, 13, 1_000_000])
def test_chunk_boundaries_do_not_drop_or_duplicate_rows(tmp_path, chunksize):
    out = ttu.read_stop_times_filtered(_write(tmp_path), WANTED, 6, 20, chunksize=chunksize)
    assert _tuples(out) == EXPECTED


def test_chunksize_is_passed_to_read_csv_so_the_file_is_streamed(tmp_path, monkeypatch):
    calls = []
    real = pd.read_csv

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return real(*args, **kwargs)
    monkeypatch.setattr(pd, "read_csv", spy)
    out = ttu.read_stop_times_filtered(_write(tmp_path), WANTED, 6, 20, chunksize=3)
    assert _tuples(out) == EXPECTED
    assert len(calls) == 1 and calls[0]["chunksize"] == 3


def _spy_usecols(monkeypatch):
    calls = []
    real = pd.read_csv

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return real(*args, **kwargs)
    monkeypatch.setattr(pd, "read_csv", spy)
    return calls


def _streaming_usecols(calls):
    # the data read is the call that streams (chunksize); a header peek may precede it
    streaming = [c for c in calls if c.get("chunksize")]
    assert len(streaming) == 1
    return set(streaming[0]["usecols"])


def test_only_the_needed_columns_are_read(tmp_path, monkeypatch):
    calls = _spy_usecols(monkeypatch)
    out = ttu.read_stop_times_filtered(_write(tmp_path), WANTED, 6, 20, chunksize=3)
    # header has pickup_type: it is read too, but no other column
    # (arrival_time, stop_sequence, stop_headsign, shape_dist_traveled ...)
    assert _streaming_usecols(calls) == {"trip_id", "stop_id", "departure_time", "pickup_type"}
    assert set(out.columns) == {"trip_id", "stop_id", "departure_time"}


def test_only_the_three_columns_are_read_when_header_has_no_pickup_type(tmp_path, monkeypatch):
    path = tmp_path / "stop_times.txt"
    path.write_text("trip_id,arrival_time,stop_id,departure_time,stop_sequence,stop_headsign\n"
                    "007,XX,00123,08:00:00,1,x\n")
    calls = _spy_usecols(monkeypatch)
    out = ttu.read_stop_times_filtered(str(path), WANTED, 6, 20, chunksize=3)
    assert _streaming_usecols(calls) == {"trip_id", "stop_id", "departure_time"}
    assert _tuples(out) == [("007", "00123", "08:00:00")]


def test_empty_result_when_no_trip_matches(tmp_path):
    out = ttu.read_stop_times_filtered(_write(tmp_path), {"nope"}, 6, 20, chunksize=3)
    assert len(out) == 0
    assert list(out.columns) == ["trip_id", "stop_id", "departure_time"]


def test_empty_result_when_trip_ids_is_empty(tmp_path):
    out = ttu.read_stop_times_filtered(_write(tmp_path), set(), 6, 20)
    assert len(out) == 0
    assert list(out.columns) == ["trip_id", "stop_id", "departure_time"]


def test_empty_result_when_matching_trips_have_no_departure_in_window(tmp_path):
    out = ttu.read_stop_times_filtered(_write(tmp_path), {"008"}, 8, 20)   # 008 only at 07:15
    assert len(out) == 0


# ---- SDG_bus_timetable.main uses the streaming reader ------------------------------------------

def _write_gtfs_small(directory):
    directory.mkdir(parents=True)
    (directory / "stop_times.txt").write_text(HEADER + "\n")   # must never be loaded whole
    (directory / "trips.txt").write_text(
        "route_id,service_id,trip_id\n"
        "R1,S_WEEKDAY,TRIP_WD1\nR1,S_WEEKDAY,TRIP_WD2\n"
        "R1,S_WEEKEND,TRIP_WE\nR1,S_EXPIRED,TRIP_EXP\n"
        "R1,S_ADDED,TRIP_ADDED\nR1,S_REMOVED,TRIP_REMOVED\n")
    (directory / "calendar.txt").write_text(
        "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
        "S_WEEKDAY,1,1,1,1,1,0,0,20261201,20270301\n"
        "S_WEEKEND,0,0,0,0,0,1,1,20261201,20270301\n"
        "S_EXPIRED,1,1,1,1,1,0,0,20261101,20261215\n"
        "S_REMOVED,1,1,1,1,1,0,0,20261201,20270301\n")
    (directory / "calendar_dates.txt").write_text(
        "service_id,date,exception_type\n"
        "S_ADDED,20261216,1\nS_REMOVED,20261216,2\n")


def test_bus_main_reads_stop_times_through_the_streaming_reader(tmp_path, monkeypatch):
    from time_table import SDG_bus_timetable as bus

    with open("config.yaml", encoding="utf-8") as fh:
        config = yaml.safe_load(fh)
    config.update(early_timetable_hour=6, late_timetable_hour=20, timetable_day="wednesday",
                  timetable_date="2026-12-16", day_filter="general")
    # This test covers the national single-file path; the regional default is in test_bods_regional.py
    config["bus_feed"] = "national"
    config["bus_timetable_date"] = None  # this test sets its own timetable_date above
    # This test is about streaming, not join coverage: the one-trip fixture would fail the real
    # minimum rates in config.yaml, so every join minimum is overridden to 0.0 here.
    config["join_coverage"] = {name: 0.0 for name in config["join_coverage"]}
    monkeypatch.chdir(tmp_path)
    _write_gtfs_small(tmp_path / "data" / "england_bus_timetable")

    monkeypatch.setattr(bus, "_load_config", lambda: config)
    monkeypatch.setattr(bus, "_download_if_needed", lambda *a, **k: None)
    naptan = pd.DataFrame({"ATCOCode": ["BUSHALF", "BUSOTHER"], "NaptanCode": ["nh", "no"],
                           "Easting": [1.0, 2.0], "Northing": [1.0, 2.0],
                           "StopType": ["BCT", "BCT"]})
    monkeypatch.setattr(bus.di, "get_stops_file", lambda *a, **k: naptan)

    def no_whole_load(file_nm=None, *a, **k):
        if file_nm == "stop_times":
            raise AssertionError("stop_times was loaded whole instead of streamed")
        return real_csv_to_df(file_nm, *a, **k)
    real_csv_to_df = bus.di.csv_to_df
    monkeypatch.setattr(bus.di, "csv_to_df", no_whole_load)

    def no_whole_feather(name, *a, **k):
        if name == "stop_times":
            raise AssertionError("stop_times feather was loaded whole")
        return real_feath(name, *a, **k)
    real_feath = bus.di.feath_to_df
    monkeypatch.setattr(bus.di, "feath_to_df", no_whole_feather)

    calls = []
    served = pd.DataFrame({"trip_id": ["TRIP_WD1"] * 28,
                           "stop_id": ["BUSHALF"] * 28,
                           "departure_time": [f"{h:02d}:{m:02d}:00" for h in range(6, 20)
                                             for m in (0, 30)]})

    def fake_reader(*args, **kwargs):
        calls.append((args, kwargs))
        return served
    monkeypatch.setattr(bus.ttu, "read_stop_times_filtered", fake_reader)

    bus.main()

    assert len(calls) == 1
    args, kwargs = calls[0]
    names = ["path", "trip_ids", "early_hour", "late_hour"]
    got = {**dict(zip(names, args)), **kwargs}
    assert str(got["path"]).replace("\\", "/").endswith("england_bus_timetable/stop_times.txt")
    # Running on 2026-12-16: weekday service trips plus the added one; not weekend, expired, removed
    assert {str(t) for t in got["trip_ids"]} == {"TRIP_WD1", "TRIP_WD2", "TRIP_ADDED"}
    assert (got["early_hour"], got["late_hour"]) == (6, 20)

    # The frame the reader returned is what the stops are computed from
    out = pd.read_csv(tmp_path / "data" / "england_bus_timetable" / "bus_highly_serviced_stops.csv")
    assert list(out["NaptanCode"]) == ["nh"]
