# legal-cost-diagnostic Specification

## Purpose

Describe the least additional cost of legal access within one billing cycle, separating coverage, affordability and prepaid entitlement from behavioral utility or unlicensed choices.

## Requirements

### Requirement: Explicit desired basket and budget
The diagnostic SHALL require a nonempty list of unique registered desired-title IDs and a finite nonnegative whole-pence budget. Advertising and new annual-purchase flags SHALL be Boolean, defaulting to true and false respectively. Its budget parser SHALL remain distinct from the planner's stricter numeric-input policy.

#### Scenario: Unknown or repeated requested title
- **WHEN** a desired basket repeats a title or names an unregistered title
- **THEN** the diagnostic rejects it rather than silently deduplicating or extending the catalogue.

#### Scenario: Fractional-penny budget
- **WHEN** the supplied budget does not resolve to a nonnegative integral number of pence
- **THEN** the diagnostic rejects that budget.

### Requirement: Sunk prepaid entitlement
Known prepaid subscription IDs SHALL be unique and identify at most one tier per provider. Their explicit eligible coverage SHALL be available at zero additional cost for this cycle. Prepaid annual entitlement SHALL not require permission to make a new annual purchase.

#### Scenario: Covered prepaid title
- **WHEN** a desired title is covered by an advertising-eligible prepaid plan
- **THEN** the title is reachable without adding that plan's historical payment to basket expenditure.

### Requirement: Provider-tier exclusivity
The diagnostic SHALL exclude another subscription tier at a prepaid provider and reject combinations buying multiple tiers of one provider. Prepaid providers SHALL remain pinned even if their plan contributes no eligible desired coverage. No upgrade or refund SHALL be inferred.

#### Scenario: Incompatible tiers collectively cover the basket
- **WHEN** two mutually exclusive tiers cover different desired titles with no simultaneous alternative
- **THEN** each title can have an eligible route while the complete basket remains infeasible.

### Requirement: Explicit legal routes and advertising eligibility
The diagnostic SHALL use only offered subscription, rental, purchase and free-with-ads coverage intersecting the desired basket. If advertisements are disallowed, only offers with explicitly false advertising metadata SHALL be eligible, including prepaid access. Unknown advertising status SHALL not be treated as ad-free.

#### Scenario: Unknown advertising on a prepaid plan
- **WHEN** advertising is disallowed and the prepaid plan has unknown advertising status
- **THEN** that plan supplies no usable desired-title coverage while its provider remains pinned.

### Requirement: Full-charge additional spending
Each selected new action SHALL incur its full listed charge once for its covered desired-title set. Annual subscriptions SHALL require explicit purchase permission and their full upfront payment. Free eligible actions SHALL cost zero. Rentals and purchases SHALL not establish modeled repeat-viewing ownership value.

#### Scenario: Shared subscription coverage
- **WHEN** one selected subscription covers two desired titles
- **THEN** both titles are covered for one subscription charge, not two charges.

#### Scenario: Annual commitment is disabled
- **WHEN** new annual purchase is disabled and a desired title has only a new annual route
- **THEN** that new route is excluded rather than prorated into a monthly price.

### Requirement: Minimum cost for each exact coverage set
The diagnostic SHALL retain the least-cost nonredundant eligible combination for each attainable exact coverage set, including the empty set where applicable. Equal-cost combinations SHALL favor fewer selected actions, then the lexicographically smaller tuple of selected IDs in input order. It SHALL not assign title preferences or maximize utility.

#### Scenario: Redundant purchase
- **WHEN** removing a selected action leaves total covered titles unchanged
- **THEN** that combination is excluded as redundant, including when the removable action is free.

### Requirement: Separate feasibility and affordability
Complete-basket feasibility SHALL mean all desired titles can be covered simultaneously under offer restrictions. Affordability SHALL additionally require incremental cost no greater than the budget. The diagnostic SHALL retain above-budget minima and return a null complete-basket minimum when no complete combination exists.

#### Scenario: Exact budget boundary
- **WHEN** the cheapest feasible complete basket costs exactly the available budget
- **THEN** it is affordable.

#### Scenario: Feasible but too expensive
- **WHEN** complete coverage exists but its minimum additional cost exceeds the budget
- **THEN** complete coverage is feasible but not affordable, and its minimum cost remains reported.

### Requirement: All affordable maximum-coverage alternatives
Among affordable exact-coverage minima, the diagnostic SHALL report every basket with the greatest number of covered titles. Equal-sized different title sets SHALL remain separate alternatives rather than implying a household preference.

#### Scenario: Two equally large affordable baskets
- **WHEN** different title sets achieve the same maximum affordable title count
- **THEN** both coverage alternatives remain in the output.

### Requirement: Bounded diagnostic enumeration
More than 22 eligible new actions SHALL cause rejection before subset enumeration. Output SHALL distinguish eligible actions, examined subsets, valid nonredundant combinations and retained coverage sets. This count guard SHALL not be presented as a time or memory guarantee.

#### Scenario: Eligible-action limit exceeded
- **WHEN** the diagnostic has 23 eligible new actions
- **THEN** it raises an error instead of returning an approximate or partial minimum.

### Requirement: Auditable diagnostic output
Output SHALL retain household input, dataset identity, input-file hashes, assumptions, prepaid entitlement, exclusions and route provenance. Basket records SHALL distinguish covered/missing titles and incremental spending. A prepaid route's displayed list charge SHALL not be counted as a new payment.

#### Scenario: No eligible route
- **WHEN** a desired title is absent from the union of eligible new and prepaid routes
- **THEN** it appears in the no-eligible-route diagnostic without being reclassified as unlicensed consumption or abandonment.

### Requirement: Diagnostic scope and invocation
The standalone diagnostic SHALL accept a household file, an optional market file and an optional output file, printing JSON when no output file is supplied. A requested output file SHALL be written without a no-overwrite guarantee. Results SHALL remain single-cycle legal-cost diagnostics, not predicted household choices.

#### Scenario: Comparing with the household planner
- **WHEN** a diagnostic basket is compared with a one-cycle utility-planner result
- **THEN** equal objectives or identical choices are not asserted, including for multi-title transactions charged once by this diagnostic but per request by the planner.
