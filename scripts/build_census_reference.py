"""Build the per-local-authority census reference for scripts/qa_checks.py (FIX-14).

Writes a CSV with columns la, nation, census_pop: 2011 census usual-resident counts per local
authority, under the LA names the results tables use. England and Wales sums the QS303 "All
categories" column per LAD11NM, Scotland sums QS303SC "All people" per council area, and
Northern Ireland sums KS101NI "All usual residents" per 2014 local government district.

Usage (from the repo root, under a memory cap):
    python scripts/build_census_reference.py [--output data/data_output/census_reference.csv]
        [--results PATH]   # optionally list UK-table LAs with no reference row
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

REF_COLS = ["la", "nation", "census_pop"]
EW_TOTAL_COL = "All categories: Long-term health problem or disability"


def _reference(la, nation, pop) -> pd.DataFrame:
    """Reference frame from LA names and counts, one row per LA, sorted by name."""
    frame = pd.DataFrame({"la": la, "nation": nation, "census_pop": pop})
    out = frame.groupby(["la", "nation"], as_index=False)["census_pop"].sum()
    out["census_pop"] = out["census_pop"].round().astype("int64")
    return out[REF_COLS].sort_values("la", kind="stable").reset_index(drop=True)


def _read_from_header(path, is_header, encoding="utf-8-sig") -> pd.DataFrame:
    """Reads a csv as text, starting at the first line for which is_header(line) is true."""
    lines = Path(path).read_text(encoding=encoding).splitlines()
    for i, line in enumerate(lines):
        if is_header(line):
            return pd.read_csv(io.StringIO("\n".join(lines[i:])), dtype=str,
                               keep_default_na=False)
    raise ValueError(f"No header row found in {path}")


def _unmatched(codes, known, what) -> None:
    missing = sorted(set(codes) - set(known))
    if missing:
        raise ValueError(f"{len(missing)} {what}, e.g. {missing[:5]}")


def build_ew_reference(qs303_path, oa_la_path) -> pd.DataFrame:
    """England and Wales usual residents per LAD11NM from nomis QS303 (OA level)."""
    census = _read_from_header(qs303_path, lambda ln: ln.startswith('"2011 output area"'))
    census = census.rename(columns={"2011 output area": "OA11CD"})
    census = census[census["OA11CD"].str.match(r"^[EW]\d+$")]
    pop = pd.to_numeric(census[EW_TOTAL_COL].str.replace(",", ""), errors="raise")
    census = census.assign(pop=pop)
    lookup = pd.read_csv(oa_la_path, usecols=["OA11CD", "LAD11NM"], dtype=str,
                         encoding="utf-8-sig").drop_duplicates()
    _unmatched(census["OA11CD"], lookup["OA11CD"], "census output areas have no local authority")
    if not lookup["OA11CD"].is_unique:
        raise ValueError("EW OA lookup maps an output area to more than one local authority")
    merged = census.merge(lookup, on="OA11CD", how="left")
    return _reference(merged["LAD11NM"].str.strip(), "England and Wales", merged["pop"])


def build_scotland_reference(qs303_path, oa_la_path, council_names_path) -> pd.DataFrame:
    """Scotland usual residents per council area from NRS QS303SC (OA level)."""
    census = _read_from_header(qs303_path, lambda ln: ln.startswith(",") and "All people" in ln)
    census = census.rename(columns={census.columns[0]: "OA"})
    census = census[census["OA"].str.match(r"^S\d+$")]  # drops the "Scotland" row and footers
    pop = pd.to_numeric(census["All people"].str.replace(",", "").replace("-", "0"),
                        errors="raise")
    census = census.assign(pop=pop)
    oa = pd.read_csv(oa_la_path, usecols=["OutputArea2011Code", "CouncilArea2011Code"],
                     dtype=str, encoding="ISO-8859-1").drop_duplicates()
    if not oa["OutputArea2011Code"].is_unique:
        raise ValueError("Scotland OA lookup maps an output area to more than one council")
    _unmatched(census["OA"], oa["OutputArea2011Code"], "census output areas have no council")
    names = pd.read_csv(council_names_path, usecols=["CouncilArea2011Code", "CouncilArea2011Name"],
                        dtype=str, encoding="ISO-8859-1").drop_duplicates()
    merged = (census.merge(oa, left_on="OA", right_on="OutputArea2011Code", how="left")
                    .merge(names, on="CouncilArea2011Code", how="left"))
    if merged["CouncilArea2011Name"].isna().any():
        bad = merged.loc[merged["CouncilArea2011Name"].isna(), "CouncilArea2011Code"].unique()
        raise ValueError(f"council codes with no name: {sorted(bad)[:5]}")
    return _reference(merged["CouncilArea2011Name"].str.strip(), "Scotland", merged["pop"])


def build_ni_reference(usual_pop, sa_to_lgd) -> pd.DataFrame:
    """Northern Ireland usual residents per LGD2014 district from KS101NI (SA level)."""
    lgd = sa_to_lgd[["SA2011", "LGD2014NAME"]].drop_duplicates()
    if not lgd["SA2011"].is_unique:
        raise ValueError("NI SA lookup maps a small area to more than one district")
    _unmatched(usual_pop["SA Code"], lgd["SA2011"], "small areas have no local government district")
    merged = usual_pop.merge(lgd, left_on="SA Code", right_on="SA2011", how="left")
    return _reference(merged["LGD2014NAME"].str.strip(), "Northern Ireland",
                      merged["All usual residents"])


def combine_references(*frames) -> pd.DataFrame:
    """Concatenates reference frames; an LA name may appear only once."""
    ref = pd.concat(frames, ignore_index=True)[REF_COLS]
    dupes = sorted(ref.loc[ref["la"].duplicated(), "la"].unique())
    if dupes:
        raise ValueError(f"LA names appear in more than one reference: {dupes}")
    return ref


def missing_reference_las(uk_table, reference) -> list[str]:
    """Sorted LA names of non-blank "Local Authority" rows with no reference row."""
    las = uk_table["Local Authority"].fillna("").astype(str).str.strip()
    known = set(reference["la"].astype(str).str.strip())
    return sorted({la for la in las if la and la not in known})


def main(argv=None) -> int:
    import data_ingest as di
    import yaml

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", default="data/data_output/census_reference.csv")
    parser.add_argument("--ew-census", default="data/disability_status/nomis_QS303.csv")
    parser.add_argument("--ew-lookup",
                        default="data/oa_la_mapping/2011/OA11_LSOA11_MSOA11_LAD11_EW_LU.csv")
    parser.add_argument("--sc-census", default="data/disability_status/QS303_scotland.csv")
    parser.add_argument("--sc-oa-la",
                        default="data/oa_la_mapping/scotland/2011/indexes/OA_TO_HIGHER_AREAS.csv")
    parser.add_argument("--sc-council-names",
                        default="data/oa_la_mapping/scotland/2011/indexes/COUNCIL AREA 2011 LOOKUP.csv")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--results", help="UK results CSV: report LAs with no reference row")
    args = parser.parse_args(argv)

    with open(args.config) as f:
        config = yaml.safe_load(f)
    path, kwargs = di.input_spec(config, "ni_usual_pop")
    usual = di.read_ni_usual_pop(path, **kwargs)
    path, kwargs = di.input_spec(config, "ni_sa_to_lgd")
    lgd = di.read_ni_sa_to_lgd(path, **kwargs)

    ref = combine_references(
        build_ew_reference(args.ew_census, args.ew_lookup),
        build_scotland_reference(args.sc_census, args.sc_oa_la, args.sc_council_names),
        build_ni_reference(usual, lgd),
    )
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    ref.to_csv(out, index=False)
    print(f"Wrote {len(ref)} local authorities to {out}")
    print(ref.groupby("nation")["census_pop"].agg(["count", "sum"]).to_string())

    if args.results:
        missing = missing_reference_las(pd.read_csv(args.results), ref)
        if missing:
            print(f"{len(missing)} results LAs have no census reference row: {missing}",
                  file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
