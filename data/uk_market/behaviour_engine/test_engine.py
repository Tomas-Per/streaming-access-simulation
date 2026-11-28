"""Behaviour-engine tests. Synthetic fixture markets are never empirical observations."""

import hashlib
import io
import json
import random
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from fractions import Fraction as F
from pathlib import Path
from unittest.mock import patch

import engine
import replay
from engine import DATA, Market, Offer, market_from_dataset, number, pence, plan
from market_data import load_document
from oracle import exhaustive_metrics
from replay import audit_trace


def request(title="a", arrival=1, value="10", wait=0):
    return {
        "id": "r_" + title,
        "title_id": title,
        "arrival_cycle": arrival,
        "value": value,
        "max_deferral": wait,
    }


def fixture(plans=(), tx=(), titles=("a", "b", "c")):
    return Market({t: {"title": t} for t in titles}, tuple(plans), tuple(tx))


def subscription(pid="P", provider="Service", price=200, titles=("a", "b"), cycles=1, ads=False):
    return Offer(
        pid, provider, "subscription", price, frozenset(titles), cycles, ads, ("SYNTHETIC",)
    )


def transaction(t="a", price=349, mode="rent", provider="Store", ads=False):
    return Offer(mode + "_" + t, provider, mode, price, frozenset([t]), 0, ads, ("SYNTHETIC",))


def config(reqs=None, T=1, budget="20", **changes):
    return dict(
        {
            "id": "synthetic_test",
            "horizon_cycles": T,
            "budgets_gbp": [budget] * T,
            "future_market": "frozen_snapshot_assumption",
            "requests": reqs or [request()],
            "legal_only": True,
            "unlicensed_requests": [],
            "allow_ads": True,
            "allow_annual_purchase": False,
            "money_weight": "1",
            "delay_discount": "0.8",
            "unlicensed_aversion": "5",
            "unlicensed_effort": "1",
            "legal_interface_cost": "0",
            "subscription_activation_cost": "0",
            "contract_assumptions": {},
            "initial_prepaid": [],
        },
        **changes,
    )


def contracts(*ids):
    return {
        pid: {
            "id": "TEST_CONTRACT_" + pid,
            "statement": "Synthetic renewable period, not observed retailer terms.",
        }
        for pid in ids
    }


def prepaid(pid="P", end=1):
    return [
        {
            "plan_id": pid,
            "paid_through_cycle": end,
            "assumption_id": "TEST_INITIAL_" + pid,
            "statement": "Explicit synthetic pre-experiment expiry.",
        }
    ]


class EngineTests(unittest.TestCase):
    def run_case(self, market, raw):
        r = plan(market, raw)
        self.assertTrue(audit_trace(market, raw, r)["passed"])
        return r

    def test_exact_numeric_inputs(self):
        self.assertEqual(pence("3.49"), 349)
        self.assertEqual(number("0.8"), F(4, 5))
        for value in ["NaN", "Infinity", "-1", "1/3", 0.8, True]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                number(value)
        with self.assertRaises(ValueError):
            pence("0.001")

    def test_budget_boundary(self):
        m = fixture(tx=[transaction()])
        yes = self.run_case(m, config(budget="3.49"))
        no = self.run_case(m, config(budget="3.48"))
        self.assertEqual(yes["cash_spend_gbp"], "3.49")
        self.assertEqual(no["terminal_counts"]["abandoned"], 1)

    def test_rent_not_buy_plus_rent(self):
        r = self.run_case(fixture(tx=[transaction(), transaction(price=799, mode="buy")]), config())
        self.assertEqual(r["trace"][0]["request_actions"][0]["action"], "rent")
        self.assertEqual(r["cash_spend_gbp"], "3.49")

    def test_shared_plan(self):
        r = self.run_case(
            fixture(plans=[subscription()]),
            config([request("a"), request("b")], contract_assumptions=contracts("P")),
        )
        self.assertEqual(r["cash_spend_gbp"], "2.00")
        self.assertEqual(r["terminal_counts"]["completed_legal"], 2)
        self.assertEqual(r["score_points"], "18")

    def test_prepaid_then_renew(self):
        r = self.run_case(
            fixture(plans=[subscription()]),
            config(
                [request("a"), request("b", 2)],
                T=2,
                contract_assumptions=contracts("P"),
                initial_prepaid=prepaid(),
            ),
        )
        self.assertEqual([s["cash_spend_gbp"] for s in r["trace"]], ["0.00", "2.00"])
        self.assertEqual(r["trace"][1]["subscription_events"][0]["event"], "renewal")
        self.assertEqual(r["subscription_activations"], 0)

    def test_prepaid_not_free_forever(self):
        r = self.run_case(
            fixture(plans=[subscription()]),
            config(
                [request("b", 2)],
                T=2,
                budget="0",
                contract_assumptions=contracts("P"),
                initial_prepaid=prepaid(),
            ),
        )
        self.assertEqual(r["terminal_counts"]["abandoned"], 1)
        self.assertEqual(r["trace"][1]["active_plans"], [])
        self.assertEqual(r["trace"][1]["subscription_events"][0]["event"], "non_renewal")

    def test_nonrenew_and_rejoin_rotation(self):
        r = self.run_case(
            fixture(plans=[subscription()]),
            config([request("a"), request("b", 3)], T=3, contract_assumptions=contracts("P")),
        )
        self.assertEqual(r["cash_spend_gbp"], "4.00")
        self.assertEqual(
            [[e["event"] for e in s["subscription_events"]] for s in r["trace"]],
            [["new"], ["non_renewal"], ["rejoin"]],
        )
        self.assertEqual(r["subscription_activations"], 2)

    def test_activation_cost_not_renewal_cost(self):
        r = self.run_case(
            fixture(plans=[subscription()]),
            config(
                [request("a"), request("b", 2)],
                T=2,
                contract_assumptions=contracts("P"),
                subscription_activation_cost="1",
            ),
        )
        self.assertEqual(r["score_points"], "15")
        self.assertEqual(
            [s["score_components"]["activation_penalty"] for s in r["trace"]], ["1", "0"]
        )

    def test_no_budget_rollover(self):
        r = self.run_case(
            fixture(tx=[transaction()]), config([request("a", 2)], T=2, budgets_gbp=["10", "0"])
        )
        self.assertEqual(r["terminal_counts"]["abandoned"], 1)
        self.assertEqual(r["cash_spend_gbp"], "0.00")

    def test_wait_then_actual_completion(self):
        r = self.run_case(
            fixture(tx=[transaction()]), config([request(wait=1)], T=2, budgets_gbp=["0", "4"])
        )
        self.assertEqual([s["request_actions"][0]["action"] for s in r["trace"]], ["delay", "rent"])
        self.assertEqual(r["score_points"], "4.51")
        self.assertEqual(r["trace"][0]["score_components"]["consumption"], "0")
        self.assertEqual(r["delay_events"], 1)

    def test_no_completion_before_arrival(self):
        r = self.run_case(fixture(tx=[transaction()]), config([request(arrival=2)], T=2))
        self.assertEqual(r["trace"][0]["request_actions"], [])
        self.assertEqual(r["terminal_requests"][0]["exit_cycle"], 2)

    def test_terminal_pending_not_abandoned(self):
        r = self.run_case(fixture(), config([request(wait=1)], budget="0"))
        self.assertEqual(r["terminal_counts"]["pending_right_censored"], 1)
        self.assertEqual(r["terminal_counts"]["abandoned"], 0)
        self.assertEqual(r["score_points"], "0")
        self.assertGreater(r["primary_score_optimal_plan_count"], 1)

    def test_deadline_cannot_stay_pending(self):
        r = self.run_case(fixture(), config([request(wait=1)], T=2, budget="0"))
        self.assertEqual(r["terminal_counts"]["pending_right_censored"], 0)
        self.assertEqual(r["terminal_counts"]["abandoned"], 1)

    def test_no_double_completion(self):
        r = self.run_case(fixture(tx=[transaction()]), config(T=3))
        self.assertEqual(sum(len(s["request_actions"]) for s in r["trace"]), 1)
        self.assertEqual(r["cash_spend_gbp"], "3.49")

    def test_unlicensed_must_be_explicitly_enabled(self):
        m = fixture()
        r = self.run_case(m, config(legal_only=False))
        self.assertEqual(r["unlicensed_completions"], 0)
        yes = self.run_case(m, config(legal_only=False, unlicensed_requests=["r_a"]))
        self.assertEqual(yes["unlicensed_completions"], 1)

    def test_legal_only_is_hard_constraint(self):
        r = self.run_case(
            fixture(),
            config(
                legal_only=True,
                unlicensed_requests=["r_a"],
                unlicensed_aversion="0",
                unlicensed_effort="0",
            ),
        )
        self.assertEqual(r["terminal_counts"]["abandoned"], 1)

    def test_aversion_changes_choice_not_rights(self):
        m = fixture(tx=[transaction()])
        a = self.run_case(
            m, config(legal_only=False, unlicensed_requests=["r_a"], unlicensed_aversion="0")
        )
        b = self.run_case(
            m, config(legal_only=False, unlicensed_requests=["r_a"], unlicensed_aversion="8")
        )
        self.assertEqual(a["unlicensed_completions"], 1)
        self.assertEqual(b["terminal_counts"]["completed_legal"], 1)

    def test_tie_preference_sensitivity(self):
        m = fixture(tx=[transaction(price=0, mode="free_with_ads", ads=True)])
        raw = config(
            legal_only=False,
            unlicensed_requests=["r_a"],
            unlicensed_aversion="0",
            unlicensed_effort="0",
        )
        a = self.run_case(m, raw)
        b = self.run_case(m, dict(raw, prefer_unlicensed_on_tie=True))
        self.assertEqual(a["unlicensed_completions"], 0)
        self.assertEqual(b["unlicensed_completions"], 1)
        self.assertEqual(a["score_points"], b["score_points"])

    def test_distinct_interface_not_per_title(self):
        r = self.run_case(
            fixture(tx=[transaction("a", 100), transaction("b", 100)]),
            config([request("a"), request("b")], legal_interface_cost="3"),
        )
        self.assertEqual(r["score_points"], "15")
        self.assertEqual(r["trace"][0]["legal_interfaces_used"], ["Store"])

    def test_unknown_ads_excluded(self):
        m = fixture(plans=[subscription(ads=None)])
        r = self.run_case(m, config(allow_ads=False, contract_assumptions=contracts("P")))
        self.assertEqual(r["terminal_counts"]["abandoned"], 1)

    def test_prepaid_ad_status_still_matters(self):
        r = self.run_case(
            fixture(plans=[subscription(ads=True)]),
            config(allow_ads=False, initial_prepaid=prepaid()),
        )
        self.assertEqual(r["terminal_counts"]["abandoned"], 1)
        self.assertEqual(r["trace"][0]["active_plans"], ["P"])

    def test_contract_assumption_required(self):
        r = self.run_case(fixture(plans=[subscription()]), config())
        self.assertEqual(r["terminal_counts"]["abandoned"], 1)

    def test_annual_upfront_gate(self):
        m = fixture(plans=[subscription("Y", price=11990, cycles=12)])
        raw = config(budget="12", contract_assumptions=contracts("Y"), allow_annual_purchase=True)
        r = self.run_case(m, raw)
        self.assertEqual(r["terminal_counts"]["abandoned"], 1)
        enough = self.run_case(m, dict(raw, budgets_gbp=["120"], requests=[request(value="200")]))
        self.assertEqual(enough["cash_spend_gbp"], "119.90")
        self.assertEqual(enough["unused_prepaid_after_horizon"], {"Y": 12})

    def test_annual_disabled_by_default(self):
        r = self.run_case(
            fixture(plans=[subscription("Y", price=100, cycles=12)]),
            config(contract_assumptions=contracts("Y")),
        )
        self.assertEqual(r["terminal_counts"]["abandoned"], 1)

    def test_existing_annual_no_new_charge(self):
        r = self.run_case(
            fixture(plans=[subscription("Y", price=100, cycles=12)]),
            config(budget="0", initial_prepaid=prepaid("Y", 12)),
        )
        self.assertEqual(r["cash_spend_gbp"], "0.00")
        self.assertEqual(r["terminal_counts"]["completed_legal"], 1)

    def test_no_replace_locked_provider_tier(self):
        m = fixture(
            plans=[subscription("P", titles=("b",)), subscription("Q", price=100, titles=("a",))]
        )
        r = self.run_case(m, config(initial_prepaid=prepaid(), contract_assumptions=contracts("Q")))
        self.assertEqual(r["terminal_counts"]["abandoned"], 1)

    def test_boundary_tier_change_allowed(self):
        m = fixture(
            plans=[subscription("P", titles=("a",)), subscription("Q", price=100, titles=("b",))]
        )
        r = self.run_case(
            m,
            config(
                [request("a"), request("b", 2)],
                T=2,
                initial_prepaid=prepaid(),
                contract_assumptions=contracts("Q"),
            ),
        )
        self.assertEqual(r["terminal_counts"]["completed_legal"], 2)
        self.assertEqual(r["trace"][1]["active_plans"], ["Q"])
        self.assertEqual(r["trace"][1]["subscription_events"][0]["event"], "renewal")

    def test_high_priority_can_outweigh_more_titles(self):
        m = fixture(tx=[transaction("a", 300), transaction("b", 100), transaction("c", 100)])
        r = self.run_case(
            m,
            config(
                [request("a", value="20"), request("b", value="1"), request("c", value="1")],
                budget="3",
            ),
        )
        self.assertEqual(r["terminal_counts"]["completed_legal"], 1)
        self.assertEqual(r["terminal_requests"][0]["state"], "completed_legal")

    def test_unknown_identity_rejected(self):
        with self.assertRaises(ValueError):
            plan(fixture(), config([request("unknown")]))

    def test_duplicate_request_or_title_rejected(self):
        for reqs in [[request(), request()], [request(), dict(request(), id="other")]]:
            with self.subTest(reqs=reqs), self.assertRaises(ValueError):
                plan(fixture(), config(reqs))

    def test_invalid_configuration_rejected(self):
        for kwargs in [
            dict(future_market="historical_fact"),
            dict(budgets_gbp=[]),
            dict(allow_ads="false"),
            dict(delay_discount="1.1"),
            dict(unlicensed_requests=["unknown"]),
            dict(contract_assumptions=contracts("unknown")),
        ]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                plan(fixture(), config(**kwargs))

    def test_initial_multiple_tiers_rejected(self):
        m = fixture(plans=[subscription("P"), subscription("Q")])
        with self.assertRaises(ValueError):
            plan(m, config(initial_prepaid=prepaid("P") + prepaid("Q")))

    def test_resource_limits_fail_no_partial_results(self):
        for limit in [dict(max_states=1), dict(max_transitions=1)]:
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                plan(fixture(tx=[transaction()]), config(T=2, **limit))

    def test_replay_rejects_tampering(self):
        m, c = fixture(tx=[transaction()]), config()
        r = self.run_case(m, c)
        bad = deepcopy(r)
        bad["trace"][0]["cash_spend_gbp"] = "0.00"
        with self.assertRaises(ValueError):
            audit_trace(m, c, bad)
        bad = deepcopy(r)
        bad["trace"][0]["request_actions"] *= 2
        with self.assertRaises(ValueError):
            audit_trace(m, c, bad)
        bad = deepcopy(r)
        bad["terminal_counts"]["abandoned"] = 100
        with self.assertRaises(ValueError):
            audit_trace(m, c, bad)

    def test_deterministic_repeated_run(self):
        m, c = (
            fixture(plans=[subscription()], tx=[transaction()]),
            config([request("a"), request("b", 2)], T=2, contract_assumptions=contracts("P")),
        )
        self.assertEqual(plan(m, c), plan(m, c))

    def test_canonical_six_request_cost_and_routes(self):
        m = market_from_dataset()
        c = config(
            [request(t, value="100") for t in m.titles],
            budget="1000",
            contract_assumptions=contracts(*(p.id for p in m.plans)),
        )
        r = self.run_case(m, c)
        # Three rentals, Apple TV, Disney+ and free ITVX access. Each title has
        # independent coverage here, so no cheaper cross-title bundle is possible.
        expected_pence = 3 * 349 + 999 + 1199
        self.assertEqual(r["terminal_counts"]["completed_legal"], 6)
        self.assertEqual(pence(r["cash_spend_gbp"]), expected_pence)
        self.assertEqual(F(r["score_points"]), 600 - F(expected_pence, 100))
        self.assertEqual(
            {a["title_id"]: a["offer_id"] for a in r["trace"][0]["request_actions"]},
            {
                "film_dune_part_two_2024": "O07",
                "film_oppenheimer_2023": "O09",
                "film_parasite_2019": "O04",
                "film_banshees_2022": "O11",
                "tv_severance_2022_s1": "O02",
                "tv_the_bear_2022_s1": "O01",
            },
        )
        self.assertEqual(r["dataset_id"], "uk_film_tv")
        self.assertEqual(r["model_assumptions"], list(m.model_assumptions))

    def test_canonical_prepaid_access_does_not_expand_coverage(self):
        m = market_from_dataset()
        r = self.run_case(
            m,
            config(
                [request("tv_the_bear_2022_s1"), request("film_banshees_2022")],
                budget="0",
                initial_prepaid=prepaid("O01"),
            ),
        )
        states = {r["title_id"]: r["state"] for r in r["terminal_requests"]}
        self.assertEqual(
            states,
            {
                "tv_the_bear_2022_s1": "completed_legal",
                "film_banshees_2022": "abandoned",
            },
        )
        self.assertEqual(r["cash_spend_gbp"], "0.00")

    def test_canonical_offer_assumptions_and_sources_replayed(self):
        m = market_from_dataset()
        c = config(
            [request("film_dune_part_two_2024")],
            budget="0",
            allow_ads=False,
            initial_prepaid=prepaid("O06"),
        )
        r = self.run_case(m, c)
        action = r["trace"][0]["request_actions"][0]
        self.assertEqual(action["offer_id"], "O06")
        self.assertEqual(action["source_ids"], ["S010", "S011", "S012", "S019"])
        self.assertEqual(action["assumption_ids"], ["A_NOW_COMPOSITE", "A_PROMO_TOLERANCE"])
        for field, value in (("source_ids", []), ("assumption_ids", []), ("provider", "Other")):
            bad = deepcopy(r)
            bad["trace"][0]["request_actions"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit_trace(m, c, bad)

    def test_replay_rejects_dataset_and_contract_tampering(self):
        m = market_from_dataset()
        c = config(
            [request("tv_severance_2022_s1", value="20")], contract_assumptions=contracts("O02")
        )
        r = self.run_case(m, c)
        for field, value in (
            ("dataset_id", "other"),
            ("model_assumptions", []),
            ("input_sha256", {}),
        ):
            bad = deepcopy(r)
            bad[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit_trace(m, c, bad)
        for field, value in (
            ("contract_assumption_id", "other"),
            ("source_ids", []),
            ("entitlement_assumption_ids", ["unknown"]),
            ("provider", "Other"),
            ("event", "rejoin"),
        ):
            bad = deepcopy(r)
            bad["trace"][0]["subscription_events"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit_trace(m, c, bad)

    def test_cli_loads_once_and_replays_the_same_market(self):
        raw = config([request("film_parasite_2019")], budget="0")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            household_path, output_path = root / "household.json", root / "result.json"
            household_path.write_text(json.dumps(raw), encoding="utf-8")
            custom_path = root / "market.json"
            doc = load_document()
            doc["dataset_id"] = "custom_test_market"
            custom_path.write_text(json.dumps(doc), encoding="utf-8")
            for supplied, expected_id in (
                (None, "uk_film_tv"),
                (custom_path, "custom_test_market"),
            ):
                argv = [
                    "engine.py",
                    "--household",
                    str(household_path),
                    "--output",
                    str(output_path),
                ]
                if supplied is not None:
                    argv += ["--market", str(supplied)]
                with (
                    self.subTest(market=expected_id),
                    patch.object(sys, "argv", argv),
                    patch.object(
                        engine, "market_from_dataset", wraps=market_from_dataset
                    ) as loader,
                    patch.object(engine, "load_document", wraps=load_document) as reader,
                    patch.object(engine, "plan", wraps=plan) as planner,
                    patch.object(replay, "audit_trace", wraps=audit_trace) as auditor,
                    redirect_stdout(io.StringIO()),
                ):
                    engine.main()
                    loader.assert_called_once_with(supplied or DATA / "market.json")
                    reader.assert_called_once()
                    planner.assert_called_once()
                    auditor.assert_called_once()
                    self.assertIs(planner.call_args.args[0], auditor.call_args.args[0])
                    result = json.loads(output_path.read_text(encoding="utf-8"))
                    self.assertEqual(result["dataset_id"], expected_id)
                    self.assertEqual(result["cash_spend_gbp"], "0.00")
                    self.assertEqual(result["terminal_counts"]["completed_legal"], 1)
                    self.assertTrue(result["trace_audit"]["passed"])

    def test_oracle_metrics_and_node_counts_preserve_provider_history_rules(self):
        m = fixture(plans=[subscription()])
        c = config([request("a"), request("b", 3)], T=3, contract_assumptions=contracts("P"))
        for past in ([], ["Service"]):
            raw = dict(c, previously_held_providers=past)
            self.assertEqual(exhaustive_metrics(m, raw), ((F(16), 400, 0, 2), 28))
            r = self.run_case(m, raw)
            self.assertEqual(
                r["trace"][0]["subscription_events"][0]["event"], "rejoin" if past else "new"
            )
        raw = dict(c, initial_prepaid=prepaid())
        self.assertEqual(exhaustive_metrics(m, raw), ((F(18), 200, 0, 1), 19))
        self.assertEqual(self.run_case(m, raw)["cash_spend_gbp"], "2.00")

    def test_six_cycle_boundary(self):
        m = fixture(plans=[subscription()])
        c = config([request(arrival=6)], T=6, contract_assumptions=contracts("P"))
        r = self.run_case(m, c)
        self.assertTrue(all(not s["request_actions"] for s in r["trace"][:5]))
        self.assertEqual(r["terminal_requests"][0]["exit_cycle"], 6)
        self.assertEqual(r["cash_spend_gbp"], "2.00")

    def test_foresight_prebuys_annual_with_full_upfront_charge(self):
        m = fixture(plans=[subscription("Y", price=200, cycles=12)])
        c = config(
            [request(arrival=2)],
            T=2,
            budgets_gbp=["2", "0"],
            contract_assumptions=contracts("Y"),
            allow_annual_purchase=True,
        )
        r = self.run_case(m, c)
        self.assertEqual([s["cash_spend_gbp"] for s in r["trace"]], ["2.00", "0.00"])
        self.assertEqual(r["terminal_counts"]["completed_legal"], 1)
        expected, _ = exhaustive_metrics(m, c)
        self.assertEqual(F(r["score_points"]), expected[0])

    def test_replay_rejects_terminal_identity_tampering(self):
        m, c = fixture(tx=[transaction()]), config()
        r = self.run_case(m, c)
        bad = deepcopy(r)
        bad["terminal_requests"][0]["title_id"] = "unknown"
        with self.assertRaises(ValueError):
            audit_trace(m, c, bad)

    def test_independent_multicycle_oracle_100_markets(self):
        rng = random.Random(691031)
        for sample in range(100):
            T = rng.choice([2, 3])
            nt = rng.choice([1, 2]) if T == 3 else rng.choice([1, 2, 3])
            titles = tuple("abc"[:nt])
            ps = []
            for i in range(rng.choice([1, 2])):
                cover = tuple(t for t in titles if rng.choice([True, False]))
                ps.append(
                    subscription(
                        "P" + str(i),
                        provider="S" + str(rng.randrange(2)),
                        price=rng.choice([100, 200, 300]),
                        titles=cover,
                        cycles=12 if sample % 17 == 0 else 1,
                        ads=rng.choice([False, True, None]),
                    )
                )
            txs = [
                transaction(
                    t, rng.choice([100, 200, 400]), provider="Store" + str(rng.randrange(2))
                )
                for t in titles
                if rng.choice([True, False])
            ]
            m = fixture(ps, txs, titles)
            reqs = [
                request(t, rng.randrange(1, T + 1), str(rng.randrange(1, 9)), rng.randrange(2))
                for t in titles
            ]
            initial = prepaid(ps[0].id, rng.choice([0, 1, 3])) if sample % 4 == 0 else []
            c = config(
                reqs,
                T=T,
                budgets_gbp=[str(rng.randrange(0, 7)) for _ in range(T)],
                contract_assumptions=contracts(*(p.id for p in ps)),
                initial_prepaid=initial,
                legal_only=rng.choice([False, True]),
                unlicensed_requests=[r["id"] for r in reqs],
                delay_discount=rng.choice(["0.5", "0.8", "1"]),
                unlicensed_aversion=str(rng.randrange(5)),
                legal_interface_cost=str(rng.randrange(2)),
                subscription_activation_cost=str(rng.randrange(2)),
                allow_annual_purchase=True,
                allow_ads=rng.choice([True, False]),
                prefer_unlicensed_on_tie=bool(sample % 2),
            )
            with self.subTest(sample=sample):
                actual = self.run_case(m, c)
                expected, nodes = exhaustive_metrics(m, c)
                self.assertEqual(
                    (
                        F(actual["score_points"]),
                        pence(actual["cash_spend_gbp"]),
                        actual["unlicensed_completions"],
                        actual["subscription_activations"],
                    ),
                    expected,
                )
                self.assertGreater(nodes, 0)


class MarketDocumentTests(unittest.TestCase):
    def test_canonical_identity_order_and_file_hash(self):
        doc = load_document()
        m = market_from_dataset()
        self.assertEqual(len(m.titles), 6)
        self.assertEqual(len(doc["offers"]), 12)
        self.assertEqual(len(doc["source_registry"]), 21)
        self.assertEqual([p.id for p in m.plans], ["O02", "O03", "O01", "O05", "O06"])
        self.assertEqual(
            [p.id for p in m.transactions], ["O07", "O08", "O09", "O10", "O11", "O12", "O04"]
        )
        self.assertEqual(m.candidates, ())
        self.assertEqual(m.titles, doc["titles"])
        self.assertEqual(
            {a["id"] for a in m.model_assumptions},
            {"A_FIXED_MARKET", "A_NOW_COMPOSITE", "A_PROMO_TOLERANCE"},
        )
        self.assertEqual(
            m.input_hashes,
            {
                "data/uk_market/market.json": hashlib.sha256(
                    (DATA / "market.json").read_bytes()
                ).hexdigest()
            },
        )
        self.assertEqual(m, market_from_dataset(DATA / "market.json"))

    def test_document_copy_and_in_memory_loading(self):
        original = load_document()
        before = deepcopy(original)
        with patch.object(Path, "read_text", side_effect=AssertionError("Unexpected file read")):
            copied = load_document(document=original)
            m = market_from_dataset(document=original)
        copied["offers"][0]["sources"].clear()
        m.titles["film_dune_part_two_2024"]["title"] = "Changed copy"
        self.assertEqual(original, before)
        self.assertEqual(m.input_hashes, {})

    def test_generic_validator_accepts_one_title_and_annual_contract(self):
        doc = load_document()
        doc["offers"] = [next(o for o in doc["offers"] if o["id"] == "O02")]
        doc["offers"][0]["cycles"] = 12
        tid = doc["offers"][0]["covers"][0]
        doc["titles"] = {tid: doc["titles"][tid]}
        m = market_from_dataset(document=doc)
        self.assertEqual(len(m.titles), 1)
        self.assertEqual(m.plans[0].cycles, 12)

    def test_invalid_offer_metadata_rejected(self):
        original = load_document()
        invalid = [
            ("id", ""),
            ("provider", ""),
            ("mode", "unknown"),
            ("covers", []),
            ("covers", ["unknown"]),
            ("covers", ["film_dune_part_two_2024"] * 2),
            ("cycles", True),
            ("cycles", 1),
            ("ads", 0),
            ("ads", "false"),
            ("sources", []),
            ("sources", ["unknown"]),
            ("sources", ["S014", "S014"]),
            ("assumptions", ["unknown"]),
            ("assumptions", ["A_FIXED_MARKET"] * 2),
            ("contract_id", "A_MONTH_APPLE"),
        ] + [
            ("price_gbp", value) for value in (True, 3.49, "-1", "NaN", "Infinity", "1/2", "0.001")
        ]
        for field, value in invalid:
            doc = deepcopy(original)
            doc["offers"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                load_document(document=doc)

    def test_contract_and_free_offer_validation(self):
        original = load_document()
        for oid, field, values in (
            ("O02", "contract_id", [None, "unknown", ""]),
            ("O02", "cycles", [0, 2, True]),
            ("O04", "price_gbp", ["0.01"]),
            ("O04", "ads", [False, None]),
        ):
            for value in values:
                doc = deepcopy(original)
                next(o for o in doc["offers"] if o["id"] == oid)[field] = value
                with (
                    self.subTest(offer=oid, field=field, value=value),
                    self.assertRaises(ValueError),
                ):
                    load_document(document=doc)

    def test_duplicate_and_unregistered_identities_rejected(self):
        original = load_document()
        mutations = [
            lambda d: d["offers"].append(deepcopy(d["offers"][0])),
            lambda d: d["titles"]["film_dune_part_two_2024"].update(id="other"),
            lambda d: d["source_registry"].pop("S014"),
            lambda d: d["assumption_registry"].pop("A_MONTH_APPLE"),
            lambda d: d["assumption_registry"].update(A_FIXED_MARKET=""),
            lambda d: d.update(base_assumption_ids=["unknown"]),
            lambda d: d.update(base_assumption_ids=["A_FIXED_MARKET"] * 2),
        ]
        for index, mutate in enumerate(mutations):
            doc = deepcopy(original)
            mutate(doc)
            with self.subTest(index=index), self.assertRaises(ValueError):
                load_document(document=doc)

    def test_schema_and_market_validation(self):
        original = load_document()
        for field, value in (
            ("schema_version", True),
            ("schema_version", 2),
            ("region", "US"),
            ("currency", "USD"),
            ("dataset_id", ""),
            ("account_playback_tested", "false"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                load_document(document=dict(original, **{field: value}))

    def test_duplicate_json_registry_keys_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "market.json"
            path.write_text('{"titles": {"t": {}, "t": {}}}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                load_document(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
