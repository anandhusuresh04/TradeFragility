# TradeFragility V6 — Institutional Visual Intelligence

## Delivery status
Editable PBIP candidate, built from the exact V5 Institutional Edition package. The 16 Deneb definitions (13 replacements + 3 new companion visuals) and all 18 report pages are present. Static audit passed 3,441 checks with no failures. Original V5 package manifest was checked (711 files). All 34 curated CSVs are byte-identical, all original DAX expressions remain unchanged, and only two additive presentation measures and the machine-specific DataRoot parameter were added/changed in the model. This is not Power BI Desktop acceptance: loading, refresh, visual runtime/compilation, actual DAX results, tooltips, drill-through, performance and save/reopen still need local verification.

## Open locally
1. Close Power BI Desktop before extraction. Retain the original V5 ZIP and successful one-visual pilot untouched.
2. Extract this archive into `E:\DataAnalytics\Projects\_downloads`, preserving its root folder `TradeFragility_PBI_V6_Visual_Intelligence`. This is the exact DataRoot destination in the packaged Power Query expression. If extracted elsewhere, update the DataRoot parameter to the new folder's `dashboard_data` directory.
3. Before opening or saving, run `python verify_package.py` inside the extracted V6 root; expected PACKAGE INTEGRITY PASS. Do not run the older V5 optional pilot generator against V6.
4. Open `TradeFragility.pbip` and Home > Refresh. Deneb is registered under the same AppSource GUID as the locally accepted V5 concentration pilot; AppSource access and local custom visual permissions must be available. Do not install unverified visuals or modify the original V5 package.
5. Hide the Filters and Visualizations panes, deselect the visual, use Fit to Page or Fit to Width, and review each of the eight main pages. If any visual is blank or an error occurs, capture the full page and error details before making manual modifications.

## Changes by page
| Page | V6 feature |
|---|---|
| 01 Global Trade Observatory | Area/line annual nominal trade history, fixed-cohort exporter rank bump chart for the actual 2024 top ten (30 years, 300 reference rows), preserved year-specific chapter and exporter/importer rankings |
| 02 Bilateral Trade Explorer | New responsive schematic counterpart network with link width proportional to share of full focal portfolio; original native counterpart bar remains the interaction and drill-through source; history and narrative remain |
| 03 Concentration Intelligence | Enhanced equality scatter with gold focal highlight, readable HHI axes, richer mark tooltips, paired historical HHI lenses, histogram of aggregation gaps, retained top-five gap ranking and A/B lab |
| 04 Product & Endpoint Exposure | Grain-specific annual exposure heatmap using accepted exposure shares; original product bar and product dossier remain |
| 05 Economic Intelligence | Paired rank-association history with observed differences shaded, descriptive GDP/structural-outcome bubble plot; no invented macro indicators |
| 06 Structural Discoveries | Entity-vs-monetary share dumbbell, four-component cumulative accounting waterfall, original qualification text and history retained |
| 07 Predictive Intelligence | Archived model leaderboard with dynamically highlighted lowest MAE, full-precision model tooltip, paired annual evaluation MAE and signed M3-vs-M2 robustness chart; no future projections |
| 08 Research Reliability | Original disposition count lollipop, N04/N05 publication-control heatmap, original qualification reader and exposure decision register |

The 8 main canvases have revised panel artwork; pages 01 and 03 are taller to accommodate new companion charts. All 10 secondary pages are byte-identical to V5. All original source visual IDs remain; the native original visuals replaced by Deneb have copies in `v6_native_fallback`. The V5 ZIP remains the preferred full fallback. Custom visuals are intentionally read-only as interaction sources; original native selection where needed is retained. One deliberate change passes the disconnected focal slicer to the concentration scatter's new highlight helper; the population is not supposed to collapse to one point.

## Scientific limits and mockup deviations
The generated mockups are concept art, not evidence. No mockup numbers, 2025–2029 forecast, fragility score, confidence percentage, macro stability index, SHAP, speculative risk thresholds, live geographic route map, KPI sparklines, or new data source were added. The network is a schematic relationship graphic rather than geography or shipping routes. Ranked exporter trajectories are a fixed 2024 cohort, not dynamic selected-year membership. Shaded differences in paired plots are observed gaps, not prediction/confidence intervals. All original research qualifications and claim-control decisions remain in force. Frozen source data does not establish domestic dependency, vulnerability or causation.

## Local acceptance
- First open and refresh without saving. Confirm all 16 Deneb visual bodies display rather than an error/blank.
- Page 01: verify 2019 $18.57T, 226 reporting entities, 4,763 products, 32,506 pairs, 11.02M records; 2024 HS85 share 15.2%, headline $22.83T. Rank paths should represent exactly the ten 2024 leading exporter codes; ranking reference remains 2024 when year changes.
- Page 02: China/export/2024/USA $448.76B and approximately 12.50% of full focal exports. The schematic uses actual selected counterpart share, not coordinates. Click native counterpart bar and check history/summary/drill-through. Switch year, focal, partner and role. Network should respond to slicers and not cross-filter other charts.
- Page 03: China/export/2024/full 0.039 / 0.102 / 0.063 / 208 / 25.7. Scatter should retain peer population; selected economy gold. Change focal to Germany: gold marker moves, other points remain, and KPIs change. Test year/role/scope, mark tooltip and right-click dossier, Clear Filters and negative multi-selection. Under default context histogram represents 226 portfolios. Do not assume screenshot alone validates interactivity.
- Page 04: 2024 product grain either-endpoint majority 33.05%, mutual 5.19%, outside selected leaders 38.95%. Switch aggregate grain; no outside-selected-leaders row. Test product selector/reader and original dossier. Heatmap does not treat missing as zero.
- Page 05: 2024/export/aggregate HHI rank associations −0.541 and −0.370, coverage 97.4% and 86.3%, 195 matched portfolios. Test outcome and role; shaded gap not uncertainty.
- Page 06: 2024/export/full featured entity share 11.1%, value share 60.4%, full net HHI change about +0.00144. Waterfall running sum ends at archived full net change. Change year/role/population, preserving original scope rules.
- Page 07: default B4 has lowest observed error, all nine models visible at five decimals. Switch target/protocol/role/weight. Verify negative sensitivity and archived decision labels. Preserve statement that overall predictive success is not established.
- Page 08: 56 qualifications, six notebooks, 192 archived comparisons (109/29/27/27); original N04/N05 controls total 130. Qualification filter must not change the frozen comparison inventory. Test full reader, Evidence Inspector and original restrictions. Status matrix only counts original statuses.
- Run each block of `validation/V6_Desktop_Acceptance.dax` separately in DAX Query View; then use the archived V5 and V4 acceptance scripts and references. Run all secondary pages, navigation and tooltip/dossier tests in `validation/V5_READ_ME_ARCHIVED.md`. Test actual Desktop responsiveness and save/reopen on a separate copy; never claim performance or Desktop acceptance from static checks.

## Reproducibility and evidence
`validation/v6_static_validation.json` records the executed audit, check names, and independent saved-CSV references. `validation/v6_change_register.json` lists exact visual IDs, dataset field bindings, and presentation-only measures. `v6_specs` contains editable Vega/Vega-Lite JSON. `generator/build_v6.py` accepts `--source <fresh extracted V5 folder> --output <new V6 folder>` (Python + Pillow); `validation/audit_v6.py --base <fresh V5 folder> --candidate <new V6 folder>` reruns the static audit. Older V5/earlier validation documents are archived records and are not new Desktop test results. No permanent research repository modifications, raw-data reprocessing or model retraining.
