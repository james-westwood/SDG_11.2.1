"""TASK-29: streaming ATCO-CIF reader, synthetic records only."""
import datetime as dt

import pytest

from nptdr.atco_cif import iter_journeys, runs_on

from .cif_builders import qb, qe, qi, qo, qs, qt

WED = dt.date(2011, 10, 5)


def one(lines, **kw):
    js = list(iter_journeys(lines, **kw))
    assert len(js) == 1
    return js[0]


def j_with(**kw):
    return one([qs(**kw), qo("A", "0800"), qt("B", "0900")])


def test_header_fields_parsed():
    j = j_with(operator="SCC", journey="60D272", first="20110307", last="20191230",
               days="1111100", term="T")
    assert j.first_date == dt.date(2011, 3, 7)
    assert j.last_date == dt.date(2019, 12, 30)
    assert j.days == (True, True, True, True, True, False, False)
    assert j.term_flag == "T"
    assert "SCC" in j.journey_id and "60D272" in j.journey_id and "20110307" in j.journey_id


def test_blank_term_flag_is_space():
    assert j_with().term_flag == " "


def test_one_journey_per_qs_and_unknown_records_ignored():
    lines = ["QLN" + "A".ljust(12) + "Some name", "ZZ garbage", "", qs(journey="J1"), qo("A", "0800"),
             "QZ junk", qt("B", "0900"), qs(journey="J2"), qo("C", "0900"), qt("D", "1000")]
    js = list(iter_journeys(lines))
    assert len(js) == 2
    assert [c.location for c in js[0].calls] == ["A", "B"]
    assert [c.location for c in js[1].calls] == ["C", "D"]


def test_lines_may_be_a_generator_and_have_newlines():
    lines = (line + "\r\n" for line in [qs(), qo("A", "0800"), qt("B", "0900")])
    j = one(lines)
    assert j.calls[0].location == "A" and j.calls[1].arrival_minutes == 540


def test_repeats_of_same_ids_are_distinguishable_by_first_date():
    a = j_with(first="20110101")
    b = j_with(first="20110601")
    assert a.journey_id != b.journey_id


def test_times_to_minutes_and_over_midnight():
    j = one([qs(), qo("A", "0605"), qi("B", "2410", "2415"), qt("C", "2530")])
    a, b, c = j.calls
    assert (a.arrival_minutes, a.departure_minutes) == (None, 6 * 60 + 5)
    assert (b.arrival_minutes, b.departure_minutes) == (24 * 60 + 10, 24 * 60 + 15)
    assert (c.arrival_minutes, c.departure_minutes) == (25 * 60 + 30, None)


def test_boarding_rules_bus_default():
    lines = [qs(), qo("O", "0600"), qi("QB", "0610", "0610", "B"), qi("QP", "0620", "0620", "P"),
             qi("QS", "0630", "0630", "S"), qi("QN", "0640", "0640", "N"), qt("T", "0650")]
    calls = {c.location: c.boarding for c in one(lines).calls}
    assert calls == {"O": True, "QB": True, "QP": True, "QS": False, "QN": False, "T": False}


def test_boarding_rail_activity_t():
    lines = [qs(), qo("O", "0600"), qi("QT1", "0610", "0610", "T"), qi("QB", "0620", "0620", "B"),
             qi("QS", "0630", "0630", "S"), qt("T", "0650")]
    bus = {c.location: c.boarding for c in one(lines).calls}
    rail = {c.location: c.boarding for c in one(lines, boarding_activities="BPT").calls}
    assert bus["QT1"] is False
    assert rail["QT1"] is True and rail["QB"] is True and rail["QS"] is False
    assert rail["T"] is False


def test_location_stripped():
    j = one([qs(), qo("9100ABDARE", "0600"), qt("9100ABDO", "0700")])
    assert j.calls[0].location == "9100ABDARE"


def test_exceptions_attach_to_preceding_qs():
    lines = [qs(journey="J1"), qe("20111005", "20111005", "0"), qe("20111008", "20111009", "1"),
             qo("A", "0800"), qt("B", "0900"), qs(journey="J2"), qo("C", "0800"), qt("D", "0900")]
    j1, j2 = list(iter_journeys(lines))
    assert j1.exceptions == [(dt.date(2011, 10, 5), dt.date(2011, 10, 5), False),
                             (dt.date(2011, 10, 8), dt.date(2011, 10, 9), True)]
    assert j2.exceptions == []


def test_qb_and_ql_records_do_not_become_journeys():
    assert list(iter_journeys([qb("A", "300400", "202800")])) == []


# runs_on ---------------------------------------------------------------

def test_runs_on_date_range_edges_inclusive():
    j = j_with(first="20111005", last="20111005")
    assert runs_on(j, WED)
    assert not runs_on(j, dt.date(2011, 10, 4))
    assert not runs_on(j, dt.date(2011, 10, 6))
    j2 = j_with(first="20111006", last="20111231")
    assert not runs_on(j2, WED)
    j3 = j_with(first="20110101", last="20111004")
    assert not runs_on(j3, WED)


@pytest.mark.parametrize("days,expected", [("0010000", True), ("1101111", False), ("1111111", True),
                                           ("0000000", False), ("1100000", False)])
def test_runs_on_weekday_flag(days, expected):
    assert runs_on(j_with(days=days), WED) is expected  # 2011-10-05 is a Wednesday


def test_runs_on_other_weekday_uses_right_index():
    sunday = dt.date(2011, 10, 9)
    assert runs_on(j_with(days="0000001"), sunday)
    assert not runs_on(j_with(days="1111110"), sunday)
    monday = dt.date(2011, 10, 3)
    assert runs_on(j_with(days="1000000"), monday)


@pytest.mark.parametrize("term,expected", [(" ", True), ("T", True), ("H", False)])
def test_runs_on_term_flag(term, expected):
    assert runs_on(j_with(term=term), WED) is expected


def test_exception_code_0_removes_date():
    j = one([qs(), qe("20111003", "20111007", "0"), qo("A", "0800"), qt("B", "0900")])
    assert not runs_on(j, WED)
    assert not runs_on(j, dt.date(2011, 10, 3))  # range start edge
    assert not runs_on(j, dt.date(2011, 10, 7))  # range end edge
    assert runs_on(j, dt.date(2011, 10, 8))


def test_exception_removal_edges_are_inclusive_and_only_cover_range():
    j = one([qs(days="1111111"), qe("20111005", "20111006", "0"), qo("A", "0800"), qt("B", "0900")])
    assert not runs_on(j, dt.date(2011, 10, 5))
    assert not runs_on(j, dt.date(2011, 10, 6))
    assert runs_on(j, dt.date(2011, 10, 4))
    assert runs_on(j, dt.date(2011, 10, 7))


def test_exception_code_1_adds_date_the_weekday_flag_excludes():
    j = one([qs(days="1000000"), qe("20111005", "20111005", "1"), qo("A", "0800"), qt("B", "0900")])
    assert runs_on(j, WED)
    assert not runs_on(j, dt.date(2011, 10, 6))


def test_exception_code_1_adds_date_outside_qs_range():
    j = one([qs(first="20110101", last="20110630"), qe("20111005", "20111005", "1"),
             qo("A", "0800"), qt("B", "0900")])
    assert runs_on(j, WED)


def test_exception_adds_date_despite_holiday_term_flag():
    j = one([qs(term="H"), qe("20111005", "20111005", "1"), qo("A", "0800"), qt("B", "0900")])
    assert runs_on(j, WED)


def test_exception_for_other_date_changes_nothing():
    j = one([qs(days="0010000"), qe("20111012", "20111012", "0"), qo("A", "0800"), qt("B", "0900")])
    assert runs_on(j, WED)
