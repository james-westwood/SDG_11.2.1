# M4 gate: working notes (2026-12-18)

- Reviewer model: GLM 5.3 (`opencode/glm-5.3`), chosen by James over DeepSeek V4 Pro for value.
- Newest GLM on OpenCode Zen is 5.3 (5.2, 5.1 deprecated 2026-11-19). Price 2026-12-18: input $0.56, output $1.76,
  cached read $0.104 per 1M tokens, labelled "60% off" (list $1.40 / $4.40 / $0.26), no end date given.
  DeepSeek V4 Pro: $1.74 / $3.48 / $0.145, no discount. Source: opencode.ai/docs/zen and `opencode models opencode --verbose`.
  Recheck the discount before each future gate.
- Tag correction: `m4-start` was at the TASK-07 merge (961a09e, mid-M3, so it included TASK-08). Moved to `m3-end`
  (37e85cf), which is the real start of M4. `m4-end` = master f36b74f (FIX-10 merge). `m4-start` had been pushed to origin at 961a09e; I moved it locally only. Remote still has the old one, so a force-push of the tag is needed (not done, awaiting James).
- Range reviewed: `m4-start..m4-end`, 21 commits, 40 files.

## Run log
- 15:xx `pytest -m data -x` (10 GB cap, 957 s, max RSS 0.9 GB): 4 passed, 1 failed. Failure is a missing input, not a code bug:
  `data/england_bus_timetable/bus_highly_serviced_stops.feather` had been moved into `old_truncated_20261212/` during the FIX-09 re-download
  on 2026-12-12 and never rebuilt. (The "truncated" and new `stop_times.txt` differ by only 13 bytes: 6,438,256,702 vs 6,438,256,715.)
- Rebuilding the bus stage from the re-downloaded GTFS (`src/time_table/SDG_bus_timetable.py`), then rerun everything.
- Bus stage rebuilt 2026-12-18 (11 min 11 s, max RSS 4.4 GB, 10 GB cap): **88,107** highly serviced bus stops. The file moved aside on
  2026-12-12 had 89,122, and the FIX-08 PR text says 89,127. The stop sets differ. Probable cause: `raw/itm_all_gtfs.zip` was re-downloaded
  on 2026-12-12 09:44, so this is a different BODS feed from the one behind the 70.05 % headline (`calendar_dates` also differs in size,
  4.81 MB vs 4.92 MB). The weekday is still the configured Wednesday 2026-12-16, but feed contents are not frozen. To check: the rerun E&W
  headline against 70.05 %. If it moves, the README and ROADMAP headline needs updating, and BODS's lack of a pinned snapshot goes in limitations.md.
- Rerunning `pytest -m data` (full, no `-x`).

## James's question, 2026-12-18: more 2011 data, and are the caveats presented?
- Documented in: README "Caveat" section, `docs/limitations.md` (Time mismatch, Stations opened/closed, mid-2011 base), `data_sources.md`, ROADMAP.
- NOT stated in: `docs/index.md` (no 2011 wording), the SDG-format output (`src/sdg_format.py` writes no footnote or comment), the UK table CSV.
- No per-input table of "which year is each input".
- Ideas to get nearer 2011 (each is a method change, so needs a task): (1) NaPTAN stops carry a creation date in the raw download; the processed
  `Stops.feather` drops it, so stops created after 2011 could be excluded; (2) station list limited to stations open in 2011 (ORR station
  usage 2011-12 list); (3) check whether DfT's NPTDR (national timetable snapshots, October each year to about 2011) is still downloadable;
  (4) Internet Archive copies of old NaPTAN and BODS. All unverified until checked.
- `pytest -m data` full run after the bus rebuild: **11 passed**, 42 min 22 s, max RSS 1.6 GB.
- Backed up the 2026-12-12 E&W results to the scratchpad, then reran `src/main.py --countries eng_wales,scotland,northern_ireland`
  on the rebuilt bus feed (10 GB cap) to get totals that match the code and current data.
- Input check failed: `data/ni_raw/Look-up_Tables_0.xlsx` missing; the manual download was saved with a space in the name (`Look-up Tables_0.xlsx`). Copied to the no-space name (data/ only). data_sources.md says this file is not read by the NI calculation.

## Real-data totals, run 2026-12-18 (rebuilt bus feed, 88,107 bus stops; `main.py` 65 s because stages were cached, RSS 0.67 GB)

| Nation | Population | Census 2011 | Diff | Served | Served % | Earlier headline |
|---|---|---|---|---|---|---|
| England and Wales | 56,170,927 | 56,075,912 | +0.169 % | 39,162,634 | **69.72 %** | 70.05 % (2026-12-12) |
| Scotland | 5,299,900 | 5,295,403 | +0.085 % | 3,584,828 | **67.64 %** | 67.81 % |
| Northern Ireland | 1,814,297 | 1,810,863 | +0.190 % | 635,936 | **35.05 %** | 35.05 % |
| UK | 63,285,124 | 63,182,178 | +0.163 % | 43,383,398 | **68.55 %** | none |

- Nation populations sum to the UK total exactly. All within the 0.5 % tolerance at nation level.
- The E&W and Scotland figures fell 0.33 and 0.17 points against the 2026-12-12 numbers because the bus feed changed (see above), with no code change.
  NI uses Translink data, which did not change. README and ROADMAP still quote 70.05 % / 67.81 %: update after the review.
- Per-LA census check (`scripts/qa_checks.py --census`) not rerun: it needs a census reference CSV that is not in the repo, and the 36-LA
  tolerance question is already open in `docs/qa_report.md`.
- 2026-12-18: James approved the 2011-vintage tasks. Added TASK-24 (data vintage table + caveat in outputs) and TASK-R2 (research closer-to-2011 inputs), both M5, priority 17; TASK-21 now also blocked by them.

## GLM review runs
- Run 1 (2026-12-18, 8 files, 128 KB, timeout 1500 s): **timed out, no output**. A ping to `opencode/glm-5.3` answered in 8 s, so the model was up; the pack was too big.
- Run 2: tight pack (~60 KB: SDG_scotland, SDG_northern_ireland, transxchange, uk_table, brief, totals; no E&W/data_ingest diff), timeout 1200 s. Result below.
- Run 2 result: exit 0 but the reply was empty (only the `> build · glm-5.3` header, 62 KB pack, about 20 minutes). Two attempts, no review text.
  Per CLAUDE.md the gate is recorded as **review pending**; no Claude model was substituted.
- 2026-12-18, James asked for another well-rated, cost-effective Chinese model if GLM cannot cope. OpenCode Zen prices (per 1M in/out):
  kimi-k3.1-pro $2/$10 (1M ctx), qwen3.8-max $2/$6 (262k), deepseek-v4-pro $1.74/$3.48 (1M), minimax-m3 $0.30/$1.20 (512k, little coding evidence),
  glm-5.3 $0.56/$1.76. Web rankings (aimadetools, botmonster, akitaonrails, Sept 2026 roundups) put DeepSeek, Kimi, GLM and Qwen at the top for code;
  none benchmarks code review specifically. James vetoed running both (Kimi K3 is expensive). Chosen: qwen3.8-max, cheaper output than Kimi. Small test first (transxchange.py + brief, ~23 KB), then the rest if it returns text.

## Qwen3.8 Max (2026-12-18)
- Chosen over Kimi K3.1 Pro (output $10 vs $6 per 1M). Three runs: transxchange.py (2 min), Scotland+NI+UK table (2 min 53 s), shared diff (2 min 58 s). All returned text. Approx cost a few cents per run.
- Triage, probes and FIX-11 to FIX-15 are in `docs/reviews/M4.md`; raw output in `docs/reviews/M4_qwen_raw.md`.
- Probe scripts (scratchpad, not committed): ni_probe.py (NI XML structure and journeys per file), sc_probe.py (Scotland OA counts, duplicates, scale factors).
- Still open for James: force-push of `m4-start` (origin has the old commit 961a09e; local tag now at `m3-end` 37e85cf).
