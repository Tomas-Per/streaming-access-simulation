# scenario-experiments Specification

## Purpose

Define the fixed UK case design and controlled counterfactual transformations, keeping scientific parameters, engineering fixtures and hypothetical rights distinct.

## Requirements

### Requirement: Fixed study design
The packaged study SHALL contain 24 configurations crossed with nine scenarios, yielding 216 ordered jobs and 192 intervention-versus-baseline comparisons. Its groups SHALL comprise three main configurations, eighteen one-factor alternatives and three common-cohort horizon configurations. The declared expanded configuration records SHALL be the execution inputs.

#### Scenario: Study grid coverage
- **WHEN** the planned design is loaded
- **THEN** every configuration has one baseline and all eight interventions, with no duplicated, missing or reordered manifest entries.

### Requirement: Main household profiles
The main configurations SHALL be `legal_only_main`, `unrestricted_reference_main` and `ad_intolerant_main`. Each SHALL use the declared six requests, staggered two per cycle over three cycles, with per-cycle GBP 20 budgets, request value 10 and maximum deferral one. Legal-only SHALL disable unlicensed access; ad-intolerant SHALL disallow advertising.

#### Scenario: Reference parameters
- **WHEN** `unrestricted_reference_main` is prepared at baseline
- **THEN** it retains money weight 1, discount 0.8, unlicensed aversion 5, unlicensed effort 1, interface cost 1 and activation cost 1, with explicit unlicensed eligibility for all six requests.

### Requirement: Fixed study starting conditions
All study configurations SHALL start without prepaid holdings or prior provider history, disable annual purchases and use the fewer-unlicensed secondary tie policy. Legal-only and ad-intolerant main profiles SHALL otherwise retain reference settings apart from their declared policy differences. Price scenarios SHALL remain new-subscription comparisons rather than incumbent-retention experiments.

#### Scenario: Initial study entitlement
- **WHEN** a study configuration starts at its first cycle
- **THEN** no historical subscription payment or active prepaid entitlement is imputed to it.

### Requirement: One-factor sensitivity boundary
The eighteen one-factor alternatives SHALL change only their declared scientific factor relative to the reference household. Budgets, request value, money weight, delay discount, unlicensed aversion, interface cost, activation cost and maximum deferral SHALL remain distinct factors. These SHALL be synthetic parameter comparisons, not independently sampled consumers.

#### Scenario: Declared sensitivity values
- **WHEN** the packaged one-factor alternatives are enumerated
- **THEN** their nonreference values are budgets 10/30/50, request values 5/20, money weights 0.5/2, discounts 0.5/1, aversions 0/8/15, interface costs 0/3, activation costs 0/3 and maximum deferrals 0/2.

### Requirement: Common-cohort horizon comparison
Horizon configurations SHALL place all six requests in cycle one and compare horizons one, three and six with GBP 20 budgets per cycle, request value 10 and maximum deferral one. Longer horizons SHALL not add requests or extend the deferral allowance.

#### Scenario: Six-cycle configuration
- **WHEN** the six-cycle common-cohort case is compared with the one-cycle case
- **THEN** their request identities and first-cycle arrivals match, and both use the same utility objective rather than switching the shorter case to a cost diagnostic.

### Requirement: Separate engineering integration cases
The default integration design SHALL contain all nine scenarios for `smoke_all_six_one_cycle` and only baseline for `smoke_three_cycle_two_requests`, totaling ten jobs. These legal-only fixtures SHALL be labeled engineering checks rather than substantive study results.

#### Scenario: Integration comparison count
- **WHEN** the integration suite completes
- **THEN** it produces eight paired comparisons, without inventing interventions for the second fixture or merging smoke cases into the study grid.

### Requirement: Exact engineering-fixture settings
Both engineering fixtures SHALL be legal-only and allow ads. The one-cycle fixture SHALL have one GBP 50 budget, all six arrivals at cycle one, values 10 and maximum deferral zero. The three-cycle fixture SHALL have GBP 20 budgets each cycle, Dune arriving in cycle one and The Bear in cycle three, values 20 and maximum deferral zero.

#### Scenario: Three-cycle smoke cohort
- **WHEN** the three-cycle engineering fixture executes
- **THEN** it evaluates those two requests without adding the four other study requests or borrowing the study's deferral allowance.

### Requirement: Isolated scenario preparation
Scenario preparation SHALL copy household input and replace its contract map with canonical base-plan contracts, adding the `O00` service contract for unified scenarios. Request identities, budgets, horizon, advertising policy, tie rule and initial holdings SHALL remain unchanged. Transformations SHALL preserve the legal-title union. Fixed case loading SHALL require six titles, twelve base offers and one-cycle base subscriptions.

#### Scenario: No accidental rights creation
- **WHEN** a transformation changes how existing legal titles are grouped into plans
- **THEN** the market-wide legal-title union remains unchanged, and the original household object is not mutated.

#### Scenario: Caller contract is replaced in the copy
- **WHEN** a caller supplies a restricted or alternate purchase-contract map
- **THEN** preparation uses canonical contracts in the returned household instead of merging those overrides
- **AND** the original caller object retains its supplied map.

### Requirement: Baseline identity
The baseline scenario SHALL have ID `baseline` and kind `baseline`, without price, catalogue or effort-coefficient changes. It SHALL still receive normal contract population, settings validation and provenance metadata.

#### Scenario: Misnamed baseline
- **WHEN** a baseline-kind scenario is assigned another ID
- **THEN** preparation rejects that mismatch.

### Requirement: Price-only counterfactuals
`price_075` and `price_125` SHALL multiply every listed plan and transaction price by 0.75 and 1.25 respectively, rounding to the nearest penny with half ties upward. All other offer attributes and household effort coefficients SHALL remain unchanged apart from explicit hypothetical-price provenance.

#### Scenario: Rental price transformation
- **WHEN** the GBP 3.49 rental is transformed
- **THEN** its price becomes GBP 2.62 under `price_075` and GBP 4.36 under `price_125`, while a free offer remains zero-priced.

### Requirement: Coverage-only counterfactual
`coverage_anchor` SHALL extend Apple TV plan `O02` to the existing legal-title union while retaining its price, provider, advertising and duration. All other offers SHALL remain available. The added coverage SHALL carry explicit hypothetical licensing assumptions and inherited provenance rather than an observed-rights claim.

#### Scenario: Title previously available only transactionally
- **WHEN** such a title belongs to the pre-intervention legal union
- **THEN** the expanded anchor includes it while its original transaction offers remain present and total legal availability does not expand.

### Requirement: Coordination-only counterfactual
`coordination_half` SHALL multiply interface and subscription-activation coefficients by 0.5 without altering offers, rights or prices. Original and effective coefficients SHALL be recorded separately. Coordination multipliers greater than one SHALL be rejected by the improvement transformation.

#### Scenario: Sensitivity coefficient is halved
- **WHEN** an interface-cost sensitivity household with coefficient 3 receives this scenario
- **THEN** its effective interface coefficient becomes 1.5 rather than being replaced by the reference household's 0.5.

### Requirement: Optional unified-access offer
`unified_5`, `unified_10`, `unified_15` and `unified_20` SHALL add ad-free one-cycle plan `O00` at the respective GBP tariff, covering only the existing legal-title union. Existing alternatives SHALL remain available. The new offer SHALL carry explicit hypothetical-service/licensing provenance and SHALL not impose adoption or a separate coordination-coefficient discount.

#### Scenario: Household declines unified access
- **WHEN** a household's selected plan does not purchase `O00`
- **THEN** its existing legal and eligible unlicensed routes remain available under their unchanged scenario rules.

#### Scenario: Hypothetical rather than observed offer
- **WHEN** `O00` appears in effective-market metadata
- **THEN** its source is the design protocol and its service/licensing assumptions remain explicit, without implying a deployed service or cleared commercial rights.

### Requirement: Scenario evidence and scope
Prepared-case metadata SHALL retain base/effective households and offers, original effort weights, transformations, registries, pre-intervention legal titles, unclassified titles and the playback-tested flag. Packaged scenario rules SHALL not be described as a complete strict schema for arbitrary custom scenario documents.

#### Scenario: Unsupported transformation kind
- **WHEN** a caller supplies an unknown scenario kind
- **THEN** preparation fails rather than silently using baseline.

#### Scenario: Interpret scenario differences
- **WHEN** reported outcomes differ across these controlled scenarios
- **THEN** the differences remain conditional model comparisons, not calibrated causal population effects, observed licensing agreements or profitability estimates.
