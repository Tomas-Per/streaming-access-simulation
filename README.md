# Streaming access simulation

A deterministic household-choice study of film and television access in the UK. One accepted market dataset contains **12 legal-access offers for six films or television seasons**. The study crosses **24 household configurations with nine scenarios**, producing **216 cases and 192 matched baseline–intervention comparisons**.

The model compares legal subscriptions, individual transactions, waiting, abandonment and unlicensed access. It also evaluates a hypothetical unified-access subscription. Choices are conditional on defined inputs and preferences, not observed consumer behaviour or a population piracy forecast.

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run from the repository root:

```sh
uv sync --locked --extra analysis
uv run ruff check .
uv run ruff format --check .
```

Python 3.11 is the reference interpreter. The solver uses the standard library. The optional `analysis` dependencies generate charts, and the development group supplies Ruff. `uv.lock` pins dependency versions.

## Tests

```sh
uv run python -m unittest discover -s data/uk_market/cost_diagnostic -p 'test_*.py'
uv run python -m unittest discover -s data/uk_market/behaviour_engine -p 'test_*.py'
uv run python -m unittest discover -s experiments/uk_case -p 'test_*.py'
```

Tests cover exact monetary accounting, market and scenario validation, budget/access rules, small-market exhaustive-oracle comparisons and tamper detection. Software verification does not establish empirical validity.

## Reproduce the saved study

```sh
uv run python experiments/uk_case/verify_saved_results.py --output-dir outputs/replayed
uv run python experiments/uk_case/analyse_results_complete.py outputs/replayed outputs/analysis
uv run python experiments/uk_case/check_analysis.py outputs/analysis
```

Replay verifies every saved solution against its hash, fixed inputs, household settings and scenario. It independently checks trace feasibility, viewing outcomes, utility and payment accounting without rerunning optimisation. Analysis produces one set of tables and six substantive chart families. The regression checker compares all reference CSVs, including figure data. Missing cases or inconsistent ledgers fail the checks.

Use fresh output directories. The replay and analysis commands refuse to overwrite existing outputs. Files under `outputs/` are local generated artifacts and are not committed.

## Fresh execution

A bounded integration suite exercises ten small engineering cases:

```sh
uv run python experiments/uk_case/run_cases.py --suite integration --output-dir outputs/integration
```

These checks are separate from the 216 study cases. A full fresh optimisation is available explicitly:

```sh
uv run python experiments/uk_case/run_cases.py --suite planned --output-dir outputs/planned
```

Full optimisation can require substantial time and memory. The job-specific resource limits are declared in `inputs/resource_limits.json`. Replay is the efficient way to reproduce the supplied study tables.

The standalone planner uses the same market:

```sh
uv run python data/uk_market/behaviour_engine/engine.py --household examples/household.json --market data/uk_market/market.json --output outputs/household.json
```

The example is a small engineering configuration. Other household settings are described in `experiments/uk_case/inputs/protocol.json`. Explicit contract assumptions are required for subscription purchases. The separate single-period diagnostic minimises additional legal-access spending for title subsets; it does not model waiting or unlicensed choices and is not a first stage of the utility planner.

## Package layout

- `data/uk_market/market.json`: canonical titles, offers, sources and modelling assumptions.
- `data/uk_market/market_data.py`: shared input reader and validator.
- `data/uk_market/behaviour_engine/`: multi-period planner, independent replay, small-market oracle and tests.
- `data/uk_market/cost_diagnostic/`: single-period legal-access diagnostic and tests.
- `experiments/uk_case/inputs/`: protocol, study/engineering jobs and computational limits.
- `experiments/uk_case/saved_results/`: 216 saved solutions and their reconciled ledgers.
- `experiments/uk_case/expected_analysis/`: numerical regression tables.
- `INTEGRITY.json`: repository-relative hashes of delivered files.

## Data and interpretation

The dataset is a single consolidated input. Source URLs and known retrieval/observation dates are retained. Dates are not fabricated where unavailable, and prices or rights are not guaranteed outside the input conditions. Account-level playback was not tested. Contract rules, advertising treatment and hypothetical licence expansions are explicit model inputs.

Preferences are defined parameters rather than an estimated household distribution. Future requests are known, offers remain fixed within a scenario, and viewing-hour capacity is unrestricted. The six-request basket is not representative of the UK market. Adoption, conversion from unlicensed access, substitution of existing legal channels, unfulfilled requests and household payments are distinct outcomes. No platform profit, welfare, licensing-cost estimate or behavioural validation is claimed.

Only factual inputs and code needed for this package are included. Credentials, private correspondence, source-page archives and unrelated documents are not distributed.

## Reuse

No licence is assigned. Repository access alone does not grant an open-source licence. Third-party facts and source material retain their respective rights.
