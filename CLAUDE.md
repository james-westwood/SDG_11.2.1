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
- Buffers: 500 m around low-capacity stops (bus, coach, tram, metro, light rail), 1000 m around
  high-capacity (rail). NaPTAN stop types PLT, TMU and MET are low capacity, as
  `time_table_utils.add_stop_capacity_type` does (James, 2026-12-19, following the UN metadata, which
  lists trams with buses; before that trams were high capacity). Per-network tram capacity, backed by
  cited research, stays a to-do for v1.1 (TASK-R1, TASK-25). Ferries and airports (FER, FBT, FTD, AIR)
  are not public transport for this indicator and are never counted (James, 2026-12-18).
- Straight-line distance, EPSG:27700. A person is served if their OA population-weighted centroid is in a buffer.
- Highly serviced stop: at least one departure per hour 06:00–20:00 on the configured weekday.

## Conventions
- One task, one branch, one PR, against `master` on `james-westwood/SDG_11.2.1`.
- Wrap module-level script code in `main()` when touching a script, keeping `runpy` calls in `src/main.py` working.
- Commit messages: imperative, reference the task id (e.g. `TASK-03: ...`).

## Agent workflow (overrides orchestrator defaults)

These rules override the shared orchestrator defaults for this repo only.

1. **Self-merge.** James does not review PRs. Merge each PR yourself (`gh pr merge --merge`)
   only when the full test suite passes, `git diff --check` is clean, and qa-reviewer returns
   PASS. Then `git checkout master && git pull` before the next task. Never merge with a
   failing test or a FAIL verdict. If qa-reviewer fails the same task twice, stop and report.
2. **Milestones.** Every task in `prd.json` has a `milestone` field:
   M2 = TASK-01..06; M3 = TASK-H1, 07, 08; M4 = TASK-H2, 09..12; M5 = TASK-13, H3;
   M6 = TASK-14, 15, H4. M7 = TASK-36 to 41 and H5 (public map, after v1.0). A milestone is complete when all its ralph tasks are merged.
3. **Milestone gate: deep adversarial review.** When a milestone's last ralph task is merged,
   before starting the next milestone:
   1. Tag the milestone's start and end commits (`m2-start` / `m2-end`).
   2. Run `pytest -m data` and the census checks; save the real-data totals.
   3. Use the adversarial-review skill with Qwen3.8 Max (`opencode/qwen3.8-max`; James, 2026-12-18: GLM 5.3 returned nothing on long packs, Kimi K3 is too expensive; pass the model explicitly). Send one small pack per file group (about 20 to 60 KB, 2 to 3 minutes each), never one large pack, and check each finding against the code and data. Run it on the full
      milestone diff (`git diff m2-start..m2-end`), ROADMAP.md's definition of the milestone,
      the method rules above, and the real-data totals. Ask it to attack the correctness of
      the indicator (wrong joins, dropped OAs, double counting, wrong buffers or CRS,
      population that doesn't reconcile, breakdowns that don't sum), not code style.
      Above all, the reviewer must check that the maths and logic in the code are correct
      (formulas, aggregation, filters, units, edge cases), not just that it runs.
   4. Judge each finding against the code and data. Real problems become FIX-xx tasks in
      `prd.json` (same milestone, priority before the next milestone) and go through the
      normal test-writer → code-writer → qa-reviewer loop. Record each rejected finding with
      a one-line reason.
   5. Write `docs/reviews/<milestone>.md`: what was reviewed, findings, accepted/rejected,
      FIX tasks created, real-data totals vs census. Commit it.
   6. Report the summary to James, then continue with the next milestone without waiting
      (James, 2026-12-09: "it shouldn't stop until you finish version 1"). Stop only when every
      remaining ralph task is blocked by a human task.

   If opencode or the reviewer model is unavailable (no credits, error), do not substitute a Claude model:
   record the gate as "review pending", tell James, and do not mark the milestone reviewed.
4. **Parallel tasks in worktrees.** Independent tasks (no task needs another's output or edits
   the same files) may run in parallel, each in its own git worktree under
   `../SDG_wt/<TASK-ID>`, on its own branch, PR, QA and merge. Don't copy `data/` or `.venv`:
   symlink `data/` to the main checkout's and use the main `.venv/bin/python`. Only one
   real-data run (`pytest -m data` or a full pipeline run) at a time. Before merging, rebase on
   master and re-run the suite. Remove the worktree after merge.
5. **Memory cap on real data.** Run every real-data command (`pytest -m data`, pipeline runs,
   any script that reads files under `data/`) under a memory cap, so an overrun kills only that
   process, not the terminal:
   `systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 <command>`
   Wrap it in `/usr/bin/time -v` to report "Maximum resident set size". Every subagent briefing
   that might touch real data must say this. Large inputs are read one workbook and one sheet at
   a time (xlrd `on_demand=True`), never `sheet_name=None` or a whole workbook in memory.
   (On 2026-12-09 a TASK-03 run reached 20 GB RSS and the OOM killer took the whole terminal.)
6. **Log mistakes in the original code.** When a task finds an error in the inherited code, add it to
   `docs/existing_code_errors.md` (where, mistake, effect on results, fixed in). Briefings to
   test-writer, code-writer and qa-reviewer ask them to report such mistakes.
7. **Human tasks** (TASK-H*) are never attempted. When one blocks the next ralph task, stop and
   report what James needs to do.
8. **Limitations register.** Every limitation found in a task (data years, missing modes, method
   assumptions, licence terms, known gaps) goes in `docs/limitations.md`, the single list linked
   from the README and the docs nav. The orchestrator passes the task's limitations to doc-writer,
   and doc-writer updates that page in every task's doc step (James, 2026-12-11).
