"""Pre-process the archived (2002-2012) ONS output area population estimates.

The archive holds one .xls workbook per region, with one sheet per year named
``<Region>_<year>``. Each sheet is in long-ish format (two rows per output area, Sex 1 =
male and 2 = female, one column per single year of age). This script selects one year
(default 2011), splits it by sex and writes ``pop_estimate_<year>.xlsx`` with the sheets
``Mid-<year> Persons``, ``Mid-<year> Males`` and ``Mid-<year> Females`` that
eng_wales_pre_process.py and data_ingest.get_whole_nation_pop_df read.

The workbooks are big, so they are read one at a time and only the target year's sheet is
loaded (xlrd ``on_demand=True``; openpyxl ``read_only=True`` for xlsx content), and the
output is written in openpyxl's write-only mode, streaming rows out of DuckDB.

Parsing the big .xls files is slow, so every parsed sheet is cached in a DuckDB file
(table ``pop_est_sheets``, keyed by source file name and sheet name); reruns skip parsing.
"""

import gc
import logging
import pathlib as pl
import uuid
from typing import Dict, Iterator, List, Tuple

import duckdb
import openpyxl
import pandas as pd
import xlrd
import yaml
from duckdb import DuckDBPyConnection

DEFAULT_INPUT_DIR = "data/population_estimates/2002-2012"
DEFAULT_DB_PATH = "data/population_estimates/2002-2012/pop_est_2002-2012.db"
DEFAULT_OUTPUT_TEMPLATE = "data/population_estimates/{year}/pop_estimate_{year}.xlsx"

CACHE_TABLE = "pop_est_sheets"
CACHE_INDEX_TABLE = "pop_est_sheets_index"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
duckdbLogger = logging.getLogger(__name__)


def load_config(path: str = "config.yaml") -> dict:
    """Loads the project config."""
    with open(path) as yamlfile:
        return yaml.load(yamlfile, Loader=yaml.FullLoader)


def make_non_existent_folder(folder_path: pl.Path) -> None:
    """Creates a folder if it doesn't exist."""
    if not folder_path.exists():
        duckdbLogger.info(f"Folder {folder_path} does not exist. Creating it now.")
        folder_path.mkdir(parents=True)


def create_connection(database_path) -> DuckDBPyConnection:
    """Creates a connection to a DuckDB database and returns the connection object."""
    make_non_existent_folder(pl.Path(database_path).parent)
    return duckdb.connect(str(database_path))


def normalise_age_label(label) -> str:
    """Turns a header such as 0, 0.0 or '90+' into the config age_lst string form."""
    if isinstance(label, (int, float)) and float(label).is_integer():
        return str(int(label))
    return str(label).strip()


def _quote(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def _ensure_cache_tables(con: DuckDBPyConnection, age_lst) -> None:
    age_cols = ", ".join(f"{_quote(a)} INTEGER" for a in age_lst)
    con.execute(
        f"""CREATE TABLE IF NOT EXISTS {CACHE_TABLE} (
            source_file TEXT, sheet TEXT, OA11CD TEXT, Sex INTEGER, LAD11CD TEXT,
            "All Ages" INTEGER, {age_cols})"""
    )
    con.execute(
        f"""CREATE TABLE IF NOT EXISTS {CACHE_INDEX_TABLE} (
            source_file TEXT, sheet TEXT, n_rows BIGINT)"""
    )


def _is_cached(con: DuckDBPyConnection, source_file: str, year: int) -> bool:
    # fetchall() drains the result, so the connection is free for the next statement.
    rows = con.execute(
        f"SELECT COUNT(*) FROM {CACHE_INDEX_TABLE} WHERE source_file = ? "
        f"AND ends_with(lower(sheet), ?)",
        [source_file, f"_{year}"],
    ).fetchall()
    return rows[0][0] > 0


def _find_sheet(names: List[str], year: int, source_file: str) -> int:
    """Index of the one sheet whose name ends in ``_<year>`` (case-insensitive)."""
    suffix = f"_{year}"
    matches = [i for i, n in enumerate(names) if str(n).lower().endswith(suffix)]
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one sheet ending in '{suffix}' in {source_file}, "
            f"found {[names[i] for i in matches]} among {list(names)}"
        )
    return matches[0]


def _read_sheet_rows(xls_file: pl.Path, year: int) -> Tuple[str, List[list]]:
    """Reads the rows (header first) of the target year's sheet only.

    OLE2 files go through xlrd with on_demand=True so that only that sheet is loaded;
    zip (xlsx content) files go through openpyxl in read-only mode.
    """
    with open(xls_file, "rb") as fh:
        signature = fh.read(4)
    if signature == b"PK\x03\x04":
        # A file object, because openpyxl refuses to open a path that ends in .xls.
        with open(xls_file, "rb") as fh:
            book = openpyxl.load_workbook(fh, read_only=True, data_only=True)
            try:
                names = book.sheetnames
                sheet = names[_find_sheet(names, year, xls_file.name)]
                rows = [list(r) for r in book[sheet].iter_rows(values_only=True)]
            finally:
                book.close()
        return sheet, rows

    book = xlrd.open_workbook(str(xls_file), on_demand=True)
    try:
        names = book.sheet_names()
        index = _find_sheet(names, year, xls_file.name)
        sheet = names[index]
        ws = book.sheet_by_index(index)
        rows = [ws.row_values(r) for r in range(ws.nrows)]
    finally:
        book.release_resources()
    return sheet, rows


def load_year_sheet(con: DuckDBPyConnection, xls_file: pl.Path, year: int, age_lst) -> None:
    """Parses the ``<Region>_<year>`` sheet of one workbook and caches it in DuckDB.

    The sheet is chosen by name (not position). Nothing is parsed when the sheet is already
    in the cache, so the cache key is (source file name, sheet name), which includes the year.
    Only one workbook and one sheet are held in memory, and both are freed on return.
    """
    source_file = xls_file.name
    if _is_cached(con, source_file, year):
        duckdbLogger.info(f"{source_file} {year} already cached")
        return

    duckdbLogger.info(f"Parsing {source_file} for {year}")
    sheet, rows = _read_sheet_rows(xls_file, year)
    df = pd.DataFrame(rows[1:], columns=[normalise_age_label(c) for c in rows[0]])
    del rows

    wanted = ["OA11CD", "Sex", "LAD11CD", "All Ages"] + [str(a) for a in age_lst]
    missing = [c for c in wanted if c not in df.columns]
    if missing:
        raise ValueError(f"{source_file} sheet {sheet} is missing columns {missing[:5]}")
    df = df[wanted]
    df = df[df["OA11CD"].notna() & (df["OA11CD"] != "")].copy()
    for col in wanted[3:] + ["Sex"]:
        df[col] = pd.to_numeric(df[col]).round().astype("int64")
    df.insert(0, "sheet", sheet)
    df.insert(0, "source_file", source_file)

    con.register("sheet_df", df)
    try:
        con.execute("BEGIN TRANSACTION")
        con.execute(f"INSERT INTO {CACHE_TABLE} SELECT * FROM sheet_df")
        con.execute(
            f"INSERT INTO {CACHE_INDEX_TABLE} VALUES (?, ?, ?)", [source_file, sheet, len(df)]
        )
        con.execute("COMMIT")
    finally:
        con.unregister("sheet_df")
    del df
    gc.collect()


def create_year_table(con: DuckDBPyConnection, year: int, config: dict) -> str:
    """Creates a temporary table holding one year's cached data for all regions."""
    age_cols = ", ".join(_quote(a) for a in config["age_lst"])
    table_name = f"pop_estimate_{year}_{uuid.uuid4().hex}"
    con.execute(
        f"""CREATE TEMPORARY TABLE {table_name} AS
            SELECT OA11CD, Sex, LAD11CD, "All Ages", {age_cols}
            FROM {CACHE_TABLE} WHERE ends_with(lower(sheet), '_{int(year)}')"""
    )
    return table_name


def _fmt_codes(codes, limit: int = 20) -> str:
    """Comma separated codes, truncated to the first ``limit``."""
    codes = sorted(str(c) for c in codes)
    text = ", ".join(codes[:limit])
    return text + f" ... ({len(codes)} in total)" if len(codes) > limit else text


def validate_year_data(con: DuckDBPyConnection, year: int) -> None:
    """Raises ValueError for Sex codes other than 1 or 2, or an OA in several regional files."""
    where = f"ends_with(lower(sheet), '_{int(year)}')"
    bad_sex = [r[0] for r in con.execute(
        f"SELECT DISTINCT OA11CD FROM {CACHE_TABLE} WHERE {where} "
        f"AND (Sex IS NULL OR Sex NOT IN (1, 2))").fetchall()]
    if bad_sex:
        raise ValueError(
            f"Sex codes other than 1 or 2 in the population estimates for OA11CD: "
            f"{_fmt_codes(bad_sex)}")
    multi = [r[0] for r in con.execute(
        f"SELECT OA11CD FROM {CACHE_TABLE} WHERE {where} "
        f"GROUP BY OA11CD HAVING COUNT(DISTINCT source_file) > 1").fetchall()]
    if multi:
        raise ValueError(
            f"OA11CD found in more than one regional file: {_fmt_codes(multi)}")


def query_database(con, query, year=None):
    """Creates a temporary table with the results of the query and returns its name."""
    table_name = f"table_{uuid.uuid4().hex}_{year}"
    con.execute(f"CREATE TEMPORARY TABLE {table_name} AS {query}")
    duckdbLogger.info(f"Created temporary table. Returning table name as {table_name}")
    return table_name


def pivot_sex_tables(con, tables_dict: Dict[str, str], year: str) -> Dict[str, str]:
    """Pivots long tables (OA11CD, Age, Population_<year>) to one column per age.

    Args:
        con: A DuckDB connection object.
        tables_dict: Table names with keys 'males', 'females' and 'persons'.
        year: The year, which gives the population column name Population_<year>.

    Returns:
        Dict with keys persons, males, females mapping to temporary table names.
    """
    year_col = f"Population_{year}"
    duckdbLogger.info(f"Starting the pivot process. Year column is: {year_col}")

    result = {}
    for key in ("persons", "males", "females"):
        query = f"PIVOT {tables_dict[key]} ON Age USING SUM({year_col}) GROUP BY OA11CD"
        result[key] = query_database(con, query, year)
    return result


def create_all_ages_col(con: DuckDBPyConnection, table_name: str, year: int, config: dict) -> None:
    """Adds an "All Ages" column to the table, the sum of the age_lst columns."""
    ages_sum = "+".join(_quote(age) for age in config["age_lst"])
    con.execute(f'ALTER TABLE {table_name} ADD COLUMN "All Ages" BIGINT')
    con.execute(f'UPDATE {table_name} SET "All Ages" = {ages_sum}')


def age_pop_by_sex(con: DuckDBPyConnection, year_table_name, config, year: int) -> Dict[str, str]:
    """Uses SQL to get the data for three sex groups and drops the Sex and LAD11CD columns.

    Args:
        con: A DuckDB connection object.
        year_table_name: The table for one year (OA11CD, Sex, LAD11CD, age columns).
        config: Config dict with age_lst.
        year: The year being processed.

    Returns:
        Dict with keys persons, males, females mapping to temporary table names, each with
        OA11CD and one column per age in age_lst.
    """
    quoted_ages = [_quote(age) for age in config["age_lst"]]
    age_str = ", ".join(quoted_ages)
    age_sum = ", ".join(f"CAST(SUM({a}) AS BIGINT) AS {a}" for a in quoted_ages)

    queries = {
        "males": f"SELECT OA11CD, {age_str} FROM {year_table_name} WHERE Sex = 1",
        "females": f"SELECT OA11CD, {age_str} FROM {year_table_name} WHERE Sex = 2",
        "persons": f"SELECT OA11CD, {age_sum} FROM {year_table_name} "
                   f"WHERE Sex IN (1, 2) GROUP BY OA11CD",
    }
    tables = {}
    for key, query in queries.items():
        duckdbLogger.info(f"Executing query for {key} table")
        tables[key] = query_database(con, query, year)
    return tables


def _stream_rows(con: DuckDBPyConnection, query: str, chunk: int = 5000) -> Iterator[tuple]:
    """Yields the rows of a query in chunks, so they are never all in memory at once."""
    # Same connection (the tables are temporary); the result is read until it is empty so
    # the connection is free again afterwards.
    result = con.execute(query)
    while True:
        rows = result.fetchmany(chunk)
        if not rows:
            break
        yield from rows


def write_table_to_xlsx(con: DuckDBPyConnection, table_dict: Dict[str, str],
                        output_path: pl.Path, year: int, config: dict) -> None:
    """Writes the sex tables to one Excel file, one tab each, header on Excel row 5.

    Columns are OA11CD, All Ages, then the age_lst columns. Uses openpyxl's write-only mode.
    """
    columns = ["OA11CD", "All Ages"] + list(config["age_lst"])
    cols = ", ".join(_quote(c) for c in columns)
    wb = openpyxl.Workbook(write_only=True)
    duckdbLogger.info(f"Writing tables to Excel file for year {year}")
    for t_name, table in table_dict.items():
        ws = wb.create_sheet(title=f"Mid-{year} {t_name.title()}")
        for _ in range(4):
            ws.append([None])
        ws.append(columns)
        for row in _stream_rows(con, f"SELECT {cols} FROM {table} ORDER BY OA11CD"):
            ws.append(list(row))
    wb.save(output_path)


def main(input_dir=DEFAULT_INPUT_DIR, db_path=DEFAULT_DB_PATH, output_path=None,
         year: int = 2011) -> pl.Path:
    """Builds the population estimate workbook for one year and returns its path.

    Args:
        input_dir: Folder with the ONS SAPE10DT*.xls regional workbooks.
        db_path: DuckDB file used to cache the parsed sheets.
        output_path: Output xlsx path; defaults to
            data/population_estimates/<year>/pop_estimate_<year>.xlsx.
        year: Year to extract (2002 to 2012).
    """
    config = load_config()
    input_dir = pl.Path(input_dir)
    output_path = pl.Path(output_path or DEFAULT_OUTPUT_TEMPLATE.format(year=year))

    xls_files = sorted(input_dir.glob("*.xls"))
    if not xls_files:
        raise FileNotFoundError(
            f"No .xls files in {input_dir}. Run scripts/fetch_data.py and see data_sources.md."
        )

    con = create_connection(db_path)
    try:
        _ensure_cache_tables(con, config["age_lst"])
        for xls_file in xls_files:
            load_year_sheet(con, xls_file, year, config["age_lst"])

        validate_year_data(con, year)
        year_table = create_year_table(con, year, config)
        tables = age_pop_by_sex(con, year_table, config=config, year=year)
        for table in tables.values():
            create_all_ages_col(con, table, year, config)

        make_non_existent_folder(output_path.parent)
        write_table_to_xlsx(con, tables, output_path, year, config)
    finally:
        con.close()
    return output_path


if __name__ == "__main__":
    main()
