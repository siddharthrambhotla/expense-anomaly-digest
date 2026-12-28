"""Receipts: text files, PDFs, and photographs of receipts.

PDFs go through `pdftotext`. Photographs and scans go through `tesseract` when it
is installed. When neither tool is there, the receipt is reported as unreadable
instead of being silently dropped, because a missing receipt is the sort of thing
an accountant asks about later.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess

from ..models import Transaction
from .amounts import parse_amount, parse_date

TOTAL_PATTERNS = (
    re.compile(
        r"(?:grand\s+total|total\s+amount|amount\s+due|total)[:\s]+(?:rs\.?|inr|usd|gbp|£|\$|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
        re.I,
    ),
    re.compile(r"(?:rs\.?|inr|usd|gbp|£|\$|₹)\s*([\d,]+(?:\.\d{1,2})?)\s*$", re.I | re.M),
)
DATE_PATTERN = re.compile(
    r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+\w{3,9}\s+\d{4})"
)
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".heic")
TEXT_SUFFIXES = (".txt",)


def have(binary: str) -> bool:
    return shutil.which(binary) is not None


def receipt_text(path: str) -> str:
    """Text of a receipt, or an empty string when it cannot be read here."""
    lowered = path.lower()
    if lowered.endswith(TEXT_SUFFIXES):
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    if lowered.endswith(".pdf"):
        if not have("pdftotext"):
            return ""
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", path, "-"], capture_output=True, check=True, timeout=30
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return ""
        return result.stdout.decode("utf-8", "replace")
    if lowered.endswith(IMAGE_SUFFIXES):
        if not have("tesseract"):
            return ""
        try:
            result = subprocess.run(
                ["tesseract", path, "stdout"], capture_output=True, check=True, timeout=60
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return ""
        return result.stdout.decode("utf-8", "replace")
    return ""


def find_total(text: str) -> float | None:
    """The total on a receipt.

    Layout matters here: an OCR pass over a two column receipt reads the labels
    in one block and the amounts in another, so "Total" can end up next to the
    first amount rather than its own. The largest candidate wins, because a
    receipt's total is always the biggest number on it.
    """
    candidates: list[float] = []
    for pattern in TOTAL_PATTERNS:
        for match in pattern.finditer(text):
            value = parse_amount(match.group(1))
            if value:
                candidates.append(value)
    if not candidates:
        return None
    return max(candidates)


def parse_receipt(path: str) -> dict:
    """Pull a total, a date and a vendor guess out of one receipt."""
    text = receipt_text(path)
    total = find_total(text)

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
        "unreadable": not text.strip(),
    }


def parse_receipts(directory: str) -> list[dict]:
    receipts: list[dict] = []
    if not os.path.isdir(directory):
        return receipts
    for name in sorted(os.listdir(directory)):
        path = os.path.join(directory, name)
        if os.path.isfile(path) and name.lower().endswith(
            TEXT_SUFFIXES + (".pdf",) + IMAGE_SUFFIXES
        ):
            receipts.append(parse_receipt(path))
    return receipts


def match_receipts(
    transactions: list[Transaction], receipts: list[dict], tolerance_days: int = 3
) -> list[str]:
    """Attach receipts to statement lines by amount, then by nearest date."""
    unmatched: list[str] = []
    for receipt in receipts:
        total = receipt.get("total")
        when = receipt.get("date")
        match = None
        if total:
            candidates = [
                item for item in transactions if item.is_spend and abs(item.amount - total) < 0.01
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
