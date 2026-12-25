"""Tests of finding an address, changing it, and the options."""

from __future__ import annotations

from datetime import date
from typing import Any
from unittest.mock import patch

import aiohttp
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.vivab_waste_pickups.config_flow import _schedule
from custom_components.vivab_waste_pickups.const import DOMAIN
from custom_components.vivab_waste_pickups.models import Container, Pickup

from .conftest import ENTRY_DATA, LABEL, PREFIX, UNIQUE_ID, mock_site, schedule

TITLE = "Exempelvägen 12 A, Exempelby"
OTHER = "Exempelvägen 14, EXEMPELBY (100002)"


async def _start(hass: HomeAssistant) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}
    return result


async def _search(hass: HomeAssistant, query: str) -> dict[str, Any]:
    result = await _start(hass)
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"query": query}
    )


async def _confirm(hass: HomeAssistant, result: dict[str, Any]) -> dict[str, Any]:
    """Say yes to the address that is shown with its containers."""
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "confirm"
    assert result["menu_options"] == ["use_address", "search_again"]
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "use_address"}
    )


def _assert_created(result: dict[str, Any]) -> None:
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == TITLE
    assert result["data"] == ENTRY_DATA
    assert result["result"].unique_id == UNIQUE_ID


@pytest.mark.parametrize(
    "query",
    [
        "Exempelvägen 12 A",
        "  exempelvägen   12a ",
        "Exempelvägen 12a, 432 99 Exempelby",
        "Exempelvägen 12 A, Varberg",
        LABEL,
    ],
)
async def test_add_by_address(
    hass: HomeAssistant, vivab_site: AiohttpClientMocker, query: str
) -> None:
    """An address is found however it is written, and its kommun too."""
    with patch(
        "custom_components.vivab_waste_pickups.async_setup_entry", return_value=True
    ) as setup:
        result = await _confirm(hass, await _search(hass, query))
        await hass.async_block_till_done()
    _assert_created(result)
    assert len(setup.mock_calls) == 1


async def test_the_address_is_shown_before_it_is_added(
    hass: HomeAssistant, vivab_site: AiohttpClientMocker
) -> None:
    """The user sees the address Vivab found, and what it empties there."""
    result = await _search(hass, "Exempelv")
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "confirm"
    assert result["description_placeholders"] == {
        "query": "Exempelv",
        "address": TITLE,
        "kommun": "Varbergs kommun",
        "containers": "\n".join(
            [
                "- **Fyrfack 1**, Kärl 370 liter: 2026-12-23",
                "- **Mat**, Kärl 140 liter: 2026-12-23",
                "- **Hushåll**, Kärl 190 liter: 2026-12-23",
                "- **Fyrfack 2**, Kärl 370 liter: 2027-01-14",
                "- **Slam**, Sluten tank 4 kbm: v. 11 2027",
                "- **Trädgård**, Kärl 240 liter: 2027-03-24",
                "- **Slam**, Slamavskiljare 2 kbm: v. 39 2027",
            ]
        ),
    }
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_search_again_from_the_address(
    hass: HomeAssistant, vivab_site: AiohttpClientMocker
) -> None:
    """When the address is wrong, the search comes back with what was typed."""
    result = await _search(hass, "Exempelv")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "search_again"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    suggested = {
        str(key): key.description["suggested_value"]
        for key in result["data_schema"].schema
    }
    assert suggested == {"query": "Exempelv"}

    with patch(
        "custom_components.vivab_waste_pickups.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"query": "Exempelvägen 12a"}
        )
        result = await _confirm(hass, result)
    _assert_created(result)


async def test_pick_one_of_several_addresses(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """When the street has several numbers, the user picks one."""
    mock_site(aioclient_mock, varberg=[LABEL, OTHER])
    result = await _search(hass, "Exempelvägen")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "address"
    assert result["description_placeholders"] == {"query": "Exempelvägen", "count": "2"}
    selector = result["data_schema"].schema["selection"].config
    assert selector["options"] == [
        {"value": "0", "label": TITLE},
        {"value": "1", "label": "Exempelvägen 14, Exempelby"},
        {"value": "search_again", "label": "search_again"},
    ]
    assert selector["translation_key"] == "selection"

    with patch(
        "custom_components.vivab_waste_pickups.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"selection": "0"}
        )
        result = await _confirm(hass, result)
    _assert_created(result)


@pytest.mark.parametrize(
    ("query", "labels"),
    [
        # Only the exact number, not 10 and 11, in both kommuns
        ("Storgatan 1", ["Storgatan 1, Falkenberg", "Storgatan 1, Bua"]),
        # A number that starts others lists them all
        ("Storgatan", ["1, Falkenberg", "10, Falkenberg", "2, Ullared", "1, Bua"]),
        # The kommun as the town, but the town itself first
        ("Storgatan, Falkenberg", ["1, Falkenberg", "10, Falkenberg"]),
        ("Storgatan 2, Falkenberg", None),
        ("Storgatan 1, Varberg", None),
    ],
)
async def test_the_same_street_in_both_kommuns(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    query: str,
    labels: list[str] | None,
) -> None:
    """The town, or the kommun, narrows the list down."""
    mock_site(
        aioclient_mock,
        falkenberg=[
            "Storgatan 1, FALKENBERG (1)",
            "Storgatan 10, FALKENBERG (2)",
            "Storgatan 2, ULLARED (3)",
        ],
        varberg=["Storgatan 1, BUA (4)"],
    )
    result = await _search(hass, query)
    if labels is None:
        assert result["type"] is FlowResultType.MENU
        return
    options = result["data_schema"].schema["selection"].config["options"][:-1]
    assert [
        option["label"].removeprefix("" if " 1," in labels[0] else "Storgatan ")
        for option in options
    ] == labels


async def test_addresses_that_look_alike(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Two properties at one address are told apart by the number of Vivab."""
    mock_site(
        aioclient_mock,
        varberg=[LABEL, "Exempelvägen 12 A, Exempelby (100009)"],
    )
    result = await _search(hass, "Exempelvägen 12a")
    labels = [
        option["label"]
        for option in result["data_schema"].schema["selection"].config["options"]
    ]
    assert labels == [f"{TITLE} (100001)", f"{TITLE} (100009)", "search_again"]


async def test_search_again_from_the_list(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """None of the addresses in the list is the right one."""
    mock_site(aioclient_mock, varberg=[LABEL, OTHER])
    result = await _search(hass, "Exempelvägen")
    assert result["step_id"] == "address"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"selection": "search_again"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}


@pytest.mark.parametrize(
    ("site", "errors"),
    [
        ({"varberg": []}, {"query": "not_found"}),
        (
            {"fail": {"varberg": {"exc": aiohttp.ClientError()}}},
            {"base": "cannot_connect"},
        ),
        ({"fail": {"varberg": {"status": 500}}}, {"base": "cannot_connect"}),
        ({"fail": {"schedule": {"text": "<html>"}}}, {"base": "cannot_connect"}),
        ({"body": {"RhServices": []}}, {"query": "no_containers"}),
    ],
)
async def test_errors_and_trying_again(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    site: dict[str, Any],
    errors: dict[str, str],
) -> None:
    """The user is told what went wrong, and can try again."""
    mock_site(aioclient_mock, **site)
    result = await _search(hass, "Exempelvägen 12a")
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == errors

    mock_site(aioclient_mock)
    with patch(
        "custom_components.vivab_waste_pickups.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"query": "Exempelvägen 12a"}
        )
        result = await _confirm(hass, result)
    _assert_created(result)


async def test_nothing_but_a_comma_finds_nothing(
    hass: HomeAssistant, vivab_site: AiohttpClientMocker
) -> None:
    """An empty street would match every address, so it isn't searched for."""
    result = await _search(hass, " , ")
    assert result["errors"] == {"query": "not_found"}
    assert vivab_site.mock_calls == []


async def test_unexpected_error(
    hass: HomeAssistant, vivab_site: AiohttpClientMocker
) -> None:
    """An error nobody expected is logged, and the form shown again."""
    with patch(
        "custom_components.vivab_waste_pickups.config_flow.VivabClient.async_search",
        side_effect=RuntimeError("boom"),
    ):
        result = await _search(hass, "Exempelvägen 12a")
    assert result["errors"] == {"base": "unknown"}


async def test_errors_when_picking_an_address(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """An address without containers can be picked again."""
    labels = [LABEL, OTHER]
    mock_site(aioclient_mock, varberg=labels, body={"RhServices": []})
    result = await _search(hass, "Exempelvägen")
    assert result["step_id"] == "address"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"selection": "0"}
    )
    assert result["step_id"] == "address"
    assert result["errors"] == {"selection": "no_containers"}

    mock_site(aioclient_mock, varberg=labels, fail={"schedule": {"status": 500}})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"selection": "0"}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    with patch(
        "custom_components.vivab_waste_pickups.config_flow.VivabClient.async_containers",
        side_effect=RuntimeError("boom"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"selection": "0"}
        )
    assert result["errors"] == {"base": "unknown"}


async def test_address_already_set_up(
    hass: HomeAssistant, vivab_site: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """An address can only be added once."""
    config_entry.add_to_hass(hass)
    result = await _search(hass, "Exempelvägen 12a")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_picking_an_address_that_is_set_up(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """An address in the list that is already set up ends the flow."""
    config_entry.add_to_hass(hass)
    labels = [LABEL, OTHER]
    mock_site(aioclient_mock, varberg=labels)
    result = await _search(hass, "Exempelvägen")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"selection": "0"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


def test_the_schedule_of_the_address() -> None:
    """Every container gets a line, also one without a date or a content type."""
    today = date(2026, 12, 6)
    window = Pickup(start=date(2027, 1, 4), end=date(2027, 1, 18))
    containers = [
        Container(id="1", content_type="Matavfall", container_type="Kärl 140 liter"),
        Container(
            id="2",
            content_type="",
            container_type="Tank 5 kbm",
            pickups=(window,),
        ),
    ]
    assert _schedule(containers, today) == (
        "- **Tank 5 kbm**: 2027-01-04–2027-01-17\n- **Matavfall**, Kärl 140 liter: –"
    )


async def test_reconfigure_to_the_same_address(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Searching again for the same address keeps everything."""
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    suggested = {
        str(key): key.description["suggested_value"]
        for key in result["data_schema"].schema
    }
    assert suggested == {"query": "Exempelvägen 12 A"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"query": LABEL}
    )
    result = await _confirm(hass, result)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.unique_id == UNIQUE_ID
    assert entry.data == ENTRY_DATA


async def test_search_again_while_reconfiguring(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Searching again while changing the address stays in the reconfiguration."""
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"query": LABEL}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "search_again"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"


async def test_reconfigure_after_a_move(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """After a move, the calendar and the sensors of the address keep their IDs."""
    body = schedule()
    for service in body["RhServices"]:
        service["ID"] += 100000
    mock_site(aioclient_mock, falkenberg=["Nyvägen 3, ULLARED (200002)"], body=body)
    entities = er.async_get(hass)
    devices = dr.async_get(hass)
    old_food = entities.async_get(f"sensor.{PREFIX}_food_waste")
    assert old_food is not None

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"query": "Nyvägen 3"}
    )
    result = await _confirm(hass, result)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"

    new_id = "falkenberg_200002"
    assert entry.unique_id == new_id
    assert entry.title == "Nyvägen 3, Ullared"
    assert entry.data == {
        "kommun": "falkenberg",
        "building_id": "200002",
        "street": "Nyvägen 3",
        "city": "ULLARED",
    }
    # The address keeps its entities, with new unique IDs.
    for entity_id in (
        f"calendar.{PREFIX}_pickups",
        f"sensor.{PREFIX}_next_pickup",
        f"binary_sensor.{PREFIX}_pickup_today",
        f"binary_sensor.{PREFIX}_pickup_tomorrow",
        f"binary_sensor.{PREFIX}_pickup_soon",
        f"event.{PREFIX}_schedule_changes",
    ):
        registered = entities.async_get(entity_id)
        assert registered is not None, entity_id
        assert registered.unique_id.startswith(new_id), entity_id
        assert hass.states.get(entity_id) is not None, entity_id
    (device,) = dr.async_entries_for_config_entry(devices, entry.entry_id)
    assert device.identifiers == {(DOMAIN, new_id)}
    assert device.name == "Nyvägen 3"
    # The containers at the old address are gone, the new ones are added.
    assert entities.async_get_entity_id("sensor", DOMAIN, old_food.unique_id) is None
    assert entities.async_get_entity_id("sensor", DOMAIN, f"{new_id}_200003")


async def test_reconfigure_to_another_entry(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """An address that is already set up in another entry can't be taken."""
    other = MockConfigEntry(domain=DOMAIN, unique_id="varberg_100002", data={})
    other.add_to_hass(hass)
    mock_site(aioclient_mock, varberg=[LABEL, OTHER])
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"query": "Exempelvägen 14"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.unique_id == UNIQUE_ID


async def test_options_turn_the_pictures_off(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The container sensors show an icon instead of a picture."""
    food = f"sensor.{PREFIX}_food_waste"
    assert (
        hass.states.get(food)
        .attributes["entity_picture"]
        .startswith("/vivab_waste_pickups/images/bin-brown.svg")
    )

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"advance_days": 1, "pictures": False}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"advance_days": 1, "pictures": False}
    assert "entity_picture" not in hass.states.get(food).attributes
    # The card still knows the picture.
    assert hass.states.get(food).attributes["picture"] == "bin-brown"


async def test_options_set_when_to_be_reminded(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The number of days starts at the day before, and is saved as a whole number."""
    soon = f"binary_sensor.{PREFIX}_pickup_soon"
    assert hass.states.get(soon).state == "off"
    assert hass.states.get(soon).attributes["advance_days"] == 1

    result = await hass.config_entries.options.async_init(entry.entry_id)
    suggested = {
        key.schema: key.description["suggested_value"]
        for key in result["data_schema"].schema
    }
    assert suggested == {"advance_days": 1, "pictures": True}
    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {"advance_days": 15, "pictures": True}
        )
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"advance_days": 3.0, "pictures": True}
    )
    await hass.async_block_till_done()
    assert entry.options == {"advance_days": 3, "pictures": True}
    assert isinstance(entry.options["advance_days"], int)
    # Three days before the pickup on December 23.
    assert hass.states.get(soon).state == "on"
    assert hass.states.get(soon).attributes["advance_days"] == 3
