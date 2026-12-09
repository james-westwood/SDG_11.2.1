# SDG 11.2.1: project rules for agents

Calculates UN SDG indicator 11.2.1 (proportion of population with convenient access to public
transport) for the UK, 2011. Fork of the archived ONSdigital project. Finish point: `ROADMAP.md`.
Task list: `prd.json`. Data inputs: `data_sources.md`.

## Environment
- Python 3.11: `uv venv --python 3.11 && uv pip install -r requirements.txt`
- Run tests: `.venv/bin/python -m pytest` (default skips `data` and `slow` markers);
  real-data checks: `.venv/bin/python -m pytest -m data`
- Code imports modules flat from `src/` (`import data_ingest as di`); run scripts from the repo root.

## Data
- `data/` is gitignored and multi-GB. **Never commit anything under `data/`.**
- Fetch inputs with `python scripts/fetch_data.py`; `--check` lists what is missing.
- The GCP bucket `11-2-1-all-data` is **deleted**. `config.yaml` uses `cloud_local: "local"`.
  Never add code that needs the bucket or files in `secrets/`.
- Unit tests use tiny synthetic fixtures in `tests/fixtures/`, never real files in `data/`.

## Method (do not change without a task saying so)
- Buffers: 500 m around low-capacity stops (bus, coach, tram), 1000 m around high-capacity (rail, metro).
- Straight-line distance, EPSG:27700. A person is served if their OA population-weighted centroid is in a buffer.
- Highly serviced stop: at least one departure per hour 06:00–20:00 on the configured weekday.

## Conventions
- One task, one branch, one PR, against `master` on `james-westwood/SDG_11.2.1`.
- Wrap module-level script code in `main()` when touching a script, keeping `runpy` calls in `src/main.py` working.
- Commit messages: imperative, reference the task id (e.g. `TASK-03: ...`).
