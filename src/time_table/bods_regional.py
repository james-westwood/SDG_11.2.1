"""Build the bus timetable inputs from the 11 BODS regional GTFS zips (TASK-26).

The national BODS GTFS is cut off at about 6.44 GB (TASK-18), so the regional files are
read one region at a time and merged: trip_id and service_id repeat across regions
(cross-region services), so duplicates are dropped, and a service_id whose calendar rows
differ between regions raises.
"""
# Core modules
import json
import logging
import os
import sys
import tempfile
import time
import zipfile

# Third party modules
import pandas as pd

# Appending to path so that we can import modules from the src folder
current = os.path.dirname(os.path.realpath(__file__))
parent = os.path.dirname(current)
sys.path.append(parent)

# Our modules
import data_ingest as di  # noqa E402
import time_table.time_table_utils as ttu  # noqa E402

logger = logging.getLogger(__name__)

# stop_times.txt size of the truncated national feed (bytes)
TRUNCATION_BYTES = 6_438_256_715
STALE_DAYS = 7

TRIPS_COLUMNS = ["route_id", "service_id", "trip_id"]
CALENDAR_DTYPES = {"service_id": str, "monday": "int64", "tuesday": "int64",
                   "wednesday": "int64", "thursday": "int64", "friday": "int64",
                   "saturday": "int64", "sunday": "int64",
                   "start_date": str, "end_date": str}
CALENDAR_DATES_DTYPES = {"service_id": str, "date": str, "exception_type": "int64"}
STOP_TIMES_KEY = ["trip_id", "stop_id", "departure_time"]


def check_region_zip(path):
    """Raise ValueError if path is not a zip (an invalid region gives a JSON error body)."""
    if zipfile.is_zipfile(path):
        return None
    with open(path, "rb") as fh:
        head = fh.read(200)
    try:
        errors = json.loads(head).get("errors")
    except (ValueError, AttributeError):
        errors = None
    if errors:
        raise ValueError(f"Invalid region: {path} is not a zip, the server said {errors}")
    raise ValueError(f"{path} is not a zip file (starts {head[:60]!r})")


def check_not_truncated(size_bytes, region, cap=TRUNCATION_BYTES, tolerance=0.01):
    """Raise ValueError if a stop_times.txt size is within tolerance of the truncation cap."""
    if size_bytes >= cap * (1 - tolerance):
        raise ValueError(
            f"stop_times.txt for region {region} is {size_bytes} bytes, within "
            f"{tolerance:.0%} of the {cap} byte cut-off of the truncated national feed")
    return None


def merge_trips(frames):
    """Concatenate trips frames, keeping the first row per trip_id.

    Raises ValueError naming the trip_id if a repeated trip_id has a different route_id or
    service_id.
    """
    out = pd.concat([f.astype(str) for f in frames], ignore_index=True)
    distinct = out.drop_duplicates(subset=TRIPS_COLUMNS)
    clash = distinct.loc[distinct["trip_id"].duplicated(keep=False), "trip_id"].unique()
    if len(clash):
        raise ValueError(f"{len(clash)} trip_id(s) repeat with a different route_id or "
                         f"service_id, e.g. {sorted(clash)[:5]}")
    return out.drop_duplicates(subset="trip_id", keep="first").reset_index(drop=True)


def merge_calendars(frames):
    """Concatenate calendars, dropping identical rows; raise if a service_id has differing rows."""
    out = pd.concat([f.astype({"service_id": str}) for f in frames], ignore_index=True)
    out = out.drop_duplicates().reset_index(drop=True)
    clash = out.loc[out["service_id"].duplicated(keep=False), "service_id"].unique()
    if len(clash):
        raise ValueError(f"{len(clash)} service_id(s) have differing calendar rows across "
                         f"regions, e.g. {sorted(clash)[:5]}")
    return out


def merge_calendar_dates(frames):
    """Concatenate calendar_dates, skipping None and dropping duplicates; None if all None."""
    frames = [f for f in frames if f is not None]
    if not frames:
        return None
    out = pd.concat([f.astype({"service_id": str}) for f in frames], ignore_index=True)
    return out.drop_duplicates().reset_index(drop=True)


def merge_stop_times(frames):
    """Concatenate filtered stop_times, dropping duplicates on trip, stop and departure."""
    out = pd.concat(frames, ignore_index=True)
    return out.drop_duplicates(subset=STOP_TIMES_KEY).reset_index(drop=True)


def _zip_path(zip_dir, region):
    return os.path.join(os.fspath(zip_dir), f"{region}.zip")


def download_regions(config, zip_dir):
    """Download each region's zip if missing or older than STALE_DAYS; validate each."""
    os.makedirs(zip_dir, exist_ok=True)
    for region in config["eng_bus_timetable_regions"]:
        path = _zip_path(zip_dir, region)
        if (not os.path.exists(path)
                or time.time() - os.path.getmtime(path) > STALE_DAYS * 86400):
            di.grab_zip(file_nm=region,
                        zip_link=config["eng_bus_timetable_region_url"].format(region=region),
                        zip_path=path)
        check_region_zip(path)


def _read_member(zf, name, dtypes, usecols=None):
    with zf.open(name) as fh:
        return pd.read_csv(fh, dtype=dtypes, usecols=usecols or list(dtypes))


def _has_pickup_type(zf):
    """True if the stop_times.txt header of an open zip has a pickup_type column."""
    with zf.open("stop_times.txt") as fh:
        header = fh.readline().decode("utf-8-sig").strip()
    return "pickup_type" in [c.strip() for c in header.split(",")]


def load_regional_feed(zip_dir, regions, config, date):
    """Read the regional zips one at a time and merge them.

    Returns (trips_df, calendar_df, calendar_dates_df, stop_times_df, seen_trip_ids):
    stop_times_df is filtered to the trips running on date and the hours in config;
    seen_trip_ids are the running trips with any stop_times row.

    Raises ValueError if the date is outside the merged calendar range, no service runs on it,
    a region keeps no stop_times rows, pickup_type is present in some regions only, or fewer than
    config bus_min_running_trips (default 0) trips run.
    """
    trips, calendars, cdates, stop_times = [], [], [], []
    seen = set()
    running_trips, pickup_by_region, rows_by_region = 0, {}, {}
    running_services = set()
    for region in regions:
        path = _zip_path(zip_dir, region)
        if not os.path.exists(path):
            raise FileNotFoundError(f"No zip for region {region}: {path}")
        check_region_zip(path)
        logger.info("Reading region %s", region)
        with zipfile.ZipFile(path) as zf:
            check_not_truncated(zf.getinfo("stop_times.txt").file_size, region,
                                cap=TRUNCATION_BYTES)
            trips_df = _read_member(zf, "trips.txt", {c: str for c in TRIPS_COLUMNS})
            calendar_df = _read_member(zf, "calendar.txt", CALENDAR_DTYPES)
            cd_df = (_read_member(zf, "calendar_dates.txt", CALENDAR_DATES_DTYPES)
                     if "calendar_dates.txt" in zf.namelist() else None)
            running = ttu.bus_services_running_on(calendar_df, cd_df, date)
            running_services |= running
            trip_ids = set(trips_df.loc[trips_df["service_id"].isin(running), "trip_id"])
            pickup_by_region[region] = _has_pickup_type(zf)
            with tempfile.TemporaryDirectory() as tmp:
                extracted = zf.extract("stop_times.txt", tmp)
                st = ttu.read_stop_times_filtered(
                    extracted, trip_ids, config["early_timetable_hour"],
                    config["late_timetable_hour"], seen_trip_ids=seen)
        running_trips += len(trip_ids)
        rows_by_region[region] = len(st)
        logger.info("Region %s: %d running trips, %d stop_times rows kept, has_pickup_type=%s",
                    region, len(trip_ids), len(st), pickup_by_region[region])
        trips.append(trips_df)
        calendars.append(calendar_df)
        cdates.append(cd_df)
        stop_times.append(st)
    calendar = merge_calendars(calendars)
    date_str = date.strftime("%Y%m%d")
    first, last = calendar["start_date"].min(), calendar["end_date"].max()
    if not first <= date_str <= last:
        raise ValueError(f"{date} is outside the calendar range {first} to {last} of the feed")
    if not running_services:
        raise ValueError(f"no services run on {date} in regions {list(regions)}")
    if len(set(pickup_by_region.values())) > 1:
        raise ValueError(f"pickup_type presence differs between regions: {pickup_by_region}")
    empty = [r for r, n in rows_by_region.items() if n == 0]
    if empty:
        raise ValueError(f"no stop_times rows kept for region(s) {empty} on {date}")
    floor = config.get("bus_min_running_trips", 0)
    if running_trips < floor:
        raise ValueError(f"only {running_trips} trips run on {date}, below the floor of {floor} "
                         f"(bus_min_running_trips)")
    return (merge_trips(trips), calendar, merge_calendar_dates(cdates),
            merge_stop_times(stop_times), seen)
