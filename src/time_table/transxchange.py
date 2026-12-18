"""Streaming TransXChange 2.4 reader and Northern Ireland highly serviced stops.

Translink publishes its timetables as TransXChange XML (not GTFS). The files are up to ~150 MB, so
they are read with xml.etree.ElementTree.iterparse and every element is dropped as soon as it has
been used; the whole tree is never held in memory.

Times: the VehicleJourney DepartureTime is the departure from the first stop. For each
JourneyPatternTimingLink the arrival at To is the departure from From plus RunTime. To/WaitTime is
the dwell at the To stop and From/WaitTime the dwell at the From stop before it departs (the first
stop of a journey departs at DepartureTime). A stop counts as a departure when the Activity of the
link leaving it (the To of the last link for the final stop) is pickUp or pickUpAndSetDown; a missing
Activity defaults to pickUpAndSetDown. Times past midnight are not wrapped ('24:10:00').
"""

import argparse
import datetime as dt
import logging
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from typing import Dict, Iterator, List, Optional, Set, Tuple

import numpy as np
import pandas as pd
import yaml

# Allow running as a script (python src/time_table/transxchange.py) like the other timetable modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

from time_table.time_table_utils import highly_serviced_ids  # noqa: E402
import join_coverage as jc  # noqa: E402

logger = logging.getLogger(__name__)

_DURATION = re.compile(
    r"^P(?:(\d+(?:\.\d+)?)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?$")
_COUNTING = ("pickUp", "pickUpAndSetDown")
_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_DAY_GROUPS = {
    "MondayToFriday": range(0, 5),
    "MondayToSaturday": range(0, 6),
    "MondayToSunday": range(0, 7),
    "Weekend": (5, 6),
    "NotSaturday": (0, 1, 2, 3, 4, 6),
    "NotSunday": range(0, 6),
}
_ALL_DAYS = frozenset(range(7))
_BUS_STOP_COL = "PTI_REF_GIS"
_RAIL_PREFIX = "9000"
# NI on the British grid (extrapolated west: Derry is about E 60,000)
_E_RANGE = (20_000, 200_000)
_N_RANGE = (380_000, 620_000)

Departure = Tuple[str, str]


class OperatingPeriodError(ValueError):
    """The date is outside every Service OperatingPeriod in a file."""


def parse_iso_duration(text: str) -> float:
    """Seconds in an ISO 8601 duration such as 'PT1H5M30S', 'PT2M' or 'P0D'."""
    m = _DURATION.match(text.strip())
    if not m or text.strip() in ("P", "PT"):
        raise ValueError(f"not an ISO 8601 duration: {text!r}")
    d, h, mi, s = (float(g) if g else 0.0 for g in m.groups())
    total = d * 86400 + h * 3600 + mi * 60 + s
    return int(total) if total == int(total) else total


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(elem: ET.Element, name: str) -> Optional[ET.Element]:
    for c in elem:
        if _local(c.tag) == name:
            return c
    return None


def _text(elem: Optional[ET.Element], name: str) -> Optional[str]:
    c = _child(elem, name) if elem is not None else None
    return c.text.strip() if c is not None and c.text and c.text.strip() else None


def _date(text: str) -> dt.date:
    return dt.date.fromisoformat(text[:10])


def _ranges(elem: Optional[ET.Element]) -> List[Tuple[dt.date, dt.date]]:
    """(start, end) of each DateRange under a DaysOf(Non)Operation element."""
    out = []
    if elem is None:
        return out
    for r in elem:
        if _local(r.tag) != "DateRange":
            continue
        start, end = _text(r, "StartDate"), _text(r, "EndDate")
        if start:
            out.append((_date(start), _date(end) if end else dt.date.max))
    return out


def _so_refs(prof: ET.Element, kind: str) -> List[Tuple[str, str]]:
    """(Holidays|WorkingDays, ServicedOrganisationRef) pairs of ServicedOrganisationDayType/kind."""
    out = []
    for sodt in prof:
        if _local(sodt.tag) != "ServicedOrganisationDayType":
            continue
        for k in sodt:
            if _local(k.tag) != kind:
                continue
            for which in k:
                for ref in which:
                    if _local(ref.tag) == "ServicedOrganisationRef" and ref.text:
                        out.append((_local(which.tag), ref.text.strip()))
    return out


def _parse_profile(prof: ET.Element) -> tuple:
    """(weekdays, operation ranges, non-operation ranges, SO operation, SO non-operation)."""
    days = _ALL_DAYS
    regular = _child(prof, "RegularDayType")
    dow = _child(regular, "DaysOfWeek") if regular is not None else None
    if dow is not None:
        picked: Set[int] = set()
        for d in dow:
            name = _local(d.tag)
            if name in _DAY_GROUPS:
                picked.update(_DAY_GROUPS[name])
            elif name in _WEEKDAYS:
                picked.add(_WEEKDAYS.index(name))
            # HolidaysOnly (and anything else) adds no ordinary weekday
        days = frozenset(picked)
    elif regular is not None and _child(regular, "HolidaysOnly") is not None:
        days = frozenset()
    special = _child(prof, "SpecialDaysOperation")
    return (days,
            _ranges(_child(special, "DaysOfOperation")) if special is not None else [],
            _ranges(_child(special, "DaysOfNonOperation")) if special is not None else [],
            _so_refs(prof, "DaysOfOperation"), _so_refs(prof, "DaysOfNonOperation"))


def _in_org(orgs: dict, which: str, ref: str, date: dt.date) -> bool:
    """Whether date is inside the organisation's Holidays or WorkingDays ranges."""
    if ref not in orgs:
        raise ValueError(f"ServicedOrganisationRef {ref!r} is not defined in ServicedOrganisations")
    return any(a <= date <= b for a, b in orgs[ref].get(which, []))


def _runs_on(profile: tuple, date: dt.date, orgs: dict) -> bool:
    days, operation, non_operation, so_op, so_non_op = profile
    if any(a <= date <= b for a, b in non_operation):
        return False
    if any(_in_org(orgs, w, r, date) for w, r in so_non_op):
        return False
    if any(a <= date <= b for a, b in operation):
        return True
    if so_op and not any(_in_org(orgs, w, r, date) for w, r in so_op):
        return False
    return date.weekday() in days


def _counts(elem: ET.Element) -> bool:
    return (_text(elem, "Activity") or "pickUpAndSetDown") in _COUNTING


def _wait(elem: ET.Element) -> float:
    w = _text(elem, "WaitTime")
    return parse_iso_duration(w) if w else 0


def _parse_section(sec: ET.Element) -> list:
    """Links as (from_ref, from_counts, from_wait, run, to_ref, to_counts, to_wait)."""
    links = []
    for link in sec:
        if _local(link.tag) != "JourneyPatternTimingLink":
            continue
        frm, to = _child(link, "From"), _child(link, "To")
        run = _text(link, "RunTime")
        links.append((_text(frm, "StopPointRef"), _counts(frm), _wait(frm),
                      parse_iso_duration(run) if run else 0,
                      _text(to, "StopPointRef"), _counts(to), _wait(to)))
    return links


def _offsets(links: list) -> List[Tuple[str, float]]:
    """(stop, seconds after the journey's first departure) of every counting call."""
    out, cur, prev_wait = [], 0, 0
    for i, (f_ref, f_counts, f_wait, run, t_ref, t_counts, t_wait) in enumerate(links):
        if i:
            # The dwell at a shared stop may be given as To/WaitTime of the link before and as
            # From/WaitTime of this one: it is one dwell, so count the larger once
            cur += max(prev_wait, f_wait)
        if f_counts:
            out.append((f_ref, cur))
        cur += run
        prev_wait = t_wait
    cur += prev_wait
    if links and links[-1][5]:
        out.append((links[-1][4], cur))
    return out


def _hms(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _seconds(hms: str) -> int:
    h, m, s = (hms.split(":") + ["0", "0"])[:3]
    return int(h) * 3600 + int(m) * 60 + int(float(s))


def _parse(xml_path, date: dt.date, stop_locations: Optional[dict] = None,
           stats: Optional[dict] = None) -> Iterator[Departure]:
    """Stream (stop_ref, 'HH:MM:SS') for every counting call of journeys running on date.

    If given, stop_locations is filled with {AtcoCode: (lon, lat)} from the file's StopPoints and
    stats with 'journeys' (running), 'departures', 'skipped_service' (VehicleJourneys with an
    unknown ServiceRef), 'skipped_pattern' (unknown JourneyPatternRef) and 'missing_sections'
    (JourneyPatternSectionRefs used by a running journey but not defined in the file).
    """
    sections: Dict[str, list] = {}
    patterns: Dict[str, List[str]] = {}        # JourneyPattern id -> section ids
    pattern_offsets: Dict[str, list] = {}
    orgs: Dict[str, dict] = {}                 # OrganisationCode -> {Holidays|WorkingDays: ranges}
    services: Dict[str, Tuple[bool, tuple]] = {}   # code -> (period covers date, profile)
    periods: List[str] = []
    in_any_period = False
    checked = False
    stack: List[ET.Element] = []
    n_journeys = n_departures = n_skip_svc = n_skip_pat = 0
    missing_sections: Set[str] = set()

    def check_period() -> None:
        nonlocal checked
        checked = True
        if services and not in_any_period:
            raise OperatingPeriodError(
                f"{date.isoformat()} is outside every Service OperatingPeriod in "
                f"{xml_path}: {'; '.join(periods)}")

    for event, elem in ET.iterparse(xml_path, events=("start", "end")):
        if event == "start":
            stack.append(elem)
            continue
        stack.pop()
        name = _local(elem.tag)
        parent = stack[-1] if stack else None
        if name == "StopPoint":
            if stop_locations is not None:
                code, loc = _text(elem, "AtcoCode"), None
                for e in elem.iter():
                    if _local(e.tag) == "Location":
                        loc = e
                        break
                lon, lat = _text(loc, "Longitude"), _text(loc, "Latitude")
                if code and lon and lat:
                    stop_locations[code] = (float(lon), float(lat))
        elif name == "ServicedOrganisation":
            code = _text(elem, "OrganisationCode")
            if code:
                orgs[code] = {_local(c.tag): _ranges(c) for c in elem
                              if _local(c.tag) in ("Holidays", "WorkingDays")}
        elif name == "JourneyPatternSection":
            sections[elem.get("id")] = _parse_section(elem)
        elif name == "Service":
            code = _text(elem, "ServiceCode")
            period = _child(elem, "OperatingPeriod")
            start, end = _text(period, "StartDate"), _text(period, "EndDate")
            lo = _date(start) if start else dt.date.min
            hi = _date(end) if end else dt.date.max
            periods.append(f"{code} {start} to {end or 'open'}")
            covers = lo <= date <= hi
            in_any_period = in_any_period or covers
            prof = _child(elem, "OperatingProfile")
            services[code] = (covers, _parse_profile(prof) if prof is not None
                              else (_ALL_DAYS, [], [], [], []))
            for std in elem.iter():
                if _local(std.tag) == "JourneyPattern":
                    patterns[std.get("id")] = [
                        (r.text or "").strip() for r in std
                        if _local(r.tag) == "JourneyPatternSectionRefs"]
        elif name == "Services":
            check_period()
        elif name == "VehicleJourney":
            if not checked:
                check_period()
            svc = services.get(_text(elem, "ServiceRef"))
            pat, dep = _text(elem, "JourneyPatternRef"), _text(elem, "DepartureTime")
            if svc is None:
                n_skip_svc += 1
            elif pat not in patterns:
                n_skip_pat += 1
            if svc is not None and svc[0] and pat in patterns and dep:
                own = _child(elem, "OperatingProfile")
                profile = _parse_profile(own) if own is not None else svc[1]
                if _runs_on(profile, date, orgs):
                    if pat not in pattern_offsets:
                        links = []
                        for sid in patterns[pat]:
                            if sid not in sections:
                                missing_sections.add(sid)
                            links.extend(sections.get(sid, []))
                        pattern_offsets[pat] = _offsets(links)
                    shift = _text(elem, "DepartureDayShift")
                    base = _seconds(dep) + (86400 * int(shift) if shift else 0)
                    n_journeys += 1
                    for stop, off in pattern_offsets[pat]:
                        n_departures += 1
                        yield stop, _hms(base + off)
        else:
            continue
        # drop the element and detach it so the parent does not accumulate empty children
        elem.clear()
        if parent is not None and name in ("StopPoint", "JourneyPatternSection", "Service",
                                           "ServicedOrganisation",
                                           "VehicleJourney"):
            parent.remove(elem)
    if not checked:
        check_period()
    if stats is not None:
        stats["journeys"] = n_journeys
        stats["departures"] = n_departures
        stats["skipped_service"] = n_skip_svc
        stats["skipped_pattern"] = n_skip_pat
        stats["missing_sections"] = missing_sections


def iter_departures(xml_path, date: dt.date) -> Iterator[Departure]:
    """Stream (stop_ref, 'HH:MM:SS') departures of every journey running on date.

    Raises:
        OperatingPeriodError: if date is outside every Service OperatingPeriod in the file.
    """
    yield from _parse(xml_path, date)


def ni_highly_serviced_stops(xml_paths, date: dt.date, bus_stops_df: pd.DataFrame,
                             config: dict, reports: Optional[list] = None,
                             join_name: str = "ni_bus_stop_locations",
                             rail: bool = False) -> pd.DataFrame:
    """Stops with a departure in every hour of the window, pooled over all the files.

    Every stop ref uses the Location (WGS84) of the files' own StopPoint; a bus ref with no such
    Location falls back to bus_stops_df PTI_REF_GIS (Latitude/Longitude WGS84). Refs with no
    location anywhere are logged (WARNING, count and examples) and left out. Locations are
    converted to EPSG:27700. If reports is a list, the join join_name (refs with departures on the
    date that have a location: the rail refs, starting '9000', if rail, else the others) is
    recorded in it, with the minimum from config['join_coverage'].

    Guards: VehicleJourneys skipped for an unknown ServiceRef or JourneyPatternRef, and missing
    JourneyPatternSections, are counted and logged (WARNING).

    Returns:
        pd.DataFrame: columns ATCOCode, Easting, Northing.

    Raises:
        OperatingPeriodError: if date is outside every Service OperatingPeriod in a file.
        ValueError: if a file has no running journeys on the date, if the share of highly serviced
            refs with no location exceeds config['max_unlocated'] (a fraction, default 0.005), or
            if a converted coordinate is outside the NI bounds.
    """
    from pyproj import Transformer

    early, late = int(config["early_timetable_hour"]), int(config["late_timetable_hour"])
    seen: Set[Tuple[str, int]] = set()      # only (stop, hour) matters for the hourly rule
    all_refs: Set[str] = set()              # every stop with a departure on the date
    locations: Dict[str, Tuple[float, float]] = {}
    skipped_svc = skipped_pat = 0
    missing_sections: Set[str] = set()
    for path in xml_paths:
        stats: dict = {}
        for stop, t in _parse(path, date, locations, stats):
            h = int(t[:2])
            all_refs.add(stop)
            if early <= h < late:
                seen.add((stop, h))
        logger.info("%s on %s: %d running journeys, %d departures",
                    path, date, stats["journeys"], stats["departures"])
        if stats["journeys"] == 0:
            raise ValueError(f"{path} has 0 running journeys on {date}: wrong date or a broken "
                             f"file")
        skipped_svc += stats["skipped_service"]
        skipped_pat += stats["skipped_pattern"]
        missing_sections |= stats["missing_sections"]
    if skipped_svc:
        logger.warning("%d VehicleJourneys skipped: unknown ServiceRef", skipped_svc)
    if skipped_pat:
        logger.warning("%d VehicleJourneys skipped: unknown JourneyPatternRef", skipped_pat)
    if missing_sections:
        logger.warning("%d JourneyPatternSectionRef ids are used by running journeys but not "
                       "defined, e.g. %s", len(missing_sections), sorted(missing_sections)[:10])
    deps = pd.DataFrame({"stop_id": [s for s, _ in seen],
                         "departure_time": [f"{h:02d}:00:00" for _, h in seen]},
                        columns=["stop_id", "departure_time"])
    ids = highly_serviced_ids(deps, "stop_id", early, late)

    bus = bus_stops_df.assign(_ref=bus_stops_df[_BUS_STOP_COL].astype(str).str.strip())
    bus = bus.drop_duplicates("_ref").set_index("_ref")
    csv_locations: Dict[str, Tuple[float, float]] = {}
    for ref, lon, lat in zip(bus.index, bus["Longitude"], bus["Latitude"]):
        if pd.notna(lon) and pd.notna(lat):
            csv_locations[ref] = (float(lon), float(lat))

    def locate(ref: str) -> Optional[Tuple[float, float]]:
        return locations.get(ref) or csv_locations.get(ref)

    rows, missing = [], []
    n_txc = n_csv = 0
    for ref in sorted(ids):
        loc = locate(ref)
        if loc is None:
            missing.append(ref)
            continue
        if ref in locations:
            n_txc += 1
        else:
            n_csv += 1
        rows.append((ref, *loc))
    logger.info("%d highly serviced stops located: %d from the TXC StopPoints, %d from the CSV",
                len(rows), n_txc, n_csv)
    if missing:
        logger.warning("%d highly serviced stop refs have no location in the TXC or the CSV and "
                       "are dropped, e.g. %s", len(missing), missing[:10])
    if reports is not None:
        refs = sorted(r for r in all_refs if r.startswith(_RAIL_PREFIX) == rail)
        jc.record_join(reports, config, refs, [r for r in refs if locate(r) is not None],
                       join_name)
    max_unlocated = float(config.get("max_unlocated", 0.005))
    if ids and len(missing) / len(ids) > max_unlocated:
        raise ValueError(f"{len(missing)} of {len(ids)} highly serviced stop refs have no "
                         f"location (unlocated share above max_unlocated={max_unlocated}), "
                         f"e.g. {missing[:10]}")
    out = pd.DataFrame(rows, columns=["ATCOCode", "lon", "lat"])
    tr = Transformer.from_crs(4326, 27700, always_xy=True)
    east, north = tr.transform(out["lon"].to_numpy(), out["lat"].to_numpy())
    east, north = np.asarray(east, dtype=float), np.asarray(north, dtype=float)
    ok = (np.isfinite(east) & np.isfinite(north)
          & (east >= _E_RANGE[0]) & (east <= _E_RANGE[1])
          & (north >= _N_RANGE[0]) & (north <= _N_RANGE[1]))
    if not ok.all():
        bad = out.loc[~ok, "ATCOCode"].tolist()
        raise ValueError(f"{len(bad)} stops are outside the NI bounds (Easting {_E_RANGE}, "
                         f"Northing {_N_RANGE}), e.g. {bad[:10]}")
    return pd.DataFrame({"ATCOCode": out["ATCOCode"], "Easting": east, "Northing": north})


def build_ni_outputs(config: dict, bus_paths, rail_paths,
                     bus_stops_df: pd.DataFrame,
                     reports: Optional[list] = None) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """(bus, rail) highly serviced stops: bus on timetable_date, rail on ni_rail_timetable_date.

    The NIR file's OperatingPeriod ends before the shared timetable_date, hence the override.
    reports records the bus join 'ni_bus_stop_locations' (rail refs are not part of it) and the
    rail join 'ni_rail_stop_locations'.

    Raises:
        ValueError: if the rail frame is empty (and see ni_highly_serviced_stops).
    """
    bus_date = _date(str(config["timetable_date"]))
    rail_date = _date(str(config["ni_rail_timetable_date"]))
    extra = {} if reports is None else {"reports": reports}
    bus = ni_highly_serviced_stops(bus_paths, bus_date, bus_stops_df, config, **extra)
    rail_extra = {} if reports is None else dict(extra, join_name="ni_rail_stop_locations",
                                                 rail=True)
    rail = ni_highly_serviced_stops(rail_paths, rail_date, bus_stops_df, config, **rail_extra)
    if rail.empty:
        raise ValueError(f"no highly serviced rail stops on {rail_date}: wrong date or a broken "
                         f"rail file")
    return bus, rail


def _find_xml(ni_dir: str) -> Tuple[List[str], List[str]]:
    """(bus, rail) XML paths under ni_dir/xml/<zip stem>/, extracted from the ni_dir/raw zips.

    A zip whose name starts 'nir-' is the rail file; every other zip is bus. Every zip is
    extracted afresh, overwriting, so a new download never reuses a stale or same-named file.
    """
    xml_dir = os.path.join(ni_dir, "xml")
    raw_dir = os.path.join(ni_dir, "raw")
    bus, rail = [], []
    for zname in sorted(os.listdir(raw_dir)) if os.path.isdir(raw_dir) else []:
        if not zname.endswith(".zip"):
            continue
        dest_dir = os.path.join(xml_dir, zname[:-len(".zip")])
        with zipfile.ZipFile(os.path.join(raw_dir, zname)) as z:
            for member in z.namelist():
                if not member.lower().endswith(".xml"):
                    continue
                dest = os.path.join(dest_dir, os.path.basename(member))
                os.makedirs(dest_dir, exist_ok=True)
                logger.info("extracting %s from %s", member, zname)
                with z.open(member) as src, open(dest, "wb") as out:
                    out.write(src.read())
                (rail if zname.lower().startswith("nir-") else bus).append(dest)
    return sorted(bus), sorted(rail)


def main(argv=None) -> int:
    """Write ni_bus_highly_serviced_stops.feather and ni_train_highly_serviced_stops.feather."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=os.path.join(os.getcwd(), "config.yaml"))
    ap.add_argument("--ni-dir", default=os.path.join(os.getcwd(), "data", "ni_timetable"))
    ap.add_argument("--bus-stops", default=os.path.join(os.getcwd(), "data", "stops", "NI",
                                                         "bus_stops_ni.csv"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with open(args.config, encoding="utf-8") as yamlfile:
        config = yaml.safe_load(yamlfile)
    bus_paths, rail_paths = _find_xml(args.ni_dir)
    if not bus_paths or not rail_paths:
        raise FileNotFoundError(f"need bus and rail TransXChange zips or XML under {args.ni_dir}")
    bus_stops = pd.read_csv(args.bus_stops, encoding="cp1252",
                            dtype={_BUS_STOP_COL: str})
    reports: list = []
    try:
        bus, rail = build_ni_outputs(config, bus_paths, rail_paths, bus_stops, reports)
    finally:
        # Written even when the check fails, so the shortfall can be inspected
        if reports:
            jc.write_reports(
                reports, os.path.join(config["data_output"], "join_coverage.csv"),
                {"timetable_date": config.get("timetable_date", ""),
                 "input_files": {"ni_bus_stop_locations": list(bus_paths) + [args.bus_stops],
                                 "ni_rail_stop_locations": list(rail_paths) + [args.bus_stops]}})
    for name, df in (("ni_bus_highly_serviced_stops", bus), ("ni_train_highly_serviced_stops", rail)):
        out = os.path.join(args.ni_dir, f"{name}.feather")
        df.reset_index(drop=True).to_feather(out)
        logger.info("wrote %s (%d stops)", out, len(df))
    return 0


if __name__ == "__main__":
    sys.exit(main())
