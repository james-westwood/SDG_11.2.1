"""FIX-01: pop_estimates_pre_process.main must reject Sex codes other than 1 or 2 and an
OA11CD that appears in more than one regional file. Fixtures are mutated copies in tmp_path.
"""
import pandas as pd
import pytest

import pre_processing.pop_estimates_pre_process as pe  # noqa: E402
from tests.fixtures import pop_estimates_fixture as fx


def run(tmp_path):
    inp = fx.write_input_dir(tmp_path / "in")
    out = tmp_path / "out" / "pop_estimate_2011.xlsx"
    out.parent.mkdir()
    return pe.main(input_dir=inp, db_path=tmp_path / "c" / "p.db", output_path=out, year=2011)


def test_good_fixture_still_passes(tmp_path):
    assert run(tmp_path).exists()


def test_sex_code_3_raises_naming_oa(tmp_path, monkeypatch):
    orig = fx.year_sheet

    def bad(region, year):
        df = orig(region, year)
        if region == "London":
            df.loc[(df["OA11CD"] == "E00000002") & (df["Sex"] == 2), "Sex"] = 3
        return df
    monkeypatch.setattr(fx, "year_sheet", bad)
    with pytest.raises(ValueError, match="E00000002"):
        run(tmp_path)


def test_sex_code_0_raises(tmp_path, monkeypatch):
    orig = fx.year_sheet

    def bad(region, year):
        df = orig(region, year)
        if region == "Wales":
            df.loc[df["Sex"] == 1, "Sex"] = 0
        return df
    monkeypatch.setattr(fx, "year_sheet", bad)
    with pytest.raises(ValueError, match="W00000001"):
        run(tmp_path)


def test_oa_in_two_regional_files_raises_naming_oa(tmp_path, monkeypatch):
    orig = fx.year_sheet

    def bad(region, year):
        df = orig(region, year)
        if region == "Wales":  # London's E00000001 also appears in the Wales workbook
            extra = orig("London", year)
            extra = extra[extra["OA11CD"] == "E00000001"]
            df = pd.concat([df, extra], ignore_index=True)
        return df
    monkeypatch.setattr(fx, "year_sheet", bad)
    with pytest.raises(ValueError, match="E00000001"):
        run(tmp_path)
