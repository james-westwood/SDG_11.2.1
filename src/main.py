"""Single entry point for the SDG 11.2.1 pipeline, run from the repo root.

    .venv/bin/python src/main.py                        # countries from config.yaml
    .venv/bin/python src/main.py --countries eng_wales
    .venv/bin/python src/main.py --las E06000001,E06000002

Stages, in order: data check (scripts/fetch_data.py), timetables (if config
run_timetables), population estimates and E&W pre-processing (each run when its
output is missing or an input is newer, otherwise skipped), then one run per
country, then the UK table (src/uk_table.py) and the SDG format files (src/sdg_format.py),
each rerun only when its output is missing or an input is newer. Importing this module runs
nothing.
"""

import argparse
import importlib.util
import logging
import os
import runpy
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

# Add the src folder to the Python import path, so the flat pipeline modules import
sys.path.append(str(Path(__file__).resolve().parent))

import vintage  # noqa: E402  (flat module in src/)

POP_ESTIMATE_PATH = Path("data/population_estimates/2011/pop_estimate_2011.xlsx")
POP_INPUT_DIR = Path("data/population_estimates/2002-2012")
# E&W inputs other than the population workbook (data_sources.md); a directory counts by its newest file
EW_INPUT_PATHS = [
    Path("data/LA_shp/2011"),
    Path("data/oa_la_mapping/2011"),
    Path("data/Output_Areas__December_2011__Boundaries_EW_BGC.csv"),
    Path("data/pop_weighted_centroids/2011"),
    Path("data/disability_status/nomis_QS303.csv"),
    Path("data/RUC11_OA11_EW.csv"),
]
EW_PREPROCESSED_PATH = Path("data/eng_wales_preprocessed/ew_df.geojson")
BUS_HSS_PATH = Path("data/england_bus_timetable/bus_highly_serviced_stops.feather")
TRAIN_HSS_PATH = Path("data/england_train_timetable/train_highly_serviced_stops.feather")
# Nation results (inputs of uk_table), the UK table, and the SDG data team files
NATION_RESULT_PATHS = [
    Path("data/data_output/SDG_11.2.1_results.csv"),
    Path("data/data_output/SC_results.csv"),
    Path("data/data_output/NI_results.csv"),
]
UK_TABLE_PATH = Path("data/data_output/SDG_11.2.1_UK_2011.csv")
SDG_FORMAT_PATH = Path("data/data_output/sdg_format/indicator_11-2-1.csv")
# These are the current vintage; input_vintage 2011 resolves its own via src/vintage.py

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def load_config() -> dict:
    with open(REPO_ROOT / "config.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def newest_mtime_ns(path: Path) -> int | None:
    """Modification time in ns of a file, or the newest file inside a directory. None if missing."""
    if path.is_dir():
        return max((p.stat().st_mtime_ns for p in path.rglob("*") if p.is_file()), default=None)
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return None


def stage_reason(output: Path, inputs: list[Path]) -> str | None:
    """Why a stage must run: its output is missing, or an input is newer. None means skip."""
    out_mtime = newest_mtime_ns(output)
    if out_mtime is None:
        return f"{output} is missing"
    newer = [p for p in inputs if (mtime := newest_mtime_ns(p)) is not None and mtime > out_mtime]
    if newer:
        return "newer input(s): " + ", ".join(str(p) for p in newer)
    return None


def check_data() -> list[str]:
    """Return the automatic input paths that are missing, from scripts/fetch_data.py."""
    spec = importlib.util.spec_from_file_location(
        "fetch_data", REPO_ROOT / "scripts" / "fetch_data.py")
    fetch_data = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fetch_data)
    return fetch_data.missing_inputs()


def run_timetables() -> None:
    """Build the bus and train highly serviced stops, unless they already exist (current vintage)."""
    for mode, module, hss_path in (
        ("bus", "time_table.SDG_bus_timetable", BUS_HSS_PATH),
        ("train", "time_table.SDG_train_timetable", TRAIN_HSS_PATH),
    ):
        if hss_path.exists():
            logger.info(f"{mode} highly serviced stops already exist")
            continue
        logger.info(f"Running {mode} timetable pipeline")
        runpy.run_module(module, run_name="__main__")


def run_pop_estimates() -> None:
    from pre_processing import pop_estimates_pre_process

    pop_estimates_pre_process.main()


def run_ew_pre_process() -> None:
    from pre_processing import eng_wales_pre_process

    eng_wales_pre_process.main()  # loads config.yaml with the vintage applied


def run_uk_table() -> None:
    import data_vintage
    import uk_table  # lazy, as for the countries

    config = vintage.apply(load_config())
    paths = vintage.resolve_paths(config)
    ew, scotland, ni = paths["nation_results"]
    uk_table.main({uk_table.EW: ew, uk_table.SCOTLAND: scotland, uk_table.NI: ni},
                  paths["uk_table"], notes=data_vintage.gather_notes(config))


def run_sdg_format() -> None:
    import data_vintage
    import sdg_format  # lazy, as for the countries

    config = vintage.apply(load_config())
    paths = vintage.resolve_paths(config)
    sdg_format.main(paths["uk_table"], os.path.dirname(paths["sdg_format"]),
                    notes=data_vintage.gather_notes(config))


def run_country(name: str, las: str | None) -> None:
    if name == "eng_wales":
        import SDG_eng_wales  # lazy: imports the E&W pipeline only when it runs

        SDG_eng_wales.main(["--las", las] if las else [])
    elif name == "scotland":
        import SDG_scotland  # lazy, as for E&W

        SDG_scotland.main([])  # explicit argv: main() must not parse main.py's own sys.argv
    elif name == "northern_ireland":
        import SDG_northern_ireland  # lazy, as for E&W

        SDG_northern_ireland.main([])  # explicit argv, as for Scotland
    else:
        runpy.run_module(f"SDG_{name}", run_name="__main__")


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Run the SDG 11.2.1 pipeline.")
    parser.add_argument("--countries", help="comma-separated countries, overriding config.yaml")
    parser.add_argument("--las", help="comma-separated LA codes, passed to the E&W run")
    args = parser.parse_args(argv)

    config = vintage.apply(load_config())
    paths = vintage.resolve_paths(config)
    is_2011 = paths["vintage_label"] == "2011"
    if args.countries:
        countries = args.countries.split(",")
    else:
        countries = config.get("countries", ["eng_wales"])
    if is_2011 and "northern_ireland" in countries:
        logger.info("input_vintage 2011: Northern Ireland has no 2011 timetable, "
                    f"keeping {paths['nation_results'][2]} (2026 data)")
        countries = [c for c in countries if c != "northern_ireland"]

    logger.info("Checking input data")
    missing = check_data()
    if missing:
        logger.error(f"{len(missing)} input(s) missing, run scripts/fetch_data.py --check")
        for path in missing:
            logger.error(f"  missing: {path}")
        return 1

    if is_2011:
        # The NPTDR files are built by the TASK-28/29 scripts, never by the 2026 feeds
        missing_2011 = [p for p in (paths["stops"], paths["bus_hss"], paths["train_hss"])
                        if not os.path.exists(p)]
        if missing_2011:
            raise FileNotFoundError(
                "input_vintage 2011 needs the NPTDR files under data/nptdr_2011 "
                f"(TASK-28, TASK-29), missing: {missing_2011}")
    elif config.get("run_timetables", False):
        logger.info("Running timetables")
        run_timetables()

    if is_2011:
        ew_preprocessed_path = Path(paths["ew_preprocessed_dir"]) / "ew_df.geojson"
        nation_result_paths = [Path(p) for p in paths["nation_results"]]
        uk_table_path = Path(paths["uk_table"])
        sdg_format_path = Path(paths["sdg_format"])
    else:
        ew_preprocessed_path = EW_PREPROCESSED_PATH
        nation_result_paths = NATION_RESULT_PATHS
        uk_table_path = UK_TABLE_PATH
        sdg_format_path = SDG_FORMAT_PATH
    pop_reason = stage_reason(POP_ESTIMATE_PATH, sorted(POP_INPUT_DIR.glob("*.xls")))
    pop_rebuilt = False
    if pop_reason:
        logger.info(f"Running population estimates pre-processing: {pop_reason}")
        before = newest_mtime_ns(POP_ESTIMATE_PATH)
        run_pop_estimates()
        pop_rebuilt = newest_mtime_ns(POP_ESTIMATE_PATH) != before
    else:
        logger.info("Population estimates are up to date, skipping")

    ew_reason = stage_reason(ew_preprocessed_path, [POP_ESTIMATE_PATH, *EW_INPUT_PATHS])
    if ew_reason is None and pop_rebuilt:
        ew_reason = "population workbook was rebuilt in this run"
    if ew_reason:
        logger.info(f"Running England and Wales pre-processing: {ew_reason}")
        run_ew_pre_process()
    else:
        logger.info("England and Wales pre-processing output is up to date, skipping")

    logger.info("Running country specific pipelines")
    for country in countries:
        logger.info(f"Running pipeline for {country}")
        run_country(country, args.las)

    uk_reason = stage_reason(uk_table_path, nation_result_paths)
    if uk_reason:
        logger.info(f"Running UK table: {uk_reason}")
        run_uk_table()
    else:
        logger.info("UK table is up to date, skipping")

    fmt_reason = stage_reason(sdg_format_path, [uk_table_path])
    if fmt_reason is None and uk_reason:
        fmt_reason = "UK table was rebuilt in this run"
    if fmt_reason:
        logger.info(f"Running SDG format: {fmt_reason}")
        run_sdg_format()
    else:
        logger.info("SDG format output is up to date, skipping")

    print(f"UK table: {uk_table_path}")
    print(f"SDG format: {sdg_format_path}")
    logger.info("Pipeline complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
