"""England and Wales SDG 11.2.1 calculation.

An OA is served if its population-weighted centroid lies inside (or on the edge of) the buffer of
ANY stop: 500 m around low-capacity stops, 1000 m around high-capacity stops, straight line in
EPSG:27700. The stop's own local authority is irrelevant.
"""
# Core imports
import argparse
import logging
import os
import time

# Third party imports
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
import yaml

# Module imports
import data_output as do
import data_transform as dt
import data_ingest as di
import join_coverage as jc
from time_table import time_table_utils as ttu

logger = logging.getLogger(__name__)

# Get current working directory
CWD = os.getcwd()

# Load config
with open(os.path.join(CWD, "config.yaml"), encoding="utf-8") as yamlfile:
    CONFIG = yaml.load(yamlfile, Loader=yaml.FullLoader)
    print(f"Config loaded in {os.path.basename(__file__)}")

AGE_BINS = ['0-4', '5-9', '10-14', '15-19', '20-24', '25-29', '30-34', '35-39',
            '40-44', '45-49', '50-54', '55-59', '60-64', '65-69', '70-74',
            '75-79', '80-84', '85-89', '90+']

DEFAULT_STOPS_PATH = os.path.join("data", "stops", "Stops.feather")
BUS_HSS_PATH = os.path.join("data", "england_bus_timetable",
                            "bus_highly_serviced_stops.feather")
TRAIN_HSS_PATH = os.path.join("data", "england_train_timetable",
                              "train_highly_serviced_stops.feather")

# Tram, metro and light rail stops have no timetable in either highly serviced
# output, so they are never filtered by use_highly_serviced
_UNFILTERED_STOP_TYPES = ["TMU", "MET", "PLT"]

# Centroids are queried against the stop index in chunks to bound memory
_CHUNK_SIZE = 50_000


def _filter_highly_serviced(stops_df, bus_hss, train_hss):
    """Keep only the highly serviced stops (plus tram/metro, which are unfiltered).

    Bus stops are matched on ATCOCode, rail (RLY) stops on their TIPLOC (the
    ATCOCode after the "9100" prefix). Coach stops and any other stop are dropped.
    """
    stop_type = stops_df["StopType"]
    atco = stops_df["ATCOCode"].astype(str)
    is_rail = stop_type == "RLY"
    tiploc = atco.str.removeprefix("9100")
    keep = (~is_rail & atco.isin(set(bus_hss["ATCOCode"]))
            & (stop_type != "BCQ"))
    keep |= is_rail & tiploc.isin(set(train_hss["tiploc_code"]))
    keep |= stop_type.isin(_UNFILTERED_STOP_TYPES)
    logger.info("Highly serviced stops: keeping %d of %d stops", keep.sum(), len(stops_df))
    return stops_df[keep]


def _stop_points(stops_df, config):
    """Return the stops as shapely points with their buffer distance in metres.

    See _buffered_stops, which also returns the stops themselves.
    """
    _, points, distance = _buffered_stops(stops_df, config)
    return points, distance


def _buffered_stops(stops_df, config):
    """Return the stops that can be buffered, as shapely points with their buffer distance.

    Stops with no capacity type (StopType not in the capacity map) or no
    coordinates cannot be buffered and are dropped, with a logged count.
    The caller's dataframe is not modified.
    """
    kept = ttu.filter_stops(stops_df)
    if len(kept) < len(stops_df):
        dropped = stops_df.drop(index=kept.index)
        logger.info("Dropping %d stops by status/StopType: Status %s, StopType %s",
                    len(dropped), dropped["Status"].value_counts(dropna=False).to_dict(),
                    dropped["StopType"].value_counts(dropna=False).to_dict())
    stops = ttu.add_stop_capacity_type(kept.copy())
    no_capacity = stops["capacity_type"].isna()
    if no_capacity.any():
        counts = stops.loc[no_capacity, "StopType"].value_counts(dropna=False)
        logger.warning("Dropping %d stops with no capacity type: %s",
                       no_capacity.sum(), counts.to_dict())
    stops = stops[~no_capacity]
    no_coords = stops[["Easting", "Northing"]].isna().any(axis=1)
    if no_coords.any():
        logger.warning("Dropping %d stops with no coordinates", no_coords.sum())
    stops = stops[~no_coords]

    points = shapely.points(stops["Easting"].to_numpy(dtype=float),
                            stops["Northing"].to_numpy(dtype=float))
    distance = stops["capacity_type"].map({"low": config["low_cap_buffer"],
                                           "high": config["high_cap_buffer"]})
    return stops, points, distance.to_numpy(dtype=float)


def _served_mask(centroids, stop_points, stop_distance):
    """Boolean array: is each centroid within its buffer distance of any stop.

    Uses a spatial index per buffer distance and an exact distance test, so a
    centroid on the buffer edge is served (inclusive).
    """
    served = np.zeros(len(centroids), dtype=bool)
    for distance in np.unique(stop_distance):
        tree = shapely.STRtree(stop_points[stop_distance == distance])
        for start in range(0, len(centroids), _CHUNK_SIZE):
            chunk = centroids[start:start + _CHUNK_SIZE]
            hits = tree.query(chunk, predicate="dwithin", distance=distance)
            served[start + np.unique(hits[0])] = True
    return served


def _stops_reaching_a_centroid(centroids, stop_points, stop_distance):
    """Boolean array: does each stop's buffer contain at least one centroid."""
    reaches = np.zeros(len(stop_points), dtype=bool)
    if not len(centroids):
        return reaches
    tree = shapely.STRtree(centroids)
    for distance in np.unique(stop_distance):
        idx = np.flatnonzero(stop_distance == distance)
        hits = tree.query(stop_points[idx], predicate="dwithin", distance=distance)
        reaches[idx[np.unique(hits[0])]] = True
    return reaches


def _count(value):
    """A population sum as an int when whole (to 6 d.p.), else as a float.

    Scaled populations (Scotland mid-2011) are fractional and must not be truncated.
    """
    value = round(float(value), 6)
    return int(value) if value.is_integer() else value


def _summarise(la_pop, served, columns, total_col=None):
    """Total, served, unserved and percentages for each population column.

    Same layout as data_transform.served_proportions_disagg (strings, one
    column per category) so it can go to data_output.reshape_for_output.
    """
    sums = {}
    for col in columns:
        total = _count(la_pop[col].sum())
        servd = _count(la_pop.loc[served, col].sum())
        if total == 0:
            sums[col] = {"Total": str(total), "Served": str(servd),
                         "Unserved": str(_count(total - servd)),
                         "Percentage served": "None",
                         "Percentage unserved": "None"}
        else:
            sums[col] = dt._calc_proprtn_srvd_unsrvd(total, servd, _count(total - servd))
    return pd.DataFrame(sums)


def _la_results(la_pop, served, la_name):
    """Long-format results (totals and all disaggregations) for one LA."""
    full_pop = _count(la_pop["pop_count"].sum())
    n_served = _count(la_pop.loc[served, "pop_count"].sum())
    not_served = _count(full_pop - n_served)
    if full_pop:
        pct_served = "{:.2f}".format(n_served / full_pop * 100)
        pct_not_served = "{:.2f}".format(not_served / full_pop * 100)
    else:
        pct_served = pct_not_served = "None"
    print(f"{la_name}: population {full_pop}, served {n_served}, "
          f"not served {not_served}")

    totals = pd.DataFrame({"All_pop": [full_pop], "Served": [n_served],
                           "Unserved": [not_served],
                           "Percentage served": [pct_served],
                           "Percentage unserved": [pct_not_served]})
    totals = totals.T.rename(columns={0: "Total"})
    totals_out = do.reshape_for_output(totals, id_col="Total", local_auth=la_name)
    # "Total" is not a disaggregation, so it has no column (blanks in the output)
    totals_out = totals_out.drop("Total", axis=1)

    # One column per category holding that category's population in each OA
    pop = pd.DataFrame({
        "male": la_pop["males_pop"],
        "female": la_pop["fem_pop"],
        "Disabled": la_pop["disab_ltd_lot"] + la_pop["disab_ltd_little"],
        "Non-disabled": la_pop["disab_not_ltd"],
        "Urban": la_pop["pop_count"].where(la_pop["urb_rur_class"] == "urban", 0),
        "Rural": la_pop["pop_count"].where(la_pop["urb_rur_class"] == "rural", 0),
    })
    for age in AGE_BINS:
        pop[age] = la_pop[age]

    def reshaped(columns, id_col):
        summary = _summarise(pop, served, columns)
        return do.reshape_for_output(summary, id_col=id_col, local_auth=la_name)

    frames = [totals_out,
              reshaped(["male", "female"], "Sex"),
              reshaped(["Urban", "Rural"], "Urban/Rural"),
              reshaped(["Disabled", "Non-disabled"], "Disability Status"),
              reshaped(AGE_BINS, "Age")]
    # A percentage of a zero population is undefined: leave the row out
    return [f[~((f["Unit Measure"] == "percent") & (f["Value"] == "None"))]
            for f in frames]


def calculate(ew_df, stops_df, config, las=None, bus_hss=None, train_hss=None,
              reports=None):
    """Calculate the England and Wales results table. No file IO.

    Args:
        ew_df (gpd.GeoDataFrame): one row per OA with population-weighted
            centroid geometry (EPSG:27700), LAD11CD/LAD11NM and the population,
            age, disability and urban/rural columns from preprocessing.
        stops_df (pd.DataFrame): raw NaPTAN stops (Easting, Northing, StopType).
        config (dict): config.yaml (buffers, calculation_year).
        las (list, optional): LAD11CD codes to calculate. Defaults to all.
        bus_hss (pd.DataFrame, optional): bus highly serviced stops (ATCOCode).
        train_hss (pd.DataFrame, optional): train highly serviced stations
            (tiploc_code). Both are required when config["use_highly_serviced"]
            is true; they are ignored otherwise.
        reports (list, optional): when given, the stops_to_oa_buffers join coverage report is
            appended and its config["join_coverage"] minimum rate enforced.

    Returns:
        pd.DataFrame: long-format results in data_output.reorder_final_df order.
    """
    if config.get("use_highly_serviced", False):
        if bus_hss is None or train_hss is None:
            raise ValueError("use_highly_serviced is true but the bus and train "
                             "highly serviced stops were not given")
        stops_df = _filter_highly_serviced(stops_df, bus_hss, train_hss)
    if las is not None:
        unknown = set(las) - set(ew_df["LAD11CD"])
        if unknown:
            raise ValueError(f"LAD11CD not found in ew_df: {sorted(unknown)}")
        ew_df = ew_df[ew_df["LAD11CD"].isin(las)]
    ew_df = ew_df.reset_index(drop=True)

    stops, stop_points, stop_distance = _buffered_stops(stops_df, config)
    centroids = ew_df.geometry.to_numpy()
    served = _served_mask(centroids, stop_points, stop_distance)
    if reports is not None:
        has_oa = _stops_reaching_a_centroid(centroids, stop_points, stop_distance)
        atco = stops["ATCOCode"].reset_index(drop=True)
        jc.record_join(reports, config, atco, atco[has_oa], "stops_to_oa_buffers")

    frames = []
    for _, la_idx in ew_df.groupby("LAD11CD", sort=True).groups.items():
        la_pop = ew_df.loc[la_idx]
        la_name = la_pop["LAD11NM"].iloc[0]
        print(f"Processing: {la_name}")
        frames.append(_la_results(la_pop, served[la_idx], la_name))

    # Stack by disaggregation, as the output has always been ordered
    final = pd.concat([pd.concat(group) for group in zip(*frames)])
    final["Year"] = str(config["calculation_year"])
    final = final.reset_index(drop=True)
    return do.reorder_final_df(final)


def load_highly_serviced(bus_path, train_path):
    """Read the bus and train highly serviced stops files.

    Raises:
        FileNotFoundError: naming the first missing file, before anything is read.
    """
    # Built by time_table/SDG_bus_timetable.py and SDG_train_timetable.py
    for path in (bus_path, train_path):
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"Highly serviced stops file not found: {path}. Run "
                "time_table/SDG_bus_timetable.py and SDG_train_timetable.py, "
                "or set use_highly_serviced: false in config.yaml.")
    return (di.feath_to_df("bus_highly_serviced_stops", bus_path),
            di.feath_to_df("train_highly_serviced_stops", train_path))


def _parse_args(argv):
    out_default = os.path.join(CONFIG["data_output"], CONFIG["outfile"])
    parser = argparse.ArgumentParser(description="SDG 11.2.1 England and Wales")
    parser.add_argument("--las", help="comma-separated LAD11CD codes to calculate "
                                      "(default: all)")
    parser.add_argument("--ew-df", default=os.path.join(
        CONFIG["eng_wales_preprocessed_output"], "ew_df.geojson"))
    parser.add_argument("--stops", default=DEFAULT_STOPS_PATH)
    parser.add_argument("--output", default=out_default)
    return parser.parse_args(argv)


def main(argv=None):
    """Read the inputs, run calculate and write the results CSV."""
    start_time = time.time()
    args = _parse_args(argv)
    las = [c.strip() for c in args.las.split(",") if c.strip()] if args.las else None

    ew_df = di.read_file_if_exists(args.ew_df, gpd.read_file)
    if args.stops == DEFAULT_STOPS_PATH and not os.path.exists(args.stops):
        # No local NaPTAN extract yet: download it (also writes data/stops/Stops.feather)
        stops_df = di.get_stops_file(CONFIG["naptan_api"], os.path.dirname(args.stops))
    else:
        stops_df = di.read_file_if_exists(
            args.stops, lambda path: di.feath_to_df("Stops", path))

    bus_hss = train_hss = None
    if CONFIG.get("use_highly_serviced", False):
        bus_hss, train_hss = load_highly_serviced(BUS_HSS_PATH, TRAIN_HSS_PATH)

    reports = []
    try:
        results = calculate(ew_df, stops_df, CONFIG, las=las, bus_hss=bus_hss,
                            train_hss=train_hss, reports=reports)
    finally:
        # Written even when a check fails, so the shortfall can be inspected
        if reports:
            jc.write_reports(reports,
                             os.path.join(CONFIG["data_output"], "join_coverage.csv"),
                             {"timetable_date": CONFIG.get("timetable_date", ""),
                              "input_files": [args.ew_df, args.stops]})

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    results.to_csv(args.output, index=False)
    print(f"Time taken is {time.time() - start_time:.2f} seconds")


if __name__ == "__main__":
    main()
