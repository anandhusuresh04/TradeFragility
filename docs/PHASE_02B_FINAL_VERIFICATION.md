# Phase 02B — correction and final verification

Revision: `2024-country-review-v1`. Scope: the acquired BACI 202601 release and WDI snapshot, 2024 trade only. The previous audit is retained. The audit remains `AUDIT_COMPLETE_REVIEW_REQUIRED` until the revised reports are reviewed; no automatic scientific acceptance.

## Reviewed decisions

The uploaded audit manifest has ten registered reports; all ten sizes and SHA-256 hashes matched. Applying the revised country rules to the 238 previous crosswalk rows and WDI metadata presence table produced 204 ordinary exact matches, 4 reviewed 2024 matches, 27 unmatched entries and 3 historical exclusions. The 208 eligible active entries cover 97.4700618643% of recorded export value and 98.4169870934% of import value, separately. These are artifact-replay results, not a new raw audit or indicator-specific/joint coverage.

- BACI 276/DEU/DE/Germany, 56/BEL/BE/Belgium, 729/SDN/SD/Sudan: require active 2024 observation, exact expected BACI/WDI identifiers and names, and nonaggregate WDI metadata. Codes 280, 58, 736 are explicitly excluded from contemporary joins. All other years are held for historical review. Standard matches require agreeing ISO2 and exact ISO3, and are provisional 2024 mappings. A duplicate eligible WDI mapping is an error.
- Namibia 516/NAM: existing BACI name and ISO3 match WDI Namibia, WDI ISO2 NA; BACI ISO2 is blank. Approve this explicit 2024 exception without changing its raw identifier. Other missing secondary identifiers are held for review. No guessed mapping for Other Asia, nes (490/S19), or any other unmatched entity.
- Encoding: previous country labels in verified reports contain four reversible mojibake strings. Existing reader uses strict UTF-8 with optional BOM; the source file is not accessible to the development environment. The local audit checks the entire small extracted country reference against the exact unique original ZIP member, confirms strict UTF-8 decoding, and records the origin. Correct only the four exact reviewed code/label pairs using the reversible UTF-8/Latin-1 transformation. Preserve raw label and derived display label. Unexpected suspect labels trigger review; no blanket recoding or raw writes. The unchanged 02A inventory is an observation of source text, not a display-normalized crosswalk.
- WDI XD/HIC High income, XM/LIC Low income, XN/LMC Lower middle income, XT/UMC Upper middle income, XY/INX Not classified: prior evidence has 225 records each. Recheck unique nested ID/name corroboration against provider aggregate metadata; preserve original empty ISO3 and candidate IDs. Explicitly mark confirmed aggregate-only in summary and detailed report. Direct and candidate aggregates never enter economy coverage sets. The 30 absent metadata entities remain reported, not imputed. Metadata classification is not a sovereignty determination.
- Release README states `Values in thousand USD and quantities in metric tons.` Check that statement in each run; report confirmed units only if present. WDI names and explanatory notes retain their separate units. BACI merchandise flows are not WDI goods-and-services trade; value added is not physical output, unit values are not market prices, and current and constant USD are not interchangeable.
- Retain valid monetary trade records with blank q. Use only finite positive quantities for quantity-dependent analysis with product-specific coverage. Electrical energy 271600 (411 records with all q blank in previous audit) is excluded from metric-ton analysis, retained for value analysis. Do not assume missingness is random or impute zeros. Keep the legacy non-WCO reference code 9999AA distinct. Keep unmatched entities in BACI-only analyses, and exclude from unsupported WDI joins. Exclude aggregate and unresolved/candidate economy observations from individual-economy joins. Preserve WDI nulls; external debt cannot be a mandatory global baseline. No historical, bilateral joint-coverage, supply capacity, causal vulnerability, or simulation claims established.

## Execution (PowerShell)

Extract `TradeFragility_Phase02B_Final.zip` into the existing project. Only quality.py, audit_data.py and test_quality.py are replaced, and this note is added. No dependencies or acquisition/inventory changes. Run the full suite (60 tests passed in Python 3.13.5 development environment; Windows/Python 3.12 pending). Then use the exact previously verified inventory, not a newly selected latest run:

```powershell
Set-Location "E:\DataAnalytics\Projects\TradeFragility"
Expand-Archive -LiteralPath "E:\DataAnalytics\Projects\_downloads\TradeFragility_Phase02B_Final.zip" -DestinationPath . -Force
.\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
$inventory = Get-Item ".\artifacts\exploration\02a-eae21edb0f7a"
.\.venv\Scripts\python.exe scripts/inspect_data.py --verify $inventory.FullName
if ($LASTEXITCODE -ne 0) { throw "Inventory integrity failed" }
.\.venv\Scripts\python.exe scripts/audit_data.py `
  --inventory-run $inventory.FullName `
  --baci-snapshot "202601-2026-11-25T111047.049524_0000-b9540cdc" `
  --wdi-snapshot "live-snapshot-2026-11-25T104935.943233_0000-d65b43a4"
```

Exit 0 means completed/no programmed blockers, 2 means completed with blockers, 1 means execution failure. Use exact NEW printed `02b-...` directory, not 02b-2843fe070603. Verify with `scripts/audit_data.py --verify $audit.FullName`, then ZIP reports under a new name. Do not overwrite prior evidence. The audit rescan retains streaming CSV and temporary SQLite index on E:, and regenerates all ten reports coherently without modifying source datasets. No network needed. Raw and inventory manifest hashes are rechecked. No additional report files.

## Final review checks

Require new revision, artifact verification, unchanged 10,580,049 rows, exact-key duplicate groups 0, blank q 339,564, and unchanged exposure within floating-point tolerance (native total 22,833,026,180.529957, missing-q native 176,690,768.73401403). Compare quantity_missingness.csv and WDI count reports against old output; compare all country mapping exceptions and each indicator/role coverage numerator/denominator. Expected mapping counts and endpoint coverage above must reproduce; no historical or aggregate eligible IDs. Confirm five aggregate mappings and 225 indicator-year reconciliation patterns (266 returned rows, 261 direct, 5 candidate aggregates, 30 absent after candidates). Confirm actual byte-based encoding diagnosis, four reviewed repairs if source is unchanged, no unresolved suspect labels, and release units. Review indicator-specific changes; no assumption of complete-case or two-endpoint coverage. Report any differences before closure. Tests and manifest checks establish software correctness and artifact integrity, not scientific fitness. Phase 02C is not implemented.
