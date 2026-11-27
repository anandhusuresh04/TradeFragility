# Phase 02A — Dataset Inventory & Initial Inspection

## Scope
Offline, read-only inspection of existing immutable BACI and World Bank snapshots. Reuses Phase 01B integrity verification. No new dependencies, downloads, historical extraction, cleaning, models or dashboards. Tested on synthetic fixtures, not the user's E: drive. Do not interpret fixture outputs as findings.

## Run (Windows PowerShell, from project root)
Extract the extension ZIP into the existing project root, preserving relative paths. No Phase 01B file is replaced. The existing editable install exposes the new package; if import fails, check that `src/tradefragility/exploration/inventory.py` exists and rerun the existing editable install using the same E: drive virtual environment and cache settings.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/inspect_data.py --baci-snapshot "202601-2026-11-25T111047.049524_0000-b9540cdc" --wdi-snapshot "live-snapshot-2026-11-25T104935.943233_0000-d65b43a4"
```

With exactly one published snapshot per source, snapshot arguments can be omitted. Multiple snapshots require explicit selection. Staging folders are ignored. Progress is logged at the start of hash verification, each trade file, every million CSV records and each WDI indicator. Full streaming scan may take time. No data is written to raw folders. Run when no acquisition or external raw editing is active; integrity is verified at start, not against concurrent external edits during scanning. Exit codes: 0 structural scan complete with no structural blockers; 2 completed report with blockers; 1 execution failure. A failed run does not publish a partial report.

Each run publishes a distinct `artifacts/exploration/02a-.../` directory. Verify that directory using the path printed by the CLI:

```powershell
.\.venv\Scripts\python.exe scripts/inspect_data.py --verify "artifacts/exploration/02a-REPLACE-WITH-ACTUAL-ID"
```

Use `summary.json` for review (share it and terminal output); `inventory.json` has the full detail, samples and source manifests. `manifest.json` contains generated file sizes and hashes. Output verification checks integrity, not scientific validity.

## Outputs
- `summary.json`: concise structural gate, actual dimensions, issues, warnings, historical member years and mapping counts.
- `inventory.json`: source manifests, archive directory, every scanned CSV's observed headers, lexical types, first five valid rows, trade counts and numeric extrema, WDI metadata, JSON types, first rows, and preliminary country matches.
- `source_files.csv`: acquired paths, bytes and hashes (not unextracted archive members).
- `archive_members.csv`: names, sizes and CRCs from ZIP directory; no claim that historical payloads were scanned.
- `csv_columns.csv`: counts by lexical class; blank cells in count columns mean zero observed for that class. CSV fields are strings; integer-like product codes are never converted. Malformed-width rows are counted separately and excluded from field counts.
- `wdi_indicators.csv`: indicator metadata and record/null counts.
- `wdi_country_metadata.csv`: metadata entities, region and income group, aggregate flag.
- `wdi_coverage.csv`: observed year/entity-category counts, nulls and finite values. Absent category/metric combinations mean no observed records of that kind; not evidence of a complete expected grid.
- `country_match_preview.csv`: exact ISO3 matches only if an unambiguous candidate column exists; not a validated crosswalk. Header-only when unresolved.
- `manifest.json`: integrity manifest covering the nine outputs above.

## Interpretation and limits
CSV scans cover every extracted row with bounded working memory (small counters, reference dictionaries and distinct country/product codes), not a full trade dataframe or full trade-key set. WDI is loaded one indicator at a time (the observed preflight was 3,990 rows per indicator). ZIP inventory is central-directory metadata only. Historical data, trade-key duplicate checks, economic unit verification, scientific missingness assessment and country crosswalk validation are deferred. Negative, zero, blank or unmatched counts are observations, not automatic cleaning rules. WDI aggregate tagging uses reported metadata; unclassified records remain unmatched. Missing ISO3 is a warning; malformed CSVs, duplicate reference keys, year disagreements and certain WDI structural inconsistencies block the structural gate. A runtime exception yields no readiness claim. Even a successful structural gate does not certify research readiness. Review warnings before 02B.

## Reusable Python API
`tradefragility.exploration.inventory.run_inventory(root, baci_snapshot=None, wdi_snapshot=None)` returns `(output_directory, report_dict)`. `scan_csv`, `inspect_baci`, `inspect_wdi`, and `integration_preview` can also be called separately. Prefer `run_inventory` when provenance and integrity matter.
