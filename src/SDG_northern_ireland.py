"""Northern Ireland SDG 11.2.1 calculation.

A small area (SA) is served if its centroid lies inside (or on the edge of) the buffer of ANY stop:
500 m around bus stops, 1000 m around rail stations, straight line in EPSG:27700. The stop's own
local government district is irrelevant.

Population base is the NISRA small area mid-2011 estimate (SAPE). The 2011 census tables (KS101NI,
QS103NI, QS303NI) only supply the sex, age and disability shares within each small area, which are
scaled to the estimate. The centroid of a small area is the geographically weighted X_COORD /
Y_COORD of the NISRA SA2011 shapefile (Irish Grid, TM65): NISRA publishes no 2011 population
weighted centroids.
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
from pyproj import Transformer

# Module imports
import data_output as do
import data_transform as dt
import data_ingest as di
import SDG_eng_wales as ew

logger = logging.getLogger(__name__)

# Get current working directory
CWD = os.getcwd()

# Load config
with open(os.path.join(CWD, "config.yaml"), encoding="utf-8") as yamlfile:
    CONFIG = yaml.load(yamlfile, Loader=yaml.FullLoader)
    print(f"Config loaded in {os.path.basename(__file__)}")

AGE_BINS = ew.AGE_BINS

BUS_STOPS_PATH = os.path.join("data", "stops", "NI", "bus_stops_ni.csv")
TRAIN_STOPS_PATH = os.path.join("data", "stops", "NI", "train_stops_ni.csv")

# The NI population base is mid-2011 whatever calculation_year says
SAPE_YEAR = 2011

_IRISH_GRID = "EPSG:29900"
_BNG = "EPSG:27700"
_WGS84 = "EPSG:4326"


def read_sa_centroids(path):
    """Read the SA2011 shapefile as one centroid point per small area in EPSG:27700.

    The point is the shapefile's X_COORD / Y_COORD attribute pair (geographically weighted
    centroid, TM65 Irish Grid EPSG:29900) transformed to British National Grid. The polygon
    geometry is not used.

    Args:
        path (str): the path of the NISRA SA2011 .shp file.

    Returns:
        gpd.GeoDataFrame: column SA2011 and a Point geometry (EPSG:27700).
    """
    raw = gpd.read_file(path)
    x = pd.to_numeric(raw["X_COORD"], errors="coerce").to_numpy(dtype=float)
    y = pd.to_numeric(raw["Y_COORD"], errors="coerce").to_numpy(dtype=float)
    no_coords = np.isnan(x) | np.isnan(y)
    if no_coords.any():
        raise ValueError("SA2011 shapefile has no X_COORD/Y_COORD for: "
                         f"{sorted(raw.loc[no_coords, 'SA2011'])}")
    east, north = Transformer.from_crs(_IRISH_GRID, _BNG, always_xy=True).transform(x, y)
    return gpd.GeoDataFrame({"SA2011": raw["SA2011"].to_numpy()},
                            geometry=shapely.points(east, north), crs=_BNG)


def _require_all(codes, present, what):
    """Raise ValueError naming the census small areas that are not in present."""
    missing = sorted(set(codes) - set(present))
    if missing:
        raise ValueError(f"{len(missing)} small area(s) in the census have no {what}: "
                         f"{missing[:20]}")


def build_ni_df(usual_pop, age_df, disability_df, sa_to_lgd, centroids, sape):
    """Join the census tables, lookup, centroids and SAPE into one row per small area.

    Joins are by small area code. pop_count is the SAPE mid-2011 estimate; every census count
    (sex, age bin, disabled) is scaled by SAPE / census total of its small area and non-disabled
    is the remainder, so each breakdown sums to pop_count. Scaled counts are floats, not rounded.

    Args:
        usual_pop (pd.DataFrame): read_ni_usual_pop output.
        age_df (pd.DataFrame): read_ni_age_df output (index "SA Code", columns "0".."100").
        disability_df (pd.DataFrame): read_disability_ni output.
        sa_to_lgd (pd.DataFrame): read_ni_sa_to_lgd output (SA2011, LGD2014, LGD2014NAME).
        centroids (gpd.GeoDataFrame): read_sa_centroids output.
        sape (pd.DataFrame): read_ni_population_estimates output ("Area_Code", "2011").

    Returns:
        gpd.GeoDataFrame: OA11CD (the SA code), LGD2014, LGD2014NAME, pop_count, males_pop,
            fem_pop, the 19 age bins, disab_ltd_lot, disab_ltd_little, disab_not_ltd, geometry.

    Raises:
        ValueError: if a census small area has no centroid, LGD, SAPE, age or disability row, or
            has a census total of 0 but a SAPE estimate above 0.
    """
    df = usual_pop.rename(columns={"SA Code": "OA11CD", "All usual residents": "census_total",
                                   "Males": "census_males", "Females": "census_females"})
    df = df[["OA11CD", "census_total", "census_males", "census_females"]].reset_index(drop=True)
    codes = df["OA11CD"]

    lgd = sa_to_lgd[["SA2011", "LGD2014", "LGD2014NAME"]].rename(columns={"SA2011": "OA11CD"})
    _require_all(codes, lgd["OA11CD"], "local government district")
    df = df.merge(lgd, on="OA11CD", how="left", validate="one_to_one")

    cents = pd.DataFrame(centroids[["SA2011", "geometry"]]).rename(columns={"SA2011": "OA11CD"})
    _require_all(codes, cents["OA11CD"], "centroid")
    df = df.merge(cents, on="OA11CD", how="left", validate="one_to_one")

    est = sape[["Area_Code", str(SAPE_YEAR)]].rename(
        columns={"Area_Code": "OA11CD", str(SAPE_YEAR): "pop_count"})
    _require_all(codes, est["OA11CD"], "SAPE mid-2011 estimate")
    df = df.merge(est, on="OA11CD", how="left", validate="one_to_one")

    census_total = df["census_total"].to_numpy(dtype=float)
    estimate = df["pop_count"].to_numpy(dtype=float)
    unscalable = (census_total == 0) & (estimate > 0)
    if unscalable.any():
        raise ValueError("small area(s) with a census total of 0 but a SAPE estimate above 0, "
                         f"so no breakdown to scale: {sorted(df.loc[unscalable, 'OA11CD'])}")
    factor = np.divide(estimate, census_total, out=np.zeros_like(estimate),
                       where=census_total > 0)
    df["pop_count"] = estimate

    df["males_pop"] = df["census_males"].to_numpy(dtype=float) * factor
    df["fem_pop"] = df["census_females"].to_numpy(dtype=float) * factor

    _require_all(codes, age_df.index, "age row")
    ages = age_df.reindex(codes)[[str(a) for a in range(101)]]
    ages = ages.apply(pd.to_numeric, errors="coerce")
    for i, label in enumerate(AGE_BINS):
        lo = 5 * i
        hi = 101 if label == "90+" else lo + 5  # census ages 90 to 100 are "90+"
        df[label] = ages.iloc[:, lo:hi].sum(axis=1).to_numpy(dtype=float) * factor

    disab = disability_df.drop_duplicates("OA11CD").set_index("OA11CD")
    _require_all(codes, disab.index, "disability row")
    disab = disab.reindex(codes)
    df["disab_ltd_lot"] = disab["disab_ltd_lot"].to_numpy(dtype=float) * factor
    df["disab_ltd_little"] = disab["disab_ltd_little"].to_numpy(dtype=float) * factor
    # The table's own not-limited column is ignored: the remainder keeps the sum at pop_count
    df["disab_not_ltd"] = df["pop_count"] - df["disab_ltd_lot"] - df["disab_ltd_little"]
    negative = df["disab_not_ltd"] < 0
    assert not negative.any(), (
        f"{int(negative.sum())} OAs have more disabled residents than residents, e.g. "
        f"{df.loc[negative, 'OA11CD'].head(5).tolist()}")

    cols = (["OA11CD", "LGD2014", "LGD2014NAME", "pop_count", "males_pop", "fem_pop"]
            + AGE_BINS + ["disab_ltd_lot", "disab_ltd_little", "disab_not_ltd", "geometry"])
    return gpd.GeoDataFrame(df[cols], geometry="geometry", crs=centroids.crs)


def load_ni_df(config):
    """Read the NI inputs named in config and build the small area table (see build_ni_df)."""
    path, opts = di.input_spec(config, "ni_usual_pop")
    usual_pop = di.read_ni_usual_pop(path, **opts)
    path, opts = di.input_spec(config, "ni_age")
    age_df = di.read_ni_age_df(path, **opts)
    path, opts = di.input_spec(config, "ni_disability")
    disability_df = di.read_disability_ni(path, **opts)
    path, opts = di.input_spec(config, "ni_sa_to_lgd")
    sa_to_lgd = di.read_ni_sa_to_lgd(path, **opts)
    path, opts = di.input_spec(config, "ni_population_estimates")
    sape = di.read_ni_population_estimates(path, SAPE_YEAR, **opts)
    path, _ = di.input_spec(config, "ni_sa_shapefile")
    centroids = read_sa_centroids(path)
    return build_ni_df(usual_pop, age_df, disability_df, sa_to_lgd, centroids, sape)


def _read_stop_csv(path, usecols):
    """Read a Translink stop CSV, whatever its encoding (the bus list is cp1252)."""
    return pd.read_csv(di.path_or_url(path), usecols=usecols,
                       encoding=di._detect_csv_encoding(path))


def load_stops(bus_path, train_path):
    """Read the Translink stop lists as stops in EPSG:27700.

    Bus stops use Latitude / Longitude (WGS84); the file's own Irish Grid columns are ignored.
    Rail stations use Easting / Northing (Irish Grid, TM65), only Type "R" kept. Rows without
    coordinates are dropped.

    Returns:
        pd.DataFrame: Easting, Northing and capacity_type ("low" bus, "high" rail).
    """
    bus = _read_stop_csv(bus_path, ["Latitude", "Longitude"])
    n_bus = len(bus)
    bus = bus.apply(pd.to_numeric, errors="coerce").dropna()
    logger.info("%d of %d bus rows lose their coordinates (missing or not numeric) and are "
                "dropped", n_bus - len(bus), n_bus)
    east, north = Transformer.from_crs(_WGS84, _BNG, always_xy=True).transform(
        bus["Longitude"].to_numpy(), bus["Latitude"].to_numpy())
    bus_stops = pd.DataFrame({"Easting": east, "Northing": north, "capacity_type": "low"})

    train = _read_stop_csv(train_path, ["Type", "Easting", "Northing"])
    train = train[train["Type"].astype(str).str.strip() == "R"]
    xy = train[["Easting", "Northing"]].apply(pd.to_numeric, errors="coerce").dropna()
    east, north = Transformer.from_crs(_IRISH_GRID, _BNG, always_xy=True).transform(
        xy["Easting"].to_numpy(), xy["Northing"].to_numpy())
    train_stops = pd.DataFrame({"Easting": east, "Northing": north, "capacity_type": "high"})

    print(f"Stops read: {len(bus_stops)} bus (low capacity), "
          f"{len(train_stops)} rail (high capacity)")
    return pd.concat([bus_stops, train_stops], ignore_index=True)


def _stop_points(stops_df, bus_hss, train_hss, config):
    """Stop points and their buffer distance in metres.

    With use_highly_serviced the stops are exactly the rows of the two feathers (bus low
    capacity, rail high capacity); otherwise every stop of stops_df with coordinates.
    """
    low, high = config["low_cap_buffer"], config["high_cap_buffer"]
    if config.get("use_highly_serviced", False):
        if bus_hss is None or train_hss is None:
            raise ValueError("use_highly_serviced is true but the bus and train "
                             "highly serviced stops were not given")
        stops = pd.concat([bus_hss[["Easting", "Northing"]].assign(distance=low),
                           train_hss[["Easting", "Northing"]].assign(distance=high)],
                          ignore_index=True)
    else:
        stops = stops_df[["Easting", "Northing"]].assign(
            distance=stops_df["capacity_type"].map({"low": low, "high": high}))
    stops = stops.dropna()
    n_low, n_high = int((stops["distance"] == low).sum()), int((stops["distance"] == high).sum())
    print(f"Stops used: {n_low} low capacity (bus, {low} m), {n_high} high capacity "
          f"(rail, {high} m)")
    points = shapely.points(stops["Easting"].to_numpy(dtype=float),
                            stops["Northing"].to_numpy(dtype=float))
    return points, stops["distance"].to_numpy(dtype=float)


def _summarise(pop, served, columns):
    """Total, served, unserved and percentages for each population column.

    Same layout as data_transform.served_proportions_disagg (strings, one column per category)
    so it can go to data_output.reshape_for_output. Counts are floats; sums are rounded to 6
    places only to remove floating point noise.
    """
    sums = {}
    for col in columns:
        total = round(float(pop[col].sum()), 6)
        servd = round(float(pop.loc[served, col].sum()), 6)
        unservd = round(total - servd, 6)
        if total == 0:
            sums[col] = {"Total": str(total), "Served": str(servd), "Unserved": str(unservd),
                         "Percentage served": "None", "Percentage unserved": "None"}
        else:
            sums[col] = dt._calc_proprtn_srvd_unsrvd(total, servd, unservd)
    return pd.DataFrame(sums)


def _la_results(la_pop, served, la_name):
    """Long-format results (totals and all disaggregations) for one local government district."""
    full_pop = round(float(la_pop["pop_count"].sum()), 6)
    n_served = round(float(la_pop.loc[served, "pop_count"].sum()), 6)
    not_served = round(full_pop - n_served, 6)
    if full_pop:
        pct_served = "{:.2f}".format(n_served / full_pop * 100)
        pct_not_served = "{:.2f}".format(not_served / full_pop * 100)
    else:
        pct_served = pct_not_served = "None"
    print(f"{la_name}: population {full_pop}, served {n_served}, not served {not_served}")

    totals = pd.DataFrame({"All_pop": [full_pop], "Served": [n_served],
                           "Unserved": [not_served],
                           "Percentage served": [pct_served],
                           "Percentage unserved": [pct_not_served]})
    totals = totals.T.rename(columns={0: "Total"})
    totals_out = do.reshape_for_output(totals, id_col="Total", local_auth=la_name)
    # "Total" is not a disaggregation, so it has no column (blanks in the output)
    totals_out = totals_out.drop("Total", axis=1)

    pop = pd.DataFrame({
        "male": la_pop["males_pop"],
        "female": la_pop["fem_pop"],
        "Disabled": la_pop["disab_ltd_lot"] + la_pop["disab_ltd_little"],
        "Non-disabled": la_pop["disab_not_ltd"],
    })
    for age in AGE_BINS:
        pop[age] = la_pop[age]

    def reshaped(columns, id_col):
        summary = _summarise(pop, served, columns)
        return do.reshape_for_output(summary, id_col=id_col, local_auth=la_name)

    frames = [totals_out,
              reshaped(["male", "female"], "Sex"),
              reshaped(["Disabled", "Non-disabled"], "Disability Status"),
              reshaped(AGE_BINS, "Age")]
    # A percentage of a zero population is undefined: leave the row out
    return [f[~((f["Unit Measure"] == "percent") & (f["Value"] == "None"))]
            for f in frames]


def calculate(ni_df, stops_df, config, las=None, bus_hss=None, train_hss=None):
    """Calculate the Northern Ireland results table. No file IO.

    Args:
        ni_df (gpd.GeoDataFrame): one row per small area with centroid geometry (EPSG:27700),
            LGD2014/LGD2014NAME and the population, age and disability columns (build_ni_df).
        stops_df (pd.DataFrame): Easting, Northing, capacity_type ("low"/"high") (load_stops).
        config (dict): config.yaml (buffers, calculation_year, use_highly_serviced).
        las (list, optional): LGD2014 codes to calculate. Defaults to all.
        bus_hss (pd.DataFrame, optional): NI bus highly serviced stops (ATCOCode, Easting,
            Northing). Used as the low capacity stops instead of stops_df.
        train_hss (pd.DataFrame, optional): NI rail highly serviced stops, the high capacity
            stops. Both are required when config["use_highly_serviced"] is true; they are
            ignored otherwise.

    Returns:
        pd.DataFrame: long-format results in data_output.reorder_final_df order.
    """
    stop_points, stop_distance = _stop_points(stops_df, bus_hss, train_hss, config)
    if las is not None:
        unknown = set(las) - set(ni_df["LGD2014"])
        if unknown:
            raise ValueError(f"LGD2014 not found in ni_df: {sorted(unknown)}")
        ni_df = ni_df[ni_df["LGD2014"].isin(las)]
    ni_df = ni_df.reset_index(drop=True)

    served = ew._served_mask(ni_df.geometry.to_numpy(), stop_points, stop_distance)

    frames = []
    for _, la_idx in ni_df.groupby("LGD2014", sort=True).groups.items():
        la_pop = ni_df.loc[la_idx]
        la_name = la_pop["LGD2014NAME"].iloc[0]
        print(f"Processing: {la_name}")
        frames.append(_la_results(la_pop, served[la_idx], la_name))

    # Stack by disaggregation, as the output has always been ordered
    final = pd.concat([pd.concat(group) for group in zip(*frames)])
    final["Year"] = str(config["calculation_year"])
    final["Urban/Rural"] = ""  # NI has no urban/rural split
    final = final.reset_index(drop=True)
    return do.reorder_final_df(final)


def _parse_args(argv):
    out_default = os.path.join(CONFIG["data_output"], CONFIG["outfile_ni"])
    parser = argparse.ArgumentParser(description="SDG 11.2.1 Northern Ireland")
    parser.add_argument("--las", help="comma-separated LGD2014 codes to calculate "
                                      "(default: all)")
    parser.add_argument("--output", default=out_default)
    return parser.parse_args(argv)


def _read_highly_serviced():
    """Read the NI bus and train highly serviced feathers (built by time_table/transxchange.py)."""
    paths = [di.input_spec(CONFIG, key)[0]
             for key in ("ni_bus_highly_serviced", "ni_train_highly_serviced")]
    for path in paths:
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"Highly serviced stops file not found: {path}. Run "
                "time_table/transxchange.py, or set use_highly_serviced: false in config.yaml.")
    return [di.feath_to_df(os.path.basename(p).removesuffix(".feather"), p) for p in paths]


def main(argv=None):
    """Read the inputs, run calculate and write the results CSV."""
    start_time = time.time()
    args = _parse_args(argv)
    las = [c.strip() for c in args.las.split(",") if c.strip()] if args.las else None

    bus_hss = train_hss = None
    if CONFIG.get("use_highly_serviced", False):
        bus_hss, train_hss = _read_highly_serviced()

    ni_df = load_ni_df(CONFIG)
    stops_df = load_stops(BUS_STOPS_PATH, TRAIN_STOPS_PATH)
    results = calculate(ni_df, stops_df, CONFIG, las=las, bus_hss=bus_hss, train_hss=train_hss)

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    results.to_csv(args.output, index=False)
    print(f"Time taken is {time.time() - start_time:.2f} seconds")


if __name__ == "__main__":
    main()
