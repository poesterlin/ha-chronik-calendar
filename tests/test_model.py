"""Tests for the pure stock arithmetic."""

from datetime import UTC, date, datetime, timedelta

import pytest

from custom_components.pill_refill.model import (
    Stock,
    doses_per_day,
    is_reminder_day,
    parse_reminder_days,
    reminder_dates,
    reorder_date,
)


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("once_daily", 1),
        ("twice_daily", 2),
        ("three_times_daily", 3),
        ("four_times_daily", 4),
        ("every_other_day", 0.5),
        ("weekly", 1 / 7),
    ],
)
def test_patterns(pattern: str, expected: float) -> None:
    assert doses_per_day(pattern) == pytest.approx(expected)


def test_custom_pattern() -> None:
    assert doses_per_day("custom", 3, 2) == pytest.approx(1.5)
    with pytest.raises(ValueError):
        doses_per_day("custom")
    with pytest.raises(ValueError):
        doses_per_day("nope")


def test_parse_reminder_days() -> None:
    assert parse_reminder_days("1, 14,7 ;3 3") == [14, 7, 3, 1]
    assert parse_reminder_days([0]) == [0]
    for bad in ("", "x", "-1", "500"):
        with pytest.raises(ValueError):
            parse_reminder_days(bad)


def test_stock_100_pills_twice_daily() -> None:
    start = datetime(2026, 12, 6, 9, tzinfo=UTC)
    stock = Stock(100, start)
    assert stock.run_out_at(2) == start + timedelta(days=50)
    assert stock.remaining(2, start + timedelta(days=10)) == pytest.approx(80)
    assert stock.remaining(2, start + timedelta(days=60)) == 0
    assert stock.remaining(2, start - timedelta(days=1)) == 100


def test_reminder_days() -> None:
    out = date(2027, 3, 16)
    days = [14, 7, 3, 1]
    assert reorder_date(out, days) == date(2027, 3, 2)
    assert [d for d, _ in reminder_dates(out, days)] == [
        date(2027, 3, 2), date(2027, 3, 9), date(2027, 3, 13), date(2027, 3, 15)
    ]
    assert is_reminder_day(date(2027, 3, 2), out, days)
    assert not is_reminder_day(date(2027, 3, 3), out, days)
    # Inside the last reminder day: every day, also after running out.
    assert is_reminder_day(date(2027, 3, 16), out, days)
    assert is_reminder_day(date(2027, 3, 20), out, days)


def test_first_reminder_of_cycle_catches_up() -> None:
    out = date(2027, 3, 16)
    days = [14, 7, 3, 1]
    today = date(2027, 3, 6)  # 10 days left, not a configured day
    assert not is_reminder_day(today, out, days)
    assert is_reminder_day(today, out, days, reminded_this_cycle=False)
    assert not is_reminder_day(date(2027, 3, 1), out, days, reminded_this_cycle=False)
