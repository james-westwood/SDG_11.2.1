"""Combine the E&W, Scotland and Northern Ireland results into one UK table.

Nation totals and UK rows are summed from counts and the percentages recomputed
from them, never averaged. A breakdown that any nation lacks gets UK rows with a
blank (NaN) Value, not zero.
"""
import argparse
import logging
import os
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

EW, SCOTLAND, NI = "England and Wales", "Scotland", "Northern Ireland"
NATIONS = [EW, SCOTLAND, NI]
UK = "UK"
COLUMNS = ["Year", "Sex", "Age", "Disability Status", "Local Authority",
           "Urban/Rural", "Series", "Observation Status", "Unit Multiplier",
           "Unit Measure", "Value"]
BREAKDOWN = ["Year", "Sex", "Age", "Disability Status", "Urban/Rural"]
TEXT_COLUMNS = [c for c in COLUMNS if c != "Value"]
COUNT = "individual"
PERCENT = "percent"
AGE_BINS = ["0-4", "5-9", "10-14", "15-19", "20-24", "25-29", "30-34", "35-39", "40-44",
            "45-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75-79", "80-84", "85-89",
            "90+"]
KNOWN_LABELS = {"Sex": ["male", "female"], "Age": AGE_BINS,
                "Disability Status": ["Disabled", "Non-disabled"],
                "Urban/Rural": ["Urban", "Rural"]}
# breakdowns whose categories must sum to the nation total (Disability Status is not
# checked: its census base differs, FIX-02)
SUM_CHECKED = ["Sex", "Urban/Rural", "Age"]
SUM_TOLERANCE = 0.5  # persons
DEFAULT_OUTPUT = os.path.join("data", "data_output", "SDG_11.2.1_UK_2011.csv")
DEFAULT_INPUTS = {
    EW: os.path.join("data", "data_output", "SDG_11.2.1_results.csv"),
    SCOTLAND: os.path.join("data", "data_output", "SC_results.csv"),
    NI: os.path.join("data", "data_output", "NI_results.csv"),
}


def _clean(nation, df):
    """Align one nation's table to COLUMNS, blanks as empty strings."""
    df = df.copy()
    for col in BREAKDOWN[1:]:  # a nation may lack a whole breakdown column (NI: Urban/Rural)
        if col not in df.columns:
            df[col] = ""
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{nation}: missing columns {missing}")
    df = df[COLUMNS].copy()
    df[TEXT_COLUMNS] = df[TEXT_COLUMNS].fillna("").astype(str)
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
    if (df["Local Authority"].str.strip() == "").any():
        raise ValueError(
            f"{nation}: table already has rows with a blank Local Authority; "
            "nation totals would be double counted")
    bad_measures = sorted({str(m) for m in df["Unit Measure"] if m not in (COUNT, PERCENT)})
    if bad_measures:
        raise ValueError(
            f"{nation}: Unit Measure {bad_measures} cannot be summed; only "
            f"'{COUNT}' counts and '{PERCENT}' percentages are known")
    for col, known in KNOWN_LABELS.items():
        bad_labels = sorted(set(df[col]) - set(known) - {""})
        if bad_labels:
            raise ValueError(
                f"{nation}: {col} has unknown label(s) {bad_labels}; expected one of {known}")
    return df.reset_index(drop=True)


def _check_breakdown_sums(nation, df):
    """Per year, category counts of Sex, Urban/Rural and Age must sum to the nation total.

    Only single-breakdown rows (Series blank, Unit Measure individual) are used, and a
    breakdown is checked only when its full category set is present.
    """
    counts = df[(df["Series"] == "") & (df["Unit Measure"] == COUNT)]
    for col in SUM_CHECKED:
        others = [c for c in KNOWN_LABELS if c != col]
        single = counts[(counts[others] == "").all(axis=1)]
        for year, grp in single.groupby("Year"):
            if not set(KNOWN_LABELS[col]) <= set(grp[col]) - {""}:
                continue
            total = grp.loc[grp[col] == "", "Value"].sum()
            parts = grp.loc[grp[col] != "", "Value"].sum()
            if abs(parts - total) > SUM_TOLERANCE:
                raise ValueError(
                    f"{nation}: {col} categories sum to {parts:g} but the nation total "
                    f"is {total:g} in {year} (difference over {SUM_TOLERANCE} persons)")


def _count_totals(df):
    """Sum LA counts per breakdown: one row per breakdown with pop/served/unserved."""
    counts = df[df["Unit Measure"] == COUNT]
    # groupby only yields combinations present in the rows; min_count=1 keeps an
    # all-NaN group NaN instead of 0.
    wide = (counts.groupby(BREAKDOWN + ["Series"], dropna=False)["Value"]
            .sum(min_count=1).unstack("Series"))
    for s in ("", "Served", "Unserved"):
        if s not in wide.columns:
            wide[s] = np.nan
    return wide[["", "Served", "Unserved"]].rename(
        columns={"": "pop", "Served": "served", "Unserved": "unserved"})


def _pct(part, pop):
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.round(100 * part / pop.where(pop != 0), 2)
    return out


def _rows(wide, nation, template):
    """Long-format rows (counts and percents) for a wide breakdown table."""
    pieces = []
    pop = wide["pop"]
    for series, measure, values in [
            ("", template["count"], pop),
            ("Served", template["count"], wide["served"]),
            ("Unserved", template["count"], wide["unserved"]),
            ("Served", PERCENT, _pct(wide["served"], pop)),
            ("Unserved", PERCENT, _pct(wide["unserved"], pop))]:
        meta = template["meta"][measure == PERCENT]
        part = wide.reset_index()[BREAKDOWN].copy()
        part["Local Authority"] = ""
        part["Series"] = series
        part["Observation Status"] = meta["Observation Status"]
        part["Unit Multiplier"] = meta["Unit Multiplier"]
        part["Unit Measure"] = measure
        part["Value"] = values.to_numpy()
        pieces.append(part)
    out = pd.concat(pieces, ignore_index=True)
    out.insert(0, "Nation", nation)
    return out[["Nation"] + COLUMNS]


def _template(df):
    """Unit metadata (count measure name, per-kind status/multiplier) from a table."""
    def meta(sub):
        first = sub.iloc[0] if len(sub) else None
        return {k: (first[k] if first is not None else d) for k, d in
                [("Observation Status", "Undefined"), ("Unit Multiplier", "Units")]}
    pct = df["Unit Measure"] == PERCENT
    counts = df[~pct]
    count_measure = counts["Unit Measure"].iloc[0] if len(counts) else "individual"
    return {"count": count_measure, "meta": {False: meta(counts), True: meta(df[pct])}}


def combine_nations(tables):
    """Combine per-nation long-format result tables into one UK table.

    Returns ["Nation"] + COLUMNS with every input row, a nation-total row set per
    breakdown, and UK rows summed from counts (NaN where a nation lacks the
    breakdown or is absent from ``tables``).
    """
    cleaned = {n: _clean(n, df) for n, df in tables.items()}
    for nation, df in cleaned.items():
        _check_breakdown_sums(nation, df)
    frames, wides = [], {}
    template = None
    for nation, df in cleaned.items():
        base = df.copy()
        base.insert(0, "Nation", nation)
        wide = _count_totals(df)
        wides[nation] = wide
        template = template or _template(df)
        frames += [base, _rows(wide, nation, _template(df))]

    absent = [n for n in NATIONS if n not in cleaned]
    if absent:
        logger.warning("Nations absent from UK table: %s; UK rows will be blank", absent)
    all_breakdowns = pd.MultiIndex.from_tuples(
        sorted(set().union(*[set(w.index) for w in wides.values()])), names=BREAKDOWN)
    uk = pd.DataFrame(0.0, index=all_breakdowns, columns=["pop", "served", "unserved"])
    for wide in wides.values():
        # no fillna: a breakdown a nation lacks, or a NaN total, makes the UK value NaN
        uk = uk + wide.reindex(all_breakdowns)
    if absent:
        uk[:] = np.nan
    frames.append(_rows(uk, UK, template))
    return pd.concat(frames, ignore_index=True)[["Nation"] + COLUMNS]


def main(inputs, output):
    """Read each nation CSV, combine, and write the UK table CSV."""
    tables = {}
    for nation, path in inputs.items():
        if not Path(path).exists():
            logger.warning("%s results not found at %s: skipping", nation, path)
            continue
        tables[nation] = pd.read_csv(path, dtype={c: str for c in TEXT_COLUMNS})
    if not tables:
        raise FileNotFoundError("No nation result files found")
    missing = [n for n in NATIONS if n not in tables]
    if missing:
        logger.warning("Not all nations present (missing %s): UK rows are NaN "
                       "because a partial UK figure would be misleading", missing)
    result = combine_nations(tables)
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    result.to_csv(output, index=False)
    logger.info("Wrote %d rows to %s", len(result), output)


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ew", default=DEFAULT_INPUTS[EW])
    parser.add_argument("--scotland", default=DEFAULT_INPUTS[SCOTLAND])
    parser.add_argument("--ni", default=DEFAULT_INPUTS[NI])
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    return parser.parse_args(argv)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    args = _parse_args()
    main({EW: args.ew, SCOTLAND: args.scotland, NI: args.ni}, args.output)
