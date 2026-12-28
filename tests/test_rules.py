"""The rules engine: explainable categories an owner can edit."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import date

from expense_digest.categorize import Rules, apply_categories, spend_by_category
from expense_digest.models import Transaction


def tx(description: str, amount: float = 100.0) -> Transaction:
    return Transaction(date=date(2026, 12, 1), description=description, amount=amount)


class DefaultRuleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.rules = Rules.load()

    def test_known_lines_land_in_the_right_category(self) -> None:
        cases = {
            "META ADS 8821 CAMPAIGN": "Marketing & ads",
            "SHIPROCKET COURIER CHARGES": "Shipping & courier",
            "AWS BILL IN-MUMBAI": "Software & subscriptions",
            "RENT - KORAMANGALA WORKSPACE": "Rent & utilities",
            "SHOPIFY PAYOUT SETTLEMENT": "Income",
            "GST PAYMENT CHALLAN": "Taxes",
            "CARTON HOUSE WHOLESALE INVOICE": "Inventory & supplies",
        }
        for description, expected in cases.items():
            self.assertEqual(self.rules.categorise(description)[0], expected, description)

    def test_an_unknown_line_is_uncategorised(self) -> None:
        self.assertEqual(self.rules.categorise("ZZZ 9912")[0], "Uncategorised")

    def test_the_explanation_names_the_rule(self) -> None:
        explanation = self.rules.explain(tx("META ADS 8821 CAMPAIGN"))
        self.assertEqual(explanation["category"], "Marketing & ads")
        self.assertIn("meta", explanation["rule"].lower())
        self.assertEqual(explanation["source"], "default")

    def test_matching_ignores_case(self) -> None:
        self.assertEqual(self.rules.categorise("meta ads 999")[0], "Marketing & ads")


class UserRuleTests(unittest.TestCase):
    def write_rules(self, payload: dict) -> str:
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump(payload, handle)
        handle.close()
        return handle.name

    def test_a_user_rule_overrides_a_default(self) -> None:
        path = self.write_rules(
            {"rules": [{"pattern": "swiggy", "category": "Client lunches", "note": "rechargeable"}]}
        )
        try:
            rules = Rules.load(extra_path=path)
            category, rule = rules.categorise("SWIGGY ORDER TEAM LUNCH")
            self.assertEqual(category, "Client lunches")
            self.assertEqual(rule.source, "user")
        finally:
            os.unlink(path)

    def test_a_user_rule_can_cover_a_new_supplier(self) -> None:
        path = self.write_rules({"rules": [{"pattern": "kettle\\s*works", "category": "Equipment"}]})
        try:
            rules = Rules.load(extra_path=path)
            self.assertEqual(rules.categorise("KETTLE WORKS PVT LTD")[0], "Equipment")
        finally:
            os.unlink(path)

    def test_a_missing_user_file_is_ignored(self) -> None:
        rules = Rules.load(extra_path="/nonexistent/rules.json")
        self.assertEqual(rules.categorise("META ADS")[0], "Marketing & ads")

    def test_rules_can_be_added_in_memory(self) -> None:
        rules = Rules.load()
        rules.add("corner shop", "Groceries", "added at runtime")
        self.assertEqual(rules.categorise("CORNER SHOP 42")[0], "Groceries")


class ApplyingTests(unittest.TestCase):
    def test_categories_are_filled_in_but_not_overwritten(self) -> None:
        transactions = [tx("META ADS"), tx("ZZZ 1")]
        transactions[0].category = "Already set"
        apply_categories(transactions)
        self.assertEqual(transactions[0].category, "Already set")
        self.assertEqual(transactions[1].category, "Uncategorised")

    def test_spend_by_category_ignores_income(self) -> None:
        transactions = [tx("META ADS", 100.0), tx("SHOPIFY PAYOUT", -900.0)]
        apply_categories(transactions)
        totals = spend_by_category(transactions)
        self.assertEqual(totals, {"Marketing & ads": 100.0})


if __name__ == "__main__":
    unittest.main()
