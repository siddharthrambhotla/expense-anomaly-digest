"""The anomaly checks, including the cases that must not fire."""
from __future__ import annotations

import unittest
from datetime import date

from expense_digest.anomalies import (
    baseline_span_days,
    find_category_spikes,
    find_duplicates,
    find_large_charges,
    find_new_merchants,
    run_checks,
    split_periods,
)
from expense_digest.categorize import Rules
from expense_digest.models import Transaction

RULES = Rules.load()


def tx(day: int, description: str, amount: float, month: int = 12) -> Transaction:
    transaction = Transaction(date=date(2026, month, day), description=description, amount=amount)
    transaction.category = RULES.categorise(description)[0]
    return transaction


class DuplicateTests(unittest.TestCase):
    def test_the_same_charge_twice_in_a_week_is_flagged(self) -> None:
        rows = [tx(15, "META ADS 8821", 4200.0), tx(16, "META ADS 8821", 4200.0)]
        findings = find_duplicates(rows)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "alert")

    def test_a_monthly_subscription_is_not_a_duplicate(self) -> None:
        rows = [tx(1, "SHOPIFY SUBSCRIPTION", 2999.0), tx(28, "SHOPIFY SUBSCRIPTION", 2999.0)]
        self.assertEqual(find_duplicates(rows), [])

    def test_a_different_amount_is_not_a_duplicate(self) -> None:
        rows = [tx(15, "META ADS", 4200.0), tx(16, "META ADS", 4100.0)]
        self.assertEqual(find_duplicates(rows), [])

    def test_income_is_ignored(self) -> None:
        rows = [tx(15, "SHOPIFY PAYOUT", -5000.0), tx(16, "SHOPIFY PAYOUT", -5000.0)]
        self.assertEqual(find_duplicates(rows), [])


class SpikeTests(unittest.TestCase):
    def test_a_category_far_above_its_run_rate_is_flagged(self) -> None:
        current = [tx(17, "CARTON HOUSE WHOLESALE", 12500.0)]
        baseline = [tx(10, "PACKAGING SUPPLIER", 3200.0)]
        findings = find_category_spikes(current, baseline, period_days=7, baseline_days=43)
        self.assertEqual(len(findings), 1)
        self.assertIn("Inventory", findings[0].title)

    def test_a_normal_week_is_not_flagged(self) -> None:
        current = [tx(17, "META ADS", 8400.0)]
        baseline = [tx(10, "META ADS", 8000.0) for _ in range(6)]
        self.assertEqual(find_category_spikes(current, baseline, 7, 43), [])

    def test_monthly_bills_never_flag(self) -> None:
        current = [tx(20, "GST PAYMENT", 7100.0)]
        baseline = [tx(20, "GST PAYMENT", 6500.0, month=11)]
        self.assertEqual(find_category_spikes(current, baseline, 7, 30), [])

    def test_small_amounts_never_flag(self) -> None:
        current = [tx(17, "SWIGGY LUNCH", 200.0)]
        baseline = [tx(10, "SWIGGY LUNCH", 10.0)]
        self.assertEqual(find_category_spikes(current, baseline, 7, 30), [])


class NewMerchantTests(unittest.TestCase):
    def test_a_new_payee_above_the_threshold_is_flagged(self) -> None:
        current = [tx(17, "CARTON HOUSE WHOLESALE", 12500.0)]
        baseline = [tx(10, "PACKAGING SUPPLIER", 3200.0)]
        findings = find_new_merchants(current, baseline)
        self.assertEqual(len(findings), 1)
        self.assertIn("carton house", findings[0].title)

    def test_a_small_new_payee_is_not_flagged(self) -> None:
        current = [tx(17, "CORNER SHOP", 90.0)]
        self.assertEqual(find_new_merchants(current, []), [])

    def test_a_known_payee_is_not_flagged(self) -> None:
        current = [tx(17, "SHIPROCKET COURIER", 9000.0)]
        baseline = [tx(3, "SHIPROCKET COURIER", 1000.0)]
        self.assertEqual(find_new_merchants(current, baseline), [])

    def test_a_new_payee_is_reported_once(self) -> None:
        current = [
            tx(17, "CARTON HOUSE WHOLESALE", 9000.0),
            tx(18, "CARTON HOUSE WHOLESALE", 6000.0),
        ]
        self.assertEqual(len(find_new_merchants(current, [])), 1)


class LargeChargeTests(unittest.TestCase):
    def test_a_charge_three_times_the_usual_is_flagged(self) -> None:
        rows = [
            tx(1, "SHIPROCKET COURIER", 1000.0),
            tx(5, "SHIPROCKET COURIER", 1100.0),
            tx(9, "SHIPROCKET COURIER", 1050.0),
            tx(15, "SHIPROCKET COURIER", 6200.0),
        ]
        findings = find_large_charges(rows)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].amount, 6200.0)

    def test_a_merchant_without_history_is_not_flagged(self) -> None:
        self.assertEqual(find_large_charges([tx(1, "ONE OFF", 9000.0)]), [])


class OrderingAndPeriodTests(unittest.TestCase):
    def test_alerts_come_before_notices(self) -> None:
        current = [
            tx(15, "META ADS", 4200.0),
            tx(16, "META ADS", 4200.0),
            tx(17, "CARTON HOUSE WHOLESALE", 12500.0),
        ]
        baseline = [tx(1, "PACKAGING SUPPLIER", 3200.0, month=11)]
        findings = run_checks(current, baseline, 7, 43)
        self.assertEqual(findings[0].severity, "alert")

    def test_periods_split_on_the_latest_date(self) -> None:
        rows = [tx(1, "A", 10.0), tx(10, "A", 10.0), tx(20, "A", 10.0)]
        current, baseline = split_periods(rows, days=7)
        self.assertEqual([row.date.day for row in current], [20])
        self.assertEqual(len(baseline), 2)

    def test_baseline_span_is_measured_in_days(self) -> None:
        rows = [
            Transaction(date=date(2026, 11, 1), description="A", amount=1.0),
            Transaction(date=date(2026, 11, 11), description="A", amount=1.0),
        ]
        self.assertEqual(baseline_span_days(rows), 11)
        self.assertEqual(baseline_span_days([]), 0)


if __name__ == "__main__":
    unittest.main()
