"""Analyse the complete, replay-verified 216-case UK household-choice dataset.

Each of 24 configurations has nine scenarios and eight same-configuration
baseline contrasts. Analysis reads saved results without invoking optimisation.
"""

import argparse
import csv
import importlib.metadata
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction as F
from pathlib import Path

LABELS = {
    "baseline": "Baseline",
    "price_075": "Price ×0.75",
    "price_125": "Price ×1.25",
    "coverage_anchor": "Coverage",
    "coordination_half": "Effort ×0.5",
    "unified_5": "Unified £5",
    "unified_10": "Unified £10",
    "unified_15": "Unified £15",
    "unified_20": "Unified £20",
}
PROFILES = {
    "legal_only_main": "Legal-only",
    "unrestricted_reference_main": "Unrestricted reference",
    "ad_intolerant_main": "Ad-intolerant",
}
STATES = ["completed_legal", "completed_unlicensed", "abandoned", "pending_right_censored"]
STATE_LABELS = ["Legal", "Unlicensed", "Abandoned", "Pending at horizon end"]
COLORS = ["#277f64", "#df8a24", "#b65362", "#9ba3ab"]
METRICS = ["cash_spend_gbp", "delay_events"] + STATES
CASE_COLUMNS = [
    "job_id",
    "configuration_id",
    "scenario_id",
    "cash_spend_gbp",
    "score_points",
    "requests",
    *STATES,
    "delay_events",
    "activations",
    "new",
    "renewal",
    "non_renewal",
    "rejoin",
    "replay_checks",
]
FIGURE_NAMES = (
    "main_outcomes",
    "main_spending",
    "main_waiting",
    "unified_adoption",
    "sensitivity_unlicensed",
    "horizon_comparison",
)
TABLE_NAMES = (
    "coverage_by_comparison_group",
    "case_results",
    "main_profile_results",
    "scenario_effect_counts",
    "request_transition_pairs",
    "unified_adoption_by_configuration",
    "unified_adoption_grid_counts",
    "unified_discrete_price_bounds",
    "one_factor_sensitivity",
)
UNIFIED_OFFER = "O00"
TESTED_PRICES = (5, 10, 15, 20)


def require(condition, message):
    """Keep input and accounting guards active even with Python optimisation."""
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_csv(path, rows):
    require(bool(rows), f"Expected a nonempty table: {path}")
    columns = list(rows[0])
    require(all(list(row) == columns for row in rows), f"Inconsistent table schema: {path}")
    with Path(path).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def validate_design(protocol, jobs):
    """Require exactly the declared configuration-by-scenario product."""
    cfgs = {c["id"]: c for c in protocol["configurations"]}
    scenarios = [s["id"] for s in protocol["scenarios"]]
    require(len(cfgs) == len(protocol["configurations"]) == 24, "Expected 24 configurations")
    require(scenarios == list(LABELS), "Unexpected scenario design or ordering")
    require(len(jobs) == protocol["planned_jobs_count"] == 216, "Expected 216 study cases")
    require(
        all(set(j) == {"id", "configuration_id", "scenario_id"} for j in jobs),
        "Unexpected job schema",
    )
    require(len({j["id"] for j in jobs}) == len(jobs), "Duplicate case IDs")
    require(
        Counter((j["configuration_id"], j["scenario_id"]) for j in jobs)
        == Counter((cfg, sid) for cfg in cfgs for sid in scenarios),
        "Case grid must contain each configuration/scenario exactly once",
    )
    require(
        all(j["id"] == f"{j['configuration_id']}__{j['scenario_id']}" for j in jobs),
        "Case IDs do not match their configuration/scenario",
    )
    require(
        {c["id"] for c in cfgs.values() if c["comparison_group"] == "main_staggered"}
        == set(PROFILES),
        "Unexpected main-profile configurations",
    )
    for cfg in cfgs.values():
        requests = cfg["household"]["requests"]
        require(len(requests) == len({r["id"] for r in requests}) == 6, "Expected six requests")
    return cfgs, scenarios


def terminal_exits(result):
    """Join completion routes to terminal states by request identity."""
    actions = [
        action
        for step in result["trace"]
        for action in step["request_actions"]
        if action["action"] not in ("delay", "abandon")
    ]
    by_request = {a["request_id"]: a for a in actions}
    require(len(by_request) == len(actions), "A request has multiple completion actions")
    terminal = result["terminal_requests"]
    require(len({r["request_id"] for r in terminal}) == len(terminal), "Duplicate terminal request")
    require(set(by_request) <= {r["request_id"] for r in terminal}, "Unknown completed request")
    for row in terminal:
        action = by_request.get(row["request_id"])
        require(
            (action is not None) == (row["state"] in STATES[:2]),
            "Completion action and terminal state disagree",
        )
        if action is not None:
            require(action["title_id"] == row["title_id"], "Completion title identity changed")
    return {
        row["request_id"]: {
            **row,
            "offer_id": by_request.get(row["request_id"], {}).get("offer_id"),
            "provider": by_request.get(row["request_id"], {}).get("provider"),
        }
        for row in terminal
    }


def positive_unified_payments(result):
    """Acquisition requires a positive payment, not a subscription event label."""
    return [
        event
        for step in result["trace"]
        for event in step["subscription_events"]
        if event.get("plan_id") == UNIFIED_OFFER and F(event["charge_gbp"]) > 0
    ]


def load_analysis_input(run):
    from case_adapter import digest, read, verify_frozen
    from run_cases import paired_contrasts, summarise

    verify_frozen()
    protocol = read("inputs/protocol.json")
    jobs = read("inputs/planned_jobs.json")
    validate_design(protocol, jobs)
    manifest = read_json(run / "execution_manifest.json")
    verified = read_json(run / "verification.json")
    export_audit = read_json(run / "complete_export_audit.json")
    require(
        manifest["suite"] == "planned"
        and manifest["status"] == "completed"
        and manifest["mode"] == "saved_trace_replay"
        and manifest["dataset_id"] == protocol["dataset_id"],
        "Analysis requires the completed study dataset prepared by saved-trace replay",
    )
    require(manifest["jobs"] == jobs, "Manifest case design mismatch")
    require(
        manifest["failures"] == []
        and Counter(manifest["completed_jobs"]) == Counter(j["id"] for j in jobs),
        "Every study case must have a completed result",
    )
    require(
        verified["all_completed_outputs_replayed"] is True
        and verified["CSV_and_JSON_ledgers_reconciled"] is True
        and verified["attempted_jobs"] == verified["verified_result_files"] == len(jobs),
        "Complete saved-result verification is required",
    )
    require(
        export_audit["all_completed_trace_exports_match_every_field"] is True
        and export_audit["execution_manifest_sha256"] == digest(run / "execution_manifest.json"),
        "Exact-field export audit does not match the execution manifest",
    )
    export_names = {
        "summary.csv",
        "paired_contrasts.csv",
        "cycle_ledger.csv",
        "subscription_ledger.csv",
        "request_actions.csv",
    }
    require(set(export_audit["export_csv_sha256"]) == export_names, "Incomplete CSV audit")
    for name, sha in export_audit["export_csv_sha256"].items():
        require(digest(run / name) == sha, f"Audited CSV changed: {name}")
    provenance = read_json(run / "provenance.json")
    require(all(set(p) == {"job_id", "sha256"} for p in provenance), "Unexpected provenance schema")
    hashes = {p["job_id"]: p["sha256"] for p in provenance}
    require(
        len(hashes) == len(provenance) == len(jobs)
        and set(hashes) == {j["id"] for j in jobs}
        and {p.stem for p in (run / "runs").glob("*.json")} == set(hashes),
        "Saved-result coverage does not match the study grid",
    )
    results = {}
    for job in jobs:
        path = run / "runs" / (job["id"] + ".json")
        require(digest(path) == hashes[job["id"]], f"Saved result changed: {job['id']}")
        envelope = read_json(path)
        require(envelope["job"] == job, f"Saved case identity mismatch: {job['id']}")
        require(
            envelope["case_metadata"]["dataset_id"] == protocol["dataset_id"],
            "Saved result belongs to a different dataset",
        )
        results[job["id"]] = envelope
    summary = read_json(run / "summary.json")
    require(
        summary == [summarise(results[j["id"]]) for j in jobs], "Summary differs from saved results"
    )
    contrasts = read_json(run / "paired_contrasts.json")
    require(contrasts == paired_contrasts(summary), "Same-configuration contrasts changed")
    require(len(contrasts) == 192, "Expected 192 baseline/intervention contrasts")
    for name, data in (("summary", summary), ("paired_contrasts", contrasts)):
        with (run / (name + ".csv")).open(newline="", encoding="utf-8") as stream:
            require(
                list(csv.DictReader(stream))
                == [{k: str(v) for k, v in row.items()} for row in data],
                f"CSV/JSON mismatch: {name}",
            )
    counts = {
        "trace_replay_checks": sum(r["trace_replay"]["checks"] for r in results.values()),
        "cycle_ledger_rows": sum(len(r["engine_result"]["trace"]) for r in results.values()),
        "subscription_ledger_rows": sum(
            len(step["subscription_events"])
            for r in results.values()
            for step in r["engine_result"]["trace"]
        ),
        "request_action_rows": sum(
            len(step["request_actions"])
            for r in results.values()
            for step in r["engine_result"]["trace"]
        ),
    }
    require(all(verified[k] == v for k, v in counts.items()), "Verification count mismatch")
    return protocol, jobs, summary, results, verified, contrasts


def build_tables(protocol, jobs, summary, results):
    """Derive the existing outcome, transition and adoption tables exactly."""
    from case_adapter import pence, score_text

    cfgs, scenarios = validate_design(protocol, jobs)
    by_key = {(r["configuration_id"], r["scenario_id"]): r for r in summary}
    require(
        len(by_key) == len(summary) == len(jobs)
        and set(by_key) == {(j["configuration_id"], j["scenario_id"]) for j in jobs},
        "Summary must contain the complete unique case grid",
    )
    cases = [
        {k: by_key[(j["configuration_id"], j["scenario_id"])][k] for k in CASE_COLUMNS}
        for j in jobs
    ]
    for row in cases:
        require(
            row["job_id"] == f"{row['configuration_id']}__{row['scenario_id']}", "Case ID mismatch"
        )
        result = results[row["job_id"]]["engine_result"]
        require(
            result["arrival_cohort_size"] == row["requests"] == 6
            and set(result["terminal_counts"]) == set(STATES)
            and sum(result["terminal_counts"].values()) == 6
            and all(row[k] == result["terminal_counts"][k] for k in STATES),
            "Terminal states must partition the six-request cohort",
        )
        exits = terminal_exits(result)
        requests = cfgs[row["configuration_id"]]["household"]["requests"]
        require(
            {k: r["title_id"] for k, r in exits.items()}
            == {r["id"]: r["title_id"] for r in requests},
            "Terminal request identities differ from the declared cohort",
        )
        require(
            all(sum(r["state"] == state for r in exits.values()) == row[state] for state in STATES),
            "Terminal request records disagree with their counts",
        )
    baselines = {r["configuration_id"]: r for r in cases if r["scenario_id"] == "baseline"}
    coverage = [
        {
            "comparison_group": group,
            "case_count": sum(
                cfgs[r["configuration_id"]]["comparison_group"] == group for r in cases
            ),
        }
        for group in sorted({c["comparison_group"] for c in cfgs.values()})
    ]
    transitions = []
    adoption = []
    for row in cases:
        if row["scenario_id"] == "baseline":
            continue
        result = results[row["job_id"]]["engine_result"]
        base = baselines[row["configuration_id"]]
        before = terminal_exits(results[base["job_id"]]["engine_result"])
        after = terminal_exits(result)
        require(before.keys() == after.keys(), "Paired request identities differ")
        for rid, start in before.items():
            end = after[rid]
            require(start["title_id"] == end["title_id"], "Paired title identities differ")
            transitions.append(
                {
                    "job_id": row["job_id"],
                    "baseline_job_id": base["job_id"],
                    "configuration_id": row["configuration_id"],
                    "scenario_id": row["scenario_id"],
                    "request_id": rid,
                    "title_id": start["title_id"],
                    "baseline_state": start["state"],
                    "scenario_state": end["state"],
                    "baseline_provider": start["provider"] or "",
                    "scenario_provider": end["provider"] or "",
                    "baseline_offer_id": start["offer_id"] or "",
                    "scenario_offer_id": end["offer_id"] or "",
                }
            )
        if row["scenario_id"].startswith("unified_"):
            charges = positive_unified_payments(result)
            adoption.append(
                {
                    "job_id": row["job_id"],
                    "configuration_id": row["configuration_id"],
                    "price_gbp": row["scenario_id"].split("_")[1] + ".00",
                    "purchased": bool(charges),
                    "unified_completions": sum(
                        a["offer_id"] == UNIFIED_OFFER
                        for step in result["trace"]
                        for a in step["request_actions"]
                    ),
                    "paid_cycles": len(charges),
                    "unified_spend_gbp": score_text(
                        F(sum(pence(e["charge_gbp"]) for e in charges), 100)
                    ),
                    "baseline_legal_replaced_by_unified": sum(
                        before[k]["state"] == "completed_legal"
                        and after[k]["offer_id"] == UNIFIED_OFFER
                        for k in before
                    ),
                    **{
                        key: sum(
                            before[k]["state"] == state and after[k]["state"] == "completed_legal"
                            for k in before
                        )
                        for state, key in (
                            ("completed_unlicensed", "baseline_unlicensed_to_legal"),
                            ("abandoned", "baseline_abandoned_to_legal"),
                            ("pending_right_censored", "baseline_pending_to_legal"),
                        )
                    },
                }
            )
            require(
                F(row["score_points"]) >= F(base["score_points"]), "Optional offer reduced utility"
            )
    effects = []
    for sid in scenarios[1:]:
        pairs = [(by_key[(cfg, sid)], baselines[cfg]) for cfg in cfgs]
        diffs = [pence(r["cash_spend_gbp"]) - pence(b["cash_spend_gbp"]) for r, b in pairs]
        effects.append(
            {
                "scenario_id": sid,
                "configuration_count": len(pairs),
                "configurations_more_legal": sum(
                    r["completed_legal"] > b["completed_legal"] for r, b in pairs
                ),
                "configurations_fewer_legal": sum(
                    r["completed_legal"] < b["completed_legal"] for r, b in pairs
                ),
                "configurations_less_unlicensed": sum(
                    r["completed_unlicensed"] < b["completed_unlicensed"] for r, b in pairs
                ),
                "configurations_more_unlicensed": sum(
                    r["completed_unlicensed"] > b["completed_unlicensed"] for r, b in pairs
                ),
                "configurations_changed_terminal_partition": sum(
                    any(r[k] != b[k] for k in STATES) for r, b in pairs
                ),
                "delta_cash_min_gbp": score_text(F(min(diffs), 100)),
                "delta_cash_max_gbp": score_text(F(max(diffs), 100)),
            }
        )
    grid = []
    for price in TESTED_PRICES:
        rows = [r for r in adoption if F(r["price_gbp"]) == price]
        require(len(rows) == len(cfgs), "Incomplete unified-price configuration grid")
        grid.append(
            {
                "price_gbp": str(price) + ".00",
                "configuration_count": len(rows),
                "purchasing_configurations": sum(r["purchased"] for r in rows),
                "cases_unlicensed_to_legal": sum(
                    r["baseline_unlicensed_to_legal"] > 0 for r in rows
                ),
                "cases_existing_legal_replaced": sum(
                    r["baseline_legal_replaced_by_unified"] > 0 for r in rows
                ),
            }
        )
    bounds = []
    for cfg in cfgs:
        rows = sorted(
            [r for r in adoption if r["configuration_id"] == cfg], key=lambda r: F(r["price_gbp"])
        )
        seq = {int(F(r["price_gbp"])): r["purchased"] for r in rows}
        require(
            len(rows) == len(TESTED_PRICES) and set(seq) == set(TESTED_PRICES),
            "Incomplete price grid",
        )
        selected = [r["price_gbp"] for r in rows if r["purchased"]]
        bounds.append(
            {
                "configuration_id": cfg,
                "highest_tested_adopted_price_gbp": selected[-1] if selected else "",
                "interpretation": (
                    "adopted_at_grid_ceiling_not_an_exact_threshold"
                    if seq[max(TESTED_PRICES)]
                    else "discrete_grid_bound_not_exact_break_even"
                    if selected
                    else "no_adoption_on_tested_grid"
                ),
                "adoption_sequence_at_5_10_15_20": "|".join(
                    str(int(seq[x])) for x in TESTED_PRICES
                ),
            }
        )
    reference = {
        "budget_gbp": "20.00",
        "request_value": "10",
        "money_weight": "1",
        "delay_discount": "0.8",
        "unlicensed_aversion": "5",
        "legal_interface_cost": "1",
        "subscription_activation_cost": "1",
        "max_deferral": 1,
    }
    sensitivity = []
    for field, values in protocol["one_factor_at_a_time_grid"].items():
        for val in sorted([reference[field]] + values, key=lambda x: F(str(x))):
            cfg = (
                "unrestricted_reference_main"
                if val == reference[field]
                else "oat_" + field + "_" + str(val).replace(".", "p")
            )
            for sid in scenarios:
                row = by_key[(cfg, sid)]
                sensitivity.append(
                    {
                        "factor": field,
                        "value": val,
                        "configuration_id": cfg,
                        "scenario_id": sid,
                        **{k: row[k] for k in METRICS},
                    }
                )
    tables = {
        "coverage_by_comparison_group": coverage,
        "case_results": cases,
        "main_profile_results": [by_key[(cfg, sid)] for cfg in PROFILES for sid in scenarios],
        "scenario_effect_counts": effects,
        "request_transition_pairs": transitions,
        "unified_adoption_by_configuration": adoption,
        "unified_adoption_grid_counts": grid,
        "unified_discrete_price_bounds": bounds,
        "one_factor_sensitivity": sensitivity,
    }
    # Main and chart rows use the same explicit scientific columns as case_results.
    tables["main_profile_results"] = [
        {k: r[k] for k in CASE_COLUMNS} for r in tables["main_profile_results"]
    ]
    require(len(transitions) == 192 * 6 and len(adoption) == 24 * 4, "Derived table count mismatch")
    return tables


def draw_figures(out, tables):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from case_adapter import digest
    from matplotlib.patches import Patch
    from matplotlib.ticker import MaxNLocator
    from PIL import Image

    figures = out / "figures"
    figures.mkdir()
    cases = tables["case_results"]
    by_key = {(r["configuration_id"], r["scenario_id"]): r for r in cases}
    scenarios = list(LABELS)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    assets = []

    def number(row, metric):
        return float(F(str(row[metric])))

    def save(
        fig,
        name,
        title,
        rows,
        note="Synthetic six-request configurations, not a population sample.",
    ):
        fig.suptitle(title, fontsize=16, y=0.985)
        fig.text(0.5, 0.02, note, ha="center", fontsize=9)
        fig.tight_layout(rect=[0, 0.07, 1, 0.88])
        png, svg = figures / (name + ".png"), figures / (name + ".svg")
        data = figures / (name + "_data.csv")
        fig.savefig(png, dpi=160)
        fig.savefig(svg)
        plt.close(fig)
        with Image.open(png) as image:
            image.load()
            dimensions = [image.width, image.height]
        require(dimensions[0] > 1000 and dimensions[1] > 500, "Figure dimensions are too small")
        write_csv(data, rows)
        assets.append(
            {
                "name": name,
                "png": png.relative_to(out).as_posix(),
                "svg": svg.relative_to(out).as_posix(),
                "data": data.relative_to(out).as_posix(),
                "dimensions": dimensions,
                "png_sha256": digest(png),
                "svg_sha256": digest(svg),
                "data_rows": len(rows),
                "data_sha256": digest(data),
            }
        )

    fig, axes = plt.subplots(1, len(PROFILES), figsize=(17, 6.5), sharey=True, squeeze=False)
    plotted = []
    for ax, cfg in zip(axes.flat, PROFILES):
        rows = [by_key[(cfg, sid)] for sid in scenarios]
        bottom = np.zeros(len(rows))
        for state, color in zip(STATES, COLORS):
            values = [r[state] for r in rows]
            ax.bar(range(len(rows)), values, bottom=bottom, color=color)
            for i, value in enumerate(values):
                if value:
                    ax.text(
                        i,
                        bottom[i] + value / 2,
                        str(value),
                        ha="center",
                        va="center",
                        fontsize=9,
                        color="black" if state == "pending_right_censored" else "white",
                    )
            bottom += np.array(values)
        require(all(bottom == 6), "Outcome stacks do not partition the cohort")
        ax.set_title(PROFILES[cfg])
        ax.set_ylim(0, 6.3)
        ax.set_ylabel("Requests by final state")
        ax.set_xticks(range(len(rows)), [LABELS[s] for s in scenarios], rotation=55, ha="right")
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        plotted.extend(rows)
    fig.legend(
        handles=[Patch(color=c, label=label) for c, label in zip(COLORS, STATE_LABELS)],
        loc="upper center",
        bbox_to_anchor=(0.5, 0.93),
        ncol=len(STATES),
    )
    save(fig, "main_outcomes", "Final request states across market scenarios", plotted)
    for metric, name, title, ylabel in (
        (
            "cash_spend_gbp",
            "main_spending",
            "Expenditure over the three-cycle main schedule",
            "New expenditure (GBP)",
        ),
        (
            "delay_events",
            "main_waiting",
            "Waiting under the three-cycle main schedule",
            "Request-cycle delay events",
        ),
    ):
        fig, axes = plt.subplots(1, len(PROFILES), figsize=(17, 6.5), sharey=True, squeeze=False)
        plotted = []
        for ax, cfg in zip(axes.flat, PROFILES):
            rows = [by_key[(cfg, sid)] for sid in scenarios]
            values = [number(r, metric) for r in rows]
            ax.bar(
                range(len(rows)),
                values,
                color=["#3769a5" if s.startswith("unified_") else "#697c8f" for s in scenarios],
            )
            for i, value in enumerate(values):
                ax.annotate(
                    f"{value:.2f}" if metric == "cash_spend_gbp" else str(int(value)),
                    (i, value),
                    ha="center",
                    xytext=(0, 3),
                    textcoords="offset points",
                    fontsize=8,
                )
            ax.set_title(PROFILES[cfg])
            ax.set_ylabel(ylabel)
            ax.set_xticks(range(len(rows)), [LABELS[s] for s in scenarios], rotation=55, ha="right")
            ax.set_xlim(-0.6, len(rows) - 0.4)
            if metric == "delay_events":
                ax.yaxis.set_major_locator(MaxNLocator(integer=True))
            plotted.extend(rows)
        maximum = max(number(r, metric) for r in plotted)
        for ax in axes.flat:
            ax.set_ylim(0, max(1, maximum * 1.25))
        save(
            fig,
            name,
            title,
            plotted,
            "Synthetic six-request configurations, not a population sample. Blue bars identify unified-offer scenarios.",
        )
    fig, ax = plt.subplots(figsize=(10, 6))
    plotted = []
    adoption = {
        (r["configuration_id"], F(r["price_gbp"])): r
        for r in tables["unified_adoption_by_configuration"]
    }
    for cfg, color in zip(PROFILES, ("#326a9e", "#b55735", "#36775c")):
        values = []
        for price in TESTED_PRICES:
            row = adoption[(cfg, F(price))]
            values.append(row["unified_completions"])
            plotted.append(
                {
                    "configuration_id": cfg,
                    "price_gbp": str(price),
                    "unified_completions": row["unified_completions"],
                }
            )
        ax.plot(TESTED_PRICES, values, marker="o", label=PROFILES[cfg], color=color)
    ax.set_xticks(TESTED_PRICES)
    ax.set_xlabel("Unified price per cycle (GBP)")
    ax.set_ylabel("Requests completed via unified offer")
    ax.set_ylim(-0.2, 6.3)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.legend(fontsize=9)
    save(
        fig,
        "unified_adoption",
        "Unified-offer use at the tested prices",
        plotted,
        "Main synthetic profiles. Lines join tested prices, not an estimated demand curve.",
    )
    factors = (
        ("budget_gbp", "Budget per cycle (GBP)"),
        ("money_weight", "Money weight (points/GBP)"),
        ("unlicensed_aversion", "Unlicensed aversion (points)"),
        ("legal_interface_cost", "Interface cost (points/provider-cycle)"),
    )
    fig, axes = plt.subplots(1, len(factors), figsize=(19, 6), sharey=True, squeeze=False)
    plotted = []
    sensitivity = tables["one_factor_sensitivity"]
    for ax, (field, label) in zip(axes.flat, factors):
        for sid, color in (
            ("baseline", "#697c8f"),
            ("price_075", "#be7c32"),
            ("unified_10", "#3769a5"),
        ):
            rows = sorted(
                [r for r in sensitivity if r["factor"] == field and r["scenario_id"] == sid],
                key=lambda r: F(str(r["value"])),
            )
            ax.plot(
                [number(r, "value") for r in rows],
                [number(r, "completed_unlicensed") for r in rows],
                marker="o",
                label=LABELS[sid],
                color=color,
            )
            plotted.extend(rows)
        tested = sorted({number(r, "value") for r in sensitivity if r["factor"] == field})
        pad = (max(tested) - min(tested)) * 0.05
        ax.set_xticks(tested)
        ax.set_xlim(min(tested) - pad, max(tested) + pad)
        ax.set_xlabel(label)
        ax.set_ylabel("Unlicensed completions")
        ax.set_ylim(-0.2, 6.2)
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.legend(fontsize=8)
    save(
        fig,
        "sensitivity_unlicensed",
        "One-factor sensitivity of synthetic unlicensed choices",
        plotted,
        "Unrestricted reference preferences. Lines join tested values. Fewer unlicensed completions can coexist with pending or abandoned requests.",
    )
    horizon_metrics = (
        ("completed_legal", "Legal completions"),
        ("completed_unlicensed", "Unlicensed completions"),
        ("pending_right_censored", "Pending at horizon end"),
        ("cash_spend_gbp", "New expenditure (GBP)"),
    )
    fig, axes = plt.subplots(1, len(horizon_metrics), figsize=(19, 6), squeeze=False)
    plotted = []
    for ax, (metric, label) in zip(axes.flat, horizon_metrics):
        values = []
        for sid, color in (("baseline", "#697c8f"), ("unified_10", "#3769a5")):
            rows = [by_key[("common_cohort_horizon_" + str(h), sid)] for h in (1, 3, 6)]
            values.extend(number(r, metric) for r in rows)
            ax.plot(
                (1, 3, 6),
                [number(r, metric) for r in rows],
                marker="o",
                label=LABELS[sid],
                color=color,
            )
            plotted.extend(
                {"horizon": h, "scenario_id": sid, "metric": metric, "value": r[metric]}
                for h, r in zip((1, 3, 6), rows)
            )
        ax.set_xlabel("Horizon (cycles)")
        ax.set_ylabel(label)
        ax.set_xticks((1, 3, 6))
        ax.set_xlim(0.7, 6.3)
        ax.legend(fontsize=8)
        if metric != "cash_spend_gbp":
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
            ax.set_ylim(-0.2, 6.2)
        else:
            ax.set_ylim(0, max(1, max(values) * 1.2))
    save(
        fig,
        "horizon_comparison",
        "Fixed first-cycle cohort: horizon comparison",
        plotted,
        "Unrestricted reference preferences. The same six requests arrive in cycle 1. Longer horizons do not add new requests.",
    )
    require(tuple(a["name"] for a in assets) == FIGURE_NAMES, "Unexpected figure inventory")
    return assets


def analyse(run, out):
    from case_adapter import digest, verify_frozen
    from run_cases import write_json

    run, out = Path(run), Path(out)
    require(not out.exists(), "A fresh analysis output directory is required")
    protocol, jobs, summary, results, verified, contrasts = load_analysis_input(run)
    tables = build_tables(protocol, jobs, summary, results)
    # Validate the fixed cohort used in the horizon comparison.
    cohorts = [
        c["household"]
        for c in protocol["configurations"]
        if c["comparison_group"] == "common_first_cycle_cohort_horizon"
    ]
    require(
        len(cohorts) == 3
        and all(
            r["arrival_cycle"] == r["max_deferral"] == 1 for h in cohorts for r in h["requests"]
        ),
        "The horizon interpretation requires the declared fixed first-cycle cohort",
    )
    require(tuple(tables) == TABLE_NAMES, "Unexpected analysis table inventory")
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        write_json(out / (name + ".json"), rows)
        write_csv(out / (name + ".csv"), rows)
    assets = draw_figures(out, tables)
    metrics = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_id": protocol["dataset_id"],
        "case_count": len(jobs),
        "configuration_count": len(protocol["configurations"]),
        "scenario_count": len(protocol["scenarios"]),
        "paired_contrasts": len(contrasts),
        "main_profile_rows": len(tables["main_profile_results"]),
        "request_transition_pairs": len(tables["request_transition_pairs"]),
        "unified_case_rows": len(tables["unified_adoption_by_configuration"]),
        "paired_optional_offer_invariant_checks": len(tables["unified_adoption_by_configuration"]),
        "reproduction": {
            "analysis_script_sha256": digest(Path(__file__)),
            "execution_manifest_sha256": digest(run / "execution_manifest.json"),
            "summary_sha256": digest(run / "summary.json"),
            "python": sys.version,
            "packages": {
                k: importlib.metadata.version(k) for k in ("matplotlib", "numpy", "Pillow")
            },
        },
        "figures": assets,
        "interpretation": "Conditional model configurations, not independent consumers, population shares or causal estimates.",
    }
    write_json(out / "analysis_metrics.json", metrics)
    (out / "analyse_results_source.py").write_text(
        Path(__file__).read_text(encoding="utf-8"), encoding="utf-8"
    )
    require(
        digest(out / "analyse_results_source.py")
        == metrics["reproduction"]["analysis_script_sha256"],
        "Analysis source copy changed",
    )
    for name in TABLE_NAMES:
        data = read_json(out / (name + ".json"))
        with (out / (name + ".csv")).open(newline="", encoding="utf-8") as stream:
            require(
                list(csv.DictReader(stream))
                == [{k: str(v) for k, v in row.items()} for row in data],
                f"Analysis CSV/JSON mismatch: {name}",
            )
    verify_frozen()
    write_json(
        out / "analysis_verification.json",
        {
            "verified_at_utc": datetime.now(timezone.utc).isoformat(),
            "dataset_id": protocol["dataset_id"],
            "case_count": len(jobs),
            "paired_contrasts": len(contrasts),
            "complete_configuration_scenario_grid": True,
            "figures_written_and_decoded": len(assets),
            "all_table_CSV_JSON_fields_match": True,
            "all_terminal_denominators_six": True,
            "request_identities_preserved_in_pairs": True,
            "all_paired_unified_objectives_at_least_baseline": True,
            "adoption_requires_positive_payment": True,
        },
    )
    result = {
        k: metrics[k]
        for k in (
            "dataset_id",
            "case_count",
            "configuration_count",
            "scenario_count",
            "paired_contrasts",
        )
    }
    result["generated_figures"] = len(assets)
    print(json.dumps(result, indent=2))
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    analyse(args.run, args.out)
