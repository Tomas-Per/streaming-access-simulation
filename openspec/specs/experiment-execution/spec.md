# experiment-execution Specification

## Purpose

Define reproducible fresh execution of the declared study and engineering suites, including job resolution, output accounting, bounded failures and the distinction from saved-result replay.

## Requirements

### Requirement: Safe and exact job identities
Each declared job SHALL contain exactly `id`, `configuration_id` and `scenario_id`, with nonempty identifiers matching `[A-Za-z0-9][A-Za-z0-9_.-]*`. Its ID SHALL equal `<configuration_id>__<scenario_id>`, and its references SHALL agree with the selected configuration and scenario.

#### Scenario: Unsafe or mismatched job
- **WHEN** a job contains a path separator or references another scenario than the one supplied
- **THEN** execution rejects it rather than selecting a different case or writing through that identifier.

### Requirement: Ordered manifest and suite resolution
Fresh execution SHALL support `integration` and `planned`, defaulting to integration. The selected manifest SHALL equal the expected ordered job list with unique configurations/scenarios, the canonical baseline and matching dataset identity. Planned mode SHALL require the complete 24-by-nine grid; integration SHALL require its declared ten-job subset.

#### Scenario: Correct count but incorrect order
- **WHEN** a study manifest has all 216 jobs but in a different order than the declared configuration-major/scenario-minor product
- **THEN** design validation fails before suite output is created.

### Requirement: Declared per-job resource limits
The study resource map SHALL cover exactly the planned IDs with integer state/transition limits within planner bounds. All jobs, including engineering/diagnostic cases, SHALL require that complete map to validate. Study jobs SHALL use declared bounds; other jobs SHALL retain supplied bounds or default to 100,000 states and 2,000,000 transitions. Resource overlay SHALL not alter scientific parameters.

#### Scenario: Incomplete resource map
- **WHEN** the resource map omits a planned job or supplies a Boolean limit
- **THEN** execution rejects the map even for an engineering or diagnostic job that would otherwise receive default limits.

### Requirement: Fresh destination and package preflight
Suite execution SHALL reject an existing output path, verify the frozen package and load the design before creating a new output directory. Without an explicit destination it SHALL use a timestamped suite directory. It SHALL not resume or overwrite an existing suite.

#### Scenario: Existing output
- **WHEN** the selected output directory already exists
- **THEN** execution fails without replacing its files.

### Requirement: Verified case envelope
A successful case SHALL include exactly `job`, `purpose`, `case_metadata`, `engine_result`, `trace_replay` and `ledger_reconciliation`. Execution SHALL prepare the scenario, apply resource limits, optimize, replay the trace and reconcile ledgers before accepting the case. Effective metadata SHALL describe the settings actually executed.

#### Scenario: Tampered or inconsistent accounting
- **WHEN** the produced trace fails replay or reconciliation
- **THEN** no successful case envelope is accepted for that job.

### Requirement: Direct case execution boundary
Direct case execution SHALL validate supplied references, prepare and audit a case, and return an engineering-purpose envelope without enforcing packaged-grid membership, running integrity preflight or writing files. Suite execution SHALL add grid admission and suite-purpose assignment. Direct preparation, design loading and case execution SHALL not imply frozen-package preflight.

#### Scenario: Valid diagnostic case outside the manifests
- **WHEN** a caller directly executes a valid tiny case whose ID is absent from both manifests
- **THEN** it can return a replayed and reconciled engineering envelope without implying packaged-grid membership or package-integrity preflight.

### Requirement: Distinct fresh-execution purpose
Fresh suites SHALL identify their mode as `optimisation`, with engineering purpose for integration and conditional-case-study purpose for planned execution. They SHALL not claim zero optimizer calls or identify themselves as saved-trace replay. Fresh execution SHALL not be described as automatically generating the saved provenance package or analysis figures.

#### Scenario: Ten-case smoke run
- **WHEN** the integration suite succeeds
- **THEN** its outputs are engineering evidence and do not replace the frozen study dataset.

### Requirement: Output files and ordered schemas
Successful suites SHALL produce one JSON envelope per job, an execution manifest, verification metadata, summary and paired contrasts in JSON/CSV, and cycle, subscription and request-action ledgers in CSV. JSON readback SHALL compare case envelopes, summary and paired contrasts. CSV checks SHALL compare every ordered header, row and field. Status/report JSON SHALL not be claimed to receive the same readback comparison.

#### Scenario: Empty table retains its schema
- **WHEN** a valid exported ledger has no rows
- **THEN** its CSV still contains its declared nonempty header rather than becoming an untyped empty file.

### Requirement: Nonduplicated cash and event accounting
Cycle cash SHALL equal subscription plus transaction cash. Subscription ledgers SHALL contain events including zero-charge non-renewals. Request actions SHALL record transaction debits without repeating shared subscription payments. Source/assumption lists SHALL be pipe-joined in CSV, with absent optional identities represented by empty strings.

#### Scenario: Subscription serves multiple titles
- **WHEN** multiple request rows use a single paid subscription
- **THEN** its payment is recorded once in the subscription ledger and not added again for each request action.

### Requirement: Same-configuration baseline differences
Paired contrasts SHALL require unique case/job identities, a same-configuration baseline and equal request counts. Each cash, score, terminal-count, waiting and activation difference SHALL be intervention minus baseline. Summary pairing SHALL not claim to verify request identities that are absent from summary records.

#### Scenario: Missing baseline
- **WHEN** an intervention has no baseline for its own configuration
- **THEN** contrast formation fails rather than borrowing a baseline from another configuration.

#### Scenario: Negative spending difference
- **WHEN** intervention spending is lower than its matched baseline
- **THEN** the contrast retains a negative exact spending difference rather than reversing its sign or clipping it to zero.

### Requirement: Progress and terminal suite status
The manifest SHALL start as running, list intended jobs and record each completed job after saving/readback. Successful completion SHALL require expected case/contrast counts, reconciled exports and a final package-integrity check. Completed manifests SHALL retain the dataset, purpose, mode, integrity identity and completion status.

#### Scenario: Complete planned execution
- **WHEN** all declared study jobs and export checks succeed
- **THEN** the manifest is completed with all 216 jobs and 192 contrasts accounted for once.

### Requirement: Fail-fast execution with retained diagnostics
An ordinary exception during guarded suite execution/export SHALL attempt to record failure type, message and current job, mark the manifest failed and re-raise. Persistence SHALL depend on the failure-report write succeeding. Existing files SHALL remain for diagnosis. The CLI SHALL fail without automatic retry, approximation, resume or whole-directory rollback.

#### Scenario: Search bound exceeded mid-suite
- **WHEN** a job exceeds its declared search bound after earlier jobs completed and the failure report can be written
- **THEN** the suite stops with a failed manifest, retaining earlier files without advertising the partial suite as complete.

### Requirement: Failure-reporting limits
Preflight, design-loading, directory-creation and initial-manifest-write failures SHALL remain outside the suite's guarded failure-report phase. Interruptions and failed diagnostic writes SHALL not be promised a terminal failed manifest. Acceptance SHALL require a completed successful manifest rather than the mere presence of output files.

#### Scenario: Failure metadata cannot be persisted
- **WHEN** storage fails during the failed-manifest write or execution is interrupted
- **THEN** a stale running manifest or incomplete artifacts can remain and SHALL NOT be accepted as a successful completed suite.

### Requirement: Scoped persistence guarantees
Runner JSON and CSV writes SHALL replace individual destinations through temporary files. This SHALL not constitute an all-suite transaction, a durability guarantee or a general ban on overwriting individual files. Package checks before and after execution SHALL not be described as an operating-system lock or a signed authenticity guarantee.

#### Scenario: Export failure after a saved case
- **WHEN** a later write fails after earlier artifacts were persisted
- **THEN** those artifacts can remain without a completed successful manifest, rather than implying atomic rollback or guaranteed persistence of a failed status.
