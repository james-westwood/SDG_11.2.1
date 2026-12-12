"""FIX-08: bus departures must be boardable (GTFS pickup_type 0 or empty; 1, 2, 3 dropped)."""
import pandas as pd
import pytest
import yaml

from time_table import time_table_utils as ttu
from tests.fixtures import timetable_fixture as fx

HEADER = "trip_id,arrival_time,stop_id,departure_time,stop_sequence,pickup_type"
COLS = ["trip_id", "stop_id", "departure_time"]


def _write(tmp_path, rows, header=HEADER, with_pickup=True):
    """rows: (trip, stop, departure, pickup_type-as-text)."""
    path = tmp_path / "stop_times.txt"
    lines = [header]
    for i, (t, s, d, p) in enumerate(rows):
        line = f"{t},XX:XX:XX,{s},{d},{i}"
        lines.append(line + (f",{p}" if with_pickup else ""))
    path.write_text("\n".join(lines) + "\n")
    return str(path)


def _read(path, trips, chunksize=1_000_000):
    return ttu.read_stop_times_filtered(path, trips, 6, 20, chunksize=chunksize)


@pytest.mark.parametrize("pickup,kept", [("0", True), ("", True), ("1", False),
                                         ("2", False), ("3", False)])
def test_single_call_kept_only_for_pickup_type_0_or_empty(tmp_path, pickup, kept):
    path = _write(tmp_path, [("T1", "S1", "08:00:00", pickup)])
    out = _read(path, {"T1"})
    assert len(out) == (1 if kept else 0)
    if kept:
        assert list(out.columns) == COLS


def test_mixed_pickup_types_keep_only_boardable_in_file_order(tmp_path):
    rows = [("T1", "S1", "08:00:00", "0"), ("T1", "S2", "08:05:00", "1"),
            ("T1", "S3", "08:10:00", ""), ("T1", "S4", "08:15:00", "2"),
            ("T1", "S5", "08:20:00", "3"), ("T1", "S6", "08:25:00", "0")]
    out = _read(_write(tmp_path, rows), {"T1"})
    assert list(out["stop_id"]) == ["S1", "S3", "S6"]
    assert list(out.columns) == COLS


def test_file_without_pickup_type_column_keeps_every_call(tmp_path):
    header = "trip_id,arrival_time,stop_id,departure_time,stop_sequence"
    rows = [("T1", "S1", "08:00:00", ""), ("T1", "S2", "09:00:00", "")]
    out = _read(_write(tmp_path, rows, header=header, with_pickup=False), {"T1"})
    assert list(out["stop_id"]) == ["S1", "S2"]


def test_pickup_type_column_not_in_result(tmp_path):
    out = _read(_write(tmp_path, [("T1", "S1", "08:00:00", "0")]), {"T1"})
    assert list(out.columns) == COLS


@pytest.mark.parametrize("chunksize", [1, 2, 3, 4, 100])
def test_pickup_filter_is_independent_of_chunk_boundaries(tmp_path, chunksize):
    pickups = ["1", "0", "", "3", "2", "0", "1", "", "0"]
    rows = [("T1", f"S{i}", f"{6 + i:02d}:00:00", p) for i, p in enumerate(pickups)]
    out = _read(_write(tmp_path, rows), {"T1"}, chunksize=chunksize)
    assert list(out["stop_id"]) == ["S1", "S2", "S5", "S7", "S8"]


# ---- end to end through bus_highly_serviced_stops ---------------------------------------------

@pytest.fixture
def config():
    with open("config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    cfg.update(early_timetable_hour=6, late_timetable_hour=20, timetable_day="wednesday",
               day_filter="general", timetable_date="2026-12-16")
    return cfg


def _naptan():
    return pd.DataFrame({"ATCOCode": ["SETDOWN", "MIXED"], "NaptanCode": ["a", "b"],
                         "Easting": [1.0, 2.0], "Northing": [3.0, 4.0], "StopType": ["BCT"] * 2})


def _end_to_end(tmp_path, config, services, pickup_for, chunksize):
    """services as for gtfs_frames; pickup_for(stop_id, time) -> pickup_type text."""
    st, trips, cal = fx.gtfs_frames(services)
    rows = [(r.trip_id, r.stop_id, r.departure_time, pickup_for(r.stop_id, r.departure_time))
            for r in st.itertuples()]
    out = _read(_write(tmp_path, rows), set(trips["trip_id"]), chunksize=chunksize)
    return ttu.bus_highly_serviced_stops(out, trips, cal, _naptan(), config)


@pytest.mark.parametrize("chunksize", [1, 7, 1_000_000])
def test_stop_with_only_set_down_calls_is_not_highly_serviced(tmp_path, config, chunksize):
    out = _end_to_end(tmp_path, config, [("SETDOWN", "S_WEEKDAY", fx.half_hourly())],
                      lambda s, t: "1", chunksize)
    assert len(out) == 0


@pytest.mark.parametrize("chunksize", [1, 7, 1_000_000])
def test_one_boardable_call_per_hour_among_set_down_calls_still_passes(tmp_path, config,
                                                                      chunksize):
    # half-hourly calls: the :00 call is boardable (empty), the :30 call is set-down only
    out = _end_to_end(tmp_path, config, [("MIXED", "S_WEEKDAY", fx.half_hourly())],
                      lambda s, t: "" if str(t)[3:5] == "00" else "1", chunksize)
    assert list(out["ATCOCode"]) == ["MIXED"]


def test_stop_loses_status_when_an_hours_only_call_is_set_down(tmp_path, config):
    out = _end_to_end(tmp_path, config, [("MIXED", "S_WEEKDAY", fx.half_hourly())],
                      lambda s, t: "1" if str(t).startswith("12") else "0", 3)
    assert len(out) == 0
