"""The digest: totals, findings, and both renderers."""
from __future__ import annotations

import os
import unittest
from datetime import date

from expense_digest.digest import build_digest, money, render_html, render_text
from expense_digest.parsers import parse_statements

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATEMENTS = os.path.join(HERE, "sample_data", "statements")


class DigestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.transactions = parse_statements(STATEMENTS)
        self.digest = build_digest(self.transactions, period_days=7, business="Kettle & Co")

    def test_the_period_is_the_last_week_of_data(self) -> None:
        self.assertEqual(self.digest.period_start, date(2026, 12, 14))
        self.assertEqual(self.digest.period_end, date(2026, 12, 20))

    def test_totals(self) -> None:
        self.assertEqual(self.digest.total_spend, 43620.0)
        self.assertEqual(self.digest.total_income, 82650.0)
        self.assertEqual(self.digest.net, 39030.0)

    def test_categories_are_ranked(self) -> None:
        categories = list(self.digest.by_category)
        self.assertEqual(categories[0], "Inventory & supplies")
        self.assertEqual(self.digest.by_category["Inventory & supplies"], 12500.0)

    def test_top_merchants_are_limited_and_ranked(self) -> None:
        self.assertLessEqual(len(self.digest.top_merchants), 5)
        self.assertEqual(self.digest.top_merchants[0][0], "carton house")

    def test_the_three_finding_shapes_are_present(self) -> None:
        kinds = {finding.kind for finding in self.digest.findings}
        self.assertIn("duplicate", kinds)
        self.assertIn("spike", kinds)
        self.assertIn("new_merchant", kinds)

    def test_the_text_digest_reads_like_a_report(self) -> None:
        text = render_text(self.digest, "Kettle & Co")
        self.assertIn("KETTLE & CO - WEEKLY MONEY DIGEST", text)
        self.assertIn("43,620.00", text)
        self.assertIn("Possible duplicate charge", text)
        self.assertIn("Where it went", text)

    def test_the_html_digest_is_one_page_with_no_scripts(self) -> None:
        page = render_html(self.digest, "Kettle & Co")
        self.assertTrue(page.strip().startswith("<!doctype html>"))
        self.assertIn("43,620.00", page)
        self.assertIn("Worth a look", page)
        self.assertNotIn("<script", page)

    def test_money_formatting_is_stable(self) -> None:
        self.assertEqual(money(1234.5), "1,234.50")
        self.assertEqual(money(0), "0.00")

    def test_a_quiet_week_has_no_duplicates_or_spikes(self) -> None:
        digest = build_digest(
            [t for t in self.transactions if t.date == date(2026, 12, 20)],
            period_days=1,
            business="Kettle & Co",
        )
        kinds = {finding.kind for finding in digest.findings}
        self.assertNotIn("duplicate", kinds)
        self.assertNotIn("spike", kinds)

    def test_an_empty_statement_set_does_not_crash(self) -> None:
        digest = build_digest([], period_days=7)
        self.assertEqual(digest.total_spend, 0)
        self.assertIn("no spend", render_text(digest).lower())


if __name__ == "__main__":
    unittest.main()
