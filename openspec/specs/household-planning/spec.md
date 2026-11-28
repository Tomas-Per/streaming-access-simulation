# household-planning Specification

## Purpose

Define deterministic, full-horizon household choices under explicit market, preference and entitlement assumptions, with auditable payments, request outcomes and computational limits.

## Requirements

### Requirement: Supported planning horizon and request cohort
The planner SHALL accept horizons of one through six cycles with one budget per cycle and one through eight unique requested titles. Request IDs SHALL be unique and truthy, title IDs registered, arrivals integer cycles within the horizon, and maximum deferral an integer from zero through six. The future-market token SHALL be `frozen_snapshot_assumption`.

#### Scenario: Repeated title or out-of-range arrival
- **WHEN** a household requests the same title twice or places an arrival outside its horizon
- **THEN** planning rejects the configuration rather than modeling repeat viewing or post-horizon arrivals.

### Requirement: Exact preference and budget inputs
Planner monetary and preference inputs SHALL reject Booleans, floating-point values, negative values, slash-form fractions and reduced denominators above 1,000,000. Cash inputs SHALL resolve to whole pence; the delay discount SHALL lie between zero and one. Policy flags SHALL be Boolean. This SHALL not imply exhaustive validation of every household field or container.

#### Scenario: Unsupported fractional penny
- **WHEN** a cycle budget is `"0.001"`
- **THEN** planning rejects it instead of rounding it into a spendable amount.

#### Scenario: Extra descriptive household metadata
- **WHEN** valid household settings include an extra descriptive field
- **THEN** that field can remain in echoed input without being treated as a validated behavioral parameter.

### Requirement: Optional request and policy defaults
When omitted, request maximum deferral SHALL default to one cycle and advertising permission to true. Annual-purchase permission, legal-only policy and reversed unlicensed tie preference SHALL default to false. Omitted unlicensed eligibility SHALL provide no unlicensed routes.

#### Scenario: Omitted deferral and unlicensed list
- **WHEN** a valid household omits request maximum deferral and the unlicensed-request list
- **THEN** one cycle of deferral is allowed, but no request acquires an unlicensed route merely because legal-only defaults to false.

### Requirement: Optional preference defaults
Omitted preferences SHALL default to money weight 1, delay discount 0.8, unlicensed aversion 5, unlicensed effort 1, legal-interface cost zero and subscription-activation cost zero. These standalone defaults SHALL remain distinct from the fixed study's explicit coefficients.

#### Scenario: No supplied interface or activation cost
- **WHEN** a standalone household omits both coefficients
- **THEN** its selected legal providers and subscription activations incur no interface or activation utility penalty.

### Requirement: Optional entitlement and resource defaults
Omitted initial prepaid holdings and previous-provider history SHALL default to empty collections, and purchase-contract assumptions to an empty mapping. Standalone search bounds SHALL default to 100,000 states and 2,000,000 transitions. Defaults SHALL not be described as exhaustive validation of supplied container types.

#### Scenario: No supplied holdings or contracts
- **WHEN** a standalone household omits initial entitlement, provider history and purchase-contract assumptions
- **THEN** it starts without prepaid access or provider history and cannot purchase a subscription until a contract assumption is supplied.

### Requirement: Known schedule and frozen market
Planning SHALL consider the complete declared request schedule and the unchanged scenario market across the horizon. Explicit coverage SHALL determine legal entitlement. Viewing-hour capacity, endogenous rights or price changes, repeated consumption and persistent ownership value SHALL not be inferred.

#### Scenario: Purchase before a later arrival
- **WHEN** a subscription can cover a future unresolved request and an earlier-cycle purchase is feasible
- **THEN** the planner can consider that purchase without completing the request before arrival.

### Requirement: Sunk initial entitlement and explicit new contracts
Initial prepaid plans SHALL retain their supplied paid-through cycles without a new debit, with at most one initial tier per provider. Buying or renewing a plan SHALL require a supplied household contract assumption. Previously held providers SHALL affect provider history rather than create current entitlement.

#### Scenario: Prepaid entitlement expires
- **WHEN** an initially prepaid plan's paid-through cycle ends
- **THEN** later subscription viewing requires renewed or alternative valid entitlement, not indefinite free access.

#### Scenario: Missing purchase contract
- **WHEN** no household contract assumption is supplied for a plan
- **THEN** that plan cannot be newly bought or renewed, even if an initial prepaid entitlement could be consumed.

### Requirement: Initial entitlement assumption metadata
Each initial prepaid entry SHALL identify a known plan, supply truthy `assumption_id` and `statement` values, and specify an exact-integer paid-through cycle from zero through 10,000. A purchase-contract entry SHALL not be required merely to consume initial prepaid entitlement.

#### Scenario: Missing prepaid evidence
- **WHEN** an initial entry supplies only a plan ID and expiry, omitting its assumption metadata
- **THEN** the planner rejects it instead of accepting unsupported prepaid entitlement.

### Requirement: Household purchase-contract boundary
Each supplied household contract entry SHALL be keyed by a known plan ID with truthy `id` and `statement` values. Those supplied modeling assumptions SHALL remain separate from the market document's registered contract identity, without cross-validating the household ID or statement against the market registry.

#### Scenario: Explicit household contract differs from market contract
- **WHEN** a valid household supplies a purchase-contract ID different from the market's registered contract for that plan
- **THEN** the standalone planner accepts that explicit household assumption and carries its identity into the purchase event.

### Requirement: Provider exclusivity and paid duration
An active plan SHALL prevent overlapping purchases of another tier at its provider and early duplicate renewal. A valid purchase SHALL charge the full listed amount and cover its declared duration starting in the purchase cycle. New annual purchases SHALL require permission; boundary tier switches after expiry SHALL remain possible.

#### Scenario: Annual payment exceeds the current budget
- **WHEN** the annual charge exceeds current-cycle cash even though its monthly equivalent would fit
- **THEN** the annual purchase is infeasible rather than prorated or financed.

#### Scenario: Covered requests share a plan
- **WHEN** several requests are completed through the same active subscription
- **THEN** they share its charge and have zero subscription-view debit at request level.

### Requirement: Subscription event accounting
Paid subscription events SHALL be classified as renewal when the provider was active in the preceding state, otherwise rejoin if previously held, otherwise new. New and rejoin SHALL count as activations. Dropping a previously active provider SHALL create a zero-charge non-renewal. Initial prepaid providers SHALL seed preceding-state history, including accepted expiry-zero inputs.

#### Scenario: Return after a gap
- **WHEN** a previously held provider is bought after a cycle without active entitlement
- **THEN** the event is rejoin and incurs an activation, not renewal.

#### Scenario: Tier switch at an uninterrupted boundary
- **WHEN** the prior provider remains active through a newly purchased tier after expiry
- **THEN** the event is renewal and is not an additional activation.

### Requirement: Legal completion and advertising eligibility
An arrived unresolved request SHALL be legally completed only by an active covering subscription or a covering rent, buy or free-with-ads offer. If advertising is disallowed, only explicitly ad-free offers SHALL serve it. Transaction cash SHALL be charged per request selecting the offer, including an offer listing multiple titles.

#### Scenario: Unknown advertising status
- **WHEN** an ad-intolerant household has an active prepaid plan with unknown advertising status
- **THEN** the plan cannot serve legal viewing even though its entitlement remains active and locks its provider tier.

### Requirement: Explicit unlicensed-access gate
Unlicensed completion SHALL be available only when `legal_only` is false and the request ID is explicitly in `unlicensed_requests`. It SHALL have zero modeled cash cost and the specified aversion-plus-effort penalty. A missing legal route SHALL not automatically establish unlicensed availability.

#### Scenario: Legal-only household
- **WHEN** a legal-only household cannot afford a requested title
- **THEN** unlicensed completion remains unavailable regardless of the aversion coefficient.

### Requirement: Request actions and terminal closure
Each arrived unresolved request SHALL receive one action per cycle. Legal completion, unlicensed completion and abandonment SHALL close it permanently. Delay SHALL be allowed only while request age is less than maximum deferral, counted from arrival rather than reset each cycle.

#### Scenario: Deferral deadline reached
- **WHEN** an unresolved request reaches its maximum deferral age
- **THEN** it must complete or be abandoned and cannot be delayed again.

### Requirement: Right-censored demand and waiting
At horizon end, still-unresolved requests within their deferral allowance SHALL be `pending_right_censored`, with no invented completion or terminal reward. All requests SHALL partition into completed legal, completed unlicensed, abandoned and pending states. Delay events SHALL count request-cycle actions, not distinct pending requests.

#### Scenario: Final-cycle waiting remains allowed
- **WHEN** a final-cycle request is delayed within its deferral allowance
- **THEN** it remains pending with a null exit cycle rather than becoming abandoned.

### Requirement: Independent hard cycle budgets
Subscription and transaction cash together SHALL not exceed that cycle's budget. Unused budget SHALL not roll forward, and borrowing, early-cancellation refunds and end-horizon refunds SHALL not be introduced. Utility penalties SHALL remain distinct from cash debits.

#### Scenario: Later purchase exceeds later budget
- **WHEN** a purchase exceeds the current budget but could be financed by unused earlier cash
- **THEN** that purchase is still infeasible.

### Requirement: Discounted consumption and total utility
The planner SHALL maximize the horizon sum of consumption value minus money, legal-interface, activation and unlicensed penalties using exact arithmetic. Completion value SHALL be request value times delay discount raised to age at completion. Waiting and abandonment SHALL have zero consumption value and no separate wait fee or terminal penalty.

#### Scenario: Delayed completion
- **WHEN** a request of value 10 completes one cycle after arrival at discount 0.8
- **THEN** its consumption contribution is 8 before penalties, discounted once rather than once per intermediate action.

### Requirement: Distinct utility penalty units
Money penalty SHALL equal money weight times new cash expenditure in GBP. Interface penalty SHALL count distinct providers used for legal completion per cycle. Activation penalty SHALL count new/rejoin events. Unlicensed penalty SHALL equal aversion plus effort per unlicensed completion. These penalties SHALL not receive the consumption delay discount.

#### Scenario: Several legal actions at one provider
- **WHEN** several titles are completed legally at one provider in a cycle
- **THEN** that provider incurs one interface penalty, while buying a subscription without viewing incurs no interface penalty by itself.

### Requirement: Deterministic secondary selection
Equal primary utilities SHALL be resolved by lower total cash, then fewer unlicensed completions unless the reversed tie preference is enabled, then fewer activations, then the canonical plan/action ordering. Reversing unlicensed tie preference SHALL not override a difference in primary score or spending.

#### Scenario: Reverse unlicensed preference
- **WHEN** two plans tie on utility and cash but differ in unlicensed completions
- **THEN** the configured unlicensed tie preference determines their ordering before activation and canonical criteria.

### Requirement: Canonical final tie ordering
After earlier selection criteria tie, the planner SHALL choose the lexicographically smallest full-horizon sequence. Within a cycle, purchased plan IDs in sorted provider order SHALL precede request/route pairs in request-ID order. Route keys SHALL preserve the declared canonical order of free access, subscription viewing, rent, buy, delay, abandon and unlicensed access, including offer IDs within legal-route keys.

#### Scenario: Tied final-cycle waiting and abandonment
- **WHEN** a one-cycle request has no eligible completion route, may defer, and waiting and abandonment tie on all preceding criteria
- **THEN** the planner selects delay
- **AND** the request is pending-right-censored with null exit cycle rather than abandoned.

### Requirement: Search diagnostics and hard count limits
The result SHALL report states, transitions, cache diagnostics and primary-score-optimal path count before secondary tie-breaking. State and transition bounds SHALL be positive integers no greater than 4,000,000 and 320,000,000 respectively. Exceeding a bound SHALL fail without reporting a partial optimum; the bounds SHALL not be advertised as elapsed-time or memory guarantees.

#### Scenario: Count budget exhausted
- **WHEN** planning exceeds its configured state or transition bound
- **THEN** it raises an error rather than returning a feasible-so-far result as optimal.

### Requirement: Auditable planning result
Results SHALL preserve input settings, dataset/hash provenance, assumptions, per-cycle entitlement and payment ledgers, request actions, score components, terminal identities/counts and totals. Shared subscription charges SHALL remain separate from per-request transaction debits. Cash SHALL be serialized as two-decimal GBP text and score fields as decimal text.

#### Scenario: Reconcile a cycle
- **WHEN** a cycle contains subscription purchases and rentals
- **THEN** subscription and transaction subtotals sum to its cash spending and remaining budget equals its budget minus that spending.

### Requirement: Standalone invocation and audit boundary
The standalone planner SHALL accept household and output paths with an optional market path, audit the resulting trace against that market before writing JSON, and print a compact summary. It SHALL not promise existing-file protection for the output. Trace audit SHALL establish path feasibility and accounting, not re-prove optimality or canonical tie selection.

#### Scenario: Successful replay interpretation
- **WHEN** a produced trace passes the accounting replay
- **THEN** the result is described as internally consistent under the declared assumptions, not empirically validated household behavior or welfare.
