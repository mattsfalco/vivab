"""Async client for the pickup schedule of Vivab.

The search on https://vivab.se/återvinning-avfall/hushallsavfall/hämtning-av-hushållsavfall
is a page on minasidor.vivab.info for each kommun, which reads two JSON
endpoints. They are described in docs/API.md.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

import aiohttp

from .const import BASE_URL, KOMMUNS, LOGGER
from .models import Address, Container, Pickup
from .schedule import forecast, parse_next

API_PATH = "/{site}/SimpleWastePickup"

# Large properties take a few seconds to answer.
TIMEOUT = aiohttp.ClientTimeout(total=30)


class VivabError(Exception):
    """Base error of the Vivab client."""


class VivabConnectionError(VivabError):
    """The site could not be reached, or answered with an error."""


def normalize_query(query: str) -> tuple[str, str]:
    """Split what someone typed into a street and a town, as Vivab writes them.

    The search only finds addresses that begin with exactly what is asked for,
    so "Storgatan 10a, 311 31 Falkenberg" becomes ("Storgatan 10 A",
    "Falkenberg"): a space before the house letter, and no postal code.
    """
    street, _, rest = query.partition(",")
    street = re.sub(r"\s+", " ", street).strip()
    street = re.sub(
        r"(\d)\s*([A-Za-zÅÄÖåäö])$",
        lambda m: f"{m.group(1)} {m.group(2).upper()}",
        street,
    )
    town = re.sub(r"\(.*", "", rest)
    town = re.sub(r"[\d\s]+", " ", town).strip()
    return street, town


def parse_address(kommun: str, label: str) -> Address | None:
    """Return the address in "Storgatan 1, FALKENBERG (0012345678)"."""
    match = re.fullmatch(r"(.+?)\s*\(([^()]+)\)\s*", label)
    if match is None:
        return None
    # The town comes after the last comma. A few places have none.
    street, comma, town = match.group(1).rpartition(",")
    if not comma:
        street, town = town, ""
    return Address(
        kommun=kommun,
        building_id=match.group(2).strip(),
        street=re.sub(r"\s+", " ", street).strip(),
        city=re.sub(r"\s+", " ", town).strip(),
    )


def _text(value: Any) -> str | None:
    """Return a text field. Vivab writes a period where it has nothing."""
    if isinstance(value, str) and value.strip(" ."):
        return re.sub(r"\s+", " ", value).strip()
    return None


def _number(value: Any) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return 0


def _container_type(raw: dict[str, Any], description: str | None) -> str:
    """Return the container with its size, like "Kärl 370 liter"."""
    bin_type = raw.get("BinType")
    bin_type = bin_type if isinstance(bin_type, dict) else {}
    kind = _text(bin_type.get("ContainerType")) or ""
    size = _number(bin_type.get("Size"))
    unit = (_text(bin_type.get("Unit")) or "").casefold()
    # The type of a tank is cut off, like "Slamavskil", and a kitchen well has
    # no size, but the description has both: "Slamavskiljare 2 kbm".
    if (_text(raw.get("WasteType")) or "").casefold() == "slam" and description:
        return description
    if size:
        unit = {"l": "liter"}.get(unit, unit)
        return f"{kind} {size:g} {unit}".strip()
    return kind


def is_dormant(raw: dict[str, Any]) -> bool:
    """Return True for a container that Vivab keeps, but doesn't empty."""
    return raw.get("IsActive") is False or (
        _text(raw.get("Description")) or ""
    ).casefold().startswith("vilande")


def parse_container(raw: dict[str, Any], index: int = 0) -> Container:
    """Return a container with its next pickup, and the ordinary ones after."""
    service_id = raw.get("ID")
    description = _text(raw.get("Description"))
    frequency = _text(raw.get("WastePickupFrequency"))
    pickups: list[Pickup] = []
    if (found := parse_next(raw.get("NextWastePickup"))) is not None:
        start, end, weeks = found
        pickups.append(Pickup(start=start, end=end, weeks=weeks))
        if not pickups[0].is_window:
            pickups.extend(
                Pickup.on(day, preliminary=True) for day in forecast(frequency, start)
            )
    return Container(
        id=str(service_id) if service_id else f"container_{index}",
        content_type=_text(raw.get("WasteType")) or "",
        container_type=_container_type(raw, description),
        frequency=frequency,
        subscription=description,
        placement=_text(raw.get("BinDirection")),
        count=int(_number(raw.get("NumberOfBins"))) or 1,
        pickups=tuple(pickups),
    )


class VivabClient:
    """Read the pickup schedule of a property from Vivab."""

    def __init__(
        self, session: aiohttp.ClientSession, base_url: str = BASE_URL
    ) -> None:
        """Initialize the client with the session of Home Assistant."""
        self._session = session
        self._base_url = base_url.rstrip("/")

    async def _request(
        self, method: str, kommun: str, endpoint: str, **kwargs: Any
    ) -> dict[str, Any]:
        path = API_PATH.format(site=KOMMUNS[kommun])
        url = f"{self._base_url}{path}/{endpoint}"
        try:
            async with self._session.request(
                method, url, timeout=TIMEOUT, **kwargs
            ) as resp:
                if resp.status >= 400:
                    raise VivabConnectionError(f"HTTP {resp.status} from {endpoint}")
                body = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise VivabConnectionError(f"Could not reach {endpoint}: {err}") from err
        except ValueError as err:
            raise VivabConnectionError(f"Unexpected answer from {endpoint}") from err
        if not isinstance(body, dict):
            raise VivabConnectionError(f"Unexpected answer from {endpoint}")
        return body

    async def _search_kommun(self, kommun: str, text: str) -> list[Address]:
        """Return the first ten addresses in a kommun that begin with the text."""
        body = await self._request(
            "POST", kommun, "SearchAdress", data={"searchText": text}
        )
        if body.get("Succeeded") is not True:
            raise VivabConnectionError("SearchAdress did not succeed")
        found = (
            parse_address(kommun, label)
            for label in body.get("Buildings") or []
            if isinstance(label, str)
        )
        return [address for address in found if address is not None]

    async def async_search(self, street: str, town: str = "") -> list[Address]:
        """Return the addresses in both kommuns that begin with a street.

        With a town, the addresses there come first. One kommun that doesn't
        answer is only a problem when the other one finds nothing.
        """
        texts = [f"{street}, {town}", street] if town else [street]
        error: VivabConnectionError | None = None
        for text in texts:
            results = await asyncio.gather(
                *(self._search_kommun(kommun, text) for kommun in KOMMUNS),
                return_exceptions=True,
            )
            addresses: list[Address] = []
            for kommun, result in zip(KOMMUNS, results, strict=True):
                if isinstance(result, VivabConnectionError):
                    LOGGER.debug("The search in %s failed: %s", kommun, result)
                    error = result
                elif isinstance(result, BaseException):
                    raise result
                else:
                    addresses.extend(result)
            if addresses:
                return addresses
        if error is not None:
            raise error
        return []

    async def async_containers(self, address: Address) -> list[Container]:
        """Return the containers of an address with their schedules."""
        body = await self._request(
            "GET",
            address.kommun,
            "GetWastePickupSchedule",
            params={"address": address.label},
        )
        services = body.get("RhServices")
        if not isinstance(services, list):
            raise VivabConnectionError("Unexpected answer from GetWastePickupSchedule")
        return [
            parse_container(raw, index)
            for index, raw in enumerate(services)
            if isinstance(raw, dict) and not is_dormant(raw)
        ]
