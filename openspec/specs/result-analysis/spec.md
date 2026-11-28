# result-analysis Specification

## Purpose

Derive comparable outcomes and traceable figures from verified saved cases while keeping model-grid counts, request transitions, adoption, spending and scientific interpretation distinct.

## Requirements

### Requirement: Admit only complete verified saved runs
Analysis SHALL require a completed planned manifest in `saved_trace_replay` mode, exact declared jobs, no failures, matching dataset identity, successful replay/reconciliation flags and hash-linked export/provenance evidence. Summary and paired contrasts SHALL agree with case envelopes. Fresh optimization output SHALL not be admitted directly as equivalent saved-analysis input.

#### Scenario: Completed optimization manifest
- **WHEN** a caller supplies a fresh-run manifest with mode `optimisation`
- **THEN** saved analysis rejects that mode rather than assuming it has the required saved-provenance chain.

#### Scenario: Changed CSV after verification
- **WHEN** a source CSV no longer matches its audited hash
- **THEN** analysis admission fails even if the manifest still says completed.

### Requirement: Fixed cohort partition
Every analyzed study case SHALL have six requests partitioned into `completed_legal`, `completed_unlicensed`, `abandoned` and `pending_right_censored`. Request identities and corresponding titles SHALL agree with the declared cohort. Delay events SHALL not be counted as a fifth terminal state.

#### Scenario: No unlicensed completions but unmet requests
- **WHEN** a case has zero unlicensed completions and positive pending or abandoned demand
- **THEN** tables preserve all four states rather than labeling the case complete legal fulfillment.

### Requirement: Identity-matched request transitions
Each intervention SHALL join to its same-configuration baseline by request identity and matching title, producing six transition records per contrast. Completion providers/offers SHALL remain available for route comparisons. The full study SHALL contain 192 contrasts and 1,152 request-pair records, not that many independent consumers.

#### Scenario: Unchanged aggregate counts but swapped requests
- **WHEN** legal and unlicensed totals remain equal while individual requests change states
- **THEN** request-level transitions preserve the changes even though terminal-count deltas are zero.

### Requirement: Core case and group tables
Analysis SHALL emit `case_results`, `main_profile_results` and `coverage_by_comparison_group` as CSV and JSON. These SHALL contain respectively all 216 cases, the 27 main-profile cases, and counts for the three declared comparison groups. Group coverage SHALL mean experimental-grid coverage, not catalogue availability.

#### Scenario: Main-profile selection
- **WHEN** the main-profile table is generated
- **THEN** it includes the three declared main configurations at all nine scenarios without including sensitivity or engineering cases.

### Requirement: Configuration-level effect counts
`scenario_effect_counts` SHALL contain eight intervention rows comparing each with all 24 same-configuration baselines. Directional counts SHALL count configurations with changed legal/unlicensed outcomes; changed terminal partition SHALL mean a change in at least one terminal-state count. Cash ranges SHALL use intervention-minus-baseline total expenditure.

#### Scenario: Several requests change within one case
- **WHEN** three requests convert to legal access in one configuration
- **THEN** that configuration contributes one to a configuration-level effect count, not three.

### Requirement: Positive-payment unified adoption
`unified_adoption_by_configuration` SHALL contain the 96 configuration-price cases. `purchased` SHALL require at least one strictly positive `O00` subscription charge. Unified completions, positive paid events and summed unified spending SHALL be recorded separately from all household payments and all legal completions.

#### Scenario: Distinguish tariff and total payments
- **WHEN** a household buys the unified service in multiple cycles and also rents a title
- **THEN** the tariff, unified receipts and whole-horizon household expenditure remain separate quantities.

### Requirement: Separate conversion and replacement measures
Unified-case metrics SHALL distinguish baseline legal requests subsequently served by `O00` from baseline unlicensed, abandoned or pending requests subsequently completed legally. The three conversions-to-legal measures SHALL allow any legal intervention route, not only `O00`. These request counts SHALL not be treated as conversion-rate percentages without an explicit denominator.

#### Scenario: Existing free legal route is replaced
- **WHEN** a baseline free legal completion is served by `O00` in the intervention
- **THEN** it counts as existing-legal replacement, not an incremental legal completion or necessarily a displaced paid subscription.

#### Scenario: Conversion through another legal offer
- **WHEN** a baseline unlicensed request becomes legally completed through a non-unified offer in a unified scenario
- **THEN** it counts as unlicensed-to-legal conversion but not as a unified-offer completion.

### Requirement: Unified grid aggregates and discrete bounds
`unified_adoption_grid_counts` SHALL have one row per tested price and count purchasing configurations, those with `baseline_unlicensed_to_legal > 0`, and those with `baseline_legal_replaced_by_unified > 0`. `unified_discrete_price_bounds` SHALL retain each configuration's four-price adoption sequence and highest selected tested price, labeled as a grid bound rather than an exact continuous threshold.

#### Scenario: Adoption at the grid ceiling
- **WHEN** a configuration purchases at GBP 20
- **THEN** its bound is labeled adopted at the grid ceiling rather than an exact willingness-to-pay or profitability break-even estimate.

#### Scenario: Pending conversion does not enter the unlicensed aggregate
- **WHEN** a configuration has pending-to-legal conversions but no unlicensed-to-legal conversion
- **THEN** it contributes zero to `cases_unlicensed_to_legal` even though more requests are legally fulfilled.

#### Scenario: No purchase on the grid
- **WHEN** a configuration purchases at none of GBP 5, 10, 15 or 20
- **THEN** its highest adopted price is empty and its interpretation records no adoption on the tested grid.

### Requirement: Optional-offer objective check
For every unified-price/configuration pair, analysis SHALL check that reported utility is at least the matched baseline utility. This check SHALL not imply universal purchase, strictly higher utility, lower household spending, fewer unlicensed completions or shorter waiting.

#### Scenario: Unchanged utility after offer addition
- **WHEN** a household keeps its baseline choice after `O00` is added
- **THEN** equality satisfies the objective check without inventing an adoption or welfare gain.

### Requirement: One-factor panel accounting
`one_factor_sensitivity` SHALL include each factor's alternative values and its reference value at all nine scenarios, ordered numerically. Its 234 rows SHALL retain cash, waiting and all four terminal outcomes. Repeated reference cases across factor panels SHALL not be counted as additional distinct simulated cases.

#### Scenario: Reference appears in multiple panels
- **WHEN** the reference configuration is displayed under both budget and aversion factors
- **THEN** it remains the same underlying case in the 216-case study.

### Requirement: Exact analytical table inventory
The generator SHALL produce nine CSV/JSON table pairs, including `request_transition_pairs` and the tables defined above. The regression checker SHALL additionally generate the nine-row `reference_case_comparison.csv` without claiming it is a tenth generator table or has a paired JSON file.

#### Scenario: Checker reference comparison
- **WHEN** the checker derives unrestricted-reference comparisons across nine scenarios
- **THEN** cash deltas are relative to that configuration's baseline and unified conversions/replacements remain distinct fields.

### Requirement: Six traceable chart families
Analysis SHALL generate `main_outcomes`, `main_spending`, `main_waiting`, `unified_adoption`, `sensitivity_unlicensed` and `horizon_comparison`, each as PNG, SVG and plotted-data CSV. Figures SHALL carry model-appropriate labels and preserve the table denominators and units.

#### Scenario: Unified chart meaning
- **WHEN** the `unified_adoption` figure is generated
- **THEN** its plotted outcome is unified-offer completions at tested prices for the main profiles, not an estimated purchase probability or continuous demand curve.

#### Scenario: Spending and waiting units
- **WHEN** the main spending and waiting figures are generated
- **THEN** spending is whole-horizon new expenditure in GBP and waiting is request-cycle delay events, not monthly profit or pending-request count.

### Requirement: Figure and reproduction metadata
Figure metadata SHALL record relative asset paths, hashes, plotted row counts and PNG dimensions. Generation SHALL decode each PNG and require dimensions above 1,000 by 500 pixels. Reproduction metadata SHALL record script/input-manifest identities and environment versions, and preserve a matching copy of the analysis source.

#### Scenario: Changed image file after generation
- **WHEN** a figure's bytes no longer match its recorded hash
- **THEN** the checker rejects it even if its filename is correct.

### Requirement: Numerical reference regression
The checker SHALL compare exactly sixteen CSVs: nine generated tables, six plotted-data files and the reference comparison. Header order, row order and every field SHALL match separately stored reference fixtures. It SHALL also check table JSON parity, case/request grids, figure inventory, decodability, hashes and selected verification metadata.

#### Scenario: Extra numerical export
- **WHEN** an unexpected additional CSV appears anywhere in the analysis output
- **THEN** the exact-inventory regression fails rather than silently ignoring it.

#### Scenario: Numerical versus image equivalence
- **WHEN** numerical outputs match and generated figures are structurally valid with consistent hashes
- **THEN** success establishes numerical regression and artifact consistency, not a golden-pixel comparison or automatic visual-semantic review.

### Requirement: Fresh generation and nontransactional failures
Analysis generation SHALL require a fresh output directory and reject existing targets. A failure after creation SHALL be allowed to leave partial artifacts, without a rollback promise. The checker SHALL protect the reference directory while remaining permitted to replace its generated reference-comparison CSV in an analysis directory.

#### Scenario: Existing analysis destination
- **WHEN** generation is asked to use an already existing directory
- **THEN** it rejects the destination instead of overwriting or resuming it.

### Requirement: Conditional scientific interpretation
Analysis SHALL distinguish configurations, cases, repeated request comparisons, adoption, conversion, substitution, waiting, unmet demand and payments. Utility SHALL remain model points rather than welfare, and grid counts SHALL not be presented as population shares, calibrated forecasts, causal estimates, licensing costs, platform profitability or demonstrated commercial viability.

#### Scenario: Report a configuration purchase count
- **WHEN** the result reports how many configurations purchase at a tested price
- **THEN** it describes that synthetic grid rather than estimating the percentage of UK households that would subscribe.
