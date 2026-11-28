"""Single-period legal-access cost and coverage diagnostic. Python stdlib only.

No behavioural utility, piracy prediction, account playback or renewal scheduling.
Money is represented as integer pence. Input snapshot is read-only.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from market_data import input_hashes, load_document

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA = ROOT.parent


def pence(value):
    try:
        amount = Decimal(str(value)) * 100
        if not amount.is_finite() or amount < 0 or amount != amount.to_integral_value():
            raise ValueError("GBP amount must be finite, nonnegative and have at most two decimals")
        return int(amount)
    except InvalidOperation as exc:
        raise ValueError("Invalid GBP amount") from exc


def gbp(value):
    return format(Decimal(value) / 100, ".2f")


@dataclass(frozen=True)
class Action:
    id: str
    provider: str
    mode: str
    covers: frozenset[str]
    price: int
    billing_period: str
    ad_supported: bool | None
    source_ids: tuple[str, ...]
    assumption_ids: tuple[str, ...] = ()


@dataclass
class Market:
    titles: dict
    plans: dict
    actions: list[Action]
    input_hashes: dict | None = None
    dataset_id: str = "synthetic"
    model_assumptions: tuple[dict, ...] = ()


def load_market(data=DEFAULT_DATA, document=None):
    """Load the same validated offers as the planner, with a distinct objective."""
    doc = load_document(path=data, document=document)
    actions = [
        Action(
            row["id"],
            row["provider"],
            row["mode"],
            frozenset(row["covers"]),
            pence(row["price_gbp"]),
            ("year" if row["cycles"] == 12 else "month")
            if row["mode"] == "subscription"
            else ("free" if row["mode"] == "free_with_ads" else "transaction"),
            row["ads"],
            tuple(row["sources"]),
            tuple(row["assumptions"]),
        )
        for row in doc["offers"]
    ]
    plans = {row["id"]: row for row in doc["offers"] if row["mode"] == "subscription"}
    names = sorted(
        set(doc["base_assumption_ids"]) | {a for r in doc["offers"] for a in r["assumptions"]}
    )
    assumptions = tuple({"id": key, "statement": doc["assumption_registry"][key]} for key in names)
    return Market(
        doc["titles"],
        plans,
        actions,
        input_hashes(data) if document is None else {},
        doc["dataset_id"],
        assumptions,
    )


def solve(market, household):
    desired_list = household["desired_titles"]
    if (
        not isinstance(desired_list, list)
        or not desired_list
        or len(set(desired_list)) != len(desired_list)
    ):
        raise ValueError("Provide a nonempty list of unique desired title IDs")
    desired = frozenset(desired_list)
    if not desired <= market.titles.keys():
        raise ValueError("Unknown desired title ID")
    budget = pence(household["budget_gbp"])
    allow_ads = household.get("allow_ads", True)
    allow_annual = household.get("allow_annual_purchase", False)
    if type(allow_ads) is not bool or type(allow_annual) is not bool:
        raise ValueError("Household flags must be booleans")
    existing = household.get("existing_prepaid_plans", [])
    if not isinstance(existing, list) or len(existing) != len(set(existing)):
        raise ValueError("Existing plans must be unique IDs")
    if any(pid not in market.plans for pid in existing):
        raise ValueError("Unknown existing plan ID")
    providers = [market.plans[p]["provider"] for p in existing]
    if len(set(providers)) != len(providers):
        raise ValueError("Multiple existing tiers at one provider are unsupported")
    actions = market.actions
    existing_actions = [a for a in actions if a.id in existing and a.covers & desired]
    # Unknown ad status is not an assertion of ad-free access.
    usable_existing = [a for a in existing_actions if allow_ads or a.ad_supported is False]
    existing_cover = frozenset().union(*(a.covers & desired for a in usable_existing))
    exclusions = []
    eligible = []
    for a in actions:
        a = replace(a, covers=a.covers & desired)
        if not a.covers or a.id in existing:
            continue
        reason = None
        if a.mode == "subscription" and a.provider in providers:
            reason = "existing_provider_tier_pinned_no_upgrade_model"
        elif not allow_ads and a.ad_supported is not False:
            reason = "ads_disallowed_or_ad_status_unknown"
        elif a.billing_period == "year" and not allow_annual:
            reason = "new_annual_commitments_disabled"
        if reason:
            exclusions.append({"action_id": a.id, "reason": reason})
        else:
            eligible.append(a)
    if len(eligible) > 22:
        raise ValueError(
            "Exhaustive diagnostic limited to 22 eligible actions; use a larger solver for scale"
        )

    def describe(action):
        return {
            "action_id": action.id,
            "provider": action.provider,
            "access_mode": action.mode,
            "covers": sorted(action.covers),
            "charge_gbp": gbp(action.price),
            "billing_period": action.billing_period,
            "ad_supported": action.ad_supported,
            "source_ids": list(action.source_ids),
            "assumption_ids": list(action.assumption_ids),
        }

    # Keep the minimum-spend combination for every exact coverage set, not just
    # the largest count. A budget does not supply a title-preference ordering.
    best = {}
    valid = 0
    for mask in range(1 << len(eligible)):
        selected = [a for i, a in enumerate(eligible) if mask & (1 << i)]
        selected_providers = [a.provider for a in selected if a.mode == "subscription"]
        if len(selected_providers) != len(set(selected_providers)):
            continue
        coverage = existing_cover.union(*(a.covers for a in selected))
        # Drop any action that adds no exclusive coverage. Repeated viewing and
        # the extra value of ownership are deliberately outside this model.
        if any(
            coverage == existing_cover.union(*(b.covers for b in selected if b.id != a.id))
            for a in selected
        ):
            continue
        cost = sum(a.price for a in selected)
        valid += 1
        key = tuple(sorted(coverage))
        tie = (cost, len(selected), tuple(a.id for a in selected))
        if key in best and tie >= best[key][0]:
            continue
        used_assumptions = sorted(
            {aid for a in selected + usable_existing for aid in a.assumption_ids}
        )
        best[key] = (
            tie,
            {
                "covered_titles": list(key),
                "missing_titles": sorted(desired - coverage),
                "covered_count": len(coverage),
                "incremental_cost_gbp": gbp(cost),
                "within_budget": cost <= budget,
                "new_actions": [describe(a) for a in selected],
                "assumption_ids_used": used_assumptions,
            },
        )
    options = [item[1] for _, item in sorted(best.items())]
    complete = next((o for o in options if not o["missing_titles"]), None)
    affordable = [o for o in options if o["within_budget"]]
    max_count = max(o["covered_count"] for o in affordable)
    max_coverage = [o for o in affordable if o["covered_count"] == max_count]
    possible = existing_cover.union(*(a.covers for a in eligible))

    return {
        "model": "one_billing_cycle_audited_offer_cost_v1",
        "dataset_id": market.dataset_id,
        "scope": "Minimum additional spend within the included legal-access offers. Not a UK-market minimum or behaviour prediction.",
        "household": household,
        "region": "GB",
        "currency": "GBP",
        "model_assumptions": list(market.model_assumptions),
        "input_sha256": market.input_hashes or {},
        "existing_plan_accounting": "User-specified prepaid plans remain usable for the whole cycle. Their already-paid costs are sunk; renewals and upgrades are not modelled.",
        "existing_access_used": [describe(a) for a in usable_existing],
        "existing_plans_without_usable_entitlement": [
            p for p in existing if p not in {a.id for a in usable_existing}
        ],
        "commitment_accounting": "New monthly plans cost one full billing charge, not a verified cancellation promise. New annual plans, if enabled and explicitly linked, cost the full upfront annual charge, never one twelfth.",
        "constraints": [
            "Single view per film/season within one billing cycle, no scheduling or capacity constraints.",
            "No trials, promotions, resale, renewal charges or ownership utility; access is limited to explicit offer coverage.",
            "Ad-free-only requests exclude unknown ad status as well as ad-supported routes.",
            "Dated market offers; account-level checkout and playback are not established by this diagnostic.",
        ],
        "excluded_actions": exclusions,
        "eligible_actions": [describe(a) for a in eligible],
        "titles_without_eligible_route": sorted(desired - possible),
        "complete_basket_feasible_in_offer_set": complete is not None,
        "complete_basket_affordable": complete is not None and complete["within_budget"],
        "minimum_complete_basket": complete,
        "maximum_affordable_title_count": max_count,
        "max_coverage_affordable_options": max_coverage,
        "minimum_cost_by_exact_coverage": options,
        "enumeration": {
            "eligible_action_count": len(eligible),
            "subsets_examined": 1 << len(eligible),
            "valid_nonredundant_combinations": valid,
            "coverage_sets": len(options),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--household", type=Path, required=True)
    parser.add_argument("--market", type=Path, default=DEFAULT_DATA / "market.json")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        household = json.loads(args.household.read_text(encoding="utf-8"))
        result = solve(load_market(args.market), household)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
