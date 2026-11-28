"""Single-dataset case adapter with exact scenario and package checks."""

import hashlib
import json
import re
import sys
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
DATA = REPO / "data/uk_market"
ENGINE = DATA / "behaviour_engine"
MARKET_FILE = DATA / "market.json"
PROTOCOL_FILE = ROOT / "inputs/protocol.json"
RESOURCE_FILE = ROOT / "inputs/resource_limits.json"
sys.path.insert(0, str(DATA))
sys.path.insert(0, str(ENGINE))
from engine import Offer, Settings, gbp, market_from_dataset, number, pence, score_text
from market_data import load_document

VERSION = "uk-case-adapter-1"


def require(condition, message):
    """Keep validation active even when Python assertions are disabled."""
    if not condition:
        raise ValueError(message)


def exactly_equal(actual, expected):
    """Compare JSON values without treating booleans or floats as integer fields."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            exactly_equal(actual[key], value) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            exactly_equal(a, b) for a, b in zip(actual, expected)
        )
    return actual == expected


def read_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "Duplicate JSON key: " + key)
            result[key] = value
        return result

    def invalid(value):
        raise ValueError("Non-finite JSON number: " + value)

    return json.loads(
        Path(path).read_text(encoding="utf-8"), object_pairs_hook=pairs, parse_constant=invalid
    )


def read(name):
    return read_json(ROOT / name)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def safe_relative_path(name):
    require(isinstance(name, str) and bool(name), "Empty or non-string package path")
    require(
        "\\" not in name and ":" not in name and not any(ord(c) < 32 for c in name),
        "Unsafe package path",
    )
    path = PurePosixPath(name)
    require(
        not path.is_absolute()
        and path.as_posix() == name
        and all(part not in ("", ".", "..") for part in name.split("/")),
        "Unsafe package path: " + name,
    )
    return path


def verify_integrity(root, required=()):
    """Validate a root integrity map, including path safety and required coverage."""
    root = Path(root).resolve()
    manifest_path = root / "INTEGRITY.json"
    require(not manifest_path.is_symlink(), "Integrity manifest must be a regular file")
    manifest = read_json(manifest_path)
    require(
        isinstance(manifest, dict) and set(manifest) == {"schema_version", "files"},
        "Invalid integrity manifest schema",
    )
    require(
        type(manifest["schema_version"]) is int and manifest["schema_version"] == 1,
        "Unsupported integrity schema",
    )
    files = manifest["files"]
    require(isinstance(files, dict) and bool(files), "Empty or invalid integrity file map")
    require(set(required) <= set(files), "Integrity map omits required package files")
    for name, sha in files.items():
        relative = safe_relative_path(name)
        require(
            name != "INTEGRITY.json" and ".git" not in relative.parts,
            "Integrity map contains a reserved path",
        )
        require(
            isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{64}", sha) is not None,
            "Invalid SHA-256 entry: " + name,
        )
        path = root.joinpath(*relative.parts)
        require(
            not any(p.is_symlink() for p in (path, *path.parents) if p != root),
            "Symlink in integrity path: " + name,
        )
        require(path.resolve().is_relative_to(root), "Integrity path leaves package root")
        require(path.is_file(), "Missing package file: " + name)
        require(digest(path) == sha, "Package hash mismatch: " + name)
    return {
        "passed": True,
        "hash_entries_checked": len(files),
        "integrity_sha256": digest(manifest_path),
        "scope": "Packaged-file integrity; no account playback or behavioural validation.",
    }


def verify_frozen():
    # Every input, source and saved artifact in these trees must be covered.
    required = {
        "data/uk_market/market.json",
        "experiments/uk_case/inputs/protocol.json",
        "experiments/uk_case/inputs/planned_jobs.json",
        "experiments/uk_case/inputs/integration_jobs.json",
        "experiments/uk_case/inputs/resource_limits.json",
    }
    for directory in (DATA, ROOT):
        for path in directory.rglob("*"):
            relative = path.relative_to(REPO)
            if any(
                part
                in {
                    "__pycache__",
                    ".pytest_cache",
                    ".ruff_cache",
                    ".venv",
                    "venv",
                    "outputs",
                    "results",
                }
                for part in relative.parts
            ):
                continue
            if path.is_file() or path.is_symlink():
                required.add(relative.as_posix())
    return verify_integrity(REPO, required)


def canonical_input_hashes():
    return {
        path.relative_to(REPO).as_posix(): digest(path)
        for path in (MARKET_FILE, PROTOCOL_FILE, RESOURCE_FILE)
    }


def validate_resource_limits(limits, jobs):
    expected = {job["id"] for job in jobs}
    require(
        len(jobs) == len(expected) == 216 and isinstance(limits, dict) and set(limits) == expected,
        "Resource limits must cover the complete study grid",
    )
    for job_id, row in limits.items():
        require(
            isinstance(row, dict) and set(row) == {"max_states", "max_transitions"},
            "Invalid resource-limit schema: " + job_id,
        )
        for key, upper in (("max_states", 4000000), ("max_transitions", 320000000)):
            require(
                type(row[key]) is int and 1 <= row[key] <= upper,
                "Unsupported resource bound: " + job_id + "/" + key,
            )
    return limits


def execution_household(job_id, raw):
    """Apply declared computational bounds without changing household preferences."""
    limits = validate_resource_limits(
        read("inputs/resource_limits.json"), read("inputs/planned_jobs.json")
    )
    executed = deepcopy(raw)
    if job_id in limits:
        executed.update(limits[job_id])
    else:
        executed.setdefault("max_states", 100000)
        executed.setdefault("max_transitions", 2000000)
    return executed


def legal_union(market):
    return frozenset(t for offer in market.plans + market.transactions for t in offer.covers)


def validate_document(doc):
    doc = load_document(document=doc)
    require(doc["region"] == "GB" and doc["currency"] == "GBP", "Unsupported case market")
    require(
        len(doc["titles"]) == 6 and len(doc["offers"]) == 12,
        "The case requires six titles and twelve offers",
    )
    require(
        all(row["cycles"] == (1 if row["mode"] == "subscription" else 0) for row in doc["offers"]),
        "The case requires one-cycle renewable plans",
    )
    return doc


def load_market(doc=None):
    document = validate_document(load_document(path=MARKET_FILE) if doc is None else doc)
    market = market_from_dataset(data=MARKET_FILE, document=document)
    market = replace(market, input_hashes=canonical_input_hashes())
    return market, {row["id"]: row for row in document["offers"]}, document


def round_scaled_pence(price, multiplier):
    if type(price) is not int or price < 0:
        raise ValueError("Expected nonnegative integer pence")
    amount = Fraction(price) * number(multiplier)
    return (2 * amount.numerator + amount.denominator) // (2 * amount.denominator)


def add_assumptions(market, additions):
    existing = {r["id"]: r for r in market.model_assumptions}
    existing.update(
        {key: {"id": key, "statement": statement} for key, statement in additions.items()}
    )
    return replace(market, model_assumptions=tuple(existing[key] for key in sorted(existing)))


def prepare(household, scenario, doc=None):
    market, offer_rows, doc = load_market(doc)
    original_market = market
    raw = deepcopy(household)
    raw["contract_assumptions"] = {}
    contract_lookup = doc["assumption_registry"]
    for offer in market.plans:
        aid = offer_rows[offer.id]["contract_id"]
        raw["contract_assumptions"][offer.id] = {"id": aid, "statement": contract_lookup[aid]}
    changes = []
    original_weights = {k: raw[k] for k in ("legal_interface_cost", "subscription_activation_cost")}
    kind = scenario["kind"]
    if kind == "baseline":
        if scenario["id"] != "baseline":
            raise ValueError("Baseline scenario ID mismatch")
    elif kind == "price_only":
        factor = scenario["multiplier"]
        number(factor)
        aid = "SCENARIO_" + scenario["id"]

        def price(offer):
            return replace(
                offer,
                price=round_scaled_pence(offer.price, factor),
                assumptions=tuple(sorted(set(offer.assumptions) | {aid})),
            )

        market = replace(
            market,
            plans=tuple(price(p) for p in market.plans),
            transactions=tuple(price(p) for p in market.transactions),
        )
        market = add_assumptions(
            market,
            {
                aid: "Defined price multiplier "
                + factor
                + " with half-up integer-pence rounding. Scenario prices are hypothetical."
            },
        )
        changes.append(
            {"type": "price_only", "multiplier": factor, "rounding": "nearest penny, ties upward"}
        )
    elif kind == "coverage_only":
        anchor = scenario["anchor_plan"]
        if anchor not in {p.id for p in market.plans}:
            raise ValueError("Coverage anchor absent from market")
        aid = scenario["licence_assumption"]
        union = legal_union(market)
        all_sources = tuple(
            sorted({s for o in market.plans + market.transactions for s in o.sources})
        )
        inherited_assumptions = {
            a for o in market.plans + market.transactions for a in o.assumptions
        }
        market = replace(
            market,
            plans=tuple(
                replace(
                    p,
                    covers=union,
                    sources=all_sources,
                    assumptions=tuple(sorted(set(p.assumptions) | inherited_assumptions | {aid})),
                )
                if p.id == anchor
                else p
                for p in market.plans
            ),
        )
        market = add_assumptions(market, {aid: contract_lookup[aid]})
        changes.append(
            {
                "type": "coverage_only",
                "anchor_plan": anchor,
                "hypothetical_licensed_titles": sorted(union),
            }
        )
    elif kind == "coordination_only":
        for key, coefficient in [
            ("interface_multiplier", "legal_interface_cost"),
            ("activation_multiplier", "subscription_activation_cost"),
        ]:
            factor = number(scenario[key])
            if factor > 1:
                raise ValueError("Coordination improvement multiplier exceeds one")
            raw[coefficient] = score_text(number(raw[coefficient]) * factor)
        changes.append(
            {
                "type": "environmental_effort_multipliers",
                "multipliers": {
                    "interface": scenario["interface_multiplier"],
                    "activation": scenario["activation_multiplier"],
                },
                "original_household_weights": original_weights,
                "effective_weights": {key: raw[key] for key in original_weights},
            }
        )
    elif kind == "unified":
        if (
            scenario["catalogue_rule"] != "union_of_legal_titles"
            or type(scenario["ads"]) is not bool
        ):
            raise ValueError("Invalid unified catalogue or advertising rule")
        aid = scenario["licence_assumption"]
        price = pence(scenario["price_gbp"])
        inherited_assumptions = {
            a for o in market.plans + market.transactions for a in o.assumptions
        }
        offer = Offer(
            "O00",
            "Unified access counterfactual",
            "subscription",
            price,
            legal_union(market),
            1,
            scenario["ads"],
            ("DESIGN_PROTOCOL",),
            tuple(sorted(inherited_assumptions | {aid, "A_UNIFIED_SERVICE"})),
        )
        market = replace(market, plans=market.plans + (offer,))
        market = add_assumptions(
            market,
            {aid: contract_lookup[aid], "A_UNIFIED_SERVICE": contract_lookup["A_UNIFIED_SERVICE"]},
        )
        raw["contract_assumptions"][offer.id] = {
            "id": "A_UNIFIED_SERVICE",
            "statement": contract_lookup["A_UNIFIED_SERVICE"],
        }
        changes.append(
            {
                "type": "additional_hypothetical_offer",
                "offer_id": offer.id,
                "price_gbp": scenario["price_gbp"],
                "catalogue": sorted(offer.covers),
                "existing_alternatives_retained": True,
                "ads": offer.ads,
            }
        )
    else:
        raise ValueError("Unknown scenario kind")
    # Each transformation preserves the market-wide legal-title union.
    if legal_union(market) != legal_union(original_market):
        raise ValueError("Transformation invented or removed an unclassified title")
    Settings(market, raw)
    metadata = {
        "adapter_version": VERSION,
        "dataset_id": doc["dataset_id"],
        "scenario": deepcopy(scenario),
        "scope": doc["scope"],
        "temporal_status": doc["temporal_status"],
        "base_household": deepcopy(household),
        "effective_household": deepcopy(raw),
        "original_household_effort_weights": original_weights,
        "transformations": changes,
        "legal_titles_before_intervention": sorted(legal_union(original_market)),
        "unknown_or_unclassified_titles": sorted(set(doc["titles"]) - legal_union(original_market)),
        "hypothetical_source_registry": {
            "DESIGN_PROTOCOL": {
                "source_kind": "hypothetical_scenario",
                "path": PROTOCOL_FILE.relative_to(REPO).as_posix(),
                "sha256": digest(ROOT / "inputs/protocol.json"),
            }
        },
        "assumption_registry": doc["assumption_registry"],
        "source_registry": deepcopy(doc["source_registry"]),
        "base_offer_table": offer_rows,
        "model_assumptions": list(market.model_assumptions),
        "account_playback_tested": doc["account_playback_tested"],
        "effective_offer_table": [
            {
                "id": o.id,
                "provider": o.provider,
                "mode": o.mode,
                "price_gbp": gbp(o.price),
                "covers": sorted(o.covers),
                "cycles": o.cycles,
                "ads": o.ads,
                "source_ids": list(o.sources),
                "assumption_ids": list(o.assumptions),
            }
            for o in market.plans + market.transactions
        ],
        "ads_semantics": doc["assumption_registry"]["A_PROMO_TOLERANCE"],
    }
    return market, raw, metadata
