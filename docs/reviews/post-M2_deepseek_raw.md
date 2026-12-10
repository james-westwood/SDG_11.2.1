
> build · deepseek-v4-pro

$ find /tmp/claude-1000/s/311567061793/scratchpad/adv-post-m2b -type f -not -path '*/.git/*' | sort
/tmp/claude-1000/s/311567061793/scratchpad/adv-post-m2b/BRIEF.md
/tmp/claude-1000/s/311567061793/scratchpad/adv-post-m2b/QA_REPORT_REAL.md
/tmp/claude-1000/s/311567061793/scratchpad/adv-post-m2b/src/qa_checks.py
/tmp/claude-1000/s/311567061793/scratchpad/adv-post-m2b/src/sdg_format.py
/tmp/claude-1000/s/311567061793/scratchpad/adv-post-m2b/src/SDG_train_timetable_excerpt.py
/tmp/claude-1000/s/311567061793/scratchpad/adv-post-m2b/src/station_locations.py
/tmp/claude-1000/s/311567061793/scratchpad/adv-post-m2b/src/uk_table.py

# 1. INDEPENDENT PLAN

Before any further feature work, I would do this, in order:

1. **Reconcile the population denominator.** Goal: make the QA "population vs reference" check compare against the *same source the method uses* (mid-2011 MYPE) or switch the method to the census. Why now: the QA is currently FAILing for 36 LAs (+2.5% Richmondshire) because results use mid-year estimates while the census file is the 2011 census — so the one external check is misfiring and no figure can be "released". Entry: `QA_REPORT_REAL.md` shows the FAIL. Exit: QA passes on a defensible tolerance against the correct reference, or the discrepancy is understood and documented as real. Effort ~3 h. Could fail if the method's denominator is genuinely inconsistent (some LAs MYPE, some census).

2. **Add an external benchmark for the indicator itself.** Goal: compare the served% (eventually frequency-filtered) against the ONS-published 11.2.1 for at least E&W/2011 and a handful of LAs. Why now: none of the current QA checks touch the actual published figure — see finding 1. Entry: served count/percent exist (they do). Exit: served% within tolerance of the published figure for the headline and ≥1 known LA. Effort ~2 h. Fails if ONS's denominator OR buffer assumption differs from this implementation.

3. **Add UK-table QA.** Goal: assert `UK == Σ nations` and `nation == Σ LAs` per breakdown, and that every breakdown category sums to the total row. Why now: the deliverable (`SDG_11.2.1_UK_2011.csv`) is currently validated by nothing (qa_checks is only run on the E&W file; it groups only by LA and would treat nation/UK rows as a pseudo-LA). Entry: uk_table output exists. Exit: a new check passes on all breakdowns incl. crosses. Effort ~3 h. Fails if a nation legitimately must not sum to total (non-additive breakdowns — none expected).

4. **Stop silently dropping stations.** Goal: log every dropped station (missing CrsRef, missing/out-of-range coords, dedup casualty) and assert the final count against an expected GB station count. Why now: a missing station silently undercounts served population, and the "2,629 stations" claim has no independent check. Entry: station_locations.py + timetable join. Exit: drop-count logged, count reconciles. Effort ~4 h. Fails if the expected count isn't knowable (then at least log the dropped codes).

5. **Resolve the 2011 network question.** Goal: decide whether current NaPTAN/MSN is an acceptable proxy for the 2011 station set, or source 2011-epoch inputs. Why now: a 2011 claim built from 2024 stations/timetable is not actually 2011. This is a decision, not code — see section 5.

DEFER/CUT: Scotland and NI (inputs missing; cannot be run). CUT: any further broad sub-national detail or new breakdowns; they multiply the reconciliation surface with no release value. DEFER the "release" verb until the frequency filter is applied — 98.07% is not the indicator.

# 2. ATTACK ON THE AUTHOR'S PLAN AND RESULTS

**Finding 1 — The QA cannot catch a wrong published figure. [MAJOR, HIGH, VERIFIED]**
Evidence: `run_checks` (qa_checks.py:167-175) contains only six checks. Three are pure internal tautologies over the same `Value` column: `check_served_unserved_sum` (130-141) and `check_percent_consistency` (144-156) verify that served/unserved/percent are *arithmetically consistent with each other*. `check_sex_sum` (111-122) is another internal identity. None references any external served figure. Failure scenario: a buffer radius is set to 400m (not 500m), or a station join silently drops 200 stations (finding 4). Served population falls ~1-2 percentage points. Every check passes: totals still match (denominator unchanged), male+female still sums, served+unserved still sums (both recomputed from the same wrong buffer), percent still matches counts. The number is wrong and the QA prints "Overall: PASS". Smallest fix: add one check comparing the frequency-filtered served% against the ONS-published E&W/2011 value (and drop `check_percent_consistency`'s claim of being a "sanity check" — it checks a restatement, not a result).

**Finding 2 — The census reference check is mis-referenced and the tolerance is arbitrary. [MAJOR, HIGH, VERIFIED]**
Evidence: BRIEF:17 states the verified population is "56,170,927 persons (mid-2011)". That is the ONS *mid-year estimate*. `check_population_totals` (qa_checks.py:69-97) compares against `census_pop` (the 2011 Census, ~56.08M), with `tolerance=0.005`. QA_REPORT_REAL.md:3 shows the systematic FAIL, and the errors are dominated by the difference between mid-year estimates and census counts, not by data bugs (Richmondshire +2.5%, Oxford -1.1% — classic MYPE-vs-census drift). Failure scenario: a real user clones the repo, runs QA, gets FAIL, and either (a) cannot tell whether their *indicator* is wrong, or (b) "fixes" the denominator to make the census check pass, silently changing the served% for thousands of OAs. The check is also doing real work (0.5% tolerance) but against the wrong yardstick, so it yields neither a clean pass nor actionable signal. Smallest fix: compare against the *same* population source the buffers' population-weighted centroids use, and justify/derive the tolerance rather than hardcoding 0.5%.

**Finding 3 — `uk_table` sums *every* non-percent measure as a count. [MAJOR, MEDIUM, VERIFIED from code]**
Evidence: `_count_totals` (uk_table.py:55) filters only `df["Unit Measure"] != PERCENT`; line 58 sums `"Value"` over that. Meanwhile `_template` (105) picks `counts["Unit Measure"].iloc[0]` as *the* measure to write. Failure scenario: any nation table carrying a second non-percent measure (a rate, a "per 100,000", a density, or a second unit) has it added into pop/served/unserved as though it were persons. Population inflates; the served% denominator is now persons+rate-units, silently wrong. This is a latent data-corruption bug, not an improbable one, because the filter's intent ("counts only") is not enforced. Smallest fix: filter `df["Unit Measure"] == template count measure` (or `.iloc[0]`) in `_count_totals`, or raise if more than one non-percent measure exists.

**Finding 4 — Cross-nation category labels are assumed aligned, with no reconciliation. [MAJOR, HIGH, INFERRED]**
Evidence: the UK aggregation blanks a breakdown only when a nation is *entirely absent* (`absent` → `uk[:] = np.nan`, uk_table.py:127-129, 136-137) or when it genuinely lacks the dimension (reindex → NaN → UK NaN, 133-135). It silently assumes Scotland/NI emit the *same category strings* as E&W for Sex/Age/Disability/Urban-Rural. There is no normalization and no assertion that a nation's per-category counts sum to its total row. The brief itself flags this as UNKNOWN (BRIEF:19-20). Failure scenario: Scotland emits `Sex == "Male"/"Female"` while E&W emits `"male"/"female"`. Both nations contribute non-NaN values, so the UK `Sex=Male` row sums E&W's "male" *and* Scotland's "Male" — two near-duplicate UK rows, each a partial population, each presented as a UK breakdown with no warning. The total ("") UK row would still be correct, so the headline survives but every sex/age/urban-rural disaggregation is wrong. Smallest fix: normalize breakdown strings in `_clean` (lower-case sex, canonical age/urban-rural), and add a reconciliation check that Σ(categories) == total per nation *before* summing to UK.

**Finding 5 — Stations are dropped silently in three independent places. [MAJOR, HIGH, VERIFIED]**
Evidence: (a) `parse_rail_refs` returns no row when `CrsRef` is empty (station_locations.py:62-64) — the station is then absent from the merge. (b) `SDG_train_timetable_excerpt.py:116` does `dropna(subset=['latitude','longitude'], how='any')` with no count or list of dropped stations. (c) the bounding-box filter (station_locations.py:31) silently removes any stop outside 49.8-60.9 N / -8.7-1.8 E. (d) `drop_duplicates(subset=['crs_code'])` (excerpt:100) runs *before* the coordinate join, so if the first occurrence of a CRS lacks coordinates it is kept-and-then-dropped even when a later duplicate has valid coords. Failure scenario: a cluster of OAs lies entirely within 1 km of exactly one rail station whose NaPTAN record has a blank CrsRef (or a slightly out-of-range coordinate). That OA's served flag flips to unserved with no trace. The "VERIFIED ... 2,629 stations" claim has no independent check against an expected count. Smallest fix: log the dropped station codes and counts, and assert the station set size against a known/derived expectation.

**Finding 6 — "2011" is built from current-era inputs, and "98.07% VERIFIED" is not the indicator. [MAJOR, MEDIUM, VERIFIED]**
Evidence: station coordinates come from the current NaPTAN stops CSV and rail XML; the timetable join uses the current MSN; both supply today's network. BRIEF:17 admits "no frequency filter yet", and the SDG methodology's 11.2.1 *requires* a service-frequency condition. Failure scenario: the headliner "98.07% served" is an upper bound that will fall materially once the frequency filter is added and once post-2011 stations are removed — but the brief positions it as "VERIFIED on real data" and "checked and released". A user citing the repo gets an over-count that is neither the indicator nor 2011-accurate. This is a method-flag (I am not redesigning), but it falsifies the "checked and released" claim. Smallest fix: mark the figure as *unfiltered upper bound*, and gate "release" on the frequency-filtered run.

**Finding 7 — The UK table itself is never QA'd. [MAJOR, MEDIUM, VERIFIED]**
Evidence: `qa_checks._la_rows` (52-66) groups only by `Local Authority` and does not exclude rows with blank LA; `main` (220-237) is pointed at the E&W results file (`--results`, DEFAULT EW at uk_table.py:28), not the UK table. If it *were* run on `SDG_11.2.1_UK_2011.csv`, nation-total and UK rows (Local Authority = "") would fold into one pseudo-LA `""` and corrupt every per-LA check. So the aggregation that produces the headline is validated by no test in the pack. Smallest fix: a `check_nation_uk_sums` that runs on the UK table with LA-level vs nation vs UK reconciliation.

**Finding 8 — `sdg_format` emits rows it cannot make machine-usable, and several metadata choices are unchecked. [MINOR, MEDIUM, VERIFIED]**
Evidence: no `GeoCode` column (docstring acknowledges this, sdg_format.py:6-7; `SDG_COLUMNS` at 38-40), so `Country`/`Local authority` are free text that cannot be joined to ONS geography; UK rows get a blank `Country` (69); `Series` ends "(%)" while `Units` is "Percentage (%)" (41-43), a double unit-encoding; `Observation status` is hardcoded "Normal value" (44, 75). None of these changes the number, but they make the released file un-checkable against geographic references and could misstate units downstream. Smallest fix: add GeoCode (from the OA→LA mapping already used upstream) and remove the "%" from either Series or Units.

I stopped at eight because the remaining cost is in already-covered territory: `_pct`'s 2-dp rounding is consistent with the 0.01 tolerance; `check_sex_sum`/`check_served_unserved_sum`'s exact-match label strings are covered by finding 1's "tautology" point for the E&W case. Tests and fixtures are NOT IN PACK (only the seven attached files exist), so I cannot judge whether the "unit-tested" fixtures mirror the implementation — which is itself a gap: there is no test in evidence for any of the cross-nation or drop-count behaviours above.

# 3. PRE-MORTEM

Two months later it failed. Most likely causes, earliest sign in week 1:

1. **The figure shipped and was quietly wrong** because no QA touched the indicator value. Earliest sign: someone edits the buffer radius and CI stays green — `qa_report.md` still "PASS".
2. **The census-vs-MYPE mismatch was never resolved**, so QA is permanently red and the repo ships with a known-failing check that newcomers "learn to ignore." Earliest sign: a PR adds "skip_population_check" flag or widens tolerance to paper over Richmondshire.
3. **Scotland/NI labels didn't match E&W**, and the UK disaggregations went out wrong while the headline looked fine. Earliest sign: first successful Scotland run produces a second, near-duplicate set of UK Sex rows with count mismatches against the total.
4. **Stations were undercounted**, and the served% drifted down with no one noticing, because station dropa was silent. Earliest sign: the "2,629 stations" log line varies run-to-run but nobody compares it to a reference.
5. **Release was attempted before the frequency filter**, so the headline (98.07%) was correct-as-an-upper-bound but wrong-as-the-indicator, and had to be retracted after publication. Earliest sign: the SDG file header/series text was finalised while CALCULATION still had the filter TODO.

# 4. TESTS THAT WOULD HAVE CAUGHT IT

1. **Served%-against-published (finding 1).** Input: E&W served% output (frequency-filtered) + ONS published 11.2.1 E&W 2011. Expected: `|computed - published| <= 0.5 pp`. Run: `python scripts/qa_checks.py --results ... --reference onsv11_2_1_2011.csv`. Flag: pc of existing `check_percent_consistency` is tautological — it compares a percent to the counts it was derived from; keep it but don't treat it as validating the indicator.
2. **Denominator source match (finding 2).** Input: the same population file the centroids use, not the census. Expected: all LAs within an *explainable* tolerance derived from data-source rounding, not a magic 0.5%. Run: swap `--census` for `--popref`. Flag: the current `--census` flag name encodes the wrong assumption.
3. **Multi-measure guard (finding 3).** Unit test: fixture UK/E&W table with two non-percent measures ("individual","density per sq km"). Expected: `_count_totals` raises or sums only "individual". Run: the existing synthetic-fixture runner (NOT IN PACK). Flag: existing `_count_totals` test, if any, presumably uses a one-measure fixture and would not catch this.
4. **Cross-nation label normalization (finding 4).** Unit test: E&W with `Sex="male"`, Scotland with `Sex="Male"`. Expected: combined table yields a single normalized Sex category OR the UK sex rows are blank, never two partial duplicates. Run: `test_combine_nations_label_alignment`.
5. **Station drop accounting (finding 5).** Input: a stops CSV where one RLY record has empty `CrsRef` and one has out-of-range coords. Expected: both dropped codes are logged and `len(out)` reconciles with an expected station count; assertion fails if the count doesn't match. Run: `test_build_station_locations_drops`.

Tests in the pack: none are IN PACK to inspect. The three internal-sum checks (sex-sum, served+unserved, percent-vs-counts) are weak by construction — they re-derive a number from the same `Value` column and cannot detect a wrong upstream number.

# 5. DECISIONS ONLY THE HUMAN CAN MAKE

1. **Which population denominator is correct for 2011 — mid-year estimate or census?** Recommend: whatever denominators ONS actually used for the published figure (else you will never match them). Cost of wrong: a systematic bias in every served% and a QA that either fails forever or lies to pass.
2. **Is current NaPTAN/MSN acceptable as "2011", or do you source 2011-epoch station and timetable data?** Recommend: 2011-epoch. Cost of wrong: an irreproducible, defensible-only-as-"approximate" 2011 figure; stations opened 2011-2024 wrongly included.
3. **Is the filterless 98.07% ever releasable, or is the release gated on the frequency filter?** Recommend: gate on the filter. Cost of wrong: publishing an over-count as the indicator, then retracting.
4. **Is a UK figure releasable without Scotland and NI?** Recommend: no (the code already correctly blanks UK rows when nations are absent — do not override). Cost of wrong: a partial UK sum presented as UK.
5. **Should the QA's census-vs-MYPE failure be fixed (source the right file) or documented-and-tolerated?** Recommend: fix the source, do not lower to tolerance to silence it. Cost of wrong: you hide a real discrepancy that may also corrupt served%.

# 6. WHAT WOULD CHANGE MY MIND

1. **Finding 1 (no served% benchmark):** if the computed frequency-filtered E&W served% already matches the ONS published figure within ~0.5 pp, this drops from a MAJOR correctness risk to a "nice-to-have instrumentation" gap.
2. **Finding 4 (label alignment):** if the Scotland/NI result writers are inspected and normalize to E&W's exact strings (or the E&W writer is seen to canonicalize), this downgrades to MINOR.
3. **Finding 3 (multi-measure sum):** if the E&W/Scotland/NI tables are confirmed to contain exactly one non-percent `Unit Measure` each (and a guard test is added), this becomes a latent-only, MINOR risk.

# 7. VERDICT

PROCEED WITH CHANGES — the aggregation maths is mostly sound and conservatively blanks whole-nation gaps, but neither `qa_checks.py` nor anything else currently checks the actual served-percentage or the UK table against an external reference, so a wrong headline figure would pass review clean.
