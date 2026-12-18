"""Tests for scripts/build_census_reference.py (FIX-14), written before the script exists.

Assumed API (flat functions, pandas DataFrames; every output has columns la, nation, census_pop,
census_pop an int, one row per LA, LA names exactly as the results tables use them):

  build_ew_reference(qs303_path, oa_la_path) -> DataFrame
      qs303_path: nomis QS303 OA csv (5 metadata lines, blank line, header row with
      "2011 output area", "mnemonic", "All categories: Long-term health problem or disability",
      ..., then OA rows and footer lines). oa_la_path: OA11CD, LAD11NM (the 2011 EW lookup).
      Sums "All categories..." per LAD11NM. nation "England and Wales" (as the UK table's Nation).
      ValueError if a census OA has no LA in the lookup.
  build_scotland_reference(qs303_path, oa_la_path, council_names_path) -> DataFrame
      qs303_path: NRS QS303SC csv (4 header lines, header row with blank first column and
      "All people", a "Scotland" total row, OA rows, 4 footer lines; "1,234" and "-" cells).
      oa_la_path: OutputArea2011Code, CouncilArea2011Code (OA may repeat);
      council_names_path: CouncilArea2011Code, CouncilArea2011Name. nation "Scotland".
      The "Scotland" row is not counted. ValueError if an OA has no council.
  build_ni_reference(usual_pop, sa_to_lgd) -> DataFrame
      usual_pop = data_ingest.read_ni_usual_pop output ("SA Code", "All usual residents", ...);
      sa_to_lgd = data_ingest.read_ni_sa_to_lgd output ("SA2011", "LGD2014", "LGD2014NAME").
      nation "Northern Ireland". ValueError if an SA has no LGD.
  combine_references(*frames) -> DataFrame   concatenated, ValueError on a repeated LA name.
  missing_reference_las(uk_table, reference) -> list[str]
      sorted LA names of non-blank "Local Authority" rows in uk_table with no reference row.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "build_census_reference", REPO_ROOT / "scripts" / "build_census_reference.py")
bcr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bcr)

def _load_qa():
    spec = importlib.util.spec_from_file_location("qa_checks", REPO_ROOT / "scripts" / "qa_checks.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF_COLS = ["la", "nation", "census_pop"]


def _as_dict(df):
    assert list(df.columns) == REF_COLS
    assert df["la"].is_unique
    return dict(zip(df["la"], df["census_pop"]))


@pytest.fixture
def ew_files(tmp_path):
    qs = tmp_path / "nomis_QS303.csv"
    qs.write_text(
        '"QS303UK - Long-term health problem or disability"\n'
        '"ONS Crown Copyright Reserved [from Nomis on 12 February 2021]"\n'
        '"Population :","All usual residents"\n'
        '"Units      :","Persons"\n'
        '"Date       :","2011"\n'
        '\n'
        '"2011 output area","mnemonic","All categories: Long-term health problem or disability",'
        '"Day-to-day activities limited a lot","Day-to-day activities limited a little",'
        '"Day-to-day activities not limited"\n'
        '"E00000001","E00000001",194,18,18,158\n'
        '"E00000003","E00000003",250,7,25,218\n'
        '"W00000010","W00000010",300,1,2,297\n'
        '"E00000005","E00000005",100,1,1,98\n'
        '\n'
        '"Footer: Crown copyright"\n'
    )
    lk = tmp_path / "lookup.csv"
    lk.write_text(
        "OA11CD,LSOA11CD,LSOA11NM,MSOA11CD,MSOA11NM,LAD11CD,LAD11NM,LAD11NMW\n"
        "E00000001,E01,x,E02,y,E09000001,City of London,\n"
        "E00000003,E01,x,E02,y,E09000001,City of London,\n"
        "W00000010,W01,x,W02,y,W06000015,Cardiff,Caerdydd\n"
        "E00000005,E01,x,E02,y,E08000001,Bolton,\n"
        "E00000099,E01,x,E02,y,E08000001,Bolton,\n"  # lookup OA absent from census: ignored
    )
    return qs, lk


def test_ew_reference_sums_usual_residents_per_la(ew_files):
    ref = bcr.build_ew_reference(*ew_files)
    assert _as_dict(ref) == {"City of London": 444, "Cardiff": 300, "Bolton": 100}
    assert set(ref["nation"]) == {"England and Wales"}
    assert pd.api.types.is_integer_dtype(ref["census_pop"])


def test_ew_reference_ignores_footer_lines(ew_files):
    ref = bcr.build_ew_reference(*ew_files)
    assert int(ref["census_pop"].sum()) == 844


def test_ew_reference_census_oa_without_la_raises(ew_files, tmp_path):
    qs, lk = ew_files
    lk.write_text(
        "OA11CD,LSOA11CD,LSOA11NM,MSOA11CD,MSOA11NM,LAD11CD,LAD11NM,LAD11NMW\n"
        "E00000001,E01,x,E02,y,E09000001,City of London,\n"
    )
    with pytest.raises(ValueError, match="E00000003"):
        bcr.build_ew_reference(qs, lk)


@pytest.fixture
def sc_files(tmp_path):
    qs = tmp_path / "QS303_scotland.csv"
    qs.write_text(
        "Scotland's Census 2011 - National Records of Scotland\n"
        "Table QS303SC - Long-term health problem or disability\n"
        "All people\n"
        "\n"
        ',All people,Day-to-day activities limited a lot,Day-to-day activities limited a little,'
        'Day-to-day activities not limited\n'
        'Scotland,"1,300","10","20","1,270"\n'
        'S00000001,"1,000",8,12,980\n'
        'S00000002,230,3,7,220\n'
        'S00000003,-,-,-,-\n'
        'S00000004,70,1,1,68\n'
        '\n'
        'Footer 1\n'
        'Footer 2\n'
        'Footer 3\n'
    )
    oa = tmp_path / "OA_TO_HIGHER_AREAS.csv"
    oa.write_text(
        "OutputArea2011Code,CouncilArea2011Code,Other\n"
        "S00000001,S12000033,a\n"
        "S00000002,S12000033,a\n"
        "S00000003,S12000033,a\n"
        "S00000004,S12000034,a\n"
        "S00000004,S12000034,a\n"  # repeated OA must not double count
    )
    names = tmp_path / "COUNCIL AREA 2011 LOOKUP.csv"
    names.write_text(
        "CouncilArea2011Code,CouncilArea2011Name\n"
        "S12000033,Aberdeen City\n"
        "S12000034,Aberdeenshire\n"
    )
    return qs, oa, names


def test_scotland_reference_sums_per_council(sc_files):
    ref = bcr.build_scotland_reference(*sc_files)
    assert _as_dict(ref) == {"Aberdeen City": 1230, "Aberdeenshire": 70}
    assert set(ref["nation"]) == {"Scotland"}


def test_scotland_reference_does_not_count_scotland_total_row(sc_files):
    ref = bcr.build_scotland_reference(*sc_files)
    assert int(ref["census_pop"].sum()) == 1300  # not 2600


def test_scotland_reference_oa_without_council_raises(sc_files, tmp_path):
    qs, oa, names = sc_files
    oa.write_text("OutputArea2011Code,CouncilArea2011Code\nS00000001,S12000033\n")
    with pytest.raises(ValueError, match="S00000002"):
        bcr.build_scotland_reference(qs, oa, names)


def _ni_inputs():
    usual = pd.DataFrame({
        "SA Code": ["95AA010100", "95AA010200", "95BB010100"],
        "All usual residents": [400.0, 600.0, 250.0],
        "Males": [200.0, 300.0, 120.0], "Females": [200.0, 300.0, 130.0],
    })
    lgd = pd.DataFrame({
        "SA2011": ["95AA010100", "95AA010200", "95BB010100", "95ZZ999999"],
        "LGD2014": ["N09000001", "N09000001", "N09000002", "N09000003"],
        "LGD2014NAME": ["Antrim and Newtownabbey", "Antrim and Newtownabbey",
                        "Armagh City, Banbridge and Craigavon", "Belfast"],
    })
    return usual, lgd


def test_ni_reference_sums_per_district_with_lgd_names():
    ref = bcr.build_ni_reference(*_ni_inputs())
    assert _as_dict(ref) == {"Antrim and Newtownabbey": 1000,
                             "Armagh City, Banbridge and Craigavon": 250}
    assert set(ref["nation"]) == {"Northern Ireland"}
    assert pd.api.types.is_integer_dtype(ref["census_pop"])


def test_ni_reference_sa_without_lgd_raises():
    usual, lgd = _ni_inputs()
    with pytest.raises(ValueError, match="95BB010100"):
        bcr.build_ni_reference(usual, lgd[lgd["SA2011"] != "95BB010100"])


def test_combine_references_has_all_nations_and_columns(ew_files, sc_files):
    ew = bcr.build_ew_reference(*ew_files)
    sc = bcr.build_scotland_reference(*sc_files)
    ni = bcr.build_ni_reference(*_ni_inputs())
    ref = bcr.combine_references(ew, sc, ni)
    assert list(ref.columns) == REF_COLS
    assert len(ref) == 3 + 2 + 2
    assert set(ref["nation"]) == {"England and Wales", "Scotland", "Northern Ireland"}


def test_combined_csv_is_readable_by_qa_checks_load_census(tmp_path):
    qa = _load_qa()
    ref = bcr.combine_references(bcr.build_ni_reference(*_ni_inputs()))
    path = tmp_path / "census_reference.csv"
    ref.to_csv(path, index=False)
    loaded = qa.load_census(path)
    assert list(loaded.columns) == REF_COLS
    assert loaded["census_pop"].tolist() == ref["census_pop"].tolist()


def test_combine_references_rejects_repeated_la_name():
    a = pd.DataFrame({"la": ["X"], "nation": ["Scotland"], "census_pop": [1]})
    b = pd.DataFrame({"la": ["X"], "nation": ["Northern Ireland"], "census_pop": [2]})
    with pytest.raises(ValueError, match="X"):
        bcr.combine_references(a, b)


def _uk_table(las):
    rows = [["UK", ""], ["England and Wales", ""]] + [["England and Wales", la] for la in las]
    return pd.DataFrame(rows, columns=["Nation", "Local Authority"]).assign(Value=1.0)


def test_missing_reference_las_lists_las_without_a_row():
    ref = pd.DataFrame({"la": ["A", "B"], "nation": ["England and Wales"] * 2,
                        "census_pop": [1, 2]})
    assert bcr.missing_reference_las(_uk_table(["B", "C", "A", "D"]), ref) == ["C", "D"]


def test_missing_reference_las_ignores_blank_nation_and_uk_rows():
    ref = pd.DataFrame({"la": ["A"], "nation": ["England and Wales"], "census_pop": [1]})
    assert bcr.missing_reference_las(_uk_table(["A"]), ref) == []


def test_missing_reference_las_ignores_whitespace_differences_not_names():
    ref = pd.DataFrame({"la": ["A"], "nation": ["England and Wales"], "census_pop": [1]})
    assert bcr.missing_reference_las(_uk_table(["a"]), ref) == ["a"]  # case differs: reported
