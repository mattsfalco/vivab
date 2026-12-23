"""Work out the coming pickups from the way Vivab writes a schedule.

Vivab only tells the next pickup of a container, together with a rule like
"Torsdag udda vecka" (Thursdays in odd weeks). The rule gives the ordinary
days after that. They are preliminary: Vivab moves pickups around holidays,
and only tells the new day when it is the next one.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import re

WEEKDAYS = ("måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag", "söndag")
MONTHS = (
    ("jan",),
    ("feb",),
    ("mar",),
    ("apr",),
    ("maj", "may"),
    ("jun",),
    ("jul",),
    ("aug",),
    ("sep",),
    ("okt", "oct"),
    ("nov",),
    ("dec",),
)

# How far ahead of the next pickup to work out the ordinary days.
FORECAST = timedelta(weeks=52)
# A pickup is moved a day or two at most around a holiday.
MAX_MOVE = timedelta(days=3)

# Subscriptions for the summer are emptied in the weeks 14 to 39, and garden
# waste in the weeks 11 to 46.
SUMMER = (14, 39)
GARDEN = (11, 46)


@dataclass(frozen=True, slots=True)
class Rule:
    """The ordinary days of a container, by ISO week."""

    weekdays: tuple[int, ...]
    # Every week that leaves the remainder after division by the interval.
    interval: int = 1
    remainder: int = 0
    first_week: int = 1
    last_week: int = 53

    def _in_week(self, week: int) -> bool:
        if not self.first_week <= week <= self.last_week:
            return False
        if self.interval == 1:
            return True
        # Week 53 and week 1 are both odd. Vivab leaves week 53 out, so that
        # the weeks after it go on as usual.
        return week != 53 and week % self.interval == self.remainder

    def days(self, start: date, end: date) -> list[date]:
        """Return the ordinary days from start up to and including end."""
        found: list[date] = []
        monday = start - timedelta(days=start.weekday())
        while monday <= end:
            if self._in_week(monday.isocalendar().week):
                days = (monday + timedelta(days=day) for day in self.weekdays)
                found.extend(day for day in days if start <= day <= end)
            monday += timedelta(weeks=1)
        return found


def parse_rule(frequency: str | None, next_pickup: date) -> Rule | None:
    """Return the rule in a text like "Torsdag var 4:e vecka startvecka 2".

    None means that Vivab gave no rule, or one that isn't known here.
    """
    text = re.sub(r"\s+", " ", frequency or "").strip().casefold()
    if text.startswith("trädgård"):
        # "Trädgårdsavfall 18ggr/år" leaves the day out: it is every other
        # week, on the same day and in the same kind of week as the next one.
        week = next_pickup.isocalendar().week
        return Rule((next_pickup.weekday(),), 2, week % 2, *GARDEN)

    weekdays = tuple(
        number
        for number, name in enumerate(WEEKDAYS)
        if re.search(rf"\b{name}(?:ar)?\b", text)
    )
    if not weekdays:
        return None

    if "varje vecka" in text:
        interval, remainder = 1, 0
    elif re.search(r"\budda\b", text):
        interval, remainder = 2, 1
    elif re.search(r"\bjämn", text):
        interval, remainder = 2, 0
    elif match := re.search(r"var (\d+):e vecka startvecka (\d+)", text):
        interval = int(match.group(1))
        # The weeks only line up with the next year when they divide 52.
        if interval < 1 or 52 % interval:
            return None
        remainder = int(match.group(2)) % interval
    else:
        return None

    first_week, last_week = 1, 53
    if match := re.search(r"\bv(\d+) ?- ?v?(\d+)", text):
        first_week, last_week = int(match.group(1)), int(match.group(2))
    elif "sommar" in text:
        first_week, last_week = SUMMER
    return Rule(weekdays, interval, remainder, first_week, last_week)


def forecast(frequency: str | None, next_pickup: date) -> list[date]:
    """Return the ordinary days for a year after the next pickup.

    Nothing is worked out when the next pickup doesn't fit the rule, like when
    a container has just been given another day.
    """
    if (rule := parse_rule(frequency, next_pickup)) is None:
        return []
    near = rule.days(next_pickup - MAX_MOVE, next_pickup + MAX_MOVE)
    if not near:
        return []
    # The ordinary day of the next pickup itself, when that is moved.
    ordinary = min(near, key=lambda day: abs(day - next_pickup))
    after = max(ordinary, next_pickup) + timedelta(days=1)
    return rule.days(after, next_pickup + FORECAST)


def parse_next(text: str | None) -> tuple[date, date, str | None] | None:
    """Return the first day, the day after the last, and the week, if any.

    A bin has a day, like "2027-01-08", and a tank has a week, like
    "v39 Sep 2027". Without a date Vivab gives nothing, or the year 1.
    """
    text = (text or "").strip()
    if re.match(r"\d{4}-\d{2}-\d{2}", text):
        try:
            day = date.fromisoformat(text[:10])
        except ValueError:
            return None
        return (day, day + timedelta(days=1), None) if day.year > 1 else None

    match = re.fullmatch(r"(?:v\.? ?(\d{1,2}) )?([^\W\d]+)\.? (\d{4})", text)
    if match is None:
        return None
    name = match.group(2).casefold()
    month = next(
        (
            number
            for number, starts in enumerate(MONTHS, start=1)
            if name.startswith(starts)
        ),
        None,
    )
    year = int(match.group(3))
    if month is None or not 1 < year < 9999:
        return None
    if match.group(1) is None:
        end = date(year + month // 12, month % 12 + 1, 1)
        return date(year, month, 1), end, None

    week = int(match.group(1))
    # Around New Year the week can belong to another year than the month.
    if month == 12 and week == 1:
        year += 1
    elif month == 1 and week >= 52:
        year -= 1
    try:
        monday = date.fromisocalendar(year, week, 1)
    except ValueError:
        return None
    return monday, monday + timedelta(weeks=1), f"v. {week} {year}"
