"""The checks that make the digest worth reading.

Four things a small business owner cannot spot by scrolling a statement:

1. Duplicate charges: the same merchant billing the same amount twice in a
   short window, which is usually a double submit rather than a second purchase.
2. A category running hot: this period against the recent average, so a quiet
   creep in ad spend or packaging shows up before the year end.
3. A charge out of character for a merchant: far above what that merchant
   usually bills.
4. A new merchant with real money on it, which is either a legitimate new
   supplier or a card that has been used without permission.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date, timedelta

from .models import Finding, Transaction

DUPLICATE_WINDOW_DAYS = 4
SPIKE_RATIO = 1.6
SPIKE_MIN_AMOUNT = 1500.0
LARGE_MERCHANT_MULTIPLE = 3.0
NEW_MERCHANT_MIN_AMOUNT = 5000.0

# Bills that arrive monthly will always look like a spike in a weekly digest, so
# they are reported in the digest but not flagged as anomalies.
PERIODIC_CATEGORIES = {"Taxes", "Rent & utilities"}


def find_duplicates(transactions: list[Transaction]) -> list[Finding]:
    findings: list[Finding] = []
    buckets: dict[tuple[str, float], list[Transaction]] = defaultdict(list)
    for transaction in transactions:
        if transaction.is_spend:
            buckets[(transaction.merchant, round(transaction.amount, 2))].append(transaction)

    for (merchant, amount), group in buckets.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda item: item.date)
        for index in range(1, len(group)):
            gap = (group[index].date - group[index - 1].date).days
            if gap <= DUPLICATE_WINDOW_DAYS:
                findings.append(
                    Finding(
                        kind="duplicate",
                        title=f"Possible duplicate charge at {merchant or 'unknown merchant'}",
                        detail=(
                            f"{amount:,.2f} charged twice, {gap} day(s) apart "
                            f"({group[index - 1].date:%d %b} and {group[index].date:%d %b})."
                        ),
                        amount=amount,
                        severity="alert",
                        transactions=[group[index - 1], group[index]],
                    )
                )
    return findings


def find_category_spikes(
    current: list[Transaction],
    baseline: list[Transaction],
    period_days: int = 7,
    baseline_days: int = 7,
) -> list[Finding]:
    """Compare this period against the run rate of everything before it.

    The baseline is scaled to the length of the reporting period, so a week is
    compared with what a normal week costs rather than with one arbitrary
    earlier week.
    """
    now = defaultdict(float)
    before = defaultdict(float)
    for transaction in current:
        if transaction.is_spend:
            now[transaction.category] += transaction.amount
    for transaction in baseline:
        if transaction.is_spend:
            before[transaction.category] += transaction.amount

    scale = (period_days / baseline_days) if baseline_days else 1.0
    findings: list[Finding] = []
    for category, total in now.items():
        if category in PERIODIC_CATEGORIES:
            continue
        previous = round(before.get(category, 0.0) * scale, 2)
        if total < SPIKE_MIN_AMOUNT:
            continue
        if previous <= 0:
            findings.append(
                Finding(
                    kind="spike",
                    title=f"{category} spend started this period",
                    detail=f"{total:,.2f} this period, nothing in any earlier statement.",
                    amount=total,
                    severity="notice",
                    transactions=[t for t in current if t.category == category],
                )
            )
            continue
        ratio = total / previous
        if ratio >= SPIKE_RATIO:
            findings.append(
                Finding(
                    kind="spike",
                    title=f"{category} is up {ratio:.1f}x",
                    detail=(
                        f"{total:,.2f} this period against a usual {period_days} days of "
                        f"{previous:,.2f} (+{total - previous:,.2f})."
                    ),
                    amount=total - previous,
                    severity="warn" if ratio >= 2 else "notice",
                    transactions=[t for t in current if t.category == category],
                )
            )
    return findings


def find_large_charges(transactions: list[Transaction]) -> list[Finding]:
    findings: list[Finding] = []
    by_merchant: dict[str, list[float]] = defaultdict(list)
    for transaction in transactions:
        if transaction.is_spend:
            by_merchant[transaction.merchant].append(transaction.amount)

    for transaction in transactions:
        history = by_merchant[transaction.merchant]
        if len(history) < 3 or not transaction.is_spend:
            continue
        typical = statistics.median(history)
        if typical <= 0:
            continue
        if transaction.amount >= typical * LARGE_MERCHANT_MULTIPLE and transaction.amount >= 2000:
            findings.append(
                Finding(
                    kind="large_charge",
                    title=f"Unusually large charge at {transaction.merchant}",
                    detail=(
                        f"{transaction.amount:,.2f} on {transaction.date:%d %b}, where the usual "
                        f"charge is about {typical:,.2f}."
                    ),
                    amount=transaction.amount,
                    severity="warn",
                    transactions=[transaction],
                )
            )
    return findings


def find_new_merchants(
    current: list[Transaction], baseline: list[Transaction]
) -> list[Finding]:
    known = {transaction.merchant for transaction in baseline}
    findings: list[Finding] = []
    seen: set[str] = set()
    for transaction in current:
        if not transaction.is_spend:
            continue
        merchant = transaction.merchant
        if merchant in known or merchant in seen:
            continue
        seen.add(merchant)
        if transaction.amount >= NEW_MERCHANT_MIN_AMOUNT:
            findings.append(
                Finding(
                    kind="new_merchant",
                    title=f"New payee: {merchant}",
                    detail=(
                        f"{transaction.amount:,.2f} on {transaction.date:%d %b}. "
                        "Not in any earlier statement."
                    ),
                    amount=transaction.amount,
                    severity="notice",
                    transactions=[transaction],
                )
            )
    return findings


def run_checks(
    current: list[Transaction],
    baseline: list[Transaction],
    period_days: int = 7,
    baseline_days: int = 7,
) -> list[Finding]:
    findings: list[Finding] = []
    findings.extend(find_duplicates(current))
    findings.extend(find_category_spikes(current, baseline, period_days, baseline_days))
    findings.extend(find_large_charges(current))
    findings.extend(find_new_merchants(current, baseline))
    order = {"alert": 0, "warn": 1, "notice": 2}
    findings.sort(key=lambda item: (order.get(item.severity, 3), -abs(item.amount)))
    return findings


def split_periods(
    transactions: list[Transaction], days: int = 7
) -> tuple[list[Transaction], list[Transaction]]:
    """The latest period, and everything before it as the baseline."""
    if not transactions:
        return [], []
    end = max(transaction.date for transaction in transactions)
    start = end - timedelta(days=days - 1)
    current = [item for item in transactions if start <= item.date <= end]
    baseline = [item for item in transactions if item.date < start]
    return current, baseline


def baseline_span_days(transactions: list[Transaction]) -> int:
    if not transactions:
        return 0
    return max(1, (max(t.date for t in transactions) - min(t.date for t in transactions)).days + 1)
