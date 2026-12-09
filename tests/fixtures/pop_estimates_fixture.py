"""Builds a tiny, deterministic stand-in for the ONS SAPE10DT*.xls population files.

Real layout (observed with xlrd on SAPE10DT10 ...Wales...xls): 11 sheets named
``<Region>_<year>`` (e.g. ``Wales_2002`` .. ``Wales_2012``), header on the first row,
columns ``OA11CD, Sex, LAD11CD, All Ages, 0, 1, ..., 89, 90+`` (95 columns), and two rows
per output area (Sex 1 = male, Sex 2 = female); no persons rows.

The fixture mimics that shape with 3 output areas in 2 regions (London: 2 OAs, Wales: 1).
No xlwt is installed, so the files are xlsx content saved with a ``.xls`` name; pandas
sniffs the format from content, so production code must NOT force ``engine="xlrd"``.

Values are hand-calculable: value(oa_index i, sex s, age a) = (i + 1) * s + (a % 4),
with age 90+ treated as a = 90. Other years add ``year - 2011`` * 1000 so that reading
the wrong sheet gives clearly wrong totals.
"""
from pathlib import Path

import pandas as pd

AGES = [str(a) for a in range(90)] + ["90+"]

# region -> (file name, LAD code, OA codes, global OA index offset)
REGIONS = {
    "London": ("SAPE10DT1-OA-syoa-sex-unformatted-London-mid2002-mid2012.xls",
               "E09000001", ["E00000001", "E00000002"], 0),
    "Wales": ("SAPE10DT10-OA-syoa-sex-unformatted-Wales-mid2002-mid2012.xls",
              "W06000001", ["W00000001"], 2),
}
YEARS = list(range(2002, 2013))
ALL_OAS = ["E00000001", "E00000002", "W00000001"]


def value(oa_index: int, sex: int, age_label: str, year: int = 2011) -> int:
    a = 90 if age_label == "90+" else int(age_label)
    return (oa_index + 1) * sex + (a % 4) + (year - 2011) * 1000


def year_sheet(region: str, year: int) -> pd.DataFrame:
    _, lad, oas, offset = REGIONS[region]
    rows = []
    for k, oa in enumerate(oas):
        for sex in (1, 2):
            ages = {a: value(offset + k, sex, a, year) for a in AGES}
            rows.append({"OA11CD": oa, "Sex": sex, "LAD11CD": lad,
                         "All Ages": sum(ages.values()), **ages})
    df = pd.DataFrame(rows)
    df.columns = ["OA11CD", "Sex", "LAD11CD", "All Ages"] + [
        int(a) if a != "90+" else a for a in AGES]
    return df


def write_input_dir(folder: Path, shuffle_wales_sheets: bool = True) -> Path:
    """Write both regional workbooks into folder. Wales sheets are written in reverse
    year order so that picking the 2011 sheet by position gives the wrong data."""
    folder.mkdir(parents=True, exist_ok=True)
    for region, (fname, *_rest) in REGIONS.items():
        years = YEARS[::-1] if (shuffle_wales_sheets and region == "Wales") else YEARS
        with pd.ExcelWriter(folder / fname, engine="openpyxl") as writer:
            for year in years:
                year_sheet(region, year).to_excel(
                    writer, sheet_name=f"{region}_{year}", index=False)
    return folder


def expected(sex_label: str, year: int = 2011) -> pd.DataFrame:
    """Expected output sheet (without All Ages) indexed by OA11CD. sex_label in
    persons/males/females."""
    sexes = {"males": (1,), "females": (2,), "persons": (1, 2)}[sex_label]
    data = {oa: {a: sum(value(i, s, a, year) for s in sexes) for a in AGES}
            for i, oa in enumerate(ALL_OAS)}
    df = pd.DataFrame.from_dict(data, orient="index", columns=AGES)
    df.index.name = "OA11CD"
    return df
