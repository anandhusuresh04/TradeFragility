# V5 Deneb compatibility pilot — automated, not installed into native report

The native V5 report is independent of AppSource. This directory contains six complete PBIR replacement definitions, their Vega/Vega-Lite specs, exact dataset bindings, and a Python pilot generator. The pilot generator copies the native V5 folder to a NEW folder, registers the certified AppSource visual GUID and replaces only the requested visual(s). It never edits the native report. Cross-selection is intentionally disabled during the first compatibility test; native source charts preserve their original cross-filter contracts.

## Start with one chart
After extracting and accepting the native V5 candidate, close Desktop and run (from an activated Python environment or any Python 3.10+):

```powershell
$native = "E:\DataAnalytics\Projects\_downloads\TradeFragility_PBI_V5_Institutional_Edition"
$pilot = "E:\DataAnalytics\Projects\_downloads\TradeFragility_V5_Deneb_Concentration_Pilot"
python "$native\optional_deneb\prepare_deneb_pilot.py" --choice concentration --output $pilot
Start-Process (Join-Path $pilot "TradeFragility.pbip")
```

If Desktop cannot retrieve Deneb from AppSource, closes, or displays an empty visual, close the pilot and retain the native report. If it opens, refresh and inspect the equality scatterplot. No automatic promotion is authorized. After one chart passes, a separate `--choice all` copy can test all six together; use a fresh destination each time.

| Choice | Prepared visualization | Native fallback |
|---|---|---|
| concentration | Equality-line HHI bubble scatter | Existing native scatterplot |
| discoveries | Structural entity/monetary share dumbbell | Grouped bars |
| bilateral | Radial counterpart network, schematic positions | Partner share bar chart |
| forecast-lens | Signed benchmark skill | Native two-series diverging bars |
| benchmark | Dynamic minimum MAE and role highlighting | Native ranked chart plus best-model card |
| waterfall | Signed cumulative accounting waterfall | Native signed components plus full net-change card |

No geographic coordinates or external datasets are used. The radial network uses selected recorded counterpart shares, not shipping routes. Waterfall sums only the four accepted accounting components and ends at their reconciled full change. Deneb rendering, context menus, and exact data row resolution must be tested locally. The configurations follow Deneb's PBIR authoring guidance at https://deneb.guide/docs/pbir-guide and Microsoft report definition guidance at https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report . The optional prototypes are not a claim of custom visual runtime acceptance.

Use an untouched extracted delivery for pilot generation: Desktop saves can rewrite the PBIR files and the input manifest guard will then stop the copy. If necessary, extract the ZIP to a separate staging directory before creating the pilot.
