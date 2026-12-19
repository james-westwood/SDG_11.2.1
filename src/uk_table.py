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

import data_vintage
from rounding import largest_remainder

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
CATEGORY_COLS = ["Sex", "Age", "Urban/Rural"]
SUM_TOLERANCE = 0.5  # persons
# nation -> breakdowns it never has (the source has none): NI has no Urban/Rural. Any other
# nation must carry the full category set of every SUM_CHECKED breakdown.
NATION_LACKS_BREAKDOWN = {NI: ["Urban/Rural"]}
SERIES_VALUES = {"", "Served", "Unserved"}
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
    bad_series = sorted(set(df["Series"]) - SERIES_VALUES)
    if bad_series:
        raise ValueError(
            f"{nation}: Series has unknown value(s) {bad_series}; expected one of "
            f"{sorted(SERIES_VALUES)}")
    for col, known in KNOWN_LABELS.items():
        bad_labels = sorted(set(df[col]) - set(known) - {""})
        if bad_labels:
            raise ValueError(
                f"{nation}: {col} has unknown label(s) {bad_labels}; expected one of {known}")
    return df.reset_index(drop=True)


def _check_breakdown_sums(nation, df):
    """Per year, category counts of Sex, Urban/Rural and Age must sum to the nation total.

    Only single-breakdown rows (Series blank, Unit Measure individual) are used. Every
    breakdown must have its full category set, except those listed for the nation in
    NATION_LACKS_BREAKDOWN.

    Raises:
        ValueError: if a nation lacks a breakdown it should have, or the sums disagree.
    """
    counts = df[(df["Series"] == "") & (df["Unit Measure"] == COUNT)]
    for col in SUM_CHECKED:
        if col in NATION_LACKS_BREAKDOWN.get(nation, []):
            continue
        others = [c for c in KNOWN_LABELS if c != col]
        single = counts[(counts[others] == "").all(axis=1)]
        for year in sorted(set(df["Year"])):
            grp = single[single["Year"] == year]
            lacking = sorted(set(KNOWN_LABELS[col]) - set(grp[col]))
            if lacking:
                raise ValueError(
                    f"{nation}: {col} breakdown is missing categories {lacking} in {year}")
            total = grp.loc[grp[col] == "", "Value"].sum()
            parts = grp.loc[grp[col] != "", "Value"].sum()
            if abs(parts - total) > SUM_TOLERANCE:
                raise ValueError(
                    f"{nation}: {col} categories sum to {parts:g} but the nation total "
                    f"is {total:g} in {year} (difference over {SUM_TOLERANCE} persons)")


def _check_years(cleaned):
    """Every nation must have one Year, the same in all nations."""
    years = {}
    for nation, df in cleaned.items():
        found = sorted(set(df["Year"]))
        if len(found) != 1:
            raise ValueError(f"{nation}: Year must be a single value, found {found}")
        years[nation] = found[0]
    if len(set(years.values())) > 1:
        raise ValueError(f"Year differs between nations: {years}")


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
    _check_years(cleaned)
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


def _round_la_counts(wide):
    """Whole-person pop and served for each LA row of ``wide`` (columns pop, served).

    Totals are rounded to the nearest person; the Sex, Age and Urban/Rural categories
    of an LA are then rounded by largest remainder to add up to the rounded total.
    """
    pop, served = wide["pop"].to_numpy(float), wide["served"].to_numpy(float)
    pop_r, served_r = np.floor(pop + 0.5), np.floor(served + 0.5)
    cols = {c: wide[c].to_numpy() for c in CATEGORY_COLS}
    for idx in wide.groupby(["Nation", "Local Authority", "Year", "Disability Status"],
                            dropna=False).indices.values():
        blank = {c: a[idx] == "" for c, a in cols.items()}
        total_pos = idx[blank["Sex"] & blank["Age"] & blank["Urban/Rural"]]
        for col in CATEGORY_COLS:
            others = [c for c in CATEGORY_COLS if c != col]
            cats = idx[~blank[col] & blank[others[0]] & blank[others[1]]]
            if len(cats) == 0:
                continue
            for raw, rounded in ((pop, pop_r), (served, served_r)):
                vals = raw[cats]
                if np.isnan(vals).any():
                    continue
                vals = np.clip(vals, 0, None)
                target = None
                if len(total_pos) == 1 and not np.isnan(rounded[total_pos[0]]):
                    floors = int(np.floor(vals + 1e-9).sum())
                    # a total that no rounding of the categories reaches (categories
                    # off the total by up to SUM_TOLERANCE) is pulled to the nearest
                    target = int(min(max(rounded[total_pos[0]], floors), floors + len(vals)))
                rounded[cats] = largest_remainder(vals, target)
    return pop_r, served_r


def round_published_counts(uk_df):
    """Return ``uk_df`` (combine_nations output) with counts as whole people.

    LA rows are rounded first (Served + Unserved = Total; Sex, Age and Urban/Rural
    categories add up to their total, by largest remainder). Nation rows are then the
    sum of their LA rows and UK rows the sum of the nations, so every level adds up
    exactly. Percentages are recomputed from the rounded counts. NaN stays NaN. The
    input is not modified; the unrounded table remains the internal result.
    """
    df = uk_df.copy()
    is_count = df["Unit Measure"] == COUNT
    nation_rows = df["Nation"].isin(NATIONS)
    has_la = df["Local Authority"].fillna("") != ""
    value = df["Value"].astype(float)

    # 1. LA rows: pop and served rounded, unserved = pop - served
    la = df[is_count & nation_rows & has_la]
    keys = ["Nation", "Local Authority"] + BREAKDOWN
    if len(la):
        wide = (la.groupby(keys + ["Series"], dropna=False)["Value"].sum(min_count=1)
                .unstack("Series"))
        for s in ("", "Served"):
            if s not in wide.columns:
                wide[s] = np.nan
        wide = wide[["", "Served"]].rename(columns={"": "pop", "Served": "served"}).reset_index()
        wide["pop"], wide["served"] = _round_la_counts(wide)
        wide["unserved"] = wide["pop"] - wide["served"]
        if (wide["unserved"] < 0).any():
            logger.warning("%d LA rows have more served than total people after rounding",
                           int((wide["unserved"] < 0).sum()))
        merged = la[keys + ["Series"]].merge(wide, on=keys, how="left")
        rounded = np.select([merged["Series"] == "", merged["Series"] == "Served",
                             merged["Series"] == "Unserved"],
                            [merged["pop"], merged["served"], merged["unserved"]], np.nan)
        value.loc[la.index] = rounded

    # 2. nation rows: sum of the rounded LA rows
    la_counts = df[is_count & nation_rows & has_la].assign(Value=value)
    nation_sum = (la_counts.groupby(["Nation"] + BREAKDOWN + ["Series"], dropna=False)["Value"]
                  .sum(min_count=1).rename("rounded").reset_index())
    nat = df[is_count & nation_rows & ~has_la]
    merged = nat[["Nation"] + BREAKDOWN + ["Series"]].merge(
        nation_sum, on=["Nation"] + BREAKDOWN + ["Series"], how="left")
    value.loc[nat.index] = merged["rounded"].to_numpy()

    # 3. UK rows: sum of the nation rows, NaN wherever the combined table was NaN
    nat_counts = df[is_count & nation_rows & ~has_la].assign(Value=value)
    grouped = nat_counts.groupby(BREAKDOWN + ["Series"], dropna=False)["Value"]
    uk_sum = pd.DataFrame({"rounded": grouped.sum(min_count=1),
                           "any_nan": grouped.apply(lambda v: v.isna().any())}).reset_index()
    uk_sum.loc[uk_sum["any_nan"], "rounded"] = np.nan
    uk = df[is_count & (df["Nation"] == UK)]
    merged = uk[BREAKDOWN + ["Series"]].merge(uk_sum, on=BREAKDOWN + ["Series"], how="left")
    value.loc[uk.index] = np.where(uk["Value"].isna().to_numpy(), np.nan,
                                   merged["rounded"].to_numpy())

    # 4. percentages from the rounded counts
    df["Value"] = value
    count_keys = ["Nation", "Local Authority"] + BREAKDOWN
    counts = (df[is_count].groupby(count_keys + ["Series"], dropna=False)["Value"]
              .sum(min_count=1).unstack("Series"))
    pct = df[df["Unit Measure"] == PERCENT]
    if len(pct):
        look = pct[count_keys + ["Series"]].merge(counts.reset_index(), on=count_keys, how="left",
                                                  suffixes=("", "_c"))
        part = np.where(look["Series"] == "Served", look["Served"], look["Unserved"])
        new = _pct(pd.Series(part, index=pct.index), pd.Series(look[""].to_numpy(), index=pct.index))
        # a zero-population row has no percentage to recompute; keep what it had
        df.loc[pct.index, "Value"] = new.where(new.notna(), pct["Value"])
    return df


def check_uk_equals_nations(df):
    """Raise ValueError unless every UK count equals the sum of the nation counts.

    Compares the national (blank Local Authority) count rows per breakdown and Series.
    UK rows with a NaN Value (a nation lacks the breakdown) are skipped.
    """
    counts = df[(df["Unit Measure"] == COUNT) & (df["Local Authority"].fillna("") == "")]
    keys = BREAKDOWN + ["Series"]
    uk = counts[counts["Nation"] == UK].groupby(keys, dropna=False)["Value"].sum(min_count=1)
    nations = (counts[counts["Nation"].isin(NATIONS)].groupby(keys, dropna=False)["Value"]
               .sum(min_count=1))
    for key, uk_value in uk.items():
        if np.isnan(uk_value):
            continue
        nation_sum = nations.get(key, np.nan)
        if np.isnan(nation_sum) or abs(uk_value - nation_sum) > 1e-6:
            raise ValueError(f"UK value {uk_value:g} differs from the sum of the nations "
                             f"{nation_sum:g} for {dict(zip(keys, key))}")


def main(inputs, output, notes=None):
    """Read each nation CSV, combine, and write the UK table CSV.

    A sidecar .txt beside the CSV carries the data vintage caveat and ``notes``.
    """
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
    result = round_published_counts(combine_nations(tables))
    check_uk_equals_nations(result)
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    result.to_csv(output, index=False)
    lines = (list(notes) if notes and notes[0].startswith("Caveat:")
             else [data_vintage.CAVEAT] + [n for n in (notes or []) if n != data_vintage.CAVEAT])
    with open(os.path.splitext(output)[0] + "_notes.txt", "w") as f:
        f.write("\n".join(lines) + "\n")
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
    main({EW: args.ew, SCOTLAND: args.scotland, NI: args.ni}, args.output,
         notes=data_vintage.gather_notes())
