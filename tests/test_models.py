"""Tests of reading the schedule of Vivab, without setting up an address."""

from __future__ import annotations

from datetime import date
from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.vivab_waste_pickups.api import (
    VivabClient,
    VivabConnectionError,
    normalize_query,
    parse_address,
    parse_container,
)
from custom_components.vivab_waste_pickups.coordinator import schedule_changes
from custom_components.vivab_waste_pickups.models import (
    Address,
    Container,
    Pickup,
    Waste,
    classify_waste,
    parse_volume,
    pick_picture,
)

from .conftest import LABEL, VARBERG, load, mock_site


@pytest.fixture
def client(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> VivabClient:
    """Return a client with the mocked session of Home Assistant."""
    return VivabClient(async_get_clientsession(hass))


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Storgatan 1", ("Storgatan 1", "")),
        ("storgatan  10a ", ("storgatan 10 A", "")),
        ("Storgatan 10 A, 311 31 Falkenberg", ("Storgatan 10 A", "Falkenberg")),
        ("Storgatan 4,TRÄSLÖVSLÄGE", ("Storgatan 4", "TRÄSLÖVSLÄGE")),
        ("Storgatan 1, FALKENBERG (0012345678)", ("Storgatan 1", "FALKENBERG")),
        ("Ringvägen 1 -15", ("Ringvägen 1 -15", "")),
        ("", ("", "")),
    ],
)
def test_normalize_query(query: str, expected: tuple[str, str]) -> None:
    """What is typed is written the way Vivab writes addresses."""
    assert normalize_query(query) == expected


@pytest.mark.parametrize(
    ("label", "street", "city", "building_id"),
    [
        ("Storgatan 1, FALKENBERG (001)", "Storgatan 1", "FALKENBERG", "001"),
        ("Getteröns Båthus,  (8901)", "Getteröns Båthus", "", "8901"),
        ("Camping Grön (7501)", "Camping Grön", "", "7501"),
        ("Hus 1, Byn 2, BUA (15)", "Hus 1, Byn 2", "BUA", "15"),
    ],
)
def test_parse_address(label: str, street: str, city: str, building_id: str) -> None:
    """The street, the town and the number are read from the search."""
    address = parse_address("varberg", label)
    assert address == Address("varberg", building_id, street, city)


def test_address() -> None:
    """An address is shown in normal case, and asked for like Vivab writes it."""
    address = parse_address("varberg", LABEL)
    assert address is not None
    assert address.label == LABEL
    assert address.title == "Exempelvägen 12 A, Exempelby"
    assert address.area == "Exempelby, Varbergs kommun"
    assert address.unique_id == "varberg_100001"
    assert parse_address("varberg", "Storgatan 1") is None
    nameless = Address("falkenberg", "1", "Båthus", "")
    assert nameless.title == "Båthus"
    assert nameless.area == "Falkenbergs kommun"


@pytest.mark.parametrize(
    ("content", "container", "waste", "picture"),
    [
        ("Mat", "Kärl 140 liter", Waste.FOOD, "bin-brown"),
        ("Matavfall", "", Waste.FOOD, "bin-brown"),
        ("Hushåll", "Kärl 190 liter", Waste.RESIDUAL, "bin-blue"),
        ("Hushåll", "Kärl 660 liter", Waste.RESIDUAL, "container-660"),
        ("Fyrfack 1", "Kärl 370 liter", Waste.FOUR_COMPARTMENT_1, "four-compartment-1"),
        ("Fyrfack 2", "Kärl 370 liter", Waste.FOUR_COMPARTMENT_2, "four-compartment-2"),
        ("Trädgård", "Kärl 240 liter", Waste.GARDEN, "garden-bin"),
        ("Slam", "Slamavskiljare 2 kbm", Waste.SLUDGE, "septic-tank"),
        ("Slam", "Sluten tank 4 kbm", Waste.SLUDGE, "closed-tank"),
        ("Slam", "Köksbrunn 1 kbm", Waste.SLUDGE, "septic-tank"),
        ("Slam", "Minireningsverk", Waste.SLUDGE, "treatment-plant"),
        ("Slam", "Fosforfälla", Waste.SLUDGE, "phosphorus-trap"),
        ("Stad", "Stadsbrunn 3 kbm", Waste.SLUDGE, "septic-tank"),
        ("Fett", "Fettavskiljare 2 kbm", Waste.GREASE, "grease-trap"),
        ("Latrin", "", Waste.LATRINE, "latrine"),
        ("Matta", "", Waste.OTHER, "bin-grey"),
        ("Grovavfall", "", Waste.OTHER, "bin-grey"),
    ],
)
def test_classify(content: str, container: str, waste: Waste, picture: str) -> None:
    """The text of Vivab is read as a kind of waste, with a drawing."""
    assert classify_waste(content, container) is waste
    assert pick_picture(waste, container, parse_volume(container)[0]) == picture


def test_parse_container() -> None:
    """Every container of the fixture is read."""
    found = [parse_container(raw) for raw in load("schedule.json")["RhServices"]]
    assert [(c.id, c.container_type, c.volume) for c in found[:7]] == [
        ("100001", "Kärl 370 liter", "370 l"),
        ("100002", "Kärl 370 liter", "370 l"),
        ("100003", "Kärl 140 liter", "140 l"),
        ("100004", "Kärl 190 liter", "190 l"),
        ("100005", "Kärl 240 liter", "240 l"),
        ("100006", "Slamavskiljare 2 kbm", "2 m³"),
        ("100007", "Sluten tank 4 kbm", "4 m³"),
    ]
    assert found[0].contents[2:] == ("newspapers", "coloured_glass")
    assert found[0].pickups[0] == Pickup.on(date(2026, 12, 23))
    assert found[0].pickups[1] == Pickup.on(date(2027, 1, 14), preliminary=True)
    # A tank has a week, and nothing is worked out after that.
    assert found[5].pickups == (
        Pickup(date(2027, 9, 27), date(2027, 10, 4), "v. 39 2027"),
    )


def test_parse_container_without_fields() -> None:
    """Missing fields leave a container with nothing scheduled."""
    container = parse_container({}, 3)
    assert container.id == "container_3"
    assert container.waste is Waste.OTHER
    assert container.pickups == ()
    assert container.count == 1
    assert parse_container({"WastePickupFrequency": ". "}).frequency is None
    grease = {"BinType": {"ContainerType": "Fettavskiljare", "Size": 2, "Unit": "KBM"}}
    assert parse_container(grease).volume == "2 m³"


def _changes(old: list[Pickup], new: list[Pickup], today: str) -> list[Any]:
    def one(pickups: list[Pickup]) -> dict[str, Container]:
        return {"1": Container("1", "Mat", "Kärl", pickups=tuple(pickups))}

    changes = schedule_changes(one(old), one(new), date.fromisoformat(today))
    return [
        ([str(day) for day in change.added], [str(day) for day in change.removed])
        for change in changes
    ]


def test_schedule_changes() -> None:
    """A pickup that moves from its ordinary day is a change."""

    def days(first: str, *ordinary: str) -> list[Pickup]:
        return [Pickup.on(date.fromisoformat(first))] + [
            Pickup.on(date.fromisoformat(day), preliminary=True) for day in ordinary
        ]

    old = days("2026-12-10", "2026-12-24", "2027-01-14")
    # The next one is on its ordinary day, and a new one comes at the end.
    same = days("2026-12-24", "2027-01-14", "2027-01-28")
    assert _changes(old, same, "2026-12-11") == []
    # Vivab tells that the one on Christmas Eve is a day earlier.
    moved = days("2026-12-23", "2027-01-14", "2027-01-28")
    assert _changes(old, moved, "2026-12-11") == [(["2026-12-23"], ["2026-12-24"])]
    # The rule goes away: the days it gave are not told as called off.
    assert _changes(old, days("2026-12-24"), "2026-12-11") == []
    # Without a rule, the next pickup itself can still move.
    assert _changes(days("2026-12-24"), days("2026-12-23"), "2026-12-11") == [
        (["2026-12-23"], ["2026-12-24"])
    ]
    assert _changes(days("2026-12-10"), days("2026-12-24"), "2026-12-11") == []
    assert _changes(old, [], "2026-12-11") == []


async def test_search_asks_both_kommuns(
    client: VivabClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """Both searches are asked, with the town first and then without."""
    mock_site(
        aioclient_mock,
        falkenberg=["Storgatan 1, FALKENBERG (1)"],
        varberg=["Storgatan 3, TRÄSLÖVSLÄGE (3)"],
    )
    found = await client.async_search("Storgatan")
    assert [address.kommun for address in found] == ["falkenberg", "varberg"]
    found = await client.async_search("Storgatan 3", "Träslövsläge")
    assert [address.building_id for address in found] == ["3"]
    assert len(await client.async_search("Storgatan", "Bua")) == 2


async def test_search_with_one_kommun_down(
    client: VivabClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """The other kommun still answers, but nothing found is no sure answer."""
    mock_site(aioclient_mock, fail={"falkenberg": {"status": 500}})
    assert len(await client.async_search("Exempelvägen")) == 1
    with pytest.raises(VivabConnectionError):
        await client.async_search("Storgatan")


@pytest.mark.parametrize(
    "failure",
    [
        {"status": 500, "text": "<!DOCTYPE html>"},
        {"text": "<!DOCTYPE html>"},
        {"json": []},
        {"json": {}},
        {"exc": aiohttp.ClientError()},
        {"exc": TimeoutError()},
    ],
)
async def test_client_errors(
    client: VivabClient, aioclient_mock: AiohttpClientMocker, failure: dict[str, Any]
) -> None:
    """Every way the site can fail is one error."""
    mock_site(
        aioclient_mock,
        fail={"schedule": failure, "falkenberg": failure, "varberg": failure},
    )
    with pytest.raises(VivabConnectionError):
        await client.async_containers(Address("varberg", "1", "Storgatan 1", "BUA"))
    with pytest.raises(VivabConnectionError):
        await client.async_search("Storgatan")


async def test_containers_leave_out_dormant_ones(
    client: VivabClient, vivab_site: AiohttpClientMocker
) -> None:
    """The address is asked for in its kommun, and dormant containers skipped."""
    address = parse_address("varberg", LABEL)
    assert address is not None
    assert len(await client.async_containers(address)) == 7
    url = vivab_site.mock_calls[-1][1]
    assert str(url).startswith(f"{VARBERG}/GetWastePickupSchedule")
    assert url.query["address"] == LABEL
