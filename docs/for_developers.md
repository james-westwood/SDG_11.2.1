# For Developers

## Requirements 

A number of problems with dependencies have been experienced while developing this, so it is strongly recommended that you use a virtual environment (either conda or venv) and use the provided requirements.txt to install the needed versions of packages. 

**Note for ONS staff:** It is unlikely that you will be able to install all the needed dependencies to run this script, therefore it is recommended that your devlopment work is carried out on an off-network computer.

Before starting this process, please ensure that [Anaconda3](https://docs.anaconda.com/anaconda/install/index.html) and [Git](https://git-scm.com/book/en/v2/Getting-Started-Installing-Git) are installed. We recommend running the script using VSCode, as this is what we use in these instructions, and is downloadable [here](https://code.visualstudio.com/download).

If you are using Windows, you will have to add the conda and python path into your Windows Path environment. For guidance, follow the tutorial [here](https://www.datacamp.com/community/tutorials/installing-anaconda-windows).

## Cloning the repository
The first step is setting up your SSH key for GitHub. The process will slightly vary depending on what OS you are running from. Here are useful tutorials for [Windows 10](https://medium.com/devops-with-valentine/2021-how-to-set-up-your-ssh-key-for-github-on-windows-10-afe6e729a3c0) or [Mac and Linux](https://www.atlassian.com/git/tutorials/git-ssh).

You should now have your SSH key set up. To clone the repository, we need to first go to the project directory (where you would like it saved on your local drive).

    $ cd project-directory
Then activate use the SSH address to clone the repository 

    $ git clone SSH_address

You can then open the folder SDG_11.2.1 within VSCode using "Open Folder" in Source Control.

## Create an environment 

Virtual environments are extremely useful when working on different projects as they can be set up in a way to only have packages installed in that environment and not globally - it does not affect base Python installation in any way.

Create an environment called "SDG_11.2.1" with the version of Python that this was developed in

    conda create --name SDG_11.2.1 python=3.10

**Troubleshooting:** When creating the environment on Windows, it might fail with a HTTP error when trying to fetch package metadata. Following [these steps](https://stackoverflow.com/questions/50125472/issues-with-installing-python-libraries-on-windows-condahttperror-http-000-co/62483686#62483686) should resolve the issue.

## Activate the environment

First go to the project directory/wherever you have saved to on your local drive. On Windows this may look like:

    $ cd C:\Users\name\project-directory
    
Then activate the environment

    $ conda activate SDG_11.2.1

The above command will **not work for Windows** unless you have the Conda path linked to your Windows path environment (see [this tutorial](https://www.datacamp.com/community/tutorials/installing-anaconda-windows)).

If you do not have the Conda path linked, you can use the following for Windows:

    $ activate SDG_11.2.1


Then you should see the environment name in brackets before the prompt, similar to:

    (SDG_11.2.1) $

**Troubleshooting:** Activating the environment in the Powershell terminal does not work for Windows. Set the default terminal to Command Prompt and activate from here.

1. Press CTRL+Shift+P and search for 'Terminal: Configure Terminal Settings'.
2. Under the 'Terminal > External: Windows Exec' section enter the path to your cmd. E.g.

        C:\WINDOWS\System32\cmd.exe

Make sure you are using the correct Python interpreter by checking your Python path:

In Linux:

    $ which python

And in Windows use the following command in cmd or Anaconda prompt:

    $ where python

Which should return something like:

C:\Python36\envs\SDG_11.2.1\python.exe

Showing your are using the Python from the virtual environment, not the base installation of Python.

## Installing dependencies
First, ensure you are in the project directory

    $ cd C:\Users\name\project-directory

To install the requirements write

    conda install --file requirements.txt

This may throw an error if you do not have all the packages required

    PackageNotFoundError: The following packages are not available from current channels

If this does, write the following with the package names that the error has shown you are missing:

    pip install packagename

The script should now be set up to use.

## Setting Git configuration

To be able to contribute to the project via Git, you will need to add the email and user name associated to your account to the config file

    git config --global user.email "email"
    
    git config --global user.name "username"

## Running the pipeline

`src/main.py` is the single entry point. Run it from the repository root, using the project virtual environment:

        PYTHONPATH=src .venv/bin/python src/main.py

It takes two optional arguments:

- `--countries`: comma-separated list of countries, overriding `countries` in `config.yaml` (default `['eng_wales']`). `main.py` does not run Scotland yet (see the README, Running Scotland), and Northern Ireland inputs are not available yet.
- `--las`: comma-separated LAD11CD codes, to limit the England & Wales run to those local authorities for a quick run:

        PYTHONPATH=src .venv/bin/python src/main.py --countries eng_wales --las E06000001,E06000002

The results table is written to `data/data_output/SDG_11.2.1_results.csv`. Run `src/main.py --help` for the argument help text.

Two settings in `config.yaml` control the run:

- `countries`: the default country list, used when `--countries` is not given.
- `run_timetables`: `false` by default. Set it to `true` to build the bus and train highly serviced stops. This needs the rail timetable (CIF) files in `data/england_train_timetable/`, which are downloaded by hand (see `data_sources.md`).

A full run is memory heavy, so on Linux wrap it in a systemd scope to cap memory:

        systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 env PYTHONPATH=src .venv/bin/python src/main.py

The stages, and when each is skipped, are listed in [What main.py runs, in order](#what-mainpy-runs-in-order). To force a rebuild of a pre-processing output (for example after changing an input), delete it first:

- `data/population_estimates/2011/pop_estimate_2011.xlsx` rebuilds the population estimates.
- `data/eng_wales_preprocessed/ew_df.geojson` rebuilds the England & Wales pre-processing.

### Bus timetable download and retries

When `auto_download_bus` is on, `download_regions` in `src/time_table/bods_regional.py` downloads each of the 11 BODS regional zips that is missing or more than 7 days old. The URL comes from `eng_bus_timetable_region_url` (with `{region}` filled in from `eng_bus_timetable_regions`), and the zips go to `eng_bus_timetable_zip_dir` (`data/england_bus_timetable/raw/regional/`). Each zip is checked to be a zip file, because an unknown region returns a 34-byte JSON error body with HTTP 200. Each download is made by `grab_zip` in `src/data_ingest.py`, which streams to `<zip>.part` and renames it to the zip name only once the download is complete. Up to 3 attempts are made, with a 10 s then 20 s backoff. Connection errors, timeouts, 5xx responses and downloads shorter than their `Content-Length` are retried; 4xx responses and malformed URLs are not, and fail at once.

Set `bus_feed` to `national` to read the single national zip (`itm_all_gtfs.zip`) instead. That file is truncated at about 6.44 GB, so its trips are incomplete. The regional path raises an error if a region's `stop_times.txt` is within 1 % of that size, which catches a cut-off at the same cap. The check is by size only, and the national path has no such check.

Config keys for the bus step:

- `bus_feed`: `regional` (default) or `national`.
- `eng_bus_timetable_regions`: the 11 region names.
- `eng_bus_timetable_region_url`: the download URL, with `{region}`.
- `eng_bus_timetable_zip_dir`: where the regional zips are kept.
- `bus_timetable_date`: the Great Britain bus test date (Wednesday 13 January 2027). It overrides `timetable_date` for the bus step only.

## Input vintage (2011 network)

`input_vintage` in `config.yaml` chooses the network. `current` (the default) is the 2026 network. `'2011'`
(quoted, because YAML reads an unquoted 2011 as a number) uses the DfT NPTDR October 2011 stops and
timetables for Great Britain.

- `src/vintage.py` resolves every path that depends on the vintage (`resolve_paths`) and returns a copy of
  the config with the vintage's paths and test date (`apply`). For 2011 the test date is
  `NPTDR_TEST_DATE` (Wednesday 2011-10-05).
- The 2011 outputs go to `data/data_output_2011/`, and the England and Wales pre-processed file to
  `data/eng_wales_preprocessed_2011/`. The current outputs are never overwritten.
- `main.py` leaves Northern Ireland out of a 2011 run and reads its result from
  `data/data_output/NI_results.csv`, so run the 2026 network first.
- The 2011 inputs are built by `scripts/build_nptdr_stops_2011.py` (`src/nptdr/stops_2011.py`) and
  `scripts/build_nptdr_2011_timetables.py` (`src/nptdr/highly_serviced_2011.py`, reading the fixed-width
  ATCO-CIF files through `src/nptdr/atco_cif.py`). The run order is in the README under Reproduce v1.0.

## England & Wales calculation

`src/SDG_eng_wales.py` calculates the England & Wales table. `main.py` calls it with the `--las` value. You can also run it directly from the repository root:

        PYTHONPATH=src .venv/bin/python src/SDG_eng_wales.py --las E06000001

Its options are:

- `--las`: comma-separated LAD11CD codes. Default: all local authorities. An unknown code stops the run with an error.
- `--ew-df`: the pre-processed output area file. Default `data/eng_wales_preprocessed/ew_df.geojson`.
- `--stops`: the NaPTAN stops file. Default `data/stops/Stops.feather`.
- `--output`: the results CSV. Default `data/data_output/SDG_11.2.1_results.csv`.

The calculation works as follows:

- **Stops used.** Stops with status active, pending or new are kept. Bus, coach, metro and tram stop types (`BCE`, `BST`, `BCQ`, `BCS`, `BCT`, `TMU`, `MET`, `PLT`) are low capacity, with a 500 m buffer. Rail stop types (`RSE`, `RLY`, `RPL`) are high capacity, with a 1,000 m buffer. Stops with any other StopType, or without coordinates, are dropped and the counts are logged.
- **Highly serviced stops.** With `use_highly_serviced: true` (the default), only bus and rail stops that are in the two highly serviced outputs are used. Tram, metro and light rail stops are always used. Coach stops are dropped. Set it to `false` for an all-stops comparison. See [Highly serviced stops](method_timetable.md).
- **Served.** An output area counts as served if its population-weighted centroid lies within the buffer of any stop. Distances are straight-line in EPSG:27700, and a centroid exactly on the buffer edge counts as served. The local authority a stop belongs to does not matter.
- **Stops file.** If `data/stops/Stops.feather` does not exist and `--stops` is not given, the NaPTAN extract is downloaded from the `naptan_api` URL in `config.yaml` and saved there. Otherwise the existing file is read.

The output is in long format, with one set of rows per local authority: the total population, the served and unserved counts and their percentages, then the same for each breakdown (sex, urban/rural, disability status and age).

**Disability breakdown: population base.** The disability counts come from the 2011 census table QS303 (usual residents). Day-to-day activities limited a lot or a little count as Disabled, and not limited counts as Non-disabled. The local authority total and the sex, age and urban/rural breakdowns use the ONS mid-2011 population estimates. The two bases differ slightly, so Disabled + Non-disabled can differ from the total. For example, England & Wales has 56,075,912 census usual residents against 56,170,927 where the mid-2011 OA estimates sum to 56,170,927 (about 0.17 %), and Hartlepool has 92,028 against 92,088. Each disability percentage uses its own disability counts as the denominator, so the percentages are internally consistent. The counts are not rescaled to the mid-2011 total. See [Disability Data](data_quality.md#disability-data) in the data quality notes.

A one-authority run (Hartlepool, `E06000001`) takes about 20 seconds. A full England & Wales run (348 LAs) takes about 45 seconds and peaks at about 0.7 GB.

## Population estimates (2011)

The 2011 population estimates are built from the archived ONS output area estimates (mid-2002 to mid-2012, one `.xls` workbook per English region and Wales). This runs locally; there is no cloud bucket.

1. Make sure the workbooks are in place. `scripts/fetch_data.py` downloads them to `data/population_estimates/2002-2012/` (see `data_sources.md` in the repository root).
2. From the repository root, run the pre-processing module:

        PYTHONPATH=src .venv/bin/python -m pre_processing.pop_estimates_pre_process

   The module loads `config.yaml` from the current directory, so it must be started from the repository root.

3. The output is `data/population_estimates/2011/pop_estimate_2011.xlsx`, with the sheets `Mid-2011 Persons`, `Mid-2011 Males` and `Mid-2011 Females`.

The run takes about 27 minutes and peaks at about 1.5 GB of memory. To cap memory on Linux, wrap it in a systemd scope:

        systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 env PYTHONPATH=src .venv/bin/python -m pre_processing.pop_estimates_pre_process

The parsed sheets are cached in `data/population_estimates/2002-2012/pop_est_2002-2012.db`, keyed by file name and year, so a rerun skips the slow parsing. Delete that `.db` file to force a re-parse, for example if ONS republishes a workbook.

## England & Wales pre-processing

`pre_processing/eng_wales_pre_process.py` builds the England & Wales 2011 inputs from the files listed in `data_sources.md`. It needs `data/population_estimates/2011/pop_estimate_2011.xlsx`, so run the population estimates step above first. Importing the module has no side effects; `main()` does the work.

From the repository root:

        PYTHONPATH=src .venv/bin/python -m pre_processing.eng_wales_pre_process

It writes to `data/eng_wales_preprocessed/`:

- `ew_df.geojson`: one row per output area (OA11CD, LAD11CD, LAD11NM, population counts, 5-year age bins and 90+, disability status, urban/rural class), with centroid geometry in EPSG:27700.
- `ew_la_df.geojson`: the same at local authority level.
- `ew_disability_df.feather`: disability counts.
- `stops_geo_df.geojson`: only written when the highly-serviced stop files exist (`data/england_*_timetable/*highly_serviced_stops*`, from the timetable scripts). Otherwise a warning is logged and this file is skipped.

A real run takes about 15 minutes and peaks at about 0.9 GB. To cap memory on Linux:

        systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 env PYTHONPATH=src .venv/bin/python -m pre_processing.eng_wales_pre_process

## Reading input tables (CSV or Excel)

The Scotland and Northern Ireland inputs come from publishers who ship a mix of CSV and Excel,
often with title lines above the header. `src/data_ingest.py` reads both formats with the same
functions, so a publisher switching from CSV to Excel does not need a code change. The file
locations and reader options live in the `inputs:` block of `config.yaml`.

### read_table

    di.read_table(path, sheet=None, skiprows=None, header=0, usecols=None,
                  dtype=None, thousands=',', na_values=None, skipfooter=0)

- **File type** is chosen by extension: `.csv`, `.xlsx` (openpyxl) or `.xls` (xlrd). Any other
  extension raises `ValueError`.
- **Sheets:** `sheet` is a sheet name or a 0-based index. A workbook with more than one sheet
  needs `sheet`; without it, `read_table` raises `ValueError` listing the sheet names. `sheet` is
  ignored for CSV.
- **Memory:** only the named sheet is read. Other sheets are not parsed. Use `usecols` to keep
  only the columns you need.
- **Title and note lines:** `skiprows` drops lines above the header, `header` says which row
  (after `skiprows`) holds the column names, and `skipfooter` drops note lines at the bottom.
  Blank lines do not count towards `skipfooter`, so check the last rows of the table after
  changing it.
- **Numbers:** `thousands` (default `,`) lets `1,200` read as 1200. `na_values` adds extra
  strings to treat as missing. `"-"` is **not** treated as missing; the readers below turn it
  into 0 where the column is a count.
- **Encoding (CSV):** UTF-8 is tried first, then ISO-8859-1.

### find_header_row

    di.find_header_row(path, sheet, first_col_label)

Returns the 0-based row number of the header, so there is no need to count title lines by hand.
Pass the result to `read_table` as `skiprows`.

- `first_col_label` is the text of the header's first cell (spaces at the ends are ignored).
- **The empty label `""`** matches the first row whose first cell is empty and which has at least
  one other non-empty cell. Use this for NRS standard CSVs, whose header row starts with a blank
  cell (for example `,All people,Males,Females`) after four title lines and a blank line.
- For CSV and `.xlsx`, rows are read one at a time, so the whole file is not loaded to find the
  header.
- Raises `ValueError` if no row matches.

### input_spec and the `inputs:` block

`config.yaml` has one `inputs:` entry per file that the Scotland and NI pipelines read. Each entry
has a `path` (relative to the repo root) and, where they apply, a `sheet` (Excel only),
`skiprows` and `skipfooter`:

    inputs:
      ni_age: {path: data/census-2011-qs103ni.xlsx, sheet: SA, skiprows: 5}

| Key | File | Used by |
|-----|------|---------|
| `sc_usual_pop` | `data/KS101SC.csv` | `SDG_scotland.py` |
| `sc_age` | `data/QS103_scotland_age.csv` | `SDG_scotland.py` |
| `sc_disability` | `data/disability_status/QS303_scotland.csv` | `SDG_scotland.py` |
| `sc_urban_rural` | `data/urban_rural/scotland/oa2011_urban_rural_2013_2014.csv` | `SDG_scotland.py` |
| `sc_mid2011` | `data/population_estimates/scotland/nrs-mye-time-series.xlsx` (sheet `Table 1`) | `SDG_scotland.py` |
| `ni_usual_pop` | `data/ni_raw/census-2011-ks101ni.xlsx` (sheet `SA`) | `SDG_northern_ireland.py` |
| `ni_age` | `data/census-2011-qs103ni.xlsx` (sheet `SA`) | `SDG_northern_ireland.py` |
| `ni_disability` | `data/ni_raw/census-2011-qs303ni.xlsx` (sheet `SA`) | `SDG_northern_ireland.py` |
| `ni_population_estimates` | `data/ni_raw/SAPE20-SA-Totals.xlsx` (sheet `Flat`) | `SDG_northern_ireland.py` |
| `ni_oa_to_sa` | `data/ni_raw/Look-up Tables_0.xlsx` (sheet `SA2011`) | not read by `SDG_northern_ireland.py` any more |
| `ni_sa_to_lgd` | `data/ni_raw/11DC_Lookup_1_0.xls` (sheet `SA2011_2_LGD2014`) | `SDG_northern_ireland.py` |
| `ni_sa_shapefile` | `data/ni_raw/SA2011_shapefile/SA2011.shp` (`X_COORD`, `Y_COORD`) | `SDG_northern_ireland.py` |
| `ni_bus_highly_serviced` | `data/ni_timetable/ni_bus_highly_serviced_stops.feather` | `SDG_northern_ireland.py` |
| `ni_train_highly_serviced` | `data/ni_timetable/ni_train_highly_serviced_stops.feather` | `SDG_northern_ireland.py` |

`input_spec(config, key)` returns the path and a dict of the `sheet`, `skiprows` and `skipfooter`
options that are set for that key. The pipelines pass both to a reader:

    census_path, census_opts = di.input_spec(config, "ni_usual_pop")
    census_ni_df = di.read_ni_usual_pop(census_path, **census_opts)

An unknown key raises `KeyError`.

**To use a new download,** change `path` (and `sheet`, for a workbook) to the file as published,
and check that `skiprows` and `skipfooter` still match its title and note lines. No hand
conversion to CSV is needed. The Scottish urban/rural file is the exception so far: it is a CSV
made from the NRS `.xlsx` (see `data_sources.md`), so pointing `sc_urban_rural` at the original
would also need a `sheet:` added, and that sheet name has not been recorded yet.

### Named readers

Each reader takes a path plus any `read_table` options (normally the ones from `input_spec`).
The other Scotland and NI readers (`read_usual_pop_scotland`, `read_scottish_age`,
`read_ni_age_df`, and the urban/rural readers) take the same options.

| Reader | Reads | Returns |
|--------|-------|---------|
| `read_disability_scotland(path, **opts)` | Scotland QS303 disability table | `OA11CD` plus `disab_ltd_lot`, `disab_ltd_little` and `disab_not_ltd` as integers. The Scotland total row is dropped. Defaults: `skiprows=4`, `skipfooter=4`. |
| `read_disability_ni(path, sheet="SA", **opts)` | NI QS303 disability table | The same four columns, with `SA Code` renamed to `OA11CD`. Raises `ValueError` if there is no `SA Code` column. Default: `skiprows=5`. |
| `read_ni_usual_pop(path, **opts)` | NI KS101NI usual residents | `SA Code`, `All usual residents`, `Males` and `Females` as numbers (text that is not a number becomes missing). |
| `read_ni_population_estimates(path, year, **opts)` | NI small area mid-year estimates (`Flat` sheet) | `Area_Code`, and one column named for the year (for example `"2011"`) with that year's mid-year estimate. Only rows for `year` are kept. |
| `read_ni_oa_to_sa(path, **opts)` | 2001 OA to 2011 small area lookup (`SA2011` sheet) | `SA2011` and `COA2001_1` (the first 2001 OA of each small area), one row per small area. Raises `ValueError` if a small area appears twice. |
| `read_ni_sa_to_lgd(path, **opts)` | 2011 small area to local government district lookup (`.xls`) | The sheet as read, with `SA2011`, `LGD2014` and `LGD2014NAME`. |

### Limitations found in TASK-16

Notes to move into a limitations page when one exists. Remove this list once they are dealt with.

- NISRA small area centroids are geographically weighted, not population weighted. Whether to
  switch is a decision still open (TASK-11).
- The NI stop lists (Translink bus stops and NIR rail stations) are current (2024-2026), not 2011.
- The NI OA to SA lookup (`Look-up Tables_0.xlsx`, sheet `SA2011`) has a placeholder row with
  code `000000000`. It is not a real small area. `read_ni_oa_to_sa` does not filter it out, so
  filter it before any merge that counts people.

## What main.py runs, in order
`src/main.py` runs these stages in the order given below, from the repository root. Each per-stage section above is the reference for running that stage on its own.

1. **Data check.** The same check as `python scripts/fetch_data.py --check`. If any automatic input is missing, it lists the missing files and exits with status 1, and nothing else runs. Fetch the data first (see `data_sources.md`).
2. **Timetables** (only if `run_timetables: true` in `config.yaml`). Runs the `time_table` scripts below, unless the highly serviced stop files already exist:
    - `time_table/SDG_bus_timetable.py`
    - `time_table/SDG_train_timetable.py`
3. **Population estimates** (skipped if `data/population_estimates/2011/pop_estimate_2011.xlsx` exists). See [Population estimates (2011)](#population-estimates-2011).
4. **England & Wales pre-processing** (skipped if `data/eng_wales_preprocessed/ew_df.geojson` exists). See [England & Wales pre-processing](#england-wales-pre-processing).
5. **Country pipelines**, one per country in `countries` (or `--countries`), writing `data/data_output/SDG_11.2.1_results.csv`. England & Wales runs `src/SDG_eng_wales.py`; see [England & Wales calculation](#england-wales-calculation). The Scotland pipeline (`SDG_scotland.py`) is not run by `main.py` yet, and the Northern Ireland pipeline (`SDG_northern_ireland.py`) is not available yet.
     


## Join coverage

Each join that could silently drop rows reports how many of its left keys found a match. The run writes `data/data_output/join_coverage.csv` (one row per join) and, for the bus stop join, a per-group CSV beside it. Each join has a minimum match rate under `join_coverage:` in `config.yaml`; a rate below it stops the run with `JoinCoverageError`, naming the join. The joins, the output columns and the current minimums are in [Join Coverage](join_coverage.md).

## UK table

`src/uk_table.py` combines the England and Wales, Scotland and Northern Ireland results into
`data/data_output/SDG_11.2.1_UK_2011.csv`. Run `python src/uk_table.py` from the repo root.

- **Inputs:** `SDG_11.2.1_results.csv` (E&W), `SC_results.csv` and `NI_results.csv`, all in
  `data/data_output/` (override with `--ew`, `--scotland`, `--ni`, `--output`). A missing file is
  skipped with a warning.
- **Columns:** a `Nation` column first, then the usual 11 output columns, the same for every
  nation. A breakdown column a nation lacks is added blank (NI has no urban/rural split).
- **Nation totals:** rows with a blank `Local Authority`, summed from LA counts, with percentages
  recomputed from the counts (never averaged). Input tables must not already contain such rows.
- **UK rows (`Nation` = `UK`):** summed served and unserved counts over summed population, then
  the percentage is computed from those.
- **Gaps:** if a nation lacks a breakdown, or a nation file is missing, the UK value for it is
  blank (not 0), because a partial figure would describe only part of the UK.

## SDG format output

`src/sdg_format.py` rewrites the UK table in the layout the SDG data team uses on sdgdata.gov.uk
(open-sdg). Run `python src/sdg_format.py` from the repo root. It reads
`data/data_output/SDG_11.2.1_UK_2011.csv` and writes `indicator_11-2-1.csv` and
`indicator_11-2-1.xlsx` (same content, sheet 1) to `data/data_output/sdg_format/` (override with
`--input` and `--outdir`). The existing UK table CSV is kept unchanged.

- **Format:** checked against `ONSdigital/sdg-data` `indicator_11-1-1.csv`, whose header is
  `Year,Series,Units,<breakdowns>,Observation status,GeoCode,Value`.
- **Columns:** `Year`, `Series`, `Units`, `Country`, `Local authority`, `Sex`, `Age`,
  `Disability status`, `Urban or rural`, `Observation status`, `Value`. One row per breakdown
  combination.
- **GeoCode:** omitted, because the results carry no local authority codes.
- **Rows:** served percentages only. Counts and unserved rows are not written.
- **Blanks:** a breakdown that does not apply is blank, never `Total` or `UK`. The UK headline
  row and UK breakdown rows have a blank `Country`; nation rows have `Country` set and a blank
  `Local authority`.
- **Missing values:** rows whose `Value` is missing are omitted, so a UK figure for a breakdown
  that a nation lacks does not appear.
- **Units and status:** `Units` is `Percentage (%)`; `Series` is one constant string ending
  `(%)`; `Observation status` is `Normal value` on every row.
- **Publication status:** indicator 11.2.1 has no data on sdgdata.gov.uk, and UK uploads have been
  paused since September 2023. This output is prepared for when they resume, not yet published.
