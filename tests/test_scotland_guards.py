"""FIX-12 (Scotland): guard rails in src/SDG_scotland.py, on tiny synthetic frames.

API ASSUMED (all failures are ValueError, matching the module's existing raises; FileNotFoundError
for a missing file, as di.read_file_if_exists already does):

    build_scotland_df(pop, pwc, oa_la, age, disability, urb_rur, age_cols)
        - raises ValueError naming the offending OA code when oa_la ("oa11cd"), age (OA column),
          disability ("OA11CD"), urb_rur ("OA2011") or pwc ("code") repeats an OA code. The silent
          drop_duplicates is gone. (NOTE: the main()-level fixture in test_sdg_scotland.py repeats
          every lookup row 3x; that fixture, and test_oa_lookup_duplicates_do_not_double_count,
          must change with this guard.)
        - raises ValueError when pwc is empty, when fewer than 99.9 % of the pop OAs have a
          centroid, or when pwc.crs is not EPSG:27700 (including crs None).
        - merges are validated (a many-to-many merge raises; the OA-uniqueness check is the
          visible effect and is what is tested).
    scale_to_mid2011(df, mid2011)
        - raises ValueError naming the council code when mid2011["code"] repeats.
        - raises ValueError when any council factor is outside 0.9 to 1.1. A council with a census
          total of 0 and mid-2011 of 0 (factor 0.0) stays allowed.
        - logs the factor range at INFO.
    main(argv): raises ValueError for a stops file with no rows, FileNotFoundError for a missing
        stops or centroid file, before any output is written.
"""
import logging

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point

import SDG_scotland as sdg
from tests.test_sdg_scotland import _write_inputs

AGE_COLS = ["Under 1", "27"]


def _inputs(n=10, drop_pwc=(), crs="EPSG:27700"):
    codes = [f"S{i:08d}" for i in range(1, n + 1)]
    pop = pd.DataFrame({"All people": 10, "Males": 5, "Females": 5}, index=codes)
    kept = [c for c in codes if c not in set(drop_pwc)]
    pwc = gpd.GeoDataFrame({"code": kept}, geometry=[Point(100000 + i, 200000) for i in range(len(kept))],
                           crs=crs)
    oa_la = pd.DataFrame({"oa11cd": codes, "council_code": "S12000046", "ladnm": "Alpha"})
    age = pd.DataFrame({"index": range(n), "OA": codes, "Under 1": 4, "27": 6})
    dis = pd.DataFrame({"OA11CD": codes, "disab_ltd_lot": 1, "disab_ltd_little": 2,
                        "disab_not_ltd": 7})
    ur = pd.DataFrame({"OA2011": codes, "urb_rur_class": "Urban"})
    return dict(pop=pop, pwc=pwc, oa_la=oa_la, age=age, disability=dis, urb_rur=ur,
                age_cols=AGE_COLS)


def _build(**over):
    args = _inputs()
    args.update(over)
    return sdg.build_scotland_df(**args)


def test_valid_inputs_build_one_row_per_oa():
    out = _build()
    assert len(out) == 10 and out["OA11CD"].is_unique
    assert out["pop_count"].sum() == 100


# ---- OA uniqueness ------------------------------------------------------------------------------
def _dup_first_row(df):
    return pd.concat([df, df.iloc[[0]]], ignore_index=True)


@pytest.mark.parametrize("key, col", [("oa_la", "oa11cd"), ("age", "OA"),
                                      ("disability", "OA11CD"), ("urb_rur", "OA2011"),
                                      ("pwc", "code")])
def test_duplicate_oa_in_a_table_raises_naming_the_oa(key, col):
    args = _inputs()
    dup = _dup_first_row(args[key])
    if key == "pwc":
        dup = gpd.GeoDataFrame(dup, geometry="geometry", crs="EPSG:27700")
    with pytest.raises(ValueError, match="S00000001"):
        _build(**{key: dup})


def test_duplicate_oa_with_conflicting_council_raises():
    lookup = _inputs()["oa_la"]
    extra = lookup.iloc[[0]].assign(council_code="S12000024", ladnm="Beta")
    with pytest.raises(ValueError, match="S00000001"):
        _build(oa_la=pd.concat([lookup, extra], ignore_index=True))


# ---- centroids ----------------------------------------------------------------------------------
def test_empty_centroids_raise():
    pwc = _inputs()["pwc"].iloc[0:0]
    with pytest.raises(ValueError, match="(?i)centroid"):
        _build(pwc=pwc)


def test_centroid_coverage_below_99_9_percent_raises():
    args = _inputs(n=2000, drop_pwc=[f"S{i:08d}" for i in range(1, 6)])  # 99.75 %
    with pytest.raises(ValueError, match="(?i)centroid"):
        sdg.build_scotland_df(**args)


def test_centroid_coverage_above_99_9_percent_passes_and_keeps_unserved_oa():
    args = _inputs(n=2000, drop_pwc=["S00000001"])  # 99.95 %
    out = sdg.build_scotland_df(**args)
    assert len(out) == 2000 and out["geometry"].isna().sum() == 1


def test_missing_centroid_for_a_small_fixture_oa_now_raises():
    # 1 of 10 OAs is 90 % coverage: below the 99.9 % threshold
    with pytest.raises(ValueError, match="(?i)centroid"):
        sdg.build_scotland_df(**_inputs(n=10, drop_pwc=["S00000001"]))


# ---- CRS ----------------------------------------------------------------------------------------
def test_centroids_in_wgs84_raise_naming_27700():
    with pytest.raises(ValueError, match="27700"):
        sdg.build_scotland_df(**_inputs(crs="EPSG:4326"))


def test_centroids_without_a_crs_raise():
    args = _inputs()
    args["pwc"] = args["pwc"].set_crs(None, allow_override=True)
    with pytest.raises(ValueError, match="27700"):
        sdg.build_scotland_df(**args)


def test_centroids_in_27700_pass():
    assert _build().crs.to_epsg() == 27700


# ---- stops / centroid files in main -------------------------------------------------------------
def _spec(tmp_path, monkeypatch):
    spec = _write_inputs(tmp_path)
    monkeypatch.setitem(sdg.CONFIG, "inputs", spec["inputs"])
    monkeypatch.setitem(sdg.CONFIG, "use_highly_serviced", False)
    return spec


def _argv_with(spec, flag, value):
    argv = list(spec["argv"])
    argv[argv.index(flag) + 1] = str(value)
    return argv


def test_main_with_empty_stops_file_raises_and_writes_nothing(tmp_path, monkeypatch):
    spec = _spec(tmp_path, monkeypatch)
    empty = tmp_path / "empty_stops.feather"
    pd.read_feather(spec["argv"][1]).iloc[0:0].reset_index(drop=True).to_feather(empty)
    with pytest.raises(ValueError, match="(?i)stops"):
        sdg.main(_argv_with(spec, "--stops", empty))
    assert not spec["out"].exists()


def test_main_with_missing_stops_file_raises_and_writes_nothing(tmp_path, monkeypatch):
    spec = _spec(tmp_path, monkeypatch)
    with pytest.raises(FileNotFoundError, match="nope"):
        sdg.main(_argv_with(spec, "--stops", tmp_path / "nope.feather"))
    assert not spec["out"].exists()


def test_main_with_missing_centroid_file_raises_and_writes_nothing(tmp_path, monkeypatch):
    spec = _spec(tmp_path, monkeypatch)
    with pytest.raises(FileNotFoundError, match="nope"):
        sdg.main(_argv_with(spec, "--pwc", tmp_path / "nope.shp"))
    assert not spec["out"].exists()


def test_main_with_valid_inputs_still_writes_output(tmp_path, monkeypatch):
    spec = _spec(tmp_path, monkeypatch)
    sdg.main(spec["argv"])
    assert spec["out"].exists()


# ---- mid-2011 table and scale factors -----------------------------------------------------------
def _scale_df(census):
    """One OA per council; census: {council code: pop_count}."""
    df = pd.DataFrame({"OA11CD": [f"O{i}" for i in range(len(census))],
                       "council_code": list(census)})
    for col in sdg._SCALED_COLS:
        df[col] = 0.0
    df["pop_count"] = [float(v) for v in census.values()]
    return df


def _mid(**totals):
    return pd.DataFrame({"code": list(totals), "total": list(totals.values())})


def test_scale_within_range_applies_factor():
    out = sdg.scale_to_mid2011(_scale_df({"A": 100, "B": 200}), _mid(A=109, B=182))
    assert out["pop_count"].tolist() == pytest.approx([109, 182])


@pytest.mark.parametrize("mid_total", [111, 89])
def test_scale_factor_outside_0_9_to_1_1_raises_naming_council(mid_total):
    with pytest.raises(ValueError, match=r"(?s)S12000046.*0\.9|S12000046.*1\.1"):
        sdg.scale_to_mid2011(_scale_df({"S12000046": 100}), _mid(S12000046=mid_total))


def test_scale_logs_factor_range(caplog):
    with caplog.at_level(logging.INFO):
        sdg.scale_to_mid2011(_scale_df({"A": 100, "B": 200}), _mid(A=95, B=210))
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "0.95" in text and "1.05" in text


def test_scale_zero_census_zero_mid_council_still_allowed():
    out = sdg.scale_to_mid2011(_scale_df({"A": 100, "Z": 0}), _mid(A=100, Z=0))
    assert out["pop_count"].tolist() == [100, 0]


def test_duplicate_council_in_mid2011_raises_naming_it():
    mid = pd.DataFrame({"code": ["A", "A", "B"], "total": [100, 105, 200]})
    with pytest.raises(ValueError, match=r"(?i)mid-?2011|council|'A'"):
        sdg.scale_to_mid2011(_scale_df({"A": 100, "B": 200}), mid)
