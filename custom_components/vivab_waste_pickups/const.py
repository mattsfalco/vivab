"""Constants for the Vivab Waste Pickups integration."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Final

DOMAIN: Final = "vivab_waste_pickups"
# Same as in manifest.json and the card, which a test checks.
VERSION: Final = "1.1.0"
LOGGER = logging.getLogger(__package__)

BASE_URL: Final = "https://minasidor.vivab.info"
SCHEDULE_URL: Final = (
    "https://vivab.se/%C3%A5tervinning-avfall/hushallsavfall/"
    "h%C3%A4mtning-av-hush%C3%A5llsavfall"
)

# The two kommuns of Vivab, each with a schedule search of its own.
KOMMUNS: Final = {
    "falkenberg": "FutureWebFalken",
    "varberg": "FutureWebVarberg",
}

CONF_QUERY: Final = "query"
CONF_KOMMUN: Final = "kommun"
CONF_BUILDING_ID: Final = "building_id"
CONF_STREET: Final = "street"
CONF_CITY: Final = "city"
CONF_PICTURES: Final = "pictures"
CONF_ADVANCE_DAYS: Final = "advance_days"
CONF_SELECTION: Final = "selection"

DEFAULT_PICTURES: Final = True
# How many days before a pickup the reminder starts. 0 is on the day itself.
DEFAULT_ADVANCE_DAYS: Final = 1
MAX_ADVANCE_DAYS: Final = 14

# Vivab moves pickups around holidays. Asking four times a day picks up a
# change the same day, and goes easy on the site.
UPDATE_INTERVAL: Final = timedelta(hours=6)

# How many upcoming pickups the sensors list for the card. A year of weekly
# pickups fits, and the list is left out of the recorder.
MAX_LISTED_PICKUPS: Final = 60

# Where the card and the container pictures are served.
URL_BASE: Final = f"/{DOMAIN}"
CARD_FILENAME: Final = "vivab-waste-pickups-card.js"
IMAGES_URL: Final = f"{URL_BASE}/images"
