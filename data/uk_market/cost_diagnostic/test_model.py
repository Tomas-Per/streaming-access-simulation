"""Regression and independent small-market oracle checks. Synthetic fixtures are tests, not empirical inputs."""

import random
import unittest
from itertools import product

from model import Action, Market, load_market, pence, solve

DUNE = "film_dune_part_two_2024"
OPP = "film_oppenheimer_2023"
PAR = "film_parasite_2019"
BAN = "film_banshees_2022"
SEV = "tv_severance_2022_s1"
BEAR = "tv_the_bear_2022_s1"


def household(titles, budget="100.00", **kwargs):
    return dict(desired_titles=titles, budget_gbp=budget, **kwargs)


def subscription(
    pid="P",
    provider="Service",
    titles=("a", "b"),
    price=200,
    period="month",
    ads=False,
    assumptions=(),
):
    return Action(
        pid,
        provider,
        "subscription",
        frozenset(titles),
        price,
        period,
        ads,
        ("SYNTHETIC",),
        assumptions,
    )


def fixture(*actions, titles=("a", "b", "c")):
    return Market(
        {t: {} for t in titles},
        {a.id: {"provider": a.provider} for a in actions if a.mode == "subscription"},
        list(actions),
        {},
    )


class AccountingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = load_market()

    def test_snapshot_counts(self):
        self.assertEqual(len(self.market.titles), 6)
        self.assertEqual(len(self.market.plans), 5)
        self.assertEqual(len(self.market.actions), 12)
        self.assertEqual(
            [a.id for a in self.market.actions],
            ["O07", "O08", "O09", "O10", "O11", "O12", "O02", "O03", "O01", "O05", "O06", "O04"],
        )
        self.assertEqual(self.market.dataset_id, "uk_film_tv")
        self.assertEqual(set(self.market.input_hashes), {"data/uk_market/market.json"})

    def test_money_exact(self):
        self.assertEqual(pence("3.49"), 349)
        self.assertEqual(pence("0"), 0)
        for value in ["-1", "NaN", "Infinity", "0.001", "bad"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                pence(value)

    def test_complete_basket_has_independent_expected_cost(self):
        r = solve(self.market, household(list(self.market.titles)))
        basket = r["minimum_complete_basket"]
        # Each offer covers one requested title: three rentals, two subscriptions
        # and one zero-price ad-supported route give the independent lower bound.
        self.assertEqual(pence(basket["incremental_cost_gbp"]), 3 * 349 + 999 + 1199)
        self.assertEqual(
            {a["action_id"] for a in basket["new_actions"]},
            {"O07", "O09", "O11", "O02", "O01", "O04"},
        )
        self.assertEqual(basket["assumption_ids_used"], [])
        self.assertTrue(r["complete_basket_feasible_in_offer_set"])
        self.assertTrue(r["complete_basket_affordable"])
        self.assertEqual(r["titles_without_eligible_route"], [])
        self.assertEqual(r["maximum_affordable_title_count"], 6)
        self.assertEqual(r["dataset_id"], "uk_film_tv")
        self.assertEqual(r["model_assumptions"], list(self.market.model_assumptions))

    def test_canonical_ad_policy_preserves_unknown_status(self):
        r = solve(self.market, household(list(self.market.titles), allow_ads=False))
        self.assertIsNone(r["minimum_complete_basket"])
        self.assertEqual(r["titles_without_eligible_route"], [PAR])
        self.assertEqual(r["maximum_affordable_title_count"], 5)

    def test_rent_is_not_buy_plus_rent(self):
        r = solve(self.market, household([OPP]))
        self.assertEqual(r["minimum_complete_basket"]["incremental_cost_gbp"], "3.49")
        self.assertEqual(len(r["minimum_complete_basket"]["new_actions"]), 1)
        self.assertEqual(r["minimum_complete_basket"]["new_actions"][0]["access_mode"], "rent")
        self.assertEqual({a["access_mode"] for a in r["eligible_actions"]}, {"rent", "buy"})

    def test_exact_budget(self):
        self.assertTrue(solve(self.market, household([OPP], "3.49"))["complete_basket_affordable"])
        self.assertFalse(solve(self.market, household([OPP], "3.48"))["complete_basket_affordable"])

    def test_zero_budget(self):
        r = solve(self.market, household([OPP], "0"))
        self.assertEqual(r["maximum_affordable_title_count"], 0)
        self.assertEqual(r["max_coverage_affordable_options"][0]["incremental_cost_gbp"], "0.00")

    def test_equal_count_choices_not_single_household_preference(self):
        r = solve(self.market, household([DUNE, OPP, BAN], "3.49"))
        self.assertEqual(r["maximum_affordable_title_count"], 1)
        self.assertEqual(len(r["max_coverage_affordable_options"]), 3)

    def test_existing_sunk_cost(self):
        r = solve(self.market, household([SEV, OPP], existing_prepaid_plans=["O02"]))
        self.assertEqual(r["minimum_complete_basket"]["incremental_cost_gbp"], "3.49")
        self.assertEqual(r["existing_access_used"][0]["action_id"], "O02")
        self.assertFalse(
            any(a["action_id"] == "O02" for a in r["minimum_complete_basket"]["new_actions"])
        )

    def test_existing_does_not_create_entitlement(self):
        r = solve(self.market, household([DUNE], "0", existing_prepaid_plans=["O02"]))
        self.assertEqual(r["maximum_affordable_title_count"], 0)
        self.assertEqual(r["existing_plans_without_usable_entitlement"], ["O02"])

    def test_unknown_existing_rejected(self):
        with self.assertRaises(ValueError):
            solve(self.market, household([DUNE], existing_prepaid_plans=["no-such-plan"]))

    def test_duplicate_desired_rejected(self):
        with self.assertRaises(ValueError):
            solve(self.market, household([DUNE, DUNE]))

    def test_unknown_and_empty_desired_rejected(self):
        for titles in [[], ["not-in-manifest"]]:
            with self.subTest(titles=titles), self.assertRaises(ValueError):
                solve(self.market, household(titles))

    def test_nonboolean_flags_rejected(self):
        with self.assertRaises(ValueError):
            solve(self.market, household([DUNE], allow_ads="False"))

    def test_free_ad_supported_access_at_zero_budget(self):
        r = solve(self.market, household([PAR], "0"))
        basket = r["minimum_complete_basket"]
        self.assertEqual(basket["incremental_cost_gbp"], "0.00")
        self.assertTrue(r["complete_basket_affordable"])
        self.assertEqual(basket["new_actions"][0]["action_id"], "O04")
        self.assertEqual(basket["new_actions"][0]["source_ids"], ["S020", "S009", "S008"])

    def test_ad_free_excludes_ad_supported_and_unknown(self):
        for ads in (True, None):
            m = fixture(subscription(ads=ads))
            with self.subTest(ads=ads):
                r = solve(m, household(["a"], allow_ads=False))
                self.assertIsNone(r["minimum_complete_basket"])
                self.assertEqual(
                    r["excluded_actions"],
                    [
                        {
                            "action_id": "P",
                            "reason": "ads_disallowed_or_ad_status_unknown",
                        }
                    ],
                )

    def test_shared_subscription_charged_once(self):
        r = solve(fixture(subscription()), household(["a", "b"]))
        self.assertEqual(r["minimum_complete_basket"]["incremental_cost_gbp"], "2.00")
        self.assertEqual(len(r["minimum_complete_basket"]["new_actions"]), 1)

    def test_same_plan_prepaid_provenance(self):
        m = fixture(subscription(assumptions=("TEST_COVERAGE",)))
        r = solve(m, household(["a"], "0", existing_prepaid_plans=["P"]))
        self.assertEqual(r["minimum_complete_basket"]["incremental_cost_gbp"], "0.00")
        self.assertEqual(r["minimum_complete_basket"]["assumption_ids_used"], ["TEST_COVERAGE"])
        self.assertEqual(r["existing_access_used"][0]["source_ids"], ["SYNTHETIC"])

    def test_prepaid_ad_policy_still_applies(self):
        for ads in (True, None):
            m = fixture(subscription(ads=ads))
            with self.subTest(ads=ads):
                r = solve(m, household(["a"], "0", existing_prepaid_plans=["P"], allow_ads=False))
                self.assertIsNone(r["minimum_complete_basket"])
                self.assertEqual(r["existing_plans_without_usable_entitlement"], ["P"])

    def test_annual_full_upfront_not_divided(self):
        m = fixture(subscription("Y", price=11990, period="year"))
        r = solve(m, household(["a"], "12", allow_annual_purchase=True))
        self.assertEqual(r["minimum_complete_basket"]["incremental_cost_gbp"], "119.90")
        self.assertFalse(r["complete_basket_affordable"])
        enough = solve(m, household(["a"], "119.90", allow_annual_purchase=True))
        self.assertTrue(enough["complete_basket_affordable"])

    def test_annual_disabled_by_default(self):
        m = fixture(subscription("Y", price=11990, period="year"))
        r = solve(m, household(["a"]))
        self.assertIsNone(r["minimum_complete_basket"])
        self.assertEqual(r["excluded_actions"][0]["reason"], "new_annual_commitments_disabled")

    def test_existing_annual_is_sunk(self):
        m = fixture(subscription("Y", price=11990, period="year"))
        r = solve(m, household(["a"], "0", existing_prepaid_plans=["Y"]))
        self.assertEqual(r["minimum_complete_basket"]["incremental_cost_gbp"], "0.00")

    def test_explicit_coverage_not_expanded_to_other_tiers(self):
        m = fixture(subscription("P", titles=("a",)), subscription("Q", titles=("b",)))
        r = solve(m, household(["a"]))
        self.assertEqual([x["action_id"] for x in r["eligible_actions"]], ["P"])

    def test_uncovered_title_not_inferred_from_provider(self):
        m = fixture(subscription(titles=("a",)))
        r = solve(m, household(["b"]))
        self.assertIsNone(r["minimum_complete_basket"])
        self.assertEqual(r["titles_without_eligible_route"], ["b"])

    def test_other_provider_requires_separate_payment(self):
        m = fixture(
            subscription("P", provider="First", titles=("a",)),
            subscription("Q", provider="Second", titles=("b",), price=300),
        )
        r = solve(m, household(["b"], existing_prepaid_plans=["P"]))
        self.assertEqual(r["minimum_complete_basket"]["incremental_cost_gbp"], "3.00")
        self.assertEqual(r["existing_plans_without_usable_entitlement"], ["P"])

    def test_no_upgrade_to_existing_provider(self):
        m = fixture(subscription("P", titles=("a",)), subscription("Q", titles=("b",)))
        r = solve(m, household(["b"], existing_prepaid_plans=["P"]))
        self.assertIsNone(r["minimum_complete_basket"])
        self.assertEqual(
            r["excluded_actions"][0]["reason"], "existing_provider_tier_pinned_no_upgrade_model"
        )

    def test_no_double_existing_tiers(self):
        m = fixture(subscription("P"), subscription("Q"))
        with self.assertRaises(ValueError):
            solve(m, household(["a"], existing_prepaid_plans=["P", "Q"]))

    def test_no_double_new_tiers(self):
        m = fixture(subscription("P", titles=("a",)), subscription("Q", titles=("b",)))
        r = solve(m, household(["a", "b"]))
        self.assertIsNone(r["minimum_complete_basket"])
        self.assertEqual(r["maximum_affordable_title_count"], 1)

    def test_action_cap(self):
        synthetic = Market(
            {"t": {}},
            {},
            [
                Action(str(i), str(i), "rent", frozenset(["t"]), i, "transaction", False, ())
                for i in range(23)
            ],
            {},
        )
        with self.assertRaises(ValueError):
            solve(synthetic, household(["t"]))

    def test_independent_route_assignment_oracle(self):
        """100 small synthetic markets; independent per-title route products, not solver subsets."""
        rng = random.Random(31019)
        for sample in range(100):
            tids = ["a", "b", "c"]
            actions = []
            plans = {}
            for i in range(3):
                pid = f"S{i}"
                coverage = frozenset(t for t in tids if rng.choice([True, False]))
                if coverage:
                    actions.append(
                        Action(
                            pid,
                            pid,
                            "subscription",
                            coverage,
                            rng.randrange(1, 20),
                            "month",
                            False,
                            (),
                        )
                    )
                    plans[pid] = {"provider": pid}
            for tid in tids:
                if rng.choice([True, False]):
                    actions.append(
                        Action(
                            "rent_" + tid,
                            "retailer",
                            "rent",
                            frozenset([tid]),
                            rng.randrange(1, 15),
                            "transaction",
                            False,
                            (),
                        )
                    )
            m = Market({t: {} for t in tids}, plans, actions, {})
            r = solve(m, household(tids, "0.20"))
            route_lists = [[None] + [a for a in actions if t in a.covers] for t in tids]
            oracle_full_costs = []
            oracle_max_count = 0
            oracle_coverage_costs = {}
            for assignment in product(*route_lists):
                selected = {a.id: a for a in assignment if a is not None}
                charge = sum(a.price for a in selected.values())
                covered = set().union(*(a.covers for a in selected.values()))
                key = tuple(sorted(covered))
                oracle_coverage_costs[key] = min(charge, oracle_coverage_costs.get(key, charge))
                if len(covered) == len(tids):
                    oracle_full_costs.append(charge)
                if charge <= 20:
                    oracle_max_count = max(oracle_max_count, len(covered))
            with self.subTest(sample=sample):
                self.assertEqual(
                    r["complete_basket_feasible_in_offer_set"], bool(oracle_full_costs)
                )
                if oracle_full_costs:
                    self.assertEqual(
                        pence(r["minimum_complete_basket"]["incremental_cost_gbp"]),
                        min(oracle_full_costs),
                    )
                self.assertEqual(r["maximum_affordable_title_count"], oracle_max_count)
                self.assertEqual(
                    {
                        tuple(o["covered_titles"]): pence(o["incremental_cost_gbp"])
                        for o in r["minimum_cost_by_exact_coverage"]
                    },
                    oracle_coverage_costs,
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
