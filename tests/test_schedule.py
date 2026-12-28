"""The weekly scheduler, tested with a fake clock so it never actually sleeps."""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta

from expense_digest.schedule import next_run, run_forever


class NextRunTests(unittest.TestCase):
    def test_later_the_same_day(self) -> None:
        # Monday 28 December 2026, 06:00
        now = datetime(2026, 12, 28, 6, 0)
        self.assertEqual(next_run(now, "mon", "08:00"), datetime(2026, 12, 28, 8, 0))

    def test_the_same_time_today_is_already_gone(self) -> None:
        now = datetime(2026, 12, 28, 8, 0)
        self.assertEqual(next_run(now, "mon", "08:00"), datetime(2027, 1, 4, 8, 0))

    def test_a_later_weekday_in_the_same_week(self) -> None:
        now = datetime(2026, 12, 28, 6, 0)  # Monday
        self.assertEqual(next_run(now, "fri", "08:00"), datetime(2027, 1, 1, 8, 0))

    def test_full_weekday_names_work(self) -> None:
        now = datetime(2026, 12, 28, 6, 0)
        self.assertEqual(next_run(now, "Monday", "09:30"), datetime(2026, 12, 28, 9, 30))

    def test_an_unknown_weekday_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            next_run(datetime(2026, 12, 28), "someday", "08:00")


class RunForeverTests(unittest.TestCase):
    def test_it_sleeps_until_the_slot_then_runs(self) -> None:
        clock_value = [datetime(2026, 12, 28, 6, 0)]
        sleeps: list[float] = []
        runs: list[str] = []

        def clock() -> datetime:
            return clock_value[0]

        def sleep(seconds: float) -> None:
            sleeps.append(seconds)
            clock_value[0] = clock_value[0] + timedelta(seconds=seconds)

        def job() -> None:
            runs.append(clock_value[0].isoformat())

        result = run_forever(job, "mon", "08:00", clock=clock, sleep=sleep, max_runs=2)
        self.assertEqual(len(runs), 2)
        self.assertEqual(sleeps[0], 7200.0)
        self.assertEqual(sleeps[1], 7 * 24 * 3600)
        self.assertEqual(result[0], datetime(2026, 12, 28, 8, 0))


if __name__ == "__main__":
    unittest.main()
