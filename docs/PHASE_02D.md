# Phase 02D — Integration feasibility

## Scope and review boundary

Phase 02B (`02b-a7d74ccbd56b`) and Phase 02C (`02c-b3966815882a`) are accepted with qualifications by the user. Use their exact manifests and original BACI HS92 V202601 and WDI snapshots. Phase 02D performs a targeted scan of the overlapping 2010–2024 period only. The BACI-only 1995–2024 population is already established by 02C and is not copied or reduced. No research questions, scores, simulations or models are defined.

The implementation is read-only with respect to raw inputs and prior outputs. It verifies the source manifests, prior coverage verifier and prior audit manifest; checks WDI availability against 02C, indicator metadata against 02B, and each year's pair/product and geographic totals and prior integration coverage. A new run is staged and published only after reconciliation passes. The manifest is a consistency mechanism, not an external signature. Scientific review remains separate.

## Temporal entity identity review (2026-11-25)

The following rules combine the acquired reference codes, accepted 02B identity review, observed 02C activity and provider documentation. They establish candidate annual entity identity, not blanket equivalence of all economic measurements.

| Code | WDI | Earliest annual identity bound | Actual available integration scope | Excluded predecessor |
|---|---|---:|---|---|
| 276 Germany | DEU | 1991 | 2010–2024 | 280 |
| 56 Belgium | BEL | 1999 | 2010–2024 | 58 |
| 729 Sudan | SDN | 2012 | 2012–2024 | 736 |
| 516 Namibia | NAM | 2000 (BACI reporting, not independence) | 2010–2024 | 711 |

Evidence register:
- UN Statistics Division M49, current country codes and historical changes: https://unstats.un.org/unsd/methodology/m49/ . Germany 276 after unification in 1990; Sudan 729 and South Sudan 728 after separation from historical Sudan 736 in 2011; Belgium 056 and Namibia 516. Use complete annual years after the relevant transition for Germany and Sudan.
- CEPII, *February 2021 BACI update*, 19 February 2021, section 1.2 and section 2: https://www.cepii.fr/DATA_DOWNLOAD/baci/doc/ReleaseNotes.pdf . Belgium and Luxembourg are separate in BACI after 1998; the five SACU member countries are separate after 1999. The text also notes historical quantity availability limitations prior to 2000. This is documentation of a prior release, corroborated by the acquired V202601 reference labels and actual observed activity, not an assertion that the entire release is unchanged. The PDF text was available during review; the screenshot endpoint returned 403. An earlier CEPII country profile (2015) described Belgium-Luxembourg combined; the later release notes explicitly supersede that earlier behavior.
- World Bank WDI country metadata note for Sudan: https://databank.worldbank.org/metadataglossary/jobs/country/SDN . Demographic and certain other data are separate for Sudan and South Sudan; national accounts exclude South Sudan after July 9, 2011. Other series require their specific notes. 2011 and earlier historical Sudan are withheld, and post-2011 identities do not establish individual-series comparability.
- World Bank Namibia country overview: https://www.worldbank.org/ext/en/country/namibia . Independence in 1990; BACI separate reporting starts in 2000, not the same date. NAM identity corroborated by numeric code, ISO3 and exact name; missing BACI ISO2 remains blank.
- Local evidence: `country_match_preview.csv`, `wdi_metadata_presence.csv` (02B); `geographic_coverage.csv` and `code_history.csv` (02C). In the accepted artifact replay, Germany observed 1995–2024, Belgium and Luxembourg 1999–2024, Namibia 2000–2024, Sudan and South Sudan 2012–2024. Historical codes 58, 711 and 736 end in 1998, 1999 and 2011 respectively; code 280 never observed. All four extensions require the accepted 2024 corroboration predicate, appropriate year, and absence of the predecessor in the entire active entity set. South Sudan and Luxembourg retain provisional status and are withheld during relevant transition/overlap years.

Other direct ISO2/ISO3 matches remain **provisional identifier matches**; there is no blanket historical crosswalk approval. Historical/composite date-labelled codes, unmatched entities, aggregate IDs, and unsupported candidate identities are withheld. No fuzzy matching, automatic name correction for identity, missing-code imputation, mapping of BACI 490 (Other Asia, nes), or aggregation of historical entities. `index_crosswalk` validates one row per original entity/year, unique eligible WDI IDs per year, and allowed nonaggregate target set. `endpoint_join` is an explicit left lookup, preserves original record fields, uses same-year keys only, and requires `allow_provisional=True` to use standard candidates. A mapping with no observation is distinct from null and absent values. No expansion of trade rows occurs.

## Economic indicator contract

The exact captured WDI indicator names and source notes are checked; the captured unit fields are blank, so the interpreted units are explicitly recorded separately in `indicator_semantics.csv`. All observations are same reference year, from the single frozen WDI vintage, not historical information available as of the observation date. Do not use these for retrospective real-time forecasting without vintage information. Annual fiscal/calendar conventions, revisions and country-specific breaks are not resolved by matching year labels. WDI aggregates and candidate aggregates never enter the economy-year-indicator panel.

- BACI `v` is thousand USD, `q` metric tons. Multiply `v` by 1,000 before comparing with current-dollar WDI levels. Do not deflate nominal BACI with CPI or constant GDP without an explicit suitable method. For scale normalization, nominal merchandise flows / same-year positive nominal GDP may describe recorded trade exposure relative to GDP, not domestic consumption or value added. GDP and population must be positive for division; finite zero and negative values are not automatically missing. `scale_positive_gdp_population` is a separate diagnostic.
- GDP + population is a defensible economic-scale diagnostic; real GDP + growth + inflation describe dynamics but are not interchangeable price adjustments. Reserves + current account are external context: stock and flow/ratio are different dimensions. Industry value added is not production capacity. External debt stocks have selective applicability and are not a mandatory baseline. WDI goods-and-services exports/imports are not identical to BACI merchandise flows. All-indicator complete cases are selection diagnostics, not a recommended model.
- Never sum repeated macro observations across trade rows; any macro aggregate must be computed at distinct economy/year grain. No automatic interpolation, carry-forward or zero substitution. Electricity 271600 remains value-only; other quantity-based analysis requires product-specific coverage. Historical comparability restrictions (1999–2000 reporting regime, 2023/2024 endpoint sensitivity, persistent code vs semantic continuity) remain in force.

## Computation and outputs

Use a compact panel keyed `(year, wdi_id, indicator)` and crosswalk keyed `(year, baci_code)`. Per annual ZIP member, stream each original row, check year, raw keys, positive value, and use precomputed availability masks per endpoint. The actual scan computes coverage without materializing WDI values for every trade row; this is equivalent to a nonexpanding left lookup followed by eligibility filtering, not an executed dataframe merge. Original keys and values never change. Exact trade-key uniqueness is inherited from the verified immutable Phase 02C source evidence. Only the 15 overlapping years are scanned; no historical CSV extraction. Pair and product totals are aggregated separately and reconciled with 02C, including all prior coverage rows under the old mapping policy. Use finite nominal-value coverage and actual observed pairs, not products of marginal percentages. All standard historical matches are conditional even after the four reviewed extensions.

| File | Purpose |
|---|---|
| temporal_crosswalk.csv | Active annual original entities, status, source IDs and names, mapping provenance, prior ID, eligibility mask and role-specific recorded trade totals |
| economy_indicator_year.csv | All nonaggregate WDI values and explicit finite/null/absent state, positive-scale flag where applicable |
| indicator_semantics.csv | Exact metadata names/source notes, reviewed unit, basis, valid context and restriction |
| pair_totals.csv | Compact annual directed bilateral counts and monetary totals; enables independent country and bilateral selection diagnostics under any supplied indicator requirement |
| product_selection.csv | All annual HS6 totals; product presence masks for all three endpoint populations and every diagnostic; exact both-endpoint row/value totals for mapping-only, GDP+population, all except debt, all indicators |
| population_coverage.csv | All individual indicators and existing 02C diagnostic bundles plus positive GDP/population; exporter/importer/both rows, value, share, pair count, observed exporter/importer codes and products; delta from 02C |
| summary.json | Snapshot provenance, selected years, bundle bit order (bit n corresponds to bundle_order[n]), rules and checks |
| manifest.json | Registered SHA-256 and byte sizes |

BACI-only = all original records. Exporter-enriched = exporter eligible for requested bundle, regardless of importer eligibility; importer-enriched is symmetric. Both-endpoint = both eligible. Mapping-only requires a supported mapping under the stated scenario; other bundles require all their finite observations (positive as well for the explicit scale diagnostic). These populations overlap, are not disjoint partitions, and their totals must never be added. `product_selection.csv` presence means at least one eligible record, not whole-product coverage. Detailed per-product covered monetary totals are restricted to four focal both-endpoint bundles to avoid a large cube; other bundles have actual product counts and annual monetary coverage. Pair totals do not reconstruct the joint product-pair matrix. Ranking or causal claims are not authorized. The panel values cannot be independently checked against raw WDI from result artifacts alone; the local source reconciliation and source hash verification establish provenance.

## Execution

From `E:\DataAnalytics\Projects\TradeFragility`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
$coverage = Get-Item '.\artifacts\exploration\02c-b3966815882a'
$audit = Get-Item '.\artifacts\exploration\02b-a7d74ccbd56b'
.\.venv\Scripts\python.exe scripts/analyze_integration.py `
    --coverage-run $coverage.FullName `
    --audit-run $audit.FullName `
    --baci-snapshot '202601-2026-11-25T111047.049524_0000-b9540cdc' `
    --wdi-snapshot 'live-snapshot-2026-11-25T104935.943233_0000-d65b43a4' `
    --years 2010 2012 2024
```

Verify pilot using exact reported run directory, `--verify $pilot.FullName --coverage-run $coverage.FullName`. Then repeat without `--years` to scan the full overlap. Verify again with the original coverage run and compress the new full result directory. No need to display the large summary in the terminal. No network calls at execution. No checkpoint/resume. If any validation fails, stop rather than weakening a scientific gate.

Final acceptance is conditional on independent review of the actual outputs, including temporal rules, all 315 prior integration diagnostic rows, conservation of trade records and values, the new actual coverage diagnostics, WDI panel values and scientific scope. Overall readiness remains NOT_ESTABLISHED. Phase 02E is not begun.
