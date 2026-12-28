"""Amounts, dates, format detection and the statement reader."""
from __future__ import annotations

import csv
import os
import unittest
from datetime import date

from expense_digest.parsers import detect_format, parse_amount, parse_date, parse_statement
from expense_digest.parsers.detect import generic_columns, normalise_header

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATEMENTS = os.path.join(HERE, "sample_data", "statements")
OTHER = os.path.join(HERE, "sample_data", "other_formats")


def rows_of(path: str) -> list[list[str]]:
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


class AmountTests(unittest.TestCase):
    def test_plain_and_separated(self) -> None:
        self.assertEqual(parse_amount("1,240.50"), 1240.5)
        self.assertEqual(parse_amount("980"), 980.0)

    def test_currency_words_and_symbols(self) -> None:
        self.assertEqual(parse_amount("Rs. 980"), 980.0)
        self.assertEqual(parse_amount("₹1,240.50"), 1240.5)
        self.assertEqual(parse_amount("$312.40"), 312.4)

    def test_credit_and_bracket_negatives(self) -> None:
        self.assertEqual(parse_amount("1,000.00 Cr"), -1000.0)
        self.assertEqual(parse_amount("(250.00)"), -250.0)
        self.assertEqual(parse_amount("-312.40"), -312.4)

    def test_dr_suffix(self) -> None:
        self.assertEqual(parse_amount("3200.00 Dr"), 3200.0)

    def test_empty_and_junk(self) -> None:
        for raw in ("", "   ", "-", "n/a", None):
            self.assertIsNone(parse_amount(raw))


class DateTests(unittest.TestCase):
    def test_common_orders(self) -> None:
        self.assertEqual(parse_date("17/12/2026"), date(2026, 12, 17))
        self.assertEqual(parse_date("2026-12-17"), date(2026, 12, 17))
        self.assertEqual(parse_date("17-12-2026"), date(2026, 12, 17))
        self.assertEqual(parse_date("12/17/2026"), date(2026, 12, 17))
        self.assertEqual(parse_date("17 Dec 2026"), date(2026, 12, 17))

    def test_a_format_list_wins(self) -> None:
        self.assertEqual(parse_date("12/17/2026", ("%m/%d/%Y",)), date(2026, 12, 17))
        self.assertIsNone(parse_date("12/17/2026", ("%d/%m/%Y",)))

    def test_junk_is_none(self) -> None:
        self.assertIsNone(parse_date("not a date"))
        self.assertIsNone(parse_date(""))


class DetectionTests(unittest.TestCase):
    def test_headers_are_normalised(self) -> None:
        self.assertEqual(normalise_header("Withdrawal Amount (INR )"), "withdrawal amount")
        self.assertEqual(normalise_header("Withdrawal Amt."), "withdrawal amt")

    def test_each_real_format_is_detected(self) -> None:
        expectations = {
            os.path.join(STATEMENTS, "2026-11-hdfc.csv"): "hdfc_in",
            os.path.join(STATEMENTS, "2026-12-icici.csv"): "icici_in",
            os.path.join(OTHER, "axis-in.csv"): "axis_in",
            os.path.join(OTHER, "chase-us.csv"): "chase_us",
            os.path.join(OTHER, "monzo-uk.csv"): "monzo_uk",
        }
        for path, expected in expectations.items():
            spec, index, columns = detect_format(rows_of(path))
            self.assertIsNotNone(spec, path)
            self.assertEqual(spec.key, expected, path)
            self.assertEqual(index, 0)
            self.assertTrue(columns)

    def test_an_unknown_bank_falls_back_to_the_generic_reader(self) -> None:
        header = ["Date", "Details", "Amount"]
        self.assertIsNotNone(generic_columns(header))
        self.assertIsNone(generic_columns(["Foo", "Bar"]))

    def test_a_file_with_a_preamble_still_finds_its_header(self) -> None:
        rows = [
            ["Account statement", "", "", ""],
            ["Generated 20/12/2026", "", "", ""],
            ["Date", "Narration", "Withdrawal Amt.", "Deposit Amt."],
            ["01/12/2026", "META ADS", "4,500.00", ""],
        ]
        spec, index, _ = detect_format(rows)
        self.assertEqual(spec.key, "hdfc_in")
        self.assertEqual(index, 2)


class StatementTests(unittest.TestCase):
    def test_hdfc_debit_and_credit(self) -> None:
        rows = parse_statement(os.path.join(STATEMENTS, "2026-11-hdfc.csv"))
        self.assertEqual(len(rows), 29)
        income = [row for row in rows if row.amount < 0]
        self.assertEqual(len(income), 4)
        self.assertEqual(income[0].amount, -62400.0)
        self.assertEqual(rows[0].description, "RENT - KORAMANGALA WORKSPACE")

    def test_icici_withdrawal_and_deposit(self) -> None:
        rows = parse_statement(os.path.join(STATEMENTS, "2026-12-icici.csv"))
        self.assertEqual(len(rows), 20)
        refund = [row for row in rows if row.description.startswith("REFUND")]
        self.assertEqual(refund[0].amount, -1200.0)

    def test_axis(self) -> None:
        rows = parse_statement(os.path.join(OTHER, "axis-in.csv"))
        self.assertEqual([row.amount for row in rows], [4500.0, -32100.0, 2100.0])

    def test_chase_flips_the_sign_so_spend_is_positive(self) -> None:
        rows = parse_statement(os.path.join(OTHER, "chase-us.csv"))
        spend = [row for row in rows if row.amount > 0]
        self.assertEqual(len(spend), 3)
        self.assertEqual(spend[0].amount, 312.40)
        self.assertEqual(spend[0].description, "AMAZON WEB SERVICES")
        payment = [row for row in rows if row.amount < 0]
        self.assertEqual(payment[0].amount, -500.0)

    def test_monzo_uses_money_out_and_money_in(self) -> None:
        rows = parse_statement(os.path.join(OTHER, "monzo-uk.csv"))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0].amount, 4.85)
        self.assertEqual(rows[0].currency, "GBP")
        self.assertEqual(rows[0].description, "Pret A Manger")
        income = [row for row in rows if row.amount < 0]
        self.assertEqual(income[0].amount, -420.0)

    def test_a_generic_file_is_read(self) -> None:
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="") as handle:
            handle.write("Date,Details,Amount\n2026-12-02,Corner Shop,120.00\n2026-12-03,Refund,-40.00\n")
            path = handle.name
        try:
            rows = parse_statement(path)
            self.assertEqual([row.amount for row in rows], [120.0, -40.0])
        finally:
            os.unlink(path)

    def test_a_file_without_a_header_is_refused(self) -> None:
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="") as handle:
            handle.write("one,two\nthree,four\n")
            path = handle.name
        try:
            with self.assertRaises(ValueError):
                parse_statement(path)
        finally:
            os.unlink(path)

    def test_blank_rows_are_skipped(self) -> None:
        rows = parse_statement(os.path.join(STATEMENTS, "2026-12-icici.csv"))
        self.assertTrue(all(row.description for row in rows))
        self.assertTrue(all(row.amount != 0 for row in rows))


if __name__ == "__main__":
    unittest.main()
