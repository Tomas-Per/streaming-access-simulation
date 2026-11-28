"""Replay all 216 saved cases and audit their exports without running the optimiser."""

import argparse
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from audit_saved_tables import audit, audit_tables
from case_adapter import (
    ROOT,
    digest,
    exactly_equal,
    execution_household,
    prepare,
    read_json,
    require,
    verify_frozen,
)
from engine import Settings
from replay import audit_trace
from run_cases import load_design, paired_contrasts, reconcile, summarise, validate_job, write_json

PAYLOAD_TABLES = {
    "provenance.json",
    "summary.json",
    "summary.csv",
    "paired_contrasts.json",
    "paired_contrasts.csv",
    "cycle_ledger.csv",
    "subscription_ledger.csv",
    "request_actions.csv",
}


def validate_provenance(provenance, jobs):
    require(isinstance(provenance, list), "Saved provenance must be a list")
    hashes = {}
    for row in provenance:
        require(
            isinstance(row, dict) and set(row) == {"job_id", "sha256"},
            "Invalid saved-provenance schema",
        )
        require(
            isinstance(row["job_id"], str) and row["job_id"] not in hashes,
            "Duplicate or invalid provenance job",
        )
        require(
            isinstance(row["sha256"], str)
            and re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is not None,
            "Invalid saved-result SHA-256",
        )
        hashes[row["job_id"]] = row["sha256"]
    require(
        len(jobs) == len(hashes) == len(provenance) == 216
        and set(hashes) == {j["id"] for j in jobs},
        "Incomplete saved-provenance grid",
    )
    return hashes


def validate_source_files(source, jobs):
    source = Path(source)
    require(source.is_dir() and not source.is_symlink(), "Saved source must be a real directory")
    expected = PAYLOAD_TABLES | {"runs/" + j["id"] + ".json" for j in jobs}
    files = set()
    for path in source.rglob("*"):
        require(not path.is_symlink(), "Symlinks are not allowed in saved results")
        name = path.relative_to(source).as_posix()
        if path.is_dir():
            require(name == "runs", "Unexpected saved-result directory: " + name)
        else:
            require(path.is_file(), "Saved artifact is not a regular file")
            files.add(name)
    require(files == expected, "Missing or unexpected saved-result files")
    return {name: digest(source / name) for name in sorted(files)}


def validate_saved_envelope(saved, job, configuration, scenario):
    """Validate one trace against its exact declared market and executed settings."""
    validate_job(job)
    required = {"job", "case_metadata", "engine_result", "trace_replay", "ledger_reconciliation"}
    require(
        isinstance(saved, dict) and required <= set(saved) <= required | {"purpose"},
        "Invalid saved-envelope schema",
    )
    require(
        saved["job"] == job
        and job["configuration_id"] == configuration["id"]
        and job["scenario_id"] == scenario["id"],
        "Saved job identity mismatch",
    )
    if "purpose" in saved:
        require(
            saved["purpose"]
            in (
                "engineering_integration_not_substantive_findings",
                "bounded_conditional_case_study_not_population_inference",
            ),
            "Unknown saved-result purpose",
        )
    market, raw, metadata = prepare(configuration["household"], scenario)
    raw = execution_household(job["id"], raw)
    metadata["effective_household"] = raw
    result = saved["engine_result"]
    require(
        exactly_equal(result["household"], raw),
        "Saved household differs from declared execution settings",
    )
    require(
        exactly_equal(saved["case_metadata"], metadata),
        "Saved case metadata differs from declared case",
    )
    require(result["input_sha256"] == market.input_hashes, "Saved input hash mismatch")
    require(
        result["dataset_id"] == market.dataset_id
        and result["model_assumptions"] == list(market.model_assumptions),
        "Saved market metadata mismatch",
    )
    cfg = Settings(market, raw)
    solver = result["solver"]
    for field, maximum in (("states", cfg.max_states), ("transitions", cfg.max_transitions)):
        require(
            type(solver[field]) is int and 0 <= solver[field] <= maximum,
            "Saved solver counter exceeds its declared bound: " + field,
        )
    replay = audit_trace(market, raw, result)
    ledger = reconcile(result)
    require(exactly_equal(saved["trace_replay"], replay), "Saved trace-replay report mismatch")
    require(
        exactly_equal(saved["ledger_reconciliation"], ledger),
        "Saved ledger-reconciliation report mismatch",
    )
    return replay, ledger


def verify(output_dir, source=None):
    output_dir = Path(output_dir)
    if output_dir.exists():
        raise FileExistsError("A fresh output directory is required")
    preflight = verify_frozen()
    source = ROOT / "saved_results" if source is None else Path(source)
    protocol, configurations, scenarios, jobs = load_design("planned")
    source_hashes = validate_source_files(source, jobs)
    hashes = validate_provenance(read_json(source / "provenance.json"), jobs)
    checks, summaries = 0, []
    for job in jobs:
        path = source / "runs" / (job["id"] + ".json")
        require(digest(path) == hashes[job["id"]], "Saved result hash mismatch: " + job["id"])
        saved = read_json(path)
        replay, _ = validate_saved_envelope(
            saved, job, configurations[job["configuration_id"]], scenarios[job["scenario_id"]]
        )
        checks += replay["checks"]
        summaries.append(summarise(saved))
    require(
        exactly_equal(summaries, read_json(source / "summary.json")), "Saved summary JSON mismatch"
    )
    contrasts = paired_contrasts(summaries)
    require(
        len(contrasts) == 192
        and exactly_equal(contrasts, read_json(source / "paired_contrasts.json")),
        "Saved contrast grid mismatch",
    )
    # All five CSV tables and both JSON tables are checked before creating outputs.
    compared = audit_tables(source, jobs)
    require(compared["trace_replay_checks"] == checks, "Replay count mismatch")
    require(
        validate_source_files(source, jobs) == source_hashes, "Saved source changed during replay"
    )
    manifest = {
        "suite": "planned",
        "status": "running",
        "jobs": jobs,
        "completed_jobs": [],
        "failures": [],
        "dataset_id": protocol["dataset_id"],
        "mode": "saved_trace_replay",
        "integrity_sha256": preflight["integrity_sha256"],
        "purpose": "Feasibility/accounting replay and exact table audit; no new optimisation.",
    }
    report = {
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "attempted_jobs": len(jobs),
        "verified_result_files": len(summaries),
        "failed_jobs": 0,
        "all_completed_outputs_replayed": True,
        "CSV_and_JSON_ledgers_reconciled": True,
        "optimiser_calls": 0,
        "trace_replay_checks": checks,
        "cycle_ledger_rows": compared["export_rows"]["cycle_ledger"],
        "subscription_ledger_rows": compared["export_rows"]["subscription_ledger"],
        "request_action_rows": compared["export_rows"]["request_actions"],
        "scope": "Feasibility/accounting replay, not new global optimisation or behavioural validation.",
    }
    output_dir.mkdir(parents=True, exist_ok=False)
    try:
        write_json(output_dir / "execution_manifest.json", manifest)
        for name, sha in source_hashes.items():
            target = output_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / name, target)
            require(digest(target) == sha, "Copied artifact hash mismatch: " + name)
        require(
            audit_tables(output_dir, jobs) == compared, "Copied tables differ from verified source"
        )
        verify_frozen()
        manifest.update(status="completed", completed_jobs=[j["id"] for j in jobs])
        write_json(output_dir / "execution_manifest.json", manifest)
        write_json(output_dir / "verification.json", report)
        export_audit = audit(output_dir)
        verify_frozen()
    except Exception as exc:
        manifest.update(
            status="failed",
            failures=[
                {
                    "error_type": type(exc).__name__,
                    "message": str(exc),
                }
            ],
        )
        write_json(output_dir / "execution_manifest.json", manifest)
        # Never leave successful verification flags after an export failure.
        write_json(
            output_dir / "verification.json",
            {
                "status": "failed",
                "all_completed_outputs_replayed": True,
                "CSV_and_JSON_ledgers_reconciled": False,
                "error_type": type(exc).__name__,
                "message": str(exc),
            },
        )
        raise
    return {
        **report,
        "paired_contrasts": len(contrasts),
        "export_fields_compared": export_audit["export_fields_compared"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.output_dir)
    except Exception as exc:
        parser.exit(1, type(exc).__name__ + ": " + str(exc) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
