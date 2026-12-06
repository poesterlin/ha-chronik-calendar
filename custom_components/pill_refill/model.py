"""Pure stock arithmetic: no Home Assistant imports, easy to test."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .const import MAX_REMINDER_DAYS, PATTERN_CUSTOM, PATTERNS

SECONDS_PER_DAY = 86400


def doses_per_day(
    pattern: str, custom_doses: float | None = None, custom_every_days: float | None = None
) -> float:
    """Return how many doses are taken per day on average for a pattern."""
    if pattern == PATTERN_CUSTOM:
        if not custom_doses or not custom_every_days:
            raise ValueError("custom pattern needs doses and a period")
        return float(custom_doses) / float(custom_every_days)
    try:
        return PATTERNS[pattern]
    except KeyError as err:
        raise ValueError(f"unknown pattern {pattern!r}") from err


def parse_reminder_days(value: str | list[int] | tuple[int, ...]) -> list[int]:
    """Parse "14, 7, 3, 1" into a sorted, de-duplicated list, largest first."""
    if isinstance(value, str):
        parts = [p for p in value.replace(";", ",").replace(" ", ",").split(",") if p]
    else:
        parts = list(value)
    if not parts:
        raise ValueError("at least one reminder day is required")
    days: set[int] = set()
    for part in parts:
        day = int(part)
        if not 0 <= day <= MAX_REMINDER_DAYS:
            raise ValueError(f"reminder day {day} out of range")
        days.add(day)
    return sorted(days, reverse=True)


@dataclass(frozen=True)
class Stock:
    """Pills on hand at a point in time (the anchor)."""

    pills: float
    anchor: datetime

    def remaining(self, pills_per_day: float, now: datetime) -> float:
        """Pills left at ``now``, assuming intake spread evenly over time."""
        elapsed_days = max(0.0, (now - self.anchor).total_seconds() / SECONDS_PER_DAY)
        return max(0.0, self.pills - pills_per_day * elapsed_days)

    def run_out_at(self, pills_per_day: float) -> datetime:
        """When the last pill is used up."""
        return self.anchor + timedelta(days=self.pills / pills_per_day)


def reminder_dates(run_out: date, reminder_days: list[int]) -> list[tuple[date, int]]:
    """Dates on which to remind, paired with the days left on that date."""
    return [(run_out - timedelta(days=d), d) for d in sorted(reminder_days, reverse=True)]


def reorder_date(run_out: date, reminder_days: list[int]) -> date:
    """The first reminder date: when it is time to order."""
    return run_out - timedelta(days=max(reminder_days))


def is_reminder_day(
    today: date, run_out: date, reminder_days: list[int], reminded_this_cycle: bool = True
) -> bool:
    """Remind on each configured day, and every day once inside the last one.

    The first reminder of a stock cycle is sent on any day inside the reminder
    window, so a stock entered late or a missed reorder day still triggers it.
    """
    days_left = (run_out - today).days
    if not reminded_this_cycle and days_left <= max(reminder_days):
        return True
    return days_left in reminder_days or days_left <= min(reminder_days)
