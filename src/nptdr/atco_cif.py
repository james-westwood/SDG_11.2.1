"""Streaming reader for ATCO-CIF (version 0510) timetable files (TASK-29).

Only the records needed to count departures are read: QS (journey header), QE (date running
exception), QO / QI / QT (origin, intermediate, terminus calls). Every other record is ignored.
Fixed-width layout (0-based slices), verified on the NPTDR October 2011 files:

    QS  [3:7] operator [7:13] journey id [13:21] first date [21:29] last date
        [29:36] days Mon..Sun [36] school term flag (blank all, T term only, H holidays only)
    QE  [2:10] start [10:18] end [18] code (0 does not run, 1 runs)
    QO  [2:14] location [14:18] departure
    QI  [2:14] location [14:18] arrival [18:22] departure [22] activity
    QT  [2:14] location [14:18] arrival

Times are HHMM and may exceed 2359 (next-day running); they are returned as minutes.
"""

import datetime as dt
import re
from dataclasses import dataclass, field

MIN_YEAR, MAX_YEAR = 1970, 2100  # 1970: the real 2011 files hold journeys that started in 1986; years from 2100 are open-ended

DEFAULT_BOARDING_ACTIVITIES = "BP"  # B both, P pick up; the rail file also uses T (train stops)


@dataclass(slots=True)
class Call:
    """One call of a journey at a location. Times are minutes after midnight, None when absent."""
    location: str
    arrival_minutes: int | None
    departure_minutes: int | None
    boarding: bool


@dataclass(slots=True)
class Journey:
    """A QS journey with its date exceptions and calls."""
    journey_id: str  # operator, journey id and first date, so repeated ids stay distinguishable
    operator: str
    first_date: dt.date
    last_date: dt.date
    days: tuple  # Mon..Sun
    term_flag: str
    calls: list = field(default_factory=list)
    exceptions: list = field(default_factory=list)  # (start, end, runs)


OPEN_ENDED_YEAR = 2100  # a year from here on means 'no end date' (real 2011 files use 99999999, 30000101 and 21991231)


def _date(text):
    if text == "99999999":  # open-ended last date, used in the bus file
        return dt.date.max
    if not re.fullmatch(r"[0-9]{8}", text):
        raise ValueError(f"malformed CIF date {text!r}: expected 8 digits")
    if int(text[0:4]) >= OPEN_ENDED_YEAR:  # 30000101 is also an open-ended sentinel in the 2011 files
        return dt.date.max
    if not MIN_YEAR <= int(text[0:4]) <= MAX_YEAR:
        raise ValueError(f"implausible CIF date {text!r}: year outside {MIN_YEAR}-{MAX_YEAR}")
    return dt.date(int(text[0:4]), int(text[4:6]), int(text[6:8]))


def _minutes(text):
    text = text.strip()
    if len(text) != 4 or not text.isdigit():
        return None
    return int(text[:2]) * 60 + int(text[2:])


def _journey(line):
    operator = line[3:7].strip()
    ident = line[7:13].strip()
    first = line[13:21]
    return Journey(journey_id=f"{operator}|{ident}|{first}", operator=operator,
                   first_date=_date(first), last_date=_date(line[21:29]),
                   days=tuple(c == "1" for c in line[29:36]), term_flag=line[36:37] or " ")


def iter_journeys(lines, boarding_activities=DEFAULT_BOARDING_ACTIVITIES, activity_counts=None):
    """Yield each journey in an iterable of CIF lines (str, trailing newlines allowed).

    A stop is boardable at the origin (always), at an intermediate call when its activity is in
    `boarding_activities`, and never at the terminus. `activity_counts`, a Counter, if given,
    tallies the QI activity characters seen.
    """
    current = None
    for number, raw in enumerate(lines, start=1):
        kind = raw[:2]
        if kind == "QS":
            if current is not None:
                yield current
            current = _journey(raw)
        elif current is None:
            continue
        elif kind == "QE":
            try:
                current.exceptions.append((_date(raw[2:10]), _date(raw[10:18]), raw[18:19] == "1"))
            except ValueError as err:
                raise ValueError(f"line {number}: {err} in QE record {raw.rstrip()!r}") from err
        elif kind == "QO":
            current.calls.append(Call(raw[2:14].strip(), None, _minutes(raw[14:18]), True))
        elif kind == "QI":
            activity = raw[22:23]
            if activity_counts is not None:
                activity_counts[activity] += 1
            current.calls.append(Call(raw[2:14].strip(), _minutes(raw[14:18]), _minutes(raw[18:22]),
                                      activity != "" and activity in boarding_activities))
        elif kind == "QT":
            current.calls.append(Call(raw[2:14].strip(), _minutes(raw[14:18]), None, False))
    if current is not None:
        yield current


def runs_on(journey, date):
    """True if the journey runs on `date`.

    It runs when the date is within first..last, the weekday flag is 1 and the term flag is not H
    (T, term only, is treated as running: 2011-10-05 is in term). Date exceptions then override:
    code 0 removes the date, code 1 adds it even outside the range, weekday or term flag. If a
    removal and an addition both cover the date the removal wins (the stricter test).
    """
    runs = (journey.first_date <= date <= journey.last_date and journey.days[date.weekday()]
            and journey.term_flag != "H")
    added = False
    for start, end, code in journey.exceptions:
        if start <= date <= end:
            if not code:
                return False
            added = True
    return bool(runs or added)
