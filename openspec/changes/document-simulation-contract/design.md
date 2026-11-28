# Design

## Context

See `proposal.md` for the motivation and capability boundaries. This specification defines eight cohesive capability contracts for a deterministic Python research package, one accepted UK market dataset, saved case envelopes and numerical regression tables.

The runtime targets two objectives: a single-period diagnostic to minimize additional legal-access spending, and a multi-period planner to maximize configured household utility across the horizon. Saved-result reproduction replays existing solutions instead of invoking that optimization again. The distinction must remain explicit throughout the specification.

## Goals / Non-Goals

**Goals:**

- Define observable contracts at eight cohesive capability boundaries, with acceptance scenarios for successful inputs, rejected inputs and important model limits.
- Ground the design in planned module structure, tests, protocol and artifact layout, recording validation boundaries honestly.
- Make adoption into `openspec/specs/` a straightforward operation with reproducible checks and no scientific migration.
- Keep the package self-contained and ensure the new planning documents participate in delivered-file integrity checking.

**Non-Goals:**

- Redesign the planner, its tie policies, eligibility rules, monetary representation or file schemas.
- Expand the market, refresh offers, change parameters, rerun the full optimization grid or replace saved outputs.
- Add an AI decision layer, web service, consumer-facing application, live provider integration or new empirical study.
- Turn engineering tests into empirical validation, a proof of global optimality over arbitrary inputs, or an industry revenue/profit forecast.
- Change access permissions or assign a software licence.

## Decisions

### 1. Define capabilities through a reviewable change

Use `ADDED Requirements` because this is the first specification of these capabilities. "Added" describes new specification coverage, not new runtime functionality. Keep all eight deltas inside this change until explicit approval to apply/sync them. Do not copy deltas into the main specification collection during proposal creation.

Alternative considered: write main specifications immediately. That bypasses the selected proposal workflow and makes an unreviewed baseline look adopted. Alternative considered: skip specifications as a documentation-only change. That would not satisfy the purpose of establishing the first behavioral contract.

### 2. Separate contracts from implementation evidence

Requirements describe inputs, outcomes, errors, compatibility boundaries and interpretation limits. Internal algorithm choices and source/test anchors belong in this design rather than becoming accidental public API commitments. The source remains the authority for what the baseline currently implements; a missing guard is recorded as a boundary, not silently turned into a claimed guarantee or a code change.

The planned implementation map is:

| Capability | Implementation and data evidence | Verification evidence |
| --- | --- | --- |
| `market-data` | `data/uk_market/market_data.py`, `data/uk_market/market.json` | market-document tests in `data/uk_market/behaviour_engine/test_engine.py`, canonical diagnostic tests and `experiments/uk_case/test_public_export.py` |
| `legal-cost-diagnostic` | `data/uk_market/cost_diagnostic/model.py` | `data/uk_market/cost_diagnostic/test_model.py` |
| `household-planning` | `data/uk_market/behaviour_engine/engine.py`, `examples/household.json` | `data/uk_market/behaviour_engine/test_engine.py`, `data/uk_market/behaviour_engine/oracle.py` |
| `scenario-experiments` | `experiments/uk_case/case_adapter.py`, `experiments/uk_case/inputs/` | `experiments/uk_case/test_cases.py`, `experiments/uk_case/test_public_export.py` |
| `experiment-execution` | `experiments/uk_case/run_cases.py` | `experiments/uk_case/test_cases.py`, bounded integration suite |
| `saved-result-verification` | `data/uk_market/behaviour_engine/replay.py`, `experiments/uk_case/verify_saved_results.py`, `experiments/uk_case/audit_saved_tables.py` | replay, tampering and export-column tests in the engine and experiment test suites |
| `result-analysis` | `experiments/uk_case/analyse_results_complete.py`, `experiments/uk_case/expected_analysis/` | `experiments/uk_case/check_analysis.py` and saved study reproduction |
| `package-integrity` | `experiments/uk_case/case_adapter.py`, `INTEGRITY.json`, `pyproject.toml`, `uv.lock`, `README.md`, `.github/workflows/checks.yml` | package-integrity and portability tests in `experiments/uk_case/test_public_export.py` |

All paths in this map are relative to the repository root. Tests establish their exercised cases; they do not prove every possible input meets a broader property.

Alternative considered: mirror every function in a requirement. That would overconstrain refactoring and bury externally visible behavior. Alternative considered: cite only the README. That would miss important accounting, validation and failure-path details.

### 3. Define the pipeline and independence boundaries

The dependency flow is:

```text
canonical market
  +-- single-period legal-cost diagnostic
  +-- protocol + scenario adapter + resource limits
        +-- household planner -> trace + cash/subscription/request ledgers
              +-- trace replay + ledger reconciliation -> case envelope
                    +-- saved-result identity and export verification
                          +-- admitted analytical comparisons
                                +-- CSV tables + chart data + figures
                                      +-- numerical reference comparison
```

Replay does not call the optimizer. It still shares input representations and scenario preparation with execution. Export auditing reconstructs ledger tables independently of the runner's table-building helpers. Small-market oracle comparisons test a different search route on bounded fixtures. These are complementary software checks, not interchangeable evidence or behavioral validation.

Alternative considered: describe the entire pipeline as fully independent verification. Shared parsing and preparation make that stronger claim inaccurate.

### 4. Specify separate accounting units

Keep films/seasons, requests, offers, providers, configurations, scenarios and case counts distinct. Keep tariff per paid period distinct from total household spending and new-service receipts. Keep legal completions distinct from requests actually served through the unified offer. Identify conversions and substitutions by request identity against the same configuration's baseline, rather than subtracting unrelated aggregate totals.

Use exact monetary and scoring conventions. Do not change input formatting or rounding while documenting them. Preserve pending-at-horizon and abandoned outcomes as separate categories. Treat zero unlicensed viewing as one outcome, not proof that every request was fulfilled legally.

Alternative considered: a single general "piracy reduction" outcome. It would hide unmet demand, displaced legal routes and payment timing that the implementation already distinguishes.

### 5. Retain the target environment and delivery contract

The reference interpreter is Python 3.11. The declared supported interpreter range and dependency groups remain in `pyproject.toml`, with exact dependency resolution in `uv.lock`. The core solver uses the standard library, while optional analysis dependencies supply chart generation. OpenSpec is a planning tool, not a new solver runtime dependency.

Add delivered OpenSpec files to the root integrity map while retaining every existing entry and hash. The integrity manifest excludes itself to avoid self-reference. Canonical input hashes and saved-result provenance continue to bind the same scientific bytes. A new package-manifest hash is expected after adding documents; it must not be presented as a change to the market or saved solutions.

The integrity validator requires the scientific/code trees and validates every listed file. It is not a general scanner that automatically requires every new repository document. Including the planning documents is an explicit packaging decision here.

Alternative considered: omit documentation from the map to avoid maintenance. That would leave the delivered specification outside the package's existing file-verification convention.

### 6. Preserve observable edge behavior without strengthening validation

The planner's exact canonical final tie key compares the full sequence of cycle keys. Each cycle key contains the purchased-plan-ID tuple in sorted provider order, followed by `(request_id, route_key)` pairs in request-ID order. Route keys are `0_free:<id>`, `0_subscription:<id>`, `1_rent:<id>`, `2_buy:<id>`, `3_delay`, `4_abandon` and `5_unlicensed`. Thus otherwise tied delay and abandonment select delay. This can change the pending/abandoned partition and is observable behavior, not a proof supplied by replay. Evidence: ranking, request-menu and canonical-key construction in `data/uk_market/behaviour_engine/engine.py`, with `test_terminal_pending_not_abandoned` in the engine tests.

Standalone defaults and household contract/prepaid requirements belong to the planner contract. The case adapter separately replaces copied household contract maps with canonical contracts. Household contract identity is not universally cross-validated against the market registry. Generic household/scenario objects are not closed schemas; document only actual validation. Evidence: settings in `engine.py` and preparation in `experiments/uk_case/case_adapter.py`.

Suite preflight does not extend to direct preparation, design loading or single-case execution. Design loading checks the ordered grid, whereas direct single-case execution does not require the supplied job to belong to that grid. The resource overlay still requires a valid full study map for engineering or diagnostic jobs. Status and verification JSON are written, while explicit JSON readback compares case envelopes and the summary/contrast tables. Failure reporting is best effort when storage or interruption prevents the report itself from being persisted; incomplete or running output is not success. Evidence: execution, suite lifecycle and resource overlay in `experiments/uk_case/run_cases.py` and `case_adapter.py`, and replay failure handling in `verify_saved_results.py`.

Unified grid counts specifically count configurations with unlicensed-to-legal transitions and configurations with existing-legal replacement by the unified offer. Pending/abandoned conversions remain separate request-level measures. Integrity path validation rejects characters below U+0020, not every Unicode control character. Stronger definitions or guards would require a separately authorized behavior change. Evidence: grid aggregation in `analyse_results_complete.py` and safe-relative-path validation in `case_adapter.py`.

## Risks / Trade-offs

- **Accidental new promises:** concise prose can claim validation the implementation does not perform. Mitigation: inspect the relevant code and tests, separate packaged-data constraints from generic input APIs, and use concrete acceptance scenarios.
- **Documenting an implementation limitation:** a baseline can make an existing behavior appear endorsed. Mitigation: state support boundaries and propose any behavioral repair separately instead of changing scientific behavior within documentation work.
- **False optimality or behavioral claims:** replay and example-oracle success can be overstated. Mitigation: name the exact verification layer and retain interpretation limits.
- **Stale evidence:** line numbers and test counts change as the project develops. Mitigation: use repository-relative files and semantic anchors; treat execution counts as verification results, not permanent public API requirements.
- **Specification drift:** OpenSpec's file-existence status does not establish semantic completeness. Mitigation: reconcile the proposal's capability set against actual spec files and validate every requirement/scenario, then review the cross-capability accounting definitions.
- **Overwriting outputs:** fresh checks could collide with existing artifacts. Mitigation: use fresh directories, preserve saved inputs/results and compare protected file hashes before publication.

## Migration Plan

1. Review the proposal, all capability deltas, source/test evidence and acceptance checklist. No runtime or dataset migration occurs.
2. Only after explicit apply/sync authorization, add the approved baseline to the main specification collection, resolving any review corrections without unapproved implementation changes.
3. Run strict OpenSpec validation and the bounded verification recipe below. Refresh integrity entries for any specification paths changed by adoption or later archiving.
4. Confirm protected runtime, input, result and reference-table bytes remain unchanged. Review exactly the intended documentation and manifest changes before publication.
5. Rollback of this baseline removes only the newly added specification documents and their integrity entries. Preserve the existing OpenSpec initialization and scientific package.

### Verification recipe

Run from the repository root after setting up the locked environment. Choose a new output prefix if these directories already exist.

```sh
uv sync --locked --extra analysis
uv run ruff check .
uv run ruff format --check .
uv run python -m unittest discover -s data/uk_market/cost_diagnostic -p 'test_*.py'
uv run python -m unittest discover -s data/uk_market/behaviour_engine -p 'test_*.py'
uv run python -m unittest discover -s experiments/uk_case -p 'test_*.py'
uv run python experiments/uk_case/run_cases.py --suite integration --output-dir outputs/spec-review/integration
uv run python experiments/uk_case/verify_saved_results.py --output-dir outputs/spec-review/replayed
uv run python experiments/uk_case/analyse_results_complete.py outputs/spec-review/replayed outputs/spec-review/analysis
uv run python experiments/uk_case/check_analysis.py outputs/spec-review/analysis
openspec validate document-simulation-contract --strict
```

Successful replay and regression checks do not imply that the full study was freshly optimized. Full planned execution remains a separate, explicitly chosen resource-intensive operation.
