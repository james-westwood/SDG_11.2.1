"""TASK-29: highly serviced stops from CIF journeys, synthetic data only."""
import datetime as dt
import zipfile

import pandas as pd
import pytest

from nptdr.atco_cif import iter_journeys
from nptdr.highly_serviced_2011 import (
    build_bus_highly_serviced,
    build_rail_highly_serviced,
    highly_serviced_locations,
)

from .cif_builders import hourly, qb, qe, qi, qo, qs, qt, simple_journey

WED = dt.date(2011, 10, 5)
STOP = "0100BRP90001"


def hs(lines, early=6, late=20, boarding_activities="BP"):
    journeys = iter_journeys(lines, boarding_activities=boarding_activities)
    return highly_serviced_locations(journeys, WED, early, late, boarding_activities=boarding_activities)


# highly_serviced_locations ---------------------------------------------

def test_every_hour_06_to_19_passes():
    assert hs(hourly(STOP, range(6, 20))) == {STOP}


def test_missing_hour_19_fails():
    assert hs(hourly(STOP, range(6, 19))) == set()


def test_missing_hour_06_fails():
    assert hs(hourly(STOP, range(7, 20))) == set()


def test_missing_middle_hour_fails():
    assert hs(hourly(STOP, [h for h in range(6, 20) if h != 12])) == set()


def test_hours_outside_window_do_not_help_or_hurt():
    assert hs(hourly(STOP, list(range(5, 21)))) == {STOP}
    assert hs(hourly(STOP, [5, 20, 21, 22])) == set()


def test_hour_20_00_is_outside_window():
    # departure 20:00 does not count as hour 19
    lines = hourly(STOP, range(6, 19)) + simple_journey(STOP, "2000", journey="LATE01")
    assert hs(lines) == set()


def test_hour_boundaries_0600_and_1959():
    lines = (simple_journey(STOP, "0600", journey="A00001") + simple_journey(STOP, "1959", journey="A00002")
             + hourly(STOP, range(7, 19)))
    assert hs(lines) == {STOP}


def test_hours_above_23_do_not_count_as_early_hours():
    # 2630 would be 02:30 next day: it must not be folded into the window by modulo
    lines = hourly(STOP, range(6, 19)) + simple_journey(STOP, "2610", journey="X00001")
    assert hs(lines) == set()
    lines = hourly(STOP, range(7, 20)) + simple_journey(STOP, "3010", journey="X00002")
    assert hs(lines) == set()


def test_custom_window():
    assert hs(hourly(STOP, [8, 9]), early=8, late=10) == {STOP}
    assert hs(hourly(STOP, [8]), early=8, late=10) == set()


def test_journeys_not_running_on_date_are_ignored():
    not_running = (hourly(STOP, range(6, 19))
                   + simple_journey(STOP, "1910", journey="OFF001", days="1101111"))
    assert hs(not_running) == set()
    removed = hourly(STOP, range(6, 19)) + [qs(journey="OFF002"), qe("20111005", "20111005", "0"),
                                            qo(STOP, "1910"), qt("ZZ", "2000")]
    assert hs(removed) == set()
    added = hourly(STOP, range(6, 19)) + [qs(journey="ON0001", days="0000000"),
                                          qe("20111005", "20111005", "1"), qo(STOP, "1910"), qt("ZZ", "2000")]
    assert hs(added) == {STOP}


def test_holiday_only_journey_does_not_count():
    lines = hourly(STOP, range(6, 19)) + [qs(journey="HOL001", term="H"), qo(STOP, "1910"), qt("ZZZZ00000099", "2359")]
    assert hs(lines) == set()


def test_term_only_journey_counts():
    lines = hourly(STOP, range(6, 19)) + [qs(journey="TRM001", term="T"), qo(STOP, "1910"), qt("ZZZZ00000099", "2359")]
    assert hs(lines) == {STOP}


def test_terminus_arrival_does_not_count_as_departure():
    lines = hourly(STOP, range(6, 19)) + [qs(journey="END001"), qo("ZZ", "1800"), qt(STOP, "1910")]
    assert hs(lines) == set()


def _mid(act, hour=19):
    return [qs(journey=f"M{act}{hour}"), qo("ZZ", "0500"), qi(STOP, f"{hour}05", f"{hour}10", act), qt("YY", "2300")]


@pytest.mark.parametrize("act,ok", [("B", True), ("P", True), ("S", False), ("N", False)])
def test_intermediate_activity_boarding(act, ok):
    lines = hourly(STOP, range(6, 19)) + _mid(act)
    assert (hs(lines) == {STOP}) is ok


def test_qi_set_down_only_on_every_hour_never_serviced():
    lines = []
    for h in range(6, 20):
        lines += _mid("S", h)
    assert hs(lines) == set()


def test_rail_activity_t_counts_only_with_boarding_activities():
    lines = hourly(STOP, range(6, 19)) + _mid("T")
    assert hs(lines) == set()
    assert hs(lines, boarding_activities="BPT") == {STOP}


def test_departure_time_used_not_arrival():
    # arrival 18:55, departure 19:05 -> counts for hour 19, not 18
    lines = hourly(STOP, [h for h in range(6, 20) if h != 19]) + [
        qs(journey="DEP001"), qo("ZZ", "0500"), qi(STOP, "1855", "1905", "B"), qt("YY", "2300")]
    assert hs(lines) == {STOP}
    lines = hourly(STOP, [h for h in range(6, 20) if h != 18]) + [
        qs(journey="DEP002"), qo("ZZ", "0500"), qi(STOP, "1855", "1905", "B"), qt("YY", "2300")]
    assert hs(lines) == set()


def test_identical_duplicate_journeys_count_once_and_do_not_hide_missing_hour():
    dup = simple_journey(STOP, "1210", journey="DUP001")
    lines = hourly(STOP, [h for h in range(6, 20) if h != 12 and h != 15]) + dup + dup
    assert hs(lines) == set()  # hours 12 present once, 15 missing
    full = hourly(STOP, [h for h in range(6, 20) if h != 12]) + dup + dup
    assert hs(full) == {STOP}


def test_dedup_key_includes_call_list_and_operator():
    # same operator + journey id but different call lists are not duplicates: both kept
    a = [qs(journey="SAME01"), qo(STOP, "0600"), qt("Z1", "0700")]
    b = [qs(journey="SAME01"), qo(STOP, "0700"), qt("Z1", "0800")]
    c = [qs(journey="SAME01", operator="OP02"), qo(STOP, "0800"), qt("Z1", "0900")]
    lines = a + b + c + hourly(STOP, range(9, 20))
    assert hs(lines) == {STOP}


def test_multiple_locations_independent():
    other = "0100BRP90002"
    lines = hourly(STOP, range(6, 20)) + hourly(other, range(6, 19))
    assert hs(lines) == {STOP}


def test_empty_journeys_gives_empty_set_or_guard():
    try:
        assert highly_serviced_locations(iter([]), WED, 6, 20) == set()
    except ValueError:
        pass


# zip builders ----------------------------------------------------------

def write_zip(path, lines, member="data.cif"):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(member, "\r\n".join(lines) + "\r\n")
    return path


def stops_df(rows):
    return pd.DataFrame(rows, columns=["ATCOCode", "NaptanCode", "CommonName", "Easting", "Northing",
                                       "StopType", "Status"])


def bus_lines(*stops):
    lines = []
    for s in stops:
        lines += hourly(s, range(6, 20))
    return lines


def test_bus_build_joins_coordinates_and_schema(tmp_path):
    z = write_zip(tmp_path / "bus.zip", bus_lines("0100BRP90001", "0100BRP90002"))
    stops = stops_df([("0100BRP90001", "bstpgwd", "A", 358000, 172000, "BCT", "active"),
                      ("0100BRP90002", "bstpgwe", "B", 359000, 173000, "BCS", "active")])
    frame, report = build_bus_highly_serviced(z, stops, WED)
    assert list(frame.columns) == ["ATCOCode", "NaptanCode", "Easting", "Northing"]
    assert str(frame["Easting"].dtype) == "int32" and str(frame["Northing"].dtype) == "int32"
    f = frame.sort_values("ATCOCode").reset_index(drop=True)
    assert f["ATCOCode"].tolist() == ["0100BRP90001", "0100BRP90002"]
    assert f["NaptanCode"].tolist() == ["bstpgwd", "bstpgwe"]
    assert f["Easting"].tolist() == [358000, 359000]
    assert f["Northing"].tolist() == [172000, 173000]
    assert isinstance(report, dict)
    assert len(report) >= 5


def test_bus_build_excludes_non_bus_types_and_inactive_and_counts_missing(tmp_path):
    codes = ["0100BRP90001", "0100COACH001", "0100TRAM0001", "0100GONE0001", "0100NOTFOUND", "0100BST00001"]
    z = write_zip(tmp_path / "bus.zip", bus_lines(*codes))
    stops = stops_df([("0100BRP90001", "a", "A", 1000, 2000, "BCT", "active"),
                      ("0100COACH001", "b", "B", 1000, 2000, "BCQ", "active"),  # BCQ is a bus type
                      ("0100TRAM0001", "c", "C", 1000, 2000, "PLT", "active"),
                      ("0100GONE0001", "d", "D", 1000, 2000, "BCT", "inactive"),
                      ("0100BST00001", "e", "E", 1000, 2000, "BST", "active"),
                      ("0100COACH002", "f", "F", 1000, 2000, "BCE", "active")])
    frame, report = build_bus_highly_serviced(z, stops, WED)
    assert sorted(frame["ATCOCode"]) == ["0100BRP90001", "0100BST00001", "0100COACH001"]
    assert "0100TRAM0001" not in set(frame["ATCOCode"])
    assert "0100GONE0001" not in set(frame["ATCOCode"])
    assert "0100NOTFOUND" not in set(frame["ATCOCode"])
    # the one location absent from stops_df is reported
    assert 1 in report.values()


def test_bus_build_coach_station_types_excluded(tmp_path):
    z = write_zip(tmp_path / "bus.zip", bus_lines("0100COACHST1", "0100AIR00001", "0100FER00001"))
    stops = stops_df([("0100COACHST1", "a", "A", 1, 2, "GCLS", "active"),
                      ("0100AIR00001", "b", "B", 1, 2, "AIR", "active"),
                      ("0100FER00001", "c", "C", 1, 2, "FER", "active")])
    frame, _ = build_bus_highly_serviced(z, stops, WED)
    assert len(frame) == 0
    assert list(frame.columns) == ["ATCOCode", "NaptanCode", "Easting", "Northing"]


def test_bus_report_counts(tmp_path):
    lines = (bus_lines("0100BRP90001")
             + hourly("0100BRP90002", range(6, 19))              # departures, not highly serviced
             + simple_journey("0100BRP90003", "0900", journey="OFF001", days="0000000"))  # not running
    z = write_zip(tmp_path / "bus.zip", lines)
    stops = stops_df([("0100BRP90001", "a", "A", 1, 2, "BCT", "active")])
    _, report = build_bus_highly_serviced(z, stops, WED)
    vals = list(report.values())
    n_journeys = 14 + 13 + 1
    n_running = 14 + 13
    assert n_journeys in vals and n_running in vals
    assert vals.count(1) >= 1  # highly serviced locations == 1


def test_bus_build_duplicate_journeys_across_regions(tmp_path):
    dup = simple_journey("0100BRP90001", "1210", journey="DUP001")
    lines = hourly("0100BRP90001", [h for h in range(6, 20) if h != 12]) + dup + dup
    z = write_zip(tmp_path / "bus.zip", lines)
    stops = stops_df([("0100BRP90001", "a", "A", 1, 2, "BCT", "active")])
    frame, _ = build_bus_highly_serviced(z, stops, WED)
    assert len(frame) == 1


def test_bus_build_guards(tmp_path):
    stops = stops_df([("0100BRP90001", "a", "A", 1, 2, "BCT", "active")])
    empty = tmp_path / "empty.zip"
    write_zip(empty, [])
    with pytest.raises(ValueError):
        build_bus_highly_serviced(empty, stops, WED)
    zero = write_zip(tmp_path / "zero.zip", ["QLN" + "A".ljust(12) + "name", "QZ junk"])
    with pytest.raises(ValueError):
        build_bus_highly_serviced(zero, stops, WED)
    two = tmp_path / "two.zip"
    with zipfile.ZipFile(two, "w") as z:
        z.writestr("a.cif", "\r\n".join(bus_lines("0100BRP90001")))
        z.writestr("b.cif", "\r\n".join(bus_lines("0100BRP90001")))
    with pytest.raises(ValueError):
        build_bus_highly_serviced(two, stops, WED)


def rail_lines(code, hours=range(6, 20), act="T", ):
    lines = []
    for h in hours:
        lines += [qs(journey=f"R{h:05d}"), qo("9100ZZZZ", "0500"), qi(code, f"{h}00".zfill(4), f"{h}05".zfill(4), act),
                  qt("9100YYYY", "2300")]
    return lines


def test_rail_build_strips_9100_and_takes_qb_coordinates(tmp_path):
    lines = rail_lines("9100ABDARE") + [qb("9100ABDARE", "300400", "202800"), qb("9100OTHER", "1", "2")]
    z = write_zip(tmp_path / "rail.zip", lines)
    frame, report = build_rail_highly_serviced(z, WED)
    assert list(frame.columns) == ["tiploc_code", "crs_code", "Easting", "Northing"]
    assert frame["tiploc_code"].tolist() == ["ABDARE"]
    assert frame["crs_code"].tolist() == ["ABDARE"]
    assert frame["Easting"].tolist() == [300400] and frame["Northing"].tolist() == [202800]
    assert isinstance(report, dict)


def test_rail_activity_t_counts_and_s_does_not(tmp_path):
    z = write_zip(tmp_path / "t.zip", rail_lines("9100ABDARE", act="T") + [qb("9100ABDARE", "1", "2")])
    assert len(build_rail_highly_serviced(z, WED)[0]) == 1
    z = write_zip(tmp_path / "s.zip", rail_lines("9100ABDARE", act="S") + [qb("9100ABDARE", "1", "2")])
    assert len(build_rail_highly_serviced(z, WED)[0]) == 0


def test_rail_location_without_qb_dropped_and_counted(tmp_path):
    lines = rail_lines("9100ABDARE") + rail_lines("9100NOQB") + [qb("9100ABDARE", "300400", "202800")]
    z = write_zip(tmp_path / "rail.zip", lines)
    frame, report = build_rail_highly_serviced(z, WED)
    assert frame["tiploc_code"].tolist() == ["ABDARE"]
    assert 1 in report.values()


def test_rail_qb_after_journeys_and_before_both_work(tmp_path):
    lines = [qb("9100ABDARE", "300400", "202800")] + rail_lines("9100ABDARE")
    z = write_zip(tmp_path / "rail.zip", lines)
    assert len(build_rail_highly_serviced(z, WED)[0]) == 1


def test_rail_guards(tmp_path):
    empty = tmp_path / "empty.zip"
    write_zip(empty, [])
    with pytest.raises(ValueError):
        build_rail_highly_serviced(empty, WED)
    zero = write_zip(tmp_path / "zero.zip", [qb("9100ABDARE", "1", "2")])
    with pytest.raises(ValueError):
        build_rail_highly_serviced(zero, WED)
    two = tmp_path / "two.zip"
    with zipfile.ZipFile(two, "w") as z:
        z.writestr("a.cif", "\r\n".join(rail_lines("9100ABDARE")))
        z.writestr("b.cif", "\r\n".join(rail_lines("9100ABDARE")))
    with pytest.raises(ValueError):
        build_rail_highly_serviced(two, WED)


@pytest.mark.parametrize("act,expected", [("U", 1), ("R", 0), ("D", 0)])
def test_rail_pick_up_only_counts_request_stop_and_set_down_do_not(tmp_path, act, expected):
    z = write_zip(tmp_path / f"{act}.zip", rail_lines("9100ABDARE", act=act) + [qb("9100ABDARE", "1", "2")])
    assert len(build_rail_highly_serviced(z, WED)[0]) == expected
