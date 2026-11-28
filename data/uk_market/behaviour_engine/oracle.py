"""Independent uncached full-path enumeration for tiny synthetic test markets.

Does not call planner Settings, menus, search, transitions or trace replay.
Uses separate dictionary state and binary plan-subset enumeration.
"""

from fractions import Fraction as F
from itertools import product


def exhaustive_metrics(market, raw):
    requests = raw["requests"]
    T = raw["horizon_cycles"]
    budget = [int(F(str(v)) * 100) for v in raw["budgets_gbp"]]
    delta = F(str(raw.get("delay_discount", "0.8")))
    money = F(str(raw.get("money_weight", "1")))
    z = F(str(raw.get("unlicensed_aversion", "5"))) + F(str(raw.get("unlicensed_effort", "1")))
    interface = F(str(raw.get("legal_interface_cost", "0")))
    activation = F(str(raw.get("subscription_activation_cost", "0")))
    planmap = {p.id: p for p in market.plans}
    initial = {p.id: -1 for p in market.plans}
    previous = set()
    for item in raw.get("initial_prepaid", []):
        initial[item["plan_id"]] = item["paid_through_cycle"]
        previous.add(planmap[item["plan_id"]].provider)
    counter = [0]

    def key(metric):
        score, cash, u, a = metric
        return (-score, cash, -u if raw.get("prefer_unlicensed_on_tie", False) else u, a)

    def walk(t, closed, expiry, prev):
        counter[0] += 1
        if counter[0] > 1000000:
            raise ValueError("Oracle fixture too large")
        if t > T:
            return (F(0), 0, 0, 0)
        best = None
        for bits in product([0, 1], repeat=len(market.plans)):
            chosen = [p for b, p in zip(bits, market.plans) if b]
            if any(
                p.id not in raw.get("contract_assumptions", {})
                or expiry[p.id] >= t
                or (p.cycles == 12 and not raw.get("allow_annual_purchase", False))
                or (not raw.get("allow_ads", True) and p.ads is not False)
                for p in chosen
            ):
                continue
            newexp = dict(expiry)
            for p in chosen:
                newexp[p.id] = t + p.cycles - 1
            active = [p for p in market.plans if newexp[p.id] >= t]
            if len({p.provider for p in active}) != len(active):
                continue
            subcash = sum(p.price for p in chosen)
            if subcash > budget[t - 1]:
                continue
            acts = sum(p.provider not in prev for p in chosen)
            now = [r for r in requests if r["id"] not in closed and r["arrival_cycle"] <= t]
            menus = []
            for r in now:
                v = F(str(r["value"])) * delta ** (t - r["arrival_cycle"])
                opts = [("abandon", 0, None, F(0), 0)]
                if t - r["arrival_cycle"] < r.get("max_deferral", 1):
                    opts.append(("delay", 0, None, F(0), 0))
                if not raw.get("legal_only", False) and r["id"] in raw.get(
                    "unlicensed_requests", []
                ):
                    opts.append(("unlicensed", 0, None, v - z, 1))
                for p in active:
                    if r["title_id"] in p.covers and (raw.get("allow_ads", True) or p.ads is False):
                        opts.append(("legal", 0, p.provider, v, 0))
                for x in market.transactions:
                    if r["title_id"] in x.covers and (raw.get("allow_ads", True) or x.ads is False):
                        opts.append(("legal", x.price, x.provider, v, 0))
                menus.append(opts)
            for assignment in product(*menus):
                cash = subcash + sum(x[1] for x in assignment)
                if cash > budget[t - 1]:
                    continue
                legal_providers = {x[2] for x in assignment if x[0] == "legal"}
                immediate = (
                    sum((x[3] for x in assignment), F(0))
                    - money * F(cash, 100)
                    - interface * len(legal_providers)
                    - activation * acts
                )
                nextclosed = closed | {r["id"] for r, x in zip(now, assignment) if x[0] != "delay"}
                child = walk(
                    t + 1,
                    nextclosed,
                    newexp,
                    {p.provider for p in active},
                )
                metric = (
                    immediate + child[0],
                    cash + child[1],
                    sum(x[4] for x in assignment) + child[2],
                    acts + child[3],
                )
                if best is None or key(metric) < key(best):
                    best = metric
        assert best is not None
        return best

    answer = walk(1, set(), initial, previous)
    return answer, counter[0]
