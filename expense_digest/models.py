"""Transaction and finding types shared by the parser, the rules and the digest."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class Transaction:
    date: date
    description: str
    amount: float  # positive = money out, negative = money in (refunds)
    account: str = ""
    category: str = "Uncategorised"
    currency: str = "INR"
    source: str = ""
    receipt: str = ""

    @property
    def merchant(self) -> str:
        return normalise_merchant(self.description)

    @property
    def is_spend(self) -> bool:
        return self.amount > 0


@dataclass
class Finding:
    kind: str  # duplicate, spike, new_merchant, large_charge, refund_gap
    title: str
    detail: str
    amount: float
    severity: str = "notice"  # notice, warn, alert
    transactions: list[Transaction] = field(default_factory=list)


@dataclass
class Digest:
    period_start: date
    period_end: date
    total_spend: float
    total_income: float
    by_category: dict[str, float]
    top_merchants: list[tuple[str, float]]
    findings: list[Finding]
    transactions: list[Transaction]
    unmatched_receipts: list[str] = field(default_factory=list)
    unreadable_receipts: list[str] = field(default_factory=list)

    @property
    def net(self) -> float:
        return self.total_income - self.total_spend


def normalise_merchant(description: str) -> str:
    """Turn 'UPI/DR/4123/SWIGGY BANGALORE' into 'swiggy'."""
    text = description.lower()
    for separator in ("/", "|", "*", "#", "-", ":"):
        text = text.replace(separator, " ")
    drop = {
        "upi", "dr", "cr", "pos", "neft", "imps", "ach", "card", "payment",
        "to", "from", "ref", "txn", "the", "ltd", "pvt", "limited", "india",
        "bangalore", "bengaluru", "mumbai", "delhi", "online",
    }
    words = [word for word in text.split() if word and not word.isdigit() and word not in drop]
    return " ".join(words[:2]) if words else description.lower().strip()
