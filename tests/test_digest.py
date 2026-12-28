"""Tests for the parsers, the categoriser, the anomaly checks and the digest.

Run with:  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import unittest
from datetime import date

from expense_digest.anomalies import find_duplicates, find_new_merchants, run_checks
from expense_digest.categorize import apply_categories, categorise
from expense_digest.digest import build_digest, render_html, render_text
from expense_digest.models import Transaction, normalise_merchant
from expense_digest.parsers import (
    detect_columns,
    match_receipts,
    parse_amount,
    parse_date,
    parse_receipts,
    parse_statement,
)

HERE = os.path.dirname(os.path.dirname(__file__))
STATEMENTS = os.path.join(HERE, "sample_data", "statements")
RECEIPTS = os.path.join(HERE, "sample_data", "receipts")


def tx(day: int, description: str, amount: float, month: int = 12) -> Transaction:
    return Transaction(
        date=date(2026, month, day),
        description=description,
        amount=amount,
        category=categorise(Transaction(date=date(2026, month, day), description=description, amount=amount)),
    )


class ParsingTests(unittest.TestCase):
    def test_amount_formats(self) -> None:
        self.assertEqual(parse_amount("1,240.50"), 1240.5)
        self.assertEqual(parse_amount("Rs. 980"), 980.0)
        self.assertEqual(parse_amount("1,000.00 Cr"), -1000.0)
        self.assertEqual(parse_amount("(250.00)"), -250.0)
        self.assertEqual(parse_amount("3200.00 Dr"), 3200.0)
        self.assertIsNone(parse_amount(""))
        self.assertIsNone(parse_amount("-"))

    def test_date_formats(self) -> None:
        self.assertEqual(parse_date("17/12/2026"), date(2026, 12, 17))
        self.assertEqual(parse_date("2026-12-17"), date(2026, 12, 17))
        self.assertEqual(parse_date("17 Dec 2026"), date(2026, 12, 17))
        self.assertIsNone(parse_date("not a date"))

    def test_both_header_shapes_are_detected(self) -> None:
        debit_credit = detect_columns(["Date", "Narration", "Debit", "Credit"])
        self.assertEqual(debit_credit["debit"], 2)
        self.assertEqual(debit_credit["credit"], 3)

        single_amount = detect_columns(["Date", "Description", "Amount", "Currency"])
        self.assertEqual(single_amount["amount"], 2)
        self.assertEqual(single_amount["currency"], 3)

    def test_debit_credit_statement(self) -> None:
        rows = parse_statement(os.path.join(STATEMENTS, "2026-11-hdfc.csv"))
        self.assertEqual(len(rows), 29)
        income = [row for row in rows if row.amount < 0]
        self.assertEqual(len(income), 4)
        self.assertEqual(income[0].amount, -62400.0)

    def test_single_amount_statement(self) -> None:
        rows = parse_statement(os.path.join(STATEMENTS, "2026-12-icici.csv"))
        self.assertEqual(len(rows), 20)
        self.assertEqual(rows[0].currency, "INR")

    def test_merchant_normalisation(self) -> None:
        self.assertEqual(normalise_merchant("UPI/DR/4123/SWIGGY BANGALORE"), "swiggy")
        self.assertEqual(normalise_merchant("META ADS 8821 CAMPAIGN"), "meta ads")


class CategoryTests(unittest.TestCase):
    def test_known_lines(self) -> None:
        cases = {
            "META ADS 8821 CAMPAIGN": "Marketing & ads",
            "SHIPROCKET COURIER CHARGES": "Shipping & courier",
            "AWS BILL IN-MUMBAI": "Software & subscriptions",
            "RENT - KORAMANGALA WORKSPACE": "Rent & utilities",
            "SHOPIFY PAYOUT SETTLEMENT": "Income",
            "GST PAYMENT CHALLAN": "Taxes",
        }
        for description, expected in cases.items():
            self.assertEqual(
                categorise(Transaction(date=date(2026, 12, 1), description=description, amount=100.0)),
                expected,
            )

    def test_unknown_line_falls_back(self) -> None:
        self.assertEqual(
            categorise(Transaction(date=date(2026, 12, 1), description="ZZZ 9912", amount=100.0)),
            "Uncategorised",
        )


class AnomalyTests(unittest.TestCase):
    def test_duplicate_charge_is_found(self) -> None:
        rows = [tx(15, "META ADS 8821 CAMPAIGN", 4200.0), tx(16, "META ADS 8821 CAMPAIGN", 4200.0)]
        findings = find_duplicates(rows)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].kind, "duplicate")
        self.assertEqual(findings[0].severity, "alert")

    def test_same_charge_far_apart_is_not_a_duplicate(self) -> None:
        rows = [tx(1, "SHOPIFY SUBSCRIPTION MONTHLY", 2999.0), tx(20, "SHOPIFY SUBSCRIPTION MONTHLY", 2999.0)]
        self.assertEqual(find_duplicates(rows), [])

    def test_new_payee_is_found_once(self) -> None:
        current = [tx(17, "CARTON HOUSE WHOLESALE INVOICE", 12500.0), tx(18, "CARTON HOUSE WHOLESALE INVOICE", 400.0)]
        baseline = [tx(9, "PACKAGING SUPPLIER INVOICE 131", 3200.0)]
        findings = find_new_merchants(current, baseline)
        self.assertEqual(len(findings), 1)
        self.assertIn("carton house", findings[0].title)

    def test_checks_are_ordered_by_severity(self) -> None:
        current = [
            tx(15, "META ADS 8821 CAMPAIGN", 4200.0),
            tx(16, "META ADS 8821 CAMPAIGN", 4200.0),
            tx(17, "CARTON HOUSE WHOLESALE INVOICE", 12500.0),
        ]
        baseline = [tx(1, "PACKAGING SUPPLIER INVOICE 131", 3200.0, month=11)]
        findings = run_checks(current, baseline, period_days=7, baseline_days=43)
        self.assertEqual(findings[0].severity, "alert")


class ReceiptTests(unittest.TestCase):
    def test_receipts_parse_and_match(self) -> None:
        rows = parse_statement(os.path.join(STATEMENTS, "2026-12-icici.csv"))
        apply_categories(rows)
        receipts = parse_receipts(RECEIPTS)
        self.assertEqual(len(receipts), 3)

        totals = sorted(receipt["total"] for receipt in receipts)
        self.assertIn(6200.0, totals)
        self.assertIn(12500.0, totals)

        unmatched = match_receipts(rows, receipts)
        matched = [row.receipt for row in rows if row.receipt]
        self.assertEqual(len(matched), 2)
        self.assertEqual(len(unmatched), 1)
        self.assertIn("third_wave_coffee.txt", unmatched[0])


class DigestTests(unittest.TestCase):
    def setUp(self) -> None:
        from expense_digest.parsers import parse_statements

        self.transactions = parse_statements(STATEMENTS)
        self.digest = build_digest(self.transactions, period_days=7, business="Kettle & Co")

    def test_period_and_totals(self) -> None:
        self.assertEqual(self.digest.period_start, date(2026, 12, 14))
        self.assertEqual(self.digest.period_end, date(2026, 12, 20))
        self.assertEqual(self.digest.total_spend, 43620.0)
        self.assertEqual(self.digest.total_income, 82650.0)
        self.assertEqual(self.digest.net, 39030.0)

    def test_findings_cover_the_three_shapes(self) -> None:
        kinds = {finding.kind for finding in self.digest.findings}
        self.assertIn("duplicate", kinds)
        self.assertIn("spike", kinds)
        self.assertIn("new_merchant", kinds)

    def test_text_and_html_render(self) -> None:
        text = render_text(self.digest, "Kettle & Co")
        self.assertIn("KETTLE & CO - WEEKLY MONEY DIGEST", text)
        self.assertIn("43,620.00", text)
        self.assertIn("Possible duplicate charge", text)

        page = render_html(self.digest, "Kettle & Co")
        self.assertIn("<!doctype html>", page.lower())
        self.assertIn("43,620.00", page)
        self.assertIn("Worth a look", page)


if __name__ == "__main__":
    unittest.main()
