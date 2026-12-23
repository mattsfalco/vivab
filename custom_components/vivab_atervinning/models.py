"""Data models for the Vivab återvinning schedule.

Vivab describes every container with a short Swedish text, like "Fyrfack 1" or
"Slam", and the name of its container. The functions here turn that text into a
kind of waste, a picture and a volume, and keep the text itself for display.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum
import re


class Waste(StrEnum):
    """What a container holds, as the integration names it."""

    FOOD = "food_waste"
    RESIDUAL = "residual_waste"
    GARDEN = "garden_waste"
    FOUR_COMPARTMENT_1 = "four_compartment_bin_1"
    FOUR_COMPARTMENT_2 = "four_compartment_bin_2"
    SLUDGE = "sludge"
    GREASE = "grease"
    LATRINE = "latrine"
    OTHER = "other"


# What goes in the four compartments of the bins for Närsortering.
CONTENTS: dict[Waste, tuple[str, ...]] = {
    Waste.FOUR_COMPARTMENT_1: (
        "food_waste",
        "residual_waste",
        "newspapers",
        "coloured_glass",
    ),
    Waste.FOUR_COMPARTMENT_2: (
        "plastic_packaging",
        "paper_packaging",
        "metal_packaging",
        "clear_glass",
    ),
}


@dataclass(frozen=True, slots=True)
class Address:
    """A property that Vivab collects from."""

    kommun: str
    building_id: str
    street: str
    city: str

    @property
    def unique_id(self) -> str:
        """Return an ID that stays the same however Vivab writes the address."""
        return f"{self.kommun}_{self.building_id}".casefold()

    @property
    def label(self) -> str:
        """Return the address like the search of Vivab writes it."""
        return f"{self.street}, {self.city} ({self.building_id})"

    @property
    def kommun_name(self) -> str:
        """Return the kommun, like Falkenbergs kommun."""
        return f"{self.kommun.title()}s kommun"

    @property
    def city_name(self) -> str:
        """Return the town in normal case. Vivab mostly writes it in capitals."""
        return self.city.title() if self.city.isupper() else self.city

    @property
    def title(self) -> str:
        """Return the address on one line, like Storgatan 1, Falkenberg."""
        return f"{self.street}, {self.city_name}" if self.city else self.street

    @property
    def area(self) -> str:
        """Return the town and the kommun, like Ullared, Falkenbergs kommun."""
        return ", ".join(name for name in (self.city_name, self.kommun_name) if name)


@dataclass(frozen=True, slots=True)
class Pickup:
    """One date, or week, in the schedule of a container.

    A tank is emptied on some day within a week, so every pickup has an end.
    The end is exclusive, like an all-day event. A preliminary pickup is worked
    out from the ordinary schedule: Vivab has not told its date yet.
    """

    start: date
    end: date
    weeks: str | None = None
    preliminary: bool = False

    @classmethod
    def on(cls, day: date, *, preliminary: bool = False) -> Pickup:
        """Return a pickup on a single day."""
        return cls(day, day + timedelta(days=1), preliminary=preliminary)

    @property
    def last_day(self) -> date:
        """Return the last day of the pickup."""
        return self.end - timedelta(days=1)

    @property
    def is_window(self) -> bool:
        """Return True when the pickup happens some day within a window."""
        return (self.end - self.start).days > 1

    def is_upcoming(self, today: date) -> bool:
        """Return True until the last day of the pickup has passed."""
        return self.end > today


@dataclass(frozen=True, slots=True)
class Container:
    """A bin or tank that Vivab empties."""

    id: str
    content_type: str
    container_type: str
    frequency: str | None = None
    subscription: str | None = None
    placement: str | None = None
    count: int = 1
    pickups: tuple[Pickup, ...] = ()
    waste: Waste = field(init=False)
    picture: str = field(init=False)
    liters: int | None = field(init=False)
    cubic_meters: float | None = field(init=False)

    def __post_init__(self) -> None:
        """Classify the container from the text of Vivab."""
        waste = classify_waste(self.content_type, self.container_type)
        liters, cubic_meters = parse_volume(self.container_type)
        object.__setattr__(self, "waste", waste)
        object.__setattr__(self, "liters", liters)
        object.__setattr__(self, "cubic_meters", cubic_meters)
        object.__setattr__(
            self, "picture", pick_picture(waste, self.container_type, liters)
        )

    @property
    def volume(self) -> str | None:
        """Return the volume like 140 l or 5 m³."""
        if self.liters is not None:
            return f"{self.liters} l"
        if self.cubic_meters is not None:
            return f"{self.cubic_meters:g} m³"
        return None

    @property
    def contents(self) -> tuple[str, ...]:
        """Return what goes in each compartment, for the four-compartment bins."""
        return CONTENTS.get(self.waste, ())

    def upcoming(self, today: date) -> list[Pickup]:
        """Return every pickup that hasn't passed."""
        return [pickup for pickup in self.pickups if pickup.is_upcoming(today)]

    def next_pickup(self, today: date) -> Pickup | None:
        """Return the next pickup, or the one going on in a window."""
        return next(iter(self.upcoming(today)), None)


# The drawings in frontend/images, one for each kind of container.
PICTURES = frozenset(
    {
        "bin-blue",
        "bin-brown",
        "bin-grey",
        "closed-tank",
        "container-660",
        "four-compartment-1",
        "four-compartment-2",
        "garden-bin",
        "grease-trap",
        "latrine",
        "phosphorus-trap",
        "septic-tank",
        "treatment-plant",
    }
)


def _words(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def classify_waste(content_type: str, container_type: str = "") -> Waste:
    """Return what a container holds, from the waste type of Vivab."""
    content = _words(content_type)
    container = _words(container_type)

    if match := re.fullmatch(r"(?:fyrfack|kärl) ?([12])", content):
        return (
            Waste.FOUR_COMPARTMENT_1
            if match.group(1) == "1"
            else Waste.FOUR_COMPARTMENT_2
        )
    if "fett" in content or "fettavskiljare" in container:
        return Waste.GREASE
    if "latrin" in content or "latrin" in container:
        return Waste.LATRINE
    if "slam" in content or re.search(
        r"\btank\b|slamavskil|minirening|fosfor|brunn", container
    ):
        return Waste.SLUDGE
    if "trädgård" in content:
        return Waste.GARDEN
    if re.match(r"mat(avfall)?\b", content):
        return Waste.FOOD
    if "hushåll" in content or content.startswith("rest"):
        return Waste.RESIDUAL
    return Waste.OTHER


def parse_volume(container_type: str) -> tuple[int | None, float | None]:
    """Return the volume in liters or cubic meters, like 140 or 5.0."""
    text = _words(container_type)
    if match := re.search(r"(\d+)\s*(?:liter|l)\b", text):
        return int(match.group(1)), None
    if match := re.search(r"(\d+(?:[.,]\d+)?)\s*(?:kbm|m3|m³)", text):
        return None, float(match.group(1).replace(",", "."))
    return None, None


def pick_picture(waste: Waste, container_type: str, liters: int | None = None) -> str:
    """Return the name of the picture that looks most like the container."""
    container = _words(container_type)
    match waste:
        case Waste.SLUDGE:
            if "minirening" in container:
                return "treatment-plant"
            if "fosfor" in container:
                return "phosphorus-trap"
            if "tank" in container:
                return "closed-tank"
            return "septic-tank"
        case Waste.GREASE:
            return "grease-trap"
        case Waste.LATRINE:
            return "latrine"
        case Waste.GARDEN:
            return "garden-bin"
        case Waste.FOUR_COMPARTMENT_1:
            return "four-compartment-1"
        case Waste.FOUR_COMPARTMENT_2:
            return "four-compartment-2"
        case Waste.FOOD:
            return "bin-brown"
        case Waste.RESIDUAL:
            return "container-660" if liters and liters >= 500 else "bin-blue"
    return "bin-grey"
