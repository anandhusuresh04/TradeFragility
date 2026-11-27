# TradeFragility — Notebook 06 · Final publication refinement

Review candidate only. No installation into the permanent project.

## Open locally
1. Extract `TradeFragility_Notebook06_Refined_Publication.zip` into a **new** directory in `E:\DataAnalytics\Projects\_downloads`. Keep the original publication candidate separately.
2. Open `06_Predictive_Research_and_Validation.html` in a browser for the reader-facing publication or the executed `.ipynb` in VS Code. Both already contain the results and all nine charts.
3. To reproduce presentation only, keep `n06_evidence/` beside the notebook. Select the existing TradeFragility kernel and Run All. Launch from the notebook directory or repository root (`notebooks/n06_evidence`). If the kernel starts elsewhere, set the environment variable `TRADEFRAGILITY_N06_EVIDENCE` to the exact evidence directory before launching the kernel. The notebook verifies the pinned evidence manifest and every selected file before reading the results. Missing or mismatched evidence fails closed.
4. Optional figure exports: set `TRADEFRAGILITY_N06_FIGURES` to a fresh output directory. No installation is needed. Existing pandas, NumPy, Matplotlib, IPython and Jupyter are required for reruns.

## Contents
- Executed notebook: all original 38 cells, improved narrative and nine refined navy-and-teal charts.
- HTML: code-free reading edition with embedded figures.
- `n06_evidence/`: unchanged exact selected publication evidence and pinned manifest.
- `figures/`: nine high-resolution PNGs.
- `publication_validation.json`: actual execution, numerical reconciliation, evidence portability and integrity results.
- `package_manifest.json`: package member byte sizes and SHA-256 hashes.

The experiment is closed. No model refitting, raw BACI access, new tests or changes to the research design were performed. Original archived output evidence remains authoritative. Local Windows reproduction is not yet performed. Review data redistribution permissions before publishing evidence publicly.
