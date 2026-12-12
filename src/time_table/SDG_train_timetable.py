# core
import os
import sys
import logging
import pathlib as pl

# third party
import yaml
import pandas as pd

# # Getting the parent directory of the current file
current = os.path.dirname(os.path.realpath(__file__))
parent = os.path.dirname(current)
# Appending to path so that we can import modules from the src folder
sys.path.append(parent)

# Our modules
import time_table.time_table_utils as ttu # noqa E402
import data_ingest as di # noqa E402
import join_coverage as jc # noqa E402

# Create logger
TrainLogger = logging.getLogger(__name__)
TrainLogger.setLevel(logging.INFO)

# Create a console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)

# Add the console handler to the logger
TrainLogger.addHandler(console_handler)


def main():
    """Build the train highly serviced stops and write them next to the CIF files."""
    with open(os.path.join(os.getcwd(), "config.yaml"), encoding="utf-8") as yamlfile:
        config = yaml.load(yamlfile, Loader=yaml.FullLoader)

    trn_data_output_dir = os.path.join('data', 'england_train_timetable')
    station_locations = os.path.join(trn_data_output_dir, config['station_locations'])
    msn_file = os.path.join(trn_data_output_dir, config["train_msn_filename"])
    mca_file = os.path.join(trn_data_output_dir, config["train_mca_filename"])

    # Download the CIF files if missing or more than 7 days old
    paths_to_check = [pl.Path(msn_file), pl.Path(mca_file)]
    each_file_checked = [di.persistent_exists(path) for path in paths_to_check]
    if not all(each_file_checked):
        try:
            di.make_non_existent_folder(trn_data_output_dir)
        except FileExistsError:
            print(f"Directory {trn_data_output_dir} already exists")
        download_train_timetable = True
    else:
        download_train_timetable = di.best_before(path=trn_data_output_dir,
                                                  number_of_days=7)
    if download_train_timetable and config["auto_download_train"]:
        for file, exists in zip(paths_to_check, each_file_checked):
            if not exists:
                di.download_shp_data(file)

    station_locations_df = pd.read_csv(
        di.path_or_url(station_locations),
        usecols=['station_code', 'latitude', 'longitude'])
    naptan_df = di.get_stops_file(url=config["naptan_api"],
                                  dir=os.path.join("data", "stops"))

    reports = []
    try:
        highly_serviced_train_stops_df = ttu.train_highly_serviced_stops(
            msn_file, mca_file, station_locations_df, naptan_df, config,
            reports=reports)
    finally:
        # Written even when a check fails, so the shortfall can be inspected
        if reports:
            naptan_file = os.path.join("data", "stops", "Stops.feather")
            jc.write_reports(
                reports, os.path.join(config["data_output"], "join_coverage.csv"),
                {"timetable_date": config.get("timetable_date", ""),
                 "input_files": {
                     "rail_mca_to_msn_tiploc": [mca_file, msn_file],
                     "rail_msn_to_station_locations": [msn_file, station_locations],
                     "rail_station_to_naptan": [msn_file, naptan_file]}})

    # Save a copy to be ingested by SDG_eng_wales
    highly_serviced_train_stops_df.to_feather(
        os.path.join(trn_data_output_dir, 'train_highly_serviced_stops.feather'))
    highly_serviced_train_stops_df.to_csv(
        os.path.join(trn_data_output_dir, 'train_highly_serviced_stops.csv'),
        index=False)
    TrainLogger.info("Train timetable pipeline complete: %d highly serviced stations",
                     len(highly_serviced_train_stops_df))


if __name__ == "__main__":
    main()
