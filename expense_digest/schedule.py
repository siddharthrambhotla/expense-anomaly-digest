"""Running the digest every week without anyone remembering to.

Two ways, and both are in the box: run the scheduler process, which sleeps until
the next Monday morning and then sends, or leave it to cron and call `run` from a
crontab line. The scheduler is here so a container can do it on its own.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Callable

WEEKDAYS = {
    "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6,
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}


def next_run(now: datetime, weekday: str = "mon", at: str = "08:00") -> datetime:
    """The next time the digest should go out, strictly after now."""
    key = weekday.strip().lower()
    if key not in WEEKDAYS:
        raise ValueError(f"unknown weekday {weekday!r}")
    hour, minute = (int(part) for part in at.split(":"))

    days_ahead = (WEEKDAYS[key] - now.weekday()) % 7
    candidate = (now + timedelta(days=days_ahead)).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    if candidate <= now:
        candidate = candidate + timedelta(days=7)
    return candidate


def run_forever(
    job: Callable[[], None],
    weekday: str = "mon",
    at: str = "08:00",
    clock: Callable[[], datetime] = datetime.now,
    sleep: Callable[[float], None] = time.sleep,
    max_runs: int | None = None,
) -> list[datetime]:
    """Sleep until the next slot, run the job, repeat. Returns the run times."""
    runs: list[datetime] = []
    while max_runs is None or len(runs) < max_runs:
        now = clock()
        when = next_run(now, weekday, at)
        sleep(max(0.0, (when - now).total_seconds()))
        job()
        runs.append(when)
    return runs
