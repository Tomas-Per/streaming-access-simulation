"""Independently reconstruct every exported table field from complete saved traces."""

import argparse
import csv
import json
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

from case_adapter import digest, exactly_equal, pence, read_json, require, score_text, verify_frozen
from run_cases import load_design, write_json

# Keep the reconstruction separate from the runner's export helpers.
COLUMNS = {
    "summary": (
        "job_id",
        "configuration_id",
        "scenario_id",
        "cash_spend_gbp",
        "score_points",
        "requests",
        "completed_legal",
        "completed_unlicensed",
        "abandoned",
        "pending_right_censored",
        "delay_events",
        "activations",
        "new",
        "renewal",
        "non_renewal",
        "rejoin",
        "unclassified_legal_titles",
        "replay_checks",
    ),
    "paired_contrasts": (
        "job_id",
        "baseline_job_id",
        "configuration_id",
        "scenario_id",
        "delta_cash_gbp",
        "delta_score_points",
        "delta_completed_legal",
        "delta_completed_unlicensed",
        "delta_abandoned",
        "delta_pending_right_censored",
        "delta_delay_events",
        "delta_activations",
    ),
    "cycle_ledger": (
        "job_id",
        "cycle",
        "budget_gbp",
        "subscription_cash_gbp",
        "transaction_cash_gbp",
        "cash_spend_gbp",
        "remaining_budget_gbp",
        "score_points",
    ),
    "subscription_ledger": (
        "job_id",
        "cycle",
        "event",
        "provider",
        "plan_id",
        "charge_gbp",
        "contract_assumption_id",
        "source_ids",
        "assumption_ids",
    ),
    "request_actions": (
        "job_id",
        "cycle",
        "request_id",
        "title_id",
        "action",
        "provider",
        "offer_id",
        "transaction_cash_gbp",
        "source_ids",
        "assumption_ids",
    ),
}


def reconstruct_tables(envelopes):
    tables = {name: [] for name in COLUMNS}
    for saved in envelopes:
        job, result = saved["job"], saved["engine_result"]
        events = [event for step in result["trace"] for event in step["subscription_events"]]
        counts = {
            state: sum(request["state"] == state for request in result["terminal_requests"])
            for state in (
                "completed_legal",
                "completed_unlicensed",
                "abandoned",
                "pending_right_censored",
            )
        }
        require(
            exactly_equal(result["terminal_counts"], counts),
            "Saved terminal counts disagree with requests",
        )
        tables["summary"].append(
            {
                "job_id": job["id"],
                "configuration_id": job["configuration_id"],
                "scenario_id": job["scenario_id"],
                "cash_spend_gbp": result["cash_spend_gbp"],
                "score_points": result["score_points"],
                "requests": result["arrival_cohort_size"],
                **counts,
                "delay_events": result["delay_events"],
                "activations": result["subscription_activations"],
                **{
                    name: sum(event["event"] == name for event in events)
                    for name in ("new", "renewal", "non_renewal", "rejoin")
                },
                "unclassified_legal_titles": "|".join(
                    saved["case_metadata"]["unknown_or_unclassified_titles"]
                ),
                "replay_checks": saved["trace_replay"]["checks"],
            }
        )
        for step in result["trace"]:
            tables["cycle_ledger"].append(
                {
                    "job_id": job["id"],
                    "cycle": step["cycle"],
                    **{
                        key: step[key]
                        for key in (
                            "budget_gbp",
                            "subscription_cash_gbp",
                            "transaction_cash_gbp",
                            "cash_spend_gbp",
                            "remaining_budget_gbp",
                            "score_points",
                        )
                    },
                }
            )
            for event in step["subscription_events"]:
                tables["subscription_ledger"].append(
                    {
                        "job_id": job["id"],
                        "cycle": step["cycle"],
                        "event": event["event"],
                        "provider": event["provider"],
                        "plan_id": event.get("plan_id", ""),
                        "charge_gbp": event["charge_gbp"],
                        "contract_assumption_id": event.get("contract_assumption_id", ""),
                        "source_ids": "|".join(event.get("source_ids", [])),
                        "assumption_ids": "|".join(event.get("entitlement_assumption_ids", [])),
                    }
                )
            for action in step["request_actions"]:
                tables["request_actions"].append(
                    {
                        "job_id": job["id"],
                        "cycle": step["cycle"],
                        "request_id": action["request_id"],
                        "title_id": action["title_id"],
                        "action": action["action"],
                        "provider": action["provider"] or "",
                        "offer_id": action["offer_id"] or "",
                        "transaction_cash_gbp": action["cash_gbp"],
                        "source_ids": "|".join(action["source_ids"]),
                        "assumption_ids": "|".join(action["assumption_ids"]),
                    }
                )
    summary = tables["summary"]
    identities = [(r["configuration_id"], r["scenario_id"]) for r in summary]
    require(
        len(set(identities)) == len(identities)
        and len({r["job_id"] for r in summary}) == len(summary),
        "Duplicate case in table audit",
    )
    baselines = {r["configuration_id"]: r for r in summary if r["scenario_id"] == "baseline"}
    for row in summary:
        if row["scenario_id"] == "baseline":
            continue
        require(row["configuration_id"] in baselines, "Missing paired baseline in table audit")
        base = baselines[row["configuration_id"]]
        require(base["requests"] == row["requests"], "Paired cohort mismatch in table audit")
        tables["paired_contrasts"].append(
            {
                "job_id": row["job_id"],
                "baseline_job_id": base["job_id"],
                "configuration_id": row["configuration_id"],
                "scenario_id": row["scenario_id"],
                "delta_cash_gbp": score_text(
                    Fraction(pence(row["cash_spend_gbp"]) - pence(base["cash_spend_gbp"]), 100)
                ),
                "delta_score_points": score_text(
                    Fraction(row["score_points"]) - Fraction(base["score_points"])
                ),
                **{
                    "delta_" + key: row[key] - base[key]
                    for key in (
                        "completed_legal",
                        "completed_unlicensed",
                        "abandoned",
                        "pending_right_censored",
                        "delay_events",
                        "activations",
                    )
                },
            }
        )
    return tables


def audit_tables(path, jobs):
    """Read-only field audit; the public entry point also enforces package integrity."""
    path = Path(path)
    run_paths = list((path / "runs").iterdir())
    require(
        {p.name for p in run_paths} == {j["id"] + ".json" for j in jobs},
        "Saved run files do not match the expected grid",
    )
    require(all(p.is_file() and not p.is_symlink() for p in run_paths), "Unsafe saved run file")
    envelopes = []
    for job in jobs:
        saved = read_json(path / "runs" / (job["id"] + ".json"))
        require(saved["job"] == job, "Saved job identity mismatch")
        envelopes.append(saved)
    tables = reconstruct_tables(envelopes)
    for name in ("summary", "paired_contrasts"):
        require(
            exactly_equal(tables[name], read_json(path / (name + ".json"))),
            name + " JSON field mismatch",
        )
    hashes, field_count = {}, 0
    for name, expected in tables.items():
        file = path / (name + ".csv")
        with file.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            require(reader.fieldnames == list(COLUMNS[name]), name + " CSV header mismatch")
            actual = list(reader)
        require(
            actual == [{k: str(v) for k, v in row.items()} for row in expected],
            name + " CSV field mismatch",
        )
        field_count += sum(len(row) for row in actual)
        hashes[file.name] = digest(file)
    return {
        "export_rows": {k: len(v) for k, v in tables.items()},
        "export_fields_compared": field_count,
        "export_csv_sha256": hashes,
        "trace_replay_checks": sum(e["trace_replay"]["checks"] for e in envelopes),
    }


def audit(path):
    path = Path(path)
    preflight = verify_frozen()
    protocol, _, _, jobs = load_design("planned")
    manifest = read_json(path / "execution_manifest.json")
    require(
        manifest["suite"] == "planned" and manifest["status"] == "completed",
        "A complete planned run is required",
    )
    require(manifest["mode"] in ("saved_trace_replay", "optimisation"), "Unknown execution mode")
    require(
        manifest["jobs"] == jobs
        and manifest["completed_jobs"] == [j["id"] for j in jobs]
        and manifest["failures"] == [],
        "Incomplete execution manifest",
    )
    require(manifest["dataset_id"] == protocol["dataset_id"], "Manifest dataset mismatch")
    require(
        manifest["integrity_sha256"] == preflight["integrity_sha256"],
        "Manifest package-integrity hash mismatch",
    )
    compared = audit_tables(path, jobs)
    rows = compared["export_rows"]
    require(
        rows["summary"] == 216 and rows["paired_contrasts"] == 192,
        "Incomplete case or contrast table",
    )
    verified = read_json(path / "verification.json")
    expected_counts = {
        "verified_result_files": len(jobs),
        "failed_jobs": 0,
        "attempted_jobs": len(jobs),
        "cycle_ledger_rows": rows["cycle_ledger"],
        "subscription_ledger_rows": rows["subscription_ledger"],
        "request_action_rows": rows["request_actions"],
        "trace_replay_checks": compared["trace_replay_checks"],
    }
    require(
        all(
            type(verified[key]) is int and verified[key] == value
            for key, value in expected_counts.items()
        ),
        "Verification counts disagree with exports",
    )
    require(
        verified["all_completed_outputs_replayed"] is True
        and verified["CSV_and_JSON_ledgers_reconciled"] is True,
        "Missing replay/ledger verification",
    )
    require(
        verified["optimiser_calls"]
        == (0 if manifest["mode"] == "saved_trace_replay" else len(jobs)),
        "Execution mode and optimiser count disagree",
    )
    verify_frozen()
    report = {
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "attempted_jobs": len(jobs),
        "completed_jobs": len(jobs),
        "failed_jobs": 0,
        "all_completed_trace_exports_match_every_field": True,
        "all_frozen_job_ids_accounted_for_once": True,
        "all_package_integrity_hashes_match": True,
        **compared,
        "execution_manifest_sha256": digest(path / "execution_manifest.json"),
        "audit_script_sha256": digest(Path(__file__)),
    }
    write_json(path / "complete_export_audit.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        result = audit(args.path)
    except Exception as exc:
        parser.exit(1, type(exc).__name__ + ": " + str(exc) + "\n")
    print(json.dumps(result, indent=2))
