# SDG 11.2.1 for the UK (2011)

## What this project is

UN Sustainable Development Goal indicator 11.2.1 is the proportion of the population that has
convenient access to public transport. This project aims to calculate it for the United Kingdom
for 2011, broken down by sex, age, disability status and urban/rural class, for each local
authority, each nation and the UK. Today it produces England and Wales only (see Current status). It is a fork of the archived ONSdigital project. The UK has never
published this indicator (<https://sdgdata.gov.uk/11-2-1/> says there is no data yet).

The goal is that anyone can clone this repository, fetch the inputs, run the pipeline and
reproduce the figures.

The method: a person is served if their output area's population-weighted centroid lies within
500 m (bus, coach) or 1,000 m (rail, metro, tram) in a straight line of a public transport stop.
Distances are in EPSG:27700. The target v1.0 method counts only highly serviced stops, meaning at
least one departure per hour between 06:00 and 20:00 on the configured weekday. **That filter is
not applied yet.** Current results count all active stops (`run_timetables: false` in
`config.yaml`); the filter needs the rail timetable (CIF) feed, a manual download. See
[the method docs](docs/method_intro.md).

## Current status

- England and Wales only: 56,170,927 people, 98.07 % served. This is provisional: all stops, no
  frequency filter (from [docs/reviews/M2.md](docs/reviews/M2.md)).
- Scotland and Northern Ireland are not produced yet; their inputs are not downloaded.
- The UK table therefore has blank UK rows until all three nations exist.

## Caveat: what the figures mean

The population is from 2011 (census and ONS mid-2011 estimates). The stops are **current**:
current NaPTAN stops as downloaded on the day you run (and, once the frequency filter is added,
current timetables).
Stop data for 2011 are not available. So the result is the 2011 population measured against
today's public transport network, **not** the 2011 network. A place whose bus service was cut
or built since 2011 is counted by its 2026 service, so the figures can differ from what
2011 access really was. Treat them as 2011 people on today's network, not as a historical
measurement of 2011.

Checks against the census are in [docs/qa_report.md](docs/qa_report.md).

## Getting the data

`data/` is git-ignored and large (several GB). The original Google Cloud bucket has been
deleted, so everything is rebuilt locally:

    python scripts/fetch_data.py           # restore and download everything automatic
    python scripts/fetch_data.py --check   # list what is present and what is missing

Run it from the repository root in a full clone (some files are restored from git history).
Each step skips files that already exist, so it is safe to re-run. Some inputs need a login or
have no stable link (the rail timetable, Scotland and Northern Ireland census files and
boundaries). These are listed with where to get them in [data_sources.md](data_sources.md).

## Running the pipeline

Create the environment, then run `src/main.py` from the repository root:

    uv venv --python 3.11 && uv pip install -r requirements.txt
    PYTHONPATH=src .venv/bin/python src/main.py

Options:

- `--countries`: comma-separated countries, overriding `countries` in `config.yaml`
  (default `eng_wales`).
- `--las`: comma-separated LAD11CD codes, to limit the England and Wales run to those local
  authorities, e.g. `--las E06000001,E06000002`.

`main.py` checks the inputs first and stops with a list of any that are missing. A full run is
memory heavy, so on Linux cap it:

    systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 env PYTHONPATH=src .venv/bin/python src/main.py

Run the steps in this order (outputs are under `data/data_output/`):

1. `src/main.py`: writes the results CSV `SDG_11.2.1_results.csv` (England and Wales, long format).
2. `python src/uk_table.py`: combines the nation results into `SDG_11.2.1_UK_2011.csv`. Totals are
   summed from counts and percentages recomputed. Until Scotland and Northern Ireland results
   exist, the UK rows are blank.
3. `python src/sdg_format.py`: reads the UK table and writes `sdg_format/indicator_11-2-1.csv` and
   `.xlsx` in the SDG data team layout.
4. `python scripts/qa_checks.py --results PATH --census PATH`: checks the results and writes
   `docs/qa_report.md`. See [the QA report page](docs/qa_report.md).

More detail on each stage is in [docs/for_developers.md](docs/for_developers.md).

## Running the tests

    .venv/bin/python -m pytest           # or: uv run pytest

The default run skips tests marked `data` and `slow`, and uses small synthetic fixtures in
`tests/fixtures/`. To run the checks against the real files in `data/`:

    systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 .venv/bin/python -m pytest -m data

Use the memory cap for any command that reads `data/`, so an overrun kills only that process.
Run only one real-data job at a time.

## Documentation

The docs are built with mkdocs: `.venv/bin/python -m mkdocs build --strict` (needs `mkdocs`, `mkdocstrings` and
`mkdocstrings-python`; all in `requirements.txt`). See [docs/building_docs.md](docs/building_docs.md).
