"""Tiny synthetic GTFS dataframes and CIF (.MSN/.MCA) files for the highly-serviced tests.

CIF column positions follow src/time_table/time_table_utils.extract_msn_data / extract_mca:
  MSN  'A' row: name [5:31], TIPLOC [36:43], CRS [49:52]. First line is a header (skipped).
  MCA  BS row : 'BSN' + uid [3:9] + start yymmdd [9:15] + end [15:21] + days Mon..Sun [21:28]
       LO row : TIPLOC [2:10], scheduled departure [10:15], activity [29:41]
       LI row : TIPLOC [2:10], scheduled departure [15:20], activity [42:54]
       LT row : TIPLOC [2:10], arrival [10:15], public arrival [15:19], activity [25:37]
Every schedule below is LO origin (ORIGIN, "TB") -> LI station ("T") -> LT terminus ("TF"), so the
station under test is only ever an intermediate stop with activity "T". Whether origin/terminus
departures should also count is deliberately NOT tested (open question for the task owner).
"""
import pandas as pd

WEEKDAYS = "1111100"
WEEKEND = "0000011"
START = "261201"   # yymmdd
END = "270301"


def half_hourly(first_hour=6, last_hour=19):
    """HHMM strings every 30 minutes: 0600, 0630 ... 1930 (hours 06..19 inclusive)."""
    return [f"{h:02d}{m:02d}" for h in range(first_hour, last_hour + 1) for m in (0, 30)]


def two_hourly():
    return [f"{h:02d}00" for h in range(6, 20, 2)]  # 0600, 0800 ... 1800


def msn_text(stations):
    """stations: list of (name, tiploc, crs). Header + 'A' rows + an alias 'L' row to be ignored."""
    lines = ["  FILE-SPEC=05 1.00 01/12/26 18.00.00   1"]
    for name, tiploc, crs in stations:
        lines.append("A" + " " * 4 + name.ljust(26) + " " * 5 + tiploc.ljust(7) + " " * 6 + crs.ljust(3)
                     + " " * 20)
    lines.append("L    ALIAS ROW NOT A STATION".ljust(60))
    return "\n".join(lines) + "\n"


def _bs(uid, days, start=START, end=END, stp="P"):
    """BS record; STP indicator (P/O/N/C) is the last character, column 79 (0-based)."""
    return ("BSN" + uid + start + end + days).ljust(79) + stp


def _lo(tiploc, hhmm):
    return ("LO" + tiploc.ljust(8) + (hhmm + " ").ljust(5) + " " * 14 + "TB".ljust(12)).ljust(80)


def _li(tiploc, hhmm, activity="T"):
    return ("LI" + tiploc.ljust(8) + " " * 5 + (hhmm + " ").ljust(5) + " " * 27
            + activity.ljust(12)).ljust(80)


def _lt(tiploc, hhmm):
    return ("LT" + tiploc.ljust(8) + (hhmm + " ").ljust(5) + hhmm.ljust(4) + " " * 6 + "TF".ljust(12)).ljust(80)


def mca_text(services):
    """services: list of (tiploc, [HHMM departure times], days). One schedule per time."""
    lines = ["HDTPS.UCFCATE.PD2612011112202518TPS.UCFCATE.PD261130  FA261201270301".ljust(80)]
    n = 0
    for tiploc, times, days in services:
        for t in times:
            n += 1
            lines.append(_bs(f"C{n:05d}", days))
            lines.append("BX" + " " * 78)
            lines.append(_lo("ORIGIN", t))
            lines.append(_li(tiploc, t))
            lines.append(_lt("ENDX", t))
    lines.append("ZZ" + " " * 78)
    return "\n".join(lines) + "\n"


def write_cif(tmp_path, stations, services):
    msn = tmp_path / "TEST.MSN"
    mca = tmp_path / "TEST.MCA"
    msn.write_text(msn_text(stations))
    mca.write_text(mca_text(services))
    return str(msn), str(mca)


# ---- GTFS -----------------------------------------------------------------------------------

def _hms(hhmm):
    return f"{hhmm[:2]}:{hhmm[2:]}:00"


def gtfs_frames(stop_services):
    """stop_services: list of (stop_id, service_id, [HHMM times]). One trip per departure.

    Calendar: S_WEEKDAY runs Mon-Fri, S_WEEKEND Sat/Sun only, S_THURSDAY Thursday only.
    """
    st, trips = [], []
    n = 0
    for stop_id, service_id, times in stop_services:
        for t in times:
            n += 1
            trip = f"T{n}"
            trips.append({"route_id": "R1", "service_id": service_id, "trip_id": trip})
            st.append({"trip_id": trip, "departure_time": _hms(t), "stop_id": stop_id})
    cal = pd.DataFrame([
        {"service_id": "S_WEEKDAY", "monday": 1, "tuesday": 1, "wednesday": 1, "thursday": 1,
         "friday": 1, "saturday": 0, "sunday": 0, "start_date": "20261201", "end_date": "20270301"},
        {"service_id": "S_WEEKEND", "monday": 0, "tuesday": 0, "wednesday": 0, "thursday": 0,
         "friday": 0, "saturday": 1, "sunday": 1, "start_date": "20261201", "end_date": "20270301"},
        {"service_id": "S_THURSDAY", "monday": 0, "tuesday": 0, "wednesday": 0, "thursday": 1,
         "friday": 0, "saturday": 0, "sunday": 0, "start_date": "20261201", "end_date": "20270301"},
        _cal("S_EXPIRED", "20261201", "20261215"),     # ended the day before 2026-12-16
        _cal("S_FUTURE", "20261217", "20270301"),      # starts the day after 2026-12-16
        _cal("S_ONEDAY", "20261216", "20261216"),      # runs on 2026-12-16 only
        _cal("S_REMOVE", "20261201", "20270301"),      # weekday service, for exception_type 2
    ])
    return pd.DataFrame(st), pd.DataFrame(trips), cal


def _cal(service_id, start, end):
    return {"service_id": service_id, "monday": 1, "tuesday": 1, "wednesday": 1, "thursday": 1,
            "friday": 1, "saturday": 0, "sunday": 0, "start_date": start, "end_date": end}


def calendar_dates(*rows):
    """rows: (service_id, 'YYYYMMDD', exception_type)."""
    return pd.DataFrame(list(rows), columns=["service_id", "date", "exception_type"])


def mca_text_ends(origin_services, terminus_services):
    """Schedules with no intermediate stop.

    origin_services: (tiploc, [HHMM], days): LO tiploc "TB" -> LT ENDX "TF".
    terminus_services: (tiploc, [HHMM], days): LO ORIGIN "TB" -> LT tiploc "TF".
    """
    lines = ["HDTPS.UCFCATE.PD2612011112202518TPS.UCFCATE.PD261130  FA261201270301".ljust(80)]
    n = 0
    for tiploc, times, days in origin_services:
        for t in times:
            n += 1
            lines += [_bs(f"O{n:05d}", days), _lo(tiploc, t), _lt("ENDX", t)]
    for tiploc, times, days in terminus_services:
        for t in times:
            n += 1
            lines += [_bs(f"E{n:05d}", days), _lo("ORIGIN", t), _lt(tiploc, t)]
    lines.append("ZZ" + " " * 78)
    return "\n".join(lines) + "\n"


# ---- individual trains with STP indicator, dates and activity ---------------------------------

def train_lines(uid, tiploc, hhmm, stp="P", days=WEEKDAYS, start=START, end=END,
                activity="T", role="LI"):
    """One train. role LI: ORIGIN(TB) -> tiploc(activity) -> ENDX(TF).
    role LO: tiploc(TB) -> ENDX(TF)."""
    lines = [_bs(uid, days, start, end, stp)]
    if role == "LO":
        lines += [_lo(tiploc, hhmm), _lt("ENDX", hhmm)]
    else:
        lines += [_lo("ORIGIN", hhmm), _li(tiploc, hhmm, activity), _lt("ENDX", hhmm)]
    return lines


def cancel_lines(uid, start, end, days=WEEKDAYS):
    """STP cancellation: a BS record with indicator C and no location records."""
    return [_bs(uid, days, start, end, "C")]


def trains(prefix, tiploc, times, **kw):
    """One train per time, uids prefix+00000, prefix+00001 ... (so uids are predictable)."""
    lines = []
    for i, t in enumerate(times):
        lines += train_lines(f"{prefix}{i:05d}", tiploc, t, **kw)
    return lines


def write_cif_lines(tmp_path, stations, lines):
    msn = tmp_path / "S.MSN"
    mca = tmp_path / "S.MCA"
    msn.write_text(msn_text(stations))
    header = "HDTPS.UCFCATE.PD2612011112202518TPS.UCFCATE.PD261130  FA261201270301".ljust(80)
    mca.write_text("\n".join([header] + lines + ["ZZ" + " " * 78]) + "\n")
    return str(msn), str(mca)
