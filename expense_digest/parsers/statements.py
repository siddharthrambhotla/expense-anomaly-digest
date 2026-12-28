"""Turn a CSV export into transactions.

Internal convention: a positive amount is money out, a negative amount is money
in. Every bank disagrees about which sign means what, so each format declares its
own convention and the reader normalises it once, here.
"""
from __future__ import annotations

import csv
import os

from ..models import Transaction
from .amounts import parse_amount, parse_date
from .detect import FORMATS, FormatSpec, detect_format, generic_columns

SKIP_DESCRIPTIONS = {
    "",
    "opening balance",
    "closing balance",
    "statement summary",
    "total",
}


def find_layout(rows: list[list[str]]) -> tuple[FormatSpec | None, int, dict[str, int]]:
    """The first row that looks like a header, and the columns it declares."""
    for index, row in enumerate(rows[:12]):
        spec, _, columns = detect_format([row])
        if spec is not None:
            return spec, index, columns
    for index, row in enumerate(rows[:12]):
        columns = generic_columns(row)
        if columns:
            return None, index, columns
    raise ValueError("no recognisable header row in the first 12 lines")


def parse_statement(path: str, account: str = "") -> list[Transaction]:
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.reader(handle)]
    if not rows:
        return []

    spec, header_row, columns = find_layout(rows)
    account = account or os.path.splitext(os.path.basename(path))[0]
    transactions: list[Transaction] = []

    for row in rows[header_row + 1:]:
        if not any(cell.strip() for cell in row):
            continue
        transaction = _row_to_transaction(row, columns, spec, account, path)
        if transaction is not None:
            transactions.append(transaction)

    return sorted(transactions, key=lambda item: item.date)


def _cell(row: list[str], index: int | None) -> str:
    if index is None or index >= len(row):
        return ""
    return row[index].strip()


def _row_to_transaction(
    row: list[str], columns: dict[str, int], spec: FormatSpec | None, account: str, path: str
) -> Transaction | None:
    if spec is not None:
        date_index = columns.get(spec.date_field)
        description_index = columns.get(spec.description_field)
        amount_index = columns.get(spec.amount_field) if spec.amount_field else None
        debit_index = columns.get(spec.debit_field) if spec.debit_field else None
        credit_index = columns.get(spec.credit_field) if spec.credit_field else None
        currency_index = columns.get(spec.currency_field) if spec.currency_field else None
        date_formats = spec.date_formats
        spend_sign = spec.spend_sign
    else:
        date_index = columns.get("date")
        description_index = columns.get("description")
        amount_index = columns.get("amount")
        debit_index = columns.get("debit")
        credit_index = columns.get("credit")
        currency_index = columns.get("currency")
        date_formats = None
        spend_sign = "positive"

    when = parse_date(_cell(row, date_index), date_formats)
    if when is None:
        return None

    description = _cell(row, description_index)
    if description.strip().lower() in SKIP_DESCRIPTIONS and not any(
        cell.strip() for cell in row[1:]
    ):
        return None

    if amount_index is not None:
        raw = parse_amount(_cell(row, amount_index))
        if raw is None:
            return None
        amount = -raw if spend_sign == "negative" else raw
    else:
        debit = parse_amount(_cell(row, debit_index)) or 0.0
        credit = parse_amount(_cell(row, credit_index)) or 0.0
        amount = abs(debit) - abs(credit)

    if amount == 0:
        return None

    currency = _cell(row, currency_index) or "INR"
    return Transaction(
        date=when,
        description=description,
        amount=round(amount, 2),
        account=account,
        currency=currency,
        source=os.path.basename(path),
    )


def parse_statements(directory: str) -> list[Transaction]:
    transactions: list[Transaction] = []
    if not os.path.isdir(directory):
        return transactions
    for name in sorted(os.listdir(directory)):
        if name.lower().endswith(".csv"):
            transactions.extend(parse_statement(os.path.join(directory, name)))
    return sorted(transactions, key=lambda item: item.date)


def describe_formats() -> list[dict]:
    return [{"key": spec.key, "label": spec.label} for spec in FORMATS]
