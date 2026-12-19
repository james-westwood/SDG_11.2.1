"""Highly serviced bus stops and rail stations for the NPTDR October 2011 CIF files (TASK-29).

A location is highly serviced when it has a boardable departure in every clock hour from
`early` to `late` - 1 (06:00-19:59) on the chosen date, as the 2026 pipeline defines it.
Identical repeated journeys (the key includes the first date) only change the duplicate count, not
the result. Departure hours of 24 or more (next-day running) never count towards the window.
"""

import io
import logging
import zipfile
from collections import Counter

import pandas as pd

import join_coverage as jc
from nptdr.atco_cif import iter_journeys, runs_on

logger = logging.getLogger(__name__)

BUS_COLUMNS = ["ATCOCode", "NaptanCode", "Easting", "Northing"]
RAIL_COLUMNS = ["tiploc_code", "crs_code", "Easting", "Northing"]
# Bus and coach stop types counted for buses (as time_table_utils.filter_stops); trams, metro,
# rail, ferries and airports are not taken from the bus file.
BUS_STOP_TYPES = ("BCE", "BST", "BCQ", "BCS", "BCT")
BUS_STATUSES = ("active", "pending", "new")
RAIL_BOARDING_ACTIVITIES = "BPTU"  # T take up and set down, U pick up only (as the 2026 rail rule: T/TB/U); R request stop is not counted
RAIL_PREFIX = "9100"
# Great Britain National Grid bounds, inclusive; a coordinate of 0 is a placeholder, not a place
MAX_EASTING, MAX_NORTHING = 700_000, 1_300_000
MAX_BAD_QB_SHARE = 0.005


def _hours_by_location(journeys, date, early, late, stats):
    """Single pass: {location: set of hours with a boarding departure} for journeys running on date."""
    hours = {}
    seen = set()
    for journey in journeys:
        stats["journeys_read"] += 1
        if not runs_on(journey, date):
            continue
        stats["journeys_running"] += 1
        key = hash((journey.operator, journey.journey_id,
                    tuple((c.location, c.departure_minutes) for c in journey.calls)))
        if key in seen:
            stats["journeys_duplicate"] += 1
            continue
        seen.add(key)
        for call in journey.calls:
            if not call.boarding or call.departure_minutes is None:
                continue
            hour = call.departure_minutes // 60
            if early <= hour < late:
                hours.setdefault(call.location, set()).add(hour)
    return hours


def highly_serviced_locations(journeys, date, early, late, boarding_activities="BP", stats=None,
                              departure_locations=None):
    """Return the set of locations with a boarding departure in every hour in [early, late).

    `journeys` come from `iter_journeys`, which has already applied `boarding_activities` (kept in
    the signature so callers state the rule they parsed with). Journeys not running on `date` are
    ignored and identical journeys (operator, id, calls) are counted once. De-duplication only affects
    the duplicate count: the journey key includes the first date and a repeat adds the same hours. `stats`, a Counter, if
    given, receives journeys_read, journeys_running, journeys_duplicate and the location counts.
    `departure_locations`, a set, if given, is filled with every location with a boarding departure
    in the window (for join coverage reporting).
    """
    stats = Counter() if stats is None else stats
    hours = _hours_by_location(journeys, date, early, late, stats)
    needed = set(range(early, late))
    result = {loc for loc, found in hours.items() if found >= needed}
    if departure_locations is not None:
        departure_locations.update(hours)
    stats["locations_with_departures"] = len(hours)
    stats["locations_highly_serviced"] = len(result)
    return result


def _single_member(zf):
    members = [i for i in zf.infolist() if not i.is_dir()]
    if len(members) != 1:
        raise ValueError(f"expected exactly one file in the zip, found {len(members)}")
    return members[0]


def _stream(zip_path, boarding_activities, date, early, late, activity_counts, qb, departure_locations):
    """Read the single CIF in the zip as a stream; returns (locations, stats)."""
    stats = Counter()
    with zipfile.ZipFile(zip_path) as zf:
        member = _single_member(zf)
        with zf.open(member) as raw, io.TextIOWrapper(raw, encoding="latin-1") as text:
            def lines():
                for line in text:
                    if qb is not None and line.startswith("QB"):
                        loc = line[3:15].strip()
                        stats["qb_records"] += 1
                        try:
                            easting, northing = int(line[15:23]), int(line[23:31])
                        except ValueError:
                            stats["qb_parse_failures"] += 1
                        else:
                            if 0 < easting <= MAX_EASTING and 0 < northing <= MAX_NORTHING:
                                qb[loc] = (easting, northing)
                            else:
                                stats["qb_out_of_bounds"] += 1
                    yield line

            journeys = iter_journeys(lines(), boarding_activities=boarding_activities,
                                     activity_counts=activity_counts)
            locations = highly_serviced_locations(journeys, date, early, late,
                                                  boarding_activities=boarding_activities, stats=stats,
                                                  departure_locations=departure_locations)
    if stats["journeys_read"] == 0:
        raise ValueError(f"no journeys (QS records) found in {zip_path}")
    if qb is not None:
        for key in ("qb_records", "qb_parse_failures", "qb_out_of_bounds"):
            stats[key] += 0  # always present in the report
        for key in ("qb_parse_failures", "qb_out_of_bounds"):
            if stats[key] > MAX_BAD_QB_SHARE * stats["qb_records"]:
                raise ValueError(f"{stats[key]} of {stats['qb_records']} QB records counted in "
                                 f"{key}, over the {MAX_BAD_QB_SHARE:.1%} limit in {zip_path}")
        if stats["qb_parse_failures"] or stats["qb_out_of_bounds"]:
            logger.warning("Dropped QB records: %d unparseable, %d outside Great Britain bounds",
                           stats["qb_parse_failures"], stats["qb_out_of_bounds"])
    return locations, stats


def build_bus_highly_serviced(zip_path, stops, date, early=6, late=20, activity_counts=None,
                              reports=None, config=None):
    """Highly serviced bus stops from the national bus CIF zip, joined to the 2011 stops.

    `stops` is the 2011 NaPTAN stops frame (ATCOCode, NaptanCode, Easting, Northing, StopType,
    Status). Only bus stop types with a usable status are kept. Returns (frame, report) with frame
    columns ATCOCode, NaptanCode, Easting, Northing (int32). If `reports` (a list) is given, the
    join nptdr_bus_locations_to_stops is recorded in it, with the minimum from `config`.
    """
    departures = set()
    locations, stats = _stream(zip_path, "BP", date, early, late, activity_counts, None, departures)
    jc.record_join(reports, config, sorted(departures), stops["ATCOCode"], "nptdr_bus_locations_to_stops")
    known = stops.drop_duplicates("ATCOCode").set_index("ATCOCode")
    in_stops = [loc for loc in locations if loc in known.index]
    stats["locations_not_in_stops"] = len(locations) - len(in_stops)
    joined = known.loc[in_stops]
    ok = joined["StopType"].isin(BUS_STOP_TYPES) & (joined["Status"].isna() | joined["Status"].isin(BUS_STATUSES))
    stats["locations_excluded_by_stop_type_or_status"] = int((~ok).sum())
    joined = joined[ok]
    has_xy = joined[["Easting", "Northing"]].notna().all(axis=1)
    stats["dropped_no_coordinates"] = int((~has_xy).sum())
    joined = joined[has_xy].reset_index()
    frame = pd.DataFrame({"ATCOCode": joined["ATCOCode"].astype(str),
                          "NaptanCode": joined["NaptanCode"],
                          "Easting": joined["Easting"].round().astype("int32"),
                          "Northing": joined["Northing"].round().astype("int32")})
    frame = frame[BUS_COLUMNS].sort_values("ATCOCode").reset_index(drop=True)
    stats["stops_output"] = len(frame)
    return frame, dict(stats)


def build_rail_highly_serviced(zip_path, date, early=6, late=20, activity_counts=None,
                               reports=None, config=None):
    """Highly serviced rail stations from the rail CIF zip, coordinates from its QB records.

    tiploc_code and crs_code are both the ATCO code with the leading 9100 removed (the 2011 file
    holds no CRS code). Locations with no QB coordinates are dropped and counted. If `reports` is
    given, the join nptdr_rail_locations_to_qb is recorded in it, with the minimum from `config`.
    """
    qb = {}
    departures = set()
    locations, stats = _stream(zip_path, RAIL_BOARDING_ACTIVITIES, date, early, late, activity_counts, qb,
                               departures)
    jc.record_join(reports, config, sorted(departures), list(qb), "nptdr_rail_locations_to_qb")
    rows = []
    for loc in sorted(locations):
        if loc not in qb:
            stats["dropped_no_coordinates"] += 1
            continue
        code = loc.removeprefix(RAIL_PREFIX)
        rows.append((code, code, qb[loc][0], qb[loc][1]))
    frame = pd.DataFrame(rows, columns=RAIL_COLUMNS)
    frame = frame.astype({"Easting": "int32", "Northing": "int32"})
    stats["stops_output"] = len(frame)
    return frame, dict(stats)
