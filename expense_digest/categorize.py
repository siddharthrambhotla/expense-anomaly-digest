"""Rules that turn a bank line into a category.

A bank description is a mess of reference numbers and city names. Each rule is a
regex over the whole line, checked in order, and the first match wins. A
business can add its own suppliers at the top of RULES without touching code
anywhere else.
"""
from __future__ import annotations

import re

from .models import Transaction

RULES: list[tuple[str, str]] = [
    # money in
    (r"shopify\s*pay|razorpay|stripe\s*payout|payment\s*received|settlement|payout", "Income"),
    # fixed costs
    (r"rent|landlord|lease", "Rent & utilities"),
    (r"electricity|bescom|water\s*bill|gas\s*bill|internet|airtel|jio|broadband", "Rent & utilities"),
    # people
    (r"salary|payroll|wages|contractor|freelanc", "Payroll & contractors"),
    # software
    (r"aws|amazon\s*web|google\s*cloud|digitalocean|vercel|heroku", "Software & subscriptions"),
    (r"shopify|zoho|canva|adobe|notion|slack|figma|openai|anthropic|github", "Software & subscriptions"),
    (r"subscription|annual\s*plan|monthly\s*plan", "Software & subscriptions"),
    # marketing
    (r"meta\s*ads|facebook|instagram|google\s*ads|adwords|linkedin\s*ads", "Marketing & ads"),
    (r"influencer|collab|sponsor", "Marketing & ads"),
    # stock and packaging
    (r"packaging|carton|boxes|label|tape|bubble", "Inventory & supplies"),
    (r"supplier|wholesale|inventory|stock|raw\s*material", "Inventory & supplies"),
    # getting goods to customers
    (r"shiprocket|delhivery|bluedart|dtdc|ecom\s*express|porter|courier|postage", "Shipping & courier"),
    # travel
    (r"indigo|air\s*india|vistara|irctc|makemytrip|oyo|hotel|uber|ola|rapido", "Travel & transport"),
    # food
    (r"swiggy|zomato|cafe|restaurant|coffee|bakery", "Meals"),
    # professional
    (r"chartered|accountant|audit|legal|advocate|consult", "Professional services"),
    (r"gst|tds|income\s*tax|advance\s*tax", "Taxes"),
    # money
    (r"bank\s*charge|annual\s*fee|late\s*fee|interest|penalty|gst\s*on\s*fees", "Fees & charges"),
    (r"atm|cash\s*withdrawal", "Cash"),
    # equipment
    (r"laptop|monitor|printer|camera|equipment|furniture", "Equipment"),
    # refunds
    (r"refund|reversal|chargeback|credit\s*note", "Refunds"),
]


def categorise(transaction: Transaction) -> str:
    line = f"{transaction.description}".lower()
    if transaction.amount < 0 and "refund" in line:
        return "Refunds"
    for pattern, category in RULES:
        if re.search(pattern, line):
            return category
    return "Uncategorised"


def apply_categories(transactions: list[Transaction]) -> list[Transaction]:
    for transaction in transactions:
        if transaction.category in ("", "Uncategorised"):
            transaction.category = categorise(transaction)
    return transactions


def spend_by_category(transactions: list[Transaction]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for transaction in transactions:
        if not transaction.is_spend:
            continue
        totals[transaction.category] = round(
            totals.get(transaction.category, 0.0) + transaction.amount, 2
        )
    return dict(sorted(totals.items(), key=lambda item: item[1], reverse=True))
