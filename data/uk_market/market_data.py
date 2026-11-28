"""Shared, standard-library validation of the canonical UK market document.

Loading does not infer rights or test account playback. Source records and dated
observations are retained as supplied, without changing offer or source order.
"""

import hashlib
import json
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

DEFAULT_MARKET = Path(__file__).resolve().with_name("market.json")
REPOSITORY_ROOT = DEFAULT_MARKET.parents[2]


def market_path(path=None):
    """Accept a market JSON path or its containing directory."""
    path = Path(path) if path is not None else DEFAULT_MARKET
    return path / "market.json" if path.is_dir() else path


def input_hashes(path=None):
    """Hash a concrete input, using a portable name rather than a private path.

    Packaged inputs use repository-relative keys. An external CLI input uses its
    basename; in-memory documents have no file hash and must not call this helper.
    """
    path = market_path(path).resolve()
    try:
        key = path.relative_to(REPOSITORY_ROOT).as_posix()
    except ValueError:
        key = path.name
    return {key: hashlib.sha256(path.read_bytes()).hexdigest()}


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")
    return value


def _ids(values, name, nonempty=False):
    if not isinstance(values, list) or (nonempty and not values):
        raise ValueError(f"{name} must be a list" + (" with at least one ID" if nonempty else ""))
    for value in values:
        _text(value, name + " ID")
    if len(set(values)) != len(values):
        raise ValueError(f"{name} must contain unique IDs")
    return set(values)


def _price(value):
    if type(value) not in (int, str) or "/" in str(value):
        raise ValueError("Prices must be integers or decimal strings")
    try:
        pennies = Fraction(str(value)) * 100
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("Invalid finite GBP price") from exc
    if pennies < 0 or pennies.denominator != 1:
        raise ValueError("Prices must be nonnegative GBP amounts with at most two decimals")
    return int(pennies)


def _unique_object(pairs):
    """Reject duplicate JSON keys before a decoder can silently discard them."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def load_document(path=None, document=None):
    """Return a deep-copied, validated document, without importing either model.

    An explicit document takes precedence over the path and performs no file I/O.
    The validator accepts arbitrary market sizes within the supported GB/GBP
    schema. Case-specific offer and title counts belong in the case tests.
    """
    if document is None:
        document = json.loads(
            market_path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_object
        )
    doc = deepcopy(document)
    if not isinstance(doc, dict):
        raise ValueError("Market document must be an object")
    if (
        type(doc.get("schema_version")) is not int
        or doc["schema_version"] != 1
        or doc.get("region") != "GB"
        or doc.get("currency") != "GBP"
    ):
        raise ValueError("Unsupported schema or market")
    _text(doc.get("dataset_id"), "dataset_id")
    if type(doc.get("account_playback_tested")) is not bool:
        raise ValueError("account_playback_tested must be a boolean")

    titles = doc.get("titles")
    if not isinstance(titles, dict) or not titles:
        raise ValueError("titles must be a nonempty ID-to-title object")
    for tid, title in titles.items():
        _text(tid, "Title ID")
        if not isinstance(title, dict) or title.get("id") != tid:
            raise ValueError("Title ID must match its registry key")
        _text(title.get("title"), "Title name")
        if type(title.get("year")) is not int or title["year"] < 1:
            raise ValueError("Title year must be a positive integer")
        if title.get("type") not in ("film", "tv"):
            raise ValueError("Title type must be film or tv")
        if title["type"] == "tv" and (type(title.get("season")) is not int or title["season"] < 1):
            raise ValueError("Television requests must identify a positive integer season")

    sources = doc.get("source_registry")
    assumptions = doc.get("assumption_registry")
    if not isinstance(sources, dict) or not isinstance(assumptions, dict):
        raise ValueError("Source and assumption registries must be objects")
    for sid, source in sources.items():
        _text(sid, "Source ID")
        if not isinstance(source, dict):
            raise ValueError("Source records must be objects")
        _text(source.get("description"), "Source description")
    for aid, statement in assumptions.items():
        _text(aid, "Assumption ID")
        _text(statement, "Assumption statement")
    base = _ids(doc.get("base_assumption_ids"), "base_assumption_ids")
    if not base <= assumptions.keys():
        raise ValueError("Unregistered base assumption")

    offers = doc.get("offers")
    if not isinstance(offers, list):
        raise ValueError("offers must be a list")
    seen = set()
    for row in offers:
        if not isinstance(row, dict):
            raise ValueError("Offers must be objects")
        oid = _text(row.get("id"), "Offer ID")
        if oid in seen:
            raise ValueError("Duplicate offer ID")
        seen.add(oid)
        _text(row.get("provider"), "Offer provider")
        mode = row.get("mode")
        if mode not in ("subscription", "rent", "buy", "free_with_ads"):
            raise ValueError("Unknown offer mode")
        cycles = row.get("cycles")
        if type(cycles) is not int or cycles not in ((1, 12) if mode == "subscription" else (0,)):
            raise ValueError("Invalid subscription or transaction cycle length")
        if "ads" not in row or (row["ads"] is not None and type(row["ads"]) is not bool):
            raise ValueError("Invalid advertising metadata")
        coverage = _ids(row.get("covers"), "Offer coverage", nonempty=True)
        if not coverage <= titles.keys():
            raise ValueError("Unknown title coverage")
        provenance = _ids(row.get("sources"), "Offer sources", nonempty=True)
        if not provenance <= sources.keys():
            raise ValueError("Unregistered offer source")
        used = _ids(row.get("assumptions"), "Offer assumptions")
        if not used <= assumptions.keys():
            raise ValueError("Unregistered offer assumption")
        price = _price(row.get("price_gbp"))
        if mode == "free_with_ads" and (price != 0 or row["ads"] is not True):
            raise ValueError("Free ad-supported offers require zero price and ads=true")
        if mode == "subscription":
            cid = _text(row.get("contract_id"), "Subscription contract ID")
            if cid not in assumptions:
                raise ValueError("Unregistered subscription contract")
        elif "contract_id" not in row or row["contract_id"] is not None:
            raise ValueError("Transaction offers must have a null contract ID")
    return doc
