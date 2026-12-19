# Core imports
import glob
import os
import sys
import logging

# Third party imports
import pandas as pd
import geopandas as gpd
import yaml

# add the parent directory to the path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# set up logging
PreProcessLogger = logging.getLogger(__name__)

# Create a console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)

# Module imports
import data_ingest as di
import data_transform as dt
import data_valid_clean as dvc
import geospatial_mods as gs
import join_coverage as jc
import vintage


def load_config():
    """Loads config.yaml from the current working directory."""
    with open(os.path.join(os.getcwd(), "config.yaml"),
              encoding="utf-8") as yamlfile:
        return vintage.apply(yaml.load(yamlfile, Loader=yaml.FullLoader))


def get_year_col_names(calculation_year):
    lad_code_col = f'LAD{calculation_year[-2:]}CD'
    lad_name_col = f'LAD{calculation_year[-2:]}NM'
    return lad_code_col, lad_name_col


def _norm_name(series):
    """Normalises names for joining: case and surrounding/repeated space."""
    return (series.astype(str).str.strip().str.replace(r"\s+", " ", regex=True)
            .str.lower())


def _fmt_codes(codes, limit=20):
    """Comma separated codes, truncated to the first ``limit``."""
    codes = sorted(str(c) for c in codes)
    text = ", ".join(codes[:limit])
    return text + f" ... ({len(codes)} in total)" if len(codes) > limit else text


def _assert_unique_oa(df, source):
    """Raises ValueError naming the OA11CD values that appear more than once."""
    dups = df.loc[df["OA11CD"].duplicated(keep=False), "OA11CD"].unique()
    if len(dups):
        raise ValueError(f"Duplicate OA11CD in {source}: {_fmt_codes(dups)}")


def _check_age_lst(age_lst):
    """The age columns must be exactly '0'..'89','90+', in order."""
    expected = [str(i) for i in range(90)] + ['90+']
    if [str(a) for a in age_lst] != expected:
        raise ValueError("config age_lst must be exactly '0' to '89' then "
                         f"'90+' in order, got {list(age_lst)}")


# ---------------------------------------
# Load and process each input in turn
# ---------------------------------------
def load_stops(config):
    """Highly serviced bus and train stops (from the timetable feathers)
    plus tram and metro stops from NAPTAN, as a GeoDataFrame, or None if the
    timetable feathers are missing.

    Highly serviced bus and train stops are created from SDG_bus_timetable
    and SDG_train_timetable. Metros and trams are added from NAPTAN as we
    dont have timetable data for these stops. Hence, they wont be highly
    serviced.
    """
    bus_in_dir = config['bus_in_dir']
    train_in_dir = config['train_in_dir']
    bus_file = os.path.join(bus_in_dir, 'bus_highly_serviced_stops.feather')
    train_file = os.path.join(train_in_dir,
                              'train_highly_serviced_stops.feather')
    missing = [f for f in (bus_file, train_file) if not os.path.exists(f)]
    if missing:
        PreProcessLogger.warning(
            f"Skipping stops: highly serviced stop files missing: {missing}")
        return None

    highly_serviced_bus_stops = di.feath_to_df('bus_highly_serviced_stops',
                                               bus_in_dir)
    highly_serviced_train_stops = di.feath_to_df(
        'train_highly_serviced_stops', train_in_dir)

    # Get Tram data
    naptan_df = di.get_stops_file(url=config["naptan_api"],
                                  dir=os.path.dirname(
                                      vintage.resolve_paths(config)["stops"]))

    # Isolating the tram and metro stops
    tram_metro_stops = naptan_df[naptan_df.StopType.isin(["PLT", "MET",
                                                          "TMU"])]

    # Take only active, pending or new stops
    tram_metro_stops = (
        tram_metro_stops[tram_metro_stops['Status'].isin(['active',
                                                          'pending',
                                                          'new'])]
    ).copy()

    # Add a column for transport mode
    tram_metro_stops['transport_mode'] = 'tram_metro'
    highly_serviced_bus_stops['transport_mode'] = 'bus'
    highly_serviced_train_stops['transport_mode'] = 'train'

    # Add a column for stop capacity type
    # Buses are low capcity
    # Trains are high capacity; trams and metros are low capacity (user decision 2026-12-19,
    # as time_table_utils.add_stop_capacity_type)
    tram_metro_stops['capacity_type'] = 'low'
    highly_serviced_bus_stops['capacity_type'] = 'low'
    highly_serviced_train_stops['capacity_type'] = 'high'

    # Standardise dataset columns for union
    column_renamer = {"NaptanCode": "station_code",
                      "Easting": "easting",
                      "Northing": "northing"}

    column_filter = ["station_code", "easting", "northing",
                     "transport_mode", "capacity_type"]

    tram_metro_stops.rename(columns=column_renamer, inplace=True)
    tram_metro_stops = tram_metro_stops[column_filter]

    highly_serviced_bus_stops.rename(columns=column_renamer, inplace=True)
    highly_serviced_bus_stops = highly_serviced_bus_stops[column_filter]

    # Train stations have a CRS code, not a NaPTAN code
    highly_serviced_train_stops.rename(
        columns={**column_renamer, "crs_code": "station_code"}, inplace=True)
    highly_serviced_train_stops = highly_serviced_train_stops[column_filter]

    # Merge into one dataframe
    filtered_stops_df = pd.concat([highly_serviced_bus_stops,
                                   highly_serviced_train_stops,
                                   tram_metro_stops])

    # Convert to geopandas df
    return gs.geo_df_from_pd_df(pd_df=filtered_stops_df,
                                geom_x='easting',
                                geom_y='northing',
                                crs=config["default_crs"])


def load_la(data_dir, config):
    """England and Wales local authorities (code, name, geometry)."""
    calculation_year = str(config["calculation_year"])

    # Local authority shapefile covers the UK so extracting just shapefile
    # for england, wales and scotland.
    uk_la_path = di.get_shp_abs_path(
        dir=os.path.join(data_dir, "LA_shp", calculation_year))
    uk_la_file = di.geo_df_from_geospatialfile(path_to_file=uk_la_path)

    # Uppercase the column names - in 2011 they are lowercase
    dvc.uppercase_column_names(uk_la_file)

    lad_code_col, lad_name_col = get_year_col_names(calculation_year)
    required_columns = [lad_code_col, lad_name_col, 'geometry']
    dvc.check_required_columns(uk_la_file, required_columns)

    # Keep only england and wales local authorities
    ew_la_df = uk_la_file[uk_la_file[lad_code_col].str.startswith(('E', 'W'))]
    return ew_la_df[required_columns]


def load_oa_la_lookup(data_dir, config):
    """Output area to local authority name lookup (first CSV in folder)."""
    lookup_year = str(config["ew_oa_lookup_year"])
    _, lad_name_col = get_year_col_names(lookup_year)
    paths = sorted(glob.glob(os.path.join(data_dir, "oa_la_mapping",
                                          lookup_year, "*.csv")))
    if not paths:
        raise FileNotFoundError(
            f"No csv in {os.path.join(data_dir, 'oa_la_mapping', lookup_year)}")
    lookup = pd.read_csv(paths[0], usecols=["OA11CD", lad_name_col])
    _assert_unique_oa(lookup, "the OA to local authority lookup")
    return lookup


def load_oa_boundaries(data_dir):
    """Output area to local authority code, from the boundaries csv."""
    ew_oa_boundaries_df = pd.read_csv(
        os.path.join(data_dir,
                     "Output_Areas__December_2011__Boundaries_EW_BGC.csv"),
        encoding="utf-8-sig")
    ew_oa_boundaries_df = ew_oa_boundaries_df[['OA11CD', 'LAD11CD']]
    _assert_unique_oa(ew_oa_boundaries_df, "the OA boundaries file")
    return ew_oa_boundaries_df


def _read_pop_sheet(path, sheet, usecols):
    return pd.read_excel(path, sheet_name=sheet, header=4,
                         usecols=usecols, engine="openpyxl")


def load_population(data_dir, config):
    """Population per OA: persons by age bin, plus total, male and female."""
    pop_year = str(config["population_year"])
    path = os.path.join(data_dir, "population_estimates", pop_year,
                        f"pop_estimate_{pop_year}.xlsx")
    age_lst = config['age_lst']
    _check_age_lst(age_lst)

    # Read one sheet at a time, only the columns needed
    cols = ["OA11CD", "All Ages"]
    persons = _read_pop_sheet(path, f"Mid-{pop_year} Persons",
                              lambda c: str(c) in cols + age_lst)
    persons.columns = persons.columns.astype(str)
    persons = persons.rename(columns={"All Ages": "pop_count"})
    males = _read_pop_sheet(path, f"Mid-{pop_year} Males", cols).rename(
        columns={"All Ages": "males_pop"})
    females = _read_pop_sheet(path, f"Mid-{pop_year} Females", cols).rename(
        columns={"All Ages": "fem_pop"})

    for name, sheet in (("persons", persons), ("males", males),
                        ("females", females)):
        _assert_unique_oa(sheet, f"the population {name} sheet")
    persons_nulls = persons.loc[persons.isna().any(axis=1), "OA11CD"]
    if len(persons_nulls):
        raise ValueError("Null population or age values for OA11CD: "
                         f"{_fmt_codes(persons_nulls)}")

    ew_pop_df = (persons.merge(males, on="OA11CD", how="left", validate="1:1")
                 .merge(females, on="OA11CD", how="left", validate="1:1"))

    # Group and reformat age data
    # Get a datframe limited to the data ages columns only
    ew_age_df = dt.slice_age_df(ew_pop_df, age_lst).copy()

    # Create a list of tuples of the start and finish indexes for the bins
    age_bins = dt.get_col_bins(age_lst)

    # get the ages in the age_df binned, and drop the original columns
    ew_age_df = dt.bin_pop_ages(ew_age_df, age_bins, age_lst)

    # Remove the same columns from original population data
    ew_pop_df = ew_pop_df.drop(age_lst, axis=1)

    # merging summed and grouped ages back into population df
    return pd.merge(ew_pop_df, ew_age_df, left_index=True, right_index=True)


def load_centroids(data_dir, config):
    """Population weighted centroids of the output areas."""
    centroid_year = str(config["centroid_year"])
    path = os.path.join(data_dir, 'pop_weighted_centroids', centroid_year)
    if os.path.isdir(path):
        path = di.get_shp_abs_path(path)
    # read directly: di.geo_df_from_geospatialfile relabels or reprojects
    ew_pop_wtd_centr_df = gpd.read_file(path)

    # The file's own CRS, before anything is relabelled with the config CRS
    crs = ew_pop_wtd_centr_df.crs
    if crs is None or crs.to_epsg() != 27700:
        raise ValueError("Population weighted centroids must be in EPSG:27700 "
                         f"(OSGB36 British National Grid), file CRS is {crs}")

    ew_pop_wtd_centr_df = ew_pop_wtd_centr_df[['OA11CD', 'geometry']]
    _assert_unique_oa(ew_pop_wtd_centr_df, "the population weighted centroids")
    return ew_pop_wtd_centr_df


def load_disability(data_dir):
    """Disability counts per OA, with database friendly column names."""
    ew_disability_df = pd.read_csv(
        os.path.join(data_dir, "disability_status", "nomis_QS303.csv"),
        header=5)

    # drop the column "mnemonic" as it seems to be a duplicate of the OA code
    # also "All categories: Long-term health problem or disability" is not
    # needed
    drop_lst = ["mnemonic",
                "All categories: Long-term health problem or disability"]
    ew_disability_df = ew_disability_df.drop(drop_lst, axis=1)

    # the col headers are database unfriendly. Defining their replacement names
    replacements = {
        "2011 output area": 'OA11CD',
        "Day-to-day activities limited a lot": "disab_ltd_lot",
        "Day-to-day activities limited a little": "disab_ltd_little",
        'Day-to-day activities not limited': "disab_not_ltd"}
    ew_disability_df = ew_disability_df.rename(columns=replacements)

    # the nomis export ends with footer lines that are not output areas
    ew_disability_df = ew_disability_df[
        ew_disability_df['OA11CD'].astype(str).str.match(r'^[EW]\d{8}$')]
    ew_disability_df = ew_disability_df.reset_index(drop=True)
    _assert_unique_oa(ew_disability_df, "the QS303 disability file")
    return ew_disability_df


def load_urb_rur(data_dir):
    """Urban or rural classification per OA."""
    ew_urb_rur_df = pd.read_csv(os.path.join(data_dir, 'RUC11_OA11_EW.csv'),
                                dtype={'OA11CD': 'str',
                                       'RUC11CD': 'str'})

    # These are the codes (RUC11CD) mapping to rural and urban descriptions
    urban_dictionary = {'A1': 'Urban major conurbation',
                        'C1': 'Urban city and town',
                        'B1': 'Urban minor conurbation',
                        'C2': 'Urban city and town in a sparse setting'}

    # mapping to a simple urban or rural classification
    _assert_unique_oa(ew_urb_rur_df, "the RUC11 file")
    blank = ew_urb_rur_df.loc[ew_urb_rur_df.RUC11CD.isna()
                              | (ew_urb_rur_df.RUC11CD.str.strip() == ""),
                              "OA11CD"]
    if len(blank):
        raise ValueError(f"Blank RUC11CD for OA11CD: {_fmt_codes(blank)}")
    ew_urb_rur_df["urb_rur_class"] = (
        ew_urb_rur_df.RUC11CD.map(lambda x: "urban"
                                  if x in urban_dictionary.keys()
                                  else "rural"))

    # We only want OA11CD and an urban/rurual classification
    return ew_urb_rur_df[['OA11CD', 'urb_rur_class']]


def _check_no_nulls(ew_df, ew_pop_df, ew_disability_df, lad_code_col,
                    lad_name_col):
    """Raises ValueError naming the OAs left without a local authority (code
    missing, or not in the shapefile), urban/rural class, population, age or
    disability values."""
    checks = {
        "local authority (LAD code missing or not in the shapefile)":
            [lad_code_col, lad_name_col],
        "urban/rural class (RUC11 blank or OA absent)": ["urb_rur_class"],
        "population or age values":
            [c for c in ew_pop_df.columns if c != "OA11CD"],
        "disability values":
            [c for c in ew_disability_df.columns if c != "OA11CD"],
    }
    for what, cols in checks.items():
        bad = ew_df.loc[ew_df[cols].isna().any(axis=1), "OA11CD"]
        if len(bad):
            raise ValueError(f"No {what} for OA11CD: {_fmt_codes(bad)}")


def _build_parts(data_dir, config, reports=None):
    """Reads and processes every input; returns the final dataframe and the
    local authority and disability dataframes that are also exported. When
    ``reports`` is a list, join coverage reports are appended to it."""
    _check_age_lst(config['age_lst'])

    PreProcessLogger.info('Processing local authority data')
    ew_la_df = load_la(data_dir, config)

    PreProcessLogger.info('Processing local authority to output area lookup')
    ew_oa_la_lookup_df = load_oa_la_lookup(data_dir, config)

    PreProcessLogger.info('Processing output area boundaries')
    ew_oa_boundaries_df = load_oa_boundaries(data_dir)

    PreProcessLogger.info('Processing population data')
    ew_pop_df = load_population(data_dir, config)

    PreProcessLogger.info('Processing population weighted centroids')
    ew_pop_wtd_centr_df = load_centroids(data_dir, config)

    PreProcessLogger.info('Processing disability data')
    ew_disability_df = load_disability(data_dir)

    PreProcessLogger.info('Processing rural urban classification data')
    ew_urb_rur_df = load_urb_rur(data_dir)

    PreProcessLogger.info('Creating final preprocessed dataset')
    lad_code_col, lad_name_col = get_year_col_names(
        str(config["calculation_year"]))
    lookup_name_col = get_year_col_names(
        str(config["ew_oa_lookup_year"]))[1]

    # Local authority names, by code, from the shapefile
    la_names = ew_la_df[[lad_code_col, lad_name_col]].drop_duplicates(
        lad_code_col)

    # Local authority code for each OA. The boundaries file gives it
    # directly; where it is absent, fall back to the lookup's name matched,
    # ignoring case and spacing, to the shapefile's names.
    oa_lad = ew_oa_boundaries_df
    fallback = ew_oa_la_lookup_df.copy()
    fallback['_key'] = _norm_name(fallback[lookup_name_col])
    names_key = la_names.assign(_key=_norm_name(la_names[lad_name_col]))
    fallback = fallback.merge(names_key[['_key', lad_code_col]],
                              on='_key', how='left')[
        ['OA11CD', lad_code_col]].rename(
        columns={lad_code_col: '_lad_fallback'})

    if reports is not None:
        base = ew_pop_wtd_centr_df["OA11CD"]
        for name, left, right in (
                ("oa_to_population", base, ew_pop_df["OA11CD"]),
                ("oa_to_centroids", ew_pop_df["OA11CD"], base),
                ("oa_to_ruc", base, ew_urb_rur_df["OA11CD"]),
                ("oa_to_disability", base, ew_disability_df["OA11CD"]),
                ("oa_to_la_lookup", base, ew_oa_la_lookup_df["OA11CD"])):
            jc.record_join(reports, config, left, right, name)

    # 1 output area centroids are the base: one row per OA
    ew_df = ew_pop_wtd_centr_df.merge(oa_lad, on="OA11CD", how='left',
                                      validate='1:1')
    ew_df = ew_df.merge(fallback, on="OA11CD", how='left', validate='1:1')
    ew_df[lad_code_col] = ew_df[lad_code_col].fillna(ew_df['_lad_fallback'])
    ew_df = ew_df.drop(columns='_lad_fallback')

    # 2 Rural urban classification
    ew_df = ew_df.merge(ew_urb_rur_df, on="OA11CD", how='left',
                        validate='1:1')

    # 3 Population data
    ew_df = ew_df.merge(ew_pop_df, on="OA11CD", how='left', validate='1:1')

    # 4 Disability data
    ew_df = ew_df.merge(ew_disability_df, on="OA11CD", how='left',
                        validate='1:1')

    # 5 local authority names (geometry not needed)
    ew_df = ew_df.merge(la_names, on=lad_code_col, how='left',
                        validate='m:1')

    _check_no_nulls(ew_df, ew_pop_df, ew_disability_df, lad_code_col,
                    lad_name_col)

    # Convert to geopandas df, centroids as the geometry
    ew_df = gpd.GeoDataFrame(ew_df, geometry='geometry',
                             crs=config["default_crs"])
    return ew_df, ew_la_df, ew_disability_df


def _input_files(data_dir, config):
    """Paths of the files behind each OA join, for the join coverage CSV."""
    lookup_year = str(config["ew_oa_lookup_year"])
    pop_year = str(config["population_year"])
    centroids = os.path.join(data_dir, "pop_weighted_centroids",
                             str(config["centroid_year"]))
    lookup = sorted(glob.glob(os.path.join(data_dir, "oa_la_mapping",
                                           lookup_year, "*.csv")))[:1]
    return {
        "oa_to_population": [os.path.join(
            data_dir, "population_estimates", pop_year,
            f"pop_estimate_{pop_year}.xlsx")],
        "oa_to_centroids": [centroids],
        "oa_to_ruc": [os.path.join(data_dir, "RUC11_OA11_EW.csv")],
        "oa_to_disability": [os.path.join(data_dir, "disability_status",
                                          "nomis_QS303.csv")],
        "oa_to_la_lookup": lookup,
    }


def build_ew_dataframe(data_dir="data", config=None, reports=None):
    """Joins population, disability, urban/rural and local authority data
    onto the population weighted centroids: one row per output area.

    Args:
        data_dir (str): folder laid out like data/.
        config (dict): contents of config.yaml (None loads ./config.yaml).
        reports (list, optional): when given, join coverage reports are
            appended and config["join_coverage"] minimum rates enforced.

    Returns:
        gpd.GeoDataFrame: one row per OA, centroid geometry in EPSG:27700.
    """
    config = config or load_config()
    return _build_parts(os.fspath(data_dir), config, reports)[0]


def main(config=None, data_dir="data", output_dir=None, skip_stops=False):
    """Runs the England and Wales pre-processing and writes the outputs."""
    config = config or load_config()
    data_dir = os.fspath(data_dir)
    output_dir = os.fspath(output_dir or
                           config["eng_wales_preprocessed_output"])
    di.make_non_existent_folder(output_dir)

    if skip_stops:
        PreProcessLogger.info('Skipping stops data')
    else:
        PreProcessLogger.info('Processing stops data')
        stops_geo_df = load_stops(config)
        if stops_geo_df is not None:
            stops_geo_df.to_file(os.path.join(output_dir,
                                              'stops_geo_df.geojson'),
                                 driver='GeoJSON', index=False)

    reports = []
    try:
        ew_df, ew_la_df, ew_disability_df = _build_parts(data_dir, config,
                                                         reports)
    finally:
        # Written even when a check fails, so the shortfall can be inspected
        if reports:
            jc.write_reports(
                reports,
                os.path.join(config["data_output"], "join_coverage.csv"),
                {"timetable_date": config.get("timetable_date", ""),
                 "input_files": _input_files(data_dir, config)})

    ew_la_df.to_file(os.path.join(output_dir, 'ew_la_df.geojson'),
                     driver='GeoJSON', index=False)
    ew_disability_df.to_feather(os.path.join(output_dir,
                                             'ew_disability_df.feather'))
    ew_df.to_file(os.path.join(output_dir, 'ew_df.geojson'),
                  driver='GeoJSON', index=False)

    PreProcessLogger.info('Preprocessing complete')


if __name__ == '__main__':
    main()
