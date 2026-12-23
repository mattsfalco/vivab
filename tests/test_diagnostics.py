"""Tests of the diagnostics, which must not tell where the user lives."""

from __future__ import annotations

import json

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from .conftest import ENTRY_DATA


async def test_diagnostics(
    hass: HomeAssistant, entry: MockConfigEntry, hass_client: ClientSessionGenerator
) -> None:
    """The schedule is in the diagnostics, the address is not."""
    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert diagnostics["entry"] == {
        "title": "**REDACTED**",
        "data": {
            "kommun": "varberg",
            "building_id": "**REDACTED**",
            "street": "**REDACTED**",
            "city": "**REDACTED**",
        },
        "options": {},
    }
    assert diagnostics["last_update_success"] is True
    assert len(diagnostics["containers"]) == 7
    tank = next(
        container
        for container in diagnostics["containers"]
        if container["container_type"] == "Sluten tank 4 kbm"
    )
    assert tank["waste"] == "sludge"
    assert tank["picture"] == "closed-tank"
    assert tank["pickups"][0] == {
        "start": "2027-03-15",
        "end": "2027-03-22",
        "weeks": "v. 11 2027",
        "preliminary": False,
    }

    text = json.dumps(diagnostics, ensure_ascii=False).casefold()
    # The IDs of the containers and the building start with the same digits.
    for secret in (ENTRY_DATA["building_id"], ENTRY_DATA["street"], "exempelby"):
        assert secret.casefold() not in text, secret
