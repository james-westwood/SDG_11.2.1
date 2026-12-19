"""All functions realted to the bus and train timetable data."""

import csv
import datetime
import logging
import pandas as pd
from typing import Callable, List, Optional, Set, Tuple

import join_coverage as jc

# Create logger
logger = logging.getLogger(__name__)


def filter_stops(stops_df: pd.DataFrame) -> pd.DataFrame:
    """Filters the stops dataframe based on two things:

    | 1) Status column. We want to keep stops which are active, pending or new.
    | 2) StopType want only to include bus and rail stops.

    Args:
        stops_df (pd.DataFrame): the dataframe to filter.

    Returns:
        pd.DataFrame: Filtered_stops which meet the criteria
            of keeping based on status/stoptype columns.
    """
    # stop_types we would like to keep within the dataframe
    stop_types = ["RSE", "RLY", "RPL", "TMU", "MET", "PLT",
                  "BCE", "BST", "BCQ", "BCS", "BCT"]

    # Filter the stops based on the status column (active, pending, new and
    # None)
    filtered_stops = stops_df[stops_df["Status"].isna() |
                              stops_df["Status"].isin(["active", "pending", "new"])]

    # Filter the stops based on the stop types (bus and rail)
    boolean_stops_type = filtered_stops["StopType"].isin(stop_types)
    filter_stops = filtered_stops[boolean_stops_type]

    return filter_stops


def add_stop_capacity_type(stops_df: pd.DataFrame) -> pd.DataFrame:
    """Adds capacity_type column.

    Column is defined with the following dictionary using the StopType
    Bus stops and trams (TMU, MET, PLT) are low capacity (500 m), train
    stations are high capacity (1000 m). Trams are low capacity as the UN
    metadata lists "buses, trams, and Bus Rapid Transit" as low capacity
    (user decision, 2026-12-19; before that trams were treated as high capacity).

    Args:
        stops_df (pd.DataFrame): The dataframe to add the column to.

    Returns:
        pd.DataFrame: dataframe with new capacity_type column.
    """
    # Create a dictionary to map the StopType to capacity level
    capacity_map = {"RSE": "high",
                    "RLY": "high",
                    "RPL": "high",
                    "TMU": "low",
                    "MET": "low",
                    "PLT": "low",
                    "BCE": "low",
                    "BST": "low",
                    "BCQ": "low",
                    "BCS": "low",
                    "BCT": "low"}

    # Add the capacity_type column to the stops dataframe
    stops_df["capacity_type"] = stops_df["StopType"].map(capacity_map)

    return stops_df


def filter_timetable_by_day(timetable_df: pd.DataFrame,
                            day: str) -> pd.DataFrame:
    """Extract serviced stops based on specific day of the week.

    The day is selected from the available days in the date range present in
      timetable data.

    1) identifies which days dates in the entire date range
    2) counts days of each type to get the maximum position order
    3) validates user's choice for `day` - provides useful errors
    4) creates ord value that is half of maximum position order to ensure
    as many services get included as possible.
    4) selects a date based on the day and ord parameters
    5) filters the dataframe to that date

    Args:
        timetable_df (pandas dataframe): df to filter
        day (str) : day of the week in title case, e.g. "Wednesday"

    Returns:
        pd.DataFrame: filtered pandas dataframe
    """
    # Measure the dataframe
    original_rows = timetable_df.shape[0]

    # Count the services
    orig_service_count = timetable_df.service_id.unique().shape[0]

    # Get the minimum date range
    earliest_start_date = timetable_df.start_date.min()
    latest_end_date = timetable_df.end_date.max()

    # Identify days in the range and count them
    date_range = pd.date_range(earliest_start_date, latest_end_date)
    date_day_couplings_df = pd.DataFrame({"date": date_range,
                                          "day_name": date_range.day_name()})
    days_counted = date_day_couplings_df.day_name.value_counts()
    days_counted_dict = days_counted.to_dict()

    # Validate user choices
    if day not in days_counted_dict.keys():
        raise KeyError(
            """The day chosen in not available.
            Should be a weekday in title case.""")
    # Get the maximum position order (ordinal)
    max_ord = days_counted_dict[day]
    ord = round(max_ord / 2)

    # Filter all the dates down the to the day needed
    day_filtered_dates = (date_day_couplings_df
                          [date_day_couplings_df.day_name == day])

    # Get date of the nth (ord) day
    nth = ord - 1
    date_of_day_entered = day_filtered_dates.iloc[nth].date

    # Filter the timetable_df by date range
    timetable_df = timetable_df[(timetable_df['start_date']
                                 <= date_of_day_entered) &
                                (timetable_df['end_date']
                                 >= date_of_day_entered)]

    # Then filter to day of interest
    timetable_df = timetable_df[timetable_df[day.lower()] == 1]

    # Filter the timetable_df by date range
    timetable_df = timetable_df[(timetable_df['start_date']
                                 <= date_of_day_entered) &
                                (timetable_df['end_date']
                                 >= date_of_day_entered)]

    # Then filter to day of interest
    timetable_df = timetable_df[timetable_df[day.lower()] == 1]

    # Print date being used (consider logging instead)
    day_date = date_of_day_entered.date()
    logger.info(f"The date of {day} number {ord} is {day_date}")

    # Print how many rows have been dropped (consider logging instead)
    logger.info(
        f"Selecting only services covering {day_date} reduced records"
        f"by {original_rows-timetable_df.shape[0]} rows"
    )

    # Print how many services are in the analysis and how many were dropped
    service_count = timetable_df.service_id.unique().shape[0]
    dropped_services = orig_service_count - service_count
    logger.info(f"There are {service_count} services in the analysis")
    logger.info(f"Filtering by day has reduced services by {dropped_services}")

    return timetable_df


def extract_msn_data(msn_file: str) -> List[List]:
    """Extract data from the msn file.

    Args:
        msn_file (msn): A text file containing the msn data.

    Returns:
        list: A list of lists containing the msn data.
    """

    # Store msn data
    msn_data_lst = []

    with open(msn_file, 'r') as msn_data:
        # Skip header
        next(msn_data)
        for line in msn_data:
            # Only interested in rows starting with A.
            # Rows starting with L display aliases of station names
            # Stripping the values because some are padded out with blank
            # spaces as part of the file format.
            # Coordinate data provided is actually the grid reference
            # but without the 100km square (two letters at the start) so
            # very difficult to extract coordinates. Hence, will add in
            # coordinate data from an external source.
            # NB tiploc_code is unique, but crs_code isnt.
            if line.startswith('A'):
                station_name = line[5:31].strip()
                tiploc_code = line[36:43].strip()
                crs_code = line[49:52].strip()

                msn_data_lst.append([station_name,
                                     tiploc_code,
                                     crs_code])
    return msn_data_lst


# STP indicator precedence: lower wins (C cancels, O overlays, N is new, P is
# the permanent schedule).
STP_PRECEDENCE = {"C": 0, "O": 1, "N": 2, "P": 3}


def extract_mca(mca_file: str,
                target_date: datetime.date,
                stop_filter: Optional[Callable[[str, str], bool]] = None
                ) -> Tuple[List[List], List[List]]:
    """Extract data from the mca file for the schedules valid on one date.

    The logic for this extraction is as follows:
        Each new journey starts with "BS". Within this journey we have
        * multiple stops
        * LO is origin
        * LI are inbetween stops
        * LT is terminating stop
        * Then a new journey starts with BS again
        Within each journey are a few more lines that we can ignore e.g.
        * BX = extra details of the journey
        * CR = changes en route. Doesnt contain any arrival / departure times.

    A schedule is kept only if its start date <= target_date <= end date and
    the day bit for the weekday of target_date is set. The STP indicator
    (BS record column 80, 0-based index 79: P permanent, O overlay, N new,
    C cancellation) is
    recorded so that resolve_stp_schedules can apply the precedence per UID.
    Calls are only read for kept schedules (cancellations have none).

    Args:
        mca_file (str): path to the CIF MCA file, read line by line.
        target_date (datetime.date): the date being timetabled.
        stop_filter (callable, optional): called with (activity_type,
            departure_time) for every stop record; records for which it
            returns False are not kept. Keeps memory down on the full file.

    Returns:
        schedules (list): [schedule_id, uid, stp_indicator] for every
            schedule valid on the date. schedule_id includes the STP
            indicator (uid + stp + start + end + days).
        stops (list): [schedule_id, departure_time, tiploc_code,
            activity_type] for the calls of those schedules.
    """
    date_str = target_date.strftime("%y%m%d")
    day_idx = 21 + target_date.weekday()

    # Create a flag that specifies when we are inside a wanted journey
    journey = False

    # Store schedule information
    schedules = []
    # Store stop information
    stops = []

    with open(mca_file, 'r') as mca_data:
        # Skip the header
        next(mca_data)
        for line in mca_data:
            # A schedule is started by a record beginning with BS.
            # Other entries exist but are not needed for our purpose.
            # Schedules are then further broken down by transaction type
            # (N - new, R - revised, D - delete)
            # Ignore any that are transaction type delete.
            if line[0:2] == 'BS':
                journey = False
                if line[2] not in ('N', 'R'):
                    continue

                # Dates (yymmdd) and day bits: only schedules in force on the
                # target date matter.
                start_date = line[9:15]
                end_date = line[15:21]
                if not (start_date <= date_str <= end_date
                        and line[day_idx:day_idx + 1] == '1'):
                    continue

                uid = line[3:9]
                stp = line[79:80]

                # ID in dataset is not actually unique as same train has
                # several schedules with different dates, calendars and STP
                # indicators. Create ID from these variables.
                schedule_id = uid + stp + line[9:28]
                schedules.append([schedule_id, uid, stp])

                # Cancellations carry no calls
                journey = stp != 'C'

                # Skip as this is all we need to do for an entry starting
                # with BS
                continue

        # If we have found a wanted journey, go through the lines that are
        # part of this jounrey and give them the schedule id.

        # Journeys split into origin (LO), stops (LI) and terminus (LT)
        # CR (changes en route) and BX (extra schedule details) can be
        # ignored as not relevant to our purpose.

        # If station has a departure time extract time, tiploc_code and
        # activity type.

        # NB times can end on a H sometimes which indicates a half minute
        # Rather than rounding up and down, just ignoring this for the moment
        # and taking only first four characters (hh:mm)

            if journey:
                if line[0:2] == 'LO':
                    departure_time = line[10:14].strip()
                    tiploc_code = line[2:9].strip()
                    activity_type = line[29:41].strip()

                elif line[0:2] == 'LI':
                    departure_time = line[15:19].strip()
                    tiploc_code = line[2:9].strip()
                    activity_type = line[42:54].strip()

                elif line[0:2] == 'LT':
                    departure_time = line[15:19].strip()
                    tiploc_code = line[2:9].strip()
                    activity_type = line[25:37].strip()

                # As we know that LT signifies the last stop in a journey
                # and we have extracted everything we need we now switch the
                # flag off
                    journey = False
                else:
                    # Skipping BR and CX
                    continue

                if stop_filter is not None and not stop_filter(
                        activity_type, departure_time):
                    continue

                # Store data to be added to dataframe
                stops.append([schedule_id,
                              departure_time,
                              tiploc_code,
                              activity_type])
    return schedules, stops


def resolve_stp_schedules(schedules_df: pd.DataFrame) -> pd.DataFrame:
    """Apply STP precedence per UID to schedules all valid on one date.

    If any schedule for a UID is C (cancellation), every schedule with that
    UID is removed. Otherwise the lowest-ranked of O, N and P wins (O over
    N over P), and only the schedules with that STP indicator count.

    Args:
        schedules_df (pd.DataFrame): schedule_id, uid, stp.

    Returns:
        pd.DataFrame: the schedules whose calls count on the date.
    """
    rank = schedules_df["stp"].map(STP_PRECEDENCE)
    best = rank.groupby(schedules_df["uid"]).transform("min")
    winners = schedules_df[(rank == best) & (best != STP_PRECEDENCE["C"])]
    return winners.drop_duplicates(subset=["schedule_id"])


# ---------------------------------------------------------------------------
# Highly serviced stops
# ---------------------------------------------------------------------------

# CIF activity codes (2 characters each) on which a train picks up passengers:
# T = stops to take up and set down (LI), TB = train begins (LO origin),
# U = stops to take up only. TF (train finishes, LT) and D (set down only)
# are arrivals, not departures.
DEPARTURE_ACTIVITY_CODES = frozenset({"T", "TB", "U"})


def activity_codes(activity_field: str) -> List[str]:
    """Split a CIF activity field into its 2-character codes.

    Args:
        activity_field (str): e.g. "T D" (T then D) or "TB".

    Returns:
        list: the codes with padding removed, blanks omitted.
    """
    field = activity_field or ""
    codes = (field[i:i + 2].strip() for i in range(0, len(field), 2))
    return [code for code in codes if code]


def is_train_departure(activity_field: str) -> bool:
    """True if a stop record picks up passengers (activity T, TB or U)."""
    return not DEPARTURE_ACTIVITY_CODES.isdisjoint(activity_codes(activity_field))


def highly_serviced_ids(departures_df: pd.DataFrame, id_col: str,
                        early_hour: int, late_hour: int) -> Set:
    """Ids with at least one departure in every hour of range(early, late).

    An hour with no departure for any id counts as missing for every id (a
    pivot table would silently lose that column).

    Args:
        departures_df (pd.DataFrame): id_col and departure_time ("HH:MM:SS"
            or "HHMM").
        id_col (str): column identifying the stop.
        early_hour (int): first hour of the window.
        late_hour (int): end of the window (exclusive).

    Returns:
        set: the highly serviced ids.
    """
    hours = pd.to_numeric(departures_df["departure_time"].astype(str).str.slice(0, 2),
                          errors="coerce")
    window = hours.between(early_hour, late_hour - 1)
    pairs = (pd.DataFrame({id_col: departures_df[id_col].astype(object)[window],
                           "hour": hours[window].astype(int)})
             .drop_duplicates())
    needed = late_hour - early_hour
    counts = pairs.groupby(id_col, observed=True)["hour"].nunique()
    return set(counts[counts == needed].index)


def get_timetable_date(config: dict) -> datetime.date:
    """The single date the hourly test runs on (config["timetable_date"]).

    The weekday is derived from the date. If config["timetable_day"] is also
    set and names a different weekday, that is an error.

    Raises:
        ValueError: if timetable_date is missing or disagrees with
            timetable_day.
    """
    raw = config.get("timetable_date")
    if raw is None:
        raise ValueError("config timetable_date (YYYY-MM-DD) is required")
    date = raw if isinstance(raw, datetime.date) else datetime.date.fromisoformat(str(raw))
    day = config.get("timetable_day")
    if day and date.strftime("%A").lower() != str(day).lower():
        raise ValueError(
            f"timetable_date {date.isoformat()} is a {date.strftime('%A')}, "
            f"but timetable_day is {day!r}")
    return date


def read_stop_times_filtered(path: str, trip_ids, early_hour: int, late_hour: int,
                             chunksize: int = 1_000_000,
                             seen_trip_ids: Optional[Set[str]] = None) -> pd.DataFrame:
    """Stream a GTFS stop_times.txt keeping only the rows needed.

    The full file can be several GB, so it is read in chunks and each chunk
    is filtered before the next is read.

    Only boardable calls are kept: if the file has a pickup_type column, rows
    must have pickup_type '0' or be empty (GTFS 1, 2 and 3 are set-down only
    or not offered, so they are dropped). Without the column every row is kept.

    Args:
        path (str): path to stop_times.txt.
        trip_ids (collection): trip_ids to keep.
        early_hour (int): first hour of the window.
        late_hour (int): end of the window (exclusive).
        chunksize (int): rows per chunk.
        seen_trip_ids (set, optional): filled with the trip_ids (of ``trip_ids``) that have any
            row in the file, before the hour filter. Used by the join coverage check.

    Returns:
        pd.DataFrame: trip_id, stop_id, departure_time (strings, file order)
            for boardable rows of those trips departing within range(early, late).
            Rows with no departure time are dropped.
    """
    columns = ["trip_id", "stop_id", "departure_time"]
    # Read just the header line, to see whether pickup_type is present
    with open(path, encoding="utf-8", newline="") as fh:
        has_pickup_type = "pickup_type" in next(csv.reader(fh))
    usecols = columns + ["pickup_type"] if has_pickup_type else columns
    wanted = set(trip_ids)
    kept = []
    for chunk in pd.read_csv(path, usecols=usecols, dtype=str, chunksize=chunksize):
        # Hours can exceed 23 (after midnight); the window excludes them
        hours = pd.to_numeric(chunk["departure_time"].fillna("").astype(str).str.split(":").str[0],
                              errors="coerce")
        in_wanted = chunk["trip_id"].isin(wanted)
        if seen_trip_ids is not None:
            seen_trip_ids.update(chunk.loc[in_wanted, "trip_id"].unique())
        keep = in_wanted & hours.between(early_hour, late_hour - 1)
        if has_pickup_type:
            keep &= chunk["pickup_type"].isna() | (chunk["pickup_type"] == "0")
        if keep.any():
            kept.append(chunk.loc[keep, columns])
    if not kept:
        return pd.DataFrame({c: pd.Series(dtype=object) for c in columns})
    return pd.concat(kept, ignore_index=True)


def bus_services_running_on(calendar_df: pd.DataFrame,
                            calendar_dates_df: Optional[pd.DataFrame],
                            date: datetime.date) -> Set[str]:
    """GTFS service_ids running on a date.

    A service runs if (calendar start_date <= date <= end_date, its weekday
    flag is 1 and there is no exception_type 2 row for the date) or there is
    an exception_type 1 row for the date.
    """
    date_str = date.strftime("%Y%m%d")
    flag = date.strftime("%A").lower()
    cal = calendar_df
    in_range = ((cal["start_date"].astype(str) <= date_str)
                & (cal["end_date"].astype(str) >= date_str)
                & (cal[flag].astype(int) == 1))
    running = set(cal.loc[in_range, "service_id"].astype(str))
    if calendar_dates_df is not None and len(calendar_dates_df):
        on_date = calendar_dates_df[calendar_dates_df["date"].astype(str) == date_str]
        kind = on_date["exception_type"].astype(int)
        running -= set(on_date.loc[kind == 2, "service_id"].astype(str))
        running |= set(on_date.loc[kind == 1, "service_id"].astype(str))
    return running


def bus_highly_serviced_stops(stop_times_df: pd.DataFrame, trips_df: pd.DataFrame,
                              calendar_df: pd.DataFrame, stops_df: pd.DataFrame,
                              config: dict,
                              calendar_dates_df: Optional[pd.DataFrame] = None,
                              reports: Optional[list] = None,
                              all_stop_times_trip_ids=None) -> pd.DataFrame:
    """Bus stops with a departure in every hour on the timetable date.

    Args:
        stop_times_df (pd.DataFrame): GTFS stop_times (trip_id,
            departure_time, stop_id); may be pre-filtered to the date
            and hours (see read_stop_times_filtered).
        trips_df (pd.DataFrame): GTFS trips (service_id, trip_id).
        calendar_df (pd.DataFrame): GTFS calendar.
        stops_df (pd.DataFrame): raw NaPTAN stops.
        config (dict): early/late_timetable_hour, timetable_date.
        calendar_dates_df (pd.DataFrame, optional): GTFS calendar_dates
            (service_id, date, exception_type).
        reports (list, optional): when given, join coverage reports are appended and the
            config["join_coverage"] minimum rates enforced (JoinCoverageError).
        all_stop_times_trip_ids (collection, optional): trip_ids in the whole stop_times file,
            when stop_times_df is pre-filtered to the hours. bus_trips_to_stop_times then
            measures real loss; by default it uses the trip_ids of stop_times_df.

    Returns:
        pd.DataFrame: ATCOCode, NaptanCode, Easting, Northing per kept stop.
    """
    early = config["early_timetable_hour"]
    late = config["late_timetable_hour"]
    date = get_timetable_date(config)

    # Some departure times are > 24:00; restricting to the hours used drops them
    stop_times = stop_times_df.dropna(subset=["departure_time"])
    hours = pd.to_numeric(stop_times["departure_time"].astype(str).str.slice(0, 2),
                          errors="coerce")
    stop_times = stop_times[hours.between(early, late - 1)]

    running = bus_services_running_on(calendar_df, calendar_dates_df, date)
    trips = trips_df[["trip_id", "service_id"]]
    trips = trips[trips["service_id"].astype(str).isin(running)]
    trips = trips.assign(trip_id=trips["trip_id"].astype(str))
    stop_times = stop_times.assign(trip_id=stop_times["trip_id"].astype(str))
    if reports is not None:
        stop_ids = stop_times["stop_id"].drop_duplicates()
        jc.record_join(
            reports, config, stop_ids, stops_df["ATCOCode"], "bus_stop_times_to_naptan",
            breakdown=jc.coverage_by_group(stop_ids, stops_df["ATCOCode"],
                                           stop_ids.astype(str).str.slice(0, 3)))
        stop_trip_ids = (stop_times["trip_id"] if all_stop_times_trip_ids is None
                         else pd.Series(list(all_stop_times_trip_ids), dtype=object))
        jc.record_join(reports, config, trips["trip_id"].drop_duplicates(),
                       stop_trip_ids, "bus_trips_to_stop_times")
    timetable = stop_times.merge(trips, on="trip_id", how="inner")

    keep = highly_serviced_ids(timetable, "stop_id", early, late)
    stops = stops_df[stops_df["ATCOCode"].isin(keep)]
    stops = stops.dropna(subset=["Easting", "Northing"], how="any")
    return (stops[["ATCOCode", "NaptanCode", "Easting", "Northing"]]
            .drop_duplicates(subset=["ATCOCode"]).reset_index(drop=True))


def dedupe_stations_by_crs(msn_df: pd.DataFrame, serviced_tiplocs) -> pd.DataFrame:
    """One row per CRS code, preferring the TIPLOC that has services.

    Logs how many rows were dropped and their CRS codes.
    """
    serviced = msn_df["tiploc_code"].isin(set(serviced_tiplocs))
    ordered = msn_df.assign(_serviced=~serviced).sort_values(
        "_serviced", kind="stable")
    kept = ordered.drop_duplicates(subset=["crs_code"]).sort_index()
    kept = kept.drop(columns="_serviced")

    dropped = msn_df.loc[~msn_df.index.isin(kept.index)]
    if len(dropped):
        logger.info("Dropped %d station rows sharing a CRS code with another TIPLOC: %s",
                    len(dropped), sorted(dropped["crs_code"].unique()))
    return kept


def drop_stations_without_coordinates(msn_df: pd.DataFrame,
                                      station_locations_df: pd.DataFrame) -> pd.DataFrame:
    """Attach latitude/longitude by CRS code and drop stations that have none.

    Logs how many stations were dropped and their CRS codes.
    """
    locations = station_locations_df[["station_code", "latitude", "longitude"]]
    joined = msn_df.merge(locations, how="left", left_on="crs_code", right_on="station_code")
    joined = joined.drop(columns="station_code")
    missing = joined[["latitude", "longitude"]].isna().any(axis=1)
    if missing.any():
        logger.info("Dropped %d stations with no coordinates: %s",
                    missing.sum(), sorted(joined.loc[missing, "crs_code"].unique()))
    return joined[~missing].reset_index(drop=True)


def train_highly_serviced_stops(msn_file: str, mca_file: str,
                                station_locations_df: pd.DataFrame,
                                naptan_df: pd.DataFrame, config: dict,
                                reports: Optional[list] = None) -> pd.DataFrame:
    """Train stations with a departure in every hour on the timetable date.

    A stop counts as a departure if its CIF activity includes T, TB or U.

    Args:
        msn_file (str): CIF station file.
        mca_file (str): CIF timetable file (read line by line; only
            departures inside the hour window are kept in memory).
        station_locations_df (pd.DataFrame): station_code, latitude, longitude.
        naptan_df (pd.DataFrame): raw NaPTAN (ATCOCode "9100"+TIPLOC, StopType).
        config (dict): early/late_timetable_hour, timetable_date.
        reports (list, optional): when given, join coverage reports are appended and the
            config["join_coverage"] minimum rates enforced (JoinCoverageError).

    Returns:
        pd.DataFrame: tiploc_code, crs_code, Easting, Northing per station.
    """
    early = config["early_timetable_hour"]
    late = config["late_timetable_hour"]
    date = get_timetable_date(config)
    in_window = tuple(f"{h:02d}" for h in range(early, late))

    msn_df = pd.DataFrame(extract_msn_data(msn_file),
                          columns=["station_name", "tiploc_code", "crs_code"])

    schedules, stops = extract_mca(
        mca_file, date,
        stop_filter=lambda activity, time: (time.startswith(in_window)
                                            and is_train_departure(activity)))
    mca_schedule_df = resolve_stp_schedules(pd.DataFrame(
        schedules, columns=["schedule_id", "uid", "stp"]))
    mca_stop_df = pd.DataFrame(
        stops, columns=["schedule_id", "departure_time", "tiploc_code", "activity_type"])
    del schedules, stops

    timetable = mca_stop_df.merge(mca_schedule_df[["schedule_id"]],
                                  on="schedule_id", how="inner")
    serviced = highly_serviced_ids(timetable, "tiploc_code", early, late)
    if reports is not None:
        jc.record_join(reports, config, timetable["tiploc_code"].drop_duplicates(),
                       msn_df["tiploc_code"], "rail_mca_to_msn_tiploc")

    stations = dedupe_stations_by_crs(msn_df, serviced)
    if reports is not None:
        serviced_crs = stations.loc[stations["tiploc_code"].isin(serviced), "crs_code"]
        jc.record_join(reports, config, serviced_crs.drop_duplicates(),
                       station_locations_df["station_code"], "rail_msn_to_station_locations")
    stations = drop_stations_without_coordinates(stations, station_locations_df)
    stations = stations[stations["tiploc_code"].isin(serviced)]

    rail = naptan_df[naptan_df["StopType"] == "RLY"]
    rail = pd.DataFrame({"tiploc_code": rail["ATCOCode"].str.removeprefix("9100"),
                         "Easting": rail["Easting"], "Northing": rail["Northing"]})
    if reports is not None:
        jc.record_join(reports, config, stations["tiploc_code"].drop_duplicates(),
                       rail["tiploc_code"], "rail_station_to_naptan")
    out = stations[["tiploc_code", "crs_code"]].merge(rail, how="inner", on="tiploc_code")
    out = out.dropna(subset=["Easting", "Northing"], how="any")
    return out.drop_duplicates(subset=["tiploc_code"]).reset_index(drop=True)
