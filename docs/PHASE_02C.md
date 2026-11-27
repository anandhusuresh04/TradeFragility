# Phase 02C — Coverage analysis

## Scope and status

This implementation extends the accepted Phase 02B audit; it does not modify any existing acquisition, inventory or quality code. The only inputs are the verified BACI HS92 archive (release 202601, annual members 1995–2024), extracted reference files and WDI snapshot (2010–2024), plus the final 02B audit and its referenced 02A inventory. The earlier software status `AUDIT_COMPLETE_REVIEW_REQUIRED` is deliberately preserved: the user subsequently accepted that audit with qualifications. No historical research release or Phase 02D is authorized.

The runner verifies source and prior-artifact manifests, archive member identities, reference encoding review and all five prior WDI evidence tables. When 2024 is included, it compares the archived CSV SHA-256 to the extracted audited CSV, reconciles every earlier quantity-missingness group and every directional indicator-coverage row, and reuses the accepted exact key audit only after the byte identity and prior key evidence agree.

## Method

- Sequentially stream every selected annual CSV directly from ZIP using strict UTF-8 (BOM-safe) and the CSV parser. No historical extraction, internet access, data imputation or new dependency. One year's aggregate dictionaries are retained at a time; no full record collection or historical key index. The archive CRC is checked by ZIP streaming. Progress every million rows and at each annual completion.
- Count actual rows, width-valid rows, invalid/missing numeric fields, unknown references, self-trade, wrong-year keys, distinct product/entity/pair populations, positive trade values and quantity coverage. Required-column absence or CSV parse failure stops publication; extra columns are reported. Positive finite values are summed in native thousand USD, without deduplication or outlier deletion. A quantity is usable numerically when positive and finite; physical suitability still depends on product semantics. Blank and other unusable quantities are separately counted and their positive trade-value exposures retained. Malformed rows have no parseable width-valid denominator. Zero denominators yield blank/null shares, not 0%.
- Historical duplicate screening checks every successive raw key under one total ordering: year, exporter length/text, importer length/text, product text. If this order is monotone over the whole width-valid sequence, exact repeated raw keys must be adjacent; their excess count is exact. Otherwise adjacent repeated keys are only a lower bound and uniqueness is not established. This avoids 29 unnecessary disk-backed audits; any unresolved year can be targeted after review. It is not a proof of normalized-key uniqueness. All 2024 exact-audit results are independently reconciled to the verified prior evidence.
- Retain raw country/product IDs as strings. Report observed code histories, common populations, annual entries/exits, source date suffixes, reference matches and legacy/non-HS6 observations. Presence is not unchanged territorial boundaries or unchanged HS product semantics. Date labels are clues, not independently validated validity dates. Annual nominal trade values are not inflation-adjusted growth.

## Integration and coverage definitions

Three scopes are intentionally distinct:

1. **1995–2009:** outside acquired WDI period. No integration ratio is reported (not zero coverage).
2. **2010–2023:** historical identifier-only scenario. Start with the 204 previously accepted *standard* exact ISO3 + agreeing ISO2 candidates, exclude the four explicitly reviewed 2024 exceptions and historical/date-labelled entities, and require same-year direct finite WDI observations for every requested indicator. No historical match is approved. This is conditional coverage of a conservative scenario, not maximum feasible coverage. The geographic table separately identifies withheld exceptions and earlier mapping statuses. Do not treat changes between this scenario and 2024 as changes in the trade system or indicator reporting alone.
3. **2024:** reproduce the 204 standard provisional and four explicitly reviewed mappings from 02B. The four exceptions are Germany, Belgium, Sudan and Namibia. Their scope is not extrapolated. All unresolved trade entities remain available for BACI-only analysis. Direct and candidate WDI aggregates never enter the individual-economy matrix or mapping population.

The WDI matrix has one row per nonaggregate metadata entity-year, one column per indicator, and states `finite`, `null` or `absent`. No missing data are filled. Finite is an availability condition, not confirmation of scientific suitability. `mapping_only` requires a scenario-eligible ID, but not finite data. Other bundles require all indicated finite observations on the **same endpoint in the same year**. Exporter and importer coverage are separate; both-endpoint coverage requires both on the actual bilateral flow. All denominators are positive finite recorded trade value and width-valid row counts, before analytical exclusions or deduplication. Wrong-year observations withhold same-year integration. These are coverage diagnostics, not indices or predicted risk scores.

Bundles: each acquired indicator; GDP + population; real GDP + growth + inflation; international reserves + current account; all except external debt; all acquired indicators. These diagnostic combinations are not mandatory research variables. The all-except-debt comparison measures the extra selection induced by requiring external debt. No arbitrary eligibility thresholds or analytical date cutoffs are imposed.

The endpoint-pattern table is a lossless representation of coverage totals by two availability signatures (not by identifiable bilateral pairs): bit 0 means eligible mapping; bits 1 onward correspond to the indicator order in `summary.json`. A mask of zero means no eligible ID. A bundle is satisfied only when every required bit is set. This allows independent recomputation of directional and both-endpoint coverage for any combination of acquired indicators without exporting a full bilateral-product panel. The verifier checks the pattern margins against the geographic totals and actual WDI state matrix, then recomputes every published bundle's coverage.

## Targeted strategic flow analysis

All products and geographic entities receive annual coverage totals. Targeted joint flow analysis uses eight HS92 codes previously flagged by the 2024 audit: 271600, 854211, 851790, 841191, 100110, 860691, 300339, 293319. This is an evidence-led review set, not a criticality classification. For each observed year/product, rank exporter-product, importer-product and bilateral-product groups by total positive value, unusable-quantity value and uncovered both-endpoint GDP+population value where WDI scope permits. Also rank all-product bilateral groups. Keep the union of the top five in each ranking; this is a presentation cap, not a sample or eligibility threshold. The summary separately reports the annual top five product exposures across *all* observed products, allowing emerging historical issues to be identified even outside the targeted set. The detailed ranked subset cannot independently reproduce every omitted group's rank; the full population was used during calculation. Never interpret coverage exposure as disruption loss.

## Files and execution

New files only: `src/tradefragility/exploration/coverage.py`, `scripts/analyze_coverage.py`, `tests/test_coverage.py`, `docs/PHASE_02C.md`. No dependency or configuration changes. Use the existing Python 3.12 virtual environment.

From the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
$audit = Get-Item '.\artifacts\exploration\02b-a7d74ccbd56b'
.\.venv\Scripts\python.exe scripts/audit_data.py --verify $audit.FullName
# Optional but recommended pilot: earliest member, WDI boundary, audited benchmark.
.\.venv\Scripts\python.exe scripts/analyze_coverage.py `
  --audit-run $audit.FullName `
  --baci-snapshot '202601-2026-11-25T111047.049524_0000-b9540cdc' `
  --wdi-snapshot 'live-snapshot-2026-11-25T104935.943233_0000-d65b43a4' `
  --years 1995 2010 2024
# Complete scan: omit --years.
.\.venv\Scripts\python.exe scripts/analyze_coverage.py `
  --audit-run $audit.FullName `
  --baci-snapshot '202601-2026-11-25T111047.049524_0000-b9540cdc' `
  --wdi-snapshot 'live-snapshot-2026-11-25T104935.943233_0000-d65b43a4'
```

Use the exact newly printed output path for verification and packaging:

```powershell
$coverage = Get-Item '.\artifacts\exploration\02c-<actual-run-id>'
.\.venv\Scripts\python.exe scripts/analyze_coverage.py --verify $coverage.FullName
Get-Content (Join-Path $coverage.FullName 'summary.json')
Compress-Archive -Path (Join-Path $coverage.FullName '*') `
  -DestinationPath 'E:\DataAnalytics\Projects\_downloads\TradeFragility_02C_Results.zip' -Force
```

A pilot must return `PILOT_COMPLETE_REVIEW_REQUIRED`, the complete archive run `COVERAGE_COMPLETE_REVIEW_REQUIRED`. Both require evidence review; neither signifies scientific approval. Output publication occurs only after successful manifest/table verification; previous artifacts remain intact. If a scan fails or is interrupted, no completed output is published, and the run must be restarted. There is deliberately no resume/checkpoint system in this implementation. The optional pilot checks compatibility before the longer scan. Actual full runtime on Windows must be measured locally. The standalone verifier checks artifact hashes and internal table consistency without raw rescanning; source/provenance checks occur in the runner.

## Outputs

| File | Meaning |
|---|---|
| summary.json | Scope, provenance, principal annual findings, 2024/WDI reconciliation, diagnostic coverage headlines, qualifications |
| annual_coverage.csv | Actual yearly totals, schema/structural issues, duplicate evidence, coverage |
| geographic_coverage.csv | Annual observed exporter/importer totals, IDs, status, reference dates, quantity and integration scope |
| product_coverage.csv | Annual product totals, original codes/descriptions, reference and quantity limitations |
| code_history.csv | Presence by year for each exporter/importer/product; common populations |
| annual_transitions.csv | Consecutive selected-year code turnover; explicitly distinguish nonadjacent pilot comparisons |
| wdi_availability.csv | Actual nonaggregate entity–year–indicator availability states |
| integration_coverage.csv | Each indicator and diagnostic bundle: directional and joint endpoint row/value coverage |
| endpoint_patterns.csv | Compact sufficient evidence for independent joint-coverage recomputation |
| strategic_flow_coverage.csv | Selected top exposure/size groups for all-product pairs and the eight prior-review products |
| manifest.json | SHA-256 and size for every registered output |

Amounts are native thousand USD. For a monetary figure in USD multiply by 1,000. Quantity units are metric tons, confirmed in 02B; electrical energy (271600) is excluded from metric-ton calculations regardless of apparent numeric availability. Legacy code 9999AA is retained as supplied. WDI goods-and-services trade is not equivalent to BACI merchandise trade. Use numeric IDs, not display names, for grouping. No claims about production, consumption, causal vulnerability or replacement capacity are supported by coverage alone.

## Acceptance checkpoints

- All existing and new automated tests pass (development target 79); verify on Windows locally.
- Reproduce 2024: 10,580,049 rows; 339,564 blank quantities; no exact duplicate excess; 208 eligible active mappings; 97.4701% export and 98.4170% import mapping coverage. Match all 5,185 prior grouped records and 30 directional indicator rows, using exact counts and floating-point tolerance. These are benchmarks from 02B, not newly measured Phase 02C results.
- Verify all five WDI tables against 02B, exclude aggregate identities, and distinguish null/absent/finite. Recompute pattern margins and joint coverage ratios; reconcile annual sums and code histories. Review any structural exceptions or historical order failures rather than falsely approving them.
- Review actual historical/strategic findings, scope differences, persistent code populations, and marginal vs joint availability before determining suitable research populations. Do not choose research questions, run simulations, implement Phase 02D, or approve overall research readiness at this stage.
