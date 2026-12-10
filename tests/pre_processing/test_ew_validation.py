"""FIX-01: input and join validation in eng_wales_pre_process.build_ew_dataframe.

Each bad input is made by mutating a copy of the synthetic fixture in tmp_path (never
real data) and must raise ValueError naming the offending OA11CD (or, for CRS and
age_lst, naming what is wrong). Good fixtures must still pass.
"""
import copy
import glob

import geopandas as gpd
import openpyxl
import pandas as pd
import pytest

import pre_processing.eng_wales_pre_process as ew  # noqa: E402
from tests.fixtures import ew_pre_process_fixture as fx

DUP = "E00000002"      # an OA that exists in the fixture
LAD_FIX = "E00000003"  # an OA whose LAD only comes from the boundaries/lookup files


@pytest.fixture
def data_dir(tmp_path):
    return fx.write_inputs(tmp_path / "data")


@pytest.fixture
def config():
    return fx.load_config()


def build(data_dir, config):
    return ew.build_ew_dataframe(data_dir=data_dir, config=config)


def rewrite_csv(path, fn, encoding="utf-8"):
    df = pd.read_csv(path, encoding=encoding)
    df = fn(df)
    df.to_csv(path, index=False, encoding=encoding)


def dup_row(oa):
    return lambda df: pd.concat([df, df[df["OA11CD"] == oa]], ignore_index=True)


def drop_row(oa):
    return lambda df: df[df["OA11CD"] != oa].reset_index(drop=True)


def centroid_path(d):
    return glob.glob(str(d / "pop_weighted_centroids/2011/*.shp"))[0]


# ------------------------------------------------------------------ good input
def test_good_fixture_still_passes(data_dir, config):
    df = build(data_dir, config)
    assert len(df) == 4 and df["OA11CD"].is_unique


def test_lad_missing_from_boundaries_but_in_lookup_still_passes(data_dir, config):
    # the name fallback is documented behaviour; only a total absence must fail
    rewrite_csv(data_dir / "Output_Areas__December_2011__Boundaries_EW_BGC.csv",
                drop_row(LAD_FIX), encoding="utf-8-sig")
    df = build(data_dir, config)
    assert df.set_index("OA11CD").loc[LAD_FIX, "LAD11CD"] == "E06000002"


# ------------------------------------------------------------------ duplicates
def test_duplicate_oa_in_ruc11_raises(data_dir, config):
    rewrite_csv(data_dir / "RUC11_OA11_EW.csv", dup_row(DUP))
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_duplicate_oa_in_qs303_raises(data_dir, config):
    p = data_dir / "disability_status/nomis_QS303.csv"
    lines = p.read_text(encoding="utf-8").split("\n")
    line = next(ln for ln in lines if ln.startswith(f'"{DUP}"'))
    lines.insert(lines.index(line) + 1, line)
    p.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_duplicate_oa_in_boundaries_raises(data_dir, config):
    rewrite_csv(data_dir / "Output_Areas__December_2011__Boundaries_EW_BGC.csv",
                dup_row(DUP), encoding="utf-8-sig")
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_duplicate_oa_in_lookup_raises(data_dir, config):
    rewrite_csv(data_dir / "oa_la_mapping/2011/OA11_LSOA11_MSOA11_LAD11_EW_LU.csv",
                dup_row(DUP))
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_duplicate_oa_in_centroids_raises(data_dir, config):
    p = centroid_path(data_dir)
    g = gpd.read_file(p)
    g = pd.concat([g, g[g["OA11CD"] == DUP]], ignore_index=True)
    gpd.GeoDataFrame(g, geometry="geometry", crs="EPSG:27700").to_file(p)
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_duplicate_oa_in_population_raises(data_dir, config):
    p = data_dir / "population_estimates/2011/pop_estimate_2011.xlsx"
    wb = openpyxl.load_workbook(p)
    ws = wb["Mid-2011 Persons"]
    row = next(r for r in ws.iter_rows(min_row=6, values_only=True) if r[0] == DUP)
    ws.append(list(row))
    wb.save(p)
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


# ------------------------------------------------------------------ nulls
def test_missing_ruc11_code_raises(data_dir, config):
    def blank(df):
        df["RUC11CD"] = df["RUC11CD"].astype(object)
        df.loc[df["OA11CD"] == DUP, "RUC11CD"] = None
        return df
    rewrite_csv(data_dir / "RUC11_OA11_EW.csv", blank)
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_oa_absent_from_ruc11_raises(data_dir, config):
    rewrite_csv(data_dir / "RUC11_OA11_EW.csv", drop_row(DUP))
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_oa_with_no_lad_in_boundaries_or_lookup_raises(data_dir, config):
    rewrite_csv(data_dir / "Output_Areas__December_2011__Boundaries_EW_BGC.csv",
                drop_row(DUP), encoding="utf-8-sig")
    rewrite_csv(data_dir / "oa_la_mapping/2011/OA11_LSOA11_MSOA11_LAD11_EW_LU.csv",
                drop_row(DUP))
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_oa_whose_lad_is_not_in_shapefile_raises(data_dir, config):
    # LAD code in boundaries and lookup name both unknown to the LA shapefile
    def bad(df):
        df["LAD11CD"] = df["LAD11CD"].astype(object)
        df.loc[df["OA11CD"] == DUP, "LAD11CD"] = "E06999999"
        return df
    rewrite_csv(data_dir / "Output_Areas__December_2011__Boundaries_EW_BGC.csv", bad,
                encoding="utf-8-sig")
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_oa_missing_from_disability_raises(data_dir, config):
    p = data_dir / "disability_status/nomis_QS303.csv"
    lines = [ln for ln in p.read_text(encoding="utf-8").split("\n")
             if not ln.startswith(f'"{DUP}"')]
    p.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_oa_missing_from_population_raises(data_dir, config):
    p = data_dir / "population_estimates/2011/pop_estimate_2011.xlsx"
    wb = openpyxl.load_workbook(p)
    for ws in wb.worksheets:
        for r in range(ws.max_row, 5, -1):
            if ws.cell(r, 1).value == DUP:
                ws.delete_rows(r)
    wb.save(p)
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


def test_null_age_value_in_population_raises(data_dir, config):
    p = data_dir / "population_estimates/2011/pop_estimate_2011.xlsx"
    wb = openpyxl.load_workbook(p)
    ws = wb["Mid-2011 Persons"]
    for r in range(6, ws.max_row + 1):
        if ws.cell(r, 1).value == DUP:
            ws.cell(r, 5).value = None  # age "1"
    wb.save(p)
    with pytest.raises(ValueError, match=DUP):
        build(data_dir, config)


# ------------------------------------------------------------------ CRS, config
def test_centroids_in_wrong_crs_raise(data_dir, config):
    p = centroid_path(data_dir)
    g = gpd.read_file(p).set_crs("EPSG:4326", allow_override=True)
    g.to_file(p)
    with pytest.raises(ValueError, match="27700"):
        build(data_dir, config)


def test_centroids_without_crs_raise(data_dir, config):
    p = centroid_path(data_dir)
    g = gpd.read_file(p)
    g.geometry.set_crs(None, allow_override=True)
    g = gpd.GeoDataFrame(g.drop(columns="geometry"), geometry=g.geometry.values, crs=None)
    g.to_file(p)
    import pathlib
    pathlib.Path(p).with_suffix(".prj").unlink(missing_ok=True)  # stale .prj would restore the CRS
    assert gpd.read_file(p).crs is None
    with pytest.raises(ValueError, match="27700"):
        build(data_dir, config)


def test_reordered_age_lst_raises(data_dir, config):
    cfg = copy.deepcopy(config)
    cfg["age_lst"][1], cfg["age_lst"][2] = cfg["age_lst"][2], cfg["age_lst"][1]
    with pytest.raises(ValueError, match="age_lst"):
        build(data_dir, cfg)


def test_age_lst_missing_90_plus_raises(data_dir, config):
    cfg = copy.deepcopy(config)
    cfg["age_lst"] = cfg["age_lst"][:-1]
    with pytest.raises(ValueError, match="age_lst"):
        build(data_dir, cfg)
