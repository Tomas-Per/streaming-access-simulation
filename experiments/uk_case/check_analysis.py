"""Compare every generated CSV with independent reference tables and check the study grid."""

import argparse
import csv
import json
import xml.etree.ElementTree as ET
from collections import Counter
from fractions import Fraction
from pathlib import Path

from analyse_results_complete import (
    CASE_COLUMNS,
    FIGURE_NAMES,
    STATES,
    TABLE_NAMES,
    require,
    validate_design,
    write_csv,
)


def csv_table(path):
    """Read exact field text, preserving header order and rejecting malformed rows."""
    with Path(path).open(newline="", encoding="utf-8") as stream:
        records = list(csv.reader(stream, strict=True))
    require(bool(records), f"Empty CSV: {path}")
    columns, data = records[0], records[1:]
    require(
        bool(columns) and all(columns) and len(set(columns)) == len(columns),
        f"Invalid or repeated CSV columns: {path}",
    )
    require(all(len(row) == len(columns) for row in data), f"Malformed CSV row: {path}")
    return columns, data


def rows(path):
    columns, data = csv_table(path)
    return [dict(zip(columns, row)) for row in data]


def compare_csv(expected, actual):
    original_columns, original_rows = csv_table(expected)
    actual_columns, actual_rows = csv_table(actual)
    require(original_columns == actual_columns, f"CSV column mismatch: {actual}")
    require(original_rows == actual_rows, f"CSV field or row-order mismatch: {actual}")
    return len(original_columns) * len(original_rows)


def reference_comparison(cases, adoption):
    from case_adapter import pence, score_text

    selected = [r for r in cases if r["configuration_id"] == "unrestricted_reference_main"]
    baselines = [r for r in selected if r["scenario_id"] == "baseline"]
    require(len(selected) == 9 and len(baselines) == 1, "Incomplete reference configuration")
    base = baselines[0]
    acquisitions = {r["job_id"]: r for r in adoption}
    reference = []
    for row in selected:
        acquisition = acquisitions.get(row["job_id"], {})
        require(
            bool(acquisition) == row["scenario_id"].startswith("unified_"),
            "Reference adoption row does not match its scenario",
        )
        reference.append(
            {
                **{
                    k: row[k]
                    for k in (
                        "job_id",
                        "scenario_id",
                        "cash_spend_gbp",
                        "completed_legal",
                        "completed_unlicensed",
                        "pending_right_censored",
                        "abandoned",
                        "delay_events",
                    )
                },
                "delta_cash_gbp": score_text(
                    Fraction(pence(row["cash_spend_gbp"]) - pence(base["cash_spend_gbp"]), 100)
                ),
                "unified_completions": acquisition.get("unified_completions", "0"),
                "baseline_unlicensed_to_legal": acquisition.get("baseline_unlicensed_to_legal", ""),
                "baseline_legal_replaced_by_unified": acquisition.get(
                    "baseline_legal_replaced_by_unified", ""
                ),
            }
        )
    return reference


def check_case_grid(protocol, jobs, cases, transitions):
    cfgs, scenarios = validate_design(protocol, jobs)
    require(
        len(cases) == 216
        and Counter((r["job_id"], r["configuration_id"], r["scenario_id"]) for r in cases)
        == Counter((j["id"], j["configuration_id"], j["scenario_id"]) for j in jobs),
        "Numerical results do not cover the unique 216-case grid",
    )
    by_id = {r["job_id"]: r for r in cases}
    for row in cases:
        require(
            int(row["requests"]) == sum(int(row[k]) for k in STATES) == 6
            and all(int(row[k]) >= 0 for k in STATES),
            "Case terminal states do not partition six requests",
        )
    intervention_ids = {j["id"] for j in jobs if j["scenario_id"] != "baseline"}
    require(len(intervention_ids) == 192, "Expected 192 same-configuration contrasts")
    require(
        len(transitions) == len(intervention_ids) * 6
        and Counter(r["job_id"] for r in transitions)
        == Counter({jid: 6 for jid in intervention_ids}),
        "Request transitions do not cover every baseline/intervention contrast",
    )
    grouped = {jid: [] for jid in intervention_ids}
    for row in transitions:
        cfg = row["configuration_id"]
        require(
            cfg in cfgs
            and row["scenario_id"] in scenarios[1:]
            and row["job_id"] == f"{cfg}__{row['scenario_id']}"
            and row["baseline_job_id"] == f"{cfg}__baseline",
            "Request transition has a mismatched configuration/scenario pair",
        )
        require(
            row["baseline_state"] in STATES and row["scenario_state"] in STATES,
            "Unknown terminal state",
        )
        grouped[row["job_id"]].append(row)
    for jid, pair_rows in grouped.items():
        scenario = by_id[jid]
        baseline = by_id[pair_rows[0]["baseline_job_id"]]
        requests = cfgs[scenario["configuration_id"]]["household"]["requests"]
        require(
            Counter((r["request_id"], r["title_id"]) for r in pair_rows)
            == Counter((r["id"], r["title_id"]) for r in requests),
            "Paired request/title identities differ from the declared cohort",
        )
        for field, case in (("baseline_state", baseline), ("scenario_state", scenario)):
            require(
                all(
                    sum(r[field] == state for r in pair_rows) == int(case[state])
                    for state in STATES
                ),
                "Request transitions do not reconcile with case terminal counts",
            )
    return len(intervention_ids)


def verify(out):
    from case_adapter import ROOT, digest, read, verify_frozen
    from PIL import Image

    verify_frozen()
    out = Path(out)
    expected = ROOT / "expected_analysis"
    require(
        out.resolve() != expected.resolve() and expected.resolve() not in out.resolve().parents,
        "Analysis output must be separate from the independent reference directory",
    )
    protocol = read("inputs/protocol.json")
    jobs = read("inputs/planned_jobs.json")
    cases = rows(out / "case_results.csv")
    require(
        csv_table(out / "case_results.csv")[0] == CASE_COLUMNS, "Unexpected case-results columns"
    )
    transitions = rows(out / "request_transition_pairs.csv")
    contrast_count = check_case_grid(protocol, jobs, cases, transitions)
    adoption = rows(out / "unified_adoption_by_configuration.csv")
    require(
        len(adoption) == 24 * 4
        and Counter(r["job_id"] for r in adoption)
        == Counter(j["id"] for j in jobs if j["scenario_id"].startswith("unified_")),
        "Adoption table must contain each configuration at every tested unified price",
    )
    write_csv(out / "reference_case_comparison.csv", reference_comparison(cases, adoption))
    inventory = {name + ".csv" for name in TABLE_NAMES}
    inventory.update("figures/" + name + "_data.csv" for name in FIGURE_NAMES)
    inventory.add("reference_case_comparison.csv")
    expected_files = {p.relative_to(expected).as_posix() for p in expected.rglob("*.csv")}
    actual_files = {p.relative_to(out).as_posix() for p in out.rglob("*.csv")}
    require(
        expected_files == inventory, "Independent references must cover exactly every analysis CSV"
    )
    require(actual_files == inventory, "Generated CSV inventory differs from the analysis contract")
    fields = sum(compare_csv(expected / name, out / name) for name in sorted(inventory))
    metrics = json.loads((out / "analysis_metrics.json").read_text(encoding="utf-8"))
    require(metrics["dataset_id"] == protocol["dataset_id"], "Analysis dataset identity mismatch")
    require(
        metrics["case_count"] == len(cases) == 216
        and metrics["configuration_count"] == 24
        and metrics["scenario_count"] == 9
        and metrics["paired_contrasts"] == contrast_count == 192
        and metrics["main_profile_rows"] == len(rows(out / "main_profile_results.csv")) == 27
        and metrics["request_transition_pairs"] == len(transitions)
        and metrics["unified_case_rows"]
        == metrics["paired_optional_offer_invariant_checks"]
        == len(adoption),
        "Analysis count metadata mismatch",
    )
    assets = metrics["figures"]
    require(
        tuple(a["name"] for a in assets) == FIGURE_NAMES and len(assets) == 6,
        "Expected six substantive chart families",
    )
    for extension in ("png", "svg"):
        require(
            {p.stem for p in (out / "figures").glob("*." + extension)} == set(FIGURE_NAMES),
            "Unexpected chart inventory",
        )
    for asset in assets:
        stem = "figures/" + asset["name"]
        for kind, suffix in (("png", ".png"), ("svg", ".svg"), ("data", "_data.csv")):
            relative = stem + suffix
            require(asset[kind] == relative, "Chart artifact path mismatch")
            require(
                digest(out / relative) == asset[kind + "_sha256"],
                f"Chart artifact changed: {relative}",
            )
        require(
            len(rows(out / asset["data"])) == asset["data_rows"], "Chart data-row count mismatch"
        )
        with Image.open(out / asset["png"]) as image:
            require(
                [image.width, image.height] == asset["dimensions"], "Chart size metadata mismatch"
            )
            require(image.width > 1000 and image.height > 500, "Chart is too small")
            image.verify()
        require(
            ET.parse(out / asset["svg"]).getroot().tag == "{http://www.w3.org/2000/svg}svg",
            "Invalid SVG chart",
        )
    verification = json.loads((out / "analysis_verification.json").read_text(encoding="utf-8"))
    require(
        verification["dataset_id"] == protocol["dataset_id"]
        and verification["case_count"] == 216
        and verification["paired_contrasts"] == 192
        and verification["figures_written_and_decoded"] == 6,
        "Analysis verification count mismatch",
    )
    for field in (
        "complete_configuration_scenario_grid",
        "all_table_CSV_JSON_fields_match",
        "all_terminal_denominators_six",
        "request_identities_preserved_in_pairs",
        "all_paired_unified_objectives_at_least_baseline",
        "adoption_requires_positive_payment",
    ):
        require(verification[field] is True, f"Missing analysis check: {field}")
    for name in TABLE_NAMES:
        json_rows = json.loads((out / (name + ".json")).read_text(encoding="utf-8"))
        require(
            rows(out / (name + ".csv"))
            == [{k: str(v) for k, v in row.items()} for row in json_rows],
            f"CSV/JSON field mismatch: {name}",
        )
    require(
        digest(out / "analyse_results_source.py")
        == metrics["reproduction"]["analysis_script_sha256"],
        "Analysis source hash mismatch",
    )
    verify_frozen()
    return {
        "matched_csv_files": len(inventory),
        "matched_fields": fields,
        "case_count": len(cases),
        "paired_contrasts": contrast_count,
        "generated_figures": len(assets),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analysis_dir", type=Path)
    print(json.dumps(verify(parser.parse_args().analysis_dir), indent=2))
