"""Write the UK results in the SDG data team CSV and Excel format.

The SDG data team publishes on sdgdata.gov.uk (open-sdg). The layout was checked
against ONSdigital/sdg-data indicator_11-1-1.csv: header
Year,Series,Units,<breakdowns>,Observation status,GeoCode,Value. GeoCode is
omitted because the results carry no local authority codes. Indicator 11.2.1 has
no data on sdgdata.gov.uk, and UK uploads have been paused since September 2023.

Input is the ``uk_table`` output (``data/data_output/SDG_11.2.1_UK_2011.csv``).
Output is one row per breakdown combination, written to ``indicator_11-2-1.csv``
and ``indicator_11-2-1.xlsx`` (same content, sheet 1).

  - Columns in order: Year, Series, Units, Country, Local authority, Sex, Age,
    Disability status, Urban or rural, Observation status, Value.
  - Only the served percentage rows go out. Counts and unserved rows do not.
  - Rows whose Value is missing (NaN) are omitted: a blank figure is noise, and
    a UK row for a breakdown some nation lacks must not look like a result.
  - UK headline row: every breakdown column blank (never "Total" or "UK").
    UK breakdown rows have a blank Country. Nation rows: Country = nation, Local
    authority blank. LA rows: Country = nation, Local authority = name.
  - Series is one constant string ending "(%)"; Units is "Percentage (%)";
    Observation status is "Normal value" on every row.

    SDG_COLUMNS = ["Year", "Series", "Units", "Country", "Local authority",
                   "Sex", "Age", "Disability status", "Urban or rural",
                   "Observation status", "Value"]
    to_sdg_format(uk_df) -> DataFrame   (uk_df = uk_table output)
    main(input, outdir, notes=None) -> None   writes indicator_11-2-1.csv and .xlsx, a Notes
                                        sheet in the xlsx and a sidecar .txt (caveat + notes)
"""
import argparse
import logging
import os

import pandas as pd

import data_vintage

logger = logging.getLogger(__name__)

SDG_COLUMNS = ["Year", "Series", "Units", "Country", "Local authority", "Sex",
               "Age", "Disability status", "Urban or rural",
               "Observation status", "Value"]
SERIES = ("Proportion of population with convenient access to "
          "public transport (%)")
UNITS = "Percentage (%)"
OBSERVATION_STATUS = "Normal value"
UK = "UK"
SERVED = "Served"
PERCENT = "percent"
BASENAME = "indicator_11-2-1"
DEFAULT_INPUT = os.path.join("data", "data_output", "SDG_11.2.1_UK_2011.csv")
DEFAULT_OUTDIR = os.path.join("data", "data_output", "sdg_format")


def _text(s):
    """Cells as stripped strings, with missing values as blanks."""
    return s.fillna("").astype(str).str.strip()


def to_sdg_format(uk_df):
    """Convert the uk_table output to the SDG layout (served % rows only)."""
    served = uk_df[(uk_df["Series"] == SERVED)
                   & (uk_df["Unit Measure"] == PERCENT)].copy()
    served["Value"] = pd.to_numeric(served["Value"], errors="coerce")
    served = served[served["Value"].notna()]
    nation = _text(served["Nation"])
    out = pd.DataFrame({
        "Year": _text(served["Year"]),
        "Series": SERIES,
        "Units": UNITS,
        "Country": nation.where(nation != UK, ""),
        "Local authority": _text(served["Local Authority"]),
        "Sex": _text(served["Sex"]),
        "Age": _text(served["Age"]),
        "Disability status": _text(served["Disability Status"]),
        "Urban or rural": _text(served["Urban/Rural"]),
        "Observation status": OBSERVATION_STATUS,
        "Value": served["Value"].to_numpy(),
    }, index=served.index)
    return out[SDG_COLUMNS].reset_index(drop=True)


def main(input, outdir, notes=None):
    """Read the UK table CSV and write the SDG CSV and Excel files to outdir.

    The caveat and ``notes`` (extra lines) go to a Notes sheet and a sidecar .txt; the CSV
    columns and Values are unchanged.
    """
    uk_df = pd.read_csv(input, dtype=str, keep_default_na=False)
    out = to_sdg_format(uk_df)
    os.makedirs(outdir, exist_ok=True)
    csv_path = os.path.join(outdir, BASENAME + ".csv")
    xlsx_path = os.path.join(outdir, BASENAME + ".xlsx")
    out.to_csv(csv_path, index=False)
    lines = (list(notes) if notes and notes[0].startswith("Caveat:")
             else [data_vintage.CAVEAT] + [n for n in (notes or []) if n != data_vintage.CAVEAT])
    with pd.ExcelWriter(xlsx_path) as writer:
        out.to_excel(writer, index=False)
        pd.DataFrame({"Notes": lines}).to_excel(writer, sheet_name="Notes", index=False)
    with open(os.path.join(outdir, BASENAME + "_notes.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    logger.info("Wrote %d rows to %s and %s", len(out), csv_path, xlsx_path)


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=DEFAULT_INPUT)
    parser.add_argument("--outdir", default=DEFAULT_OUTDIR)
    return parser.parse_args(argv)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    args = _parse_args()
    main(args.input, args.outdir, notes=data_vintage.gather_notes())
