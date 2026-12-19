# Core modules
import os
import sys
import logging
import datetime

# Third party modules
import yaml
import pandas as pd


# # Getting the parent directory of the current file
current = os.path.dirname(os.path.realpath(__file__))
parent = os.path.dirname(current)
# Appending to path so that we can import modules from the src folder
sys.path.append(parent)

# Our modules
import data_ingest as di # noqa E402
import time_table.time_table_utils as ttu # noqa E402
import join_coverage as jc # noqa E402
import time_table.bods_regional as bods_regional # noqa E402

DEFAULT_ZIP_DIR = os.path.join('data', 'england_bus_timetable', 'raw', 'regional')

# Get current working directory
CWD = os.getcwd()

# Create logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Create a console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)

# Add the console handler to the logger
logger.addHandler(console_handler)


def _load_config():
    with open(os.path.join(os.getcwd(), "config.yaml"), encoding="utf-8") as yamlfile:
        return yaml.load(yamlfile, Loader=yaml.FullLoader)


def _download_if_needed(config, bus_data_output_dir):
    """Download the GTFS zip and extract the files used, if missing or stale."""
    bus_dataset_name = 'itm_all_gtfs'
    zip_path = os.path.join(bus_data_output_dir, bus_dataset_name)
    required_files = ['stop_times', 'trips', 'calendar', 'calendar_dates']

    paths_to_check = [os.path.join(bus_data_output_dir, f"{file}.txt")
                      for file in required_files]
    if not all(di.persistent_exists(path) for path in paths_to_check):
        try:
            di.make_non_existent_folder(bus_data_output_dir)
        except FileExistsError:
            print(f"Directory {bus_data_output_dir} already exists")
        download_bus_timetable = True
    else:
        # If the last download was > 7 days ago, download the data again
        download_bus_timetable = di.best_before(path=bus_data_output_dir,
                                                number_of_days=7)

    if download_bus_timetable and config["auto_download_bus"]:
        di.grab_zip(file_nm=bus_dataset_name,
                    zip_link=config["eng_bus_timetable_data"],
                    zip_path=zip_path)
        # Using individual data ingest functions (rather than
        # import_extract_delete_zip) as files are .txt not .csv.
        for file in required_files:
            di.extract_zip(file_nm=bus_dataset_name,
                           csv_nm=f"{file}.txt",
                           zip_path=zip_path,
                           csv_path=bus_data_output_dir)
        di.delete_junk(file_nm=bus_dataset_name, zip_path=zip_path)
        # extract_zip does not raise for a file missing from the zip
        calendar_dates_path = os.path.join(bus_data_output_dir, "calendar_dates.txt")
        if not os.path.exists(calendar_dates_path):
            logger.warning("The GTFS has no calendar_dates.txt; using calendar only")
            # Header-only marker so the next run does not download again
            with open(calendar_dates_path, "w", encoding="utf-8") as fh:
                fh.write("service_id,date,exception_type\n")


def _load_gtfs(bus_data_output_dir):
    """Read trips, calendar and calendar_dates (feather if present,
    else the txt). stop_times is streamed separately (it is GBs). calendar_dates is None if there is no calendar_dates.txt."""
    # Departure times are read as strings: only the hour is used.
    specs = {
        "trips": {'route_id': 'category', 'service_id': 'category',
                  'trip_id': 'category'},
        "calendar": {'service_id': 'category', 'monday': 'int64',
                     'tuesday': 'int64', 'wednesday': 'int64',
                     'thursday': 'int64', 'friday': 'int64',
                     'saturday': 'int64', 'sunday': 'int64',
                     'start_date': 'object', 'end_date': 'object'},
        "calendar_dates": {'service_id': 'category', 'date': 'object',
                           'exception_type': 'int64'},
    }
    frames = []
    for name, dtypes in specs.items():
        feath_ = os.path.join(bus_data_output_dir, f"{name}.feather")
        txt_ = os.path.join(bus_data_output_dir, f"{name}.txt")
        if name == "calendar_dates" and not os.path.exists(txt_):
            logger.warning("No calendar_dates.txt found; using calendar only")
            frames.append(None)
        elif os.path.exists(feath_):
            frames.append(di.feath_to_df(name, feath_))
        else:
            frames.append(di.csv_to_df(
                file_nm=name,
                csv_path=os.path.join(bus_data_output_dir, f"{name}.txt"),
                dtypes=dtypes))
    return frames


def _bus_config(config):
    """Config for the Great Britain bus step: `bus_timetable_date` (if set) replaces `timetable_date`.

    The BODS feed only holds future services, so its test date can differ from the rail and
    Northern Ireland test date. `timetable_day` is derived from the date.
    """
    bus_date = config.get("bus_timetable_date")
    if not bus_date:
        return config
    date = bus_date if isinstance(bus_date, datetime.date) else datetime.date.fromisoformat(str(bus_date))
    return {**config, "timetable_date": date.isoformat(),
            "timetable_day": date.strftime("%A").lower()}


def main():
    """Build the bus highly serviced stops and write them next to the GTFS."""
    config = _bus_config(_load_config())
    bus_data_output_dir = os.path.join('data', 'england_bus_timetable')

    date = ttu.get_timetable_date(config)
    bus_feed = config.get("bus_feed", "regional")
    if bus_feed not in ("regional", "national"):
        raise ValueError(f"bus_feed must be 'regional' or 'national', got {bus_feed!r}")
    regional = bus_feed == "regional"
    seen_trip_ids = set()
    if regional:
        zip_dir = config.get("eng_bus_timetable_zip_dir", DEFAULT_ZIP_DIR)
        if config.get("auto_download_bus", True):
            bods_regional.download_regions(config, zip_dir)
        regions = config["eng_bus_timetable_regions"]
        (trips_df, calendar_df, calendar_dates_df, stop_times_df,
         seen_trip_ids) = bods_regional.load_regional_feed(zip_dir, regions, config, date)
        gtfs_files = [os.path.join(zip_dir, f"{r}.zip") for r in regions]
        stop_times_files, trips_files = gtfs_files, gtfs_files
    else:
        _download_if_needed(config, bus_data_output_dir)
        trips_df, calendar_df, calendar_dates_df = _load_gtfs(bus_data_output_dir)

        # stop_times.txt is several GB: find the trips running on the date first,
        # then stream the file keeping only those trips and the hours used.
        running = ttu.bus_services_running_on(calendar_df, calendar_dates_df, date)
        trip_ids = set(trips_df.loc[trips_df["service_id"].astype(str).isin(running),
                                    "trip_id"].astype(str))
        stop_times_df = ttu.read_stop_times_filtered(
            os.path.join(bus_data_output_dir, "stop_times.txt"), trip_ids,
            config["early_timetable_hour"], config["late_timetable_hour"],
            seen_trip_ids=seen_trip_ids)
        gtfs_files = [os.path.join(bus_data_output_dir, f"{n}.txt")
                      for n in ("stop_times", "trips", "calendar", "calendar_dates")]
        stop_times_files, trips_files = gtfs_files[:1], gtfs_files[:2]
    stops_df = di.get_stops_file(url=config["naptan_api"],
                                 dir=os.path.join("data", "stops"))

    reports = []
    try:
        bus_highly_serviced_stops = ttu.bus_highly_serviced_stops(
            stop_times_df, trips_df, calendar_df, stops_df, config,
            calendar_dates_df=calendar_dates_df, reports=reports,
            all_stop_times_trip_ids=seen_trip_ids or None)
    finally:
        # Written even when a check fails, so the shortfall can be inspected
        if reports:
            jc.write_reports(
                reports, os.path.join(config["data_output"], "join_coverage.csv"),
                {"timetable_date": config.get("timetable_date", ""),
                 "input_files": {
                     "bus_stop_times_to_naptan": stop_times_files + [
                         os.path.join("data", "stops", "Stops.feather")],
                     "bus_trips_to_stop_times": trips_files}})

    # Save a copy to be ingested by SDG_eng_wales
    bus_highly_serviced_stops.to_feather(os.path.join(
        bus_data_output_dir, 'bus_highly_serviced_stops.feather'))
    bus_highly_serviced_stops.to_csv(
        os.path.join(bus_data_output_dir, 'bus_highly_serviced_stops.csv'),
        index=False)
    logger.info("Bus timetable pipeline complete: %d highly serviced stops",
                len(bus_highly_serviced_stops))


if __name__ == "__main__":
    main()
