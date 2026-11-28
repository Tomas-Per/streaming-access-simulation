# Tasks

These are implementation tasks. The proposal and eight capability deltas define the target contracts. Start these tasks after explicit approval to apply the baseline. Do not change runtime behavior, scientific inputs or saved/reference outputs to satisfy documentation.

## 1. Implement the input and choice-model contracts

- [x] 1.1 Implement the reviewed `market-data`, `legal-cost-diagnostic` and `household-planning` requirements under `openspec/specs/`, preserving purpose statements and every accepted scenario; verify exact requirement/scenario coverage against these deltas and strict OpenSpec validation.
- [x] 1.2 Verify the implemented core contracts with both `uv run python -m unittest discover -s data/uk_market/cost_diagnostic -p 'test_*.py'` and `uv run python -m unittest discover -s data/uk_market/behaviour_engine -p 'test_*.py'`; retain the design's evidence map and record any source-derived boundary without a dedicated test rather than claiming new test coverage.

## 2. Implement the scenario and execution contracts

- [x] 2.1 Implement `scenario-experiments` and `experiment-execution` under their main capability paths; verify that the documented 24-configuration/nine-scenario grid, ten engineering jobs, transformation isolation and failure semantics match the protocol, manifests and runner.
- [x] 2.2 Verify these contracts with `uv run python -m unittest discover -s experiments/uk_case -p 'test_*.py'` and a fresh integration run using the design's recipe; confirm ten completed cases, eight paired contrasts, successful replay/accounting and an explicit engineering purpose.

## 3. Implement reproduction, analysis and delivery contracts

- [x] 3.1 Implement `saved-result-verification`, `result-analysis` and `package-integrity` under their main capability paths; verify preservation of positive-payment adoption, any-legal-route conversions, four terminal states, scoped non-overwrite rules and the distinction between replay consistency and optimality/empirical validity.
- [x] 3.2 Refresh only integrity entries for approved documentation paths, retaining all existing non-document hashes; verify the package-integrity test suite passes and the canonical market/protocol/resource input hashes remain unchanged.
- [x] 3.3 Execute saved replay, analysis generation and numerical-reference checking in fresh output directories using the design's recipe; verify 216 cases, 192 contrasts, zero optimizer calls during replay, all sixteen numerical CSV comparisons and six generated chart families, without replacing packaged references.

## 4. Cross-capability acceptance

- [x] 4.1 Run strict OpenSpec validation and compare the proposal's eight capability paths with the actual main-spec collection; verify no missing capability, placeholder purpose or requirement without a trigger/outcome scenario, and resolve documentation-only review corrections before completion.
- [x] 4.2 Run `uv run ruff check .` and `uv run ruff format --check .`, inspect the final diff and compare protected file hashes with the pre-adoption baseline; verify no algorithm, dependency, market, protocol, job, resource, saved-solution or numerical-reference change, and no credentials, local absolute paths or unrelated private material in delivered artifacts.

## Workflow follow-up

- Archive the change only after implementation tasks and review requirements are complete and archiving is explicitly requested. Do not mark archiving complete merely because planning artifacts exist.
- After archive moves the change artifacts, refresh the corresponding documentation integrity paths, run strict validation and integrity checking, and confirm the scientific bytes remain unchanged.
