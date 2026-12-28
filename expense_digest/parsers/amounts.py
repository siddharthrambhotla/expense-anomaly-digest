"""Amounts and dates, which every bank writes differently.

Banks mix currency words, thousands separators, Dr and Cr suffixes, and dates in
at least six orders. Both parsers pull the value out first and decide what it
means afterwards, and both return None rather than guessing.
"""
from __future__ import annotations

import re
from datetime import date, datetime

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%m/%d/%Y",
    "%d %b %Y",
    "%d-%b-%Y",
    "%d %B %Y",
    "%Y/%m/%d",
    "%b %d, %Y",
)


def parse_amount(raw: object) -> float | None:
    """'Rs. 1,240.50 Dr' -> 1240.5, '1,000.00 Cr' -> -1000.0, '' -> None."""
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


def parse_date(raw: object, formats: tuple[str, ...] | list[str] | None = None) -> date | None:
    text = str(raw or "").strip()
    if not text:
        return None
    for fmt in formats or DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None
