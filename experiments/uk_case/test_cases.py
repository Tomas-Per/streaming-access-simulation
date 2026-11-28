"""Case transformations and bounded synthetic checks; no behavioural validation."""

import tempfile
import unittest
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction as F
from pathlib import Path
from unittest.mock import patch

from case_adapter import (
    canonical_input_hashes,
    execution_household,
    legal_union,
    load_market,
    pence,
    prepare,
    read,
    round_scaled_pence,
    validate_document,
    validate_resource_limits,
)
from engine import Settings, plan
from market_data import load_document
from oracle import exhaustive_metrics
from replay import audit_trace
from run_cases import execute_job, load_design, paired_contrasts, reconcile, run_suite, summarise

P = read("inputs/protocol.json")
SC = {r["id"]: r for r in P["scenarios"]}
BASE = P["base_profiles"][1]


def small_household():
    raw = deepcopy(BASE)
    raw.update(id="tiny_adapter_diagnostic", horizon_cycles=1, budgets_gbp=["20.00"])
    raw["requests"] = [
        {
            "id": "dune",
            "title_id": "film_dune_part_two_2024",
            "arrival_cycle": 1,
            "value": "10",
            "max_deferral": 0,
        },
        {
            "id": "bear",
            "title_id": "tv_the_bear_2022_s1",
            "arrival_cycle": 1,
            "value": "10",
            "max_deferral": 0,
        },
    ]
    raw["unlicensed_requests"] = ["dune", "bear"]
    return raw


class CaseTests(unittest.TestCase):
    def test_canonical_market_has_exact_routes_and_order(self):
        market, rows, doc = load_market()
        self.assertEqual(market.dataset_id, "uk_film_tv")
        self.assertEqual(len(doc["titles"]), 6)
        self.assertEqual(set(rows), {f"O{i:02d}" for i in range(1, 13)})
        self.assertEqual([p.id for p in market.plans], ["O02", "O03", "O01", "O05", "O06"])
        self.assertEqual(
            [p.id for p in market.transactions], ["O07", "O08", "O09", "O10", "O11", "O12", "O04"]
        )
        self.assertEqual(rows["O01"]["covers"], ["tv_the_bear_2022_s1"])
        self.assertEqual(rows["O05"]["covers"], ["film_dune_part_two_2024"])
        self.assertEqual(rows["O04"]["covers"], ["film_parasite_2019"])
        self.assertEqual(legal_union(market), frozenset(doc["titles"]))
        self.assertEqual(market.candidates, ())

    def test_canonical_prices_modes_contracts_and_ads(self):
        market, rows, _ = load_market()
        expected = {
            "O01": (1199, "subscription", False),
            "O02": (999, "subscription", False),
            "O03": (699, "subscription", None),
            "O04": (0, "free_with_ads", True),
            "O05": (999, "subscription", True),
            "O06": (1599, "subscription", False),
            "O07": (349, "rent", False),
            "O08": (999, "buy", False),
            "O09": (349, "rent", False),
            "O10": (799, "buy", False),
            "O11": (349, "rent", False),
            "O12": (1199, "buy", False),
        }
        self.assertEqual(
            {o.id: (o.price, o.mode, o.ads) for o in market.plans + market.transactions}, expected
        )
        self.assertTrue(all(p.cycles == 1 and rows[p.id]["contract_id"] for p in market.plans))
        self.assertTrue(
            all(t.cycles == 0 and rows[t.id]["contract_id"] is None for t in market.transactions)
        )

    def test_sources_and_assumptions_resolve(self):
        market, rows, doc = load_market()
        for row in rows.values():
            self.assertTrue(row["sources"])
            self.assertLessEqual(set(row["sources"]), set(doc["source_registry"]))
            self.assertLessEqual(set(row["assumptions"]), set(doc["assumption_registry"]))
            if row["contract_id"] is not None:
                self.assertIn(row["contract_id"], doc["assumption_registry"])
        self.assertEqual(
            {a["id"] for a in market.model_assumptions},
            set(doc["base_assumption_ids"])
            | {a for row in rows.values() for a in row["assumptions"]},
        )
        self.assertEqual(market.input_hashes, canonical_input_hashes())

    def test_shared_document_loader_defensively_copies(self):
        doc = load_document()
        loaded = validate_document(doc)
        loaded["offers"][0]["covers"].clear()
        self.assertTrue(doc["offers"][0]["covers"])

    def test_invalid_market_fields_are_rejected(self):
        for key, value in (
            ("sources", ["unregistered"]),
            ("assumptions", ["unregistered"]),
            ("covers", []),
            ("covers", ["unknown_title"]),
            ("covers", ["film_dune_part_two_2024"] * 2),
            ("ads", "false"),
            ("price_gbp", "-1.00"),
            ("price_gbp", "1.001"),
            ("price_gbp", 3.49),
            ("cycles", True),
            ("mode", "unsupported"),
        ):
            with self.subTest(field=key, value=value):
                doc = load_document()
                doc["offers"][0][key] = value
                with self.assertRaises(ValueError):
                    validate_document(doc)

    def test_duplicate_id_and_wrong_case_size_rejected(self):
        doc = load_document()
        doc["offers"][1]["id"] = doc["offers"][0]["id"]
        with self.assertRaises(ValueError):
            validate_document(doc)
        doc = load_document()
        doc["offers"].pop()
        with self.assertRaises(ValueError):
            validate_document(doc)

    def test_unsupported_or_unregistered_contract_rejected(self):
        for key, value in (("cycles", 6), ("contract_id", "unknown")):
            doc = load_document()
            next(row for row in doc["offers"] if row["mode"] == "subscription")[key] = value
            with self.assertRaises(ValueError):
                validate_document(doc)

    def test_free_price_must_be_zero(self):
        doc = load_document()
        next(row for row in doc["offers"] if row["mode"] == "free_with_ads")["price_gbp"] = "0.01"
        with self.assertRaises(ValueError):
            validate_document(doc)

    def test_half_up_rounding_and_free(self):
        for price, multiplier, expected in (
            (2, "0.75", 2),
            (349, "0.75", 262),
            (349, "1.25", 436),
            (0, "1.25", 0),
        ):
            self.assertEqual(round_scaled_pence(price, multiplier), expected)
        for price, factor in ((2, 0.75), (True, "1"), (-1, "1"), (1, "-1")):
            with self.assertRaises(ValueError):
                round_scaled_pence(price, factor)

    def test_price_changes_prices_only(self):
        old, _, _ = load_market()
        for name in ("price_075", "price_125"):
            new, raw, _ = prepare(BASE, SC[name])
            for a, b in zip(old.plans + old.transactions, new.plans + new.transactions):
                self.assertEqual(
                    (a.id, a.provider, a.covers, a.ads, a.cycles, a.sources),
                    (b.id, b.provider, b.covers, b.ads, b.cycles, b.sources),
                )
                self.assertEqual(b.price, round_scaled_pence(a.price, SC[name]["multiplier"]))
            self.assertEqual(raw["money_weight"], BASE["money_weight"])
            self.assertEqual(raw["legal_interface_cost"], BASE["legal_interface_cost"])

    def test_coverage_changes_only_anchor_rights(self):
        old, _, _ = load_market()
        new, raw, _ = prepare(BASE, SC["coverage_anchor"])
        for a, b in zip(old.plans + old.transactions, new.plans + new.transactions):
            self.assertEqual(
                (a.id, a.provider, a.price, a.ads, a.cycles),
                (b.id, b.provider, b.price, b.ads, b.cycles),
            )
            self.assertEqual(b.covers, legal_union(old) if a.id == "O02" else a.covers)
        self.assertEqual(raw["legal_interface_cost"], BASE["legal_interface_cost"])

    def test_counterfactuals_preserve_legal_title_union(self):
        old, _, _ = load_market()
        for scenario in SC.values():
            market, raw, metadata = prepare(BASE, scenario)
            self.assertEqual(legal_union(market), legal_union(old))
            self.assertEqual(metadata["legal_titles_before_intervention"], sorted(old.titles))
            self.assertEqual(metadata["unknown_or_unclassified_titles"], [])
            for field in (
                "requests",
                "budgets_gbp",
                "horizon_cycles",
                "future_market",
                "prefer_unlicensed_on_tie",
                "allow_ads",
                "initial_prepaid",
            ):
                self.assertEqual(raw[field], BASE[field])

    def test_model_assumptions_survive_catalogue_transformations(self):
        old, _, _ = load_market()
        inherited = {a for offer in old.plans + old.transactions for a in offer.assumptions}
        for name, pid in (("coverage_anchor", "O02"), ("unified_10", "O00")):
            market, _, _ = prepare(BASE, SC[name])
            offer = next(p for p in market.plans if p.id == pid)
            self.assertLessEqual(
                inherited | {SC[name]["licence_assumption"]}, set(offer.assumptions)
            )

    def test_coordination_joint_multipliers_preserve_base_preferences(self):
        before = deepcopy(BASE)
        old, _, _ = load_market()
        market, raw, meta = prepare(BASE, SC["coordination_half"])
        self.assertEqual(BASE, before)
        self.assertEqual((market.plans, market.transactions), (old.plans, old.transactions))
        for key in ("legal_interface_cost", "subscription_activation_cost"):
            self.assertEqual(raw[key], "0.5")
            self.assertEqual(meta["original_household_effort_weights"][key], "1")
        self.assertEqual(raw["money_weight"], BASE["money_weight"])

    def test_unified_retains_every_existing_alternative(self):
        old, _, _ = load_market()
        for name, price in (
            ("unified_5", 500),
            ("unified_10", 1000),
            ("unified_15", 1500),
            ("unified_20", 2000),
        ):
            market, raw, _ = prepare(BASE, SC[name])
            self.assertEqual(market.plans[:-1], old.plans)
            self.assertEqual(market.transactions, old.transactions)
            unified = market.plans[-1]
            self.assertEqual(unified.covers, legal_union(old))
            self.assertEqual(
                (unified.id, unified.price, unified.sources, unified.ads, unified.cycles),
                ("O00", price, ("DESIGN_PROTOCOL",), False, 1),
            )
            self.assertIn("O00", raw["contract_assumptions"])

    def test_invalid_scenarios_rejected(self):
        scenarios = [{"id": "bad", "kind": "bad"}, {"id": "bad", "kind": "baseline"}]
        for field, value in (("ads", 0), ("catalogue_rule", "unsupported")):
            row = deepcopy(SC["unified_10"])
            row[field] = value
            scenarios.append(row)
        row = deepcopy(SC["coordination_half"])
        row["activation_multiplier"] = "1.01"
        scenarios.append(row)
        row = deepcopy(SC["coverage_anchor"])
        row["anchor_plan"] = "O99"
        scenarios.append(row)
        for scenario in scenarios:
            with self.subTest(scenario=scenario), self.assertRaises(ValueError):
                prepare(BASE, scenario)

    def test_now_price_and_ad_gate(self):
        market, raw, _ = prepare(small_household(), SC["baseline"])
        now = next(p for p in market.plans if p.id == "O05")
        fixture = replace(market, plans=(now,), transactions=())
        raw.update(
            legal_only=True,
            unlicensed_requests=[],
            requests=[raw["requests"][0]],
            budgets_gbp=["9.99"],
        )
        raw["requests"][0]["value"] = "30"
        raw["contract_assumptions"] = {now.id: raw["contract_assumptions"][now.id]}
        result = plan(fixture, raw)
        self.assertEqual(result["cash_spend_gbp"], "9.99")
        self.assertTrue(audit_trace(fixture, raw, result)["passed"])
        raw["allow_ads"] = False
        self.assertEqual(plan(fixture, raw)["terminal_counts"]["completed_legal"], 0)
        raw["allow_ads"] = True
        raw["budgets_gbp"] = ["9.98"]
        self.assertEqual(plan(fixture, raw)["terminal_counts"]["completed_legal"], 0)

    def test_composite_boost_exact_price(self):
        market, raw, _ = prepare(small_household(), SC["baseline"])
        now = next(p for p in market.plans if p.id == "O06")
        fixture = replace(market, plans=(now,), transactions=())
        raw.update(
            legal_only=True,
            unlicensed_requests=[],
            allow_ads=False,
            requests=[raw["requests"][0]],
            budgets_gbp=["15.99"],
        )
        raw["requests"][0]["value"] = "30"
        raw["contract_assumptions"] = {now.id: raw["contract_assumptions"][now.id]}
        self.assertEqual(plan(fixture, raw)["cash_spend_gbp"], "15.99")

    def test_itvx_free_advertising_gate(self):
        market, raw, _ = prepare(small_household(), SC["baseline"])
        free = next(x for x in market.transactions if x.id == "O04")
        raw.update(
            legal_only=True,
            unlicensed_requests=[],
            requests=[
                {
                    "id": "p",
                    "title_id": "film_parasite_2019",
                    "arrival_cycle": 1,
                    "value": "10",
                    "max_deferral": 0,
                }
            ],
            budgets_gbp=["0.00"],
            contract_assumptions={},
        )
        fixture = replace(market, plans=(), transactions=(free,))
        self.assertEqual(plan(fixture, raw)["terminal_counts"]["completed_legal"], 1)
        raw["allow_ads"] = False
        self.assertEqual(plan(fixture, raw)["terminal_counts"]["completed_legal"], 0)

    def test_pipeline_against_independent_tiny_oracle(self):
        for scenario in SC.values():
            with self.subTest(scenario=scenario["id"]):
                market, raw, _ = prepare(small_household(), scenario)
                result = plan(market, raw)
                expected, _ = exhaustive_metrics(market, raw)
                self.assertEqual(
                    (
                        F(result["score_points"]),
                        pence(result["cash_spend_gbp"]),
                        result["unlicensed_completions"],
                        result["subscription_activations"],
                    ),
                    expected,
                )
                self.assertTrue(audit_trace(market, raw, result)["passed"])
                self.assertTrue(reconcile(result)["passed"])

    def test_unified_objective_cannot_worsen_optional_offer(self):
        market, raw, _ = prepare(small_household(), SC["baseline"])
        base = plan(market, raw)
        for name in ("unified_5", "unified_10", "unified_15", "unified_20"):
            market, raw, _ = prepare(small_household(), SC[name])
            self.assertGreaterEqual(F(plan(market, raw)["score_points"]), F(base["score_points"]))

    def test_complete_case_grid_and_declared_execution_settings(self):
        _, configurations, scenarios, jobs = load_design("planned")
        self.assertEqual(len(jobs), 216)
        self.assertEqual(
            {(j["configuration_id"], j["scenario_id"]) for j in jobs},
            {(c, s) for c in configurations for s in scenarios},
        )
        for job in jobs:
            market, raw, _ = prepare(
                configurations[job["configuration_id"]]["household"], scenarios[job["scenario_id"]]
            )
            executed = execution_household(job["id"], raw)
            Settings(market, executed)
            self.assertEqual(
                {k: v for k, v in executed.items() if k not in ("max_states", "max_transitions")},
                raw,
            )
            self.assertEqual(set(job), {"id", "configuration_id", "scenario_id"})
        self.assertEqual(len(load_design("integration")[3]), 10)

    def test_resource_limits_exact_coverage_and_supported_bounds(self):
        jobs = read("inputs/planned_jobs.json")
        limits = read("inputs/resource_limits.json")
        self.assertEqual(validate_resource_limits(limits, jobs), limits)
        for field, value in (
            ("max_states", True),
            ("max_states", 0),
            ("max_states", 4000001),
            ("max_transitions", 320000001),
            ("max_transitions", "2"),
        ):
            bad = deepcopy(limits)
            bad[jobs[0]["id"]][field] = value
            with self.assertRaises(ValueError):
                validate_resource_limits(bad, jobs)
        bad = deepcopy(limits)
        del bad[jobs[0]["id"]]
        with self.assertRaises(ValueError):
            validate_resource_limits(bad, jobs)
        bad = deepcopy(limits)
        bad[jobs[0]["id"]]["budget"] = "50.00"
        with self.assertRaises(ValueError):
            validate_resource_limits(bad, jobs)

    def test_design_rejects_incomplete_duplicate_or_misidentified_jobs(self):
        jobs = read("inputs/planned_jobs.json")
        changed_identity = deepcopy(jobs)
        changed_identity[0]["scenario_id"] = "price_075"
        for changed in (jobs[:-1], jobs + jobs[:1], changed_identity):
            with patch(
                "run_cases.read",
                side_effect=lambda name: (
                    changed if name == "inputs/planned_jobs.json" else read(name)
                ),
            ):
                with self.assertRaises(ValueError):
                    load_design("planned")

    def test_real_resource_failure_returns_no_partial_solution(self):
        cfg = {"id": "tiny", "household": small_household()}
        cfg["household"]["max_states"] = 1
        job = {"id": "tiny__baseline", "configuration_id": "tiny", "scenario_id": "baseline"}
        with self.assertRaisesRegex(ValueError, "State limit reached"):
            execute_job(job, cfg, SC["baseline"])

    def test_engineering_limits_are_defaults_without_mutating_input(self):
        raw = small_household()
        before = deepcopy(raw)
        executed = execution_household("tiny__baseline", raw)
        self.assertEqual((executed["max_states"], executed["max_transitions"]), (100000, 2000000))
        self.assertEqual(raw, before)

    def test_paired_differences_same_configuration_and_cohort(self):
        cfg = {"id": "tiny", "household": small_household()}
        rows = []
        for name in ("baseline", "price_075"):
            job = {"id": "tiny__" + name, "configuration_id": "tiny", "scenario_id": name}
            rows.append(summarise(execute_job(job, cfg, SC[name])))
        contrasts = paired_contrasts(rows)
        self.assertEqual(len(contrasts), 1)
        self.assertEqual(
            F(contrasts[0]["delta_cash_gbp"]),
            F(pence(rows[1]["cash_spend_gbp"]) - pence(rows[0]["cash_spend_gbp"]), 100),
        )
        for key, value in (
            ("configuration_id", "different"),
            ("requests", rows[1]["requests"] + 1),
        ):
            bad = deepcopy(rows)
            bad[1][key] = value
            with self.assertRaises(ValueError):
                paired_contrasts(bad)
        with self.assertRaises(ValueError):
            paired_contrasts(rows + rows[:1])

    def test_replay_and_reconciler_reject_tampered_ledger(self):
        market, raw, _ = prepare(small_household(), SC["baseline"])
        result = plan(market, raw)
        result["trace"][0]["cash_spend_gbp"] = "123.45"
        with self.assertRaises(ValueError):
            audit_trace(market, raw, result)
        with self.assertRaises(ValueError):
            reconcile(result)

    def test_never_reuse_existing_output_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):
                run_suite("integration", Path(tmp))


class PackageExecutionTests(unittest.TestCase):
    def test_execution_failure_is_recorded_and_propagated(self):
        # Exercise the real integrity preflight, then inject a bounded execution failure.
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "fresh"
            with patch("run_cases.execute_job", side_effect=ValueError("fixture failure")):
                with self.assertRaisesRegex(ValueError, "fixture failure"):
                    run_suite("integration", out)
            from case_adapter import read_json

            manifest = read_json(out / "execution_manifest.json")
            self.assertEqual(manifest["status"], "failed")
            self.assertEqual(manifest["completed_jobs"], [])
            self.assertEqual(len(manifest["failures"]), 1)
            self.assertFalse((out / "summary.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
