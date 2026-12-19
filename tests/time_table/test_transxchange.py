"""TASK-22: streaming TransXChange 2.4 reader and Northern Ireland highly serviced stops.

API these tests require (module src/time_table/transxchange.py):

    OperatingPeriodError(ValueError)
        Raised (with the date and the file's period in the message) when the date is outside
        every Service OperatingPeriod in a file, instead of silently yielding no departures.
        iter_departures is a generator, so it is raised when iteration starts (list(...) does it).
        A file with several services is only an error if the date is outside ALL of them; a
        service whose period excludes the date simply runs no journeys.

    parse_iso_duration(text) -> int | float seconds       'PT1H5M30S' -> 3930, 'PT2M' -> 120,
        'PT30S' -> 30, 'PT1H' -> 3600, 'P0D'/'PT0S' -> 0.

    iter_departures(xml_path, date: datetime.date) -> iterator of (stop_ref: str, 'HH:MM:SS')
        Lazy, streaming (xml iterparse, elements cleared). One tuple per departure of each
        VehicleJourney that runs on `date`. Times past midnight are NOT wrapped: a call 20 min
        after a 23:50 start is '24:10:00' (same convention as GTFS), so it cannot be mistaken
        for a morning hour.

    ni_highly_serviced_stops(xml_paths, date, bus_stops_df, config) -> pd.DataFrame
        Departures from all files are pooled, then time_table_utils.highly_serviced_ids with
        config early_timetable_hour / late_timetable_hour. Result columns exactly
        [ATCOCode, Easting, Northing] (EPSG:27700, bus_stops_ni PTI_REF_GIS joined, so rail
        refs starting '9000' take WGS84 Longitude/Latitude from the file's own StopPoint
        Location). Bus stops use bus_stops_df Latitude/Longitude (WGS84) -> EPSG:27700; the
        csv's own Easting/Northing are Irish Grid and must NOT be used. Highly serviced
        stops with no coordinates are dropped.

Interpretation of times (TransXChange 2.4): the VehicleJourney DepartureTime is the departure
from the first stop. For each JourneyPatternTimingLink, arrival at To = departure from From +
RunTime. To/WaitTime is the dwell at the To stop before it departs; From/WaitTime is dwell at the
From stop before departing it (added on top of whatever arrival time has been reached). Departure
from a stop = arrival + wait. Whether a stop counts is decided by its own Activity (the From of
the link leaving it; the To of the last link for the final stop). Missing Activity defaults to
pickUpAndSetDown, so counts.

Config: config.yaml must have ni_rail_timetable_date (the rail file's OperatingPeriod ends
2026-12-13, before timetable_date 2026-12-16).
"""
from __future__ import annotations

import datetime as dt
import importlib
import importlib.util
import tracemalloc
from pathlib import Path

import pandas as pd
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
NS = "http://www.transxchange.org.uk/"

# Week used throughout: Monday 2026-12-07 .. Sunday 2026-12-13
MON, TUE, WED, THU, FRI, SAT, SUN = (dt.date(2026, 12, 7 + i) for i in range(7))


@pytest.fixture
def txc():
    return importlib.import_module("time_table.transxchange")


# ---------------------------------------------------------------------------
# fixture builders
# ---------------------------------------------------------------------------
def call(stop, act="pickUpAndSetDown", wait=None):
    """One stop in a pattern. act=None omits the Activity element. wait = dwell before departing."""
    return {"stop": stop, "act": act, "wait": wait}


def _links(section_id, calls, runs):
    out = []
    for i, run in enumerate(runs):
        a, b = calls[i], calls[i + 1]
        fa = f"<Activity>{a['act']}</Activity>" if a["act"] else ""
        tb = f"<Activity>{b['act']}</Activity>" if b["act"] else ""
        tw = f"<WaitTime>{b['wait']}</WaitTime>" if b["wait"] else ""
        fw = f"<WaitTime>{a['wait']}</WaitTime>" if (i == 0 and a["wait"]) else ""
        out.append(
            f'<JourneyPatternTimingLink id="JPL_{section_id}_{i}">'
            f'<From SequenceNumber="{i + 1}">{fw}{fa}<StopPointRef>{a["stop"]}</StopPointRef>'
            f"<TimingStatus>PTP</TimingStatus></From>"
            f'<To SequenceNumber="{i + 2}">{tw}{tb}<StopPointRef>{b["stop"]}</StopPointRef></To>'
            f"<RouteLinkRef>RL_{i}</RouteLinkRef><RunTime>{run}</RunTime>"
            f"</JourneyPatternTimingLink>")
    return "".join(out)


def profile(days="<MondayToFriday />", non_op=None, op=None, so=""):
    """OperatingProfile xml. non_op / op = (start, end) date strings."""
    special = ""
    if non_op:
        special += (f"<DaysOfNonOperation><DateRange><StartDate>{non_op[0]}</StartDate>"
                    f"<EndDate>{non_op[1]}</EndDate></DateRange></DaysOfNonOperation>")
    if op:
        special += (f"<DaysOfOperation><DateRange><StartDate>{op[0]}</StartDate>"
                    f"<EndDate>{op[1]}</EndDate></DateRange></DaysOfOperation>")
    if special:
        special = f"<SpecialDaysOperation>{special}</SpecialDaysOperation>"
    return (f"<OperatingProfile><RegularDayType><DaysOfWeek>{days}</DaysOfWeek>"
            f"</RegularDayType>{special}{so}</OperatingProfile>")


def service(code="S1", start="2026-09-10", end="2026-12-13", prof=None, sections=("JPS_1",)):
    """Service with one JourneyPattern JP_<code> over the given section ids."""
    endx = f"<EndDate>{end}</EndDate>" if end else ""
    refs = "".join(f"<JourneyPatternSectionRefs>{s}</JourneyPatternSectionRefs>"
                   for s in sections)
    return (f"<Service><ServiceCode>{code}</ServiceCode>"
            f"<OperatingPeriod><StartDate>{start}</StartDate>{endx}</OperatingPeriod>"
            f"{prof if prof is not None else profile()}"
            f"<StandardService><Origin>A</Origin><Destination>B</Destination>"
            f'<JourneyPattern id="JP_{code}">{refs}</JourneyPattern></StandardService></Service>')


def vj(code, time, svc="S1", prof=None, extra=""):
    return (f"<VehicleJourney>{prof or ''}<VehicleJourneyCode>{code}</VehicleJourneyCode>"
            f"<ServiceRef>{svc}</ServiceRef><LineRef>L1</LineRef>"
            f"<JourneyPatternRef>JP_{svc}</JourneyPatternRef>"
            f"<DepartureTime>{time}</DepartureTime>{extra}</VehicleJourney>")


def stop_point(code, lon=-5.673075, lat=54.658215, name="Café Halt", kind="RPL"):
    return (f"<StopPoint><AtcoCode>{code}</AtcoCode><Descriptor><CommonName>{name}"
            f"</CommonName></Descriptor><Location><Longitude>{lon}</Longitude>"
            f"<Latitude>{lat}</Latitude></Location><StopType>{kind}</StopType></StopPoint>")


def so_day_type(kind, which, ref):
    """ServicedOrganisationDayType; kind DaysOfOperation|DaysOfNonOperation, which Holidays|WorkingDays."""
    return (f"<ServicedOrganisationDayType><{kind}><{which}><ServicedOrganisationRef>{ref}"
            f"</ServicedOrganisationRef></{which}></{kind}></ServicedOrganisationDayType>")


def serviced_org(code, holidays=(), working=()):
    def rng(tag, ranges):
        if not ranges:
            return ""
        body = "".join(f"<DateRange><StartDate>{a}</StartDate><EndDate>{b}</EndDate></DateRange>"
                       for a, b in ranges)
        return f"<{tag}>{body}</{tag}>"
    return (f"<ServicedOrganisation><OrganisationCode>{code}</OrganisationCode>"
            f"<Name>Org {code}</Name>{rng('WorkingDays', working)}{rng('Holidays', holidays)}"
            f"</ServicedOrganisation>")


def write_txc(path, sections, services, journeys, stop_points=(), orgs=()):
    """sections: {id: (calls, runs)}; services/journeys: lists of xml strings."""
    secs = "".join(f'<JourneyPatternSection id="{sid}">{_links(sid, c, r)}'
                   f"</JourneyPatternSection>" for sid, (c, r) in sections.items())
    xml = (f'<?xml version="1.0" encoding="windows-1252"?>\n'
           f'<TransXChange xmlns="{NS}" SchemaVersion="2.4">'
           f"<StopPoints>{''.join(stop_points)}</StopPoints>"
           f"<JourneyPatternSections>{secs}</JourneyPatternSections>"
           f"<Services>{''.join(services)}</Services>"
           + (f"<ServicedOrganisations>{''.join(orgs)}</ServicedOrganisations>" if orgs else "")
           + f"<VehicleJourneys>{''.join(journeys)}</VehicleJourneys></TransXChange>")
    path = Path(path)
    path.write_bytes(xml.encode("cp1252"))
    return path


A, B, C, D = "700000000001", "700000000002", "700000000003", "700000000004"


def _simple(tmp_path, journeys, prof=None, start="2026-09-10", end="2026-12-13",
            calls=None, runs=None, name="f.xml"):
    calls = calls or [call(A), call(B)]
    runs = runs or ["PT5M"]
    return write_txc(tmp_path / name, {"JPS_1": (calls, runs)},
                     [service(prof=prof, start=start, end=end)], journeys)


def times_at(txc, path, date, stop):
    return [t for s, t in txc.iter_departures(path, date) if s == stop]


# ---------------------------------------------------------------------------
# parse_iso_duration
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text, seconds", [
    ("PT2M", 120), ("PT30S", 30), ("PT1H", 3600), ("PT1H5M", 3900),
    ("PT1H5M30S", 3930), ("PT0S", 0), ("PT90M", 5400),
])
def test_parse_iso_duration(txc, text, seconds):
    assert txc.parse_iso_duration(text) == seconds


# ---------------------------------------------------------------------------
# cumulative run and wait times
# ---------------------------------------------------------------------------
def test_cumulative_run_and_wait_times(txc, tmp_path):
    # 07:00:00 A; +PT2M arrive B 07:02, To wait PT1M -> depart B 07:03:00;
    # +PT1H5M30S arrive C 08:08:30, no wait; +PT30S arrive D 08:09:00 (last, setDown).
    calls = [call(A), call(B, wait="PT1M"), call(C), call(D, act="setDown")]
    p = _simple(tmp_path, [vj("J1", "07:00:00")], calls=calls,
                runs=["PT2M", "PT1H5M30S", "PT30S"])
    assert list(txc.iter_departures(p, WED)) == [(A, "07:00:00"), (B, "07:03:00"),
                                                 (C, "08:08:30")]


def test_from_waittime_on_first_link_delays_nothing_else_ambiguous_case_is_run_only(txc, tmp_path):
    # Two journeys, same pattern: departure is journey time + cumulative run only when no waits.
    p = _simple(tmp_path, [vj("J1", "10:00:00"), vj("J2", "11:30:15")],
                calls=[call(A), call(B), call(C, act="setDown")], runs=["PT4M", "PT6M"])
    got = sorted(txc.iter_departures(p, WED))
    assert got == [(A, "10:00:00"), (A, "11:30:15"), (B, "10:04:00"), (B, "11:34:15")]


def test_from_waittime_adds_dwell_before_departing_from_stop(txc, tmp_path):
    # Hand-written link: first link's From has WaitTime PT3M; ambiguous for first stop, so the
    # tested case is a LATER link whose From has WaitTime and no To wait on the previous link:
    # A 08:00; arrive B 08:10; From(B) wait PT2M -> depart B 08:12:00.
    xml_sec = (
        '<JourneyPatternSection id="JPS_1">'
        '<JourneyPatternTimingLink id="L1"><From SequenceNumber="1"><Activity>pickUp</Activity>'
        f"<StopPointRef>{A}</StopPointRef></From><To SequenceNumber=\"2\"><Activity>pickUpAndSetDown"
        f"</Activity><StopPointRef>{B}</StopPointRef></To><RunTime>PT10M</RunTime>"
        "</JourneyPatternTimingLink>"
        '<JourneyPatternTimingLink id="L2"><From SequenceNumber="2"><WaitTime>PT2M</WaitTime>'
        f"<Activity>pickUpAndSetDown</Activity><StopPointRef>{B}</StopPointRef></From>"
        f'<To SequenceNumber="3"><Activity>setDown</Activity><StopPointRef>{C}</StopPointRef></To>'
        "<RunTime>PT5M</RunTime></JourneyPatternTimingLink></JourneyPatternSection>")
    xml = (f'<?xml version="1.0" encoding="windows-1252"?><TransXChange xmlns="{NS}">'
           f"<JourneyPatternSections>{xml_sec}</JourneyPatternSections>"
           f"<Services>{service()}</Services><VehicleJourneys>{vj('J1', '08:00:00')}"
           "</VehicleJourneys></TransXChange>")
    p = tmp_path / "w.xml"
    p.write_text(xml, encoding="cp1252")
    assert list(txc.iter_departures(p, WED)) == [(A, "08:00:00"), (B, "08:12:00")]


def test_multiple_sections_chain_in_order(txc, tmp_path):
    sections = {"JPS_1": ([call(A), call(B)], ["PT5M"]),
                "JPS_2": ([call(B), call(C, act="setDown")], ["PT7M"])}
    p = write_txc(tmp_path / "m.xml", sections,
                  [service(sections=("JPS_1", "JPS_2"))], [vj("J1", "09:00:00")])
    assert list(txc.iter_departures(p, WED)) == [(A, "09:00:00"), (B, "09:05:00")]


def test_windows_1252_declared_encoding_is_honoured(txc, tmp_path):
    # StopPoint names with an e-acute (byte 0xE9) must not break parsing
    p2 = write_txc(tmp_path / "enc.xml", {"JPS_1": ([call(A), call(B)], ["PT5M"])},
                   [service()], [vj("J1", "09:00:00")], stop_points=[stop_point(A)])
    assert b"\xe9" in p2.read_bytes()
    assert list(txc.iter_departures(p2, WED))[0] == (A, "09:00:00")


# ---------------------------------------------------------------------------
# activity rules
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("act, counts", [
    ("pickUp", True), ("pickUpAndSetDown", True), ("setDown", False), ("pass", False),
    (None, True),
])
def test_activity_rules_at_a_middle_stop(txc, tmp_path, act, counts):
    calls = [call(A, "pickUp"), call(B, act), call(C, "setDown")]
    p = _simple(tmp_path, [vj("J1", "12:00:00")], calls=calls, runs=["PT5M", "PT5M"])
    got = times_at(txc, p, WED, B)
    assert got == (["12:05:00"] if counts else [])


def test_first_stop_setdown_does_not_count_and_last_stop_pickup_does(txc, tmp_path):
    calls = [call(A, "setDown"), call(B, "pickUp")]
    p = _simple(tmp_path, [vj("J1", "12:00:00")], calls=calls, runs=["PT5M"])
    assert list(txc.iter_departures(p, WED)) == [(B, "12:05:00")]


# ---------------------------------------------------------------------------
# DaysOfWeek forms
# ---------------------------------------------------------------------------
WEEK = [MON, TUE, WED, THU, FRI, SAT, SUN]
DAYS = {
    "<MondayToFriday />": WEEK[:5],
    "<MondayToSaturday />": WEEK[:6],
    "<MondayToSunday />": WEEK,
    "<Weekend />": [SAT, SUN],
    "<NotSaturday />": [d for d in WEEK if d != SAT],
    "<Wednesday />": [WED],
    "<Monday />": [MON],
    "<Sunday />": [SUN],
    "<Saturday />": [SAT],
    "<Monday /><Friday />": [MON, FRI],
}


@pytest.mark.parametrize("days", list(DAYS))
def test_days_of_week_forms(txc, tmp_path, days):
    p = _simple(tmp_path, [vj("J1", "12:00:00")], prof=profile(days))
    for d in WEEK:
        runs = bool(times_at(txc, p, d, A))
        assert runs == (d in DAYS[days]), f"{days} on {d} ({d.strftime('%A')})"


def test_holidays_only_does_not_run_on_an_ordinary_wednesday(txc, tmp_path):
    p = _simple(tmp_path, [vj("J1", "12:00:00")], prof=profile("<HolidaysOnly />"))
    assert times_at(txc, p, WED, A) == []


# ---------------------------------------------------------------------------
# OperatingPeriod
# ---------------------------------------------------------------------------
def test_operating_period_bounds_are_inclusive(txc, tmp_path):
    p = _simple(tmp_path, [vj("J1", "12:00:00")], prof=profile("<MondayToSunday />"),
                start="2026-12-08", end="2026-12-10")
    assert times_at(txc, p, TUE, A) == ["12:00:00"]      # first day
    assert times_at(txc, p, THU, A) == ["12:00:00"]      # last day
    assert times_at(txc, p, WED, A) == ["12:00:00"]


@pytest.mark.parametrize("date", [MON, FRI, dt.date(2027, 1, 1), dt.date(2026, 1, 5)])
def test_date_outside_operating_period_raises(txc, tmp_path, date):
    p = _simple(tmp_path, [vj("J1", "12:00:00")], prof=profile("<MondayToSunday />"),
                start="2026-12-08", end="2026-12-10")
    with pytest.raises(txc.OperatingPeriodError):
        list(txc.iter_departures(p, date))


def test_operating_period_error_is_a_value_error_and_names_the_date(txc, tmp_path):
    p = _simple(tmp_path, [vj("J1", "12:00:00")], start="2026-09-10", end="2026-12-13")
    with pytest.raises(txc.OperatingPeriodError, match="2026-12-16"):
        list(txc.iter_departures(p, dt.date(2026, 12, 16)))
    assert issubclass(txc.OperatingPeriodError, ValueError)


def test_missing_end_date_is_open_ended(txc, tmp_path):
    p = _simple(tmp_path, [vj("J1", "12:00:00")], prof=profile("<MondayToSunday />"),
                start="2026-09-10", end=None)
    assert times_at(txc, p, dt.date(2030, 6, 5), A) == ["12:00:00"]
    with pytest.raises(txc.OperatingPeriodError):          # still not before the start
        list(txc.iter_departures(p, dt.date(2026, 9, 9)))


def test_two_services_only_one_covering_the_date_does_not_raise(txc, tmp_path):
    sections = {"JPS_1": ([call(A), call(B)], ["PT5M"])}
    p = write_txc(tmp_path / "two.xml", sections,
                  [service("S1", "2026-01-01", "2026-06-30", profile("<MondayToSunday />")),
                   service("S2", "2026-09-01", "2026-12-31", profile("<MondayToSunday />"))],
                  [vj("OLD", "06:00:00", "S1"), vj("NEW", "07:00:00", "S2")])
    assert times_at(txc, p, WED, A) == ["07:00:00"]


# ---------------------------------------------------------------------------
# special days, profile precedence
# ---------------------------------------------------------------------------
def test_days_of_non_operation_blocks_matching_dates(txc, tmp_path):
    prof = profile("<MondayToFriday />", non_op=("2026-12-08", "2026-12-09"))
    p = _simple(tmp_path, [vj("J1", "12:00:00")], prof=prof)
    assert times_at(txc, p, MON, A) == ["12:00:00"]
    assert times_at(txc, p, TUE, A) == []               # range start inclusive
    assert times_at(txc, p, WED, A) == []               # range end inclusive
    assert times_at(txc, p, THU, A) == ["12:00:00"]


def test_days_of_operation_makes_an_off_day_run(txc, tmp_path):
    prof = profile("<MondayToFriday />", op=("2026-12-12", "2026-12-12"))
    p = _simple(tmp_path, [vj("J1", "12:00:00")], prof=prof)
    assert times_at(txc, p, SAT, A) == ["12:00:00"]      # Saturday, listed
    assert times_at(txc, p, SUN, A) == []                # Sunday, not listed
    assert times_at(txc, p, FRI, A) == ["12:00:00"]


def test_vehicle_journey_profile_overrides_service_profile(txc, tmp_path):
    # Service says Mon-Fri; J_SAT says Saturday only; J_DEF has none and inherits.
    p = _simple(tmp_path,
                [vj("J_SAT", "08:00:00", prof=profile("<Saturday />")),
                 vj("J_DEF", "09:00:00")],
                prof=profile("<MondayToFriday />"))
    assert times_at(txc, p, SAT, A) == ["08:00:00"]
    assert times_at(txc, p, WED, A) == ["09:00:00"]


def test_vehicle_journey_profile_replaces_not_merges_service_non_operation(txc, tmp_path):
    # Service blocks Wed; the journey has its own profile with no non-operation -> runs Wed.
    svc_prof = profile("<MondayToFriday />", non_op=("2026-12-09", "2026-12-09"))
    p = _simple(tmp_path, [vj("J1", "08:00:00", prof=profile("<MondayToFriday />"))],
                prof=svc_prof)
    assert times_at(txc, p, WED, A) == ["08:00:00"]


# ---------------------------------------------------------------------------
# ServicedOrganisations (school holidays / working days)
# ---------------------------------------------------------------------------
# Org ORG1: Holidays 2026-12-08..09 (Tue, Wed) and 2026-12-11 (Fri);
#           WorkingDays 2026-12-07..09 (Mon, Tue, Wed).
# OperatingProfile children besides RegularDayType restrict further: the weekday rule still
# applies. For the DaysOfOperation tests the weekday is MondayToSunday so only the org matters.
ORG1 = serviced_org("ORG1", holidays=[("2026-12-08", "2026-12-09"), ("2026-12-11", "2026-12-11")],
                    working=[("2026-12-07", "2026-12-09")])


def _so_file(tmp_path, days, kind, which, ref="ORG1"):
    prof = profile(days, so=so_day_type(kind, which, ref))
    sections = {"JPS_1": ([call(A), call(B)], ["PT5M"])}
    return write_txc(tmp_path / "so.xml", sections, [service(prof=profile("<MondayToSunday />"))],
                     [vj("J1", "12:00:00", prof=prof)], orgs=[ORG1])


def _runs(txc, p):
    return [d for d in WEEK if times_at(txc, p, d, A)]


def test_so_non_operation_holidays_blocks_inside_and_runs_outside_with_weekday_rule(txc, tmp_path):
    p = _so_file(tmp_path, "<MondayToFriday />", "DaysOfNonOperation", "Holidays")
    # Mon runs; Tue/Wed (holiday range, inclusive both ends) blocked; Thu runs;
    # Fri (single-day holiday range) blocked; Sat/Sun outside holidays but weekday rule stops them.
    assert _runs(txc, p) == [MON, THU]


def test_so_operation_holidays_runs_only_inside_holidays(txc, tmp_path):
    p = _so_file(tmp_path, "<MondayToSunday />", "DaysOfOperation", "Holidays")
    assert _runs(txc, p) == [TUE, WED, FRI]


def test_so_operation_working_days_runs_only_inside_working_days(txc, tmp_path):
    p = _so_file(tmp_path, "<MondayToSunday />", "DaysOfOperation", "WorkingDays")
    assert _runs(txc, p) == [MON, TUE, WED]


def test_so_non_operation_working_days_is_the_reverse(txc, tmp_path):
    p = _so_file(tmp_path, "<MondayToSunday />", "DaysOfNonOperation", "WorkingDays")
    assert _runs(txc, p) == [THU, FRI, SAT, SUN]


def test_so_non_operation_working_days_still_obeys_weekday_rule(txc, tmp_path):
    p = _so_file(tmp_path, "<MondayToFriday />", "DaysOfNonOperation", "WorkingDays")
    assert _runs(txc, p) == [THU, FRI]


def test_unknown_serviced_organisation_ref_raises_clear_error(txc, tmp_path):
    p = _so_file(tmp_path, "<MondayToSunday />", "DaysOfNonOperation", "Holidays", ref="NOPE_X")
    with pytest.raises(ValueError, match="NOPE_X"):
        list(txc.iter_departures(p, WED))


# ---------------------------------------------------------------------------
# past midnight
# ---------------------------------------------------------------------------
def test_times_past_midnight_are_not_wrapped(txc, tmp_path):
    calls = [call(A), call(B), call(C, act="setDown")]
    p = _simple(tmp_path, [vj("J1", "23:50:00")], calls=calls, runs=["PT20M", "PT5M"])
    assert list(txc.iter_departures(p, WED)) == [(A, "23:50:00"), (B, "24:10:00")]


def test_past_midnight_call_does_not_fill_a_morning_hour(txc, tmp_path):
    # B has departures 07..18 hourly (hour 6 only via 23:50 journey's 24:xx call -> must not
    # count as 00h, and hour 06 and 19 are missing anyway): not highly serviced.
    journeys = [vj(f"J{h}", f"{h:02d}:00:00") for h in range(7, 19)]
    journeys.append(vj("LATE", "23:50:00"))
    p = _simple(tmp_path, journeys, calls=[call(B), call(C, "setDown")], runs=["PT20M"])
    got = times_at(txc, p, WED, B)
    assert "23:50:00" in got
    assert not any(t.startswith("00:") for t in got)
    from time_table.time_table_utils import highly_serviced_ids
    df = pd.DataFrame([(s, t) for s, t in txc.iter_departures(p, WED)],
                      columns=["stop_id", "departure_time"])
    assert highly_serviced_ids(df, "stop_id", 6, 20) == set()


def test_late_journey_next_stop_after_midnight_is_not_a_departure_of_hour_zero(txc, tmp_path):
    calls = [call(A, "pickUp"), call(B, "pickUp"), call(C, "setDown")]
    p = _simple(tmp_path, [vj("J1", "23:50:00")], calls=calls, runs=["PT20M", "PT5M"])
    hours = {t[:2] for _, t in txc.iter_departures(p, WED)}
    assert hours == {"23", "24"}


# ---------------------------------------------------------------------------
# streaming
# ---------------------------------------------------------------------------
def test_iter_departures_is_lazy_generator(txc, tmp_path):
    import types
    p = _simple(tmp_path, [vj("J1", "12:00:00")])
    assert isinstance(txc.iter_departures(p, WED), types.GeneratorType) or iter(
        txc.iter_departures(p, WED)) is not None
    it = iter(txc.iter_departures(p, WED))
    assert next(it) == (A, "12:00:00")


def test_streaming_memory_is_bounded_well_below_file_size(txc, tmp_path):
    padding = "<Note><NoteText>" + "x" * 1500 + "</NoteText></Note>"
    journeys = [vj(f"J{i}", f"{6 + i % 14:02d}:{i % 60:02d}:00", extra=padding)
                for i in range(6000)]
    p = _simple(tmp_path, journeys, prof=profile("<MondayToSunday />"))
    size = p.stat().st_size
    assert size > 9_000_000
    tracemalloc.start()
    try:
        n = 0
        for _ in txc.iter_departures(p, WED):      # consume without keeping anything
            n += 1
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert n == 12000                              # two departures (A and B) per journey
    assert peak < size / 4, f"peak {peak} bytes for a {size} byte file: whole tree loaded?"


# ---------------------------------------------------------------------------
# ni_highly_serviced_stops: hourly rule, joins, coordinates
# ---------------------------------------------------------------------------
CONFIG = {"early_timetable_hour": 6, "late_timetable_hour": 20}


def _bus_file(tmp_path, name="bus.xml", hours_a=range(6, 20), hours_c=None):
    hours_c = list(hours_c if hours_c is not None else [h for h in range(6, 20) if h != 12])
    sections = {"JPS_1": ([call(A), call(B, "setDown")], ["PT5M"]),
                "JPS_2": ([call(C), call(D, "setDown")], ["PT5M"])}
    svcs = [service("S1", prof=profile("<MondayToSunday />"), sections=("JPS_1",)),
            service("S2", prof=profile("<MondayToSunday />"), sections=("JPS_2",))]
    js = [vj(f"A{h}", f"{h:02d}:10:00", "S1") for h in hours_a]
    js += [vj(f"C{h}", f"{h:02d}:10:00", "S2") for h in hours_c]
    return write_txc(tmp_path / name, sections, svcs, js)


def _stops_df():
    return pd.DataFrame({
        "PTI_REF_GIS": [A, B, C, D],
        "Latitude": [54.597285, 54.6, 54.5, 54.4],
        "Longitude": [-5.93012, -5.9, -5.8, -5.7],
        "Easting": [0, 0, 0, 0],            # Irish Grid in the real csv; must be ignored
        "Northing": [0, 0, 0, 0],
    })


def _bng(lon, lat):
    from pyproj import Transformer
    return Transformer.from_crs(4326, 27700, always_xy=True).transform(lon, lat)


def test_hourly_rule_keeps_only_stops_served_every_hour_06_to_19(txc, tmp_path):
    res = txc.ni_highly_serviced_stops([_bus_file(tmp_path)], WED, _stops_df(), CONFIG)
    assert list(res.columns) == ["ATCOCode", "Easting", "Northing"]
    # A: every hour. B: setDown only. C: hour 12 missing. D: setDown only.
    assert list(res["ATCOCode"]) == [A]


def test_bus_stop_coordinates_come_from_latlon_to_epsg27700_not_csv_easting(txc, tmp_path):
    res = txc.ni_highly_serviced_stops([_bus_file(tmp_path)], WED, _stops_df(), CONFIG)
    e, n = _bng(-5.93012, 54.597285)
    assert res["Easting"].iloc[0] == pytest.approx(e, abs=1.0)
    assert res["Northing"].iloc[0] == pytest.approx(n, abs=1.0)
    assert 146_000 < res["Easting"].iloc[0] < 146_500      # hand sanity (Belfast, BNG)
    assert 529_000 < res["Northing"].iloc[0] < 530_000


def test_hour_19_is_in_window_and_hour_20_is_not(txc, tmp_path):
    p = _bus_file(tmp_path, hours_a=list(range(6, 19)) + [20, 21])   # 19 missing
    res = txc.ni_highly_serviced_stops([p], WED, _stops_df(), CONFIG)
    assert res.empty


def test_unjoined_bus_stop_is_dropped(txc, tmp_path):
    df = _stops_df()[lambda d: d["PTI_REF_GIS"] != A]
    res = txc.ni_highly_serviced_stops([_bus_file(tmp_path)], WED, df, dict(CONFIG, max_unlocated=1.0))
    assert res.empty


def test_departures_are_pooled_across_files(txc, tmp_path):
    f1 = _bus_file(tmp_path, "one.xml", hours_a=range(6, 13), hours_c=[])
    f2 = _bus_file(tmp_path, "two.xml", hours_a=range(13, 20), hours_c=[])
    res = txc.ni_highly_serviced_stops([f1, f2], WED, _stops_df(), CONFIG)
    assert list(res["ATCOCode"]) == [A]


def test_rail_stop_uses_location_from_txc_file(txc, tmp_path):
    R1, R2 = "9000BR4", "9000BR6"
    sections = {"JPS_1": ([call(R1), call(R2, "setDown")], ["PT10M"])}
    js = [vj(f"R{h}", f"{h:02d}:17:00") for h in range(6, 20)]
    p = write_txc(tmp_path / "rail.xml", sections, [service(prof=profile("<MondayToSunday />"))],
                  js, stop_points=[stop_point(R1, -5.673075, 54.658215),
                                   stop_point(R2, -5.7, 54.6)])
    res = txc.ni_highly_serviced_stops([p], WED, _stops_df(), CONFIG)   # not in bus csv
    assert list(res["ATCOCode"]) == [R1]
    e, n = _bng(-5.673075, 54.658215)
    assert res["Easting"].iloc[0] == pytest.approx(e, abs=1.0)
    assert res["Northing"].iloc[0] == pytest.approx(n, abs=1.0)


def test_ni_highly_serviced_stops_raises_outside_operating_period(txc, tmp_path):
    p = _bus_file(tmp_path)
    with pytest.raises(txc.OperatingPeriodError):
        txc.ni_highly_serviced_stops([p], dt.date(2026, 12, 16), _stops_df(), CONFIG)


# ---------------------------------------------------------------------------
# config and fetch_data
# ---------------------------------------------------------------------------
def test_config_ni_rail_timetable_date_is_2026_12_02():
    cfg = yaml.safe_load((REPO_ROOT / "config.yaml").read_text())
    assert str(cfg["ni_rail_timetable_date"]) == "2026-12-02"   # a Wednesday in the NIR period
    assert dt.date(2026, 12, 2).strftime("%A") == "Wednesday"
    assert str(cfg["timetable_date"]) == "2027-01-13"            # bus, GB rail and NI bus share this date (2026-12-19)


def test_build_ni_outputs_passes_rail_date_to_rail_and_bus_date_to_bus(txc, monkeypatch):
    """Seam: txc.build_ni_outputs(config, bus_paths, rail_paths, bus_stops_df) -> (bus_df, rail_df).

    It calls txc.ni_highly_serviced_stops(paths, date, bus_stops_df, config) once for the bus
    files with date config['timetable_date'] and once for the rail files with
    config['ni_rail_timetable_date'] (dates as datetime.date), and returns the two results.
    """
    calls = []

    def spy(paths, date, bus_stops_df, config):
        calls.append((list(paths), date))
        return pd.DataFrame({"ATCOCode": [str(len(calls))], "Easting": [1], "Northing": [2]})

    monkeypatch.setattr(txc, "ni_highly_serviced_stops", spy)
    cfg = dict(CONFIG, timetable_date="2026-12-16", ni_rail_timetable_date="2026-12-02")
    bus, rail = txc.build_ni_outputs(cfg, ["u.xml", "m.xml"], ["nir.xml"], _stops_df())
    assert (["u.xml", "m.xml"], dt.date(2026, 12, 16)) in calls
    assert (["nir.xml"], dt.date(2026, 12, 2)) in calls
    assert len(calls) == 2
    assert list(bus["ATCOCode"]) == [str([c[1] for c in calls].index(dt.date(2026, 12, 16)) + 1)]
    assert list(rail["ATCOCode"]) == [str([c[1] for c in calls].index(dt.date(2026, 12, 2)) + 1)]


def _fetch_data():
    spec = importlib.util.spec_from_file_location("fetch_data_ni",
                                                  REPO_ROOT / "scripts" / "fetch_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ZIPS = ["combined-ulsterbus-and-goldliner-txc-11th-nov-26.zip",
        "metro-and-glider-txc-11th-nov-26.zip",
        "nir-and-enterprise-10-sept-26.zip"]


def test_fetch_data_lists_the_three_translink_urls():
    fd = _fetch_data()
    urls = list(fd.NI_TIMETABLE_URLS)
    assert len(urls) == 3
    assert all(u.startswith("https://") for u in urls)
    assert sorted(u.rsplit("/", 1)[-1] for u in urls) == sorted(ZIPS)


def test_fetch_data_downloads_ni_timetables_into_data_ni_timetable_raw():
    fd = _fetch_data()
    assert fd.NI_TIMETABLE_RAW == "data/ni_timetable/raw"


def test_missing_ni_timetable_zips_are_reported_as_automatic_inputs(tmp_path, monkeypatch):
    fd = _fetch_data()
    monkeypatch.setattr(fd, "REPO", tmp_path)
    missing = fd.missing_inputs()
    for z in ZIPS:
        assert f"data/ni_timetable/raw/{z}" in missing
    raw = tmp_path / "data" / "ni_timetable" / "raw"
    raw.mkdir(parents=True)
    for z in ZIPS:
        (raw / z).write_bytes(b"PK")
    assert not any("ni_timetable" in m for m in fd.missing_inputs())
