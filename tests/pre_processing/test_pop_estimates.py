"""Tests for src/pre_processing/pop_estimates_pre_process.py (TASK-03).

Public API targeted (module imported as ``pe``):

* ``pe.main(input_dir=<dir of *.xls>, db_path=<duckdb file>, output_path=<xlsx file>,
  year=2011) -> pathlib.Path`` writes the workbook (sheets ``Mid-{year} Persons``,
  ``Mid-{year} Males``, ``Mid-{year} Females``; 4 blank rows then the header on Excel
  row 5; columns ``OA11CD``, ``All Ages``, then config ``age_lst``) and returns
  ``output_path``. Parsed sheets are cached in the DuckDB file so reruns skip xls parsing.
  Raises FileNotFoundError when input_dir has no .xls files.
* ``pe.age_pop_by_sex(con, year_table_name, config, year)`` -> dict with keys
  ``persons``, ``males``, ``females`` mapping to temp table names. Each has OA11CD plus
  one column per ``config['age_lst']`` (no Sex/LAD11CD/All Ages).
* ``pe.pivot_sex_tables(con, tables_dict, year)`` (long tables OA11CD, Age,
  Population_{year}; keys males/females/persons) -> dict persons/males/females of temp
  table names, one row per OA, one column per age.
* ``pe.create_all_ages_col(con, table_name, year, config)`` adds ``"All Ages"`` =
  sum of the ``age_lst`` columns, in place.
"""
import openpyxl
import pandas as pd
import pytest

import duckdb

from tests.fixtures import pop_estimates_fixture as fx

import pre_processing.pop_estimates_pre_process as pe  # noqa: E402

SHEETS = ["Mid-2011 Persons", "Mid-2011 Males", "Mid-2011 Females"]
SMALL_CFG = {"age_lst": ["0", "1", "90+"]}


@pytest.fixture
def config(repo_root):
    import yaml
    with open(repo_root / "config.yaml") as f:
        return yaml.safe_load(f)


@pytest.fixture
def built(tmp_path):
    inp = fx.write_input_dir(tmp_path / "in")
    out = tmp_path / "out" / "pop_estimate_2011.xlsx"
    db = tmp_path / "cache" / "pop.db"
    out.parent.mkdir()
    result = pe.main(input_dir=inp, db_path=db, output_path=out, year=2011)
    return {"in": inp, "out": out, "db": db, "result": result}


def read_sheet(path, name):
    return pd.read_excel(path, sheet_name=name, header=4)


# ---------------------------------------------------------------- no cloud
def test_module_has_no_bucket_attribute():
    assert not hasattr(pe, "bucket")


def test_module_has_no_gcp_names_or_secrets():
    assert not hasattr(pe, "GCPBucket")
    assert not hasattr(pe, "secrets")
    src = open(pe.__file__).read()
    assert "GCPBucket" not in src
    assert "HMAC_GCS" not in src


def test_old_cloud_module_file_is_gone(repo_root):
    assert not (repo_root / "src/pre_processing/pop_estimates_cloud_pre_process.py").exists()


# ---------------------------------------------------------------- main output
def test_main_returns_output_path_and_writes_file(built):
    assert built["out"].exists()
    assert pd.io.common.stringify_path(built["result"]) == str(built["out"])


def test_output_workbook_has_exactly_three_sheets(built):
    assert sorted(openpyxl.load_workbook(built["out"]).sheetnames) == sorted(SHEETS)


def test_header_is_on_excel_row_5_with_oa11cd_first(built):
    ws = openpyxl.load_workbook(built["out"])["Mid-2011 Persons"]
    for r in range(1, 5):
        assert all(c.value is None for c in ws[r]), f"row {r} should be blank"
    assert ws.cell(row=5, column=1).value == "OA11CD"


@pytest.mark.parametrize("sheet", SHEETS)
def test_one_column_per_config_age_in_order(built, config, sheet):
    df = read_sheet(built["out"], sheet)
    cols = [str(c) for c in df.columns]
    assert cols[0] == "OA11CD"
    assert "All Ages" in cols
    ages = [c for c in cols if c not in ("OA11CD", "All Ages")]
    assert ages == config["age_lst"]
    assert len(config["age_lst"]) == 91


@pytest.mark.parametrize("sheet", SHEETS)
def test_one_row_per_oa_across_both_regions(built, sheet):
    df = read_sheet(built["out"], sheet)
    assert sorted(df["OA11CD"]) == fx.ALL_OAS


@pytest.mark.parametrize("label,sheet", [("persons", SHEETS[0]), ("males", SHEETS[1]),
                                         ("females", SHEETS[2])])
def test_values_match_hand_calculation_for_2011(built, label, sheet):
    df = read_sheet(built["out"], sheet)
    df.columns = [str(c) for c in df.columns]
    got = df.set_index("OA11CD").loc[fx.ALL_OAS, fx.AGES]
    want = fx.expected(label)
    pd.testing.assert_frame_equal(got.astype("int64"), want.astype("int64"),
                                  check_names=False)


def test_hand_calculated_literals(built):
    # OA index 0 (E00000001): male age 0 = 1*1+0 = 1; female = 1*2+0 = 2; persons 3.
    # OA index 2 (W00000001), age 90+ (90 % 4 = 2): male = 3*1+2 = 5, female = 3*2+2 = 8.
    def cell(sheet, oa, age):
        df = read_sheet(built["out"], sheet)
        df.columns = [str(c) for c in df.columns]
        return int(df.set_index("OA11CD").loc[oa, age])
    assert cell(SHEETS[1], "E00000001", "0") == 1
    assert cell(SHEETS[2], "E00000001", "0") == 2
    assert cell(SHEETS[0], "E00000001", "0") == 3
    assert cell(SHEETS[1], "W00000001", "90+") == 5
    assert cell(SHEETS[2], "W00000001", "90+") == 8
    assert cell(SHEETS[0], "W00000001", "90+") == 13


def test_persons_equals_males_plus_females_per_oa_and_age(built):
    dfs = {}
    for s in SHEETS:
        d = read_sheet(built["out"], s)
        d.columns = [str(c) for c in d.columns]
        dfs[s] = d.set_index("OA11CD").sort_index()
    p, m, f = (dfs[s] for s in SHEETS)
    assert (p.index == m.index).all() and (p.index == f.index).all()
    pd.testing.assert_frame_equal(p.astype("int64"), (m + f).astype("int64"))


@pytest.mark.parametrize("sheet", SHEETS)
def test_all_ages_equals_sum_of_age_columns(built, sheet):
    d = read_sheet(built["out"], sheet)
    d.columns = [str(c) for c in d.columns]
    assert (d["All Ages"] == d[fx.AGES].sum(axis=1)).all()
    assert d["All Ages"].sum() > 0


def test_picks_2011_by_sheet_name_not_position(built):
    # Wales sheets are written in reverse order (2012 first). Year offsets of 1000 per
    # year per cell make any other year produce a very different total.
    d = read_sheet(built["out"], "Mid-2011 Persons")
    want = sum(fx.value(i, s, a) for i in range(3) for s in (1, 2) for a in fx.AGES)
    assert int(d["All Ages"].sum()) == want


def test_other_year_selectable(tmp_path):
    inp = fx.write_input_dir(tmp_path / "in")
    out = tmp_path / "o" / "pop_estimate_2010.xlsx"
    out.parent.mkdir()
    pe.main(input_dir=inp, db_path=tmp_path / "p.db", output_path=out, year=2010)
    d = read_sheet(out, "Mid-2010 Persons")
    want = sum(fx.value(i, s, a, 2010) for i in range(3) for s in (1, 2) for a in fx.AGES)
    assert int(d["All Ages"].sum()) == want


# ---------------------------------------------------------------- cache
def test_db_cache_created_and_rerun_skips_xls_parsing(built, tmp_path, monkeypatch):
    assert built["db"].exists() and built["db"].stat().st_size > 0
    first = {s: read_sheet(built["out"], s) for s in SHEETS}

    def boom(*a, **k):
        raise AssertionError("xls must not be parsed again when cached in the DuckDB file")

    monkeypatch.setattr(pd, "read_excel", boom)
    monkeypatch.setattr(pd, "ExcelFile", boom)
    out2 = tmp_path / "second.xlsx"
    pe.main(input_dir=built["in"], db_path=built["db"], output_path=out2, year=2011)
    monkeypatch.undo()
    for s in SHEETS:
        pd.testing.assert_frame_equal(first[s], read_sheet(out2, s))


def test_missing_xls_files_raises(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(FileNotFoundError):
        pe.main(input_dir=empty, db_path=tmp_path / "x.db",
                output_path=tmp_path / "x.xlsx", year=2011)


# ---------------------------------------------------------------- transforms on DuckDB
def wide_year_table(con, name="yr"):
    df = pd.DataFrame({
        "OA11CD": ["A", "A", "B", "B"],
        "Sex": [1, 2, 1, 2],
        "LAD11CD": ["L1", "L1", "L2", "L2"],
        "All Ages": [6, 15, 60, 150],
        "0": [1, 4, 10, 40], "1": [2, 5, 20, 50], "90+": [3, 6, 30, 60],
    })
    con.register("df_in", df)
    con.execute(f'CREATE TABLE {name} AS SELECT * FROM df_in')
    return name


def fetch(con, table):
    return con.execute(f"SELECT * FROM {table}").df().sort_values("OA11CD").reset_index(drop=True)


def test_age_pop_by_sex_splits_and_sums_exactly():
    con = duckdb.connect()
    t = wide_year_table(con)
    res = pe.age_pop_by_sex(con, t, SMALL_CFG, 2011)
    assert set(res) == {"persons", "males", "females"}
    m, f, p = (fetch(con, res[k]) for k in ("males", "females", "persons"))
    for df in (m, f, p):
        assert list(df.columns) == ["OA11CD", "0", "1", "90+"]
        assert list(df["OA11CD"]) == ["A", "B"]
    assert m[["0", "1", "90+"]].values.tolist() == [[1, 2, 3], [10, 20, 30]]
    assert f[["0", "1", "90+"]].values.tolist() == [[4, 5, 6], [40, 50, 60]]
    assert p[["0", "1", "90+"]].values.tolist() == [[5, 7, 9], [50, 70, 90]]


def test_age_pop_by_sex_excludes_sex_and_lad_columns():
    con = duckdb.connect()
    t = wide_year_table(con)
    res = pe.age_pop_by_sex(con, t, SMALL_CFG, 2011)
    for k in res:
        cols = fetch(con, res[k]).columns
        assert "Sex" not in cols and "LAD11CD" not in cols and "All Ages" not in cols


def test_age_pop_by_sex_zero_filled_missing_sex_row():
    con = duckdb.connect()
    df = pd.DataFrame({"OA11CD": ["A"], "Sex": [1], "LAD11CD": ["L"],
                       "All Ages": [3], "0": [1], "1": [2], "90+": [0]})
    con.register("d", df)
    con.execute("CREATE TABLE yr AS SELECT * FROM d")
    res = pe.age_pop_by_sex(con, "yr", SMALL_CFG, 2011)
    assert fetch(con, res["persons"])[["0", "1", "90+"]].values.tolist() == [[1, 2, 0]]
    assert len(fetch(con, res["females"])) == 0


def test_create_all_ages_col_sums_age_columns():
    con = duckdb.connect()
    con.execute('CREATE TABLE t (OA11CD TEXT, "0" INTEGER, "1" INTEGER, "90+" INTEGER)')
    con.execute("INSERT INTO t VALUES ('A', 1, 2, 3), ('B', 10, 0, 5)")
    pe.create_all_ages_col(con, "t", 2011, SMALL_CFG)
    df = fetch(con, "t")
    assert df["All Ages"].tolist() == [6, 15]


def test_pivot_sex_tables_one_row_per_oa_one_column_per_age():
    con = duckdb.connect()
    for name, vals in {"lm": [1, 2, 3, 10, 20, 30], "lf": [4, 5, 6, 40, 50, 60],
                       "lp": [5, 7, 9, 50, 70, 90]}.items():
        con.register("d_" + name, pd.DataFrame({
            "OA11CD": ["A"] * 3 + ["B"] * 3, "Age": [0, 1, 2] * 2,
            "Population_2011": vals}))
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM d_{name}")
    res = pe.pivot_sex_tables(con, {"males": "lm", "females": "lf", "persons": "lp"}, "2011")
    assert set(res) == {"persons", "males", "females"}
    m, f, p = (fetch(con, res[k]) for k in ("males", "females", "persons"))
    assert [str(c) for c in m.columns] == ["OA11CD", "0", "1", "2"]
    assert m[["0", "1", "2"]].values.tolist() == [[1, 2, 3], [10, 20, 30]]
    assert f[["0", "1", "2"]].values.tolist() == [[4, 5, 6], [40, 50, 60]]
    assert (p[["0", "1", "2"]].values == m[["0", "1", "2"]].values + f[["0", "1", "2"]].values).all()
