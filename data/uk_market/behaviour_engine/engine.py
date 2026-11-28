"""Deterministic finite-horizon household planner. Standard library, no network.

Conditional synthetic choices, not calibrated people or piracy forecasts.
Uses exact Fraction scores and integer-pence ledgers. Frozen market only.
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction as F
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from market_data import input_hashes, load_document

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent
VERSION = "household-finite-horizon-v1"


def number(value):
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError("Use integers or decimal strings, not booleans/floats, for numeric inputs")
    try:
        result = F(str(value))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("Invalid finite numeric input") from exc
    if result < 0 or result.denominator > 1000000:
        raise ValueError("Inputs must be nonnegative decimals with at most six decimal places")
    # No recurring-decimal input, including rational strings such as 1/3.
    if "/" in str(value):
        raise ValueError("Input fractions must be written as finite decimal strings")
    return result


def pence(value):
    out = number(value) * 100
    if out.denominator != 1:
        raise ValueError("GBP amounts require at most two decimals")
    return int(out)


def gbp(value):
    return f"{value // 100}.{value % 100:02d}"


def score_text(value):
    with localcontext() as ctx:
        ctx.prec = 100
        out = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    return out.rstrip("0").rstrip(".") if "." in out else out


def integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}]")
    return value


@dataclass(frozen=True)
class Offer:
    id: str
    provider: str
    mode: str
    price: int
    covers: frozenset[str]
    cycles: int = 1
    ads: bool | None = False
    sources: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()


@dataclass(frozen=True)
class Market:
    titles: dict
    plans: tuple[Offer, ...]
    transactions: tuple[Offer, ...]
    candidates: tuple[dict, ...] = ()
    input_hashes: dict | None = None
    dataset_id: str = "synthetic"
    model_assumptions: tuple[dict, ...] = ()


def market_from_dataset(data=DATA, document=None):
    """Build the planner market from every offer in the shared JSON document."""
    doc = load_document(path=data, document=document)
    plans, transactions = [], []
    for row in doc["offers"]:
        offer = Offer(
            row["id"],
            row["provider"],
            row["mode"],
            pence(row["price_gbp"]),
            frozenset(row["covers"]),
            row["cycles"],
            row["ads"],
            tuple(row["sources"]),
            tuple(row["assumptions"]),
        )
        (plans if row["mode"] == "subscription" else transactions).append(offer)
    names = sorted(
        set(doc["base_assumption_ids"]) | {a for r in doc["offers"] for a in r["assumptions"]}
    )
    assumptions = tuple({"id": key, "statement": doc["assumption_registry"][key]} for key in names)
    return Market(
        doc["titles"],
        tuple(plans),
        tuple(transactions),
        (),
        input_hashes(data) if document is None else {},
        doc["dataset_id"],
        assumptions,
    )


@dataclass(frozen=True)
class Request:
    id: str
    title: str
    arrival: int
    value: F
    wait: int


class Settings:
    def __init__(self, market, raw):
        self.horizon = integer(raw["horizon_cycles"], 1, 6, "horizon_cycles")
        if raw.get("future_market") != "frozen_snapshot_assumption":
            raise ValueError(
                "Explicit frozen_snapshot_assumption required; future data are not observed"
            )
        self.budgets = tuple(pence(v) for v in raw["budgets_gbp"])
        if len(self.budgets) != self.horizon:
            raise ValueError("One budget per cycle is required")
        self.allow_ads = raw.get("allow_ads", True)
        self.allow_annual = raw.get("allow_annual_purchase", False)
        self.legal_only = raw.get("legal_only", False)
        self.reverse_ties = raw.get("prefer_unlicensed_on_tie", False)
        if any(
            type(x) is not bool
            for x in (self.allow_ads, self.allow_annual, self.legal_only, self.reverse_ties)
        ):
            raise ValueError("Policy flags must be booleans")
        self.money = number(raw.get("money_weight", "1"))
        self.delta = number(raw.get("delay_discount", "0.8"))
        if self.delta > 1:
            raise ValueError("delay_discount must be at most one")
        self.aversion = number(raw.get("unlicensed_aversion", "5"))
        self.effort = number(raw.get("unlicensed_effort", "1"))
        self.interface = number(raw.get("legal_interface_cost", "0"))
        self.activation = number(raw.get("subscription_activation_cost", "0"))
        self.requests = tuple(
            sorted(
                (
                    Request(
                        r["id"],
                        r["title_id"],
                        integer(r["arrival_cycle"], 1, self.horizon, "arrival_cycle"),
                        number(r["value"]),
                        integer(r.get("max_deferral", 1), 0, 6, "max_deferral"),
                    )
                    for r in raw["requests"]
                ),
                key=lambda r: r.id,
            )
        )
        if not 1 <= len(self.requests) <= 8:
            raise ValueError("The planner supports one to eight requests")
        if len({r.id for r in self.requests}) != len(self.requests) or any(
            not r.id for r in self.requests
        ):
            raise ValueError("Request IDs must be nonempty and unique")
        if len({r.title for r in self.requests}) != len(self.requests):
            raise ValueError("Repeat-view title requests are not supported")
        if any(r.title not in market.titles for r in self.requests):
            raise ValueError("Unknown title identity")
        ur = raw.get("unlicensed_requests", [])
        if (
            not isinstance(ur, list)
            or len(set(ur)) != len(ur)
            or not set(ur) <= {r.id for r in self.requests}
        ):
            raise ValueError("unlicensed_requests must explicitly name unique request IDs")
        self.unlicensed = frozenset(ur)
        self.contracts = raw.get("contract_assumptions", {})
        planmap = {p.id: p for p in market.plans}
        if len(planmap) != len(market.plans) or len({x.id for x in market.transactions}) != len(
            market.transactions
        ):
            raise ValueError("Offer IDs must be unique within mode")
        if any(
            p.mode != "subscription"
            or p.cycles not in (1, 12)
            or type(p.price) is not int
            or p.price < 0
            for p in market.plans
        ):
            raise ValueError("Invalid subscription metadata")
        if any(
            x.mode not in ("rent", "buy", "free_with_ads")
            or type(x.price) is not int
            or x.price < 0
            for x in market.transactions
        ):
            raise ValueError("Unsupported transaction mode or price")
        for pid, c in self.contracts.items():
            if pid not in planmap or not c.get("id") or not c.get("statement"):
                raise ValueError(
                    "Each contract assumption requires an exact plan, ID and statement"
                )
        self.initial = raw.get("initial_prepaid", [])
        used = set()
        for item in self.initial:
            pid = item["plan_id"]
            if pid not in planmap or not item.get("assumption_id") or not item.get("statement"):
                raise ValueError(
                    "Initial entitlement requires an exact plan and explicit expiry assumption"
                )
            integer(item["paid_through_cycle"], 0, 10000, "paid_through_cycle")
            provider = planmap[pid].provider
            if provider in used:
                raise ValueError("At most one initial tier per provider")
            used.add(provider)
        past = raw.get("previously_held_providers", [])
        if len(set(past)) != len(past) or not set(past) <= {p.provider for p in market.plans}:
            raise ValueError("Unknown/duplicate provider history")
        self.past = frozenset(past)
        self.max_transitions = integer(
            raw.get("max_transitions", 2000000), 1, 320000000, "max_transitions"
        )
        self.max_states = integer(raw.get("max_states", 100000), 1, 4000000, "max_states")


@dataclass(frozen=True)
class Best:
    score: F
    cash: int
    unlicensed: int
    activations: int
    canonical: tuple
    steps: tuple
    tied_primary_plans: int


def plan(market, raw):
    cfg = Settings(market, raw)
    plans = tuple(sorted(market.plans, key=lambda p: p.id))
    providers = tuple(sorted({p.provider for p in plans}))
    pindex = {p.id: i for i, p in enumerate(plans)}
    provider_index = {p: i for i, p in enumerate(providers)}
    groups = [[i for i, p in enumerate(plans) if p.provider == provider] for provider in providers]
    reqs = cfg.requests
    paid = [-1] * len(plans)
    ever = sum(1 << provider_index[x] for x in cfg.past)
    prev = 0
    for item in cfg.initial:
        i = pindex[item["plan_id"]]
        paid[i] = item["paid_through_cycle"]
        ever |= 1 << provider_index[plans[i].provider]
        prev |= 1 << i
    counters = {"states": 0, "transitions": 0}

    def rank(best):
        return (
            -best.score,
            best.cash,
            -best.unlicensed if cfg.reverse_ties else best.unlicensed,
            best.activations,
            best.canonical,
        )

    @lru_cache(maxsize=None)
    def search(t, statuses, oldpaid, oldever, previous):
        counters["states"] += 1
        if counters["states"] > cfg.max_states:
            raise ValueError("State limit reached; no partial result is reported")
        if t > cfg.horizon:
            return Best(F(0), 0, 0, 0, (), (), 1)
        pending = [i for i, r in enumerate(reqs) if statuses[i] == 0 and r.arrival <= t]
        remaining_titles = {r.title for i, r in enumerate(reqs) if statuses[i] == 0}
        provider_options = []
        for group in groups:
            locked = [i for i in group if oldpaid[i] >= t]
            if len(locked) > 1:
                raise ValueError("Overlapping provider tiers")
            if locked:
                provider_options.append([None])
            else:
                choices = [None]
                for i in group:
                    p = plans[i]
                    if (
                        p.covers & remaining_titles
                        and p.id in cfg.contracts
                        and (p.cycles == 1 or cfg.allow_annual)
                        and (cfg.allow_ads or p.ads is False)
                    ):
                        choices.append(i)
                provider_options.append(choices)
        optimum = None
        primary_count = 0
        for chosen in itertools.product(*provider_options):
            purchases = tuple(i for i in chosen if i is not None)
            subscription_cash = sum(plans[i].price for i in purchases)
            if subscription_cash > cfg.budgets[t - 1]:
                continue
            newpaid = list(oldpaid)
            newever = oldever
            events = []
            activation_count = 0
            for i in purchases:
                p = plans[i]
                bit = 1 << provider_index[p.provider]
                prior_active = any(previous & (1 << j) for j in groups[provider_index[p.provider]])
                event = "renewal" if prior_active else ("rejoin" if oldever & bit else "new")
                activation_count += event != "renewal"
                newpaid[i] = t + p.cycles - 1
                newever |= bit
                events.append(
                    {
                        "plan_id": p.id,
                        "provider": p.provider,
                        "event": event,
                        "charge_gbp": gbp(p.price),
                        "paid_through_cycle": newpaid[i],
                        "source_ids": list(p.sources),
                        "entitlement_assumption_ids": list(p.assumptions),
                        "contract_assumption_id": cfg.contracts[p.id]["id"],
                    }
                )
            active = tuple(i for i, end in enumerate(newpaid) if end >= t)
            active_providers = {plans[i].provider for i in active}
            for provider in providers:
                prev_for_provider = any(
                    previous & (1 << j) for j in groups[provider_index[provider]]
                )
                if prev_for_provider and provider not in active_providers:
                    events.append(
                        {"provider": provider, "event": "non_renewal", "charge_gbp": "0.00"}
                    )
            menus = []
            for ri in pending:
                r = reqs[ri]
                value = r.value * cfg.delta ** (t - r.arrival)
                options = []

                def legal(offer, mode, charge, canonical):
                    return {
                        "request_id": r.id,
                        "title_id": r.title,
                        "action": mode,
                        "offer_id": offer.id,
                        "provider": offer.provider,
                        "cash_pence": charge,
                        "value": value,
                        "unlicensed_penalty": F(0),
                        "status": 1,
                        "canonical": canonical,
                        "source_ids": list(offer.sources),
                        "assumption_ids": list(offer.assumptions),
                    }

                for i in active:
                    p = plans[i]
                    if r.title in p.covers and (cfg.allow_ads or p.ads is False):
                        options.append(legal(p, "subscription_view", 0, "0_subscription:" + p.id))
                for x in sorted(market.transactions, key=lambda a: a.id):
                    if r.title in x.covers and (cfg.allow_ads or x.ads is False):
                        options.append(
                            legal(
                                x,
                                x.mode,
                                x.price,
                                {"rent": "1_rent:", "buy": "2_buy:", "free_with_ads": "0_free:"}[
                                    x.mode
                                ]
                                + x.id,
                            )
                        )
                common = {
                    "request_id": r.id,
                    "title_id": r.title,
                    "offer_id": None,
                    "provider": None,
                    "cash_pence": 0,
                    "source_ids": [],
                    "assumption_ids": [],
                }
                if not cfg.legal_only and r.id in cfg.unlicensed:
                    options.append(
                        dict(
                            common,
                            action="unlicensed",
                            value=value,
                            unlicensed_penalty=cfg.aversion + cfg.effort,
                            status=2,
                            canonical="5_unlicensed",
                        )
                    )
                if t - r.arrival < r.wait:
                    options.append(
                        dict(
                            common,
                            action="delay",
                            value=F(0),
                            unlicensed_penalty=F(0),
                            status=0,
                            canonical="3_delay",
                        )
                    )
                options.append(
                    dict(
                        common,
                        action="abandon",
                        value=F(0),
                        unlicensed_penalty=F(0),
                        status=3,
                        canonical="4_abandon",
                    )
                )
                menus.append(options)
            for actions in itertools.product(*menus):
                counters["transitions"] += 1
                if counters["transitions"] > cfg.max_transitions:
                    raise ValueError("Transition limit reached; no partial result is reported")
                transaction_cash = sum(a["cash_pence"] for a in actions)
                cash = subscription_cash + transaction_cash
                if cash > cfg.budgets[t - 1]:
                    continue
                interfaces = sorted({a["provider"] for a in actions if a["status"] == 1})
                values = sum((a["value"] for a in actions), F(0))
                upenalty = sum((a["unlicensed_penalty"] for a in actions), F(0))
                mpenalty = cfg.money * F(cash, 100)
                ipenalty = cfg.interface * len(interfaces)
                apenalty = cfg.activation * activation_count
                step_score = values - upenalty - mpenalty - ipenalty - apenalty
                newstatuses = list(statuses)
                for ri, a in zip(pending, actions):
                    newstatuses[ri] = a["status"]
                active_mask = sum(1 << i for i in active)
                child = search(t + 1, tuple(newstatuses), tuple(newpaid), newever, active_mask)
                ucount = sum(a["status"] == 2 for a in actions)
                canonical = (
                    tuple(plans[i].id for i in purchases),
                    tuple((a["request_id"], a["canonical"]) for a in actions),
                )
                rendered_actions = []
                for a in actions:
                    rendered_actions.append(
                        {
                            k: v
                            for k, v in a.items()
                            if k
                            not in (
                                "cash_pence",
                                "status",
                                "canonical",
                                "value",
                                "unlicensed_penalty",
                            )
                        }
                        | {
                            "cash_gbp": gbp(a["cash_pence"]),
                            "consumption_value_points": score_text(a["value"]),
                            "unlicensed_penalty_points": score_text(a["unlicensed_penalty"]),
                        }
                    )
                step = {
                    "cycle": t,
                    "budget_gbp": gbp(cfg.budgets[t - 1]),
                    "cash_spend_gbp": gbp(cash),
                    "subscription_cash_gbp": gbp(subscription_cash),
                    "transaction_cash_gbp": gbp(transaction_cash),
                    "remaining_budget_gbp": gbp(cfg.budgets[t - 1] - cash),
                    "subscription_events": events,
                    "active_plans": [plans[i].id for i in active],
                    "paid_through_cycles": {plans[i].id: newpaid[i] for i in active},
                    "request_actions": rendered_actions,
                    "legal_interfaces_used": interfaces,
                    "score_components": {
                        "consumption": score_text(values),
                        "money_penalty": score_text(mpenalty),
                        "interface_penalty": score_text(ipenalty),
                        "activation_penalty": score_text(apenalty),
                        "unlicensed_penalty": score_text(upenalty),
                    },
                    "score_points": score_text(step_score),
                    "decision_basis": "Part of the exact highest-scoring feasible full-horizon plan; declared tie-breaks applied. Not an observed consumer explanation.",
                }
                candidate = Best(
                    step_score + child.score,
                    cash + child.cash,
                    ucount + child.unlicensed,
                    activation_count + child.activations,
                    (canonical,) + child.canonical,
                    (step,) + child.steps,
                    child.tied_primary_plans,
                )
                if optimum is None or candidate.score > optimum.score:
                    primary_count = child.tied_primary_plans
                    optimum = candidate
                elif candidate.score == optimum.score:
                    primary_count += child.tied_primary_plans
                    if rank(candidate) < rank(optimum):
                        optimum = candidate
        assert optimum is not None  # Abandon is always feasible.
        return Best(
            optimum.score,
            optimum.cash,
            optimum.unlicensed,
            optimum.activations,
            optimum.canonical,
            optimum.steps,
            primary_count,
        )

    best = search(1, (0,) * len(reqs), tuple(paid), ever, prev)
    terminal = {
        r.id: {
            "request_id": r.id,
            "title_id": r.title,
            "arrival_cycle": r.arrival,
            "state": "pending_right_censored",
            "exit_cycle": None,
        }
        for r in reqs
    }
    for step in best.steps:
        for a in step["request_actions"]:
            if a["action"] != "delay":
                terminal[a["request_id"]].update(
                    state="completed_unlicensed"
                    if a["action"] == "unlicensed"
                    else "abandoned"
                    if a["action"] == "abandon"
                    else "completed_legal",
                    exit_cycle=step["cycle"],
                )
    counts = {
        state: sum(r["state"] == state for r in terminal.values())
        for state in (
            "completed_legal",
            "completed_unlicensed",
            "abandoned",
            "pending_right_censored",
        )
    }
    final_paid = best.steps[-1]["paid_through_cycles"]
    return {
        "engine_version": VERSION,
        "household": raw,
        "dataset_id": market.dataset_id,
        "interpretation": "Synthetic conditional scenario, not calibrated UK behaviour, observed piracy or causal inference.",
        "information": "Full fixed future request schedule; static snapshot future rights and prices are assumed.",
        "model_assumptions": list(market.model_assumptions),
        "candidate_uncertainties": list(market.candidates),
        "input_sha256": market.input_hashes or {},
        "initial_prepaid": cfg.initial,
        "contract_assumptions": cfg.contracts,
        "score_points": score_text(best.score),
        "cash_spend_gbp": gbp(best.cash),
        "unlicensed_completions": best.unlicensed,
        "subscription_activations": best.activations,
        "primary_score_optimal_plan_count": best.tied_primary_plans,
        "tie_break": "score, lower cash, "
        + ("more" if cfg.reverse_ties else "fewer")
        + " unlicensed completions, fewer activations, canonical plan/actions",
        "trace": list(best.steps),
        "terminal_requests": list(terminal.values()),
        "terminal_counts": counts,
        "arrival_cohort_size": len(reqs),
        "delay_events": sum(
            a["action"] == "delay" for s in best.steps for a in s["request_actions"]
        ),
        "unused_prepaid_after_horizon": {
            pid: end for pid, end in final_paid.items() if end > cfg.horizon
        },
        "solver": {
            "method": "exact memoised finite-horizon enumeration",
            **counters,
            "cache_hits": search.cache_info().hits,
            "cache_misses": search.cache_info().misses,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--household", type=Path, required=True)
    parser.add_argument("--market", type=Path, default=DATA / "market.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = json.loads(args.household.read_text(encoding="utf-8"))
        market = market_from_dataset(args.market)
        result = plan(market, raw)
        from replay import audit_trace

        result["trace_audit"] = audit_trace(market, raw, result)
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "cash_spend_gbp",
                    "score_points",
                    "terminal_counts",
                    "solver",
                    "trace_audit",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
