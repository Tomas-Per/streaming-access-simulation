# Proposal

## Why

Define capability specifications for the streaming-access simulation so every change is reviewed against explicit scientific, accounting and reproducibility contracts instead of inferred from scattered code.

## What Changes

- Specify the UK market input, single-period legal-cost diagnostic, multi-period household planner, scenario grid, execution pipeline, saved-result verification, analysis and package-integrity contracts.
- Give each requirement observable acceptance scenarios.
- Document the boundary between supported behavior and out-of-scope interpretations, including empirical prediction, general optimality claims and provider profitability.
- Provide an architectural design and a checklist for implementing this specification.
- Include the OpenSpec initialization and planning artifacts in the repository's integrity inventory.

## Capabilities

### New Capabilities

- `market-data`: canonical market records, identifiers, sources, assumptions, monetary conversion and supported input validation.
- `legal-cost-diagnostic`: single-period least-additional-cost legal access to reachable title subsets, with explicit offer and household restrictions.
- `household-planning`: deterministic full-horizon utility planning, subscriptions, budgets, request outcomes, tie handling and resource bounds.
- `scenario-experiments`: controlled market transformations, household configurations, study design and engineering fixtures.
- `experiment-execution`: job resolution, fresh execution, result envelopes, ledgers, failure reporting and output-directory behavior.
- `saved-result-verification`: frozen-result identity, independent trace replay, ledger reconciliation and exact export reconstruction.
- `result-analysis`: admitted comparisons, outcome and transition metrics, analytical tables, chart data and regression checking.
- `package-integrity`: portable delivery, file hashes, runtime/dependency boundaries, verification workflow and distribution constraints.

### Modified Capabilities

None. This change introduces the first specification baseline.

## Impact

Planning artifacts reside in `openspec/changes/document-simulation-contract/`. The preserved OpenSpec configuration and initialization files will be added to version control, and `INTEGRITY.json` will include hashes for the delivered OpenSpec files.

The specification covers the planned modules under `data/uk_market/` and `experiments/uk_case/`, their tests, `pyproject.toml`, `uv.lock` and the CI workflow. No new service, network dependency, data collection, AI decision layer or commercial platform is introduced.
