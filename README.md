# Vivab Waste Pickups for Home Assistant

Know when Vivab empties your bins and tanks in Falkenberg and Varberg: a calendar, a sensor per container, a reminder the evening before, and a dashboard card with a drawing of every container.

It reads the same schedule as [Hämtning av hushållsavfall](https://vivab.se/återvinning-avfall/hushallsavfall/hämtning-av-hushållsavfall) on vivab.se. The two four-compartment bins, food waste, residual waste, garden waste, septic tanks, closed tanks, and grease traps are all known.

Vivab only tells the **next** pickup of each container. The dates after it are worked out from how often the container is emptied, and are marked as [preliminary](#preliminary-dates).

This is an unofficial integration. It is not made, endorsed, or supported by Vivab. The Vivab name belongs to its owner, and is only used to say which collection service this works with. It reads the website of Vivab, so a change to that site can break it.

<img src="https://raw.githubusercontent.com/mattsfalco/vivab/main/docs/images/card.png" alt="The card in English with a light theme, and in Swedish with a dark theme: a reminder to put out both four-compartment bins tonight, a tile for each container, the coming pickups, and a month calendar." width="760">

## What you get

Every address becomes a device with these entities:

| Entity | Type | What it shows |
| --- | --- | --- |
| Next pickup | Sensor (date) | The next day anything is emptied, and what |
| Food waste, Residual waste, … | Sensor (date) | One per container: its next emptying, or the first day of a window for sludge |
| Pickup today | Binary sensor | On when something is emptied today |
| Pickup tomorrow | Binary sensor | On the day before: time to put the bins out |
| Pickup soon | Binary sensor | On from the day before a pickup through the day itself. Choose how many days ahead in the [options](#options) |
| Pickups | Calendar | Every pickup as an all-day event, a year ahead |
| Schedule changes | Event | Fires when Vivab moves a date, or adds or takes away a container |

The sensors of the containers are named after what they hold:

| English | Swedish | Vivab calls it | Drawing |
| --- | --- | --- | --- |
| Four-compartment bin 1 | Fyrfackskärl 1 | Fyrfack 1 | Bin for food waste, residual waste, newspapers and coloured glass |
| Four-compartment bin 2 | Fyrfackskärl 2 | Fyrfack 2 | Bin for plastic, paper and metal packaging, and clear glass |
| Food waste | Matavfall | Mat | Brown bin |
| Residual waste | Restavfall | Hushåll | Blue bin, or a 660 litre container |
| Garden waste | Trädgårdsavfall | Trädgård | Grey bin with a leaf |
| Sludge emptying | Slamtömning | Slam | Septic tank, closed tank, small treatment plant, or phosphorus trap |
| Grease trap | Fettavskiljare | Fett | Grease trap |
| Latrine | Latrin | | Latrine container |

Latrine, small treatment plants, and phosphorus traps were not seen at any of the addresses this was tried with, so they are a guess at how Vivab writes them. Something the integration doesn't know still gets a sensor, with the name Vivab has for it.

When an address has two containers of the same kind, like a septic tank and a closed tank, the container is added to the name: **Sludge emptying (Sluten tank 4 kbm)**.

Every container sensor has these attributes, for templates and the card:

| Attribute | Example | What it is |
| --- | --- | --- |
| `days_until` | `2` | Days until the next emptying. 0 on the day, and during a window |
| `preliminary` | `false` | If the date is worked out, and not yet told by Vivab |
| `content_type` | `Mat` | What Vivab calls the waste |
| `container_type` | `Kärl 140 liter` | The container and its size |
| `container_id` | `100003` | The number Vivab has for the container |
| `waste` | `food_waste` | The kind of waste, the same in every language |
| `contents` | `food_waste`, `newspapers`, … | What goes in a four-compartment bin |
| `picture` | `bin-brown` | The drawing of the container |
| `volume` | `140 l` | The size of the container, in liters or cubic meters |
| `count` | `1` | How many there are |
| `frequency` | `Torsdag jämn vecka` | How often it is emptied |
| `subscription` | `Helårshämtning …` | The subscription, as Vivab describes it |
| `placement` | | Where the container stands, when Vivab says |
| `last_day`, `weeks` | `2027-03-21`, `v. 11 2027` | The last day and the week, for sludge |
| `pickups` | | The coming dates, and which are preliminary |

The integration and the card follow the language of Home Assistant, in English and Swedish.

<!-- ha-marketplace:exclude-start -->
## Installation

Needs Home Assistant 2026.11 or newer.

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=mattsfalco&repository=vivab&category=integration)

1. Select the badge above, and add the repository.
2. Download **Vivab Waste Pickups**.

To install it by hand, copy `custom_components/vivab_waste_pickups` to the `custom_components` folder in your Home Assistant configuration folder, and restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Set up

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=vivab_waste_pickups)

Or go to **Settings** > **Devices & services** > **Add integration**, and search for **Vivab Waste Pickups**.

Type your address. Both kommuns are searched:

| You type | What happens |
| --- | --- |
| `Storgatan 10 A` | The address is found, with its town and kommun |
| `storgatan 10a, 311 31 Falkenberg` | The house letter, the postal code, and the town are understood too |
| `Storgatan` | You get a list to pick from, at most ten per kommun |
| `Storgatan 4, Träslövsläge` | Only the one in that town |

Nothing is added before you have seen it: the last step shows the address Vivab found, and what is emptied there with the next dates. If it isn't yours, select **No, search again**. The list of addresses has **None of these, search again** too.

Vivab only finds addresses that begin with exactly what you typed, so check the spelling when yours is missing. When two properties share an address, the list shows the number Vivab has for each in brackets.

Add the integration again for another address, like a summer house.

To change the address, after a move, select **Reconfigure** on the integration. The calendar and the sensors of the address keep their entity IDs, so automations go on working. The containers at the new address get new sensors.

### Options

**Days before a pickup to be reminded**: when **Pickup soon** turns on, and when the reminder on the card starts. 1 by default, the day before, and up to 14. With 0 the reminder is only shown on the day. **Pickup today** and **Pickup tomorrow** stay the same.

**Show pictures of the containers**: the sensors of the containers show their drawing instead of an icon, in the entity list and on any card. On by default.

## Dashboard cards

The integration comes with two cards. Home Assistant loads them by itself, so there is no dashboard resource to add. Edit a dashboard, select **Add card**, and search for **Vivab Waste Pickups**.

### The address

A reminder the evening before, a tile per container with its drawing and a countdown, the coming pickups, and a month calendar. Select a container to see its history, and a day in the calendar to see what happens then.

```yaml
type: custom:vivab-waste-pickups-card
device_id: ""          # optional, the first address when empty
title: ""              # optional, the street when empty
show_header: true      # optional
show_banner: true      # optional, the reminder
layout: tiles          # optional: tiles, list, or none
upcoming: 5            # optional, how many coming days to list; 0 hides the list
show_calendar: false   # optional, a month calendar
hide:                  # optional, containers not to show
  - sensor.storgatan_10_a_garden_waste
```

The reminder shows the day before a pickup, or [as many days before as you choose](#options), on the day itself, and while a window for sludge is on:

| When | Reminder |
| --- | --- |
| The day before | **Tomorrow: Four-compartment bin 1.** Put the bins out tonight, with the wheels towards the road: they are emptied from 06:00. |
| The day before a tank is emptied | **Tomorrow: Sludge emptying.** Make sure the lid is free and easy to reach from the first day. |
| On the day | **Today: Four-compartment bin 1.** Before 06:00 it adds: Put the bins out now, with the wheels towards the road: they are emptied from 06:00. |
| Earlier, if you chose more days in the [options](#options) | **In 3 days: Four-compartment bin 1.** Thu, Jan 14 |
| During a window | **This week: Sludge emptying.** Emptied on any day up to and including Sun, Mar 21. |

### One container

A small card for one bin or tank, for a sections dashboard.

```yaml
type: custom:vivab-waste-pickups-bin-card
entity: sensor.storgatan_10_a_sludge_emptying
name: ""               # optional, the name of the entity when empty
```

<img src="https://raw.githubusercontent.com/mattsfalco/vivab/main/docs/images/card-list.png" alt="The card with its containers as a list, during the week a tank is emptied, and two single-container cards." width="760">

### The drawings

Every container type has its own drawing, in blue, with the Swedish sorting signs. They are served by Home Assistant at `/vivab_waste_pickups/images/<picture>.svg`, so you can use them in other cards too, with the `picture` attribute of a sensor.

<img src="https://raw.githubusercontent.com/mattsfalco/vivab/main/docs/images/containers.png" alt="The thirteen drawings: the two four-compartment bins, bins for food waste, residual waste, garden waste and other waste, a 660 litre container, a latrine container, a septic tank, a closed tank, a small treatment plant, a phosphorus trap, and a grease trap." width="760">

## Automations

Put the bins out, the evening before:

```yaml
alias: Put the bins out
triggers:
  - trigger: time
    at: "19:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.storgatan_10_a_pickup_tomorrow
    state: "on"
actions:
  - action: notify.mobile_app_my_phone
    data:
      title: Put the bins out
      message: >
        Tomorrow: {{ state_attr('binary_sensor.storgatan_10_a_pickup_tomorrow',
        'content_types') | join(' and ') }}
```

The same, from the calendar. Pickups are all-day events that start at midnight, so an offset of five hours is seven in the evening before:

```yaml
alias: Pickup tomorrow
triggers:
  - trigger: calendar
    event: start
    entity_id: calendar.storgatan_10_a_pickups
    offset: "-5:00:00"
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: "Tomorrow: {{ trigger.calendar_event.summary }}"
```

A week before the septic tank is emptied:

```yaml
alias: Septic tank next week
triggers:
  - trigger: template
    value_template: >
      {{ state_attr('sensor.storgatan_10_a_sludge_emptying', 'days_until') == 7 }}
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: The septic tank is emptied next week. Make sure the lid is free.
```

When Vivab changes the schedule:

```yaml
alias: The schedule changed
triggers:
  - trigger: state
    entity_id: event.storgatan_10_a_schedule_changes
    not_from: unavailable
conditions:
  - condition: template
    value_template: "{{ trigger.to_state.state not in ['unavailable', 'unknown'] }}"
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: >
        {% set event = trigger.to_state.attributes %}
        {% if event.event_type == 'schedule_changed' %}
          {{ event.content_type }}: new dates {{ event.added | join(', ') }},
          no longer {{ event.removed | join(', ') }}.
        {% elif event.event_type == 'container_added' %}
          New container: {{ event.content_type }}, {{ event.container_type }}.
        {% else %}
          Container taken away: {{ event.content_type }}, {{ event.container_type }}.
        {% endif %}
```

## Preliminary dates

Vivab gives one date per container: the next one. A calendar with a single pickup in it isn't much use, so the integration works out the rest of the year from the frequency, like *Torsdag jämn vecka*, every Thursday in an even week.

- The next date of each container is the one Vivab has told, holidays included.
- The dates after it are the ordinary days. Around holidays Vivab moves pickups by a day or so, and that is only known when the pickup is the next one.
- They are marked: `preliminary` in the attributes, a note in the calendar and the list on the card, and a hollow dot in its month calendar.
- When Vivab then tells another date than the ordinary one, **Schedule changes** fires.
- Sludge has only its next week, and a frequency the integration doesn't understand gives only the next date.

## Good to know

- Vivab empties the bins from 06:00, and asks for them to stand with the wheels and the handle towards the road. **Pickup tomorrow** is on all the day before, for a reminder in the evening.
- Sludge is not emptied on a set day, but on some day in a week. The sensor shows the first day, and stays on it until the week is over. **Pickup tomorrow** turns on the day before the week starts, and **Pickup soon** stays on until it is over.
- The schedule is read every six hours. The countdowns move at midnight, without asking Vivab again.
- When your bins are swapped for four-compartment bins, the sensors of the old bins go away, the new bins get sensors of their own, and **Schedule changes** fires for each. Automations that used the old sensors need the new ones.
- Containers that are dormant (*vilande*) are left out until they are in use again.
- If Vivab lists nothing at the address twice in a row, a repair asks you to check it.
- Your address is only sent to minasidor.vivab.info, the site of Vivab. The diagnostics of the integration leave out the address and the number Vivab has for it.
- How the site works is described in [docs/API.md](https://github.com/mattsfalco/vivab/blob/main/docs/API.md).

## Remove

Remove the integration from **Settings** > **Devices & services**, and then remove it in the Marketplace. If you used the cards, also remove them from your dashboards.

## Related

For Botkyrka, Haninge, Huddinge, Nynäshamn, and Salem there is [SRV återvinning](https://github.com/mattsfalco/srv-atervinning), which this is built on.

## Development

```sh
python -m pip install -r requirements_test.txt
python -m pytest
node --test tests/card.test.mjs
```

The tests use an answer like those of Vivab, with an invented address. To check the integration against the site itself, copy `.env.example` to `.env`, which git ignores, put in a real address, and run `python script/live_check.py`. It finds the address like the setup does, lists its containers, and reports a waste or a frequency the integration doesn't know, or a field Vivab has added or taken away.

To release a new version, change it in `manifest.json`, `const.py` and the card, write what is new under a heading with the version in [CHANGELOG.md](https://github.com/mattsfalco/vivab/blob/main/CHANGELOG.md), and merge it to `main`. When the tests and the validation have passed there, the release is published by itself.

The drawings are made by `script/generate_images.py`. Change it, and run it again, rather than editing the SVG files.

If you like the integration, you can [buy me a coffee](https://www.buymeacoffee.com/mattsfalco).
