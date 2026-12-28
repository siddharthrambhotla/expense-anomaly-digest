"""Reading the inputs: bank and card exports, and receipt PDFs.

Every real bank exports a slightly different CSV. Rather than ask the owner to
reformat anything, the parser looks at the header row and maps whatever it finds
onto three ideas: a date, a description and a signed amount (positive = money
out, negative = money in).
"""
from __future__ import annotations

import csv
import io
import os
import re
import subprocess
from datetime import date, datetime

from .models import Transaction

DATE_FIELDS = ("date", "txn date", "transaction date", "value date", "posted", "posting date")
DESC_FIELDS = ("description", "narration", "details", "particulars", "merchant", "memo", "reference")
AMOUNT_FIELDS = ("amount", "txn amount", "transaction amount", "value")
DEBIT_FIELDS = ("debit", "withdrawal", "withdrawals", "dr", "paid out")
CREDIT_FIELDS = ("credit", "deposit", "deposits", "cr", "paid in")
CURRENCY_FIELDS = ("currency", "ccy")

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%m/%d/%Y", "%d %b %Y", "%d-%b-%Y", "%Y/%m/%d")


def parse_amount(raw: str) -> float | None:
    """'Rs. 1,240.50 Dr' -> 1240.5, '1,000.00 Cr' -> -1000.0, '' -> None.

    Bank exports mix currency words, thousands separators and Dr/Cr suffixes in
    the same column, so the number is pulled out first and the sign is decided
    afterwards.
    """
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None

    negative = text.startswith("(") and text.endswith(")")
    if text.lower().endswith("cr"):
        negative = True

    match = re.search(r"[-+]?\d[\d,]*(?:\.\d{1,2})?", text)
    if match is None:
        return None
    try:
        value = float(match.group(0).replace(",", ""))
    except ValueError:
        return None
    if negative:
        value = -abs(value)
    return value


def parse_date(raw: str) -> date | None:
    text = (raw or "").strip()
    if not text:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def detect_columns(header: list[str]) -> dict[str, int]:
    """Map a bank's header row onto date / description / amount (or debit+credit)."""
    columns: dict[str, int] = {}
    lowered = [cell.strip().lower() for cell in header]
    for index, name in enumerate(lowered):
        if "date" not in columns and name in DATE_FIELDS:
            columns["date"] = index
        elif "description" not in columns and name in DESC_FIELDS:
            columns["description"] = index
        elif "amount" not in columns and name in AMOUNT_FIELDS:
            columns["amount"] = index
        elif "debit" not in columns and name in DEBIT_FIELDS:
            columns["debit"] = index
        elif "credit" not in columns and name in CREDIT_FIELDS:
            columns["credit"] = index
        elif "currency" not in columns and name in CURRENCY_FIELDS:
            columns["currency"] = index
    if "date" not in columns or "description" not in columns:
        raise ValueError(f"could not find a date and a description column in {header}")
    if "amount" not in columns and not ("debit" in columns and "credit" in columns):
        raise ValueError(f"could not find an amount (or debit and credit) column in {header}")
    return columns


def parse_statement(path: str, account: str = "") -> list[Transaction]:
    """Read one CSV export into transactions."""
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    if not rows:
        return []

    header_index = 0
    for index, row in enumerate(rows[:10]):
        try:
            columns = detect_columns(row)
            header_index = index
            break
        except ValueError:
            continue
    else:
        raise ValueError(f"{path}: no recognisable header row in the first 10 lines")

    account = account or os.path.splitext(os.path.basename(path))[0]
    transactions: list[Transaction] = []
    for row in rows[header_index + 1:]:
        if not any(cell.strip() for cell in row):
            continue
        try:
            when = parse_date(row[columns["date"]])
        except IndexError:
            continue
        if when is None:
            continue
        description = row[columns["description"]].strip() if len(row) > columns["description"] else ""

        if "amount" in columns:
            amount = parse_amount(row[columns["amount"]]) if len(row) > columns["amount"] else None
        else:
            debit = parse_amount(row[columns["debit"]]) if len(row) > columns["debit"] else None
            credit = parse_amount(row[columns["credit"]]) if len(row) > columns["credit"] else None
            amount = (abs(debit) if debit else 0.0) - (abs(credit) if credit else 0.0)
            amount = amount or None
        if amount is None or amount == 0:
            continue

        currency = "INR"
        if "currency" in columns and len(row) > columns["currency"]:
            currency = row[columns["currency"]].strip() or "INR"

        transactions.append(
            Transaction(
                date=when,
                description=description,
                amount=amount,
                account=account,
                currency=currency,
                source=os.path.basename(path),
            )
        )
    return transactions


def parse_statements(directory: str) -> list[Transaction]:
    """Read every .csv in a folder."""
    transactions: list[Transaction] = []
    for name in sorted(os.listdir(directory)):
        if name.lower().endswith(".csv"):
            transactions.extend(parse_statement(os.path.join(directory, name)))
    return sorted(transactions, key=lambda item: item.date)


# ----------------------------------------------------------------- receipts
TOTAL_PATTERNS = (
    re.compile(r"(?:grand\s+total|total\s+amount|amount\s+due|total)[:\s]+(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d{1,2})?)", re.I),
    re.compile(r"(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d{1,2})?)\s*$", re.I | re.M),
)
DATE_PATTERN = re.compile(r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+\w{3}\s+\d{4})")


def receipt_text(path: str) -> str:
    """Text of a receipt: plain text as is, PDFs through pdftotext."""
    if path.lower().endswith(".txt"):
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    if path.lower().endswith(".pdf"):
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", path, "-"],
                capture_output=True,
                check=True,
                timeout=30,
            )
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return ""
        return result.stdout.decode("utf-8", "replace")
    return ""


def parse_receipt(path: str) -> dict:
    """Pull a total, a date and a vendor guess out of one receipt."""
    text = receipt_text(path)
    total = None
    for pattern in TOTAL_PATTERNS:
        match = pattern.search(text)
        if match:
            total = parse_amount(match.group(1))
            if total:
                break
    when = None
    match = DATE_PATTERN.search(text)
    if match:
        when = parse_date(match.group(1))
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    vendor = lines[0][:60] if lines else os.path.basename(path)
    return {
        "path": path,
        "total": total,
        "date": when,
        "vendor": vendor,
        "text": text,
    }


def parse_receipts(directory: str) -> list[dict]:
    receipts: list[dict] = []
    if not os.path.isdir(directory):
        return receipts
    for name in sorted(os.listdir(directory)):
        path = os.path.join(directory, name)
        if os.path.isfile(path) and name.lower().endswith((".pdf", ".txt")):
            receipt = parse_receipt(path)
            if receipt["total"] or receipt["text"]:
                receipts.append(receipt)
    return receipts


def match_receipts(
    transactions: list[Transaction], receipts: list[dict], tolerance_days: int = 3
) -> list[str]:
    """Attach receipts to transactions by amount and date. Returns unmatched paths."""
    unmatched: list[str] = []
    for receipt in receipts:
        total = receipt.get("total")
        when = receipt.get("date")
        match = None
        if total:
            candidates = [
                item
                for item in transactions
                if item.is_spend and abs(item.amount - total) < 0.01
            ]
            if when and candidates:
                candidates.sort(key=lambda item: abs((item.date - when).days))
                if abs((candidates[0].date - when).days) <= tolerance_days:
                    match = candidates[0]
            elif candidates:
                match = candidates[0]
        if match is not None and not match.receipt:
            match.receipt = os.path.basename(receipt["path"])
        else:
            unmatched.append(receipt["path"])
    return unmatched
