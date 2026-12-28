"""Categories as rules, not a model.

A regex list, checked in order, first match wins. That is boring on purpose: the
owner can see exactly why a line landed in a category, and can add their own
supplier in one line of JSON without touching code. A rules file passed in with
RULES_PATH is checked before the defaults, so a business can override anything.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from .models import Transaction

DEFAULT_RULES_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules", "default_rules.json"
)


@dataclass
class Rule:
    pattern: str
    category: str
    note: str = ""
    source: str = "default"

    def matches(self, text: str) -> bool:
        return re.search(self.pattern, text, re.I) is not None


class Rules:
    def __init__(self, rules: list[Rule] | None = None) -> None:
        self.rules = rules or []

    @classmethod
    def load(cls, path: str = "", extra_path: str = "") -> "Rules":
        """Defaults first, then the owner's file ahead of them."""
        rules: list[Rule] = []
        if extra_path:
            rules.extend(_read(extra_path, source="user"))
        rules.extend(_read(path or DEFAULT_RULES_PATH, source="default"))
        return cls(rules)

    def add(self, pattern: str, category: str, note: str = "") -> None:
        self.rules.insert(0, Rule(pattern, category, note, source="user"))

    def categorise(self, description: str) -> tuple[str, Rule | None]:
        text = description.lower()
        for rule in self.rules:
            if rule.matches(text):
                return rule.category, rule
        return "Uncategorised", None

    def explain(self, transaction: Transaction) -> dict:
        category, rule = self.categorise(transaction.description)
        return {
            "description": transaction.description,
            "merchant": transaction.merchant,
            "category": category,
            "rule": rule.pattern if rule else "",
            "note": rule.note if rule else "no rule matched",
            "source": rule.source if rule else "",
        }


def _read(path: str, source: str) -> list[Rule]:
    if not path or not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    entries = payload.get("rules", payload if isinstance(payload, list) else [])
    return [
        Rule(entry["pattern"], entry["category"], entry.get("note", ""), source)
        for entry in entries
        if entry.get("pattern") and entry.get("category")
    ]


def apply_categories(transactions: list[Transaction], rules: Rules | None = None) -> list[Transaction]:
    rules = rules or Rules.load()
    for transaction in transactions:
        if transaction.category in ("", "Uncategorised"):
            category, _ = rules.categorise(transaction.description)
            transaction.category = category
    return transactions


def spend_by_category(transactions: list[Transaction]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for transaction in transactions:
        if not transaction.is_spend:
            continue
        totals[transaction.category] = round(totals.get(transaction.category, 0.0) + transaction.amount, 2)
    return dict(sorted(totals.items(), key=lambda item: item[1], reverse=True))
