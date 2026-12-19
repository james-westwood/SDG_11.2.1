"""Builders for synthetic ATCO-CIF (0510) records. Layout (0-based slices) verified on the files:

QS  [0:2] "QS" [2] transaction [3:7] operator [7:13] journey id [13:21] first date [21:29] last date
    [29:36] days Mon..Sun [36] school term flag [37] bank holiday flag
QE  [2:10] start [10:18] end [18] code (0 not running, 1 running)
QO  [2:14] location [14:18] departure
QI  [2:14] location [14:18] arrival [18:22] departure [22] activity
QT  [2:14] location [14:18] arrival
QB  [2] transaction [3:15] location [15:23] easting [23:31] northing
"""

DAYS_ALL = "1111111"


def qs(journey="J00001", operator="OP01", first="20110101", last="20111231", days=DAYS_ALL, term=" "):
    return f"QSN{operator:<4}{journey:<6}{first}{last}{days}{term} " + " " * 20


def qe(start, end, code):
    return f"QE{start}{end}{code}"


def _loc(code):
    return f"{code:<12}"


def qo(loc, dep):
    return f"QO{_loc(loc)}{dep}"


def qi(loc, arr, dep, act="B"):
    return f"QI{_loc(loc)}{arr}{dep}{act}   "


def qt(loc, arr):
    return f"QT{_loc(loc)}{arr}"


def qb(loc, easting, northing):
    return f"QBN{_loc(loc)}{easting:>8}{northing:>8}"


def simple_journey(loc="STOP00000001", dep="0800", term="ZZZZ00000099", **kw):
    """One origin call at `loc` then a terminus."""
    return [qs(**kw), qo(loc, dep), qt(term, "2359")]


def hourly(loc, hours, **kw):
    """Journeys with distinct ids, each departing `loc` (as origin) at hh:10."""
    lines = []
    for i, h in enumerate(hours):
        lines += simple_journey(loc, f"{h:02d}10", journey=f"H{i:05d}", **kw)
    return lines
