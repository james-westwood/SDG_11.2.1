"""Real-data check for the 2011 population estimates (TASK-03). Run with `pytest -m data`.

Skips when the ONS SAPE10DT*.xls files are not in data/population_estimates/2002-2012/.
The DuckDB parse cache is written to its default location (gitignored, under data/);
the output workbook goes to a tmp dir.
"""
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.data

EW_PERSONS_2011 = 56_075_912
EW_OA_COUNT = 181_408


@pytest.fixture(scope="module")
def sheets(tmp_path_factory):
    folder = REPO_ROOT / "data/population_estimates/2002-2012"
    if len(list(folder.glob("*.xls"))) < 10:
        pytest.skip("ONS SAPE10DT*.xls files not present in data/population_estimates/2002-2012")
    import pre_processing.pop_estimates_pre_process as pe
    out = tmp_path_factory.mktemp("pe") / "pop_estimate_2011.xlsx"
    pe.main(input_dir=folder, db_path=folder / "pop_est_2002-2012.db",
            output_path=out, year=2011)
    return {n: pd.read_excel(out, sheet_name=f"Mid-2011 {n}", header=4)
            for n in ("Persons", "Males", "Females")}


def test_oa_row_count(sheets):
    assert len(sheets["Persons"]) == EW_OA_COUNT
    assert sheets["Persons"]["OA11CD"].is_unique


def test_persons_total_within_half_percent_of_census_estimate(sheets):
    total = sheets["Persons"]["All Ages"].sum()
    assert abs(total - EW_PERSONS_2011) / EW_PERSONS_2011 < 0.005


def test_males_plus_females_equal_persons_total_and_per_oa(sheets):
    p, m, f = (sheets[k].set_index("OA11CD").sort_index() for k in ("Persons", "Males", "Females"))
    assert m["All Ages"].sum() + f["All Ages"].sum() == p["All Ages"].sum()
    assert ((m["All Ages"] + f["All Ages"]) == p["All Ages"]).all()


def test_age_columns_sum_to_all_ages(sheets):
    import yaml
    with open("config.yaml") as fh:
        ages = [str(a) for a in yaml.safe_load(fh)["age_lst"]]
    p = sheets["Persons"].copy()
    p.columns = [str(c) for c in p.columns]
    assert (p[ages].sum(axis=1) == p["All Ages"]).all()
