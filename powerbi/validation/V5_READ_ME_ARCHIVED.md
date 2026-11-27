# TradeFragility V5 — Institutional Edition

## Status
Native, editable PBIP candidate. Static geometry, field-binding, preservation and independent saved-source checks passed. **Power BI Desktop rendering, actual DAX execution, refresh, drill-through/tooltip context transfer, Deneb and performance are not yet accepted.** Do not publish or install into the permanent repository yet.

## Open the native candidate first
1. Save the ZIP to `E:\DataAnalytics\Projects\_downloads` and extract it there. Retain the folder name `TradeFragility_PBI_V5_Institutional_Edition`.
2. Open `TradeFragility.pbip`. Home → Refresh. The model uses only packaged curated CSVs. If the folder is placed elsewhere, change Power Query's DataRoot parameter to the absolute `dashboard_data` directory.
3. Hide or collapse the Desktop Filters / Visualizations panes for the visual review. Deselect objects and move the mouse away. Selection resize handles are Desktop editor UI, not report assets.
4. Send screenshots of the eight main pages. If a new page is too tall at Fit to Page, also check Fit to Width. No manual formatting changes are needed.

## What is implemented
- Page-specific separated KPI backgrounds with physical gutters, accent bars and custom metric icons. Original sidebar artwork stays intact; empty sidebar space is extended vertically where the canvas grows.
- All eight primary pages, four existing exploration labs and original portfolio tooltip. Three hidden context-bound drill-through dossiers and two new report-page tooltips.
- Native forecast best-model identity, full precision B0/M3/skill cards, archived model descriptions, readable disposition alias, featured structural shares and full-net change card.
- Enlarged bilateral insight cards, structural finding, product reader, comparison headers and card spaces. The A/B chart axis remains zero-based but no longer has a fixed upper limit; both series share each chart's scale.
- 12 custom metric icon assets in SVG and PNG, actual PNG page backgrounds, design tokens, original scientific model and CSVs.
- Optional six Deneb replacement definitions with one-command isolated pilot generation. Native main remains free of external custom visuals.

## Local acceptance (must be done before publication)
### Visual checks — all 18 pages
Open the eight primary pages via sidebar, four labs via buttons, three drill-through dossiers via right-click source mark, and three tooltips via hover. Check actual separation, title typography, icon alignment, all numbers visible, footer visible, no card clipping, no hidden model rows, full chart timelines, readable tables. Confirm that the selected qualification reader wraps all text and the product dossier can show the original full description.

### Core numerical and filter regression
- Page 01: 2019 global value $18.57T, 226 entities, 4,763 products, 32,506 pairs, 11.02M records. For 2024 + HS85, chapter share remains 15.2% and headline $22.83T. Clear returns 2024 default.
- Page 02: select China/export/2024 and USA counterpart; expected $448.76B, ~12.50% of full China exports. Verify opposite direction and full history. Click a bar and verify history and relationship summaries. Check a non-default year and import role.
- Page 03: select China/export/2024/full; expected HHI 0.039/0.102, gap 0.063, 208 observed partners, 25.7 effective. Change year, role and scope; compare to saved reference. Multi-selection should blank guarded measures rather than average HHI.
- Page 04: product grain 2024: 33.05% either-endpoint majority, 5.19% mutual, 38.95% outside selected leaders. Aggregate grain neither is complete directed-pair evidence, not a selected-leader subset. Product selector must not redefine global denominator.
- Page 05: 2024/export/aggregate HHI −0.541 and −0.370 rank associations; coverage 97.4% and 86.3%, 195 matched portfolios. Scatter point selection cannot silently recalculate archived associations.
- Page 06: 2024/export/full low product HHI/high exposure: 11.1% entity share, 60.4% monetary share. Full net HHI change about +0.00144; population selector does not change EQ03 decomposition.
- Page 07: nine models visible at five decimals. Default B4 has lowest observed MAE. Test imports/monetary: M3 skill negative and persistence best. R01 sensitivity reversal under the specified accepted context remains negative. Overall predictive success not established remains visible in every context.
- Page 08: 56 qualifications, six accepted notebooks, 192 archived comparisons (109/29/27/27). Selecting a qualification changes only relevant register/reader, not archived comparison inventory.

### Advanced features and drill-through
- A/B Lab: change A to Germany while B remains USA; same 2024 export full scope, gap difference approximately −0.056. Swap / change B and multi-select negative controls; no pooling.
- Existing Product Dossier: select an explicit HS product, verify value/share/history. Existing Four-Lens view and Evidence Inspector: confirm selectors and back-navigation.
- Hover over a concentration bubble, a product bar, and a bilateral counterpart bar; verify the miniature report-page tooltip reflects the actual point and effective year/role/scope rather than a default.
- Right-click concentration bubble → Drill through → Reporting Portfolio Dossier. Use 2019/Import/Germany test. Verify transferred context and numbers; return to source.
- Right-click product bar → Drill through → Product Context Dossier; use explicit product and 2019. Verify same product/year, not the default crude petroleum profile.
- Right-click counterpart bar → Drill through → Bilateral Context Dossier; use Germany/import/2019/China. Verify reference year, role, focal, counterpart, full denominator and complete historical trajectory. If filter transfer fails, use native selectors in original main pages; do not accept the drillthrough feature.

### DAX engine acceptance
Open DAX Query View after refresh. Run each EVALUATE block separately in `validation/V5_Desktop_Acceptance.dax` and `validation/V4_Desktop_Acceptance.dax`. Compare numerical outputs with `validation/v5_desktop_reference.json` and `validation/v4_desktop_reference.json`. The references are independent Python calculations, not engine outputs. Use numeric tolerance 1e-9 for HHI/skills and appropriate monetary display precision; compare counts exactly. Run original earlier regression queries where applicable.

### Performance and lifecycle
Use View → Performance Analyzer to record visual refresh and common filter changes; capture export if available. Check that typical interactions remain usable on this laptop, note slowest visuals and measured times rather than assume a performance result. Refresh, save a local test copy, close, reopen and retest. Re-run package fingerprint check on the original extracted delivery before any Desktop saves (Desktop may alter PBIR formatting). No acceptance of saved test edits is implied by the original manifest.

## Optional Deneb
Only after native V5 is accepted, see `optional_deneb/README.md`. The one-command pilot creates a separate copy and inserts the first actual Deneb PBIR definition. Native fallback remains intact. Custom visual runtime and permissions need local testing. Native sparklines, bookmark filter drawers, animated playback, rank bump chart, and calculation groups/field parameters were not implemented in this candidate; existing approved selectors remain. No unverified geographic map.

## Reproducibility
- `generator/build_complete_v5.py` accepts `--base <exact V4 zip> --output <new directory>`; it verifies the V4 manifest before generating. Requires Python and Pillow. Use the exact V4 baseline hash recorded in `validation/v5_changes.json`. This reproduces the generated definitions and assets; packaging docs, audits and manifest are separate files in this delivery.
- `validation/audit_v5.py --inputs <folder containing V4 zip, source-input archive and accepted predictive archives> --project <generated candidate>` reruns the independent source/static audit (pandas and Pillow required).
- `python verify_package.py` checks all registered delivered files before any local edits.
- Original source archive and predictive evidence are not duplicated in this ZIP; the curated data is self-contained. Older validation reports are retained as historical records, not claimed as V5 Desktop tests.

## Scientific safeguards
Recorded nominal merchandise trade only; no real volume, domestic dependency, vulnerability, substitutability, causal or real-time economic fragility prediction claims. Original accepted research datasets, expressions, methodology, restrictions and archived decisions remain preserved. No research notebook changes, no retraining, no raw BACI processing and no permanent repository installation.
