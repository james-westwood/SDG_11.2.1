"""Sanity checks on the SDG 11.2.1 results, written to docs/qa_report.md (TASK-13, issue #352).

Compares per-LA and per-nation population totals with 2011 census figures, checks that
percentages are in 0..100, that males + females = persons, that served + unserved = total,
that no LA is missing, and lists the LAs with the highest and lowest served proportions.
Exits non-zero if any check fails.

Usage (from the repo root):
    python scripts/qa_checks.py --results PATH --census PATH [--report docs/qa_report.md]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

LA_COL = "Local Authority"
DEMOG_COLS = ["Sex", "Age", "Disability Status", "Urban/Rural"]
NATIONS = ("England and Wales", "Scotland", "Northern Ireland")
PERCENT_TOLERANCE = 0.01  # percentage points, for served percent vs counts
COUNT_TOLERANCE = 0.5  # persons, for sums of counts
MAX_LISTED = 50  # failure messages shown per check in the report


def _blank(series: pd.Series) -> pd.Series:
    """Boolean mask: True where the cell is NaN or empty/whitespace."""
    return series.isna() | (series.astype(str).str.strip() == "")


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    """Copy with text columns stripped, blanks as "", and Value numeric."""
    out = df.copy()
    text_cols = [LA_COL, "Series", "Unit Measure", *DEMOG_COLS]
    if "Nation" in out.columns:
        text_cols.append("Nation")
    for col in text_cols:
        out[col] = out[col].where(~_blank(out[col]), "").astype(str).str.strip()
    out["Value"] = pd.to_numeric(out["Value"], errors="coerce")
    return out


def _la_level(df: pd.DataFrame) -> pd.DataFrame:
    """Rows of a cleaned table that belong to a local authority (blank-LA rows are nation/UK)."""
    return df[df[LA_COL] != ""]


def load_results(path) -> pd.DataFrame:
    return pd.read_csv(path)


def load_census(path) -> pd.DataFrame:
    census = pd.read_csv(path)
    census["la"] = census["la"].astype(str).str.strip()
    census["nation"] = census["nation"].astype(str).str.strip()
    return census


def _la_rows(results: pd.DataFrame, series: str, measure: str, sex: str = "") -> pd.Series:
    """Value per LA for whole-LA rows with the given Series/Unit Measure (and Sex).

    Duplicated rows are summed, so a double count shows up as a mismatch.
    """
    df = _la_level(_clean(results))
    mask = (
        (df["Series"] == series)
        & (df["Unit Measure"] == measure)
        & (df["Sex"] == sex)
        & (df["Age"] == "")
        & (df["Disability Status"] == "")
        & (df["Urban/Rural"] == "")
    )
    return df.loc[mask].groupby(LA_COL)["Value"].sum(min_count=1)


def check_population_totals(results, census, tolerance=0.005) -> list[str]:
    failures: list[str] = []
    totals = _la_rows(results, "", "individual")
    census = census.copy()
    census["res"] = census["la"].map(totals)

    for row in census.itertuples():
        if pd.isna(row.res):
            failures.append(f"{row.la}: no total population in results (census {row.census_pop})")
        elif row.census_pop == 0:
            if row.res != 0:
                failures.append(f"{row.la}: census population is 0 but results give {row.res:g}")
        else:
            diff = (row.res - row.census_pop) / row.census_pop
            if abs(diff) > tolerance:
                failures.append(
                    f"{row.la}: results {row.res:g} vs census {row.census_pop} ({diff:+.3%})"
                )

    for nation, grp in census.groupby("nation"):
        res, cen = grp["res"].fillna(0).sum(), grp["census_pop"].sum()
        if cen == 0:
            if res != 0:
                failures.append(f"{nation}: census population is 0 but results give {res:g}")
            continue
        diff = (res - cen) / cen
        if abs(diff) > tolerance:
            failures.append(f"{nation}: results {res:g} vs census {cen} ({diff:+.3%})")
    return failures


def check_proportions(results) -> list[str]:
    df = _la_level(_clean(results))
    pct = df[df["Unit Measure"] == "percent"]
    bad = pct[pct["Value"].isna() | (pct["Value"] < 0) | (pct["Value"] > 100)]
    return [
        f"{r[LA_COL]}: percent {r['Series'] or 'total'} "
        f"(sex={r['Sex'] or '-'}, age={r['Age'] or '-'}) is {r['Value']}, outside 0-100"
        for _, r in bad.iterrows()
    ]


def check_sex_sum(results) -> list[str]:
    persons = _la_rows(results, "", "individual")
    male = _la_rows(results, "", "individual", sex="male")
    female = _la_rows(results, "", "individual", sex="female")
    failures = []
    for la, total in persons.items():
        m, f = male.get(la), female.get(la)
        if m is None or f is None or pd.isna(m) or pd.isna(f):
            failures.append(f"{la}: male or female total missing")
        elif abs(m + f - total) > COUNT_TOLERANCE:
            failures.append(f"{la}: male {m:g} + female {f:g} != persons {total:g}")
    return failures


def check_missing_las(results, census) -> list[str]:
    present = set(_la_level(_clean(results))[LA_COL])
    return [f"{la}: no rows in results" for la in census["la"] if la not in present]


def check_served_unserved_sum(results) -> list[str]:
    total = _la_rows(results, "", "individual")
    served = _la_rows(results, "Served", "individual")
    unserved = _la_rows(results, "Unserved", "individual")
    failures = []
    for la, t in total.items():
        s, u = served.get(la), unserved.get(la)
        if s is None or u is None or pd.isna(s) or pd.isna(u):
            failures.append(f"{la}: served or unserved count missing")
        elif abs(s + u - t) > COUNT_TOLERANCE:
            failures.append(f"{la}: served {s:g} + unserved {u:g} != total {t:g}")
    return failures


def check_percent_consistency(results) -> list[str]:
    total = _la_rows(results, "", "individual")
    served = _la_rows(results, "Served", "individual")
    pct = _la_rows(results, "Served", "percent")
    failures = []
    for la, p in pct.items():
        t, s = total.get(la), served.get(la)
        if t is None or s is None or pd.isna(t) or pd.isna(s) or t == 0:
            continue  # missing counts are reported by the other checks
        expected = s / t * 100
        if pd.isna(p) or abs(p - expected) > PERCENT_TOLERANCE:
            failures.append(f"{la}: served percent {p} vs {expected:.2f} from counts")
    return failures


def check_nation_uk_sums(results) -> list[str]:
    """Nation rows sum their LA rows, UK rows sum the nations, nation/UK percents match counts.

    Everything is compared per Year and breakdown. A blank nation value is accepted only when
    all that nation's LA values for the combination are blank; a blank or missing UK value only
    when a nation is absent or lacks the combination (as uk_table.combine_nations produces).
    """
    df = _clean(results)
    if "Nation" not in df.columns:
        return []
    df["Year"] = df["Year"].astype(str) if "Year" in df.columns else ""
    key = ["Nation", "Year", "Sex", "Age", "Disability Status", "Urban/Rural"]
    ukey = key[1:] + ["Series"]
    counts = df[df["Unit Measure"] != "percent"]
    pcts = df[df["Unit Measure"] == "percent"]
    la_counts, agg_counts = counts[counts[LA_COL] != ""], counts[counts[LA_COL] == ""]
    failures: list[str] = []

    def label(nation, year, sex, age, dis, ur, series):
        names = ("year", "sex", "age", "disability", "urban/rural")
        parts = [f"{n}={v}" for n, v in zip(names, (year, sex, age, dis, ur)) if v]
        return f"{nation}: {series or 'total'}" + (f" ({', '.join(parts)})" if parts else "")

    def total(frame, by):
        return frame.groupby(by)["Value"].sum(min_count=1)

    # nation rows vs the sum of their LA rows
    la_sums = total(la_counts, key + ["Series"])
    nation_rows = agg_counts[agg_counts["Nation"] != "UK"]
    nation_vals = total(nation_rows, key + ["Series"])
    for k, la_sum in la_sums.items():
        if pd.isna(la_sum):
            continue  # nothing to sum: a blank nation value is fine
        val = nation_vals.get(k)
        if val is None:
            failures.append(f"{label(*k)}: no nation total row "
                            f"(LA rows sum to {la_sum:g})")
        elif pd.isna(val):
            failures.append(f"{label(*k)}: nation total is blank but LA rows sum to {la_sum:g}")
        elif abs(val - la_sum) > COUNT_TOLERANCE:
            failures.append(f"{label(*k)}: nation row {val:g} != sum of LAs {la_sum:g}")

    # UK rows vs the sum of the nation rows
    nation_sums = total(nation_rows, ukey)
    uk_vals = total(agg_counts[agg_counts["Nation"] == "UK"], ukey)
    present = {
        k: set(g.loc[g["Value"].notna(), "Nation"])
        for k, g in nation_rows.groupby(ukey)
    }
    for k in sorted(set(nation_sums.index) | set(uk_vals.index)):
        val, summed = uk_vals.get(k), nation_sums.get(k)
        complete = len(present.get(k, set()) & set(NATIONS)) == len(NATIONS)
        if val is None or pd.isna(val):
            if complete:
                what = "no UK row" if val is None else "UK value blank"
                failures.append(f"{label('UK', *k)}: {what} but all nations have values")
        elif summed is None or pd.isna(summed) or abs(val - summed) > COUNT_TOLERANCE:
            shown = "missing" if summed is None or pd.isna(summed) else f"{summed:g}"
            failures.append(f"{label('UK', *k)}: UK row {val:g} != sum of nations {shown}")

    # nation and UK percent rows vs their own counts
    pops = total(agg_counts[agg_counts["Series"] == ""], key)
    parts = total(agg_counts, key + ["Series"])
    for _, r in pcts[pcts[LA_COL] == ""].iterrows():
        k = tuple(r[c] for c in key)
        pop, part = pops.get(k), parts.get(k + (r["Series"],))
        if pop is None or pd.isna(pop) or pop <= 0:
            continue
        name = label(*k, r["Series"])
        if pd.isna(r["Value"]):
            failures.append(f"{name}: percent is blank but counts exist")
            continue
        if part is None or pd.isna(part):
            continue
        expected = 100 * part / pop
        if abs(r["Value"] - expected) > PERCENT_TOLERANCE:
            failures.append(f"{name}: percent {r['Value']} vs {expected:.2f} from counts")
    return failures


def extreme_las(results, n=10) -> tuple[pd.DataFrame, pd.DataFrame]:
    pct = _la_rows(results, "Served", "percent").dropna()
    frame = pct.rename("percent").rename_axis("la").reset_index()
    highest = frame.sort_values("percent", ascending=False, kind="stable").head(n)
    lowest = frame.sort_values("percent", ascending=True, kind="stable").head(n)
    return highest.reset_index(drop=True), lowest.reset_index(drop=True)


def las_outside_tolerance(results, census, tolerance=0.005) -> pd.DataFrame:
    """Census LAs whose results population differs from the census by more than tolerance.

    Columns la, nation, results_pop, census_pop, diff_pct (signed, percent). An LA with no
    results total has NaN results_pop and diff_pct and is listed first; the rest are sorted by
    abs(diff_pct), largest first.
    """
    cols = ["la", "nation", "results_pop", "census_pop", "diff_pct"]
    totals = _la_rows(results, "", "individual")
    out = census[["la", "nation", "census_pop"]].copy()
    out["results_pop"] = out["la"].map(totals)
    census_pop = out["census_pop"].astype(float)
    out["diff_pct"] = (out["results_pop"] - census_pop) / census_pop.where(census_pop != 0) * 100
    # a zero census count with a non-zero result has no relative difference: always flagged
    zero_bad = (census_pop == 0) & (out["results_pop"].fillna(0) != 0)
    flagged = out["results_pop"].isna() | zero_bad | (out["diff_pct"].abs() > tolerance * 100)
    out = out[flagged].copy()
    out["_key"] = out["diff_pct"].abs().fillna(float("inf"))
    out = out.sort_values("_key", ascending=False, kind="stable")
    return out[cols].reset_index(drop=True)


def run_checks(results, census, tolerance=0.005) -> dict[str, list[str]]:
    checks = {
        "Population totals vs census": check_population_totals(results, census, tolerance),
        "Percentages in 0-100": check_proportions(results),
        "Males + females = persons": check_sex_sum(results),
        "No LA missing": check_missing_las(results, census),
        "Served + unserved = total": check_served_unserved_sum(results),
        "Served percent consistent with counts": check_percent_consistency(results),
    }
    if "Nation" in results.columns:
        checks["Nation and UK totals sum their parts"] = check_nation_uk_sums(results)
    return checks


def _md_table(frame: pd.DataFrame, fmt: dict[str, str]) -> list[str]:
    lines = ["| " + " | ".join(frame.columns) + " |", "|" + "---|" * len(frame.columns)]
    for row in frame.itertuples(index=False):
        cells = [format(v, fmt[c]) if c in fmt else str(v) for c, v in zip(frame.columns, row)]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def build_report(results, census, tolerance=0.005) -> str:
    checks = run_checks(results, census, tolerance)
    lines = ["# SDG 11.2.1 QA report", ""]
    lines.append(
        f"Overall: {'PASS' if not any(checks.values()) else 'FAIL'} "
        f"(population tolerance {tolerance:.2%})"
    )
    lines += ["", "## Checks", ""]
    for name, failures in checks.items():
        lines.append(f"- {name}: {'PASS' if not failures else f'FAIL ({len(failures)})'}")

    for name, failures in checks.items():
        if failures:
            lines += ["", f"### {name}", ""]
            lines += [f"- {m}" for m in failures[:MAX_LISTED]]
            if len(failures) > MAX_LISTED:
                lines.append(f"- ... and {len(failures) - MAX_LISTED} more")

    totals = _la_rows(results, "", "individual")
    c = census.copy()
    c["results_pop"] = c["la"].map(totals).fillna(0)
    nat = c.groupby("nation")[["results_pop", "census_pop"]].sum().reset_index()
    nat["diff_pct"] = (nat["results_pop"] / nat["census_pop"].where(nat["census_pop"] != 0) - 1) * 100
    lines += ["", "## Population by nation", ""]
    lines += _md_table(nat, {"results_pop": ",.0f", "census_pop": ",.0f", "diff_pct": "+.3f"})

    outside = las_outside_tolerance(results, census, tolerance)
    lines += ["", f"## LAs outside tolerance ({len(outside)} of {len(census)})", ""]
    if len(outside):
        lines += _md_table(outside, {"results_pop": ",.0f", "census_pop": ",.0f", "diff_pct": "+.3f"})
    else:
        lines.append("None.")

    highest, lowest = extreme_las(results)
    lines += ["", "## Highest proportion served (top 10 LAs)", ""]
    lines += _md_table(highest, {"percent": ".2f"})
    lines += ["", "## Lowest proportion served (bottom 10 LAs)", ""]
    lines += _md_table(lowest, {"percent": ".2f"})
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", required=True, help="results CSV (long format)")
    parser.add_argument("--census", required=True, help="census reference CSV (la, nation, census_pop)")
    parser.add_argument("--report", default="docs/qa_report.md", help="markdown report to write")
    parser.add_argument("--tolerance", type=float, default=0.005, help="relative population tolerance")
    args = parser.parse_args(argv)

    results, census = load_results(args.results), load_census(args.census)
    report = build_report(results, census, args.tolerance)
    out = Path(args.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report)
    failed = [n for n, f in run_checks(results, census, args.tolerance).items() if f]
    for name in failed:
        print(f"FAIL: {name}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
