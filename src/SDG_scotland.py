"""Scotland SDG 11.2.1 calculation.

Same method as England and Wales (SDG_eng_wales.py): an OA is served if its population-weighted
centroid is within 500 m of a bus stop or 1000 m of a rail stop, straight line in EPSG:27700.
The population, age and disability tables are the NRS 2011 census "standard" CSVs and are joined
to the centroids by OA code. Every OA count (population, sex, age and disability) is then scaled by
its council's factor, NRS mid-2011 estimate / census total, so council totals equal mid-2011 and
the shares within a council are unchanged. Disability uses the (scaled) census counts as their own
denominator.
"""
# Core imports
import argparse
import logging
import os
import time

# Third party imports
import geopandas as gpd
import pandas as pd
import yaml

# Module imports
import data_ingest as di
import SDG_eng_wales as ew
import vintage

logger = logging.getLogger(__name__)

# Get current working directory
CWD = os.getcwd()

# Load config
with open(os.path.join(CWD, "config.yaml"), encoding="utf-8") as yamlfile:
    CONFIG = vintage.apply(yaml.load(yamlfile, Loader=yaml.FullLoader))
    print(f"Config loaded in {os.path.basename(__file__)}")

DEFAULT_STOPS_PATH = ew.DEFAULT_STOPS_PATH
DEFAULT_PWC_PATH = os.path.join("data", "pop_weighted_centroids", "scotland", "2011",
                                "OutputArea2011_PWC.shp")
_INDEXES_DIR = os.path.join("data", "oa_la_mapping", "scotland", "2011", "indexes")
DEFAULT_OA_LA_PATH = os.path.join(_INDEXES_DIR, "OA_TO_HIGHER_AREAS.csv")
DEFAULT_COUNCIL_NAMES_PATH = os.path.join(_INDEXES_DIR, "COUNCIL AREA 2011 LOOKUP.csv")
BUS_HSS_PATH = ew.BUS_HSS_PATH
TRAIN_HSS_PATH = ew.TRAIN_HSS_PATH

# Reused so the Scotland and England and Wales filters can never differ
_filter_highly_serviced = ew._filter_highly_serviced

_OLDEST_BIN = 90
MIN_CENTROID_COVERAGE = 0.999
SCALE_FACTOR_RANGE = (0.9, 1.1)

_SCALED_COLS = (["pop_count", "males_pop", "fem_pop", "disab_ltd_lot", "disab_ltd_little",
                 "disab_not_ltd"] + ew.AGE_BINS)


def _age_number(label):
    """Age in years for a census age column label ("Under 1", "27", "100 and over")."""
    if label == "Under 1":
        return 0
    return int(str(label).split()[0])


def _bin_ages(age_df, age_cols):
    """Sum single-year age columns into the 5-year bins 0-4 .. 85-89, 90+.

    Args:
        age_df (pd.DataFrame): indexed by OA code, one column per single year.
        age_cols (list): the single-year column labels, from config scot_age_lst.

    Returns:
        pd.DataFrame: indexed by OA code, one column per bin in ew.AGE_BINS.
    """
    start = pd.Series({c: min(_age_number(c) // 5 * 5, _OLDEST_BIN) for c in age_cols})
    names = {s: ("90+" if s == _OLDEST_BIN else f"{s}-{s + 4}") for s in start.unique()}
    binned = age_df[age_cols].T.groupby(start.map(names)).sum().T
    return binned.reindex(columns=ew.AGE_BINS, fill_value=0)


def _assert_unique_oas(name, codes):
    """Raise ValueError naming the OA codes that appear more than once in ``codes``."""
    repeated = sorted(set(codes[codes.duplicated(keep=False)].astype(str)))
    if repeated:
        raise ValueError(f"{name} repeats {len(repeated)} OA code(s), e.g. {repeated[:10]}")


def build_scotland_df(pop, pwc, oa_la, age, disability, urb_rur, age_cols):
    """Join the Scotland inputs by OA code into one row per OA.

    Args:
        pop (pd.DataFrame): usual population, indexed by OA (All people, Males, Females).
        pwc (gpd.GeoDataFrame): centroids with column "code" (EPSG:27700).
        oa_la (pd.DataFrame): oa11cd, council_code and ladnm, one row per OA.
        age (pd.DataFrame): QS103 as read by di.read_scottish_age.
        disability (pd.DataFrame): OA11CD and the three disab_ columns.
        urb_rur (pd.DataFrame): OA2011 and urb_rur_class.
        age_cols (list): single-year age column labels.

    Returns:
        gpd.GeoDataFrame: in the layout SDG_eng_wales.calculate expects (LAD11CD and LAD11NM
            both hold the local authority name).

    Raises:
        ValueError: if any table repeats an OA code, there are no centroids, fewer than 99.9 % of
            the OAs have a centroid, or the centroids are not in EPSG:27700.
    """
    if len(pwc) == 0:
        raise ValueError("The centroid table is empty")
    if pwc.crs is None or pwc.crs.to_epsg() != 27700:
        raise ValueError(f"Centroids must be in EPSG:27700, got {pwc.crs}")
    _assert_unique_oas("Centroid table", pwc["code"])
    _assert_unique_oas("OA to council lookup", oa_la["oa11cd"])
    _assert_unique_oas("Age table", age[age.columns[1]])
    _assert_unique_oas("Disability table", disability["OA11CD"])
    _assert_unique_oas("Urban/rural table", urb_rur["OA2011"])

    df = pop.rename(columns={"All people": "pop_count", "Males": "males_pop",
                             "Females": "fem_pop"})
    df.index.name = "OA11CD"
    df = df.reset_index()

    centroids = pwc[["code", "geometry"]]
    df = df.merge(centroids, left_on="OA11CD", right_on="code", how="left",
                  validate="one_to_one").drop(columns="code")
    no_centroid = df["geometry"].isna()
    coverage = 1 - no_centroid.mean() if len(df) else 0.0
    if coverage < MIN_CENTROID_COVERAGE:
        raise ValueError(f"Only {coverage:.2%} of OAs have a centroid "
                         f"(need {MIN_CENTROID_COVERAGE:.1%}): {int(no_centroid.sum())} missing")
    if no_centroid.any():
        logger.warning("%d OAs have no centroid and count as unserved", no_centroid.sum())

    lookup = oa_la.rename(
        columns={"oa11cd": "OA11CD", "ladnm": "LAD11NM"})
    lookup = lookup[["OA11CD", "council_code", "LAD11NM"]]
    df = df.merge(lookup, on="OA11CD", how="left", validate="one_to_one")
    no_la = df["LAD11NM"].isna()
    if no_la.any():
        raise ValueError("OAs with no council in the OA to council lookup: "
                         f"{sorted(df.loc[no_la, 'OA11CD'])}")
    df["LAD11CD"] = df["LAD11NM"]

    age_df = age.set_index(age.columns[1])  # first data column holds the OA code
    binned = _bin_ages(age_df, age_cols)
    binned.index.name = "OA11CD"
    df = df.merge(binned.reset_index(), on="OA11CD", how="left", validate="one_to_one")
    disab_cols = ["disab_ltd_lot", "disab_ltd_little", "disab_not_ltd"]
    df = df.merge(disability, on="OA11CD", how="left", validate="one_to_one")
    df = df.merge(urb_rur[["OA2011", "urb_rur_class"]], left_on="OA11CD", right_on="OA2011",
                  how="left", validate="one_to_one").drop(columns="OA2011")
    # An OA absent from a census table has no people in it for that table
    fill = ew.AGE_BINS + disab_cols
    missing = df[fill].isna().any(axis=1)
    if missing.any():
        logger.warning("%d OAs missing from the age or disability table", missing.sum())
    df[fill] = df[fill].fillna(0)
    if df["urb_rur_class"].isna().any():
        logger.warning("%d OAs have no urban/rural class", df["urb_rur_class"].isna().sum())
    return gpd.GeoDataFrame(df, geometry="geometry", crs=pwc.crs)


def read_oa_la(oa_la_path, council_names_path):
    """Read the NRS 2011 OA to council index as oa11cd, council_code and ladnm.

    Args:
        oa_la_path (str): OA_TO_HIGHER_AREAS (OutputArea2011Code, CouncilArea2011Code).
        council_names_path (str): CouncilArea2011Code to CouncilArea2011Name.
    """
    oa_la = pd.read_csv(di.path_or_url(oa_la_path), encoding="ISO-8859-1",
                        usecols=["OutputArea2011Code", "CouncilArea2011Code"])
    names = pd.read_csv(di.path_or_url(council_names_path), encoding="ISO-8859-1",
                        usecols=["CouncilArea2011Code", "CouncilArea2011Name"])
    oa_la = oa_la.merge(names, on="CouncilArea2011Code", how="left")
    return oa_la.rename(columns={"OutputArea2011Code": "oa11cd",
                                 "CouncilArea2011Code": "council_code",
                                 "CouncilArea2011Name": "ladnm"})


def scale_to_mid2011(df, mid2011):
    """Scale every OA count so each council's total equals its NRS mid-2011 estimate.

    factor = mid-2011 total (under the council's 2011 code) / sum of the OA census
    counts in the council. Counts stay floats.

    Raises:
        ValueError: if a council is not in the workbook or repeats in it, has mid-2011 people but
            no census people to scale up, or has a factor outside SCALE_FACTOR_RANGE.
    """
    _assert_unique_oas("The mid-2011 table", mid2011["code"])
    mid = dict(zip(mid2011["code"], mid2011["total"]))
    df = df.copy()
    df[_SCALED_COLS] = df[_SCALED_COLS].astype(float)
    census = df.groupby("council_code")["pop_count"].sum()
    factors = {}
    for code, census_total in census.items():
        if code not in mid:
            raise ValueError(f"Council {code} is not in the NRS mid-2011 workbook")
        if census_total == 0:
            if mid[code] > 0:
                raise ValueError(f"Council {code} has mid-2011 population {mid[code]} but a "
                                 "census total of 0, so it cannot be scaled")
            factors[code] = 0.0
        else:
            factors[code] = mid[code] / census_total
    low, high = SCALE_FACTOR_RANGE
    scaled = {c: f for c, f in factors.items() if census[c] != 0}
    out_of_range = {c: round(f, 4) for c, f in scaled.items() if not low <= f <= high}
    if out_of_range:
        raise ValueError(f"Council scale factors {out_of_range} are outside the allowed range "
                         f"{low} to {high}")
    if scaled:
        logger.info("Council scale factors range from %.4f to %.4f",
                    min(scaled.values()), max(scaled.values()))
    factor = df["council_code"].map(factors)
    df[_SCALED_COLS] = df[_SCALED_COLS].mul(factor, axis=0)
    return df


def _parse_args(argv):
    out_default = os.path.join(CONFIG["data_output"], CONFIG["outfile_sc"])
    parser = argparse.ArgumentParser(description="SDG 11.2.1 Scotland")
    parser.add_argument("--stops", default=DEFAULT_STOPS_PATH)
    parser.add_argument("--pwc", default=DEFAULT_PWC_PATH)
    parser.add_argument("--oa-la", default=DEFAULT_OA_LA_PATH)
    parser.add_argument("--council-names", default=DEFAULT_COUNCIL_NAMES_PATH,
                        help="council code to name lookup, used with the NRS 2011 --oa-la")
    parser.add_argument("--output", default=out_default)
    return parser.parse_args(argv)


def main(argv=None):
    """Read the inputs, run the shared calculation and write the results CSV."""
    start_time = time.time()
    args = _parse_args(argv)

    bus_hss = train_hss = None
    if CONFIG.get("use_highly_serviced", False):
        bus_hss, train_hss = ew.load_highly_serviced(BUS_HSS_PATH, TRAIN_HSS_PATH)

    stops_df = di.read_file_if_exists(args.stops, lambda path: di.feath_to_df("Stops", path))
    pwc = di.read_file_if_exists(args.pwc, gpd.read_file)
    if len(stops_df) == 0:
        raise ValueError(f"The stops file {args.stops} has no rows")
    if len(pwc) == 0:
        raise ValueError(f"The centroid file {args.pwc} has no rows")
    pwc = pwc.to_crs(CONFIG["default_crs"])
    oa_la = read_oa_la(args.oa_la, args.council_names)

    path, opts = di.input_spec(CONFIG, "sc_usual_pop")
    pop = di.read_usual_pop_scotland(path, **opts)
    path, opts = di.input_spec(CONFIG, "sc_age")
    age = di.read_scottish_age(path, **opts)
    path, opts = di.input_spec(CONFIG, "sc_disability")
    disability = di.read_disability_scotland(path, **opts)
    path, opts = di.input_spec(CONFIG, "sc_urban_rural")
    urb_rur = di.read_urb_rur_class_scotland(path, **opts)

    path, opts = di.input_spec(CONFIG, "sc_mid2011")
    mid2011 = di.read_nrs_mid2011(path, **opts)

    sc_df = build_scotland_df(pop, pwc, oa_la, age, disability, urb_rur, CONFIG["scot_age_lst"])
    sc_df = scale_to_mid2011(sc_df, mid2011)
    results = ew.calculate(sc_df, stops_df, CONFIG, bus_hss=bus_hss, train_hss=train_hss)

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    results.to_csv(args.output, index=False)
    print(f"Time taken is {time.time() - start_time:.2f} seconds")


if __name__ == "__main__":
    main()
