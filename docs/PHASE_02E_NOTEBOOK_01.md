# Phase 02E — Notebook 01: Global Trade Structure | N01-R1

Status: revised implementation executed in a clean development kernel against the supplied accepted Phase 02C/02D artifacts. Local Windows re-execution and independent final acceptance remain pending. Do not start Notebook 02 or Phase 02F.

## Targeted package

Replace only these four files: `notebooks/01_Global_Trade_Structure.ipynb`, `src/tradefragility/exploration/exploratory.py`, `tests/test_exploratory.py`, and this document. The included notebook has development outputs for inspection; its saved run ID is not a local result. All other project files and source artifacts are unchanged. No new dependency, script, database or raw-data scan is needed.

## Analytical contract and revisions

The primary baseline is full positive-value BACI HS92 V202601 merchandise trade (1995–2024). Exact directed pairs are available only 2010–2024. Frozen upstream runs `02c-b3966815882a` and `02d-a766aec8645c` are hash-verified, with lineage, annual totals, product totals, code histories, and pair marginals reconciled. Monetary unit is thousand nominal USD; divide by 1e6 for USD billions and 1e9 for USD trillions. Integer checks are exact; monetary tolerance is inherited (relative 1e-9, absolute 1e-6 native; delta scale = larger annual total). No WDI eligibility restriction, imputation, real-growth claim, or causal attribution.

New endpoint review uses original code 784, unique `(year, exporter, importer)` keys, and disjoint exporter-only, importer-only, both-endpoint and neither-endpoint masks. Either-endpoint is the union; all-pairs is the total. They are not additional disjoint categories. Reverse directions remain distinct. All partitions reconcile to global counts and the existing accounting decomposition. Annual role evidence covers 2022–2024; transition comparisons cover 2022–2023 and 2023–2024. No UAE or latest-year exclusions from the baseline. The neither-endpoint comparison uses its own previous-year denominator, not an alternative global estimate. Exited records are not confirmed trade cessation or economic loss; source-side completeness and the cause of the UAE pattern remain unresolved.

Source context: CEPII [January 2026 release notes](https://www.cepii.fr/DATA_DOWNLOAD/baci/doc/release_notes_202601.pdf), section 1 and figure 19 (p.14), document source and methodology updates and differences in dyad counts across releases. CEPII [Region Profiles methodology](https://www.cepii.fr/PDF_PUB/panorama/pa2022-02_en.pdf) explains reconciliation of declarations. Neither establishes a UAE-specific cause. The six abbreviated chapter labels were checked against the [UN HS 1988/1992 H0 reference](https://comtradeapi.un.org/files/v1/app/reference/H0.json). External references are contextual, not additional computational inputs; no runtime internet access needed.

F01/F02 add historical annotations; F04 stacks rankings vertically using a shared scale; F07 adds a compact accounting waterfall within the existing figure; F08 adds chapter descriptions, endpoint share changes and clarifies rank 1 versus ranks 1–6; F10 marks the reporting discontinuity. F03/F09 disclose restricted count axes. Synthesis uses short evidence-linked paragraphs. Persistent geographic/product/pair populations are retrospective sensitivities, not proof of semantic or territorial equivalence, resilience or substitution. No change to the validated underlying calculations.

## Development validation

Python 3.13.5; pandas 2.2.3; Matplotlib 3.10.8. 101 tests passed (98 previous + 3 new endpoint tests). Fresh `tradefragility` kernel: 16/16 code cells, 25 cells total, ten figures, no saved errors or stderr outputs. Final development run `02e-n01-262aeb20bd80`; 17 upstream and 9 output hashes verified. Five original analytical tables compared against Windows outputs with same values within rtol 1e-12 / atol 1e-8; 12 endpoint transition partitions independently recomputed from pair dictionaries and all 4,229 exited keys matched. Maximum inherited bilateral residual $17.84. All ten embedded figures inspected at scaled widths; F04 and F07 spacing corrected and re-inspected. Live VS Code rendering was unavailable, and browser-based HTML layout inspection did not complete; verify table widths on Windows. HTML exporter reports absent image alt text (nonblocking accessibility qualification). Raw BACI/WDI data unavailable for independent source-level authentication. These are development checks, not final scientific acceptance.

## Windows application and execution

Use the existing project virtual environment and registered kernel; no dependency reinstall required. Back up the executed original notebook if desired (outside the project). Stop on any failed command. Do not delete previous run directories.

```powershell
Set-Location 'E:\DataAnalytics\Projects\TradeFragility'
Expand-Archive -LiteralPath 'E:\DataAnalytics\Projects\_downloads\TradeFragility_Phase02E_Notebook01_Refinement.zip' -DestinationPath '.' -Force
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

Expected 101 tests. Then execute once from a clean kernel:

```powershell
.\.venv\Scripts\python.exe -m nbconvert --to notebook --execute --inplace `
    --ExecutePreprocessor.kernel_name=tradefragility `
    --ExecutePreprocessor.timeout=180 `
    .\notebooks\01_Global_Trade_Structure.ipynb
```

The final cell must display `EXECUTED_REVIEW_REQUIRED` and a new run ID. Open the notebook in VS Code to inspect the saved outputs; do not click Run All again unless another run is deliberately needed. The prior Windows ZeroMQ selector warning is nonblocking if execution completes normally.

## Verify and package

```powershell
$run = Get-ChildItem .\artifacts\exploration -Directory -Filter '02e-n01-*' |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
$run.FullName
$env:TF_N01_RUN = $run.FullName
.\.venv\Scripts\python.exe -c "import os,sys,json; from pathlib import Path; sys.path.insert(0,'src'); from tradefragility.acquisition.manifest import verify_folder; p=Path(os.environ['TF_N01_RUN']); m=verify_folder(p); s=json.loads((p/'notebook_summary.json').read_text(encoding='utf-8')); assert s['revision']=='N01-R1' and len(m['files'])==9; print('Notebook 01 revision N01-R1 integrity: PASS',p.name)"
Get-ChildItem $run.FullName | Select-Object Name, Length
```

Confirm the exact run matches the final notebook cell, before packaging. The ten files comprise the five original analytical CSVs, three new CSVs (`endpoint_annual.csv`, `endpoint_transitions.csv`, `exited_pairs.csv`), summary and manifest. Exited detail preserves all 4,229 original directed keys and their previous-year records/value, with exclusive endpoint group. Missing retention for empty previous populations stays blank. The manifest registers nine nonmanifest files. No duplicate copy of full input datasets is included.

```powershell
Compress-Archive -LiteralPath @('.\notebooks\01_Global_Trade_Structure.ipynb', $run.FullName) `
    -DestinationPath 'E:\DataAnalytics\Projects\_downloads\TradeFragility_02E_Notebook01_Refined_Results.zip' -Force
```

Upload the results ZIP for final scientific and visual review. Successful execution and hash checks are necessary but not sufficient for acceptance.
