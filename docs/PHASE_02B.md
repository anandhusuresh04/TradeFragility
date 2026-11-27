# Phase 02B — Data-quality audit

## Scope and evidence

The uploaded 02A results had 9/9 registered SHA-256 and size checks pass. The JSON and CSV reports agreed on the 33 archive members, 80 source files, 12 CSV columns, 1,838 coverage cells, 15 indicators, empty integration preview and metadata entity/aggregate counts. The summary agreed with the inventory's principal findings. These reports are not the raw source data. Full local execution is mandatory.

02A observed 10,580,049 2024 trade rows, 339,564 blank quantities, 226 exporters and 226 importers, 4,637 traded products; 238 country and 5,022 product reference rows. The country reference has `country_iso3`, omitted from the former alias list, 4 blank ISO2 fields, no blank ISO3 strings; one reference product code has a nonnumeric lexical type. The WDI catalogue has 296 entities (217 nonaggregate, 79 aggregate); all 225 indicator-year cells have 217 nonaggregate direct matches, 44 aggregate direct matches and 5 unmatched rows. There are 9,132 null WDI observations over 59,850 returned rows. Actual raw missing-ISO3 identities, full BACI crosswalk, trade key uniqueness and value exposure are not recoverable from the uploaded reports alone.

## Installation and execution (PowerShell, project root)

Extract the update ZIP into the existing project. It overwrites only `src/tradefragility/exploration/inventory.py` and `tests/test_inventory.py`; the other four files are new. No dependency change, new data, or virtual environment recreation.

```powershell
Set-Location "E:\DataAnalytics\Projects\TradeFragility"
Expand-Archive -LiteralPath "E:\DataAnalytics\Projects\_downloads\TradeFragility_Phase02B.zip" -DestinationPath . -Force
.\.venv\Scripts\python.exe -m pytest -q
```

51 tests passed on Python 3.13.5 in the development environment (original 34 plus 17 new parameterized/test cases). Windows/Python 3.12 and the actual data are untested until your run. Stop and investigate any failing test.

Rerun the existing inventory command rather than introduce a second partial-inventory workflow. This corrects ISO3 recognition and regenerates a complete coherent run without overwriting the original run.

```powershell
.\.venv\Scripts\python.exe scripts/inspect_data.py `
  --baci-snapshot "202601-2026-11-25T111047.049524_0000-b9540cdc" `
  --wdi-snapshot "live-snapshot-2026-11-25T104935.943233_0000-d65b43a4"
if ($LASTEXITCODE -ne 0) { throw "Corrected inventory failed" }
$inventory = Get-ChildItem .\artifacts\exploration -Directory -Filter "02a-*" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
.\.venv\Scripts\python.exe scripts/inspect_data.py --verify $inventory.FullName
if ($LASTEXITCODE -ne 0) { throw "Inventory verification failed" }
Get-Content (Join-Path $inventory.FullName "summary.json")
.\.venv\Scripts\python.exe scripts/audit_data.py `
  --inventory-run $inventory.FullName `
  --baci-snapshot "202601-2026-11-25T111047.049524_0000-b9540cdc" `
  --wdi-snapshot "live-snapshot-2026-11-25T104935.943233_0000-d65b43a4"
```

Exit 0 = audit completed, no programmed structural blockers, but scientific review required. Exit 2 = completed with structural/numeric blockers, retain reports and review. Exit 1 = execution error; do not select an older run as if it were new. Use the exact output directory printed by this run. With either exit 0 or 2, verify it:

```powershell
# Replace <run-id> with the printed directory name; do not select a stale run.
$audit = Get-Item ".\artifacts\exploration\02b-<run-id>"
.\.venv\Scripts\python.exe scripts/audit_data.py --verify $audit.FullName
Get-Content (Join-Path $audit.FullName "summary.json")
Compress-Archive -Path (Join-Path $audit.FullName '*') -DestinationPath "E:\DataAnalytics\Projects\_downloads\TradeFragility_02B_Results.zip" -Force
```

## Methodology and decisions

- Reuse published snapshot hashes and identity checks; require exact equality with the accepted, corrected 02A manifests and integration preview. Original raw data and earlier reports are never written to. Reports are published only after completion.
- Audit every record in each extracted trade CSV (currently 2024 only). Use a temporary SQLite WITHOUT ROWID composite primary key `(t,i,j,k)`, preserve raw identifiers, batch 20,000 rows, use a 32 MiB SQLite page cache. Temporary storage is on the project drive; require at least 2 GiB free before starting (a minimum guard, not an upper bound). DB is disposable, removed after successful scan. SQLite journaling is disabled only for the temporary index. Report duplicate groups, excess rows, groups with raw payload differences, limited example keys. Raw payload differences need not be numeric differences. No auto-deduplication. Wrong-width records cannot supply a trustworthy key and are counted separately. Reconcile counts against 02A and exact dimension totals; compare floating-point value sums to numerical tolerance. Progress logged every million rows.
- Numeric checks: distinguish blank, nonnumeric, nonfinite, negative, zero, positive. Nonpositive trade value or nonblank nonpositive quantity warrants review, not deletion. Blank q is missing, never zero. Exposure numerator = positive recorded v on blank/unusable q records; denominator = all positive recorded v on width-valid rows (before deduplication). Report globally, by HS6, HS2, exporter and importer. Export/import exposures describe the same flows from two perspectives; never sum them together. No unit values, causal loss estimates or physical supply assumptions yet.
- Reconcile WDI metadata and indicator response IDs. Direct ISO3 must exist in metadata and not contradict its nested two-character ID when metadata has one. Provider metadata aggregate designation defines aggregate vs nonaggregate economy; not a claim about sovereignty. Missing ISO3 + unique exact metadata ISO2 and matching name is only a candidate; no fuzzy matching or auto-imputation. Keep unknown or contradictory identifiers separate. Report per-indicator/year returned rows, unique direct IDs, candidate-only IDs, metadata absent after candidates, unresolved records; the entity exception table preserves nested IDs, names, indicator counts and year counts. A difference between catalogue and returned population is not automatically missing data. Report null/invalid/finite counts separately, by category, year and economy; duplicate nested and resolved entity-year keys warrant review.
- Country reference matching: corrected exact `country_iso3` alias; ambiguity/duplicate ISO3s not silently resolved. Crosswalk includes active roles, ISO2 agreement/conflict, source names, and value exposure. For provisional coverage of matched trade entities by each WDI indicator, use direct finite WDI economy observations only, exclude contradictory BACI/WDI ISO2 pairs and missing-ISO3 candidates. No validated crosswalk is published. Name and identifier differences require substantive review.
- Measurement: inspect release-specific `Readme.txt` inside the verified archive (bounded read), retain actual WDI names, notes, metadata units, row unit/status distributions and indicator names. CEPII documentation describes trade value as thousands of US dollars and quantity as tons; check exact release notes. WDI units differ across indicators and blank API unit fields do not establish units. Merchandise trade is not goods-and-services trade. Current USD, constant-price USD, local currency, percentages and population are not interchangeable. Sources: https://www.cepii.fr/PDF_PUB/panorama/pa2022-02_en.pdf ; https://www.international-economics.eu/CEPII/en/bdd_modele/bdd_modele_item.asp?id=37 (direct access returned 403 during development); https://datahelpdesk.worldbank.org/knowledgebase/articles/1886674-new-features-and-enhancements-in-the-v2-api . No additional datasets downloaded.

## Outputs and review

- `summary.json`: actionable findings, issues, key counts, missing quantity exposure, reference anomalies, active mapping counts, identifier exceptions and reconciliation patterns, coverage and unit review.
- `quality.json`: detailed audit, provenance, source metadata and limitations.
- `quantity_missingness.csv`: row and trade-value missingness by dimension.
- `country_match_preview.csv`: provisional crosswalk and role-specific exposures.
- `matched_trade_wdi_coverage.csv`: indicator-specific direct finite coverage by role and positive recorded value.
- `wdi_coverage.csv`: year/category counts and numeric validity.
- `wdi_entity_reconciliation.csv`: per-indicator-year metadata/response differences.
- `wdi_metadata_presence.csv`: catalogue entities and presence counts.
- `wdi_identifier_exceptions.csv`: raw unresolved/candidate/conflicting identifiers with frequency.
- `wdi_economy_coverage.csv`: per-indicator nonaggregate metadata economy coverage across requested years.
- `manifest.json`: hashes and sizes of ten generated reports.

Software correctness, raw integrity, structural quality, analytical suitability and scientific readiness are different gates. A manifest pass is not independent source truth. Exit 0 never establishes scientific readiness. Do not proceed beyond 02B review until actual identifiers, duplicate findings, exposure, unit notes and crosswalk limitations are understood. Historical 1995–2023 rows remain unaudited. No simulations, dashboards, ML, additional acquisitions or cleaning decisions are included.
