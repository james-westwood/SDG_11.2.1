"""Real-data check for the England and Wales calculation (TASK-05). Run with `pytest -m data`.

Needs TASK-04 output data/eng_wales_preprocessed/ew_df.geojson and NaPTAN data/stops/Stops.feather;
skips otherwise. Run under the memory cap (CLAUDE.md rule 5). Writes only to a tmp dir.
"""
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
EW_DF = REPO_ROOT / "data/eng_wales_preprocessed/ew_df.geojson"
STOPS = REPO_ROOT / "data/stops/Stops.feather"
LA = "E06000001"  # Hartlepool

pytestmark = [pytest.mark.data, pytest.mark.slow]


def test_single_la_run_total_population_matches_task04_output(tmp_path):
    if not EW_DF.exists() or not STOPS.exists():
        pytest.skip("TASK-04 ew_df.geojson and NaPTAN Stops.feather not present")
    import SDG_eng_wales as sdg
    out = tmp_path / "results.csv"
    sdg.main(["--las", LA, "--ew-df", str(EW_DF), "--stops", str(STOPS), "--output", str(out)])

    ew = gpd.read_file(EW_DF, ignore_geometry=True, columns=["LAD11CD", "LAD11NM", "pop_count"])
    la = ew[ew.LAD11CD == LA]
    assert len(la) > 0
    res = pd.read_csv(out)
    assert set(res["Local Authority"]) == set(la.LAD11NM.unique())
    total = res[res["Sex"].isna() & res["Age"].isna() & res["Disability Status"].isna()
                & res["Urban/Rural"].isna() & res["Series"].isna()
                & (res["Unit Measure"] == "individual")]
    assert float(total["Value"].iloc[0]) == la.pop_count.sum()
    served = res[res["Sex"].isna() & res["Age"].isna() & res["Disability Status"].isna()
                 & res["Urban/Rural"].isna() & (res["Series"] == "Served")
                 & (res["Unit Measure"] == "individual")]
    assert 0 <= float(served["Value"].iloc[0]) <= la.pop_count.sum()
