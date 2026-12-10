"""Single entry point for the SDG 11.2.1 pipeline, run from the repo root.

    .venv/bin/python src/main.py                        # countries from config.yaml
    .venv/bin/python src/main.py --countries eng_wales
    .venv/bin/python src/main.py --las E06000001,E06000002

Stages, in order: data check (scripts/fetch_data.py), timetables (if config
run_timetables), population estimates and E&W pre-processing (each skipped when
its output exists), then one run per country. Importing this module runs nothing.
"""

import argparse
import importlib.util
import logging
import runpy
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

# Add the src folder to the Python import path, so the flat pipeline modules import
sys.path.append(str(Path(__file__).resolve().parent))

POP_ESTIMATE_PATH = Path("data/population_estimates/2011/pop_estimate_2011.xlsx")
EW_PREPROCESSED_PATH = Path("data/eng_wales_preprocessed/ew_df.geojson")
BUS_HSS_PATH = Path("data/england_bus_timetable/bus_highly_serviced_stops.feather")
TRAIN_HSS_PATH = Path("data/england_train_timetable/train_highly_serviced_stops.feather")

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def load_config() -> dict:
    with open(REPO_ROOT / "config.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def check_data() -> list[str]:
    """Return the automatic input paths that are missing, from scripts/fetch_data.py."""
    spec = importlib.util.spec_from_file_location(
        "fetch_data", REPO_ROOT / "scripts" / "fetch_data.py")
    fetch_data = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fetch_data)
    return fetch_data.missing_inputs()


def run_timetables() -> None:
    """Build the bus and train highly serviced stops, unless they already exist."""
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

    eng_wales_pre_process.main()


def run_country(name: str, las: str | None) -> None:
    if name == "eng_wales":
        import SDG_eng_wales  # lazy: imports the E&W pipeline only when it runs

        SDG_eng_wales.main(["--las", las] if las else [])
    else:
        runpy.run_module(f"SDG_{name}", run_name="__main__")


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Run the SDG 11.2.1 pipeline.")
    parser.add_argument("--countries", help="comma-separated countries, overriding config.yaml")
    parser.add_argument("--las", help="comma-separated LA codes, passed to the E&W run")
    args = parser.parse_args(argv)

    config = load_config()
    if args.countries:
        countries = args.countries.split(",")
    else:
        countries = config.get("countries", ["eng_wales"])

    logger.info("Checking input data")
    missing = check_data()
    if missing:
        logger.error(f"{len(missing)} input(s) missing, run scripts/fetch_data.py --check")
        for path in missing:
            logger.error(f"  missing: {path}")
        return 1

    if config.get("run_timetables", False):
        logger.info("Running timetables")
        run_timetables()

    if not POP_ESTIMATE_PATH.exists():
        logger.info("Running population estimates pre-processing")
        run_pop_estimates()
    else:
        logger.info("Population estimates already exist, skipping")

    if not EW_PREPROCESSED_PATH.exists():
        logger.info("Running England and Wales pre-processing")
        run_ew_pre_process()
    else:
        logger.info("England and Wales pre-processing output already exists, skipping")

    logger.info("Running country specific pipelines")
    for country in countries:
        logger.info(f"Running pipeline for {country}")
        run_country(country, args.las)

    logger.info("Pipeline complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
