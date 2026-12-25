"""Tests of the sensors, binary sensors, calendar and event of an address."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.vivab_waste_pickups.const import UPDATE_INTERVAL, VERSION

from .conftest import PREFIX, mock_site, schedule

NEXT = f"sensor.{PREFIX}_next_pickup"
FOOD = f"sensor.{PREFIX}_food_waste"
BIN_1 = f"sensor.{PREFIX}_four_compartment_bin_1"
BIN_2 = f"sensor.{PREFIX}_four_compartment_bin_2"
TANK = f"sensor.{PREFIX}_sludge_emptying_sluten_tank_4_kbm"
TODAY = f"binary_sensor.{PREFIX}_pickup_today"
TOMORROW = f"binary_sensor.{PREFIX}_pickup_tomorrow"
SOON = f"binary_sensor.{PREFIX}_pickup_soon"
CALENDAR = f"calendar.{PREFIX}_pickups"
EVENT = f"event.{PREFIX}_schedule_changes"


async def _at(hass: HomeAssistant, freezer: FrozenDateTimeFactory, when: str) -> None:
    freezer.move_to(f"{when} 12:00:00+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def _update(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    body: dict[str, Any],
) -> None:
    mock_site(aioclient_mock, body=body)
    freezer.tick(UPDATE_INTERVAL + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_the_device_of_an_address(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Every entity belongs to a service device named after the street."""
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.name == "Exempelvägen 12 A"
    assert device.manufacturer == "Vivab"
    assert device.model == "Exempelby, Varbergs kommun"
    assert device.entry_type is dr.DeviceEntryType.SERVICE
    assert device.configuration_url.startswith("https://vivab.se/")


async def test_next_pickup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """The next day anything is emptied, and what."""
    state = hass.states.get(NEXT)
    assert state.state == "2026-12-23"
    assert state.attributes["device_class"] == "date"
    assert state.attributes["days_until"] == 3
    assert state.attributes["content_types"] == ["Fyrfack 1", "Hushåll", "Mat"]


async def test_a_bin(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """A bin has its next pickup, and its schedule for the card."""
    state = hass.states.get(BIN_1)
    assert state.state == "2026-12-23"
    attributes = dict(state.attributes)
    pickups = attributes.pop("pickups")
    assert attributes == {
        "friendly_name": "Exempelvägen 12 A Four-compartment bin 1",
        "device_class": "date",
        "entity_picture": (
            f"/vivab_waste_pickups/images/four-compartment-1.svg?v={VERSION}"
        ),
        "days_until": 3,
        "container_id": "100001",
        "content_type": "Fyrfack 1",
        "container_type": "Kärl 370 liter",
        "waste": "four_compartment_bin_1",
        "picture": "four-compartment-1",
        "volume": "370 l",
        "frequency": "Torsdag jämn vecka",
        "subscription": "Helårshämtning 4-facks kärl 370l, varannan vecka",
        "count": 1,
        "contents": ["food_waste", "residual_waste", "newspapers", "coloured_glass"],
        "preliminary": False,
    }
    assert pickups[:2] == [
        {"date": "2026-12-23"},
        {"date": "2027-01-14", "preliminary": True},
    ]
    assert len(pickups) == 26
    assert "contents" not in hass.states.get(FOOD).attributes


async def test_a_tank_with_a_window(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """A tank is emptied on some day of a week, and is due until it is over."""
    state = hass.states.get(TANK)
    assert state.state == "2027-03-15"
    assert state.attributes["friendly_name"] == (
        "Exempelvägen 12 A Sludge emptying (Sluten tank 4 kbm)"
    )
    assert state.attributes["picture"] == "closed-tank"
    assert state.attributes["last_day"] == "2027-03-21"
    assert state.attributes["weeks"] == "v. 11 2027"
    assert state.attributes["volume"] == "4 m³"
    assert state.attributes["pickups"] == [
        {"date": "2027-03-15", "last_day": "2027-03-21", "weeks": "v. 11 2027"}
    ]

    await _at(hass, freezer, "2027-03-14")
    assert "sludge" in hass.states.get(TOMORROW).attributes["wastes"]
    await _at(hass, freezer, "2027-03-20")
    assert hass.states.get(TANK).state == "2027-03-15"
    assert hass.states.get(TANK).attributes["days_until"] == 0
    # The first day is the day to get ready, not every day of the window.
    assert hass.states.get(TODAY).state == "off"
    assert hass.states.get(SOON).attributes["wastes"] == ["sludge"]
    await _at(hass, freezer, "2027-03-22")
    assert hass.states.get(TANK).state == "unknown"


async def test_a_container_without_a_date(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Vivab writes the year 1 when it has no date, which is no pickup."""
    none = {"NextWastePickup": "0001-01-01 00:00:00", "WastePickupFrequency": None}
    await _update(hass, aioclient_mock, freezer, schedule(change={"Mat": none}))
    state = hass.states.get(FOOD)
    assert state.state == "unknown"
    assert state.attributes["days_until"] is None
    assert state.attributes["pickups"] == []


async def test_placement(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Where to put the bin is shown when Vivab tells it."""
    where = {"BinDirection": "Vid infarten", "NumberOfBins": 2.0}
    await _update(hass, aioclient_mock, freezer, schedule(change={"Mat": where}))
    assert hass.states.get(FOOD).attributes["placement"] == "Vid infarten"
    assert hass.states.get(FOOD).attributes["count"] == 2


async def test_pickup_today_and_tomorrow(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """The binary sensors tell what to put out."""
    assert hass.states.get(TODAY).state == "off"
    assert hass.states.get(TOMORROW).state == "off"
    assert hass.states.get(TOMORROW).attributes["content_types"] == []
    await _at(hass, freezer, "2026-12-22")
    assert hass.states.get(TOMORROW).state == "on"
    assert "Mat" in hass.states.get(TOMORROW).attributes["content_types"]
    await _at(hass, freezer, "2026-12-23")
    assert hass.states.get(TODAY).state == "on"
    assert hass.states.get(TOMORROW).state == "off"


@pytest.mark.parametrize(
    ("options", "days"),
    [
        # The day before and the day itself, unless the user chose another number.
        ({}, {"21": "off", "22": "on", "23": "on", "24": "off"}),
        ({"advance_days": 0}, {"22": "off", "23": "on", "24": "off"}),
        ({"advance_days": 3}, {"19": "off", "20": "on", "24": "off"}),
    ],
)
async def test_pickup_soon(
    hass: HomeAssistant,
    vivab_site: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    options: dict[str, Any],
    days: dict[str, str],
) -> None:
    """Pickup soon is on from the chosen day through the day of the pickup."""
    freezer.move_to("2026-12-19 09:00:00+01:00")
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, options=options)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    seen = {}
    for day in days:
        await _at(hass, freezer, f"2026-12-{day}")
        seen[day] = hass.states.get(SOON).state
    assert seen == days


async def _events(
    hass: HomeAssistant, calendar: str, start: str, end: str
) -> list[dict[str, Any]]:
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": calendar,
            "start_date_time": f"{start}T00:00:00+01:00",
            "end_date_time": f"{end}T00:00:00+01:00",
        },
        blocking=True,
        return_response=True,
    )
    return response[calendar]["events"]


async def test_calendar(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Every pickup is an all-day event, a window spans its days."""
    state = hass.states.get(CALENDAR)
    assert state.state == "off"
    assert state.attributes["message"] == "Four-compartment bin 1"
    assert state.attributes["start_time"] == "2026-12-23 00:00:00"
    assert state.attributes["location"] == "Exempelvägen 12 A, Exempelby"

    events = await _events(hass, CALENDAR, "2026-12-21", "2027-01-20")
    assert [(event["start"], event["summary"]) for event in events] == [
        ("2026-12-23", "Four-compartment bin 1"),
        ("2026-12-23", "Residual waste"),
        ("2026-12-23", "Food waste"),
        ("2027-01-14", "Four-compartment bin 1"),
        ("2027-01-14", "Four-compartment bin 2"),
        ("2027-01-14", "Residual waste"),
        ("2027-01-14", "Food waste"),
    ]
    # Only the days that Vivab has not told are marked.
    assert events[0]["description"] == "Kärl 370 liter\nTorsdag jämn vecka"
    assert events[3]["description"].endswith(
        "\nPreliminary: worked out from the ordinary schedule, "
        "and can move around holidays"
    )
    assert "Preliminary" not in events[4]["description"]

    # A window that has begun is still on the calendar.
    (tank,) = await _events(hass, CALENDAR, "2027-03-17", "2027-03-18")
    assert (tank["start"], tank["end"]) == ("2027-03-15", "2027-03-22")

    await _at(hass, freezer, "2026-12-23")
    assert hass.states.get(CALENDAR).state == "on"


async def test_calendar_in_swedish(
    hass: HomeAssistant,
    vivab_site: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """The events are named in the language Home Assistant is set to."""
    hass.config.language = "sv"
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    calendar = next(state.entity_id for state in hass.states.async_all("calendar"))
    events = await _events(hass, calendar, "2026-12-21", "2026-12-28")
    assert [event["summary"] for event in events] == [
        "Fyrfackskärl 1",
        "Restavfall",
        "Matavfall",
    ]


async def test_schedule_changes(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A pickup moved from its ordinary day fires; the next in turn does not."""
    assert hass.states.get(EVENT).state == "unknown"
    await _update(hass, aioclient_mock, freezer, schedule())
    assert hass.states.get(EVENT).state == "unknown"

    freezer.move_to("2026-12-24 08:00:00+01:00")
    ordinary = {"NextWastePickup": "2027-01-14"}
    change = {"Fyrfack 1": ordinary, "Hushåll": ordinary, "Mat": ordinary}
    await _update(hass, aioclient_mock, freezer, schedule(change=change))
    assert hass.states.get(EVENT).state == "unknown"
    assert hass.states.get(FOOD).attributes["preliminary"] is False

    change["Mat"] = {"NextWastePickup": "2027-01-13"}
    await _update(hass, aioclient_mock, freezer, schedule(change=change))
    state = hass.states.get(EVENT)
    assert state.attributes["event_type"] == "schedule_changed"
    assert state.attributes["container_id"] == "100003"
    assert state.attributes["waste"] == "food_waste"
    assert state.attributes["added"] == ["2027-01-13"]
    assert state.attributes["removed"] == ["2027-01-14"]


async def test_containers_added_and_removed_fire_events(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A container that comes or goes is told too."""
    await _update(
        hass, aioclient_mock, freezer, schedule(without=("Sluten tank 4 kbm",))
    )
    assert hass.states.get(EVENT).attributes["event_type"] == "container_removed"
    assert hass.states.get(EVENT).attributes["container_type"] == "Sluten tank 4 kbm"
    await _update(hass, aioclient_mock, freezer, schedule())
    assert hass.states.get(EVENT).attributes["event_type"] == "container_added"
