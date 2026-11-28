# market-data Specification

## Purpose

Provide a portable, validated market description that both access models can consume while preserving the distinction between factual source records, modelling assumptions and hypothetical rights.

## Requirements

### Requirement: Market source selection and isolation
The system SHALL accept the default packaged market, an explicit market JSON file, its containing directory, or an explicit in-memory market document. An explicit document SHALL take precedence over a path and SHALL be copied before use.

#### Scenario: Explicit document takes precedence
- **WHEN** a caller supplies a valid document and an unrelated or nonexistent path
- **THEN** the document is validated without reading that path
- **AND** subsequent changes to the returned document do not mutate the caller's document.

#### Scenario: Directory input
- **WHEN** a caller supplies a directory containing `market.json`
- **THEN** that file is selected as the market input.

### Requirement: Supported market identity
The system SHALL require schema version 1 as an integer, region `GB`, currency `GBP`, a nonempty dataset identifier and a Boolean `account_playback_tested` value. These schema checks SHALL remain separate from the packaged case's title and offer counts.

#### Scenario: Unsupported schema or market
- **WHEN** the schema version is a Boolean, the region is not `GB`, or the currency is not `GBP`
- **THEN** market loading fails with a validation error.

#### Scenario: Generic supported market size
- **WHEN** a structurally valid GB/GBP market has a different number of titles or offers from the packaged case
- **THEN** the shared market loader accepts its size rather than requiring the study's fixed counts.

### Requirement: Unambiguous file-backed JSON
The system SHALL reject duplicate object keys when loading a market JSON file instead of silently retaining one of the conflicting values.

#### Scenario: Repeated JSON key
- **WHEN** a market file declares the same object key twice
- **THEN** loading fails before the duplicate value can replace the earlier value.

### Requirement: Identifiable films and television seasons
The system SHALL require a nonempty title registry with nonempty identifiers and names, matching registry and record identifiers, positive integer years, and type `film` or `tv`. A television record SHALL identify a positive integer season.

#### Scenario: Television season is missing
- **WHEN** a television title lacks a valid season number
- **THEN** the market is rejected.

#### Scenario: Title identifier mismatch
- **WHEN** a title record's identifier differs from its registry key
- **THEN** the market is rejected.

### Requirement: Supported uniquely identified offers
The system SHALL accept an offer list with unique nonempty offer identifiers, nonempty provider names and modes `subscription`, `rent`, `buy` or `free_with_ads`. An empty offer list SHALL remain valid for a registered title set.

#### Scenario: Duplicate offer
- **WHEN** two offers have the same identifier
- **THEN** loading fails rather than merging their coverage or prices.

#### Scenario: No legal offers
- **WHEN** the title registry is valid and the offer list is empty
- **THEN** the shared market document can be loaded for downstream unavailable-access handling.

### Requirement: Registered coverage and provenance references
Each offer SHALL name at least one unique registered title and at least one unique registered source. Offer assumptions and base assumptions SHALL contain unique identifiers that resolve in the assumption registry. Source records SHALL have nonempty descriptions and assumption statements SHALL be nonempty text.

#### Scenario: Dangling reference
- **WHEN** an offer names an unknown title, source or assumption
- **THEN** the market is rejected.

#### Scenario: Duplicate reference in an offer
- **WHEN** an offer repeats a coverage or source identifier
- **THEN** the market is rejected rather than counting that reference twice.

### Requirement: Exact nonnegative GBP prices
Market prices SHALL be integers or numeric strings representing nonnegative amounts exactly divisible into whole pence. Floating-point values, Booleans, slash-form fractions, invalid numbers and fractional-penny amounts SHALL be rejected. Accepted amounts SHALL convert to integer pence without floating-point rounding.

#### Scenario: Exact monetary conversion
- **WHEN** an offer price is the string `"3.49"`
- **THEN** its monetary amount is 349 pence.

#### Scenario: Unsupported price representations
- **WHEN** an offer price is a JSON float, `true`, `"1/2"`, a negative amount or `"0.001"`
- **THEN** validation fails.

### Requirement: Explicit advertising classification
Every offer SHALL carry advertising metadata with the value `true`, `false` or `null`. A `free_with_ads` offer SHALL have zero price and `ads=true`. Unknown advertising status SHALL remain distinguishable from either confirmed classification.

#### Scenario: Invalid free advertising offer
- **WHEN** a `free_with_ads` offer has a positive price or any advertising value other than `true`
- **THEN** validation fails.

#### Scenario: Unknown advertising status
- **WHEN** an otherwise valid paid offer has `ads=null`
- **THEN** the market preserves the unknown classification for each model's eligibility rules.

### Requirement: Explicit contract and duration metadata
A subscription SHALL identify a registered contract assumption and have a duration of either one or twelve cycles. A non-subscription offer SHALL have zero cycles and an explicit null contract identifier. Schema acceptance SHALL not imply that every downstream model permits buying every supported duration.

#### Scenario: Subscription contract is unregistered
- **WHEN** a subscription names a contract absent from the assumption registry
- **THEN** market loading fails.

#### Scenario: Transaction carries a subscription contract
- **WHEN** a rental, purchase or free offer has a non-null contract identifier or nonzero duration
- **THEN** market loading fails.

### Requirement: Preserve source information without inferring access rights
Loading SHALL retain supplied source records, observation information, assumptions and record order without fetching provider pages, inventing dates or upgrading the playback-tested flag. Generic schema validation SHALL not be described as verification of source URLs, dates, current rights or account-level playback.

#### Scenario: Unknown observation date
- **WHEN** a valid source record supplies a null observation date
- **THEN** loading preserves it rather than substituting a collection or execution date.

#### Scenario: Extra descriptive metadata
- **WHEN** a document contains additional metadata outside the fields validated by the loader
- **THEN** that metadata is retained rather than treated as evidence that its semantic accuracy was checked.

### Requirement: Portable file-backed input identity
File-backed market hash reporting SHALL use SHA-256 of the actual selected file. Packaged paths SHALL be repository-relative, and external file paths SHALL use the filename rather than expose the absolute location. In-memory documents SHALL not be presented as hashed files that were read from disk.

#### Scenario: External market file
- **WHEN** an external market JSON file is hashed for a run
- **THEN** the recorded identity uses its filename and content hash without its absolute directory.

### Requirement: Canonical study market boundary
The delivered `uk_film_tv` dataset SHALL retain six selected film/season titles, twelve legal-access offers, its source and assumption registries, and `account_playback_tested=false`. It SHALL be described as one dated study input rather than a complete or continuously updated UK market inventory.

#### Scenario: Interpreting the packaged catalogue
- **WHEN** the delivered market is used for the fixed study
- **THEN** each selected film or specified season is one title-level request unit
- **AND** multiple offers for a title do not increase the number of selected titles or establish equal viewing hours.
