# Phase 01B — acquisition starter

Merge this archive into the existing project root. Back up existing files before replacing them. No raw data included. Python 3.10+; 3.12 recommended. From the root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[test]'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/fetch_data.py list
.\.venv\Scripts\python.exe scripts/fetch_data.py check --source world_bank
.\.venv\Scripts\python.exe scripts/fetch_data.py check --source baci_hs92
```

Check C/E storage and RAM with Get-PSDrive and Get-CimInstance Win32_ComputerSystem. Preflight probes every WDI endpoint using one record and reads four archive signature bytes; it does not save source data. A server can ignore a Range request; the client closes the response. Archive size may be unknown, in which case fetch refuses. Preflight does not establish complete availability or extraction size. No live endpoints were successfully tested in the build environment (DNS failure on World Bank). CEPII catalogue also returned HTTP 403 during web retrieval. Run preflight locally.

Only after preflight:

```powershell
.\.venv\Scripts\python.exe scripts/fetch_data.py fetch --source world_bank
.\.venv\Scripts\python.exe scripts/fetch_data.py verify --source world_bank
```

For BACI, explicitly approve a maximum archive size in bytes after inspecting the reported size and local free space. Example interactive command (enter the observed size, not an estimate):

```powershell
$limit = [long](Read-Host 'Approved compressed archive limit in bytes')
.\.venv\Scripts\python.exe scripts/fetch_data.py fetch --source baci_hs92 --max-archive-bytes $limit
.\.venv\Scripts\python.exe scripts/fetch_data.py verify --source baci_hs92
```

This downloads the complete pinned archive but extracts only 2024 and two reference CSVs. The archive remains intact for later years. Extraction checks actual selected uncompressed member sizes after download. Leave additional space for that extraction; compressed-fit status is not total storage approval. A failed download/extraction is discarded and must restart. No range resume implemented; this avoids unsafe append behavior. A hard process kill can leave a .stage-* directory and .acquisition.lock; inspect and remove only after confirming no acquisition process is running. Do not edit raw snapshots or manifests. Each successful snapshot has a manifest with original configuration, resolved URLs, file sizes and SHA-256. WDI is mutable upstream; explicit --refresh creates a new snapshot; API pages are not a transactionally consistent snapshot of the upstream database. Keep both snapshots separate. No automatic fallback. Logs in logs/acquisition.log; failed attempts logged, not published as successful snapshots. No global manifest; per-snapshot manifests are authoritative. A checksum is local integrity evidence, not independent publisher authentication. ZIP CRC is checked for extracted members, not every unselected member. CSV validation checks headers and nonempty data; full data quality audit belongs to Phase 02. Source headers are expected, not live-confirmed. If validation fails inspect source documentation, not bypass checks. Source documentation: https://www.international-economics.eu/CEPII/en/bdd_modele/bdd_modele_item.asp?id=37 ; https://reproducibility.worldbank.org/catalog/686 ; https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api . Licence terms and indicator exceptions must be reviewed before redistribution.

Python API: `from tradefragility.acquisition import preflight, fetch_dataset, verify_dataset, list_datasets`; pass `root=Path(...)` explicitly to each except list_datasets, which accepts root positionally. No import-time side effects. Optional sources (Gravity, UN voting, ICIO, FAOSTAT, USGS, WTO, Comtrade) intentionally not configured or fetched until exact endpoints, licences and need established. The package does not implement research, harmonisation or simulation.
