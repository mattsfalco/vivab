"""Shared fixtures for the Vivab Waste Pickups tests.

The schedule in tests/fixtures holds real answers from Vivab, put together at a
made-up address with made-up numbers.
"""

from __future__ import annotations

from collections.abc import Generator
import copy
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.vivab_waste_pickups.api import API_PATH
from custom_components.vivab_waste_pickups.const import BASE_URL, DOMAIN, KOMMUNS

FIXTURES = Path(__file__).parent / "fixtures"
FALKENBERG, VARBERG = (
    f"{BASE_URL}{API_PATH.format(site=site)}" for site in KOMMUNS.values()
)

LABEL = "Exempelvägen 12 A, EXEMPELBY (100001)"
UNIQUE_ID = "varberg_100001"
ENTRY_DATA = {
    "kommun": "varberg",
    "building_id": "100001",
    "street": "Exempelvägen 12 A",
    "city": "EXEMPELBY",
}
# Three days before a pickup that is moved from Christmas Eve.
NOW = "2026-12-20 09:00:00+01:00"
PREFIX = "exempelvagen_12_a"


def load(name: str) -> Any:
    """Return a fixture as JSON."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def schedule(
    *,
    without: tuple[str, ...] = (),
    change: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return the schedule, with some descriptions left out, or fields changed."""
    body = copy.deepcopy(load("schedule.json"))
    body["RhServices"] = [
        service | (change or {}).get(service["WasteType"], {})
        for service in body["RhServices"]
        if service["Description"] not in without
    ]
    return body


def mock_site(
    aioclient_mock: AiohttpClientMocker,
    *,
    falkenberg: list[str] | None = None,
    varberg: list[str] | None = None,
    body: dict[str, Any] | None = None,
    fail: dict[str, dict[str, Any]] | None = None,
) -> None:
    """Mock the pages of both kommuns.

    The search answers like the real one: the addresses that begin with the
    text, ten at most. To make an endpoint fail, give fail the arguments of a
    mocked request, by falkenberg, varberg or schedule.
    """
    fail = fail or {}
    aioclient_mock.clear_requests()
    for name, base, labels in (
        ("falkenberg", FALKENBERG, falkenberg or []),
        ("varberg", VARBERG, [LABEL] if varberg is None else varberg),
    ):
        if name in fail:
            aioclient_mock.post(f"{base}/SearchAdress", **fail[name])
            continue

        async def search(
            method: str, url: Any, data: dict[str, str], labels: list[str] = labels
        ) -> AiohttpClientMockResponse:
            text = data["searchText"].casefold()
            found = [label for label in labels if label.casefold().startswith(text)]
            return AiohttpClientMockResponse(
                method, url, json={"Succeeded": True, "Buildings": found[:10]}
            )

        aioclient_mock.post(f"{base}/SearchAdress", side_effect=search)
    for base in (FALKENBERG, VARBERG):
        aioclient_mock.get(
            f"{base}/GetWastePickupSchedule",
            **fail.get("schedule", {"json": schedule() if body is None else body}),
        )


@pytest.fixture(autouse=True)
def _auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components in every test."""


@pytest.fixture(autouse=True)
def _frontend_without_its_files(tmp_path: Path) -> Generator[None]:
    """Set up the frontend without the large package with the built files."""
    with patch(
        "homeassistant.components.frontend._frontend_root", return_value=tmp_path
    ):
        yield


@pytest.fixture(autouse=True)
async def _stockholm(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Run every test in Stockholm, a few days before Christmas."""
    await hass.config.async_set_time_zone("Europe/Stockholm")
    freezer.move_to(NOW)


@pytest.fixture
def vivab_site(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Return the mocked pages of Vivab."""
    mock_site(aioclient_mock)
    return aioclient_mock


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return the config entry of the address in the fixtures."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Exempelvägen 12 A, Exempelby",
        unique_id=UNIQUE_ID,
        data=ENTRY_DATA,
    )


@pytest.fixture
async def entry(
    hass: HomeAssistant, vivab_site: AiohttpClientMocker, config_entry: MockConfigEntry
) -> MockConfigEntry:
    """Set up the address in the fixtures."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
