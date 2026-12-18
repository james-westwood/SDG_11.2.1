"""TASK-10: Scotland calculation (src/SDG_scotland.py) on synthetic fixtures.

API ASSUMED (modelled on src/SDG_eng_wales.py; the production module must be importable with no
side effects, i.e. all work behind main(), and must not read data/ at import):

    SDG_scotland.CONFIG                dict loaded from config.yaml (tests monkeypatch it).
    SDG_scotland.BUS_HSS_PATH, TRAIN_HSS_PATH, DEFAULT_STOPS_PATH   module constants as in E&W.
    SDG_scotland._filter_highly_serviced(stops_df, bus_hss, train_hss)   same behaviour as E&W.
    SDG_scotland.main(argv=None)
        --stops PATH     Stops.feather (raw NaPTAN layout)
        --pwc PATH       OutputArea2011_PWC shapefile (point geometry, column 'code', EPSG:27700)
        --oa-la PATH     OA -> LA lookup CSV (ISO-8859-1, columns oa11cd, ladnm, many duplicate rows
                         per OA because it is a postcode lookup)
        --output PATH    results CSV
      The census tables are read from CONFIG["inputs"] (sc_usual_pop, sc_age, sc_disability,
      sc_urban_rural) via data_ingest.input_spec, so tests point CONFIG["inputs"] at tmp files in
      the real NRS "standard" layout (4 title lines, blank line, header, Scotland total row first,
      thousands commas, "-" for nil, 4 footer lines).
      If CONFIG["use_highly_serviced"] is true and BUS_HSS_PATH or TRAIN_HSS_PATH is missing, main
      raises FileNotFoundError naming the file and writes no output.
      Local Authority in the output is the lookup's `ladnm`. Year is config calculation_year (2011).
      Output: the E&W long format (data_output.reorder_final_df columns; Series "" / Served /
      Unserved; Unit Measure individual / percent; Sex male/female; Disability Status
      Disabled/Non-disabled; Urban/Rural Urban/Rural; Age 0-4 .. 90+).

MID-2011 POPULATION (user decision 2026-12-12: every nation uses mid-2011 estimates). API assumed:

    data_ingest.read_nrs_mid2011(path, **table_kwargs) -> DataFrame with columns "code", "total"
        Reads the NRS mid-year workbook (sheet "Table 1", header on the 5th row, i.e. skiprows=4,
        columns Area code, Area name, Sex, Year, All Ages, ...). Keeps Year == 2011 and
        Sex == "Persons" only, one row per council, and drops the Scotland row (S92000003).
    CONFIG["inputs"]["sc_mid2011"]    {path, sheet, skiprows}, read via input_spec.
    main() also takes --council-names (CouncilArea2011Code -> CouncilArea2011Name CSV) and --oa-la
      is now the NRS OA_TO_HIGHER_AREAS layout (OutputArea2011Code, CouncilArea2011Code), which
      carries the 2011 council code needed for scaling.
    Method: for each council, factor = workbook mid-2011 total (looked up by the 2011 council code directly: the real workbook keeps the 2011 rows under
      the 2011 codes, and the newer codes S12000047/49 etc. only have rows from 2018/2019) /
      sum of the OA census counts (KS101 "All people"). Every OA's population, sex, age and
      disability counts are multiplied by its council's factor, so council totals equal mid-2011
      and breakdown shares are unchanged. A council with no Year-2011 workbook row raises
      ValueError (message names the code). The Scotland total is the sum of the councils.
    ROUNDING: scaled counts are kept as floats internally. Whether the output counts are rounded is
      NOT specified: tests that need exact values use factors 2 and 0.5 (every scaled count is a
      whole number), and the fractional-factor test accepts any value within 1 of exact.

Method (same as E&W): an OA is served if its centroid is within 500 m of a bus stop or 1000 m of a
rail stop (inclusive), in EPSG:27700. Disability: Disabled = lot + little, Non-disabled = the census
"not limited" column, each on the census counts as their own denominator (not pop_count). A
percentage of a zero population is undefined and must be left out, never NaN/inf/error.
"""
import importlib
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import openpyxl
import pytest
import yaml
from shapely.geometry import Point

import data_ingest as di

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "src" / "SDG_scotland.py"

AGE_BINS = ["0-4", "5-9", "10-14", "15-19", "20-24", "25-29", "30-34", "35-39", "40-44",
            "45-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75-79", "80-84", "85-89",
            "90+"]

with open(REPO / "config.yaml", encoding="utf-8") as _fh:
    _CFG = yaml.safe_load(_fh)
SCOT_AGE_COLS = list(_CFG["scot_age_lst"])  # 'Under 1', '1' ... '99', '100 and over'


@pytest.fixture
def sdg():
    # The current script runs the whole pipeline (and reads data/) on import. Do not execute it:
    # fail first unless it has been refactored to expose main().
    text = SRC.read_text(encoding="utf-8")
    assert "def main(" in text, "src/SDG_scotland.py has no main(): still the import-time script"
    return importlib.import_module("SDG_scotland")


# (OA, LA, x, y, male, female, {age column: n}, lot, little, not_ltd, UR6 code)
# UR6 1, 2 = urban; 3-6 = rural.
_OAS = [
    # Alpha. Stops: bus1 (100000,200000) BCT; rail (110000,200000) RLY.
    ("S00000001", "Alpha", 100400, 200000, 60, 40, {"Under 1": 10, "27": 50, "66": 40}, 5, 15, 80, 1),
    ("S00000002", "Alpha", 100700, 200000, 90, 110, {"7": 20, "27": 100, "88": 80}, 30, 20, 150, 5),
    ("S00000003", "Alpha", 110900, 200000, 140, 160,
     {"Under 1": 30, "42": 200, "95": 50, "100 and over": 20}, 10, 40, 250, 2),
    ("S00000004", "Alpha", 111000, 200000, 25, 25, {"27": 50}, 0, 10, 40, 6),   # exactly 1000.0 m
    ("S00000005", "Alpha", 110000, 201100, 30, 40, {"Under 1": 20, "66": 50}, 7, 3, 60, 1),
    ("S00000012", "Alpha", 100050, 200000, 0, 0, {}, 0, 0, 0, 1),               # zero population
    # Beta. bus3 (120000,200000) BCT.
    ("S00000006", "Beta", 120000, 200499.5, 30, 50, {"7": 30, "27": 50}, 8, 2, 70, 4),   # just in
    ("S00000007", "Beta", 120000, 200500.5, 50, 50, {"Under 1": 40, "66": 60}, 4, 6, 90, 1),  # just out
    ("S00000008", "Beta", 120300, 200000, 200, 200,
     {"Under 1": 50, "27": 300, "66": 50}, 20, 30, 350, 2),
    ("S00000009", "Beta", 100300, 199900, 70, 50, {"Under 1": 20, "42": 100}, 12, 8, 100, 3),
    ("S00000010", "Beta", 130000, 210000, 250, 250, {"27": 500}, 50, 50, 400, 1),
    # Gamma: one zero-population OA only (whole-LA zero).
    ("S00000011", "Gamma", 100100, 200000, 0, 0, {}, 0, 0, 0, 1),
]
_STOPS = pd.DataFrame({
    "ATCOCode": ["BUSONE", "9100RAILA", "BUSTHREE"],
    "NaptanCode": ["b1", "r1", "b3"],
    "CommonName": ["Bus One", "Rail", "Bus Three"],
    "Easting": [100000.0, 110000.0, 120000.0],
    "Northing": [200000.0, 200000.0, 200000.0],
    "StopType": ["BCT", "RLY", "BCT"],
    "Status": ["active"] * 3,
})


# 2011 council code of each fixture LA (the workbook keeps 2011 rows under these codes)
_LA_CODE = {"Alpha": "S12000046", "Beta": "S12000024", "Gamma": "S12000033", "Mu": "S12000041"}
# the codes these councils were given later; the workbook has rows for them from 2018/2019 only
_NEWER_CODE = {"S12000046": "S12000049", "S12000024": "S12000048"}


def _write_mid_workbook(path, totals_by_la, omit=(), later_only=(), decoy=True):
    """Tiny NRS-style workbook. totals_by_la: LA name -> mid-2011 persons total, written under the
    2011 council code. omit: LA names left out entirely. later_only: LA names that have a row under
    their code for 2019 only (no 2011 row). Decoys (ignored by a correct reader): Males/Females
    2011 rows, a Persons 2010 row, a Scotland row, and 2019 rows under the newer codes.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Table 1"
    for line in ["Mid-year population estimates, Scotland", "Table 1: council areas",
                 "Source: NRS", "Note 2: 2011 council areas, 2019 codes"]:
        ws.append([line])
    ws.append(["Area code", "Area name", "Sex", "Year", "All Ages", "0", "1"])
    ws.append(["S92000003", "Scotland", "Persons", 2011, sum(totals_by_la.values()), 0, 0])
    ws.append(["S92000003", "Scotland", "Persons", 2010, 999999, 0, 0])
    for la, total in totals_by_la.items():
        if la in omit:
            continue
        code = _LA_CODE[la]
        if la in later_only:
            ws.append([code, la, "Persons", 2019, total, 0, 0])
            continue
        ws.append([code, la, "Persons", 2011, total, 0, 0])
        if decoy:
            ws.append([code, la, "Males", 2011, 7, 0, 0])
            ws.append([code, la, "Females", 2011, 11, 0, 0])
            ws.append([code, la, "Persons", 2010, 123456, 0, 0])
            if code in _NEWER_CODE:
                ws.append([_NEWER_CODE[code], la, "Persons", 2019, 424242, 0, 0])
    wb.save(path)
    return str(path)


def _check_fixture(oas):
    for oa, _, _, _, m, f, ages, lot, little, notl, _ in oas:
        assert sum(ages.values()) == m + f == lot + little + notl, oa


_check_fixture(_OAS)

_FOOTER = [",,,,", "Crown copyright 2013,,,,",
           '"For further information on variables, see www.scotlandscensus.gov.uk/variables",,,,',
           '"In order to protect against disclosure, some records have been swapped",,,,']


def _num(n):
    """NRS style: thousands commas quoted, '-' for nil."""
    return "-" if n == 0 else f'"{n:,}"'


def _write_nrs(path, title, header, rows):
    lines = ["Scotland's Census 2011 - National Records of Scotland,,,,", title, "All people,,,,",
             "", header] + [",".join(map(str, r)) for r in rows] + _FOOTER
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def _write_inputs(tmp_path, oas=_OAS, order_seed=1, mid_factor=None, mid_kwargs=None):
    """Write every input in a different, deliberately shuffled OA row order."""
    rng = np.random.default_rng(order_seed)

    def shuffled():
        idx = list(range(len(oas)))
        rng.shuffle(idx)
        return [oas[i] for i in idx]

    tot_pop = sum(o[4] + o[5] for o in oas)
    # KS101SC
    pop_rows = [["Scotland", _num(tot_pop), _num(sum(o[4] for o in oas)),
                 _num(sum(o[5] for o in oas)), _num(tot_pop)]]
    pop_rows += [[o[0], _num(o[4] + o[5]), _num(o[4]), _num(o[5]), _num(o[4] + o[5])]
                 for o in shuffled()]
    ks101 = _write_nrs(tmp_path / "KS101SC.csv", "Table KS101SC - Usual resident population,,,,",
                       ",All people,Males,Females,Lives in a household", pop_rows)
    # QS103SC: every single-year column from config, "All people" first
    age_rows = [["Scotland", _num(tot_pop)] + ["-"] * len(SCOT_AGE_COLS)]
    for o in shuffled():
        age_rows.append([o[0], _num(o[4] + o[5])] + [_num(o[6].get(c, 0)) for c in SCOT_AGE_COLS])
    qs103 = _write_nrs(tmp_path / "QS103.csv", "Table QS103SC - Age by single year,,,,",
                       ",All people," + ",".join(f'"{c}"' for c in SCOT_AGE_COLS), age_rows)
    # QS303SC
    dis_rows = [["Scotland", _num(tot_pop), "-", "-", "-"]]
    for o in shuffled():
        dis_rows.append([o[0], _num(o[7] + o[8] + o[9]), _num(o[7]), _num(o[8]), _num(o[9])])
    qs303 = _write_nrs(tmp_path / "QS303.csv", "Table QS303SC - Long-term health problem or disability,,,,",
                       ",All people,Day-to-day activities limited a lot,"
                       "Day-to-day activities limited a little,Day-to-day activities not limited",
                       dis_rows)
    # urban / rural lookup (plain CSV)
    ur = pd.DataFrame([{"OA2011": o[0], "UR6_2013_2014": o[10]} for o in shuffled()])
    ur_path = tmp_path / "urb_rur.csv"
    ur.to_csv(ur_path, index=False)
    # OA -> council lookup in the NRS index layout (code only), one row per OA (FIX-12: a repeated OA now raises)
    lk = pd.DataFrame([{"OutputArea2011Code": o[0], "DataZone2011Code": f"DZ{i}{k}",
                        "CouncilArea2011Code": _LA_CODE[o[1]]}
                       for i, o in enumerate(shuffled()) for k in range(1)])
    lk_path = tmp_path / "OA_TO_HIGHER_AREAS.csv"
    lk.to_csv(lk_path, index=False, encoding="ISO-8859-1")
    names = pd.DataFrame({"CouncilArea2011Code": list(_LA_CODE.values()),
                          "CouncilArea2011Name": list(_LA_CODE.keys())})
    names_path = tmp_path / "COUNCIL AREA 2011 LOOKUP.csv"
    names.to_csv(names_path, index=False, encoding="ISO-8859-1")
    # mid-2011 workbook: by default every council equals its census total (factor 1)
    census = {}
    for o in oas:
        census[o[1]] = census.get(o[1], 0) + o[4] + o[5]
    mid_totals = {la: census[la] * (mid_factor or {}).get(la, 1) for la in census}
    mid_path = _write_mid_workbook(tmp_path / "nrs-mye-time-series.xlsx", mid_totals,
                                   **(mid_kwargs or {}))
    # PWC shapefile
    pwc = gpd.GeoDataFrame({"code": [o[0] for o in shuffled()]},
                           geometry=[Point(0, 0)] * len(oas), crs="EPSG:27700")
    xy = {o[0]: Point(o[2], o[3]) for o in oas}
    pwc["geometry"] = pwc["code"].map(xy)
    pwc = pwc.set_geometry("geometry")
    pwc_path = tmp_path / "pwc" / "OutputArea2011_PWC.shp"
    pwc_path.parent.mkdir()
    pwc.to_file(pwc_path)
    stops_path = tmp_path / "Stops.feather"
    _STOPS.to_feather(stops_path)
    return {"inputs": {"sc_usual_pop": {"path": ks101, "skiprows": 4, "skipfooter": 4},
                       "sc_age": {"path": qs103, "skiprows": 4, "skipfooter": 4},
                       "sc_disability": {"path": qs303, "skiprows": 4, "skipfooter": 4},
                       "sc_urban_rural": {"path": str(ur_path)},
                       "sc_mid2011": {"path": mid_path, "sheet": "Table 1", "skiprows": 4}},
            "argv": ["--stops", str(stops_path), "--pwc", str(pwc_path), "--oa-la", str(lk_path),
                     "--council-names", str(names_path),
                     "--output", str(tmp_path / "out.csv")],
            "out": tmp_path / "out.csv"}


def _run(sdg, monkeypatch, tmp_path, flag=False, oas=_OAS, order_seed=1, **kw):
    spec = _write_inputs(tmp_path, oas, order_seed, **kw)
    monkeypatch.setitem(sdg.CONFIG, "inputs", spec["inputs"])
    monkeypatch.setitem(sdg.CONFIG, "use_highly_serviced", flag)
    # these tests use large factors (2, 0.5, 1.5) so scaled counts are easy to check; FIX-12's
    # 0.9 to 1.1 guard is tested in test_scotland_guards.py
    monkeypatch.setattr(sdg, "SCALE_FACTOR_RANGE", (0.1, 10))
    sdg.main(spec["argv"])
    return pd.read_csv(spec["out"], keep_default_na=False, na_values=[""])


@pytest.fixture
def results(sdg, monkeypatch, tmp_path):
    return _run(sdg, monkeypatch, tmp_path)


_BLANK = {"Sex": None, "Age": None, "Disability Status": None, "Urban/Rural": None}


def _get(res, la, series, measure, **dims):
    want = {**_BLANK, **dims}
    mask = (res["Local Authority"] == la) & (res["Series"].fillna("") == series) \
        & (res["Unit Measure"] == measure)
    for col, v in want.items():
        blank = res[col].isna() | (res[col].astype(str) == "")
        mask &= blank if v is None else (res[col] == v)
    sel = res[mask]
    assert len(sel) == 1, f"expected one row for {la} {series!r} {measure} {dims}, got {len(sel)}"
    return float(sel["Value"].iloc[0])


def _check(res, la, total, served, **dims):
    assert _get(res, la, "", "individual", **dims) == total
    assert _get(res, la, "Served", "individual", **dims) == served
    assert _get(res, la, "Unserved", "individual", **dims) == total - served
    assert _get(res, la, "Served", "percent", **dims) == pytest.approx(served / total * 100, abs=0.006)
    assert _get(res, la, "Unserved", "percent", **dims) == pytest.approx(
        (total - served) / total * 100, abs=0.006)


# ---- served / not served --------------------------------------------------------------------

def test_la_totals_served_proportion(results):
    # Alpha served: S1 100 (400 m bus) + S3 300 (900 m rail) + S4 50 (1000.0 m rail) of 720.
    _check(results, "Alpha", 720, 450)
    # Beta served: S6 80 (499.5 m) + S8 400 (300 m) + S9 120 (316 m from bus1) of 1200.
    # S7 (500.5 m, 100) and S10 (500) are not served.
    _check(results, "Beta", 1200, 600)


def test_just_inside_served_just_outside_not_served(results):
    # S6 (rural, 499.5 m) is served; S9 (rural) is served; S7 (urban, 500.5 m) is not.
    _check(results, "Beta", 200, 200, **{"Urban/Rural": "Rural"})
    _check(results, "Beta", 1000, 400, **{"Urban/Rural": "Urban"})


def test_bus_700m_not_served_rail_900m_and_1000m_served_rail_1100m_not(results):
    _check(results, "Alpha", 470, 400, **{"Urban/Rural": "Urban"})   # S1, S3 served, S5 (1100 m) not
    _check(results, "Alpha", 250, 50, **{"Urban/Rural": "Rural"})    # S2 (700 m bus) not, S4 edge yes


def test_stop_in_other_la_serves_centroid(results):
    # S9 is in Beta but only bus1 (in Alpha's area) is near it
    assert _get(results, "Beta", "Served", "individual", **{"Urban/Rural": "Rural"}) == 200



def test_all_las_present(results):
    assert set(results["Local Authority"]) == {"Alpha", "Beta", "Gamma"}


# ---- breakdowns -----------------------------------------------------------------------------

def test_sex_breakdown(results):
    _check(results, "Alpha", 345, 225, Sex="male")      # 60 + 90 + 140 + 25 + 30; served 60+140+25
    _check(results, "Alpha", 375, 225, Sex="female")
    _check(results, "Beta", 600, 300, Sex="male")
    _check(results, "Beta", 600, 300, Sex="female")


def test_age_breakdown_alpha_by_oa_code(results):
    expected = {  # age bin: (total, served)
        "0-4": (60, 40), "5-9": (20, 0), "25-29": (200, 100), "40-44": (200, 200),
        "65-69": (90, 40), "85-89": (80, 0), "90+": (70, 70)}
    for age in AGE_BINS:
        total, served = expected.get(age, (0, 0))
        assert _get(results, "Alpha", "", "individual", Age=age) == total, age
        assert _get(results, "Alpha", "Served", "individual", Age=age) == served, age


def test_age_breakdown_beta(results):
    expected = {"0-4": (110, 70), "5-9": (30, 30), "25-29": (850, 350), "40-44": (100, 100),
                "65-69": (110, 50)}
    for age in AGE_BINS:
        total, served = expected.get(age, (0, 0))
        assert _get(results, "Beta", "", "individual", Age=age) == total, age
        assert _get(results, "Beta", "Served", "individual", Age=age) == served, age


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_age_join_is_by_oa_code_not_row_position(sdg, monkeypatch, tmp_path, seed):
    # Every input table is written in a different random OA order. A positional join of ages to
    # population would put the wrong ages on the wrong OAs and change the Alpha age counts.
    res = _run(sdg, monkeypatch, tmp_path, order_seed=seed)
    assert _get(res, "Alpha", "", "individual", Age="90+") == 70
    assert _get(res, "Alpha", "Served", "individual", Age="0-4") == 40
    assert _get(res, "Alpha", "", "individual", Age="85-89") == 80
    assert _get(res, "Beta", "Served", "individual", Age="25-29") == 350


def test_age_join_survives_a_row_missing_from_the_age_table(sdg, monkeypatch, tmp_path):
    # Original error 42: dropping one row moved every later OA's ages. Here the age table lacks
    # S00000002 (the 5-9 / 85-89 OA); the others must keep their own ages.
    spec = _write_inputs(tmp_path)
    qs103 = Path(spec["inputs"]["sc_age"]["path"])
    lines = [ln for ln in qs103.read_text(encoding="utf-8").splitlines()
             if not ln.startswith("S00000002,")]
    qs103.write_text("\n".join(lines) + "\n", encoding="utf-8")
    monkeypatch.setitem(sdg.CONFIG, "inputs", spec["inputs"])
    monkeypatch.setitem(sdg.CONFIG, "use_highly_serviced", False)
    sdg.main(spec["argv"])
    res = pd.read_csv(spec["out"], keep_default_na=False, na_values=[""])
    assert _get(res, "Alpha", "", "individual", Age="90+") == 70
    assert _get(res, "Alpha", "", "individual", Age="40-44") == 200
    assert _get(res, "Alpha", "", "individual", Age="25-29") == 100   # S1 50 + S4 50 (S2's 100 gone)
    assert _get(res, "Alpha", "", "individual", Age="85-89") == 0


def test_disability_breakdown_census_counts(results):
    _check(results, "Alpha", 140, 80, **{"Disability Status": "Disabled"})
    _check(results, "Alpha", 580, 370, **{"Disability Status": "Non-disabled"})
    _check(results, "Beta", 190, 80, **{"Disability Status": "Disabled"})
    _check(results, "Beta", 1010, 520, **{"Disability Status": "Non-disabled"})


def test_urban_rural_breakdown_alpha_and_beta(results):
    _check(results, "Beta", 1000, 400, **{"Urban/Rural": "Urban"})
    _check(results, "Beta", 200, 200, **{"Urban/Rural": "Rural"})


@pytest.mark.parametrize("la", ["Alpha", "Beta"])
def test_each_breakdown_sums_to_la_total(results, la):
    total = _get(results, la, "", "individual")
    served = _get(results, la, "Served", "individual")
    groups = {"Sex": ["male", "female"], "Urban/Rural": ["Urban", "Rural"],
              "Disability Status": ["Disabled", "Non-disabled"], "Age": AGE_BINS}
    for col, cats in groups.items():
        assert sum(_get(results, la, "", "individual", **{col: c}) for c in cats) == total, col
        assert sum(_get(results, la, "Served", "individual", **{col: c}) for c in cats) == served, col


def test_served_plus_unserved_equals_total_and_percent_in_range(results):
    ind = results[(results["Unit Measure"] == "individual") & (results["Local Authority"] != "Gamma")]
    keys = ["Local Authority", "Sex", "Age", "Disability Status", "Urban/Rural"]
    piv = ind.fillna({k: "" for k in keys}).assign(Series=lambda d: d["Series"].fillna("")) \
        .pivot_table(index=keys, columns="Series", values="Value", aggfunc="sum")
    assert (piv["Served"] + piv["Unserved"] == piv[""]).all()
    pct = results[results["Unit Measure"] == "percent"]["Value"].astype(float)
    assert pct.between(0, 100).all()


# ---- disability on its own denominator; zero-population guard --------------------------------

def test_disability_percentages_use_census_counts_as_denominator(sdg, monkeypatch, tmp_path):
    # M1: pop 100 served, census disability total 90 (10 + 10 + 70). M2: pop 200 unserved,
    # disability total 180 (30 + 20 + 130). Disabled 70 (20 served), Non-disabled 200 (70 served).
    # KS101 (mid-2011 style base) and QS303 counts therefore differ, as the QS303 file allows.
    oas = [("S00000101", "Mu", 100400, 200000, 50, 50, {"27": 100}, 10, 10, 70, 1),
           ("S00000102", "Mu", 100700, 200000, 100, 100, {"27": 200}, 30, 20, 130, 1)]
    spec = _write_inputs(tmp_path, [(*o[:7], 0, 0, 0, o[10]) for o in oas])  # placeholder files
    # overwrite QS303 with counts that do not sum to the OA population
    rows = [["Scotland", _num(270), "-", "-", "-"]] + [
        [o[0], _num(o[7] + o[8] + o[9]), _num(o[7]), _num(o[8]), _num(o[9])] for o in reversed(oas)]
    _write_nrs(spec["inputs"]["sc_disability"]["path"],
               "Table QS303SC - Long-term health problem or disability,,,,",
               ",All people,Day-to-day activities limited a lot,"
               "Day-to-day activities limited a little,Day-to-day activities not limited", rows)
    monkeypatch.setitem(sdg.CONFIG, "inputs", spec["inputs"])
    monkeypatch.setitem(sdg.CONFIG, "use_highly_serviced", False)
    sdg.main(spec["argv"])
    res = pd.read_csv(spec["out"], keep_default_na=False, na_values=[""])
    _check(res, "Mu", 70, 20, **{"Disability Status": "Disabled"})
    _check(res, "Mu", 200, 70, **{"Disability Status": "Non-disabled"})
    assert _get(res, "Mu", "", "individual") == 300          # La total still the OA population
    assert _get(res, "Mu", "Served", "individual") == 100


def test_zero_population_oa_gives_no_nan_or_inf(results):
    vals = pd.to_numeric(results["Value"], errors="coerce")
    assert vals.notna().all()
    assert not np.isinf(vals).any()


def test_zero_population_oa_in_mixed_la_changes_nothing(results):
    # Alpha holds S12 (pop 0, 50 m from bus1): totals, disability and percentages are unaffected
    _check(results, "Alpha", 720, 450)
    _check(results, "Alpha", 140, 80, **{"Disability Status": "Disabled"})


def test_whole_la_with_zero_population_has_zero_counts_and_no_undefined_percentages(results):
    g = results[results["Local Authority"] == "Gamma"]
    assert len(g) > 0
    ind = g[g["Unit Measure"] == "individual"]
    assert (pd.to_numeric(ind["Value"]) == 0).all()
    pct = g[g["Unit Measure"] == "percent"]["Value"]
    ok = pd.to_numeric(pct, errors="coerce")
    assert ok.notna().all() and not np.isinf(ok).any()   # E&W omits these rows; none may be NaN


# ---- highly serviced stops ------------------------------------------------------------------

def _hss(bus_codes, rail_tiplocs):
    bus = pd.DataFrame({"ATCOCode": bus_codes, "NaptanCode": [c.lower() for c in bus_codes],
                        "Easting": 0.0, "Northing": 0.0})
    train = pd.DataFrame({"tiploc_code": rail_tiplocs, "crs_code": ["XXX"] * len(rail_tiplocs),
                          "Easting": 0.0, "Northing": 0.0})
    return bus, train


def test_filter_highly_serviced_keeps_listed_bus_and_rail_by_tiploc(sdg):
    bus, train = _hss(["BUSONE"], ["RAILA"])
    kept = sdg._filter_highly_serviced(_STOPS, bus, train)
    assert list(kept["ATCOCode"]) == ["BUSONE", "9100RAILA"]


def _with_hss_files(sdg, monkeypatch, tmp_path, write_bus=True, write_train=True,
                    bus=("BUSONE",), rail=("RAILA",)):
    d = tmp_path / "hss"
    d.mkdir()
    bus_path, train_path = d / "bus_highly_serviced_stops.feather", \
        d / "train_highly_serviced_stops.feather"
    monkeypatch.setattr(sdg, "BUS_HSS_PATH", str(bus_path))
    monkeypatch.setattr(sdg, "TRAIN_HSS_PATH", str(train_path))
    b, t = _hss(list(bus), list(rail))
    if write_bus:
        b.to_feather(bus_path)
    if write_train:
        t.to_feather(train_path)


def test_highly_serviced_on_drops_centroids_near_only_unlisted_stops(sdg, monkeypatch, tmp_path):
    _with_hss_files(sdg, monkeypatch, tmp_path)
    res = _run(sdg, monkeypatch, tmp_path, flag=True)
    _check(res, "Alpha", 720, 450)   # bus1 and rail are listed
    _check(res, "Beta", 1200, 120)   # bus3 unlisted: only S9 (316 m from bus1) is served


def test_highly_serviced_off_uses_all_stops_even_when_files_exist(sdg, monkeypatch, tmp_path):
    _with_hss_files(sdg, monkeypatch, tmp_path)
    res = _run(sdg, monkeypatch, tmp_path, flag=False)
    _check(res, "Beta", 1200, 600)


def test_highly_serviced_off_does_not_need_the_files(sdg, monkeypatch, tmp_path):
    monkeypatch.setattr(sdg, "BUS_HSS_PATH", str(tmp_path / "nope_bus.feather"))
    monkeypatch.setattr(sdg, "TRAIN_HSS_PATH", str(tmp_path / "nope_train.feather"))
    res = _run(sdg, monkeypatch, tmp_path, flag=False)
    _check(res, "Alpha", 720, 450)


def test_highly_serviced_rail_unlisted_does_not_serve(sdg, monkeypatch, tmp_path):
    _with_hss_files(sdg, monkeypatch, tmp_path, bus=("BUSONE", "BUSTHREE"), rail=("OTHER",))
    res = _run(sdg, monkeypatch, tmp_path, flag=True)
    _check(res, "Alpha", 720, 100)
    _check(res, "Beta", 1200, 600)


@pytest.mark.parametrize("write_bus, write_train, missing", [
    (False, False, "bus_highly_serviced_stops"),
    (True, False, "train_highly_serviced_stops"),
    (False, True, "bus_highly_serviced_stops"),
])
def test_main_flag_on_with_missing_hss_file_raises_and_writes_nothing(
        sdg, monkeypatch, tmp_path, write_bus, write_train, missing):
    _with_hss_files(sdg, monkeypatch, tmp_path, write_bus, write_train)
    with pytest.raises(FileNotFoundError, match=missing):
        _run(sdg, monkeypatch, tmp_path, flag=True)
    assert not (tmp_path / "out.csv").exists()


def test_config_default_is_use_highly_serviced_true():
    assert _CFG["use_highly_serviced"] is True


# ---- output format --------------------------------------------------------------------------

def test_output_columns_and_order_match_england_and_wales(results):
    assert list(results.columns) == [
        "Year", "Sex", "Age", "Disability Status", "Local Authority", "Urban/Rural", "Series",
        "Observation Status", "Unit Multiplier", "Unit Measure", "Value"]


def test_year_is_2011(results):
    assert set(results["Year"].astype(str)) == {"2011"}


def test_category_vocabularies_match_england_and_wales(results):
    assert set(results["Sex"].dropna()) == {"male", "female"}
    assert set(results["Disability Status"].dropna()) == {"Disabled", "Non-disabled"}
    assert set(results["Urban/Rural"].dropna()) == {"Urban", "Rural"}
    assert set(results["Age"].dropna()) == set(AGE_BINS)
    assert set(results["Series"].fillna("")) == {"", "Served", "Unserved"}
    assert set(results["Unit Measure"]) == {"individual", "percent"}


def test_total_rows_have_blank_disaggregations(results):
    row = results[(results["Local Authority"] == "Alpha") & results["Sex"].isna()
                  & results["Age"].isna() & results["Disability Status"].isna()
                  & results["Urban/Rural"].isna() & (results["Unit Measure"] == "individual")]
    assert len(row) == 3   # total, served, unserved


# ---- mid-2011 population scaling -----------------------------------------------------------------

def test_config_has_sc_mid2011_input():
    spec = _CFG["inputs"]["sc_mid2011"]
    assert spec["path"] == "data/population_estimates/scotland/nrs-mye-time-series.xlsx"
    assert spec["sheet"] == "Table 1" and spec["skiprows"] == 4


def test_read_nrs_mid2011_keeps_persons_2011_councils_only(tmp_path):
    p = _write_mid_workbook(tmp_path / "w.xlsx", {"Alpha": 1440, "Beta": 600, "Gamma": 0})
    df = di.read_nrs_mid2011(p, sheet="Table 1", skiprows=4)
    assert list(df.columns) == ["code", "total"]
    got = dict(zip(df["code"], df["total"]))
    assert got == {"S12000046": 1440, "S12000024": 600, "S12000033": 0}   # no Scotland, no decoys
    assert len(df) == 3


def test_read_nrs_mid2011_works_with_default_options(tmp_path):
    p = _write_mid_workbook(tmp_path / "w.xlsx", {"Alpha": 1440})
    df = di.read_nrs_mid2011(p)
    assert dict(zip(df["code"], df["total"])) == {"S12000046": 1440}


@pytest.fixture
def scaled(sdg, monkeypatch, tmp_path):
    # Alpha census 720 -> mid-2011 1440 (factor 2); Beta census 1200 -> 600 (factor 0.5);
    # Gamma has no people. Alpha and Beta are looked up under their 2011 codes.
    return _run(sdg, monkeypatch, tmp_path, mid_factor={"Alpha": 2, "Beta": 0.5})


def test_council_totals_equal_mid_2011_and_served_scales_with_it(scaled):
    _check(scaled, "Alpha", 1440, 900)    # 450 served * 2
    _check(scaled, "Beta", 600, 300)      # 600 served * 0.5
    assert _get(scaled, "Alpha", "Served", "percent") == pytest.approx(62.5, abs=0.006)
    assert _get(scaled, "Beta", "Served", "percent") == pytest.approx(50.0, abs=0.006)


def test_scotland_total_is_sum_of_councils(scaled):
    tot = scaled[scaled["Sex"].isna() & scaled["Age"].isna() & scaled["Disability Status"].isna()
                 & scaled["Urban/Rural"].isna() & scaled["Series"].isna()
                 & (scaled["Unit Measure"] == "individual")]
    assert float(tot["Value"].sum()) == 1440 + 600 + 0


def test_scaled_sex_breakdown(scaled):
    _check(scaled, "Alpha", 690, 450, Sex="male")
    _check(scaled, "Alpha", 750, 450, Sex="female")
    _check(scaled, "Beta", 300, 150, Sex="male")
    _check(scaled, "Beta", 300, 150, Sex="female")


def test_scaled_age_breakdown(scaled):
    alpha = {"0-4": (120, 80), "5-9": (40, 0), "25-29": (400, 200), "40-44": (400, 400),
             "65-69": (180, 80), "85-89": (160, 0), "90+": (140, 140)}
    beta = {"0-4": (55, 35), "5-9": (15, 15), "25-29": (425, 175), "40-44": (50, 50),
            "65-69": (55, 25)}
    for la, exp in (("Alpha", alpha), ("Beta", beta)):
        for age in AGE_BINS:
            total, served = exp.get(age, (0, 0))
            assert _get(scaled, la, "", "individual", Age=age) == total, (la, age)
            assert _get(scaled, la, "Served", "individual", Age=age) == served, (la, age)


def test_scaled_disability_and_urban_rural(scaled):
    _check(scaled, "Alpha", 280, 160, **{"Disability Status": "Disabled"})
    _check(scaled, "Alpha", 1160, 740, **{"Disability Status": "Non-disabled"})
    _check(scaled, "Beta", 95, 40, **{"Disability Status": "Disabled"})
    _check(scaled, "Beta", 505, 260, **{"Disability Status": "Non-disabled"})
    _check(scaled, "Alpha", 940, 800, **{"Urban/Rural": "Urban"})
    _check(scaled, "Alpha", 500, 100, **{"Urban/Rural": "Rural"})
    _check(scaled, "Beta", 500, 200, **{"Urban/Rural": "Urban"})
    _check(scaled, "Beta", 100, 100, **{"Urban/Rural": "Rural"})


@pytest.mark.parametrize("la", ["Alpha", "Beta"])
def test_scaled_breakdowns_still_sum_to_council_total(scaled, la):
    total = _get(scaled, la, "", "individual")
    served = _get(scaled, la, "Served", "individual")
    groups = {"Sex": ["male", "female"], "Urban/Rural": ["Urban", "Rural"],
              "Disability Status": ["Disabled", "Non-disabled"], "Age": AGE_BINS}
    for col, cats in groups.items():
        assert sum(_get(scaled, la, "", "individual", **{col: c}) for c in cats) == total, col
        assert sum(_get(scaled, la, "Served", "individual", **{col: c}) for c in cats) == served, col


def test_scaled_zero_population_council_stays_zero_without_nan(scaled):
    g = scaled[scaled["Local Authority"] == "Gamma"]
    vals = pd.to_numeric(g["Value"], errors="coerce")
    assert vals.notna().all() and not np.isinf(vals).any()
    assert (pd.to_numeric(g[g["Unit Measure"] == "individual"]["Value"]) == 0).all()


def test_fractional_factor_keeps_totals_and_shares(sdg, monkeypatch, tmp_path):
    # Alpha factor 1.5: total 1080, served 675 (both exact); male 517.5 may be rounded either way.
    res = _run(sdg, monkeypatch, tmp_path, mid_factor={"Alpha": 1.5})
    assert _get(res, "Alpha", "", "individual") == pytest.approx(1080, abs=1)
    assert _get(res, "Alpha", "Served", "individual") == pytest.approx(675, abs=1)
    assert _get(res, "Alpha", "", "individual", Sex="male") == pytest.approx(517.5, abs=1)
    assert _get(res, "Alpha", "", "individual", Age="90+") == pytest.approx(105, abs=1)
    assert _get(res, "Alpha", "Served", "percent") == pytest.approx(62.5, abs=0.1)


def test_council_scaled_by_its_2011_code_row_not_the_newer_code_row(sdg, monkeypatch, tmp_path):
    # Alpha's OAs carry S12000046. The workbook has S12000046 with 2011 rows (1440) and S12000049
    # with a 2019 row only (decoy 424242): Alpha must use the S12000046 2011 row. Same for Beta
    # (S12000024 = 600, decoy under S12000048).
    res = _run(sdg, monkeypatch, tmp_path, mid_factor={"Alpha": 2, "Beta": 0.5})
    assert _get(res, "Alpha", "", "individual") == 1440
    assert _get(res, "Beta", "", "individual") == 600


def test_unchanged_code_council_is_looked_up_under_its_own_code(sdg, monkeypatch, tmp_path):
    # Mu has the unchanged code S12000041; mid-2011 300 -> 600 (factor 2)
    oas = [("S00000101", "Mu", 100400, 200000, 50, 50, {"27": 100}, 10, 10, 80, 1),
           ("S00000102", "Mu", 100700, 200000, 100, 100, {"27": 200}, 30, 20, 150, 1)]
    res = _run(sdg, monkeypatch, tmp_path, oas=oas, mid_factor={"Mu": 2})
    _check(res, "Mu", 600, 200)


def test_council_with_only_later_year_rows_raises_naming_the_code(sdg, monkeypatch, tmp_path):
    # Beta's code S12000024 is in the workbook but has no 2011 row (only 2019)
    with pytest.raises(ValueError, match="S12000024"):
        _run(sdg, monkeypatch, tmp_path, mid_kwargs={"later_only": ("Beta",)})
    assert not (tmp_path / "out.csv").exists()


def test_council_missing_from_workbook_raises_naming_the_code(sdg, monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="S12000024"):
        _run(sdg, monkeypatch, tmp_path, mid_kwargs={"omit": ("Beta",)})
    assert not (tmp_path / "out.csv").exists()


# ---- real data ------------------------------------------------------------------------------

@pytest.mark.data
@pytest.mark.slow
def test_real_total_population_matches_nrs_mid_2011(tmp_path, monkeypatch):
    needed = ["data/KS101SC.csv", "data/QS103_scotland_age.csv",
              "data/disability_status/QS303_scotland.csv",
              "data/urban_rural/scotland/oa2011_urban_rural_2013_2014.csv",
              "data/pop_weighted_centroids/scotland/2011/OutputArea2011_PWC.shp",
              "data/population_estimates/scotland/nrs-mye-time-series.xlsx",
              "data/stops/Stops.feather"]
    if not all((REPO / p).exists() for p in needed):
        pytest.skip("Scotland inputs not present in data/")
    import SDG_scotland as sdg
    monkeypatch.setitem(sdg.CONFIG, "use_highly_serviced", False)
    out = tmp_path / "SC_results.csv"
    sdg.main(["--output", str(out)])
    res = pd.read_csv(out, keep_default_na=False, na_values=[""])
    tot = res[res["Sex"].isna() & res["Age"].isna() & res["Disability Status"].isna()
              & res["Urban/Rural"].isna() & res["Series"].isna() & (res["Unit Measure"] == "individual")]
    total = float(tot["Value"].sum())
    assert math.isclose(total, 5_299_900, rel_tol=0.005)          # NRS mid-2011, Scotland
    # Scaling keeps floats, so the sum is exact unless output counts are rounded or truncated, which
    # loses less than 1 per council (32 councils).
    assert abs(total - 5_299_900) <= 32
