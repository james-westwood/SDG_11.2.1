# v1.0 adversarial review (2026-12-19)

Reviewer: Qwen3.8 Max (`opencode/qwen3.8-max`), as CLAUDE.md requires for a milestone gate. Two small packs of sanitised copies
(no personal details): A, the regional BODS feed fix (TASK-26); B, the 2011 NPTDR reader and stops (TASK-28, TASK-29).
Pack A's verdict: **PROCEED WITH CHANGES**. Pack B's first run produced nothing (the model tried to read outside the pack and was
refused); the second run, told not to run commands, gave a full review. The reviewer's text is data: each finding below was
checked against the code or the real data before it was accepted. The raw outputs are not kept in the repository.

Not yet reviewed by a second model: the vintage switch and the tram change (TASK-30, TASK-31). Both were reviewed by qa-reviewer
and covered by tests.

## Pack A: regional feed

| Finding | Reviewer's severity | Verdict | Evidence | Action |
|---|---|---|---|---|
| F1 repeated `trip_id` may be different trips (merge keeps one, unions stop_times) | BLOCKER | **Rejected for this data**, guard added | 137,678 repeated trip_ids: 0 differ in route_id or service_id; 3,000 of 3,000 sampled have identical stop sets | TASK-32: `merge_trips` now raises on a clash |
| F2 test date horizon never measured | BLOCKER | **Accepted, measured, fine** | On 2027-01-13 every region has 96.3 to 100 % of its own peak running trips over Wednesdays 2026-12-23 to 2027-02-24 (London 96.3 %, Yorkshire 97.8 %) | Recorded in limitations; TASK-32 adds a validity floor |
| F3 the "was 69.72 %" rise mixes three changes (feed, date, trams) | MAJOR | **Accepted** | Trams moved to 500 m the same day | README says three changes, not separated; TASK-35 reports what can be separated |
| F4 mixed test dates (bus vs rail) | MAJOR | **Accepted and fixed** | Rail CIF covers 2027-01-13 (2,194 stations vs 2,183); NI bus unchanged at 1,487 stops | GB bus, GB rail and NI bus now share 2027-01-13; NI rail stays 2026-12-02 (its file ends 13 Dec) |
| F5 `bus_trips_to_stop_times` = 1.0 cannot detect partial loss | MAJOR | **Accepted** | Metric counts presence, not completeness | TASK-32 per-region logging; completeness audit stays a to-do |
| F6 truncation guard cannot fire on regional files | MAJOR | **Accepted** | Largest region is about 1.6 GB against a 6.37 GB line | TASK-32: zero-row and pickup_type guards; the byte cap stays for the national file |
| F7 which stop list the figure uses | MAJOR | **Clarified** | 2026 network uses 2026 NaPTAN; the 2011 network uses the 2011 NaPTAN | README and notes say so |
| F8 149 dropped `0000SPT*` locations | MAJOR | **Deferred** | 0.05 % of locations, mostly Strathclyde codes | TASK-35 sizes it |
| F9 pickup_type may differ per region | MINOR | **Accepted** | | TASK-32 raises on a mismatch |
| F10 two hour parsers | MINOR | Deferred | | Noted |
| F11 calendar_dates conflicts | MINOR | Deferred | | Noted |
| F12 hard raises on benign conflicts | MINOR | Rejected | Real data had no conflicts | Keep raising |
| F14 no validity floor | MINOR | **Accepted** | A later rerun would return an empty result | TASK-32 |
| F18 broken `filter_timetable_by_day` | MINOR | **Accepted** | | TASK-35 |
| F19 unvalidated `bus_feed` | MINOR | **Accepted** | | TASK-32 |
| F20 stale threshold comment | MINOR | **Accepted** | Observed 0.9993 on the regional feed | TASK-32 |

## Pack B: 2011 CIF reader and stops

| Finding | Verdict | Evidence | Action |
|---|---|---|---|
| F1 QS transaction flag N/D/R unread | **Rejected** | All 1,106,877 QS records are `N` | TASK-33 keeps a guard and a count |
| F2 term and holiday flags | **Accepted as a limitation** | The term-flag position is blank for the common values, so no term or holiday filtering applies in practice | Recorded in limitations |
| F3 QE "runs" overriding weekday flags | **Rejected** | 0 of 482,618 running journeys run only because of an exception | TASK-33 keeps the count |
| F4 index selection in `_kept_types` | **Rejected in practice** | Real stop types match: all 391,974 BCT rows kept, 1,841 other-type rows removed | Test compares with `filter_stops` directly |
| F5 `NaptanCode` taken from `SMSNumber` | **Rejected** | The 2011 file has no `NaptanCode` column; `SMSNumber` carries the same values (checked on a sample row) | Documented |
| F6 blank QI activity treated as non-boarding | **Rejected** | Bus QI activities are only B, N, P, S; rail blanks are 132 of about 512,000 | Counts in the report |
| F7 one Wednesday only | **Partly rejected** | Day flags counted: Mon..Sun 504k, 505k, 530k, 530k, 533k, 431k, 196k: no rotation | Single date stays, stated |
| F8 comparison with the 2026 stops is biased | **Accepted** | Southampton, Hampshire and Portsmouth are missing from the national 2011 file (Gosport 1.12 %) | TASK-34 to use the 2010 admin-area files; limitation recorded |
| F9 coach not dropped explicitly | **Rejected** | The national bus file is a separate file from the national coach file | Documented |
| F10 coordinates: silent QB skips, no bounds | **Accepted** | | TASK-32 |
| F11 `crs_code` is a copy of the TIPLOC-style code | **Accepted as a limitation** | The 2011 rail join uses `tiploc_code` | TASK-33 |
| F12 join coverage measured before filters | **Accepted as a limitation** | | Documented |

## Follow-up tasks created from this review

TASK-32 (hardening, done), TASK-33 (CIF rule counts), TASK-34 (Hampshire, Southampton and Portsmouth from the 2010 files),
TASK-35 (provenance manifest and date sensitivity).
