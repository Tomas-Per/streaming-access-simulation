# saved-result-verification Specification

## Purpose

Reproduce the accepted saved study without optimization by checking exact case identity, path feasibility, payments, utility and exported tables against the frozen package.

## Requirements

### Requirement: Complete and exact saved-source inventory
Saved reproduction SHALL require the complete 216-job study, one run envelope per planned ID, provenance, summary and contrast JSON/CSV, and the three ledger CSVs. Missing/extra artifacts, symlinks, unexpected subdirectories and nonregular files SHALL be rejected. The packaged source SHALL remain distinct from newly generated verification manifests.

#### Scenario: Extra saved case
- **WHEN** the saved-source directory includes an undeclared run file
- **THEN** verification fails rather than silently ignoring it or adding it to the study.

### Requirement: Exact per-run provenance
Provenance SHALL contain one record per planned job with exactly `job_id` and a lowercase 64-character hexadecimal SHA-256. Each hash SHALL match the raw bytes of its run envelope. Duplicate/missing identities or extra provenance fields SHALL fail validation.

#### Scenario: Changed whitespace in a saved envelope
- **WHEN** a saved envelope's bytes change without updating its recorded hash
- **THEN** byte verification fails even if the parsed JSON could describe the same values.

### Requirement: Reconstructed case settings and metadata
Verification SHALL reconstruct each scenario and executed resource settings, then require matching job identity, case metadata, household, dataset and canonical input hashes. Recorded state/transition counts SHALL be actual integers within their declared bounds. This SHALL not imply semantic reconstruction of every descriptive result field or search diagnostic.

#### Scenario: Modified executed budget
- **WHEN** a saved household budget differs from its declared configuration after resource overlay
- **THEN** the envelope is rejected before acceptance as the declared study case.

### Requirement: Independent path replay without optimization
Reproduction SHALL re-evaluate the reported path without invoking optimization, checking cycle order, entitlement history, charges, legal/unlicensed eligibility, waiting, request closure and terminal identity. Replay SHALL use the declared market/settings while remaining separate from the optimizer's transition generator.

#### Scenario: Ineligible unlicensed completion
- **WHEN** a saved action completes unlicensed access for a request without explicit eligibility
- **THEN** replay fails even if the total payment ledger balances.

#### Scenario: Duplicate completion
- **WHEN** a request is acted on after its terminal completion
- **THEN** replay rejects the trace rather than counting another viewing.

### Requirement: Exact cash and utility reconstruction
Replay SHALL independently recompute subscription and transaction cash, budget remainder, consumption values and money/interface/activation/unlicensed penalties, then compare cycle and horizon totals exactly. Contract, source, assumption and offer provenance SHALL be checked along with amounts.

#### Scenario: Balanced cash but altered utility
- **WHEN** a trace retains correct payments but changes a discounted completion value or penalty
- **THEN** replay rejects the score mismatch.

#### Scenario: Correct charge with wrong source identity
- **WHEN** an action has the correct cash amount but altered source or entitlement-assumption identifiers
- **THEN** provenance replay fails rather than accepting cash agreement as sufficient.

### Requirement: Terminal cohort reconciliation
Every declared request SHALL appear once in the terminal cohort, with matching title/arrival identity and a valid state/exit. Legal, unlicensed, abandoned and pending counts SHALL partition the cohort. Pending requests SHALL be within the still-open deferral allowance, and waiting-event counts SHALL remain separate.

#### Scenario: Zero unlicensed demand with pending requests
- **WHEN** the trace has no unlicensed completions but still has pending requests
- **THEN** replay preserves those pending requests and does not report full legal fulfillment.

### Requirement: Independent table reconstruction
Export auditing SHALL reconstruct summaries, paired contrasts and all three ledgers from saved envelopes without using the runner's table-projection helpers. It SHALL compare JSON table content and every ordered CSV header, row and field. A table audit alone SHALL not be described as a new trace replay.

#### Scenario: Same row count with a changed value
- **WHEN** any exported CSV field changes while its row count stays the same
- **THEN** exact reconstruction comparison fails.

#### Scenario: Reordered CSV columns
- **WHEN** columns retain their values but their header order changes
- **THEN** the exported-table comparison fails.

### Requirement: Fresh replay output and source stability
The replay command SHALL reject an existing destination, validate all source cases/tables before creating output, rehash the source inventory, and verify copied file hashes. It SHALL then audit the copied tables and verify package integrity. Source artifacts SHALL not be rewritten as a side effect of reproduction.

#### Scenario: Invalid source hash before copying
- **WHEN** a run hash fails validation
- **THEN** verification fails without creating the requested replay directory.

### Requirement: Replay reports distinguish verification from search
Successful reproduction SHALL identify `saved_trace_replay`, the completed planned grid, zero optimizer calls, replay checks, ledger row counts and exact export verification. Its manifest, verification report and export audit SHALL jointly describe success. New package-manifest hashes SHALL remain separate from unchanged canonical scientific input hashes.

#### Scenario: Complete saved reproduction
- **WHEN** the frozen study passes all source, replay, copy and export checks
- **THEN** the output accounts for 216 cases and 192 contrasts without claiming fresh optimization.

### Requirement: Failure status and scoped writers
An ordinary guarded post-creation replay exception SHALL attempt to persist failed metadata with ledger reconciliation false and re-raise, retaining diagnostic artifacts. Persistence SHALL depend on those writes succeeding; interruptions or storage failures can leave incomplete status. Standalone export audit SHALL be permitted to replace its audit file. Fresh-directory protection SHALL not be generalized to every writer.

#### Scenario: Copy or export audit failure
- **WHEN** an error occurs after replay output creation
- **THEN** the directory can remain for diagnosis, with failed reports when reporting succeeds, and cannot be accepted as a completed verified run merely because its source traces had passed replay.

### Requirement: Verification claims remain bounded
Replay SHALL certify reported-path feasibility and accounting under declared inputs, not newly prove optimality, canonical tie selection, primary-optimal-path counts or empirical validity. Byte hashes SHALL establish consistency with manifests, not signed authenticity. Shared input adapters and partially unchecked descriptive fields SHALL remain acknowledged verification boundaries.

#### Scenario: Interpret successful saved replay
- **WHEN** all saved traces and exports match
- **THEN** the claim is reproducible internal consistency of the saved dataset, not validation of actual household behavior or all possible alternative choices.
