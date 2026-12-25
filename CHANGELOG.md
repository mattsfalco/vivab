# Changelog

## 1.1.0

- The integration has a new ID, `vivab_waste_pickups`, and the cards are `vivab-waste-pickups-card` and `vivab-waste-pickups-bin-card`. If you installed 1.0.0 or 1.0.1, remove the integration first, install this version, and set up your address again.

## 1.0.1

- The integration and its cards are now called Vivab Waste Pickups. Entity IDs, automations and cards on your dashboards stay as they are.

## 1.0.0

The first version, for Falkenberg and Varberg.

- A sensor for each bin and tank with its next pickup, and one for the next pickup of anything.
- Pickup today, pickup tomorrow, and pickup soon.
- A calendar with a year of pickups. Vivab only tells the next one, so the later dates are worked out from the frequency, and marked as preliminary.
- An event when Vivab moves a date, or adds or takes away a container.
- Two dashboard cards, with a drawing of every container.
- English and Swedish.
