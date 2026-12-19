"""TASK-32 (red step): hardening of the regional BODS feed loader and the bus step.

Interface under test (src/time_table/bods_regional.py, SDG_bus_timetable.py):
  merge_trips(frames)            ValueError containing the trip_id when a repeated trip_id has a
                                 different route_id or service_id; identical repeats still dedupe.
  load_regional_feed(zip_dir, regions, config, date)
      ValueError 'no services run on' / 'outside the calendar range' / below the floor
      config.get('bus_min_running_trips', 0) (config.yaml sets 100000); one INFO log line per region
      with the region, running trips and stop_times rows kept; ValueError naming the regions when
      pickup_type presence differs ('pickup_type'); ValueError when a region keeps 0 rows
      ('no stop_times rows').
  SDG_bus_timetable.main          ValueError('bus_feed') for a value other than regional or national.
"""
import datetime
import logging
import zipfile

import pandas as pd
import pytest
import yaml

from time_table import bods_regional as br

DATE = datetime.date(2026, 12, 16)  # a Wednesday
CAL = ("service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
       "SW,1,1,1,1,1,0,0,20261201,20270301\n"
       "SX,0,0,0,0,0,1,1,20261201,20270301\n")
CFG = {"early_timetable_hour": 6, "late_timetable_hour": 20, "bus_min_running_trips": 0}


def _trips(rows):
    return pd.DataFrame(rows, columns=["route_id", "service_id", "trip_id"])


def make_zip(zip_dir, region, trips, stop_rows, calendar=CAL, pickup=True):
    zip_dir.mkdir(parents=True, exist_ok=True)
    path = zip_dir / f"{region}.zip"
    header = "trip_id,arrival_time,departure_time,stop_id,stop_sequence" + (
        ",pickup_type\n" if pickup else "\n")
    body = "".join(f"{t},{d},{d},{s},{i}" + (",0\n" if pickup else "\n")
                   for i, (t, s, d) in enumerate(stop_rows))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("trips.txt", "route_id,service_id,trip_id\n"
                   + "".join(f"{r},{s},{t}\n" for r, s, t in trips))
        z.writestr("calendar.txt", calendar)
        z.writestr("stop_times.txt", header + body)
        z.writestr("stops.txt", "stop_id,stop_name\nBUS1,One\n")
    return path


# ---- (1) merge_trips conflicts ------------------------------------------------------------

def test_merge_trips_differing_route_id_raises_naming_trip():
    a = _trips([("RA", "S1", "T_CLASH")])
    b = _trips([("RB", "S1", "T_CLASH")])
    with pytest.raises(ValueError, match="T_CLASH"):
        br.merge_trips([a, b])


def test_merge_trips_differing_service_id_raises_naming_trip():
    a = _trips([("R1", "SA", "T_CLASH2")])
    b = _trips([("R1", "SB", "T_CLASH2")])
    with pytest.raises(ValueError, match="T_CLASH2"):
        br.merge_trips([a, b])


def test_merge_trips_conflict_within_one_frame_also_raises():
    a = _trips([("R1", "SA", "T_IN"), ("R2", "SA", "T_IN")])
    with pytest.raises(ValueError, match="T_IN"):
        br.merge_trips([a])


def test_merge_trips_identical_repeats_still_dedupe():
    a = _trips([("R1", "S1", "T1"), ("R1", "S1", "T2")])
    b = _trips([("R1", "S1", "T2"), ("R1", "S1", "T2"), ("R9", "S2", "T3")])
    out = br.merge_trips([a, b])
    assert list(out["trip_id"]) == ["T1", "T2", "T3"]
    assert list(out["route_id"]) == ["R1", "R1", "R9"]


# ---- (2) service, calendar-range and floor checks -----------------------------------------

def test_no_service_running_on_the_date_raises(tmp_path):
    # date inside the calendar range, but only the weekend service exists
    cal = CAL.replace("SW,1,1,1,1,1,0,0", "SW,0,0,0,0,0,0,0")
    make_zip(tmp_path, "london", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")], calendar=cal)
    with pytest.raises(ValueError, match="no services run on"):
        br.load_regional_feed(tmp_path, ["london"], CFG, DATE)


@pytest.mark.parametrize("date", [datetime.date(2026, 11, 30), datetime.date(2027, 3, 2),
                                  datetime.date(2030, 1, 2)])
def test_date_outside_calendar_range_raises(tmp_path, date):
    make_zip(tmp_path, "london", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")])
    with pytest.raises(ValueError, match="outside the calendar range"):
        br.load_regional_feed(tmp_path, ["london"], CFG, date)


@pytest.mark.parametrize("date", [datetime.date(2026, 12, 2), datetime.date(2027, 3, 1)])
def test_date_on_calendar_range_edges_is_accepted(tmp_path, date):
    # 2026-12-02 is a Wednesday (first weekday after start), 2027-03-01 a Monday = the end date
    make_zip(tmp_path, "london", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")])
    trips, *_ = br.load_regional_feed(tmp_path, ["london"], CFG, date)
    assert len(trips) == 1


def test_running_trips_below_floor_raises(tmp_path):
    make_zip(tmp_path, "london", [("R1", "SW", "T1"), ("R1", "SW", "T2")],
             [("T1", "BUS1", "08:00:00"), ("T2", "BUS1", "09:00:00")])
    with pytest.raises(ValueError):
        br.load_regional_feed(tmp_path, ["london"], {**CFG, "bus_min_running_trips": 3}, DATE)


def test_running_trips_at_floor_is_accepted(tmp_path):
    make_zip(tmp_path, "london", [("R1", "SW", "T1"), ("R1", "SW", "T2")],
             [("T1", "BUS1", "08:00:00"), ("T2", "BUS1", "09:00:00")])
    *_, st, seen = br.load_regional_feed(tmp_path, ["london"], {**CFG, "bus_min_running_trips": 2}, DATE)
    assert len(st) == 2


def test_floor_counts_running_trips_not_all_trips(tmp_path):
    # 2 weekday trips run, 3 weekend trips do not: a floor of 3 must fail
    make_zip(tmp_path, "london",
             [("R1", "SW", "T1"), ("R1", "SW", "T2"), ("R1", "SX", "W1"), ("R1", "SX", "W2"),
              ("R1", "SX", "W3")],
             [("T1", "BUS1", "08:00:00"), ("T2", "BUS1", "09:00:00")])
    with pytest.raises(ValueError):
        br.load_regional_feed(tmp_path, ["london"], {**CFG, "bus_min_running_trips": 3}, DATE)


def test_floor_default_in_code_is_zero_so_small_fixtures_pass(tmp_path):
    make_zip(tmp_path, "london", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")])
    cfg = {"early_timetable_hour": 6, "late_timetable_hour": 20}  # no bus_min_running_trips
    *_, st, _ = br.load_regional_feed(tmp_path, ["london"], cfg, DATE)
    assert len(st) == 1


def test_config_yaml_sets_the_running_trips_floor_to_100000():
    with open("config.yaml", encoding="utf-8") as fh:
        config = yaml.safe_load(fh)
    assert config["bus_min_running_trips"] == 100000


# ---- (3) per-region log, pickup_type consistency, empty regions ----------------------------

def test_one_info_line_per_region_with_running_trips_and_rows_kept(tmp_path, caplog):
    # london: 3 running trips (+1 weekend), 7 rows kept; wales: 1 running trip, 2 rows kept
    make_zip(tmp_path, "london",
             [("R1", "SW", "A1"), ("R1", "SW", "A2"), ("R1", "SW", "A3"), ("R1", "SX", "AW")],
             [("A1", "BUS1", "07:00:00"), ("A1", "BUS1", "08:00:00"), ("A1", "BUS1", "09:00:00"),
              ("A2", "BUS1", "10:00:00"), ("A2", "BUS1", "11:00:00"),
              ("A3", "BUS1", "12:00:00"), ("A3", "BUS1", "13:00:00"),
              ("A3", "BUS1", "05:00:00"), ("AW", "BUS1", "10:00:00")])
    make_zip(tmp_path, "wales", [("R2", "SW", "B1")],
             [("B1", "BUS1", "08:00:00"), ("B1", "BUS1", "09:00:00")])
    with caplog.at_level(logging.INFO):
        br.load_regional_feed(tmp_path, ["london", "wales"], CFG, DATE)
    info = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    lon = [m for m in info if "london" in m and "running" in m.lower()]
    wal = [m for m in info if "wales" in m and "running" in m.lower()]
    assert len(lon) == 1 and len(wal) == 1
    import re
    assert "3" in re.findall(r"\d+", lon[0]) and "7" in re.findall(r"\d+", lon[0])
    assert "1" in re.findall(r"\d+", wal[0]) and "2" in re.findall(r"\d+", wal[0])


def test_pickup_type_presence_differing_between_regions_raises_naming_regions(tmp_path):
    make_zip(tmp_path, "london", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")], pickup=True)
    make_zip(tmp_path, "wales", [("R1", "SW", "T2")], [("T2", "BUS1", "08:00:00")], pickup=False)
    with pytest.raises(ValueError, match="pickup_type") as exc:
        br.load_regional_feed(tmp_path, ["london", "wales"], CFG, DATE)
    assert "london" in str(exc.value) and "wales" in str(exc.value)


def test_pickup_type_absent_everywhere_is_accepted(tmp_path):
    make_zip(tmp_path, "london", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")], pickup=False)
    make_zip(tmp_path, "wales", [("R1", "SW", "T2")], [("T2", "BUS1", "08:00:00")], pickup=False)
    *_, st, _ = br.load_regional_feed(tmp_path, ["london", "wales"], CFG, DATE)
    assert len(st) == 2


def test_region_keeping_zero_stop_times_rows_raises_naming_region(tmp_path):
    make_zip(tmp_path, "london", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")])
    # wales: its only running trip departs at 21:00, outside the 06-20 window
    make_zip(tmp_path, "wales", [("R1", "SW", "T2")], [("T2", "BUS1", "21:00:00")])
    with pytest.raises(ValueError, match="no stop_times rows") as exc:
        br.load_regional_feed(tmp_path, ["london", "wales"], CFG, DATE)
    assert "wales" in str(exc.value)


# ---- (4) unknown bus_feed -----------------------------------------------------------------

def test_main_unknown_bus_feed_raises(tmp_path, monkeypatch):
    from time_table import SDG_bus_timetable as bus
    with open("config.yaml", encoding="utf-8") as fh:
        config = yaml.safe_load(fh)
    config.update(early_timetable_hour=6, late_timetable_hour=20, timetable_day="wednesday",
                  timetable_date="2026-12-16", day_filter="general", bus_timetable_date=None,
                  bus_feed="regonal")
    config["join_coverage"] = {name: 0.0 for name in config["join_coverage"]}
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data" / "england_bus_timetable").mkdir(parents=True)
    monkeypatch.setattr(bus, "_load_config", lambda: config)
    monkeypatch.setattr(bus, "_download_if_needed", lambda *a, **k: None)
    monkeypatch.setattr(bus.bods_regional, "download_regions", lambda *a, **k: None)
    with pytest.raises(ValueError, match="bus_feed"):
        bus.main()
