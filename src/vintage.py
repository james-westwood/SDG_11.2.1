"""Input vintage switch (TASK-30): config input_vintage is "current" (default) or "2011".

"2011" reads the NPTDR October 2011 stops and highly serviced files (TASK-28, TASK-29) and
writes every output under data/data_output_2011/, so the current outputs are never overwritten.
Northern Ireland has no 2011 timetable: its results stay data/data_output/NI_results.csv.

    resolve_paths(config) -> dict     every path that depends on the vintage
    apply(config) -> dict             a copy of config with the vintage's paths and test date
"""
import copy
import os

VINTAGES = ("current", "2011")
NPTDR_DIR = os.path.join("data", "nptdr_2011")
OUTPUT_DIR_2011 = os.path.join("data", "data_output_2011")
EW_PREPROCESSED_DIR_2011 = os.path.join("data", "eng_wales_preprocessed_2011")
# The NPTDR sample week is 3-9 October 2011; the hourly test runs on this Wednesday
NPTDR_TEST_DATE = "2011-10-05"
NPTDR_TEST_DAY = "wednesday"
BUS_HSS_NAME = "bus_highly_serviced_stops.feather"
TRAIN_HSS_NAME = "train_highly_serviced_stops.feather"


def _vintage(config):
    v = config.get("input_vintage", "current")
    if not isinstance(v, str) or v not in VINTAGES:
        raise ValueError(f"input_vintage must be one of {VINTAGES}, got {v!r} (write it as a quoted string, for example input_vintage: '2011')")
    return v


def resolve_paths(config):
    """The paths that depend on config["input_vintage"] (absent means current)."""
    v = _vintage(config)
    # apply() overwrites data_output for 2011 and keeps the current folder as current_data_output,
    # so the Northern Ireland results (2026 data) are still found after apply()
    current_out = os.path.normpath(config.get("current_data_output")
                                   or config.get("data_output", os.path.join("data", "data_output")))
    ni_result = os.path.join(current_out, config.get("outfile_ni", "NI_results.csv"))
    if v == "current":
        out = current_out
        stops = os.path.join("data", "stops", "Stops.feather")
        bus_dir = os.path.normpath(config.get("bus_in_dir", "data/england_bus_timetable"))
        train_dir = os.path.normpath(config.get("train_in_dir", "data/england_train_timetable"))
        ew_dir = os.path.normpath(config.get("eng_wales_preprocessed_output",
                                             "data/eng_wales_preprocessed"))
    else:
        out = OUTPUT_DIR_2011
        stops = os.path.join(NPTDR_DIR, "stops", "Stops.feather")
        bus_dir = train_dir = NPTDR_DIR
        ew_dir = EW_PREPROCESSED_DIR_2011
    return {
        "vintage_label": v,
        "stops": stops,
        "bus_hss_dir": bus_dir,
        "train_hss_dir": train_dir,
        "bus_hss": os.path.join(bus_dir, BUS_HSS_NAME),
        "train_hss": os.path.join(train_dir, TRAIN_HSS_NAME),
        "data_output": out,
        "ew_preprocessed_dir": ew_dir,
        "nation_results": [os.path.join(out, config.get("outfile", "SDG_11.2.1_results.csv")),
                           os.path.join(out, config.get("outfile_sc", "SC_results.csv")),
                           ni_result],  # Northern Ireland stays on 2026 data
        "uk_table": os.path.join(out, "SDG_11.2.1_UK_2011.csv"),
        "sdg_format": os.path.join(out, "sdg_format", "indicator_11-2-1.csv"),
    }


def apply(config):
    """A copy of config for the vintage: unchanged for current; for 2011 the input and output
    folders and the NPTDR test date (Wednesday 2011-10-05)."""
    paths = resolve_paths(config)
    out = copy.deepcopy(config)
    if paths["vintage_label"] == "2011":
        out["current_data_output"] = config.get("current_data_output") or config.get(
            "data_output", os.path.join("data", "data_output"))
        out["data_output"] = paths["data_output"]
        out["eng_wales_preprocessed_output"] = paths["ew_preprocessed_dir"]
        out["bus_in_dir"] = paths["bus_hss_dir"]
        out["train_in_dir"] = paths["train_hss_dir"]
        out["timetable_date"] = NPTDR_TEST_DATE
        out["bus_timetable_date"] = NPTDR_TEST_DATE
        out["timetable_day"] = NPTDR_TEST_DAY
    return out
