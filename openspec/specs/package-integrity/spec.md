# package-integrity Specification

## Purpose

Keep the research package portable and verifiable while preserving scientific inputs, distinguishing integrity from authenticity and excluding unrelated private material from distribution.

## Requirements

### Requirement: Explicit integrity manifest
The root integrity manifest SHALL contain exactly integer schema version 1 and a nonempty file-to-SHA-256 map. Every listed hash SHALL be lowercase hexadecimal with 64 characters and match the actual file bytes. The manifest SHALL not hash itself or include repository-internal Git paths.

#### Scenario: Modified listed document
- **WHEN** a listed specification or other delivered file changes without a matching manifest update
- **THEN** package integrity fails rather than silently accepting the changed bytes.

### Requirement: Safe portable integrity paths
Integrity paths SHALL be normalized repository-relative POSIX file paths without absolute roots, backslashes, colons, C0 control characters below U+0020, empty components or dot/traversal components. Symlink manifests, symlink path components and targets outside the resolved package root SHALL be rejected.

#### Scenario: Traversal or symlink target
- **WHEN** a manifest path escapes through `..` or resolves through a symlink
- **THEN** integrity checking rejects it before accepting a hash for that target.

### Requirement: Required scientific-tree coverage
Frozen-package checking SHALL require the canonical market and all protocol/job/resource inputs plus files under the scientific code/result/reference trees, excluding declared cache, environment and generated-output directories. It SHALL validate every listed entry, including explicitly listed documents outside those trees. It SHALL not claim to automatically inventory every possible root-level document.

#### Scenario: Required source file omitted
- **WHEN** a required scientific-tree file is absent from the integrity map
- **THEN** checking fails even if every remaining listed hash matches.

### Requirement: Strict integrity JSON and persistent checks
The package's integrity/input reader SHALL reject duplicate object keys and nonfinite JSON constants. Integrity checks SHALL remain active under optimized Python execution rather than rely solely on removable assertions. Successful checking SHALL report its scope and checked entry count.

#### Scenario: Duplicate manifest key
- **WHEN** integrity JSON repeats an object key
- **THEN** the reader fails rather than accepting whichever value appears last.

### Requirement: Separate input and package identities
Case input hashes SHALL use exactly the relative market, protocol and resource-limit paths. Code, job manifests, saved artifacts, references and listed documentation SHALL be covered separately by package integrity. Source dates, assumptions and hypothetical protocol provenance SHALL remain distinct from cryptographic byte identity.

#### Scenario: Documentation-only package update
- **WHEN** delivered specifications and their manifest entries are added while scientific inputs remain unchanged
- **THEN** the package-manifest hash changes but the canonical scientific input hashes remain identical.

### Requirement: Declared runtime and optional analysis
The package SHALL retain the declared Python range `>=3.11,<3.15`, with Python 3.11 as reference, no nonstandard solver dependencies and separately declared optional chart dependencies. Locked environment setup SHALL preserve the dependency resolution. OpenSpec SHALL remain a planning tool rather than a new solver runtime dependency.

#### Scenario: Core model use without chart dependencies
- **WHEN** the planner or legal-cost diagnostic runs without optional analysis packages
- **THEN** the core model does not require the plotting stack or OpenSpec to make choices.

### Requirement: Layered bounded verification
The verification workflow SHALL cover lint/format checks, all three unit-test directories, the ten-case integration suite, saved replay, analysis generation and exact numerical-reference checking. Full study optimization SHALL remain explicitly opt-in and SHALL not be required for ordinary saved-study reproduction.

#### Scenario: Reproduce supplied numerical outputs
- **WHEN** the documented replay-analysis-check workflow is executed successfully
- **THEN** it reproduces the saved study's numerical tables without rerunning the full planned optimization grid.

### Requirement: Small-fixture oracle evidence
Planner tests SHALL compare score, cash, unlicensed completions and activations with a separate exhaustive search on bounded valid synthetic fixtures. That reference search SHALL reject more than one million recursive visits. Oracle comparisons SHALL not claim identical canonical traces, tie counts or general-scale optimality certification.

#### Scenario: Matching aggregate optimum on a tiny fixture
- **WHEN** planner and oracle return the same four optimum metrics
- **THEN** the check supports those fixture metrics without certifying canonical serialization or every saved study solution anew.

### Requirement: Local outputs remain outside frozen delivery
Generated outputs, caches, virtual environments and credential-file patterns SHALL remain excluded by the repository's existing ignore rules. Standard reproduction SHALL use new output directories distinct from packaged saved results and regression references. No scientific input, saved solution or reference value SHALL be updated merely to make a documentation check pass.

#### Scenario: Local analysis regeneration
- **WHEN** analysis creates figures and tables under an ignored output directory
- **THEN** those artifacts are verification outputs, not replacements for the committed saved study or numerical references.

### Requirement: Restricted distribution and truthful provenance
Delivered content SHALL exclude credentials, private correspondence, unrelated documents and local absolute paths. Repository access SHALL not imply an open-source licence, public availability or a new access grant. Factual observations, missing dates and hypothetical modeling assumptions SHALL remain distinguishable without inventing validation evidence.

#### Scenario: Unknown date or untested playback
- **WHEN** a source observation has no known date or account-level playback was not tested
- **THEN** delivery preserves that limitation rather than supplying a fabricated timestamp or verification claim.

### Requirement: Integrity and verification claims remain scoped
Hash agreement SHALL mean consistency with local manifests, not digital signature authenticity or protection against coordinated replacement of files and manifests. Test/CI configuration SHALL not itself be evidence of a successful run. Software verification SHALL not establish population behavior, commercial rights, profitability or empirical scientific validity.

#### Scenario: Describing verification status
- **WHEN** a report states that checks passed
- **THEN** it identifies checks actually executed and does not infer a green remote CI run from the presence of a workflow file.
