"""Replay a reported trace without using the planner's transition generator."""

from fractions import Fraction as F

from engine import Settings, pence


def audit_trace(market, raw, result):
    cfg = Settings(market, raw)
    plans = {p.id: p for p in market.plans}
    tx = {x.id: x for x in market.transactions}
    requests = {r.id: r for r in cfg.requests}
    paid = {p.id: -1 for p in market.plans}
    ever = set(cfg.past)
    previous_providers = set()
    for item in cfg.initial:
        paid[item["plan_id"]] = item["paid_through_cycle"]
        ever.add(plans[item["plan_id"]].provider)
        previous_providers.add(plans[item["plan_id"]].provider)
    terminal = {}
    total_cash = total_u = total_activations = delays = 0
    total_score = F(0)
    checks = 0

    def require(condition, name):
        nonlocal checks
        checks += 1
        if not condition:
            raise ValueError("Trace replay failed: " + name)

    require(len(result["trace"]) == cfg.horizon, "horizon length")
    for t, step in enumerate(result["trace"], 1):
        require(step["cycle"] == t, "cycle sequence")
        require(pence(step["budget_gbp"]) == cfg.budgets[t - 1], "budget provenance")
        selected = set()
        selected_providers = set()
        subcash = 0
        activations = 0
        events = step["subscription_events"]
        for event in events:
            if event["event"] == "non_renewal":
                continue
            pid = event["plan_id"]
            require(pid in plans, "known subscription")
            p = plans[pid]
            require(
                pid not in selected and p.provider not in selected_providers,
                "one charge/tier per provider",
            )
            require(
                not any(plans[q].provider == p.provider and end >= t for q, end in paid.items()),
                "no prepaid replacement or duplicate renewal",
            )
            require(pid in cfg.contracts, "explicit commitment assumption")
            require(p.cycles == 1 or cfg.allow_annual, "annual purchase gate")
            require(cfg.allow_ads or p.ads is False, "new plan advertising eligibility")
            require(pence(event["charge_gbp"]) == p.price, "full upfront subscription price")
            require(event["provider"] == p.provider, "provider identity")
            require(event["paid_through_cycle"] == t + p.cycles - 1, "subscription expiry")
            require(
                event["contract_assumption_id"] == cfg.contracts[pid]["id"], "contract provenance"
            )
            require(
                event["source_ids"] == list(p.sources)
                and event["entitlement_assumption_ids"] == list(p.assumptions),
                "subscription evidence provenance",
            )
            expected_event = (
                "renewal"
                if p.provider in previous_providers
                else ("rejoin" if p.provider in ever else "new")
            )
            require(event["event"] == expected_event, "renewal/new/rejoin classification")
            activations += expected_event != "renewal"
            paid[pid] = t + p.cycles - 1
            selected.add(pid)
            selected_providers.add(p.provider)
            ever.add(p.provider)
            subcash += p.price
        active = {pid for pid, end in paid.items() if end >= t}
        active_providers = {plans[pid].provider for pid in active}
        require(len(active) == len(active_providers), "no overlapping active tiers")
        nonrenew = [e["provider"] for e in events if e["event"] == "non_renewal"]
        require(
            len(set(nonrenew)) == len(nonrenew)
            and set(nonrenew) == previous_providers - active_providers,
            "non-renewal events",
        )
        require(
            all(pence(e["charge_gbp"]) == 0 for e in events if e["event"] == "non_renewal"),
            "no cancellation refund/debit",
        )
        require(
            set(step["active_plans"]) == active and len(step["active_plans"]) == len(active),
            "active entitlements",
        )
        require(
            step["paid_through_cycles"] == {pid: paid[pid] for pid in active}, "paid-through ledger"
        )
        pending = {rid for rid, r in requests.items() if r.arrival <= t and rid not in terminal}
        actions = step["request_actions"]
        require(
            {a["request_id"] for a in actions} == pending and len(actions) == len(pending),
            "exactly one action per arrived pending request",
        )
        txcash = 0
        values = F(0)
        upenalty = F(0)
        interfaces = set()
        for action in actions:
            rid = action["request_id"]
            r = requests[rid]
            mode = action["action"]
            charge = 0
            value = F(0)
            penalty = F(0)
            require(action["title_id"] == r.title, "request identity")
            if mode == "subscription_view":
                pid = action["offer_id"]
                require(pid in active, "view requires active subscription")
                offer = plans[pid]
            elif mode in ("rent", "buy", "free_with_ads"):
                require(action["offer_id"] in tx, "known transaction/free offer")
                offer = tx[action["offer_id"]]
                require(offer.mode == mode, "transaction mode")
                charge = offer.price
            else:
                offer = None
                require(
                    action["offer_id"] is None
                    and action["provider"] is None
                    and not action["source_ids"]
                    and not action["assumption_ids"],
                    "nonlegal action has no invented provider/provenance",
                )
            if offer is not None:
                require(
                    r.title in offer.covers and action["provider"] == offer.provider,
                    "title entitlement",
                )
                require(cfg.allow_ads or offer.ads is False, "advertising eligibility")
                require(
                    action["source_ids"] == list(offer.sources)
                    and action["assumption_ids"] == list(offer.assumptions),
                    "view evidence provenance",
                )
                value = r.value * cfg.delta ** (t - r.arrival)
                interfaces.add(offer.provider)
                terminal[rid] = ("completed_legal", t)
            elif mode == "unlicensed":
                require(not cfg.legal_only and rid in cfg.unlicensed, "unlicensed hard eligibility")
                value = r.value * cfg.delta ** (t - r.arrival)
                penalty = cfg.aversion + cfg.effort
                terminal[rid] = ("completed_unlicensed", t)
                total_u += 1
            elif mode == "delay":
                require(t - r.arrival < r.wait, "maximum deferral")
                delays += 1
            else:
                require(mode == "abandon", "supported action")
                terminal[rid] = ("abandoned", t)
            require(pence(action["cash_gbp"]) == charge, "per-request transaction debit")
            require(
                F(action["consumption_value_points"]) == value,
                "value only on completion and discounted once",
            )
            require(F(action["unlicensed_penalty_points"]) == penalty, "unlicensed penalty")
            txcash += charge
            values += value
            upenalty += penalty
        cash = subcash + txcash
        require(cash <= cfg.budgets[t - 1], "no cycle overspending")
        require(pence(step["cash_spend_gbp"]) == cash, "cycle ledger sum")
        require(
            pence(step["subscription_cash_gbp"]) == subcash
            and pence(step["transaction_cash_gbp"]) == txcash,
            "separate payment modes",
        )
        require(pence(step["remaining_budget_gbp"]) == cfg.budgets[t - 1] - cash, "remaining cash")
        require(
            set(step["legal_interfaces_used"]) == interfaces
            and len(step["legal_interfaces_used"]) == len(interfaces),
            "distinct legal interfaces",
        )
        components = {
            "consumption": values,
            "money_penalty": cfg.money * F(cash, 100),
            "interface_penalty": cfg.interface * len(interfaces),
            "activation_penalty": cfg.activation * activations,
            "unlicensed_penalty": upenalty,
        }
        require(
            {k: F(v) for k, v in step["score_components"].items()} == components,
            "score decomposition",
        )
        step_score = values - sum(v for k, v in components.items() if k != "consumption")
        require(F(step["score_points"]) == step_score, "cycle score")
        total_cash += cash
        total_activations += activations
        total_score += step_score
        previous_providers = active_providers
    for rid in requests:
        if rid not in terminal:
            require(
                cfg.horizon - requests[rid].arrival < requests[rid].wait,
                "terminal pending deadline",
            )
            terminal[rid] = ("pending_right_censored", None)
    require(
        result["household"] == raw
        and result["initial_prepaid"] == cfg.initial
        and result["contract_assumptions"] == cfg.contracts,
        "household and assumption provenance",
    )
    require(
        all(
            r["title_id"] == requests[r["request_id"]].title
            and r["arrival_cycle"] == requests[r["request_id"]].arrival
            for r in result["terminal_requests"]
            if r["request_id"] in requests
        ),
        "terminal identity provenance",
    )
    observed = {r["request_id"]: (r["state"], r["exit_cycle"]) for r in result["terminal_requests"]}
    require(
        len(result["terminal_requests"]) == len(requests) and observed == terminal,
        "terminal cohort partition",
    )
    expected_counts = {
        s: sum(x[0] == s for x in terminal.values())
        for s in ("completed_legal", "completed_unlicensed", "abandoned", "pending_right_censored")
    }
    require(
        result["terminal_counts"] == expected_counts
        and sum(expected_counts.values()) == len(requests),
        "terminal counts and denominator",
    )
    require(result["arrival_cohort_size"] == len(requests), "arrival count")
    require(result["delay_events"] == delays, "delay events not terminal outcomes")
    require(
        pence(result["cash_spend_gbp"]) == total_cash and F(result["score_points"]) == total_score,
        "total cash and score",
    )
    require(
        result["subscription_activations"] == total_activations
        and result["unlicensed_completions"] == total_u,
        "total action counts",
    )
    require(
        result["unused_prepaid_after_horizon"]
        == {pid: end for pid, end in paid.items() if end > cfg.horizon},
        "unused annual/prepaid access",
    )
    require(result["input_sha256"] == (market.input_hashes or {}), "input hashes")
    require(
        result["dataset_id"] == market.dataset_id
        and result["model_assumptions"] == list(market.model_assumptions),
        "dataset and model assumptions",
    )
    return {
        "passed": True,
        "checks": checks,
        "method": "independent ledger and request-state replay; no planner transitions reused",
    }
