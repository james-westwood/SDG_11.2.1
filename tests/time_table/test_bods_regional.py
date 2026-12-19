"""TASK-26: build the bus highly serviced stops from the 11 BODS regional GTFS zips (TDD red step).

API these tests require (new module src/time_table/bods_regional.py, imported as
`from time_table import bods_regional`):

    TRUNCATION_BYTES = 6_438_256_715
    check_region_zip(path)            ValueError if not a zip; message has 'Invalid region' for the
                                      34-byte JSON error body {"errors":["Invalid region name"]}
    check_not_truncated(size_bytes, region, cap=TRUNCATION_BYTES, tolerance=0.01)
                                      ValueError naming the region when size >= cap*(1-tolerance)
    merge_trips / merge_calendars / merge_calendar_dates / merge_stop_times   (see tests)
    load_regional_feed(zip_dir, regions, config, date)
        -> (trips_df, calendar_df, calendar_dates_df, stop_times_df, seen_trip_ids)
    download_regions(config, zip_dir)  uses data_ingest.grab_zip and config keys
        eng_bus_timetable_regions (list) and eng_bus_timetable_region_url (with '{region}')

    time_table.SDG_bus_timetable.main(): config['bus_feed'] == 'regional' (the default when the key
    is absent) calls bods_regional.download_regions then load_regional_feed, with the zip folder
    from config['eng_bus_timetable_zip_dir'] (new key; ASSUMPTION of these tests, default
    data/england_bus_timetable/regional). 'national' keeps the existing single-file behaviour.
    main must reach the module as `SDG_bus_timetable.bods_regional`.
"""
import datetime
import os
import time
import zipfile

import pandas as pd
import pytest
import yaml

import data_ingest as di

DATE = datetime.date(2026, 12, 16)  # a Wednesday
CAP = 6_438_256_715


@pytest.fixture
def br():
    from time_table import bods_regional
    return bods_regional


# ---- zip validity ---------------------------------------------------------------------------

def test_check_region_zip_rejects_the_34_byte_json_error_body(br, tmp_path):
    body = b'{"errors":["Invalid region name"]}'
    assert len(body) == 34
    p = tmp_path / "bogus.zip"
    p.write_bytes(body)
    with pytest.raises(ValueError, match="Invalid region"):
        br.check_region_zip(p)


def test_check_region_zip_rejects_other_non_zip_content(br, tmp_path):
    p = tmp_path / "junk.zip"
    p.write_bytes(b"<html>nope</html>")
    with pytest.raises(ValueError):
        br.check_region_zip(p)


def test_check_region_zip_accepts_a_real_zip(br, tmp_path):
    p = tmp_path / "ok.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("trips.txt", "route_id,service_id,trip_id\n")
    assert br.check_region_zip(p) is None


# ---- truncation guard -----------------------------------------------------------------------

def test_truncation_bytes_constant(br):
    assert br.TRUNCATION_BYTES == CAP


def test_truncation_guard_raises_exactly_at_the_one_percent_line(br):
    line = CAP * 0.99
    with pytest.raises(ValueError, match="east_anglia"):
        br.check_not_truncated(int(line) + 1, "east_anglia")
    with pytest.raises(ValueError, match="east_anglia"):
        br.check_not_truncated(int(__import__("math").ceil(line)), "east_anglia")


def test_truncation_guard_raises_at_and_above_the_cap(br):
    for size in (CAP, CAP + 1, CAP * 2):
        with pytest.raises(ValueError, match="london"):
            br.check_not_truncated(size, "london")


def test_truncation_guard_passes_below_the_line(br):
    assert br.check_not_truncated(int(CAP * 0.99) - 1, "wales") is None
    assert br.check_not_truncated(0, "wales") is None
    assert br.check_not_truncated(3_000_000_000, "scotland") is None


def test_truncation_guard_honours_custom_cap_and_tolerance(br):
    with pytest.raises(ValueError):
        br.check_not_truncated(950, "x", cap=1000, tolerance=0.05)
    assert br.check_not_truncated(949, "x", cap=1000, tolerance=0.05) is None


# ---- merges ---------------------------------------------------------------------------------

def _trips(rows):
    return pd.DataFrame(rows, columns=["route_id", "service_id", "trip_id"])


def test_merge_trips_keeps_a_trip_in_two_regions_once(br):
    a = _trips([("R1", "S1", "T1"), ("R1", "S1", "T2")])
    b = _trips([("R1", "S1", "T2"), ("R9", "S2", "T3")])
    out = br.merge_trips([a, b])
    assert list(out["trip_id"]) == ["T1", "T2", "T3"]
    assert list(out.index) == [0, 1, 2]
    assert list(out["service_id"]) == ["S1", "S1", "S2"]


def test_merge_trips_keeps_first_occurrence(br):
    a = _trips([("RA", "SA", "T1"), ("RB", "SB", "T2")])
    b = _trips([("RB", "SB", "T2"), ("RA", "SA", "T1")])  # same trips, different row order
    out = br.merge_trips([a, b])
    assert out.to_dict("records") == [{"route_id": "RA", "service_id": "SA", "trip_id": "T1"},
                                      {"route_id": "RB", "service_id": "SB", "trip_id": "T2"}]
    assert list(out.index) == [0, 1]


def test_merge_trips_handles_category_dtype(br):
    a = _trips([("R1", "S1", "T1")]).astype("category")
    b = _trips([("R1", "S1", "T1"), ("R2", "S2", "T2")]).astype("category")
    out = br.merge_trips([a, b])
    assert sorted(out["trip_id"].astype(str)) == ["T1", "T2"]


CAL_COLS = ["service_id", "monday", "tuesday", "wednesday", "thursday", "friday",
            "saturday", "sunday", "start_date", "end_date"]


def _cal(rows):
    return pd.DataFrame(rows, columns=CAL_COLS)


WD = ("S1", 1, 1, 1, 1, 1, 0, 0, "20261201", "20270301")


def test_merge_calendars_drops_identical_duplicates(br):
    out = br.merge_calendars([_cal([WD]), _cal([WD, ("S2", 0, 0, 0, 0, 0, 1, 1, "20261201", "20270301")])])
    assert sorted(out["service_id"]) == ["S1", "S2"]
    assert len(out) == 2


def test_merge_calendars_raises_naming_service_with_conflicting_rows(br):
    other = ("S1", 1, 1, 1, 1, 1, 1, 0, "20261201", "20270301")  # also runs Saturday
    with pytest.raises(ValueError, match="S1"):
        br.merge_calendars([_cal([WD]), _cal([other])])


def test_merge_calendars_conflict_in_end_date_only_raises(br):
    other = WD[:-1] + ("20270302",)
    with pytest.raises(ValueError, match="S1"):
        br.merge_calendars([_cal([WD]), _cal([other])])


def _cd(rows):
    return pd.DataFrame(rows, columns=["service_id", "date", "exception_type"])


def test_merge_calendar_dates_dedupes_and_skips_none(br):
    a = _cd([("S1", "20261216", 2), ("S2", "20261216", 1)])
    b = _cd([("S1", "20261216", 2)])
    out = br.merge_calendar_dates([a, None, b])
    assert len(out) == 2
    assert set(out["service_id"]) == {"S1", "S2"}


def test_merge_calendar_dates_all_none_returns_none(br):
    assert br.merge_calendar_dates([None, None]) is None


def test_merge_stop_times_drops_duplicates_on_the_three_columns(br):
    a = pd.DataFrame({"trip_id": ["T1", "T1"], "stop_id": ["A", "A"],
                      "departure_time": ["06:00:00", "07:00:00"]})
    b = pd.DataFrame({"trip_id": ["T1", "T2"], "stop_id": ["A", "A"],
                      "departure_time": ["06:00:00", "06:00:00"]})
    out = br.merge_stop_times([a, b])
    got = sorted(zip(out["trip_id"], out["stop_id"], out["departure_time"]))
    assert got == [("T1", "A", "06:00:00"), ("T1", "A", "07:00:00"), ("T2", "A", "06:00:00")]


# ---- synthetic regional zips ----------------------------------------------------------------

CAL_TXT = ("service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
           "SW,1,1,1,1,1,0,0,20261201,20270301\n"
           "SX,0,0,0,0,0,1,1,20261201,20270301\n")
ST_HEADER = "trip_id,arrival_time,departure_time,stop_id,stop_sequence,pickup_type\n"


def _st(rows):
    return ST_HEADER + "".join(f"{t},{d},{d},{s},{i},0\n" for i, (t, s, d) in enumerate(rows))


def make_zip(zip_dir, region, trips, stop_rows, calendar=CAL_TXT, calendar_dates=None):
    zip_dir.mkdir(parents=True, exist_ok=True)
    path = zip_dir / f"{region}.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("trips.txt", "route_id,service_id,trip_id\n"
                   + "".join(f"{r},{s},{t}\n" for r, s, t in trips))
        z.writestr("calendar.txt", calendar)
        if calendar_dates is not None:
            z.writestr("calendar_dates.txt", calendar_dates)
        z.writestr("stop_times.txt", _st(stop_rows))
        z.writestr("stops.txt", "stop_id,stop_name\nBUS1,One\n")
    return path


CFG = {"early_timetable_hour": 6, "late_timetable_hour": 20}


def test_load_regional_feed_dedupes_cross_region_trip_and_filters_hours(br, tmp_path):
    make_zip(tmp_path, "london",
             [("R1", "SW", "T_BOTH"), ("R1", "SW", "T_LON"), ("R1", "SX", "T_WEEKEND")],
             [("T_BOTH", "BUS1", "08:00:00"), ("T_LON", "BUS1", "05:30:00"),
              ("T_LON", "BUS1", "09:00:00"), ("T_WEEKEND", "BUS1", "10:00:00")])
    make_zip(tmp_path, "south_east",
             [("R1", "SW", "T_BOTH"), ("R2", "SW", "T_SE_LATE")],
             [("T_BOTH", "BUS1", "08:00:00"), ("T_SE_LATE", "BUS1", "21:00:00")])
    trips, cal, cdates, st, seen = br.load_regional_feed(
        tmp_path, ["london", "south_east"], CFG, DATE)
    assert sorted(trips["trip_id"].astype(str)) == ["T_BOTH", "T_LON", "T_SE_LATE", "T_WEEKEND"]
    assert sorted(cal["service_id"].astype(str)) == ["SW", "SX"]  # identical rows merged
    assert cdates is None  # no region has calendar_dates.txt
    got = sorted(zip(st["trip_id"], st["stop_id"], st["departure_time"]))
    # T_BOTH once; 05:30 dropped (outside 06-20); 21:00 dropped; weekend trip not running
    assert got == [("T_BOTH", "BUS1", "08:00:00"), ("T_LON", "BUS1", "09:00:00")]
    # seen: running trips with any stop_times row, even if all outside the hours
    assert {str(t) for t in seen} == {"T_BOTH", "T_LON", "T_SE_LATE"}


def test_load_regional_feed_seen_excludes_running_trips_missing_from_stop_times(br, tmp_path):
    make_zip(tmp_path, "wales", [("R1", "SW", "T_HAS"), ("R1", "SW", "T_NONE")],
             [("T_HAS", "BUS1", "08:00:00")])
    *_, st, seen = br.load_regional_feed(tmp_path, ["wales"], CFG, DATE)
    assert {str(t) for t in seen} == {"T_HAS"}


def test_load_regional_feed_merges_calendar_dates_across_regions(br, tmp_path):
    cd = "service_id,date,exception_type\nSX,20261216,1\n"
    make_zip(tmp_path, "london", [("R1", "SX", "T_ADD")], [("T_ADD", "BUS1", "10:00:00")],
             calendar_dates=cd)
    make_zip(tmp_path, "wales", [("R1", "SW", "T2")], [("T2", "BUS1", "11:00:00")],
             calendar_dates=cd)
    _, _, cdates, st, _ = br.load_regional_feed(tmp_path, ["london", "wales"], CFG, DATE)
    assert len(cdates) == 1
    assert sorted(st["trip_id"]) == ["T2", "T_ADD"]  # SX runs on the date via the exception


def test_load_regional_feed_deletes_extracted_stop_times(br, tmp_path, monkeypatch):
    zdir = tmp_path / "zips"
    make_zip(zdir, "wales", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")])
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(scratch))
    br.load_regional_feed(zdir, ["wales"], CFG, DATE)
    assert [p for p in scratch.rglob("*") if p.is_file()] == []


def test_load_regional_feed_missing_zip_raises_naming_region(br, tmp_path):
    make_zip(tmp_path, "london", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")])
    with pytest.raises(FileNotFoundError, match="scotland"):
        br.load_regional_feed(tmp_path, ["london", "scotland"], CFG, DATE)


def test_load_regional_feed_rejects_json_error_body_zip(br, tmp_path):
    (tmp_path / "wales.zip").write_bytes(b'{"errors":["Invalid region name"]}')
    with pytest.raises(ValueError, match="Invalid region"):
        br.load_regional_feed(tmp_path, ["wales"], CFG, DATE)


def test_load_regional_feed_conflicting_calendars_raise(br, tmp_path):
    bad = CAL_TXT.replace("SW,1,1,1,1,1,0,0", "SW,1,1,1,1,1,1,0")
    make_zip(tmp_path, "london", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")])
    make_zip(tmp_path, "wales", [("R1", "SW", "T2")], [("T2", "BUS1", "08:00:00")], calendar=bad)
    with pytest.raises(ValueError, match="SW"):
        br.load_regional_feed(tmp_path, ["london", "wales"], CFG, DATE)


def test_load_regional_feed_truncation_guard_runs_on_member_size(br, tmp_path, monkeypatch):
    make_zip(tmp_path, "yorkshire", [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")])
    monkeypatch.setattr(br, "TRUNCATION_BYTES", 10)  # the tiny member is now 'at the cap'
    # check_not_truncated binds cap at definition time, so the loader must pass the module value
    orig = br.check_not_truncated
    monkeypatch.setattr(br, "check_not_truncated",
                        lambda size, region, **k: orig(size, region, cap=10))
    with pytest.raises(ValueError, match="yorkshire"):
        br.load_regional_feed(tmp_path, ["yorkshire"], CFG, DATE)


# ---- download_regions -----------------------------------------------------------------------

DL_CFG = {"eng_bus_timetable_regions": ["london", "wales"],
          "eng_bus_timetable_region_url": "https://example.invalid/gtfs-file/{region}/"}


def _fake_grab(calls, body=None):
    def grab(file_nm, zip_link, zip_path):
        calls.append((file_nm, zip_link, str(zip_path)))
        if body is not None:
            with open(zip_path, "wb") as fh:
                fh.write(body)
        else:
            with zipfile.ZipFile(zip_path, "w") as z:
                z.writestr("trips.txt", "route_id,service_id,trip_id\n")
    return grab


def test_download_regions_downloads_missing_zips_with_region_url(br, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(di, "grab_zip", _fake_grab(calls))
    br.download_regions(DL_CFG, tmp_path)
    assert sorted(c[0] for c in calls) == ["london", "wales"]
    by = {c[0]: c for c in calls}
    assert by["wales"][1] == "https://example.invalid/gtfs-file/wales/"
    assert by["london"][2] == str(tmp_path / "london.zip")


def test_download_regions_skips_fresh_and_refreshes_stale_zips(br, tmp_path, monkeypatch):
    for r in ("london", "wales"):
        make_zip(tmp_path, r, [("R1", "SW", "T1")], [("T1", "BUS1", "08:00:00")])
    old = time.time() - 8 * 86400
    os.utime(tmp_path / "wales.zip", (old, old))
    calls = []
    monkeypatch.setattr(di, "grab_zip", _fake_grab(calls))
    br.download_regions(DL_CFG, tmp_path)
    assert [c[0] for c in calls] == ["wales"]


def test_download_regions_raises_on_invalid_region_body(br, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(di, "grab_zip", _fake_grab(calls, body=b'{"errors":["Invalid region name"]}'))
    with pytest.raises(ValueError, match="Invalid region"):
        br.download_regions(DL_CFG, tmp_path)


# ---- SDG_bus_timetable.main -----------------------------------------------------------------

def _config(**extra):
    with open("config.yaml", encoding="utf-8") as fh:
        config = yaml.safe_load(fh)
    config.update(early_timetable_hour=6, late_timetable_hour=20, timetable_day="wednesday",
                  timetable_date="2026-12-16", day_filter="general")
    # one-stop fixtures would fail the real join minimums; this is about the feed, not coverage
    config["join_coverage"] = {name: 0.0 for name in config["join_coverage"]}
    config.update(extra)
    return config


def _naptan():
    return pd.DataFrame({"ATCOCode": ["BUS1", "BUS2"], "NaptanCode": ["n1", "n2"],
                         "Easting": [1.0, 2.0], "Northing": [1.0, 2.0],
                         "StopType": ["BCT", "BCT"]})


def test_main_regional_stop_served_only_by_combining_two_regions(tmp_path, monkeypatch):
    from time_table import SDG_bus_timetable as bus
    zdir = tmp_path / "zips"
    # region A supplies hours 06-12, region B hours 13-19, for the same stop; BUS2 only 06-12
    make_zip(zdir, "london", [("R1", "SW", "TA")],
             [("TA", "BUS1", f"{h:02d}:10:00") for h in range(6, 13)]
             + [("TA", "BUS2", f"{h:02d}:10:00") for h in range(6, 13)])
    make_zip(zdir, "wales", [("R2", "SW", "TB")],
             [("TB", "BUS1", f"{h:02d}:20:00") for h in range(13, 20)])
    config = _config(bus_feed="regional", eng_bus_timetable_regions=["london", "wales"],
                     eng_bus_timetable_zip_dir=str(zdir),
                     bus_min_running_trips=0)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data" / "england_bus_timetable").mkdir(parents=True)
    monkeypatch.setattr(bus, "_load_config", lambda: config)
    downloads = []
    monkeypatch.setattr(bus.bods_regional, "download_regions",
                        lambda cfg, d: downloads.append(str(d)))

    def national_download_forbidden(*a, **k):
        raise AssertionError("national feed used in regional mode")
    monkeypatch.setattr(bus, "_download_if_needed", national_download_forbidden)
    monkeypatch.setattr(bus.di, "get_stops_file", lambda *a, **k: _naptan())

    bus.main()

    assert len(downloads) == 1
    out = pd.read_csv(tmp_path / "data" / "england_bus_timetable" / "bus_highly_serviced_stops.csv")
    assert list(out["NaptanCode"]) == ["n1"]  # BUS2 has no 13-19 departures


def test_main_defaults_to_regional_when_bus_feed_absent(tmp_path, monkeypatch):
    from time_table import SDG_bus_timetable as bus
    zdir = tmp_path / "zips"
    make_zip(zdir, "london", [("R1", "SW", "TA")],
             [("TA", "BUS1", f"{h:02d}:10:00") for h in range(6, 20)])
    config = _config(eng_bus_timetable_regions=["london"], eng_bus_timetable_zip_dir=str(zdir),
                     bus_min_running_trips=0)
    config.pop("bus_feed", None)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data" / "england_bus_timetable").mkdir(parents=True)
    monkeypatch.setattr(bus, "_load_config", lambda: config)
    monkeypatch.setattr(bus.bods_regional, "download_regions", lambda cfg, d: None)
    monkeypatch.setattr(bus, "_download_if_needed",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("national used")))
    monkeypatch.setattr(bus.di, "get_stops_file", lambda *a, **k: _naptan())
    bus.main()
    out = pd.read_csv(tmp_path / "data" / "england_bus_timetable" / "bus_highly_serviced_stops.csv")
    assert list(out["NaptanCode"]) == ["n1"]


def test_config_yaml_has_regional_defaults():
    with open("config.yaml", encoding="utf-8") as fh:
        config = yaml.safe_load(fh)
    assert config["bus_feed"] == "regional"
    assert sorted(config["eng_bus_timetable_regions"]) == sorted(
        ["east_anglia", "east_midlands", "london", "north_east", "north_west", "south_east",
         "south_west", "west_midlands", "yorkshire", "wales", "scotland"])
    assert "{region}" in config["eng_bus_timetable_region_url"]
    assert config["eng_bus_timetable_region_url"].startswith(
        "https://data.bus-data.dft.gov.uk/timetable/download/gtfs-file/")


def test_main_national_mode_still_uses_the_single_file(tmp_path, monkeypatch):
    from time_table import SDG_bus_timetable as bus
    d = tmp_path / "data" / "england_bus_timetable"
    d.mkdir(parents=True)
    (d / "stop_times.txt").write_text(_st([("TN", "BUS1", f"{h:02d}:05:00") for h in range(6, 20)]))
    (d / "trips.txt").write_text("route_id,service_id,trip_id\nR1,SW,TN\n")
    (d / "calendar.txt").write_text(CAL_TXT)
    (d / "calendar_dates.txt").write_text("service_id,date,exception_type\n")
    config = _config(bus_feed="national")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bus, "_load_config", lambda: config)
    monkeypatch.setattr(bus, "_download_if_needed", lambda *a, **k: None)
    monkeypatch.setattr(bus.di, "get_stops_file", lambda *a, **k: _naptan())

    def regional_forbidden(*a, **k):
        raise AssertionError("regional feed used in national mode")
    monkeypatch.setattr(bus.bods_regional, "download_regions", regional_forbidden)
    monkeypatch.setattr(bus.bods_regional, "load_regional_feed", regional_forbidden)

    bus.main()
    out = pd.read_csv(d / "bus_highly_serviced_stops.csv")
    assert list(out["NaptanCode"]) == ["n1"]
