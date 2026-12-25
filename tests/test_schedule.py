"""Tests of working out the coming pickups from the rules of Vivab."""

from __future__ import annotations

from datetime import date

import pytest

from custom_components.vivab_waste_pickups.schedule import (
    Rule,
    forecast,
    parse_next,
    parse_rule,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2027-01-08", (date(2027, 1, 8), date(2027, 1, 9), None)),
        ("2027-01-08 00:00:00", (date(2027, 1, 8), date(2027, 1, 9), None)),
        ("v39 Sep 2027", (date(2027, 9, 27), date(2027, 10, 4), "v. 39 2027")),
        ("v18 Maj 2027", (date(2027, 5, 3), date(2027, 5, 10), "v. 18 2027")),
        ("v42 Okt 2027", (date(2027, 10, 18), date(2027, 10, 25), "v. 42 2027")),
        # The week belongs to another year than the month
        ("v1 Dec 2025", (date(2025, 12, 29), date(2026, 1, 5), "v. 1 2026")),
        ("v53 Jan 2027", (date(2026, 12, 28), date(2027, 1, 4), "v. 53 2026")),
        ("Jun 2027", (date(2027, 6, 1), date(2027, 7, 1), None)),
        ("Dec 2027", (date(2027, 12, 1), date(2028, 1, 1), None)),
        # Without a date
        ("0001-01-01 00:00:00", None),
        ("2027-13-45", None),
        ("v60 Sep 2027", None),
        ("v3 Foo 2027", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_next(text: str | None, expected: object) -> None:
    """The next pickup is a day, a week or a month."""
    assert parse_next(text) == expected


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        ("Torsdag udda vecka ", Rule((3,), 2, 1)),
        ("Fredag jämn vecka ", Rule((4,), 2, 0)),
        ("Onsdag varje vecka ", Rule((2,))),
        ("Måndag och torsdag varje vecka", Rule((0, 3))),
        ("Torsdag var 4:e vecka startvecka 2 ", Rule((3,), 4, 2)),
        ("Torsdag var 4:e vecka startvecka 4 ", Rule((3,), 4, 0)),
        ("Torsdag udda vecka v15-v39", Rule((3,), 2, 1, 15, 39)),
        ("Fredag var 4:e vecka startvecka 3 sommar", Rule((4,), 4, 3, 14, 39)),
        ("Trädgårdsavfall 18ggr/år", Rule((2,), 2, 0, 11, 46)),
        ("Torsdag var 3:e vecka startvecka 2", None),
        ("Torsdag var 0:e vecka startvecka 2", None),
        ("Torsdag", None),
        ("Vecka 39", None),
        (".", None),
        (None, None),
    ],
)
def test_parse_rule(text: str | None, rule: Rule | None) -> None:
    """The rules Vivab writes are understood, others are left alone."""
    assert parse_rule(text, date(2027, 3, 24)) == rule


@pytest.mark.parametrize(
    ("text", "following"),
    [
        # What Vivab lists as the next pickup for each rule, in December 2026
        ("Fredag udda vecka ", "2027-01-08"),
        ("Måndag jämn vecka ", "2027-01-11"),
        ("Torsdag udda vecka v15-v39", "2027-04-15"),
        ("Torsdag jämn vecka v14-v38", "2027-04-08"),
        ("Måndag var 4:e vecka startvecka 1 ", "2027-01-04"),
        ("Måndag var 4:e vecka startvecka 2 ", "2027-01-11"),
        ("Onsdag var 4:e vecka startvecka 3 ", "2027-01-20"),
        ("Måndag var 4:e vecka startvecka 4 ", "2027-01-25"),
        ("Torsdag var 4:e vecka startvecka 3 sommar", "2027-04-15"),
    ],
)
def test_the_rules_give_what_vivab_lists(text: str, following: str) -> None:
    """No bin is emptied in week 53, and the odd weeks go on in week 1."""
    day = date.fromisoformat(following)
    rule = parse_rule(text, day)
    assert rule is not None
    # The day after the pickups that were moved to 26 December
    assert rule.days(date(2026, 12, 27), day)[0] == day


def test_forecast_after_a_moved_pickup() -> None:
    """Moved from Christmas Eve to the day before: the next is an ordinary one."""
    days = forecast("Torsdag jämn vecka ", date(2026, 12, 23))
    assert [day.isoformat() for day in days[:3]] == [
        "2027-01-14",
        "2027-01-28",
        "2027-02-11",
    ]
    assert days[-1] <= date(2027, 12, 22)
    # Moved to a day later
    assert forecast("Fredag jämn vecka ", date(2026, 12, 26))[0] == date(2027, 1, 15)


def test_forecast_keeps_to_the_season() -> None:
    """Garden waste is collected 18 times a year, until week 46."""
    for first in (date(2027, 3, 24), date(2027, 3, 19)):
        days = forecast("Trädgårdsavfall 18ggr/år", first)
        in_season = [day for day in days if day.year == 2027]
        assert len(in_season) == 17
        assert in_season[-1].isocalendar().week in (45, 46)


def test_forecast_of_several_days_a_week() -> None:
    """The second day of the week follows, also when the first one is moved."""
    days = forecast("Måndag och torsdag varje vecka", date(2027, 1, 11))
    assert days[:3] == [date(2027, 1, 14), date(2027, 1, 18), date(2027, 1, 21)]


def test_no_forecast_when_the_rule_does_not_fit() -> None:
    """A date far from every ordinary day says that the rule is out of date."""
    assert forecast("Torsdag jämn vecka ", date(2027, 1, 7)) == []
    assert forecast(None, date(2027, 1, 7)) == []
