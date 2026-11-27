# TradeFragility — N02-H1 historical processing

Development candidate. Full historical execution requires separate authorization.

## Scope

- 1995–2024, all thirty frozen BACI HS92 V202601 annual members.
- Full positive-value merchandise population.
- Original monetary units, identifiers and concentration estimands.
- No WDI or quantity eligibility filter.
- Preserve the accepted four-year pilot and all upstream evidence.
- Retain all twelve pilot scientific qualifications.

## Implementation

Reuse N02-P1 parsing, exact bitmap uniqueness, grouped reductions,
pair aggregation, mathematical validation and source-reference extraction.

Historical market partitions use versioned typed compressed NPZ.
Identifiers are validated against the frozen source reference universe.
Counts are Int64. Numeric statistics are Float64.
Writes receive exact bit-level readback and full mathematical validation.
Loading is pickle-free, with member, header, payload and metadata checks.

The original pilot continues to use gzip CSV.

Neither-endpoint-UAE historical sensitivity covers 2022–2024.
This is a conditional restriction, not corrected global trade.

Historical comparisons cover all 29 adjacent year pairs.
Full and restricted populations are matched at original entity/product grain.
No concentration value is assigned to absent markets.

Annual aggregation, reference extraction, finalization and verification
remain bounded by annual or adjacent-year populations. Small summaries
may accumulate in memory. No entire historical market table is loaded.

The historical storage benchmark's NPZ write time includes readback.

## Verification

126 market partitions; 60 directed-pair partitions;
60 annual reference files; 366 population summaries;
352 adjacent-year historical comparison groups.

Entity-summary inventory is derived from nonempty eligible populations,
not an unexplained hardcoded number.

Source snapshots and accepted upstream runs are verified.
The accepted N02-P1 pilot artifact manifest is checked.
Historical verification does not repeat a raw BACI scan.

A successful historical run is published only after its complete
manifest, summaries, partition inventory and references pass verification.

Publication status: HISTORICAL_COMPLETE_REVIEW_REQUIRED.
Scientific readiness: NOT_ESTABLISHED.

## Scientific boundaries

Observed concentration does not establish dependency, vulnerability,
fragility, supplier indispensability, substitution, causal disruption,
loss, resilience or geopolitical risk.

Nominal USD is not real trade volume. Persistence is retrospective.
Historical reporting comparability and UAE mechanisms remain qualified.
Targeted reference markets do not exhaustively authenticate every raw row.

## Authorization

Development tests may use synthetic data and saved pilot artifacts.
They must not rerun the original pilot.

Historical execution requires --historical and the explicit
--authorize-historical token.

Notebook 02 development remains separately authorized only after
independent historical evidence acceptance. The approved scientific,
research-writing and visualization contracts remain unchanged.
