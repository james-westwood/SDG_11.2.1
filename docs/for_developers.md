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

- `--countries`: comma-separated list of countries, overriding `countries` in `config.yaml` (default `['eng_wales']`). Scotland and Northern Ireland inputs are not available yet.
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

## England & Wales calculation

`src/SDG_eng_wales.py` calculates the England & Wales table. `main.py` calls it with the `--las` value. You can also run it directly from the repository root:

        PYTHONPATH=src .venv/bin/python src/SDG_eng_wales.py --las E06000001

Its options are:

- `--las`: comma-separated LAD11CD codes. Default: all local authorities. An unknown code stops the run with an error.
- `--ew-df`: the pre-processed output area file. Default `data/eng_wales_preprocessed/ew_df.geojson`.
- `--stops`: the NaPTAN stops file. Default `data/stops/Stops.feather`.
- `--output`: the results CSV. Default `data/data_output/SDG_11.2.1_results.csv`.

The calculation works as follows:

- **Stops used.** Stops with status active, pending or new are kept. Bus and coach stop types (`BCE`, `BST`, `BCQ`, `BCS`, `BCT`) are low capacity, with a 500 m buffer. Rail, metro and tram stop types (`RSE`, `RLY`, `RPL`, `TMU`, `MET`, `PLT`) are high capacity, with a 1,000 m buffer. Stops with any other StopType, or without coordinates, are dropped and the counts are logged.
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

## What main.py runs, in order
`src/main.py` runs these stages in the order given below, from the repository root. Each per-stage section above is the reference for running that stage on its own.

1. **Data check.** The same check as `python scripts/fetch_data.py --check`. If any automatic input is missing, it lists the missing files and exits with status 1, and nothing else runs. Fetch the data first (see `data_sources.md`).
2. **Timetables** (only if `run_timetables: true` in `config.yaml`). Runs the `time_table` scripts below, unless the highly serviced stop files already exist:
    - `time_table/SDG_bus_timetable.py`
    - `time_table/SDG_train_timetable.py`
3. **Population estimates** (skipped if `data/population_estimates/2011/pop_estimate_2011.xlsx` exists). See [Population estimates (2011)](#population-estimates-2011).
4. **England & Wales pre-processing** (skipped if `data/eng_wales_preprocessed/ew_df.geojson` exists). See [England & Wales pre-processing](#england-wales-pre-processing).
5. **Country pipelines**, one per country in `countries` (or `--countries`), writing `data/data_output/SDG_11.2.1_results.csv`. England & Wales runs `src/SDG_eng_wales.py`; see [England & Wales calculation](#england-wales-calculation). The Scotland (`SDG_scotland.py`) and Northern Ireland (`SDG_northern_ireland.py`) pipelines are not available yet.
     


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
