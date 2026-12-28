"""Receipts: text, PDF, photographs, and what happens when the tools are missing."""
from __future__ import annotations

import os
import shutil
import unittest

from expense_digest.parsers import parse_receipt, parse_receipts, parse_statement
from expense_digest.parsers.receipts import find_total, match_receipts, receipt_text

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECEIPTS = os.path.join(HERE, "sample_data", "receipts")
STATEMENTS = os.path.join(HERE, "sample_data", "statements")

has_pdftotext = shutil.which("pdftotext") is not None
has_tesseract = shutil.which("tesseract") is not None


class TextReceiptTests(unittest.TestCase):
    def test_a_text_receipt_is_read(self) -> None:
        receipt = parse_receipt(os.path.join(RECEIPTS, "carton_house_invoice.txt"))
        self.assertEqual(receipt["total"], 12500.0)
        self.assertEqual(receipt["date"].day, 17)
        self.assertIn("CARTON HOUSE", receipt["vendor"])
        self.assertFalse(receipt["unreadable"])

    def test_the_largest_number_wins(self) -> None:
        text = "Subtotal 9,000.00\nTax 500.00\nTotal Rs. 9,500.00"
        self.assertEqual(find_total(text), 9500.0)

    def test_a_total_is_found_when_the_amounts_are_in_another_column(self) -> None:
        text = "RTO handling\nGST\nTotal\n\n3,900.00\n300.00\n100.00\n\nRs. 4,300.00"
        self.assertEqual(find_total(text), 4300.0)

    def test_no_numbers_means_no_total(self) -> None:
        self.assertIsNone(find_total("no amounts here"))

    def test_every_receipt_in_the_sample_folder_is_found(self) -> None:
        receipts = parse_receipts(RECEIPTS)
        self.assertEqual(len(receipts), 5)


@unittest.skipUnless(has_pdftotext, "pdftotext is not installed")
class PdfReceiptTests(unittest.TestCase):
    def test_a_pdf_receipt_is_read_through_pdftotext(self) -> None:
        receipt = parse_receipt(os.path.join(RECEIPTS, "aws_invoice_dec.pdf"))
        self.assertEqual(receipt["total"], 5120.0)
        self.assertEqual(receipt["date"].day, 15)
        self.assertIn("Amazon Web Services", receipt["vendor"])


@unittest.skipUnless(has_tesseract, "tesseract is not installed")
class ImageReceiptTests(unittest.TestCase):
    def test_a_photographed_receipt_is_read_through_tesseract(self) -> None:
        receipt = parse_receipt(os.path.join(RECEIPTS, "courier_slip_15dec.png"))
        self.assertEqual(receipt["total"], 4300.0)
        self.assertFalse(receipt["unreadable"])


class MissingToolTests(unittest.TestCase):
    def test_an_image_without_tesseract_is_reported_as_unreadable(self) -> None:
        import expense_digest.parsers.receipts as module

        original = module.have
        module.have = lambda binary: False
        try:
            receipt = parse_receipt(os.path.join(RECEIPTS, "courier_slip_15dec.png"))
            self.assertTrue(receipt["unreadable"])
            self.assertIsNone(receipt["total"])
        finally:
            module.have = original


class MatchingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.transactions = parse_statement(os.path.join(STATEMENTS, "2026-12-icici.csv"))
        self.receipts = [
            receipt for receipt in parse_receipts(RECEIPTS) if not receipt["unreadable"]
        ]

    def test_receipts_are_matched_by_amount_and_date(self) -> None:
        unmatched = match_receipts(self.transactions, self.receipts)
        matched = [row.receipt for row in self.transactions if row.receipt]
        self.assertIn("carton_house_invoice.txt", matched)
        self.assertIn("aws_invoice_dec.pdf", matched)
        self.assertEqual(len(unmatched), 1)
        self.assertIn("third_wave_coffee.txt", unmatched[0])

    def test_a_receipt_with_no_matching_charge_is_left_over(self) -> None:
        receipts = [{"path": "x.txt", "total": 999999.0, "date": None, "vendor": "x", "text": "x"}]
        self.assertEqual(match_receipts(self.transactions, receipts), ["x.txt"])

    def test_receipt_text_of_an_unknown_type_is_empty(self) -> None:
        self.assertEqual(receipt_text("/tmp/not-a-receipt.xyz"), "")


if __name__ == "__main__":
    unittest.main()
