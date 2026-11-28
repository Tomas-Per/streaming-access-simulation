"""Run bounded integration jobs or the opt-in complete case-study design."""

import argparse
import csv
import json
import re
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

from case_adapter import (
    ROOT,
    exactly_equal,
    execution_household,
    load_market,
    pence,
    prepare,
    read,
    read_json,
    require,
    score_text,
    verify_frozen,
)
from engine import plan
from replay import audit_trace

TERMINAL_STATES = ("completed_legal", "completed_unlicensed", "abandoned", "pending_right_censored")
EVENTS = ("new", "renewal", "non_renewal", "rejoin")
DELTA_FIELDS = (*TERMINAL_STATES, "delay_events", "activations")
TABLE_FIELDS = {
    "summary": (
        "job_id",
        "configuration_id",
        "scenario_id",
        "cash_spend_gbp",
        "score_points",
        "requests",
        *TERMINAL_STATES,
        "delay_events",
        "activations",
        *EVENTS,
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
        *("delta_" + k for k in DELTA_FIELDS),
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


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    tmp.replace(path)


def write_csv(path, rows, fieldnames=None):
    path = Path(path)
    fields = list(fieldnames or (rows[0] if rows else ()))
    require(bool(fields), "CSV columns are required even for an empty table")
    require(all(set(row) == set(fields) for row in rows), "Inconsistent CSV row schema")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def compare_csv(path, rows, fields):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == list(fields), "CSV header mismatch: " + Path(path).name)
        actual = list(reader)
    expected = [{key: str(value) for key, value in row.items()} for row in rows]
    require(actual == expected, "CSV field mismatch: " + Path(path).name)
    return sum(len(row) for row in actual)


def validate_job(job):
    require(
        isinstance(job, dict) and set(job) == {"id", "configuration_id", "scenario_id"},
        "Invalid job schema",
    )
    require(
        all(
            isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value)
            for value in job.values()
        ),
        "Unsafe or empty job identifier",
    )
    require(
        job["id"] == job["configuration_id"] + "__" + job["scenario_id"],
        "Job ID does not match its configuration and scenario",
    )


def load_design(suite):
    require(suite in ("integration", "planned"), "Unknown suite")
    protocol = read("inputs/protocol.json")
    configurations = protocol[
        "integration_configurations" if suite == "integration" else "configurations"
    ]
    scenarios = protocol["scenarios"]
    cfg = {row["id"]: row for row in configurations}
    sc = {row["id"]: row for row in scenarios}
    require(
        len(cfg) == len(configurations) and len(sc) == len(scenarios) == 9,
        "Duplicate configuration or invalid scenario grid",
    )
    require(
        sc.get("baseline") == {"id": "baseline", "kind": "baseline"}, "Missing canonical baseline"
    )
    market, _, _ = load_market()
    require(protocol["dataset_id"] == market.dataset_id, "Protocol dataset mismatch")
    if suite == "planned":
        require(len(cfg) == 24, "The study requires 24 household configurations")
        require(
            Counter(row["comparison_group"] for row in configurations)
            == {
                "main_staggered": 3,
                "one_factor_at_a_time": 18,
                "common_first_cycle_cohort_horizon": 3,
            },
            "Unexpected configuration groups",
        )
        pairs = [(c["id"], s["id"]) for c in configurations for s in scenarios]
        count = 216
    else:
        require(
            set(cfg) == {"smoke_all_six_one_cycle", "smoke_three_cycle_two_requests"},
            "Unexpected integration configurations",
        )
        pairs = [("smoke_all_six_one_cycle", s["id"]) for s in scenarios]
        pairs.append(("smoke_three_cycle_two_requests", "baseline"))
        count = 10
    jobs = read("inputs/" + suite + "_jobs.json")
    require(isinstance(jobs, list), "Jobs must be a list")
    for job in jobs:
        validate_job(job)
    expected = [{"id": c + "__" + s, "configuration_id": c, "scenario_id": s} for c, s in pairs]
    require(
        jobs == expected
        and len(jobs) == count
        and type(protocol[suite + "_jobs_count"]) is int
        and protocol[suite + "_jobs_count"] == count,
        "Incomplete or unexpected job grid",
    )
    return protocol, cfg, sc, jobs


def reconcile(result):
    paid = 0
    cohort = result["arrival_cohort_size"]
    terminal = result["terminal_requests"]
    require(type(cohort) is int and cohort == len(terminal), "Cohort size mismatch")
    require(len({r["request_id"] for r in terminal}) == cohort, "Duplicate terminal request")
    counts = {state: sum(r["state"] == state for r in terminal) for state in TERMINAL_STATES}
    require(
        exactly_equal(result["terminal_counts"], counts) and sum(counts.values()) == cohort,
        "Terminal partition mismatch",
    )
    score = Fraction(0)
    for step in result["trace"]:
        sub = sum(pence(e["charge_gbp"]) for e in step["subscription_events"])
        tx = sum(pence(a["cash_gbp"]) for a in step["request_actions"])
        require(sub == pence(step["subscription_cash_gbp"]), "Subscription ledger mismatch")
        require(tx == pence(step["transaction_cash_gbp"]), "Transaction ledger mismatch")
        require(sub + tx == pence(step["cash_spend_gbp"]), "Cycle cash ledger mismatch")
        require(
            pence(step["budget_gbp"]) - sub - tx == pence(step["remaining_budget_gbp"]),
            "Cycle budget mismatch",
        )
        paid += sub + tx
        score += Fraction(step["score_points"])
    require(paid == pence(result["cash_spend_gbp"]), "Household cash ledger mismatch")
    require(score == Fraction(result["score_points"]), "Household score ledger mismatch")
    return {"passed": True, "household_cash_pence": paid, "cohort": cohort}


def execute_job(job, configuration, scenario):
    validate_job(job)
    require(
        job["configuration_id"] == configuration["id"] and job["scenario_id"] == scenario["id"],
        "Job references do not match configuration/scenario",
    )
    market, raw, metadata = prepare(configuration["household"], scenario)
    raw = execution_household(job["id"], raw)
    metadata["effective_household"] = raw
    result = plan(market, raw)
    replay = audit_trace(market, raw, result)
    ledger = reconcile(result)
    return {
        "job": job,
        "purpose": "engineering_integration_not_substantive_findings",
        "case_metadata": metadata,
        "engine_result": result,
        "trace_replay": replay,
        "ledger_reconciliation": ledger,
    }


def summarise(executed):
    job, result = executed["job"], executed["engine_result"]
    events = [e for step in result["trace"] for e in step["subscription_events"]]
    return {
        "job_id": job["id"],
        "configuration_id": job["configuration_id"],
        "scenario_id": job["scenario_id"],
        "cash_spend_gbp": result["cash_spend_gbp"],
        "score_points": result["score_points"],
        "requests": result["arrival_cohort_size"],
        **result["terminal_counts"],
        "delay_events": result["delay_events"],
        "activations": result["subscription_activations"],
        **{name: sum(e["event"] == name for e in events) for name in EVENTS},
        "unclassified_legal_titles": "|".join(
            executed["case_metadata"]["unknown_or_unclassified_titles"]
        ),
        "replay_checks": executed["trace_replay"]["checks"],
    }


def paired_contrasts(summary):
    identities = [(row["configuration_id"], row["scenario_id"]) for row in summary]
    require(
        len(set(identities)) == len(identities)
        and len({r["job_id"] for r in summary}) == len(summary),
        "Duplicate paired-case identity",
    )
    baselines = {r["configuration_id"]: r for r in summary if r["scenario_id"] == "baseline"}
    out = []
    for row in summary:
        if row["scenario_id"] == "baseline":
            continue
        key = row["configuration_id"]
        require(key in baselines, "Missing same-configuration baseline")
        base = baselines[key]
        require(base["requests"] == row["requests"], "Paired cohorts differ")
        out.append(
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
                **{"delta_" + k: row[k] - base[k] for k in DELTA_FIELDS},
            }
        )
    return out


def append_tables(tables, saved):
    job = saved["job"]
    tables["summary"].append(summarise(saved))
    for step in saved["engine_result"]["trace"]:
        tables["cycle_ledger"].append(
            {
                "job_id": job["id"],
                "cycle": step["cycle"],
                **{key: step[key] for key in TABLE_FIELDS["cycle_ledger"][2:]},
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


def run_suite(suite, output_dir):
    output_dir = Path(output_dir)
    if output_dir.exists():
        raise FileExistsError("A fresh output directory is required")
    preflight = verify_frozen()
    protocol, cfg, sc, jobs = load_design(suite)
    output_dir.mkdir(parents=True, exist_ok=False)
    execution = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "suite": suite,
        "purpose": "engineering_integration_not_substantive_findings"
        if suite == "integration"
        else "bounded_conditional_case_study_not_population_inference",
        "status": "running",
        "expected_jobs": len(jobs),
        "jobs": jobs,
        "dataset_id": protocol["dataset_id"],
        "mode": "optimisation",
        "preflight": preflight,
        "integrity_sha256": preflight["integrity_sha256"],
        "completed_jobs": [],
        "failures": [],
    }
    write_json(output_dir / "execution_manifest.json", execution)
    tables = {name: [] for name in TABLE_FIELDS}
    replay_checks = 0
    current_job = None
    try:
        for job in jobs:
            current_job = job["id"]
            saved = execute_job(job, cfg[job["configuration_id"]], sc[job["scenario_id"]])
            saved["purpose"] = execution["purpose"]
            write_json(output_dir / "runs" / (job["id"] + ".json"), saved)
            require(
                read_json(output_dir / "runs" / (job["id"] + ".json")) == saved,
                "Saved envelope write mismatch",
            )
            append_tables(tables, saved)
            replay_checks += saved["trace_replay"]["checks"]
            execution["completed_jobs"].append(job["id"])
            write_json(output_dir / "execution_manifest.json", execution)
        current_job = None
        tables["paired_contrasts"] = paired_contrasts(tables["summary"])
        require(
            len(tables["paired_contrasts"]) == (192 if suite == "planned" else 8),
            "Incomplete paired contrast grid",
        )
        for row in tables["summary"]:
            paid = sum(
                pence(r["charge_gbp"])
                for r in tables["subscription_ledger"]
                if r["job_id"] == row["job_id"]
            )
            paid += sum(
                pence(r["transaction_cash_gbp"])
                for r in tables["request_actions"]
                if r["job_id"] == row["job_id"]
            )
            require(paid == pence(row["cash_spend_gbp"]), "Exported household cash mismatch")
        for name in ("summary", "paired_contrasts"):
            write_json(output_dir / (name + ".json"), tables[name])
            require(read_json(output_dir / (name + ".json")) == tables[name], "JSON table mismatch")
        for name, rows in tables.items():
            write_csv(output_dir / (name + ".csv"), rows, TABLE_FIELDS[name])
            compare_csv(output_dir / (name + ".csv"), rows, TABLE_FIELDS[name])
        require(
            len(tables["summary"]) == len(jobs) == len(execution["completed_jobs"]),
            "Incomplete suite output",
        )
        verify_frozen()
        write_json(
            output_dir / "verification.json",
            {
                "attempted_jobs": len(jobs),
                "verified_result_files": len(jobs),
                "failed_jobs": 0,
                "all_completed_outputs_replayed": True,
                "CSV_and_JSON_ledgers_reconciled": True,
                "optimiser_calls": len(jobs),
                "trace_replay_checks": replay_checks,
                "cycle_ledger_rows": len(tables["cycle_ledger"]),
                "subscription_ledger_rows": len(tables["subscription_ledger"]),
                "request_action_rows": len(tables["request_actions"]),
            },
        )
        execution.update(
            status="completed",
            completed_at_utc=datetime.now(timezone.utc).isoformat(),
            all_replays_and_ledgers_passed=True,
            paired_contrasts=len(tables["paired_contrasts"]),
            package_integrity_unchanged=True,
        )
        write_json(output_dir / "execution_manifest.json", execution)
    except Exception as exc:
        execution["failures"].append(
            {"job_id": current_job, "error_type": type(exc).__name__, "message": str(exc)}
        )
        execution.update(status="failed", completed_at_utc=datetime.now(timezone.utc).isoformat())
        write_json(output_dir / "execution_manifest.json", execution)
        raise
    return {
        "status": "completed",
        "suite": suite,
        "completed_jobs": len(jobs),
        "paired_contrasts": len(tables["paired_contrasts"]),
        "output_dir": str(output_dir),
        "all_replays_and_ledgers_passed": True,
        "package_integrity_unchanged": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=["integration", "planned"], default="integration")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    path = args.output_dir or ROOT / "results" / (
        args.suite + "_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    )
    try:
        result = run_suite(args.suite, path)
    except Exception as exc:
        parser.exit(1, type(exc).__name__ + ": " + str(exc) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
