# QA report

`scripts/qa_checks.py` sanity-checks the results CSV. It exits non-zero if any check fails
and writes this page (`docs/qa_report.md` by default):

    python scripts/qa_checks.py --results data/data_output/SDG_11.2.1_results.csv --census PATH

`--census` is a CSV with columns `la`, `nation` and `census_pop`. `--tolerance` sets the
relative population tolerance (default 0.005, i.e. 0.5 %) and `--report` the output file.

## The checks

- **Population totals vs census:** each local authority's total population in the results is
  compared with the reference; it fails if the relative difference exceeds the tolerance.
  Nation totals are also tabulated.
- **Percentages in 0-100:** every percent row lies between 0 and 100.
- **Males + females = persons:** the sex breakdown sums to the total for each local authority.
- **No LA missing:** every local authority in the reference has a row in the results.
- **Served + unserved = total:** the served and unserved counts add up to the total population.
- **Served percent consistent with counts:** the served percentage matches served divided by
  total, within 0.01 percentage points.
- **Nation and UK totals sum their parts:** only for a UK table with a `Nation` column; nation rows
  equal the sum of their LA rows, UK rows the sum of the nations, and nation/UK percents match their counts.

Running it with the default `--report` overwrites this page, so keep the prose above if you regenerate the report.

The report also lists the ten local authorities with the highest and the lowest proportion served.

## Latest real England and Wales run

The reference was a census reference built from QS303 (usual residents). The results use ONS
mid-2011 population estimates, which are for mid-year, not census day. That is why 36 local
authorities exceed the 0.5 % tolerance (England and Wales as a whole differs by +0.17 %). Whether
the census or the mid-2011 estimates are the right reference, and what the tolerance should be,
is an open question. The report below is the unedited output of the run.

### SDG 11.2.1 QA report

Overall: FAIL (population tolerance 0.50%)

#### Checks

- Population totals vs census: FAIL (36)
- Percentages in 0-100: PASS
- Males + females = persons: PASS
- No LA missing: PASS
- Served + unserved = total: PASS
- Served percent consistent with counts: PASS

##### Population totals vs census

- Barking and Dagenham: results 187029 vs census 185911.0 (+0.601%)
- Cambridge: results 122725 vs census 123867.0 (-0.922%)
- Ceredigion: results 75293 vs census 75922.0 (-0.828%)
- City of London: results 7412 vs census 7375.0 (+0.502%)
- Corby: results 61607 vs census 61255.0 (+0.575%)
- East Cambridgeshire: results 84245 vs census 83818.0 (+0.509%)
- East Devon: results 133272 vs census 132457.0 (+0.615%)
- Eastleigh: results 125852 vs census 125199.0 (+0.522%)
- Exeter: results 117063 vs census 117773.0 (-0.603%)
- Hambleton: results 89602 vs census 89140.0 (+0.518%)
- Harrogate: results 158683 vs census 157869.0 (+0.516%)
- Harrow: results 240499 vs census 239056.0 (+0.604%)
- Hart: results 91662 vs census 91033.0 (+0.691%)
- Hillingdon: results 275499 vs census 273936.0 (+0.571%)
- Isles of Scilly: results 2224 vs census 2203.0 (+0.953%)
- Newham: results 310460 vs census 307984.0 (+0.804%)
- North Dorset: results 69002 vs census 68583.0 (+0.611%)
- North Kesteven: results 108518 vs census 107766.0 (+0.698%)
- Nottingham: results 303899 vs census 305680.0 (-0.583%)
- Oxford: results 150245 vs census 151906.0 (-1.093%)
- Redbridge: results 281395 vs census 278970.0 (+0.869%)
- Richmondshire: results 53287 vs census 51965.0 (+2.544%)
- Rushmoor: results 94354 vs census 93807.0 (+0.583%)
- Rutland: results 37581 vs census 37369.0 (+0.567%)
- South Cambridgeshire: results 149842 vs census 148755.0 (+0.731%)
- South Hams: results 83563 vs census 83140.0 (+0.509%)
- South Oxfordshire: results 134961 vs census 134257.0 (+0.524%)
- South Somerset: results 162113 vs census 161243.0 (+0.540%)
- Sutton: results 191123 vs census 190146.0 (+0.514%)
- Three Rivers: results 87921 vs census 87317.0 (+0.692%)
- Tower Hamlets: results 256012 vs census 254096.0 (+0.754%)
- Uttlesford: results 80032 vs census 79443.0 (+0.741%)
- Vale of White Horse: results 121891 vs census 120988.0 (+0.746%)
- Waltham Forest: results 259742 vs census 258249.0 (+0.578%)
- West Oxfordshire: results 105442 vs census 104779.0 (+0.633%)
- Wiltshire: results 474319 vs census 470981.0 (+0.709%)

#### Population by nation

| nation | results_pop | census_pop | diff_pct |
|---|---|---|---|
| England and Wales | 56,170,927 | 56,075,912 | +0.169 |

#### Highest proportion served (top 10 LAs)

| la | percent |
|---|---|
| Ashfield | 100.00 |
| Barking and Dagenham | 100.00 |
| Bedford | 100.00 |
| Blackpool | 100.00 |
| Blaenau Gwent | 100.00 |
| Brighton and Hove | 100.00 |
| Broxtowe | 100.00 |
| Cambridge | 100.00 |
| Camden | 100.00 |
| Cardiff | 100.00 |

#### Lowest proportion served (bottom 10 LAs)

| la | percent |
|---|---|
| Isles of Scilly | 0.00 |
| Powys | 79.02 |
| Ceredigion | 82.30 |
| Eden | 84.73 |
| Malvern Hills | 86.30 |
| South Lakeland | 86.85 |
| Torridge | 87.19 |
| Hambleton | 87.80 |
| Herefordshire, County of | 88.54 |
| Pembrokeshire | 88.63 |
