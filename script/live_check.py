"""Check the integration against the real schedule of an address.

The tests use an answer like those of minasidor.vivab.info, with an invented
address. This script asks the site itself: it finds the address the way the
setup does, reads its containers, and reports a kind of waste or a frequency
the integration does not know, or a field that Vivab has added or taken away.

The address is read from VIVAB_ADDRESS, or from .env at the top of the
repository, which git ignores. Copy .env.example to .env and fill it in.

    python script/live_check.py
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import sys
from typing import Any

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from custom_components.vivab_waste_pickups.api import (  # noqa: E402
    VivabClient,
    normalize_query,
)
from custom_components.vivab_waste_pickups.config_flow import _in_town  # noqa: E402
from custom_components.vivab_waste_pickups.models import Address, Waste  # noqa: E402

RECORDED = ROOT / "tests" / "fixtures" / "schedule.json"


def read_address() -> str:
    """Return VIVAB_ADDRESS from the environment, or else from .env."""
    if address := os.environ.get("VIVAB_ADDRESS"):
        return address
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "VIVAB_ADDRESS":
                return value.strip().strip("\"'")
    return ""


async def find_address(client: VivabClient, query: str) -> Address:
    """Find the address like the setup does."""
    street, town = normalize_query(query)
    addresses = await client.async_search(street, town)
    addresses = _in_town(addresses, town)
    exact = [a for a in addresses if a.street.casefold() == street.casefold()]
    if not (addresses := exact or addresses):
        sys.exit(f"Vivab knows no address {query}")
    if len(addresses) > 1:
        print(f"{len(addresses)} addresses match, this is the first")
    return addresses[0]


def keys(services: list[dict[str, Any]]) -> set[str]:
    """Return the fields of the services, and those inside them."""
    found: set[str] = set()
    for service in services:
        for key, value in service.items():
            found.add(key)
            if isinstance(value, dict):
                found.update(f"{key}.{inner}" for inner in value)
    return found


async def main() -> int:
    """Read the schedule, print it, and return 1 when something is new."""
    if not (query := read_address()):
        sys.exit("Set VIVAB_ADDRESS, or copy .env.example to .env and fill it in")
    problems: list[str] = []

    async with aiohttp.ClientSession() as session:
        client = VivabClient(session)
        address = await find_address(client, query)
        print(f"{address.title}, {address.kommun_name}")
        containers = await client.async_containers(address)
        # The raw answer, to compare its fields with the recorded one.
        raw = await client._request(
            "GET",
            address.kommun,
            "GetWastePickupSchedule",
            params={"address": address.label},
        )

    if not containers:
        problems.append("Vivab lists no containers at the address")
    for container in containers:
        first = container.pickups[0] if container.pickups else None
        print(
            f"  {container.content_type} | {container.container_type} | "
            f"{container.waste} | {container.picture} | {container.frequency} | "
            f"next {first.start if first else '-'}, "
            f"{sum(p.preliminary for p in container.pickups)} preliminary after it"
        )
        if container.waste is Waste.OTHER:
            problems.append(f"Unknown kind of waste: {container.content_type}")
        # A set day should have ordinary days after it.
        if first and not first.is_window and len(container.pickups) == 1:
            problems.append(f"Unknown frequency: {container.frequency}")

    recorded = keys(json.loads(RECORDED.read_text(encoding="utf-8"))["RhServices"])
    if live := keys(raw["RhServices"]):
        if new := live - recorded:
            problems.append(f"New fields: {sorted(new)}")
        if gone := {key for key in recorded - live if "." not in key}:
            problems.append(f"Fields gone: {sorted(gone)}")

    for problem in problems:
        print(f"! {problem}")
    print("OK" if not problems else f"{len(problems)} to look at")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
