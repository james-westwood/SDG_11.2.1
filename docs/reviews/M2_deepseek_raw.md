
> build · deepseek-v4-pro

$ python3 -c "
import pandas as pd, numpy as np
# reproduce reshape_for_output for the TOTAL case
def reshape_for_output(df, id_col, local_auth, id_rename=None):
    df = df.T
    df = df.reset_index()
    df_renamed = df.rename(columns={'index': id_col})
    df = pd.melt(df_renamed, id_vars=id_col, value_vars=['Total','Served','Unserved','Percentage served','Percentage unserved'])
    if id_col == 'Total':
        extra_row = pd.DataFrame({'Total':['Total'],'variable':[''],'value':[df_renamed['All_pop'][0]]})
        df = pd.concat([extra_row, df])
    df = df.replace({'Total':''})
    df['Unit Measure'] = np.where(df.variable.str.contains('Percentage'),'percent','individual')
    df['Unit Multiplier'] = 'Units'
    df['Observation Status'] = 'Undefined'
    df['variable'] = df['variable'].replace({'Percentage served':'Served','Percentage unserved':'Unserved'})
    df.rename(columns={'variable':'Series'}, inplace=True)
    df.rename(columns={'value':'Value'}, inplace=True)
    df['Local Authority'] = local_auth
    df = df[[id_col,'Local Authority','Series','Observation Status','Unit Multiplier','Unit Measure','Value']]
    if id_rename:
        df.rename(columns={id_col:id_rename}, inplace=True)
    return df

totals = pd.DataFrame({'All_pop':[450],'Served':[300],'Unserved':[150],'Percentage served':['66.67'],'Percentage unserved':['33.33']})
totals = totals.T.rename(columns={0:'Total'})
out = reshape_for_output(totals, id_col='Total', local_auth='Alpha')
print(out.to_string())
"

Total Local Authority    Series Observation Status Unit Multiplier Unit Measure  Value
0                 Alpha                    Undefined           Units   individual    450
0                 Alpha    Served          Undefined           Units   individual    300
1                 Alpha  Unserved          Undefined           Units   individual    150
2                 Alpha    Served          Undefined           Units      percent  66.67
3                 Alpha  Unserved          Undefined           Units      percent  33.33

$ python3 -c "
import pandas as pd, numpy as np
# age_lst as likely config: single year ages 0..89 then '90+'
ages = [str(a) for a in range(90)] + ['90+']
print('len', len(ages))
def get_col_bins(col_nms):
    cols_start = col_nms[0::5]
    cols_fin = col_nms[4::5]
    col_bins = [(s,f) for s,f in zip(cols_start, cols_fin)]
    col_bins.append((cols_start[-1:]*2))
    return col_bins
bins = get_col_bins(ages)
print('num bins', len(bins))
print('last three bins', bins[-3:])
print('bin0', bins[0], 'bin17', bins[17])
# name f-string for last bin
print('last bin name', f'{bins[-1][0]}-{bins[-1][1]}')
"

len 91
num bins 19
last three bins [('80', '84'), ('85', '89'), ['90+', '90+']]
bin0 ('0', '4') bin17 ('85', '89')
last bin name 90+-90+

# 1. INDEPENDENT PLAN

Before leaning on the author's milestone framing, the aim is "a stranger clones this and produces 2011 figures, checked and released." That decomposes into *reproducibility*, *correctness*, and *release-readiness*. Here is the ordering I would use:

1. **Prove reproducibility on a clean checkout.** Why now: nothing else can be verified if a stranger can't get the inputs and run it. Entry: a documented, scripted acquisition path (`scripts/fetch_data.py` + `data_sources.md`) that works without a GCP bucket (the bucket is deleted). Exit/acceptance: `git clone` + one command reproduces the exact `REAL_DATA_TOTALS.md` numbers. Effort ~6h. Fails if input URLs are dead or auth is required. **Do not defer.** This is the single biggest "claimed but unproven" item.

2. **Add real-data reconciliation checks as a runnable artifact** (`scripts/verify.py` or a test): assert `males_pop+fem_pop == pop_count`, `sum(age bins) == pop_count`, `Urban+Rural == pop_count`, `disab_ltd_lot+disab_ltd_little+disab_not_ltd == QS303 "All categories"` per OA, and that Disabled+Non-disabled differs from `pop_count` by a *quantified* amount. Why now: the "Verified" claim covers totals only; every breakdown is unverified on real data. Exit: script prints explicit PASS/quantified delta per check. Effort ~3h. Fails if the caveat (census usual residents vs mid-2011) is larger than assumed at LA level.

3. **Diagnose Isles of Scilly 0%.** Why now: an inhabited LA with scheduled bus service reporting 0% is either a bug that may affect many LAs, or a headline figure that is indefensible on release. Entry: dump all NaPTAN records whose StopType/coords fall near E06000053 OAs, and the OA centroids; compute pairwise distances. Exit: a written cause. Effort ~3h. Fails only if the raw NaPTAN extract isn't available locally (blocked on step 1).

4. **Close the method open items into human decisions** (tram capacity TASK-R1, ferry/FER exclusion, 2011-pop-vs-2026-stops) as a short decision memo. Why now: these are flagged "don't redesign" but are currently *unresolved caveats*, and at least one (ferry) plausibly drives Scilly. Effort ~2h.

5. **Add join-integrity guards** (`validate="1:1"/"m:1"` on every OA join, a duplicate-OA11CD check on the centroid base, and a NaN-LAD guard with OA diagnostics). Why now: cheap insurance against a silently-duplicated OA in a future/updated input. Effort ~2h.

6. **Hand-recompute a "golden" handful of OAs/LAs** from raw CSVs to confirm the pipeline matches manual arithmetic (a genuine independent check, not a test that mirrors the code). Effort ~3h.

7. **Fix `main.py` stale-cache reuse** so reruns reflect rebuilt inputs (currently logged "Found, not yet fixed"). Effort ~1h.

8. **Pin dependency versions** (shapely's bulk `STRtree.query(dwithin=…)` needs shapely ≥2.0; `convertbng` 2.x renamed a module). Effort ~1h.

**DEFER:** Northern Ireland and Scotland paths (out of M2 scope), highly-serviced filtering (M3). **CUT:** nothing I can see, but the `load_stops` "highly serviced" path in `eng_wales_pre_process.py` is now dead weight for M2 output and should be separated out rather than maintained in the same file.

# 2. ATTACK ON THE AUTHOR'S PLAN AND RESULTS

## Finding 1 — Isles of Scilly 0% is unexplained and unblocked. (VERIFIED gap; INFERRED cause)
Evidence: `REAL_DATA_TOTALS.md:17` "Isles of Scilly at 0 % is unexplained (St Mary's has bus stops). Not yet investigated." and `BRIEF.md:24,27`.
Failure: a published table showing a genuinely inhabited county at 0.00% is either wrong (a bug that may also affect other LAs) or a headline figure no reviewer will accept. The served logic itself (`SDG_eng_wales.py:78-91`) is per-OA and CRS-correct, so the likely culprits are input-level, not the buffers.
Severity: **BLOCKER** for "figures good enough to publish." Confidence: HIGH that the fact is unresolved, MEDIUM on any single cause.
Smallest fix: a diagnostic dumping Scilly's NaPTAN stops + centroids + distances before any rerun; then either fix the data path or write a documented, defensible explanation. Do not release with "unexplained."

Most probable code-level explanation (INFERRED, LOW-MEDIUM confidence): `time_table_utils_excerpt.py:17-18` `stop_types` list contains no `"FER"` (ferry). The Isles of Scilly's inter-island and mainland links are heavily ferry-based; if its NaPTAN entries are predominantly `FER`, `filter_stops` drops them all and the island shows 0%. This is a *method* gap (don't redesign unilaterally), but it must be surfaced, not left as a mystery.

## Finding 2 — The disability breakdown's denominator sits on a different population base than every other row, and the tests *hide* it. (VERIFIED)
Evidence: `SDG_eng_wales.py:140-141` (`"Disabled": lot + little`, `"Non-disabled": disab_not_ltd`), `eng_wales_pre_process.py:229-253` (QS303 columns), and `REAL_DATA_TOTALS.md:8` (mid-2011 56,170,927 vs census usual residents 56,075,912, +0.17%).
Failure: QS303 counts *2011 census usual residents*; `pop_count`, `males_pop`, `fem_pop` and the age columns are *mid-2011 estimates*. So the disability breakdown's own "total" row (Disabled + Non-disabled) will land ~95k lower than the headline LA total nationwide, and by a variable amount per LA. The output CSV emits that total under the same blank `Series` value as the real total (`data_output.py:52-66`), so a stranger will see multiple, subtly different "Total" numbers for one LA and read it as a bug.
Severity: **MAJOR**.
Confidence: HIGH (both numbers are in the pack; the arithmetic is forced by the code).
Smallest fix: a documented, per-table note that the disability breakdown uses census usual residents (self-consistent numerator and denominator), NOT re-scaling; and make the fixture represent reality rather than papering over it (see Section 4).

## Finding 3 — "Verified" only covers totals; the `test_each_breakdown_sums_to_la_total` check is tautological on its own fixture. (VERIFIED)
Evidence: `tests/test_sdg_eng_wales.py:88` `assert sum(ages.values()) == m + f == lot + little + notl` *constructs* the invariant; `tests/test_sdg_eng_wales.py:254-260` then asserts it back; `BRIEF.md:21-23` admits breakdowns were checked only on synthetic fixtures.
Failure: the single most load-bearing real-world invariant — that each breakdown's parts sum to the LA population — is only ever proven true because the fixture forces `lot+little+not == pop_count`, which real QS303 data does *not* satisfy vs mid-2011 estimates. The test gives false confidence that disability reconciles with population.
Severity: **MAJOR** (it is a claim of correctness stronger than the evidence).
Confidence: HIGH.
Smallest fix: add a fixture OA where `lot+little+not != pop_count` and assert the code reports the disability total *from the disability columns*, not from `pop_count`; plus a real-data reconciliation script.

## Finding 4 — Joins have no many-to-one/one-to-one guards, and the fallback name-match can silently mis-assign. (VERIFIED absence of guards)
Evidence: `eng_wales_pre_process.py:315` `oa_lad = ew_oa_boundaries_df.drop_duplicates('OA11CD')`; `:316-322` fallback via `_norm_name` name match; `:325-327` `fillna`; merges at `:331,334,337,340` all `how='left'` with no `validate`; the centroid base at `:325` is a plain `merge` with no duplicate check; `existing_code_errors.md:43-46` lists this as "Found, not yet fixed."
Failure modes (concrete):
- A repeated `OA11CD` in RUC11, QS303, or the boundaries CSV silently duplicates an OA → doubled population for that LA, undetectable in `REAL_DATA_TOTALS.md` because today's data happens to be unique (181,408).
- If boundaries ever miss `LAD11CD` for an LA whose name differs only by punctuation (e.g. "King's Lynn and West Norfolk" vs "Kings Lynn…"), `_norm_name` (strip + collapse space + lower, no punctuation handling) fails → `_lad_fallback` NaN → OA falls into the `groupby("LAD11CD")` NaN group in `SDG_eng_wales.py:187` and emits a `Local Authority` = NaN row.
- A NaPtAN/QS303 name collision after normalization could turn the fallback merge `:319-323` one-to-many and multiply rows (no `validate`).
Severity: **MAJOR** (silent scope: population totals can be wrong with no error). Confidence: HIGH that the guards are absent; MEDIUM that it bites today.
Smallest fix: add `validate="1:1"` (or `m:1`) to each OA merge, assert unique `OA11CD` on the centroid base and each side, and abort on any NaN `LAD11CD` with the offending OA codes printed.

## Finding 5 — The output emits five blank-`Series` "Total" rows per LA, which can disagree. (VERIFIED)
Evidence: `SDG_eng_wales.py:148-156` calls `reshaped(...)` for Sex, Urban/Rural, Disability, and Age, each of which produces its own `Series`-blank total via `_summarise` → `reshape_for_output`; the disability total differs from the others (Finding 2); "blank total" is encoded by `data_output.py:52` `df.replace({"Total": ""})`.
Failure: a publisher or downstream consumer cannot tell which blank row is *the* population; several differ. For a "released" table this is a data-modeling ambiguity that will generate support tickets.
Severity: **MINOR** (math is not wrong, but presentation invites misinterpretation). Confidence: HIGH.
Smallest fix: distinguish the group total (e.g. a `Series` value of "Total" for the aggregate and a population-base column), or document unambiguously which total is authoritative.

## Finding 6 — `ferry` (`FER`) stops are silently excluded. (VERIFIED)
Evidence: `time_table_utils_excerpt.py:17-18` — `stop_types` is bus/rail/metro/tram only; no `FER`. A drop is not logged at the per-type level usefully, and `test_unmapped_stop_type_is_dropped_without_error` (`test_sdg_eng_wales.py:339-341`) enshrines "dropped without error" for `FER`.
Failure: ferry-dependent coastal/island LAs (and possibly Scilly) systematically understate access. This is a *method* decision being made silently in code.
Severity: **MAJOR** if it drives Scilly, otherwise **MINOR**. Confidence: LOW-MEDIUM (it is a hypothesis about a specific cause, but the exclusion itself is certain).
Smallest fix: flag to the user (do not redesign); if ferries are out of scope, document it and confirm Scilly is not a casualty.

## Finding 7 — CRS correctness is asserted nowhere in the pack. (INFERRED, NOT IN PACK)
Evidence: `config_excerpt.txt` does not show `default_crs`; buffers `high_cap_buffer: 1000`, `low_cap_buffer: 500` (`config_excerpt.txt:48-49`) are interpreted as metres only if CRS is a metric CRS. `eng_wales_pre_process.py:343-344` *assigns* `crs=config["default_crs"]` to the centroid frame without any `to_crs` reprojection or assertion; `load_centroids` (`:219-226`) trusts whatever CRS the shapefile carries.
Failure: if `default_crs` were 4326, "500"/"1000" become degrees and every figure is garbage with no error; if the centroid shapefile and stop Easting/Northing were in different CRS, the spatial join is silently wrong.
Severity: **MAJOR** if wrong, but likely fine given ONS/NaPTAN conventions. Confidence: LOW that it's wrong, HIGH that it is unverified.
Smallest fix: one explicit `assert ew_centroids.crs == "EPSG:27700"` and a config-level assertion that buffers given a non-27700 CRS raise rather than run.

## Finding 8 — Surviving silent-failure paths in the pipeline. (VERIFIED, already logged)
Evidence: `existing_code_errors.md:45-47` "Stale outputs reused by `main.py`: pre-processing is skipped whenever `ew_df.geojson` exists, even if the population workbook was rebuilt after it"; also `data_ingest.persistent_exists`/`get_stops_file` still do `os.chdir(CWD)` (`:39`), and the sleep-after-final-429 (`:40`).
Failure: the *stated aim* is a stranger who clones, changes nothing, and rebuilds the population workbook — they get a stale `ew_df.geojson` reused and silently stale figures. Directly undermines "released and checked."
Severity: **MAJOR** for reproducibility. Confidence: HIGH (evidence is the author's own log).
Smallest fix: record a hash/mtime of inputs and rebuild when the population workbook is newer; remove the `os.chdir`.

## Finding 9 — Age binning is silently order-dependent. (VERIFIED)
Evidence: `data_transform_excerpt.py:34-35` `cols_start = col_nms[0::5]`, `col_nms[4::5]`; `:69` `age_df.loc[:, bin[0]:bin[1]].sum(axis=1)` label-slices *in column order*. Correct only if `config['age_lst']` is exactly `'0'…'89','90+'` in numerical order — which is implicit, not asserted.
Failure: if `age_lst` were reordered (or a future year adds a "90,91,…,100+" block), the `.loc['0':'4']` slice and the 5-step sampling silently under/over-sum age bins; the age breakdown stops summing to population and no error is raised. `bin_pop_ages` has a `len(age_df.columns) > 91` branch (`:73-84`) that is never reached for E&W, so the E&W vs Scotland logic is untested in the reviewed milestone.
Severity: **MINOR** today (real run succeeded), **MAJOR** latent. Confidence: HIGH on the lack of assertion, MEDIUM on it biting.
Smallest fix: assert `age_lst == [str(0..89)] + ['90+']`, or derive bins from numeric order regardless of list order.

## Finding 10 — Missing urban/rural classification silently mis-bins. (VERIFIED)
Evidence: `eng_wales_pre_process.py:269-271` maps via `lambda x: "urban" if x in [...] else "rural"` — so a missing `RUC11CD` becomes "rural"; and `SDG_eng_wales.py:143` `pop_count.where(urb_rur_class=="rural", 0)` → a NaN `urb_rur_class` contributes to neither Urban nor Rural, so `Urban+Rural < pop_count` without warning.
Severity: **MINOR**. Confidence: HIGH on the code path, LOW on real-data presence (RUC11 cover is likely complete).
Smallest fix: assert no null `urb_rur_class` remain after the join.

## Finding 11 — A single missing OA in any side table crashes with an unhelpful `int(nan)`. (VERIFIED)
Evidence: `SDG_eng_wales.py:102` `int(la_pop[col].sum())`; a NaN in any age/disability column (from a left-join miss) makes `.sum()` NaN and `int(nan)` raise with no OA identifier.
Severity: **MINOR**. Confidence: HIGH.
Smallest fix: emit the offending `OA11CD`/LA and column on failure, or fail during preprocessing with a validation message.

## Finding 12 — NaPtAN stops with missing `Status` are treated as serving. (VERIFIED)
Evidence: `time_table_utils_excerpt.py:22-23` keeps `Status.isna()`; `test_sdg_eng_wales.py:333-336` enshrines it. An unset status is not necessarily "active."
Severity: **MINOR** (deliberate, but worth a documented assumption). Confidence: HIGH.
Smallest fix: a one-line caveat, or a count report of how many kept stops have null status.

## Finding 13 — "These tests are red" in the test docstring contradicts the "verified" claim; no CI/run evidence in the pack. (VERIFIED inconsistency)
Evidence: `tests/test_sdg_eng_wales.py:4` "(the module is currently module-level script code, so they are red)"; `BRIEF.md:22-24` claims unit tests verified. Also `import SDG_eng_wales as sdg` requires `src/` on `sys.path` (no `conftest.py` or packaging evidence in the pack).
Failure: it is not possible, from the pack, to confirm the tests actually run or pass; a stranger following the has-no-error path may not reproduce "verified."
Severity: **MINOR**. Confidence: HIGH.
Smallest fix: a `conftest.py`/`pyproject` and a CI or `make test` target with committed output.

I stopped at 13 because the remaining observations (e.g., `reshape_for_output`'s use of `df.replace({"Total": ""})` and the "Total" column being in both `id_vars` and `value_vars` at `data_output.py:37-50`) are obfuscation rather than math defects — I traced them and they produce correct totals, so they do not meet the "real issue" bar, only a maintainability one.

## Note on what is *correct* (no finding raised)
The core served logic is right: `_served_mask` (`SDG_eng_wales.py:78-91`) builds a spatial index per buffer distance and uses `dwithin` (inclusive, so a centroid on the edge is served, matching METHOD.md "inside or on the buffer"); stops are no longer clipped to the LA polygon (an OA is served by *any* stop's buffer regardless of the stop's LA); each OA is summarized once per LA because global `served` is computed before the per-LA groupby, so cross-LA double counting cannot occur. The capacity map (`time_table_utils_excerpt.py:44-54`) matches METHOD.md (bus low/500 m, rail/metro/tram high/1000 m). The `reshape_for_output` total path emits correct counts and percentages. Buffers are straight-line in a metric CRS, distances in metres. I found no error in these.

# 3. PRE-MORTEM

Two months later, this was abandoned or "released" but retracted. Five most likely causes and their earliest one-week warning signs:

1. **Scilly 0% was a real bug that invalidated more than Scilly.** Earliest sign this week: no one runs the "dump Scilly stops vs centroids" diagnostic; `REAL_DATA_TOTALS.md:17` still says "unexplained." It never gets promoted to a blocking task.
2. **The published disability column doesn't reconcile with the headline population and a data-literate reader notices.** Earliest sign: the real-data reconciliation script from Finding 3 is never written; the only green checks are the synthetic ones that assume `lot+little+not == pop_count`.
3. **A stranger cannot reproduce it.** Earliest sign: no clean-checkout run script/CI; the GCP bucket is gone and `main.py` silently reuses a stale `ew_df.geojson` (Finding 8), so "clone and run" fails or silently differs.
4. **A future/updated input (new QS303 or RUC11 release, or a rerun after a workbook rebuild) quietly duplicates or mis-assigns OAs.** Earliest sign: the `validate="1:1"` guards from Finding 4 are still in the "Found, not yet fixed" list at the end of the month.
5. **An unresolved method caveat (tram high-capacity, ferry exclusion, 2011-pop-vs-2026-stops) surfaces post-hoc and blocks sign-off.** Earliest sign: TASK-R1 and Finding 6 remain as conversation threads, never converted into a signed decision with the numeric impact stated.

# 4. TESTS THAT WOULD HAVE CAUGHT IT

1. **Scilly / ferry exclusion.** Test: ingest real NaPtAN, assert `filter_stops` retains at least one stop within 1 km of every *inhabited* E&W LA centroid, or failing that, print the LA name and the StopTypes it dropped. Expected: `E06000053` — if not served, the test fails with the offending StopType (likely `FER`) so the method question is surfaced instead of a mystery. Run: `pytest -k inhabited_la_served` against real stops.
2. **Disability base, not tautology.** Test fixture: add an OA where `lot(5)+little(5)+not(90)=100` but `pop_count=98` (mid-2011 ≠ census). Expected: the Disability "Disabled" total = 10 and "Non-disabled" = 90 (from QS303), *not* forced to `pop_count`; and an assertion that `Disabled + Non-disabled == 100` while `Disabled + Non-disabled != pop_count`. This would have exposed Finding 2 immediately. Run: a new `test_disability_uses_qs303_base`.
3. **Join integrity.** Tests: (a) append a duplicate `OA11CD` to the RUC11 and QS303 inputs and assert the build raises (`validate="1:1"`/explicit dup check), not silently doubles; (b) drop `LAD11CD` for one OA in the boundaries CSV whose name has an apostrophe and assert the fallback either resolves or aborts loudly; (c) assert no NaN `LAD11CD` group survives `calculate`. Run: unit tests on `eng_wales_pre_process._build_parts` with tiny fixtures.
4. **Age reverse-order defense.** Test: pass an `age_lst` that is list-reversed and assert either a raise or identical bin totals to the sorted list. Expected: identical totals (bins should be order-independent) — today it would silently produce different totals, exposing Finding 9. Run: a unit test on `get_col_bins`/`bin_pop_ages`.
5. **Real-data reconciliation as CI.** A `scripts/verify.py` asserting on the *real* workbook: `males_pop+fem_pop == pop_count`, `sum(age bins) == pop_count`, `Urban+Rural == pop_count`, `disab_ltd_lot+little+not_ltd == QS303 "All categories"`, and reporting the quantified `pop_count - (Disabled+Non-disabled)` delta per LA. Expected: the first three equal exactly; the last nonzero by a *reported* amount. Run: one command listed in README; exit nonzero on any unexplained mismatch.

Flagged weak/tautological tests in the pack: `test_each_breakdown_sums_to_la_total` (mirrors its own fixture invariant), `test_oa_near_two_stops_counted_once` (its `<= 100.0` assertion is too weak to catch double-counting) and `test_unmapped_stop_type_is_dropped_without_error` (asserts the exact behavior — silent `FER` drop — that is a method problem).

# 5. DECISIONS ONLY THE HUMAN CAN MAKE

1. **Treat NaPtAN tram platforms/entrances (PLT/TMU/MET) as high capacity?** Recommend: keep high (matches METHOD.md) but state the numeric impact; cost of wrong = material overstatement of access near tram stops (1000 m vs 500 m).
2. **Disability breakdown population base.** Recommend: report on census usual residents (QS303), self-consistent, with an explicit note that it differs from the mid-2011 headline total; do *not* rescale (invented precision). Cost of wrong = confusing/inconsistent published totals or silently-fabricated estimates.
3. **Include ferries (`FER`) as public transport?** Recommend: investigate Scilly first; if ferries are the cause, include them (or explicitly document exclusion). Cost of wrong = a defenseless 0% for island/coastal LAs.
4. **Hold M2 for Scilly and real-data reconciliation, or ship?** Recommend: hold until Scilly is explained and reconciliation checks are green, given the stated publication aim. Cost of wrong = publishing a figure known to be unexplained.
5. **Acceptance bar for "released."** Recommend: clean-checkout reproduction + real reconciliation green + Scilly resolved + decision memo signed. Cost of wrong = retraction.

# 6. WHAT WOULD CHANGE MY MIND

1. **On the reconciliation findings (F2/F3):** if a real-data run shows `males+females`, `sum(ages)`, and `Urban+Rural` all exactly equal `pop_count`, and Disabled+Non-disabled diverges from `pop_count` by <0.5% at *every* LA with that divergence fully documented, I'd downgrade MAJOR→MINOR (it becomes a documented caveat, not a hidden inconsistency).
2. **On Scilly (F1):** if the diagnostic shows Scilly genuinely has no bus/rail/metro/tram NaPtAN stops (ferry-only and unregistered), and the ferry-exclusion decision is signed, I'd downgrade BLOCKER→a documented caveat (but it must still be documented, not "unexplained").
3. **On CRS (F7):** if `config.yaml` confirms `default_crs: 27700` and the centroid shapefile/NaPtAN provenance asserts 27700 with a one-line in-code assertion, I'd drop the finding entirely.

# 7. VERDICT

**PROCEED WITH CHANGES** — the served buffer/capacity logic is mathematically correct and well unit-tested, but the release bar is not met: the breakdowns are "verified" only against a fixture that presupposes the very reconcilability real data lacks, and an inhabited LA reports 0% with no investigation, so the "checked and released" claim is currently stronger than the evidence.
