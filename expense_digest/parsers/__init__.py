"""Reading statements and receipts.

Bank exports are the messy part of this job, so the parsing is split in three:
amounts and dates, format detection, and the statement reader that uses a
detected format. Receipts get their own module because PDFs and images fail in
different ways.
"""
from __future__ import annotations

from .amounts import parse_amount, parse_date
from .detect import FORMATS, FormatSpec, detect_format
from .receipts import match_receipts, parse_receipt, parse_receipts, receipt_text
from .statements import parse_statement, parse_statements

__all__ = [
    "FORMATS",
    "FormatSpec",
    "detect_format",
    "parse_amount",
    "parse_date",
    "parse_statement",
    "parse_statements",
    "parse_receipt",
    "parse_receipts",
    "receipt_text",
    "match_receipts",
]
