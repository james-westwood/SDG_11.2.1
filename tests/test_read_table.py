"""Tests for read_table / find_header_row (TASK-16) and the Scotland/NI readers
accepting publisher-format inputs (NRS standard CSV, NISRA xlsx).

Proposed API (src/data_ingest.py, imported flat as ``import data_ingest as di``):
    read_table(path, sheet=None, skiprows=None, header=0, usecols=None,
               dtype=None, thousands=',', na_values=None) -> pd.DataFrame
    find_header_row(path, sheet, first_col_label) -> int   # 0-based row index
        of the first row whose first non-empty cell == first_col_label
        (usable as skiprows for read_table). ``sheet`` may be None for CSV.
"""
import importlib.util

import openpyxl
import pandas as pd
import pytest

import data_ingest as di

TABLE = pd.DataFrame({
    "code": ["A1", "A2", "A3"],
    "pop": [1234, 5295403, 7],
    "name": ["one", "two", "three"],
})


def _write_csv(path, df, **kw):
    df.to_csv(path, index=False, **kw)
    return str(path)


def _write_xlsx(path, sheets):
    """sheets: dict name -> list of rows (raw cell lists)."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    wb.save(path)
    return str(path)


def _rows(df):
    return [list(df.columns)] + df.values.tolist()


# ---------------- CSV vs xlsx equivalence ----------------

def test_csv_and_xlsx_of_same_table_give_identical_frames(tmp_path):
    c = _write_csv(tmp_path / "t.csv", TABLE)
    x = _write_xlsx(tmp_path / "t.xlsx", {"Sheet1": _rows(TABLE)})
    a = di.read_table(c)
    b = di.read_table(x)
    pd.testing.assert_frame_equal(a, b, check_dtype=False)
    assert list(a.columns) == ["code", "pop", "name"]
    assert a["pop"].tolist() == [1234, 5295403, 7]


def test_single_sheet_workbook_needs_no_sheet(tmp_path):
    x = _write_xlsx(tmp_path / "one.xlsx", {"Only": _rows(TABLE)})
    assert di.read_table(x)["code"].tolist() == ["A1", "A2", "A3"]


# ---------------- sheets ----------------

def _multi(tmp_path):
    other = pd.DataFrame({"code": ["Z9"], "pop": [99], "name": ["zed"]})
    return _write_xlsx(tmp_path / "multi.xlsx",
                       {"Cover": _rows(other), "SA": _rows(TABLE),
                        "SOA": _rows(other)})


def test_sheet_by_name(tmp_path):
    df = di.read_table(_multi(tmp_path), sheet="SA")
    assert df["code"].tolist() == ["A1", "A2", "A3"]


def test_sheet_by_index(tmp_path):
    df = di.read_table(_multi(tmp_path), sheet=1)
    assert df["code"].tolist() == ["A1", "A2", "A3"]
    assert di.read_table(_multi(tmp_path), sheet=0)["code"].tolist() == ["Z9"]


def test_multi_sheet_without_sheet_raises_listing_names(tmp_path):
    with pytest.raises(ValueError) as e:
        di.read_table(_multi(tmp_path))
    msg = str(e.value)
    for name in ("Cover", "SA", "SOA"):
        assert name in msg


def test_unknown_sheet_name_raises(tmp_path):
    with pytest.raises((ValueError, KeyError)):
        di.read_table(_multi(tmp_path), sheet="Nope")


# ---------------- skiprows / find_header_row ----------------

NRS_LINES = [
    "Scotland's Census 2011 - National Records of Scotland",
    "Table QS103SC - Age by single year",
    "All people",
    "",
    ",All people,Males,Females",
    'Scotland,"5,295,403","2,567,444","2,727,959"',
    'S00088956,230,111,119',
    'S00088957,"1,066",533,533',
]


def _nrs_csv(tmp_path, name="nrs.csv"):
    p = tmp_path / name
    p.write_text("\n".join(NRS_LINES) + "\n", encoding="utf-8")
    return str(p)


def test_skiprows_skips_title_lines_in_csv(tmp_path):
    df = di.read_table(_nrs_csv(tmp_path), skiprows=4)
    assert list(df.columns)[1:] == ["All people", "Males", "Females"]
    assert len(df) == 3
    assert df.iloc[0, 0] == "Scotland"


def test_find_header_row_csv_with_label_in_first_cell(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("Title\nsource: x\n\ncode,pop\nA1,1\nA2,2\n")
    idx = di.find_header_row(str(p), None, "code")
    assert idx == 3
    df = di.read_table(str(p), skiprows=idx)
    assert list(df.columns) == ["code", "pop"]
    assert df["pop"].tolist() == [1, 2]


def test_find_header_row_xlsx_notes_above_table(tmp_path):
    rows = [
        ["QS103NI: Age - Single Year [note 1]"],
        ["Table population: All usual residents"],
        ["Geographic level: Small Area (SA)"],
        ["Source: Census 2011"],
        ["Some cells refer to notes which can be found on the Cover_sheet."],
        ["SA", "SA Code", "All usual residents", "Age 0 years"],
        ["N00000001 (X ward)", "N00000001", 1113, 40],
        ["N00000002 (X ward)", "N00000002", 351, 8],
    ]
    x = _write_xlsx(tmp_path / "ni.xlsx", {"Cover_sheet": [["notes"]], "SA": rows})
    idx = di.find_header_row(x, "SA", "SA")
    assert idx == 5
    df = di.read_table(x, sheet="SA", skiprows=idx)
    assert list(df.columns) == ["SA", "SA Code", "All usual residents", "Age 0 years"]
    assert df["All usual residents"].tolist() == [1113, 351]


def test_find_header_row_missing_label_raises(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError):
        di.find_header_row(str(p), None, "nonexistent")


# ---------------- thousands / usecols / dtype ----------------

def test_thousands_commas_parsed_as_integers_csv(tmp_path):
    p = tmp_path / "th.csv"
    p.write_text('code,pop\nA,"5,295,403"\nB,"1,066"\nC,7\n')
    df = di.read_table(str(p))
    assert df["pop"].tolist() == [5295403, 1066, 7]
    assert pd.api.types.is_integer_dtype(df["pop"])


def test_usecols_respected_csv_and_xlsx(tmp_path):
    c = _write_csv(tmp_path / "t.csv", TABLE)
    x = _write_xlsx(tmp_path / "t.xlsx", {"S": _rows(TABLE)})
    for p in (c, x):
        df = di.read_table(p, usecols=["code", "pop"])
        assert list(df.columns) == ["code", "pop"]


def test_dtype_respected(tmp_path):
    p = tmp_path / "d.csv"
    p.write_text("code,pop\n001,5\n002,6\n")
    df = di.read_table(str(p), dtype={"code": str})
    assert df["code"].tolist() == ["001", "002"]


def test_na_values_respected(tmp_path):
    p = tmp_path / "n.csv"
    p.write_text("code,pop\nA,-\nB,3\n")
    df = di.read_table(str(p), na_values=["-"])
    assert pd.isna(df["pop"].iloc[0])
    assert df["pop"].iloc[1] == 3


# ---------------- errors and encodings ----------------

@pytest.mark.parametrize("ext", [".txt", ".json"])
def test_unknown_extension_raises_value_error(tmp_path, ext):
    p = tmp_path / f"t{ext}"
    p.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError):
        di.read_table(str(p))


def test_iso_8859_1_csv_is_read(tmp_path):
    p = tmp_path / "latin.csv"
    p.write_bytes("code,name\nA,Café\nB,Cost £5\n".encode("iso-8859-1"))
    df = di.read_table(str(p))
    assert df["name"].tolist() == ["Café", "Cost £5"]


def test_utf8_csv_is_read(tmp_path):
    p = tmp_path / "u.csv"
    p.write_bytes("code,name\nA,Café\n".encode("utf-8"))
    assert di.read_table(str(p))["name"].tolist() == ["Café"]


@pytest.mark.skipif(importlib.util.find_spec("xlwt") is None,
                    reason="xlwt not installed, cannot generate an .xls fixture")
def test_xls_same_frame_as_csv(tmp_path):
    import xlwt
    wb = xlwt.Workbook()
    ws = wb.add_sheet("S")
    for r, row in enumerate(_rows(TABLE)):
        for c, v in enumerate(row):
            ws.write(r, c, v)
    p = tmp_path / "t.xls"
    wb.save(str(p))
    df = di.read_table(str(p))
    pd.testing.assert_frame_equal(
        df, di.read_table(_write_csv(tmp_path / "t.csv", TABLE)), check_dtype=False)


# ---------------- Scotland / NI readers on publisher-format input ----------------

def _ks101_csv(tmp_path):
    lines = [
        "Scotland's Census 2011 - National Records of Scotland,,,,",
        "Table KS101SC - Usual resident population,,,,",
        "All people,,,,",
        ", , , , ",
        ",All people,Males,Females,Lives in a household",
        'Scotland,"5,295,403","2,567,444","2,727,959","5,196,386"',
        'S00088956,"1,230",611,619,"1,230"',
        "S00088957,66,33,33,66",
        ",,,,",
        "Crown copyright 2013,,,,",
        '"For further information on variables, see www.scotlandscensus.gov.uk/variables",,,,',
        '"In order to protect against disclosure, some records have been swapped",,,,',
    ]
    p = tmp_path / "KS101SC.csv"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(p)


def test_read_usual_pop_scotland_nrs_csv_returns_oa_rows_only(tmp_path):
    df = di.read_usual_pop_scotland(_ks101_csv(tmp_path))
    assert "Scotland" not in df.index
    assert list(df.index) == ["S00088956", "S00088957"]
    assert list(df.columns) == ["All people", "Males", "Females"]
    assert df["All people"].tolist() == [1230, 66]
    assert df["Males"].tolist() == [611, 33]
    assert pd.api.types.is_integer_dtype(df["All people"])


def _qs103_csv(tmp_path):
    lines = [
        "Scotland's Census 2011 - National Records of Scotland",
        "Table QS103SC - Age by single year",
        "All people",
        "",
        ",All people,Under 1,1,2,100 and over",
        'Scotland,"5,295,403","58,715","59,556","58,909","1,000"',
        "S00088956,230,1,-,2,0",
        'S00088957,"1,066",5,6,7,8',
        ",,,,,",
        "Crown copyright 2013,,,,,",
        '"For further information on variables, see www.scotlandscensus.gov.uk/variables",,,,,',
        '"In order to protect against disclosure, some records have been swapped",,,,,',
    ]
    p = tmp_path / "QS103.csv"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(p)


def test_read_scottish_age_nrs_csv_returns_oa_rows_only(tmp_path):
    df = di.read_scottish_age(_qs103_csv(tmp_path))
    assert len(df) == 2
    first_col = df[[c for c in df.columns if str(df[c].iloc[0]).startswith("S000")][0]]
    assert first_col.tolist() == ["S00088956", "S00088957"]
    assert not (df.astype(str) == "Scotland").any().any()
    # thousands commas parsed to numbers
    assert df["All people"].tolist() == [230, 1066]
    assert df["Under 1"].tolist() == [1, 5]


def _qs103ni_xlsx(tmp_path):
    hdr = ["SA", "SA Code", "All usual residents", "Age 0 years", "Age 1 year",
           "Age 2 years", "Age 100 years and over"]
    rows = [
        ["QS103NI: Age - Single Year [note 1]"],
        ["Table population: All usual residents"],
        ["Geographic level: Small Area (SA)"],
        ["Source: Census 2011"],
        ["Some cells refer to notes which can be found on the Cover_sheet."],
        hdr,
        ["N00000001 (Aldergrove ward)", "N00000001", 100, 10, 11, 12, 0],
        ["N00000002 (Aldergrove ward)", "N00000002", 50, 5, 6, 7, 1],
    ]
    return _write_xlsx(tmp_path / "census-2011-qs103ni.xlsx",
                       {"Cover_sheet": [["notes"]], "SA": rows, "SOA": [["x"]]})


def test_read_ni_age_df_from_nisra_xlsx(tmp_path):
    df = di.read_ni_age_df(_qs103ni_xlsx(tmp_path))
    assert df.index.name == "SA Code"
    assert list(df.index) == ["N00000001", "N00000002"]
    # "Age 0 years" -> "0", "Age 100 years and over" -> "100"
    assert "0" in df.columns and "1" in df.columns and "100" in df.columns
    assert df.loc["N00000002", "100"] == 1
    assert df.loc["N00000001", "All usual residents"] == 100


# ---------------- follow-ups: skipfooter, "-" as zero, blank-label header ----------------

NRS_FOOTER = [
    ",,,,",
    "Crown copyright 2013,,,,",
    '"For further information on variables, see www.scotlandscensus.gov.uk/variables",,,,',
    '"In order to protect against disclosure, some records have been swapped",,,,',
]


def test_read_table_skipfooter_drops_nrs_footer_csv(tmp_path):
    lines = NRS_LINES[:4] + [",All people,Males,Females,Other"] + [
        'Scotland,"5,295,403","2,567,444","2,727,959",1',
        "S00088956,230,111,119,1",
        "S00088957,66,33,33,1",
    ] + NRS_FOOTER
    p = tmp_path / "f.csv"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    df = di.read_table(str(p), skiprows=4, skipfooter=4)
    assert df.iloc[:, 0].tolist() == ["Scotland", "S00088956", "S00088957"]
    assert df["All people"].tolist() == [5295403, 230, 66]


def test_read_table_skipfooter_excel(tmp_path):
    rows = _rows(TABLE) + [["note 1", None, None], ["note 2", None, None]]
    x = _write_xlsx(tmp_path / "f.xlsx", {"S": rows})
    df = di.read_table(x, skipfooter=2)
    assert df["code"].tolist() == ["A1", "A2", "A3"]


def test_read_table_does_not_treat_dash_as_na_by_default(tmp_path):
    p = tmp_path / "d.csv"
    p.write_text("code,n\nA,-\nB,3\n")
    df = di.read_table(str(p))
    assert df["n"].tolist() == ["-", "3"]


def test_find_header_row_empty_label_matches_nrs_header_not_blank_line(tmp_path):
    p = _nrs_csv(tmp_path)  # line 3 is blank, line 4 is ',All people,Males,Females'
    idx = di.find_header_row(p, None, "")
    assert idx == 4
    df = di.read_table(p, skiprows=idx)
    assert list(df.columns)[1:] == ["All people", "Males", "Females"]


def _dash_ks101(tmp_path):
    lines = [
        "Scotland's Census 2011 - National Records of Scotland,,,,",
        "Table KS101SC - Usual resident population,,,,",
        "All people,,,,",
        ", , , , ",
        ",All people,Males,Females,Lives in a household",
        'Scotland,"5,295,403","2,567,444","2,727,959","5,196,386"',
        "S00088956,-,-,-,-",
        "S00088957,66,33,-,66",
    ] + NRS_FOOTER
    p = tmp_path / "KS101SC.csv"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(p)


def test_read_usual_pop_scotland_dash_is_zero_and_integer(tmp_path):
    df = di.read_usual_pop_scotland(_dash_ks101(tmp_path))
    assert df.loc["S00088956"].tolist() == [0, 0, 0]
    assert df.loc["S00088957"].tolist() == [66, 33, 0]
    for c in df.columns:
        assert pd.api.types.is_integer_dtype(df[c])


def test_read_scottish_age_dash_is_zero_and_integer(tmp_path):
    df = di.read_scottish_age(_qs103_csv(tmp_path))
    # fixture row S00088956 has "-" in column "1"
    assert df["1"].tolist() == [0, 6]
    for c in ("All people", "Under 1", "1", "2", "100 and over"):
        assert pd.api.types.is_integer_dtype(df[c])


# ---------------- disability readers (QS303) ----------------
# Proposed: both return a DataFrame with OA codes in a plain column "OA11CD"
# (default RangeIndex) and integer columns disab_ltd_lot, disab_ltd_little,
# disab_not_ltd, matching the names the callers rename to today.
DISAB_COLS = ["disab_ltd_lot", "disab_ltd_little", "disab_not_ltd"]


def _qs303sc_csv(tmp_path):
    lines = [
        "Scotland's Census 2011 - National Records of Scotland,,,,",
        "Table QS303SC - Long-term health problem or disability,,,,",
        "All people,,,,",
        ",,,,",
        ",All people,Day-to-day activities limited a lot,"
        "Day-to-day activities limited a little,Day-to-day activities not limited",
        'Scotland,"5,295,403","505,863","534,508","4,255,032"',
        "S00088956,230,8,-,210",
        'S00088957,"1,066",3,7,"1,056"',
    ] + NRS_FOOTER
    p = tmp_path / "QS303_scotland.csv"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(p)


def test_read_disability_scotland_shape_and_values(tmp_path):
    df = di.read_disability_scotland(_qs303sc_csv(tmp_path))
    assert df["OA11CD"].tolist() == ["S00088956", "S00088957"]
    assert not (df.astype(str) == "Scotland").any().any()
    for c in DISAB_COLS:
        assert pd.api.types.is_integer_dtype(df[c])
    assert df["disab_ltd_lot"].tolist() == [8, 3]
    assert df["disab_ltd_little"].tolist() == [0, 7]      # '-' -> 0
    assert df["disab_not_ltd"].tolist() == [210, 1056]    # thousands comma
    assert "geography code" not in df.columns and "date" not in df.columns


def _qs303ni_xlsx(tmp_path, sheets=None):
    pre = "Long-term health problem or disability: Day-to-day activities "
    hdr = ["SA", "SA Code", "All usual residents", pre + "limited a lot",
           pre + "limited a little", pre + "not limited"]
    rows = [
        ["QS303NI: Long-Term Health Problem or Disability [note 1]"],
        ["Table population: All usual residents"],
        ["Geographic level: Small Area (SA)"],
        ["Source: Census 2011"],
        ["Some cells refer to notes which can be found on the Cover_sheet."],
        hdr,
        ["N00000001 (Aldergrove ward)", "N00000001", 1113, 9, 31, 1073],
        ["N00000002 (Aldergrove ward)", "N00000002", 351, 35, 19, 297],
    ]
    other = [["x"]]
    return _write_xlsx(tmp_path / "census-2011-qs303ni.xlsx",
                       {"Cover_sheet": other, "NRA": other, "SA": rows, "SOA": other})


def test_read_disability_ni_default_sheet_sa(tmp_path):
    df = di.read_disability_ni(_qs303ni_xlsx(tmp_path))
    assert df["OA11CD"].tolist() == ["N00000001", "N00000002"]
    assert "SA" not in df.columns
    assert df["disab_ltd_lot"].tolist() == [9, 35]
    assert df["disab_ltd_little"].tolist() == [31, 19]
    assert df["disab_not_ltd"].tolist() == [1073, 297]
    for c in DISAB_COLS:
        assert pd.api.types.is_integer_dtype(df[c])


def test_read_disability_ni_sheet_argument_selects_sheet(tmp_path):
    with pytest.raises((ValueError, KeyError)):
        di.read_disability_ni(_qs303ni_xlsx(tmp_path), sheet="SOA")


# ---------------- config-driven inputs (QA round 1) ----------------
import pathlib  # noqa: E402

import yaml  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent
INPUT_KEYS = ["sc_usual_pop", "sc_age", "sc_disability", "sc_urban_rural",
              "ni_usual_pop", "ni_age", "ni_disability", "ni_population_estimates",
              "ni_oa_to_sa", "ni_sa_to_lgd", "sc_mid2011", "ni_sa_shapefile",
              "ni_bus_highly_serviced", "ni_train_highly_serviced"]
NI_SHEET_KEYS = ["ni_usual_pop", "ni_age", "ni_disability",
                 "ni_population_estimates", "ni_oa_to_sa", "ni_sa_to_lgd"]


def _real_config():
    with open(REPO / "config.yaml") as f:
        return yaml.safe_load(f)


def test_config_has_inputs_block_with_all_keys():
    inputs = _real_config().get("inputs")
    assert isinstance(inputs, dict)
    for key in INPUT_KEYS:
        assert key in inputs, key
        assert inputs[key].get("path"), key


@pytest.mark.parametrize("key", NI_SHEET_KEYS)
def test_config_ni_inputs_are_excel_with_sheet(key):
    spec = _real_config()["inputs"][key]
    assert spec["path"].lower().endswith((".xlsx", ".xls")), spec["path"]
    assert spec.get("sheet") is not None


@pytest.mark.parametrize("key,path,sheet", [
    ("ni_usual_pop", "data/ni_raw/census-2011-ks101ni.xlsx", "SA"),
    ("ni_age", "data/census-2011-qs103ni.xlsx", "SA"),
    ("ni_disability", "data/ni_raw/census-2011-qs303ni.xlsx", "SA"),
    ("ni_population_estimates", "data/ni_raw/SAPE20-SA-Totals.xlsx", "Flat"),
    ("ni_oa_to_sa", "data/ni_raw/Look-up Tables_0.xlsx", "SA2011"),
    ("ni_sa_to_lgd", "data/ni_raw/11DC_Lookup_1_0.xls", None),
])
def test_config_ni_inputs_point_at_original_downloads(key, path, sheet):
    spec = _real_config()["inputs"][key]
    assert spec["path"] == path
    if sheet is not None:
        assert spec["sheet"] == sheet


def test_input_spec_returns_path_and_reader_kwargs():
    cfg = {"inputs": {
        "a": {"path": "data/x.xlsx", "sheet": "SA", "skiprows": 5},
        "b": {"path": "data/y.csv", "skipfooter": 4},
        "c": {"path": "data/z.csv"},
    }}
    assert di.input_spec(cfg, "a") == ("data/x.xlsx", {"sheet": "SA", "skiprows": 5})
    assert di.input_spec(cfg, "b") == ("data/y.csv", {"skipfooter": 4})
    assert di.input_spec(cfg, "c") == ("data/z.csv", {})


def test_input_spec_unknown_key_raises_keyerror():
    with pytest.raises(KeyError):
        di.input_spec({"inputs": {}}, "nope")


def test_input_spec_works_with_real_config():
    path, kwargs = di.input_spec(_real_config(), "ni_age")
    assert path == "data/census-2011-qs103ni.xlsx"
    assert kwargs["sheet"] == "SA"


OLD_LITERALS = {
    "src/SDG_scotland.py": ["KS101SC.csv", "QS303_scotland.csv",
                            "QS103_scotland_age.csv", "oa2011_urban_rural_2013_2014.csv"],
    "src/SDG_northern_ireland.py": ["qs303_ni.csv", "KS101NI.csv", "SAPE20-SA-Totals.csv",
                                    "OA_to_SA.csv", "11DC_Lookup_1_0.csv",
                                    "census-2011-qs103ni.xlsx"],
}


@pytest.mark.parametrize("script,literal", [
    (s, lit) for s, lits in OLD_LITERALS.items() for lit in lits])
def test_scripts_take_input_files_from_config(script, literal):
    src = (REPO / script).read_text()
    code = "\n".join(ln for ln in src.splitlines() if not ln.lstrip().startswith("#"))
    assert literal not in code
    assert "input_spec" in code


# ---------------- find_header_row encoding beyond the first 8 KB ----------------

def test_find_header_row_latin1_byte_after_8kb_gives_correct_index(tmp_path):
    pad = [f"Title line {i:04d} padding padding padding" for i in range(300)]
    lines = pad[:299] + ["Note: caf\xe9 price \xa35"] + ["code,pop", "A1,1", "A2,2"]
    p = tmp_path / "big.csv"
    p.write_bytes(("\n".join(lines) + "\n").encode("iso-8859-1"))
    assert sum(len(x) for x in pad) > 8192
    assert di.find_header_row(str(p), None, "code") == 300
    df = di.read_table(str(p), skiprows=300)
    assert list(df.columns) == ["code", "pop"]
    assert df["pop"].tolist() == [1, 2]


# ---------------- round 3: oa_to_sa, no ni_urban_rural, reader parity ----------------
import csv  # noqa: E402
import re  # noqa: E402


def test_config_has_exactly_fourteen_input_keys_and_no_ni_urban_rural():
    inputs = _real_config()["inputs"]
    assert "ni_urban_rural" not in inputs
    assert len(INPUT_KEYS) == 14
    assert set(inputs) == set(INPUT_KEYS)


def _lookup_xlsx(tmp_path):
    coa = [["COA2001", "SOA2001", "SA2011"],
           ["95AA010001", "s1", "N00000001"], ["95AA010002", "s1", "N00000001"],
           ["95AA010003", "s1", "N00000001"], ["95AA010004", "s1", "N00000002"],
           ["95AA010005", "s2", "N00000003"], ["95AA010006", "s2", "N00000003"]]
    sa = [["SA2011", "SA2011NAME", "SOA2001", "SOANAME",
           "COA2001_1", "COA2001_2", "COA2001_3", "COA2001_4"],
          ["N00000001", "n1", "s1", "x", "95AA010001", "95AA010002", "95AA010003", ""],
          ["N00000002", "n2", "s1", "x", "95AA010004", "", "", ""],
          ["N00000003", "n3", "s2", "x", "95AA010005", "95AA010006", "", ""]]
    return _write_xlsx(tmp_path / "Look-up Tables_0.xlsx",
                       {"Information": [["info"]], "COA2001": coa, "SA2011": sa})


def test_read_ni_oa_to_sa_one_row_per_sa_with_first_oa(tmp_path):
    df = di.read_ni_oa_to_sa(_lookup_xlsx(tmp_path), sheet="SA2011")
    assert df["SA2011"].is_unique
    assert len(df) == 3
    got = dict(zip(df["SA2011"], df["COA2001_1"]))
    assert got == {"N00000001": "95AA010001", "N00000002": "95AA010004",
                   "N00000003": "95AA010005"}


def test_merge_census_with_oa_to_sa_keeps_rows_and_population(tmp_path):
    census = pd.DataFrame({"SA2011": ["N00000001", "N00000002", "N00000003"],
                           "pop": [1113, 351, 237]})
    lookup = di.read_ni_oa_to_sa(_lookup_xlsx(tmp_path), sheet="SA2011")
    merged = census.merge(lookup, on="SA2011", how="left")
    assert len(merged) == 3
    assert merged["pop"].sum() == census["pop"].sum() == 1701


def _cell(v):
    return None if v == "" else v


def _csv_text_to_rows(text):
    """Parse CSV text into xlsx rows: numbers become ints, blank lines a single space."""
    rows = []
    for i, r in enumerate(csv.reader(text.splitlines())):
        if not any(x.strip() for x in r):
            rows.append([" "])
        elif i > 4 and r[0] != "":
            rows.append([_cell(r[0])] + [
                int(x.replace(",", "")) if re.fullmatch(r"\d[\d,]*", x) else _cell(x)
                for x in r[1:]])
        else:
            rows.append([_cell(x) for x in r])
    return rows


def _scotland_pair(tmp_path, csv_path, name):
    rows = _csv_text_to_rows(pathlib.Path(csv_path).read_text(encoding="utf-8"))
    return csv_path, _write_xlsx(tmp_path / f"{name}.xlsx", {"Sheet1": rows})


def _spec_kwargs(key, with_sheet):
    _, kw = di.input_spec(_real_config(), key)
    return kw if with_sheet else {k: v for k, v in kw.items() if k != "sheet"}


@pytest.mark.parametrize("reader,key,make", [
    ("read_usual_pop_scotland", "sc_usual_pop", _ks101_csv),
    ("read_scottish_age", "sc_age", _qs103_csv),
    ("read_disability_scotland", "sc_disability", _qs303sc_csv),
])
def test_scotland_readers_give_identical_frames_from_csv_and_xlsx(
        tmp_path, reader, key, make):
    c, x = _scotland_pair(tmp_path, make(tmp_path), "sc")
    fn = getattr(di, reader)
    kw = _spec_kwargs(key, with_sheet=False)
    a = fn(c, **kw)
    b = fn(x, **kw)
    assert len(a) == 2
    pd.testing.assert_frame_equal(a, b, check_dtype=False)


def _ks101ni_xlsx(tmp_path):
    hdr = ["SA", "SA Code", "All usual residents", "Usual residents: Males",
           "Usual residents: Females"]
    rows = [["KS101NI: Usual Resident Population"], ["Table population: All usual residents"],
            ["Geographic level: Small Area (SA)"], ["Source: Census 2011"], hdr,
            ["N00000001 (Aldergrove ward)", "N00000001", 1113, 608, 505],
            ["N00000002 (Aldergrove ward)", "N00000002", 351, 181, 170]]
    return _write_xlsx(tmp_path / "census-2011-ks101ni.xlsx",
                       {"Cover_sheet": [["n"]], "SA": rows, "SOA": [["x"]]})


def _xlsx_sheet_to_csv(xlsx, sheet, out):
    wb = openpyxl.load_workbook(xlsx)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for r in wb[sheet].iter_rows(values_only=True):
            w.writerow(["" if v is None else v for v in r])
    return str(out)


@pytest.mark.parametrize("reader,key,make", [
    ("read_ni_usual_pop", "ni_usual_pop", _ks101ni_xlsx),
    ("read_ni_age_df", "ni_age", _qs103ni_xlsx),
    ("read_disability_ni", "ni_disability", _qs303ni_xlsx),
])
def test_ni_readers_give_identical_frames_from_xlsx_and_csv(tmp_path, reader, key, make):
    x = make(tmp_path)
    c = _xlsx_sheet_to_csv(x, "SA", tmp_path / "ni.csv")
    fn = getattr(di, reader)
    a = fn(x, **_spec_kwargs(key, with_sheet=True))
    b = fn(c, **_spec_kwargs(key, with_sheet=False))
    assert len(a) == 2
    pd.testing.assert_frame_equal(a, b, check_dtype=False)
