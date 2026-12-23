# The schedule of Vivab

The search on [Hämtning av hushållsavfall](https://vivab.se/återvinning-avfall/hushallsavfall/hämtning-av-hushållsavfall) is a page on minasidor.vivab.info, one for each kommun. It is not documented by Vivab, so this is what it was seen to do in December 2026. The names, numbers and dates below are invented.

| Kommun | Base |
| --- | --- |
| Falkenberg | `https://minasidor.vivab.info/FutureWebFalken/SimpleWastePickup` |
| Varberg | `https://minasidor.vivab.info/FutureWebVarberg/SimpleWastePickup` |

No key, cookie or login is needed.

## SearchAdress

The addresses that begin with a text. The endpoint is spelled with one d.

```
POST SearchAdress
Content-Type: application/x-www-form-urlencoded

searchText=Exempelvägen 12
```

```json
{
  "Succeeded": true,
  "Buildings": ["Exempelvägen 12 A, EXEMPELBY (100001)"]
}
```

- It gives at most ten addresses, and doesn't say when there are more.
- Upper and lower case are the same, but the text has to be the very beginning of the address.
- House letters have a space before them: `12a` finds nothing, `12 A` does. The integration puts the space in.
- `Exempelvägen 12 A, Exempelby` works too, with the whole street and number. Postal codes and the number in brackets find nothing.
- A few addresses have no town.
- Two properties can have the same address. The number in brackets tells them apart.

## GetWastePickupSchedule

The containers at an address, with the next pickup of each.

```
GET GetWastePickupSchedule?address=Exempelvägen 12 A, EXEMPELBY (100001)
```

```json
{
  "RhServices": [
    {
      "ID": 100003,
      "WasteType": "Mat",
      "NextWastePickup": "2026-12-23",
      "WastePickupFrequency": "Torsdag jämn vecka",
      "BinType": {"Size": 140.0, "Unit": "L", "ContainerType": "Kärl"},
      "NumberOfBins": 1.0,
      "Description": "...",
      "BinDirection": null,
      "IsActive": true
    }
  ]
}
```

A whole answer is in [tests/fixtures/schedule.json](../tests/fixtures/schedule.json).

- Only the number in brackets is used. Without brackets the answer is an error page with status 500, and an unknown number gives an empty list.
- `WasteType` has been seen as `Fyrfack 1`, `Fyrfack 2`, `Hushåll`, `Mat`, `Trädgård`, `Slam`, `Fett` and `Stad`.
- `NextWastePickup` is a day (`2027-01-08`), a week (`v39 Sep 2027`), or nothing: an empty text or `0001-01-01 00:00:00`.
- A container with a description that begins with `Vilande` is dormant: it is kept in the register but not emptied, and the integration leaves it out.
- The `ContainerType` of a tank is cut off (`Slamavskil`). The description has all of it: `Slamavskiljare 2 kbm`.

### The dates after the next one

The answer has no other dates. They are worked out from `WastePickupFrequency`, for a year ahead:

| Frequency | What it means |
| --- | --- |
| `Torsdag jämn vecka`, `Torsdag udda vecka` | Every even or odd ISO week |
| `Måndag och torsdag varje vecka` | Both days, every week |
| `Torsdag var 4:e vecka startvecka 2` | Every fourth week, counted from week 2 |
| `... v15-v39` | Only in those weeks |

2026 has a week 53. Vivab skips it for everything that isn't emptied every week, so there are three weeks between week 52 and week 2.

The next pickup is moved by Vivab around holidays, but the ones after it aren't known to be moved until they are next. So they are marked as preliminary everywhere.

## DownloadWastePickup

The page also has a PDF with the dates to the end of the calendar year, at `DownloadWastePickup?searchAdress=...`. The integration doesn't use it: in December it had next to nothing in it.
