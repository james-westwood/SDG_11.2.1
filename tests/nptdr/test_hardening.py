"""TASK-32 (red step): hardening of the ATCO-CIF reader, the rail builder and the 2011 stops builder.

Interface under test:
  atco_cif._date(text)       ValueError unless 8 digits and year in 1990..2100; '99999999' -> date.max.
  atco_cif.iter_journeys     ValueError containing the offending QE line text when its date is malformed.
  build_rail_highly_serviced report gains qb_parse_failures and qb_out_of_bounds (Easting outside
                             0..700000, Northing outside 0..1300000, or 0,0); such locations are
                             dropped; ValueError when either count is above 0.5 % of the QB records.
  stops_2011.build_stops_2011 drops rows with Easting or Northing 0 or outside the GB bounds, counts
                             them in last_report['dropped_out_of_bounds'] and warns (no raise).
"""
import datetime as dt
import logging

import pytest

from nptdr import atco_cif, stops_2011
from nptdr.atco_cif import iter_journeys
from nptdr.highly_serviced_2011 import build_rail_highly_serviced

from .cif_builders import qb, qe, qi, qo, qs, qt, simple_journey
from .test_highly_serviced_2011 import WED, rail_lines, write_zip
from .test_stops_2011 import _row, _zip


# ---- (5) _date --------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["2011100", "201110050", "", "abcdefgh", "2011-1-5", "2011100X",
                                  "19691231", "00000000", "        "])
def test_date_rejects_malformed_or_implausible(text):
    with pytest.raises(ValueError):
        atco_cif._date(text)


def test_date_open_ended_sentinel_still_date_max():
    assert atco_cif._date("99999999") == dt.date.max


@pytest.mark.parametrize("text,expected", [("20111005", dt.date(2011, 10, 5)),
                                           ("19861026", dt.date(1986, 10, 26)),  # real 2011 file: journeys that started in 1986
                                           ("19700101", dt.date(1970, 1, 1)),
                                           ("20991231", dt.date(2099, 12, 31))])
def test_date_valid_unchanged(text, expected):
    assert atco_cif._date(text) == expected


def test_malformed_qe_date_raises_naming_the_line():
    lines = [qs(), qo("STOP00000001", "0800"), qe("2011XX05", "20111231", "0"),
             qt("ZZZZ00000099", "2359")]
    with pytest.raises(ValueError) as exc:
        list(iter_journeys(lines))
    msg = str(exc.value)
    assert "2011XX05" in msg or "line 3" in msg.lower()


def test_valid_qe_dates_still_parse():
    lines = [qs(), qe("20111005", "99999999", "0"), qo("STOP00000001", "0800"),
             qt("ZZZZ00000099", "2359")]
    (j,) = list(iter_journeys(lines))
    assert j.exceptions == [(dt.date(2011, 10, 5), dt.date.max, False)]


# ---- (6) rail QB bounds and parse failures ----------------------------------------------

def _filler_qbs(n, start=0):
    return [qb(f"9100F{i:06d}", "300400", "202800") for i in range(start, start + n)]


def _rail(tmp_path, extra_qbs, good=True):
    lines = rail_lines("9100ABDARE") + ([qb("9100ABDARE", "300400", "202800")] if good else [])
    return write_zip(tmp_path / "rail.zip", lines + extra_qbs)


def test_clean_rail_report_has_zero_qb_counts(tmp_path):
    frame, report = build_rail_highly_serviced(_rail(tmp_path, _filler_qbs(50)), WED)
    assert report["qb_parse_failures"] == 0 and report["qb_out_of_bounds"] == 0
    assert frame["tiploc_code"].tolist() == ["ABDARE"]


@pytest.mark.parametrize("e,n", [("800000", "202800"), ("700001", "202800"), ("300400", "1300001"),
                                 ("-5", "202800"), ("300400", "-1"), ("0", "0")])
def test_rail_out_of_bounds_station_dropped_and_counted(tmp_path, e, n):
    lines = (rail_lines("9100ABDARE") + [qb("9100ABDARE", e, n)]
             + rail_lines("9100OKSTN") + [qb("9100OKSTN", "300400", "202800")] + _filler_qbs(398))
    frame, report = build_rail_highly_serviced(write_zip(tmp_path / "r.zip", lines), WED)  # 1 of 400
    assert frame["tiploc_code"].tolist() == ["OKSTN"]
    assert report["qb_out_of_bounds"] == 1
    assert report["qb_parse_failures"] == 0


def test_rail_bounds_are_inclusive_at_700000_and_1300000(tmp_path):
    lines = rail_lines("9100EDGE00") + [qb("9100EDGE00", "700000", "1300000")] + _filler_qbs(50)
    frame, report = build_rail_highly_serviced(write_zip(tmp_path / "e.zip", lines), WED)
    assert frame["tiploc_code"].tolist() == ["EDGE00"]
    assert report["qb_out_of_bounds"] == 0


def test_rail_parse_failure_counted_and_dropped(tmp_path):
    lines = (rail_lines("9100ABDARE") + [qb("9100ABDARE", "ABCDEF", "202800")]
             + rail_lines("9100OKSTN") + [qb("9100OKSTN", "300400", "202800")] + _filler_qbs(398))
    frame, report = build_rail_highly_serviced(write_zip(tmp_path / "r.zip", lines), WED)
    assert frame["tiploc_code"].tolist() == ["OKSTN"]
    assert report["qb_parse_failures"] == 1
    assert report["qb_out_of_bounds"] == 0


def test_rail_exactly_half_a_percent_bad_is_accepted(tmp_path):
    # 1 bad of 200 QB records = 0.5 %, not above the limit
    lines = (rail_lines("9100OKSTN") + [qb("9100OKSTN", "300400", "202800"), qb("9100BAD000", "900000", "1")]
             + _filler_qbs(198))
    _, report = build_rail_highly_serviced(write_zip(tmp_path / "r.zip", lines), WED)
    assert report["qb_out_of_bounds"] == 1


def test_rail_out_of_bounds_above_half_a_percent_raises(tmp_path):
    # 2 bad of 200 = 1 %
    lines = (rail_lines("9100OKSTN") + [qb("9100OKSTN", "300400", "202800"), qb("9100BAD000", "900000", "1"),
                                          qb("9100BAD001", "1", "1400000")] + _filler_qbs(197))
    with pytest.raises(ValueError):
        build_rail_highly_serviced(write_zip(tmp_path / "r.zip", lines), WED)


def test_rail_parse_failures_above_half_a_percent_raise(tmp_path):
    lines = (rail_lines("9100OKSTN") + [qb("9100OKSTN", "300400", "202800"), qb("9100BAD000", "xx", "1"),
                                          qb("9100BAD001", "1", "yy")] + _filler_qbs(197))
    with pytest.raises(ValueError):
        build_rail_highly_serviced(write_zip(tmp_path / "r.zip", lines), WED)


# ---- (7) 2011 stops out-of-bounds -------------------------------------------------------

def test_stops_with_zero_or_out_of_bounds_coordinates_dropped_counted_and_warned(tmp_path, caplog):
    rows = [_row(f"S{i:04d}") for i in range(20)]
    rows[0].update(Easting="0")
    rows[1].update(Northing="0")
    rows[2].update(Easting="700001")
    rows[3].update(Northing="1300001")
    rows[4].update(Easting="-10")
    rows[5].update(Easting="0", Northing="0")
    rows[6].update(Easting="", Northing="233000")  # missing, counted separately
    z = _zip(tmp_path / "n.zip", rows)
    with caplog.at_level(logging.WARNING):
        df = stops_2011.build_stops_2011(z)
    gone = {f"S{i:04d}" for i in range(7)}
    assert not gone & set(df["ATCOCode"])
    assert len(df) == 13
    rep = stops_2011.build_stops_2011.last_report
    assert rep["dropped_out_of_bounds"] == 6
    assert rep["dropped_missing_coordinates"] == 1
    assert rep["rows_kept"] == 13
    assert any(r.levelno >= logging.WARNING and "6" in r.getMessage() for r in caplog.records)


def test_stops_on_the_bounds_are_kept(tmp_path):
    rows = [_row("EDGE1", e="700000", n="1300000"), _row("EDGE2", e="1", n="1")]
    df = stops_2011.build_stops_2011(_zip(tmp_path / "n.zip", rows))
    assert sorted(df["ATCOCode"]) == ["EDGE1", "EDGE2"]
    assert stops_2011.build_stops_2011.last_report["dropped_out_of_bounds"] == 0


def test_stops_many_out_of_bounds_do_not_raise(tmp_path):
    rows = [_row(f"S{i:04d}", e="0", n="0") for i in range(30)] + [_row("GOOD1")]
    df = stops_2011.build_stops_2011(_zip(tmp_path / "n.zip", rows))
    assert df["ATCOCode"].tolist() == ["GOOD1"]
    assert stops_2011.build_stops_2011.last_report["dropped_out_of_bounds"] == 30


def test_year_3000_is_an_open_ended_sentinel_like_99999999():
    """The real 2011 bus file uses 30000101 as an open-ended end date (found on the first real verification run)."""
    import datetime as dt
    from nptdr.atco_cif import _date
    assert _date("30000101") == dt.date.max
    assert _date("99999999") == dt.date.max


def test_years_from_2100_are_open_ended_sentinels():
    """The real 2011 bus file also uses 21991231 as an end date (found on the real verification run)."""
    import datetime as dt
    from nptdr.atco_cif import _date
    for text in ("21010101", "21991231", "29991231"):
        assert _date(text) == dt.date.max
    assert _date("20991231").year == 2099
