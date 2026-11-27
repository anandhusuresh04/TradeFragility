# TradeFragility — Phase 02E / Notebook 02, pilot contract N02-P1

**Trade Concentration and Partner Exposure (1995–2024)** — pilot engine only.
The scientific blueprint is approved; the four-year pilot is authorized for deliberate local execution.
No final notebook or historical-processing mode is implemented. No new dependencies.
Notebook 01 N01-R1 and all accepted evidence remain immutable.

## Source and execution boundaries

The only executable raw-year population is **1999, 2000, 2023, 2024**, in that order.
The accepted Phase 02C counts are 5,994,574; 7,272,709; 11,194,668; 10,580,049
(35,042,000 rows in total). These are input benchmarks, not pilot results.
All 30 ZIP members are inventoried; only four members are read for production and for
selected reference extraction. The 2022 endpoint comparison uses already accepted Phase 02D
pair-year totals, not a raw 2022 read. No WDI observations or quantity eligibility filters are used.
Raw archive and extracted reference files are verified against the frozen snapshot manifest.
The manifest is linked to accepted Phase 02B, 02C, 02D and Notebook 01 runs:

- `02b-a7d74ccbd56b` — Phase 02B, corrected quality audit;
- `02c-b3966815882a` — Phase 02C full historical coverage;
- `02d-a766aec8645c` — Phase 02D 2010–2024 integration;
- `02e-n01-342c2dd44f30` — accepted Notebook 01 N01-R1.

Preflight verifies the exact run folder names, hashes/sizes, lineage, annual population,
zero accepted duplicate excess and native monetary unit. The raw snapshot is rehashed via
existing `select_snapshot` and `verify_folder`. The WDI snapshot metadata is checked for
lineage, but WDI source files are not read or used in concentration.

## Implementation decision: annual compact arrays, grouped sorting

A simpler deterministic grouped reduction replaces the proposed continuously updated dense
market sufficient-statistic arrays. A single annual member is parsed in bounded chunks into
three preallocated int32 index arrays (exporter/importer/product) and a float64 value array.
The exact accepted annual row count is the allocation ceiling, and short or excess input is
rejected. Original string identifiers are mapped reversibly using lexical order; unknown,
blank, nonmatching-year and self-pair identifiers fail. Leading zeros and lexical product
codes are preserved; no harmonization occurs.

A bitset over the joint `(exporter, importer, product)` identifier universe, reset per year,
checks exact uniqueness even if input order changes. The bit index is `(i*E+j)*K+k`.
Each chunk checks its own unique key count and all previously set bits before setting them
using bitwise-OR-at. This detects repeated rows in the current ingestion, not just changes
to the manifest. Counts are reconciled independently after aggregation. No duplicate repair.

Product market groups use lexicographic sort `(market key, -value, partner index)` followed by
numeric grouped reductions. With the exact unique raw-key prerequisite, the count of rows in
one market equals its distinct observed partners. Squared contributions are valid at this grain.
The top three are the first up to three **distinct partner** contributions after sorting;
equal amounts remain distinct contributions. The maximum-value tie count and the smallest
lexical source code among the leaders are stored. Chunk boundaries do not truncate top-three
selection because reduction occurs over the annual array. Sorting is deterministic under
row-order changes. Aggregate entity concentration first sums all product contributions for
an exact directed pair, sorted by original product index, and only then squares pair values.
No aggregate HHI is computed from squared original product rows.

The pilot compares the grouped reducer to an independent scalar dictionary/reference reducer
on an evenly spaced bounded sample (up to 300,000 records) in 1999 and 2024. The actual parser
is exercised at 25,000, 100,000, 250,000 and 137 row boundaries with controlled reordering.
These sample timings do not establish full-year performance. This intentionally does **not**
implement a second optimized dense engine merely to benchmark it. If actual laptop resource
measurements make annual sorting unsuitable, reconsider dense accumulation after pilot review.

For partner restrictions, filtered positive contributions are reduced directly. No subtraction
of dominant values (which could cause cancellation or require missing fourth-ranked partners).
No full historical bilateral-product copy is written. Temporary annual arrays are released.

## Numerical contract

For positive partner values `v`, store `M=sum(v)`, `Q=sum(v*v)`, `N`, `top1`, `top3`,
dominant representative, tie count, and `HHI=Q/M²`. Derive `CR1=top1/M`,
`CR3=top3/M`, `effective_partner_count=1/HHI` at full precision. HHI is 0–1.
Monetary unit is **thousands of current USD**; Q uses squared native units. Divide native
amounts by 1e6 for USD billions, 1e9 for USD trillions. Do not add import and export totals.
Market absence is no record, not HHI=0. A restricted market with no remaining partners is
absent and counted through the difference in population coverage. All positive source values
are included regardless of quantity, trade size, historical identifier or WDI eligibility.

Float64 is used throughout. Nonfinite, nonpositive values, overflow and subnormal/underflow
squared contributions or squared totals are rejected rather than silently normalized. The
actual accepted source is expected to be far inside these ranges; this remains to be checked
on the local pilot. No clipping of HHI. Tests include invalid values, extreme squares and
aggregate-before-square, and each written market is checked for mathematical bounds, count
integrality, `Q/M²`, top-share ordering, leading-tie constraints and effective count bounds.

Tolerance classes (not adjustable at CLI):

- counts, identifier keys, source-exact product ties: exact;
- direct money comparisons: `max(1e-8 native, 1e-12*max(abs(a),abs(b)))`;
- squared-value reference comparison: `max(1e-16 native², 1e-12*max(abs(a),abs(b)))`;
- accepted upstream money: existing Phase 02C `math.isclose` convention (abs 1e-6,
  rel 1e-9); maximum actual residuals and aggregate actual/reference totals exported;
- HHI, top shares, decomposition residual: abs 1e-12; effective count comparison
  rel 1e-10 and abs 1e-12;
- readback comparisons use full-precision float round-trip and strict 1e-12 relative/absolute
  numeric equality; no rounding for analysis.

At aggregate pair grain, deterministic product order gives reproducible summation. A leading
runner-up within internal money tolerance is flagged `near_leading_tie`; an independent scalar
reference may have a numerically ambiguous representative/tie count there. Such cases cannot
support unique-to-unique dominant-identity claims without a separate precision investigation.
At product grain ties refer to exact parsed float64 value equality, not a tolerance cluster.

## Population scope registry

| Scope | Focal market restriction | Partner restriction | Storage |
|---|---|---|---|
| full | none | none | all pilot years, both directions |
| persistent_products | 4,615 retrospective product codes | none | market filter; separate pair totals for consistent aggregate HHI |
| persistent_focal_entities | 207 retrospective codes in both roles | none | market filter |
| persistent_both_endpoints | same 207 focal codes | partners in same 207 | separate filtered market partition each year |
| uae_focal_entities | original code 784 | none | market filter |
| non_uae_focal_entities | focal is not 784 | none | market filter (UAE partners retained) |
| neither_endpoint_uae | focal is not 784 | partner is not 784 | separate 2023/2024 market partitions |
| either-endpoint UAE | directed pair union | not a general market-concentration population | endpoint monetary and pair diagnostic |

Persistent sets are independently reconstructed from the accepted 30-year geographic/product
presence evidence and reconciled against code history, not redefined on four years.
Original reported geographic codes are not equivalent to consistently defined sovereign countries;
persistent product codes are not proof of historical semantic equivalence. All restrictions are
retrospective, not forecasting populations. The full population always remains the baseline.
Aggregate-versus-product gap uses exactly matched entity/direction/product/partner population;
for persistent products, pairs are separately summed over those same products. HHI gap must be
nonnegative within tolerance. Market-only focal scopes can filter full entity summaries instead
of duplicating them. The restricted/full market monetary ratio is available from a one-to-one
join of original entity/product keys; fully removed markets are counted, not assigned zero HHI.

Historical comparisons are explicitly 1999→2000 and 2023→2024, not 2000→2023. For each direction
and supported scope, shared keys are intersection; entered/exited keys are set differences.
Report shared counts and value coverage in both years; value of entry/exit is calculated from
explicit disjoint sets. Standardized weights are the mean of earlier and later monetary weights
normalized within the shared market population. The matched weighted HHI change is exactly
`W + C` where `W=sum((wa+wb)/2 * (Hb-Ha))` and `C=sum((Ha+Hb)/2 * (wb-wa))`.
The full change is `(matched_a-full_a) + W + C + (full_b-matched_b)`; no HHI assigned to absent
markets. Empty intersections produce undefined matched statistics. Accounting, not causation.

## Output schema and physical formats

Published run: `artifacts/exploration/02e-n02-pilot-<run-id>/`. A hidden temporary directory
is used until the full verifier passes; failed or interrupted runs are never published as
successful. A successful manifest is created only for staged completed evidence, verified
before directory publication. Existing accepted outputs are never overwritten.

The year/direction/scope are encoded in market partition filenames, not redundantly stored in
every row. All code columns are strings (including source product code); counts are integers,
monetary and concentration fields float64; fractions are 0–1. Blank numeric summary fields are
undefined, not zeros. Gzip CSV is the pilot's transparent physical reference format; actual
1999 and 2024 import-full tables are benchmarked against typed compressed NPZ. Both are read back
and compared, temporary benchmark files removed. No permanent duplicate format. Final historical
format decision requires measured pilot review; Parquet engine installation is not required.

| Evidence | Key/grain | Fields and consumption |
|---|---|---|
| `markets/{year}_{direction}_{scope}.csv.gz` | partition + entity_code, product_code | market_value, partner_value_sq_sum, partner_count, top1_value, top3_value, dominant_partner_code, dominant_tie_count, hhi. Core product/size/history/identity analyses. 20 partitions. |
| `pair_totals/{year}_{scope}.csv.gz` | partition + exporter_code, importer_code | record_count, trade_value; full and persistent_products, 8 partitions. Aggregate HHI, pair validation and historical extension. |
| `entity_concentration.csv` | year, direction, scope, entity_code | aggregate_hhi, trade_value, partner_value_sq_sum, partner_count, top1_value, top3_value, dominant_partner_code, dominant_tie_count, near_leading_tie, observed_product_markets, product_market_value, weighted_product_hhi, aggregation_gap. |
| `annual_reconciliation.csv` | year, scope, check | key count, actual/reference count and value, max absolute and relative monetary residual, abs/rel tolerance, status. Full annual/geo/product/paired comparisons, restricted pair and directional product checks. |
| `population_coverage.csv` | year, direction, scope | market/partner restriction text; full/retained/removed market counts; full/retained source counts and values; retained monetary fraction; unweighted and value-weighted HHI. |
| `historical_comparisons.csv` | year_from, year_to, direction, scope | counts (full, shared, entered, exited); shared/entered/exited monetary values, shared coverage; weighted full/matched HHI; W, C and population bridge components, residual. |
| `endpoint_annual.csv` | year, scope | pairs, rows, value_native; 2022 derived comparator and 2023–24 freshly generated pair totals. |
| `endpoint_transitions.csv` | from_year, to_year, scope | previous/current/shared/entered/exited pairs; previous/current/exited rows; previous/current/shared-change/entered/exited/net values, retention. Reconciles against accepted N01-R1. |
| `references/{year}_vectors.csv.gz` | year, direction, scope, entity_code, product_code, partner_code, source_product_code | complete original partner contributions for deterministic validation targets, not full raw copy; `product_code='*'` denotes selected aggregate focal entity. `partner_value` native; aggregate source rows grouped independently before squaring. |
| `references/{year}_checks.csv` | year, direction, scope, entity_code, product_code | independent monetary/Q/top-value/HHI/CR1/CR3/effective-count residuals, identity qualification and status. |
| `algorithm_benchmark.csv` | year, algorithm | rows, measured seconds, status; bounded sample, not pilot runtime forecast. |
| `storage_benchmark.csv` | year, format | rows, actual bytes, write/read seconds, status. |
| `resources.csv` | year | source rows, actual per-scope directional market counts, reference counts, elapsed/source read/aggregation/serialization/reference/benchmark/readback-reconciliation seconds, sampled RSS and staging bytes, final year bytes. |
| `summary.json` | run | source/upstream/audit manifests, year inventory/member size/CRC, versions, algorithm, scopes, tolerance classes, persistence sets, resource start and shared validation time/peak, limitations, internal status. |
| `manifest.json` | relative path | SHA-256 and byte sizes, excluding self. |

No full supplier history is claimed from top-partner summaries. Targeted independent validation
vectors include largest/smallest market, highest/lowest concentration, largest/smallest partner
count, ordinary midpoint, actual ties if present, two-partner, leading-zero/legacy product,
UAE and historical code examples if present. For each full direction an aggregate entity with
1,000–20,000 records is preferred (fallback smallest); this bounds retained reference rows.
For real later research case studies, select actual meaningful markets after historical acceptance
and re-read only required annual members to obtain full partner vectors, not merely top shares.
That additional research extraction is not implemented here.

## Acceptance and measurement

The verifier recomputes small summaries from full market/pair partitions, validates all market
bounds, key uniqueness, annual record and money conservation separately by direction, each
geographic/product marginal, exact 2023–24 directed pairs versus Phase 02D, cross-direction
product totals for full and restricted scopes, restricted/full market joins and matching pair
marginals. It checks the expected deterministic reference inventory and reconstructs reference
metrics from saved original-row vectors using scalar grouped sums and normalized shares. The
source extraction independently rereads the four authorized annual members, verifies counts
and saves only selected contributions. Reconciliation with accepted N01 endpoint evidence is
separate from market concentration. It verifies all artifact hashes and partition inventories.
A hash alone cannot detect every scientifically wrong but rehashed market statistic; selected
independent source references and cross-grain reconciliation reduce that risk. Verifier does not
re-read or rehash raw source on each invocation; the generation preflight does. Full independent
source-level market verification would require another exhaustive computation and is not claimed.

Operational guardrails: require >=8 GiB free on artifact volume and >=3 GiB available RAM at
preflight/chunk/scope checkpoints. These are conservative stop conditions, not proof of maximum
safe memory or a hard memory cap. Annual compact array payload is 20 bytes/source row
(~224 MB for 2023) plus ~36 MB uniqueness bitmap for reference universe 238 × 238 × 5,022.
Sort buffers, restricted copies, Pandas tables, readback, runtime and reference extraction are
additional. Actual sampled process RSS and stage disk bytes are measured every 0.5 seconds;
short-lived peaks can be missed. Final verification time is printed separately in terminal;
shared verification telemetry is recorded in summary. The pilot retains both directions and
only necessary restricted partitions. Actual output cardinality, compression, runtime and
full-history forecast are unknown until local execution. No synthetic telemetry is a real pilot
measurement. No installation of new software or creation of another source dataset.

A complete verified pilot returns `PILOT_COMPLETE_REVIEW_REQUIRED` and scientific readiness
`NOT_ESTABLISHED`. Independent acceptance is not automatic. No full historical run is possible
with this script. Any source, invariant, conservation, readback or reference failure stops
publication. Resource suitability and storage choice require separate measured review.

Development verification (Linux, Python 3.13.5, NumPy 2.3.5, Pandas 2.2.3, psutil 7.2.2,
pytest 9.0.2): 101 prior tests and 34 added concentration tests, 135 total passed.
A synthetic four-year end-to-end fixture exercised writing, verification and rehashed invalid
HHI rejection. Accepted upstream archives 02B/02C/02D/N01 were inspected and 36 registered
files verified; accepted endpoint pair summaries were re-reconciled. Real multi-GB archive
unavailable in development environment; no real BACI pilot, Windows performance or output
cardinality measured. The local pilot is the next required verification gate.

## Windows instructions (PowerShell)

Download `TradeFragility_Phase02E_Notebook02_Pilot.zip` to the existing `_downloads` directory.
Extract into the project root; only four new files, no overwrite required. Use the existing
project interpreter. Keep all temporary and artifact data on E via staging in the project.

```powershell
Set-Location "E:\DataAnalytics\Projects\TradeFragility"
Expand-Archive -LiteralPath "E:\DataAnalytics\Projects\_downloads\TradeFragility_Phase02E_Notebook02_Pilot.zip" -DestinationPath "."
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pip show numpy pandas psutil
.\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed; do not run pilot" }
```

Only after passing tests, select accepted runs and execute the explicitly authorized years:

```powershell
$coverage = Get-Item -LiteralPath ".\artifacts\exploration\02c-b3966815882a"
$integration = Get-Item -LiteralPath ".\artifacts\exploration\02d-a766aec8645c"
$notebook01 = Get-Item -LiteralPath ".\artifacts\exploration\02e-n01-342c2dd44f30"
$before = @(Get-ChildItem .\artifacts\exploration -Directory -Filter "02e-n02-pilot-*" | Select-Object -ExpandProperty Name)
.\.venv\Scripts\python.exe scripts/analyze_concentration.py `
    --pilot --years 1999 2000 2023 2024 `
    --coverage-run $coverage.FullName `
    --integration-run $integration.FullName `
    --notebook01-run $notebook01.FullName
if ($LASTEXITCODE -ne 0) { throw "Pilot failed; do not select an earlier run" }
$newRuns = @(Get-ChildItem .\artifacts\exploration -Directory -Filter "02e-n02-pilot-*" | Where-Object { $_.Name -notin $before })
if ($newRuns.Count -ne 1) { throw "Identify the exact new run printed by the processor" }
$run = $newRuns[0]
$run.FullName
```

Verify the exact run (not the latest directory blindly):

```powershell
.\.venv\Scripts\python.exe scripts/analyze_concentration.py `
    --verify $run.FullName `
    --coverage-run $coverage.FullName `
    --integration-run $integration.FullName `
    --notebook01-run $notebook01.FullName
if ($LASTEXITCODE -ne 0) { throw "Pilot verification failed" }
Get-Content (Join-Path $run.FullName "resources.csv")
Get-Content (Join-Path $run.FullName "storage_benchmark.csv")
Get-ChildItem $run.FullName -Recurse -File | Measure-Object -Property Length -Sum
```

Package the actual verified run, not the raw archive:

```powershell
Compress-Archive -LiteralPath $run.FullName `
    -DestinationPath "E:\DataAnalytics\Projects\_downloads\TradeFragility_02E_Notebook02_Pilot_Results.zip"
```

If output exceeds upload capacity, share terminal output, summary/manifest, all small tables,
reference evidence and actual partition inventory first; then share complete annual partitions
in separate archives retaining their relative paths. Do not claim that a compact excerpt supports
complete independent verification. Preserve the full local run and its manifest.

## Scientific restrictions

Concentration is an observed conditional partner-share measure, not domestic consumption
reliance, supplier indispensability, strategic necessity, vulnerability, substitutability,
causal disruption, loss, resilience or forecast. Missing recorded partners do not establish
actual zero trade. Nominal value is not real volume. Historical geography/product semantics,
1999–2000 observation discontinuity and the 2024 UAE-associated pattern remain qualified.
Neither UAE nor 2024 is removed from the baseline. Neither-endpoint sensitivity is conditional;
UAE-specific declaration completeness and underlying mechanisms remain unresolved.
Do not start Notebook 02 narrative/figures, Notebook 03, Phase 02F, indices, simulations, ML or
 dashboard development before the relevant separate authorization.
