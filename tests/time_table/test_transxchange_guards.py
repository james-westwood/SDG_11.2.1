"""FIX-11: guard rails for the NI TransXChange stop pipeline (TDD red step).

API these tests assume (src/time_table/transxchange.py, config.yaml):

    config key 'max_unlocated' (top level of the config dict, a FRACTION, default 0.005 = 0.5 %
        when the key is absent): ni_highly_serviced_stops raises ValueError when the share of
        highly serviced refs with no location (TXC StopPoint or CSV) is strictly greater than it.
    ni_highly_serviced_stops raises ValueError when any input file has 0 running journeys on the
        date (the message contains 'journey'), even if another file has journeys.
    build_ni_outputs raises ValueError when the rail frame is empty, and with reports given
        appends a second join report 'ni_rail_stop_locations' (n_left = distinct rail refs, i.e.
        starting '9000', with departures on the rail date; n_matched = those with a location;
        examples = the unlocated ones), via join_coverage.record_join. config.yaml
        join_coverage gets a numeric 'ni_rail_stop_locations' minimum in (0, 1].
    Skipped VehicleJourneys are logged at WARNING or above, one message per cause, containing
        the cause keyword and the count: 'ServiceRef' (unknown ServiceRef), 'JourneyPatternRef'
        (unknown JourneyPatternRef), 'JourneyPatternSectionRef' (pattern whose section is missing,
        message names the missing id).
    _offsets: a dwell given as To/WaitTime of link i AND From/WaitTime of link i+1 is counted once
        (the larger).
    _find_xml(ni_dir): each zip is extracted to ni_dir/xml/<zip stem>/, overwriting existing files.
    main: bus_stops_ni.csv read with dtype={'PTI_REF_GIS': str}.
    After the EPSG:27700 transform every Easting is in [20000, 200000] and Northing in
        [380000, 620000]; otherwise ValueError (NaN/inf also fail).
"""
from __future__ import annotations

import logging
import zipfile
from pathlib import Path

import pandas as pd
import pytest
import yaml

from tests.time_table.test_transxchange import (CONFIG, WED, SAT, call, profile, service, stop_point,
                                                vj, write_txc)
from tests.time_table.test_transxchange import txc  # noqa: F401  (fixture)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BELFAST = (-5.93012, 54.597285)
HOURS = range(6, 20)
EMPTY_CSV = pd.DataFrame({"PTI_REF_GIS": ["x"], "Longitude": [None], "Latitude": [None]})


def _refs(n, prefix="70000000"):
    return [f"{prefix}{i:04d}" for i in range(n)]


def _file(path, refs, located=None, hours=HOURS, days="<MondayToSunday />", extra_journeys=(),
          extra_services=(), extra_sections=None, lonlat=BELFAST, link="PT1M"):
    """One service, every ref a pickUp call, a journey each hour. located=None locates all."""
    located = refs if located is None else located
    sections = {"JPS_1": ([call(r, "pickUp") for r in refs], [link] * (len(refs) - 1))}
    sections.update(extra_sections or {})
    svcs = [service("S1", prof=profile(days))] + list(extra_services)
    js = [vj(f"J{h}", f"{h:02d}:10:00") for h in hours] + list(extra_journeys)
    return write_txc(path, sections, svcs, js,
                     stop_points=[stop_point(r, *lonlat) for r in located])


# ---- (1) zero journeys, empty rail, unlocated limit ------------------------------------------
def test_file_with_zero_running_journeys_raises(txc, tmp_path):
    p = _file(tmp_path / "a.xml", _refs(3), days="<MondayToFriday />")
    with pytest.raises(ValueError, match="journey"):
        txc.ni_highly_serviced_stops([p], SAT, EMPTY_CSV, CONFIG)


def test_one_zero_journey_file_among_good_ones_raises(txc, tmp_path):
    good = _file(tmp_path / "good.xml", _refs(3))
    bad = _file(tmp_path / "bad.xml", _refs(3, "70000001"), days="<MondayToFriday />")
    with pytest.raises(ValueError, match="journey"):
        txc.ni_highly_serviced_stops([good, bad], SAT, EMPTY_CSV, CONFIG)


def test_file_with_running_journeys_does_not_raise(txc, tmp_path):
    p = _file(tmp_path / "a.xml", _refs(3))
    assert len(txc.ni_highly_serviced_stops([p], WED, EMPTY_CSV, CONFIG)) == 3


def test_empty_rail_frame_raises(txc, tmp_path):
    bus = _file(tmp_path / "bus.xml", _refs(2))
    rail = _file(tmp_path / "rail.xml", ["9000AA1", "9000AA2"], hours=[10])  # not hourly
    cfg = dict(CONFIG, timetable_date="2026-12-09", ni_rail_timetable_date="2026-12-09")
    with pytest.raises(ValueError, match="(?i)rail"):
        txc.build_ni_outputs(cfg, [bus], [rail], EMPTY_CSV)


def test_unlocated_share_over_max_unlocated_raises(txc, tmp_path):
    refs = _refs(10)
    p = _file(tmp_path / "a.xml", refs, located=refs[:9])      # 10 % unlocated
    with pytest.raises(ValueError, match="(?i)unlocated|no location"):
        txc.ni_highly_serviced_stops([p], WED, EMPTY_CSV, dict(CONFIG, max_unlocated=0.05))


def test_unlocated_share_under_max_unlocated_passes(txc, tmp_path):
    refs = _refs(10)
    p = _file(tmp_path / "a.xml", refs, located=refs[:9])
    res = txc.ni_highly_serviced_stops([p], WED, EMPTY_CSV, dict(CONFIG, max_unlocated=0.2))
    assert sorted(res["ATCOCode"]) == sorted(refs[:9])


def test_default_max_unlocated_is_half_a_percent(txc, tmp_path):
    refs = _refs(10)       # 10 % unlocated is over the 0.5 % default
    p = _file(tmp_path / "a.xml", refs, located=refs[:9])
    with pytest.raises(ValueError):
        txc.ni_highly_serviced_stops([p], WED, EMPTY_CSV, CONFIG)
    refs = _refs(250)      # 1 of 250 = 0.4 % is under it
    p = _file(tmp_path / "b.xml", refs, located=refs[:249], link="PT0S")
    assert len(txc.ni_highly_serviced_stops([p], WED, EMPTY_CSV, CONFIG)) == 249


def test_rail_join_coverage_row_recorded(txc, tmp_path):
    bus = _file(tmp_path / "bus.xml", _refs(2))
    rail_refs = ["9000AA1", "9000AA2"]
    rail = _file(tmp_path / "rail.xml", rail_refs, located=rail_refs[:1])
    cfg = dict(CONFIG, timetable_date="2026-12-09", ni_rail_timetable_date="2026-12-09",
               max_unlocated=0.6)
    reports = []
    txc.build_ni_outputs(cfg, [bus], [rail], EMPTY_CSV, reports=reports)
    assert sorted(r.name for r in reports) == ["ni_bus_stop_locations", "ni_rail_stop_locations"]
    r = [r for r in reports if r.name == "ni_rail_stop_locations"][0]
    assert (r.n_left, r.n_matched, r.n_dropped) == (2, 1, 1)
    assert list(r.examples) == ["9000AA2"]


def test_config_has_ni_rail_stop_locations_minimum():
    cfg = yaml.safe_load((REPO_ROOT / "config.yaml").read_text())
    minimum = cfg["join_coverage"]["ni_rail_stop_locations"]
    assert isinstance(minimum, (int, float)) and 0 < minimum <= 1


def test_skipped_vehicle_journeys_are_counted_and_logged(txc, tmp_path, caplog):
    refs = _refs(2)
    bad_svc = [vj(f"X{i}", "08:00:00", svc="NOSUCH") for i in range(3)]
    bad_pat = [vj(f"Y{i}", "09:00:00").replace("JP_S1", "JP_NOSUCH") for i in range(2)]
    missing_sec = service("S2", prof=profile("<MondayToSunday />"), sections=("JPS_GONE",))
    p = _file(tmp_path / "a.xml", refs, extra_journeys=bad_svc + bad_pat + [vj("Z0", "10:00:00", "S2")],
              extra_services=[missing_sec])
    with caplog.at_level(logging.INFO):
        txc.ni_highly_serviced_stops([p], WED, EMPTY_CSV, CONFIG)
    warn = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]

    def msg(key):
        hits = [m for m in warn if key in m]
        assert hits, (key, warn)
        return hits[0]
    import re
    assert re.search(r"\b3\b", msg("ServiceRef"))
    assert re.search(r"\b2\b", msg("JourneyPatternRef").replace("JourneyPatternSectionRef", ""))
    assert "JPS_GONE" in msg("JourneyPatternSectionRef")


# ---- (2) doubled dwell ------------------------------------------------------------------------
def _link(f_ref, f_wait, run, t_ref, t_wait):
    # (from_ref, from_counts, from_wait, run, to_ref, to_counts, to_wait)
    return (f_ref, True, f_wait, run, t_ref, True, t_wait)


def test_dwell_given_as_to_and_from_wait_is_counted_once_the_larger(txc):
    links = [_link("A", 0, 60, "B", 300), _link("B", 180, 60, "C", 0)]
    assert txc._offsets(links) == [("A", 0), ("B", 360), ("C", 420)]


def test_doubled_dwell_takes_from_wait_when_it_is_larger(txc):
    links = [_link("A", 0, 60, "B", 120), _link("B", 300, 60, "C", 0)]
    assert txc._offsets(links) == [("A", 0), ("B", 360), ("C", 420)]


def test_single_sided_dwell_is_unchanged(txc):
    to_only = [_link("A", 0, 60, "B", 300), _link("B", 0, 60, "C", 0)]
    from_only = [_link("A", 0, 60, "B", 0), _link("B", 300, 60, "C", 0)]
    assert txc._offsets(to_only) == [("A", 0), ("B", 360), ("C", 420)]
    assert txc._offsets(from_only) == [("A", 0), ("B", 360), ("C", 420)]


def test_doubled_dwell_from_xml_counts_once(txc, tmp_path):
    A, B, C = "700000000001", "700000000002", "700000000003"
    link = lambda i, fr, fw, to, tw: (  # noqa: E731
        f'<JourneyPatternTimingLink id="L{i}"><From SequenceNumber="{i}">{fw}'
        f"<Activity>pickUpAndSetDown</Activity><StopPointRef>{fr}</StopPointRef></From>"
        f'<To SequenceNumber="{i + 1}">{tw}<Activity>pickUpAndSetDown</Activity>'
        f"<StopPointRef>{to}</StopPointRef></To><RunTime>PT1M</RunTime>"
        f"</JourneyPatternTimingLink>")
    sec = (link(1, A, "", B, "<WaitTime>PT5M</WaitTime>")
           + link(2, B, "<WaitTime>PT3M</WaitTime>", C, ""))
    xml = (f'<TransXChange xmlns="http://www.transxchange.org.uk/"><StopPoints/>'
           f'<JourneyPatternSections><JourneyPatternSection id="JPS_1">{sec}'
           f"</JourneyPatternSection></JourneyPatternSections><Services>"
           f"{service(prof=profile('<MondayToSunday />'))}</Services><VehicleJourneys>"
           f"{vj('J1', '07:00:00')}</VehicleJourneys></TransXChange>")
    p = tmp_path / "d.xml"
    p.write_text(xml)
    assert list(txc.iter_departures(p, WED)) == [(A, "07:00:00"), (B, "07:06:00"), (C, "07:07:00")]


# ---- (3) zips with the same member name -------------------------------------------------------
def _zip(path, member, content):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(member, content)


def test_same_member_name_in_two_zips_goes_to_separate_folders(txc, tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    _zip(raw / "metro.zip", "timetable.xml", "<a>metro</a>")
    _zip(raw / "ulsterbus.zip", "timetable.xml", "<a>ulsterbus</a>")
    _zip(raw / "nir-rail.zip", "timetable.xml", "<a>rail</a>")
    bus, rail = txc._find_xml(str(tmp_path))
    assert len(bus) == 2 and len(rail) == 1
    by_stem = {Path(p).parent.name: Path(p) for p in bus + rail}
    assert set(by_stem) == {"metro", "ulsterbus", "nir-rail"}
    assert by_stem["metro"].parent.parent == tmp_path / "xml"
    assert by_stem["metro"].read_text() == "<a>metro</a>"
    assert by_stem["ulsterbus"].read_text() == "<a>ulsterbus</a>"
    assert Path(rail[0]).parent.name == "nir-rail"


def test_stale_extracted_file_is_overwritten(txc, tmp_path):
    raw, old = tmp_path / "raw", tmp_path / "xml" / "metro"
    raw.mkdir()
    old.mkdir(parents=True)
    (old / "timetable.xml").write_text("<a>STALE</a>")
    _zip(raw / "metro.zip", "timetable.xml", "<a>fresh</a>")
    bus, _ = txc._find_xml(str(tmp_path))
    assert [Path(p) for p in bus] == [old / "timetable.xml"]
    assert (old / "timetable.xml").read_text() == "<a>fresh</a>"


# ---- (4) PTI_REF_GIS as str -------------------------------------------------------------------
def test_main_reads_pti_ref_gis_as_text_keeping_leading_zeros(txc, tmp_path):
    ref = "00123456"
    (tmp_path / "raw").mkdir()
    bus_xml = _file(tmp_path / "bus.xml", [ref, "00123457"], located=[])
    rail_xml = _file(tmp_path / "rail.xml", ["9000AA1", "9000AA2"])
    for stem, p in (("metro", bus_xml), ("nir-rail", rail_xml)):
        _zip(tmp_path / "raw" / f"{stem}.zip", "t.xml", Path(p).read_text(encoding="cp1252"))
    csv = tmp_path / "bus_stops_ni.csv"
    csv.write_bytes(f"PTI_REF_GIS,Latitude,Longitude\n{ref},{BELFAST[1]},{BELFAST[0]}\n00123457,{BELFAST[1]},{BELFAST[0]}\n".encode("cp1252"))
    out = tmp_path / "out"
    out.mkdir()
    cfg = tmp_path / "config.yaml"
    cfg.write_text(yaml.safe_dump({
        "early_timetable_hour": 6, "late_timetable_hour": 20, "timetable_date": "2026-12-09",
        "ni_rail_timetable_date": "2026-12-09", "data_output": str(out), "max_unlocated": 0.0}))
    rc = txc.main(["--config", str(cfg), "--ni-dir", str(tmp_path), "--bus-stops", str(csv)])
    assert rc == 0
    bus = pd.read_feather(tmp_path / "ni_bus_highly_serviced_stops.feather")
    assert sorted(bus["ATCOCode"]) == [ref, "00123457"]


# ---- (5) coordinate bounds --------------------------------------------------------------------
def test_stop_outside_ni_bounds_raises(txc, tmp_path):
    p = _file(tmp_path / "a.xml", _refs(2), lonlat=(-0.1276, 51.5072))   # London, E ~530k
    with pytest.raises(ValueError, match="(?i)bounds|outside|range"):
        txc.ni_highly_serviced_stops([p], WED, EMPTY_CSV, CONFIG)


def test_swapped_lat_lon_raises(txc, tmp_path):
    p = _file(tmp_path / "a.xml", _refs(2), lonlat=(BELFAST[1], BELFAST[0]))
    with pytest.raises(ValueError):
        txc.ni_highly_serviced_stops([p], WED, EMPTY_CSV, CONFIG)


def test_csv_location_outside_ni_bounds_raises(txc, tmp_path):
    refs = _refs(2)
    p = _file(tmp_path / "a.xml", refs, located=[])
    csv = pd.DataFrame({"PTI_REF_GIS": refs, "Longitude": [-0.1276] * 2, "Latitude": [51.5072] * 2})
    with pytest.raises(ValueError):
        txc.ni_highly_serviced_stops([p], WED, csv, CONFIG)


def test_derry_in_the_far_west_is_inside_the_bounds(txc, tmp_path):
    p = _file(tmp_path / "a.xml", _refs(2), lonlat=(-7.3086, 54.9966))   # Derry, E ~ 60,600 by pyproj
    res = txc.ni_highly_serviced_stops([p], WED, EMPTY_CSV, CONFIG)
    assert len(res) == 2 and (res["Easting"] > 20_000).all() and (res["Easting"] < 100_000).all()
