"""Bid-ID router and per-portal rule packs (loaded from registry.json and rules/<CODE>.json)."""
import json
import os
import re
from functools import lru_cache

_DIR = os.path.dirname(os.path.abspath(__file__))


@lru_cache(maxsize=1)
def registry() -> list[dict]:
    with open(os.path.join(_DIR, "registry.json"), encoding="utf-8") as fh:
        entries = json.load(fh)["portals"]
    for e in entries:
        e["_re"] = re.compile(e["pattern"])
    return entries


@lru_cache(maxsize=None)
def rule_pack(code: str) -> dict:
    entry = next((e for e in registry() if e["code"] == code.upper()), None)
    if not entry:
        raise KeyError(code)
    with open(os.path.join(_DIR, entry["rules"]), encoding="utf-8") as fh:
        return json.load(fh)


def detect(bid_id: str) -> dict | None:
    """Return the registry entry (without the compiled regex) whose pattern matches bid_id."""
    bid_id = (bid_id or "").strip()
    for e in registry():
        if e["_re"].match(bid_id):
            return public_entry(e)
    return None


def public_entry(e: dict) -> dict:
    return {k: v for k, v in e.items() if not k.startswith("_")}


def supported_formats() -> list[dict]:
    return [{"code": e["code"], "name": e["name"], "pattern": e["pattern"], "example": e["example"]}
            for e in registry()]


def summary(code: str) -> dict:
    p = rule_pack(code)
    return {
        "code": p["code"],
        "name": p["name"],
        "sources": p["sources"],
        "required_documents": p["required_documents"],
        "conditional_documents": p.get("conditional_documents", []),
        "min_local_content_pct": p["min_local_content_pct"],
        "emd": p["emd"],
        "relaxations": p["relaxations"],
        "extra_checks": [{k: v for k, v in c.items()} for c in p["extra_checks"]],
    }
