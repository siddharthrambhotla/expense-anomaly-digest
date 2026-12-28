"""Which bank wrote this file?

Detection is by header, not by file name, because people rename downloads. Each
format declares the column names it always has; the file is scored against all of
them and the best match wins. Anything unrecognised falls back to a generic
reader that looks for a date, a description and an amount or a debit and credit
pair, which covers most banks nobody has written a format for yet.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FormatSpec:
    key: str
    label: str
    required_headers: tuple[str, ...]
    date_field: str
    description_field: str
    date_formats: tuple[str, ...]
    amount_field: str = ""
    debit_field: str = ""
    credit_field: str = ""
    currency_field: str = ""
    spend_sign: str = "positive"  # for amount_field: which sign means money out
    skip_rows: int = 0
    header_row_hint: int = 0
    extra_fields: tuple[str, ...] = field(default_factory=tuple)


FORMATS: tuple[FormatSpec, ...] = (
    FormatSpec(
        key="hdfc_in",
        label="HDFC Bank (India)",
        required_headers=("narration", "withdrawal amt", "deposit amt"),
        date_field="date",
        description_field="narration",
        debit_field="withdrawal amt",
        credit_field="deposit amt",
        date_formats=("%d/%m/%Y", "%d-%m-%Y"),
    ),
    FormatSpec(
        key="icici_in",
        label="ICICI Bank (India)",
        required_headers=("transaction remarks", "withdrawal amount", "deposit amount"),
        date_field="transaction date",
        description_field="transaction remarks",
        debit_field="withdrawal amount",
        credit_field="deposit amount",
        date_formats=("%d/%m/%Y", "%d-%m-%Y"),
    ),
    FormatSpec(
        key="axis_in",
        label="Axis Bank (India)",
        required_headers=("tran date", "particulars", "dr", "cr"),
        date_field="tran date",
        description_field="particulars",
        debit_field="dr",
        credit_field="cr",
        date_formats=("%d-%m-%Y", "%d/%m/%Y"),
    ),
    FormatSpec(
        key="chase_us",
        label="Chase (US card)",
        required_headers=("transaction date", "post date", "description", "amount", "type"),
        date_field="transaction date",
        description_field="description",
        amount_field="amount",
        date_formats=("%m/%d/%Y", "%m/%d/%y"),
        spend_sign="negative",
    ),
    FormatSpec(
        key="monzo_uk",
        label="Monzo (UK)",
        required_headers=("date", "name", "money out", "money in"),
        date_field="date",
        description_field="name",
        debit_field="money out",
        credit_field="money in",
        currency_field="currency",
        date_formats=("%d/%m/%Y", "%Y-%m-%d"),
    ),
)


def normalise_header(cell: str) -> str:
    """'Withdrawal Amount (INR )' -> 'withdrawal amount'."""
    text = cell.strip().lower()
    text = text.replace("(inr)", "").replace("(inr )", "")
    text = text.replace("amt.", "amt").replace(".", " ")
    text = text.replace("(", " ").replace(")", " ")
    return " ".join(text.split())


def header_index(header: list[str]) -> dict[str, int]:
    return {normalise_header(cell): index for index, cell in enumerate(header)}


def detect_format(rows: list[list[str]], max_scan: int = 12) -> tuple[FormatSpec | None, int, dict[str, int]]:
    """Return the best format, the header row index and the column map."""
    best: tuple[int, FormatSpec | None, int, dict[str, int]] = (0, None, 0, {})
    for index, row in enumerate(rows[:max_scan]):
        columns = header_index(row)
        if not columns:
            continue
        for spec in FORMATS:
            score = sum(1 for header in spec.required_headers if header in columns)
            if score == len(spec.required_headers) and score > best[0]:
                best = (score, spec, index, columns)
    if best[1] is not None:
        return best[1], best[2], best[3]
    return None, 0, {}


def generic_columns(header: list[str]) -> dict[str, int] | None:
    """Fallback: any header with a date, a description and an amount."""
    columns = header_index(header)
    date_key = next((key for key in columns if "date" in key), None)
    description_key = next(
        (
            key
            for key in columns
            if key in {"description", "details", "narration", "particulars", "memo", "merchant", "reference"}
        ),
        None,
    )
    amount_key = next((key for key in columns if key in {"amount", "value", "transaction amount"}), None)
    debit_key = next((key for key in columns if key in {"debit", "withdrawal", "paid out", "dr"}), None)
    credit_key = next((key for key in columns if key in {"credit", "deposit", "paid in", "cr"}), None)

    if not date_key or not description_key:
        return None
    if not amount_key and not (debit_key and credit_key):
        return None
    found = {"date": columns[date_key], "description": columns[description_key]}
    if amount_key:
        found["amount"] = columns[amount_key]
    if debit_key:
        found["debit"] = columns[debit_key]
    if credit_key:
        found["credit"] = columns[credit_key]
    return found
