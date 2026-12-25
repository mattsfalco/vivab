"""Diagnostics for Vivab Waste Pickups, without the address."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_BUILDING_ID, CONF_CITY, CONF_STREET
from .coordinator import VivabConfigEntry

TO_REDACT = {CONF_BUILDING_ID, CONF_STREET, CONF_CITY, "title"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VivabConfigEntry
) -> dict[str, Any]:
    """Return what the integration knows, to help find a problem."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(
            {
                "title": entry.title,
                "data": dict(entry.data),
                "options": dict(entry.options),
            },
            TO_REDACT,
        ),
        "last_update_success": coordinator.last_update_success,
        "containers": [
            {
                "content_type": container.content_type,
                "container_type": container.container_type,
                "waste": container.waste.value,
                "picture": container.picture,
                "volume": container.volume,
                "frequency": container.frequency,
                "subscription": container.subscription,
                "pickups": [
                    {
                        "start": pickup.start.isoformat(),
                        "end": pickup.end.isoformat(),
                        "weeks": pickup.weeks,
                        "preliminary": pickup.preliminary,
                    }
                    for pickup in container.pickups
                ],
            }
            for container in (coordinator.data or {}).values()
        ],
    }
