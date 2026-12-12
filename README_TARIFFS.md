# Tariffs Configuration

This document explains how to configure dynamic tariffs using JSON files with date-based ranges.

## Overview

The Energy Periods integration supports **tariff configurations with date ranges**, allowing you to:

- Define different periods and prices for different time periods
- Plan price changes in advance
- Manage tariff evolution over time
- Use a single JSON file for all your tariff configurations

## File Format

### Tariffs With Date Ranges

```json
[
  {
    "from_date": "2025-01-01",
    "to_date": "2025-12-31",
    "consumption": {
      "periods": { ... },
      "prices": { ... }
    },
    "power": {
      "periods": { ... },
      "prices": { ... },
      "contracted_power": { ... }
    },
    "standing_charges": [ ... ]
  },
  {
    "from_date": "2026-01-01",
    "to_date": null,
    "consumption": {
      "periods": { ... },
      "prices": { ... }
    },
    "power": {
      "periods": { ... },
      "prices": { ... },
      "contracted_power": { ... }
    },
    "standing_charges": [ ... ]
  }
]
```

**Key points:**
- `from_date`: When this tariff becomes active (format: `YYYY-MM-DD`)
- `to_date`: When this tariff expires (format: `YYYY-MM-DD` or `null` for open-ended)
- `consumption`: Define periods and prices, or use an external price sensor
- `power`: To define power term tariff, by defining periods and prices plus contracted power for each period
- `periods`: Time-based periods definition (working_day, non_working_day, fallback)
- `prices`: Price mappings for each period type
- `standing_charges`: List of additional values, static or from external sensors

## Configuration Examples

### Example 1: Single Tariff

```json
[
  {
    "from_date": null,
    "to_date": null,
    "consumption": {
      "periods": {
        "working_day": [
          {"start": "00:00", "end": "08:00", "type": "valle"},
          {"start": "08:00", "end": "22:00", "type": "punta"},
          {"start": "22:00", "end": "00:00", "type": "llano"}
        ],
        "non_working_day": [
          {"start": "00:00", "end": "00:00", "type": "valle"}
        ],
        "fallback": {"type": "valle"}
      },
      "prices": {
        "valle": 0.08,
        "llano": 0.11,
        "punta": 0.19
      }
    },
    "power": {
      "periods": {
          "working_day": [
              {"start": "00:00", "end": "08:00", "type": "valle"},
              {"start": "08:00", "end": "00:00", "type": "punta"}
          ],
          "non_working_day": [
              {"start": "00:00", "end": "00:00", "type": "valle"}
          ],
          "fallback": {
              "type": "valle"
          }
      },
      "prices": {
          "punta": 0.11,     # €/kW día P1
          "valle": 0.03      # €/kW día P2
      },
      "contracted_power": {
          "punta": 4.6,      # kW P1
          "valle": 4.6       # kW P2
      }
    }
  }
]
```

### Example 2: Multiple Tariffs with Date Ranges

See `TARIFFS_EXAMPLE.json` for a complete example with:
- 2025 pricing
- 2026 pricing (different rates)
- Automatic switching on Jan 1, 2026

### Example 3: External price and export compensation

In an existing tariff entry, retain the usual `power` configuration and replace
`consumption` and `standing_charges` as appropriate:

```json
{
  "consumption": {
    "source": "external_sensor",
    "sensor_entity_id": "sensor.pvpc_price"
  },
  "standing_charges": [
    {
      "name": "Meter rental",
      "unique_id": "meter_rent",
      "value": 0.027,
      "unit_of_measurement": "€/day"
    },
    {
      "name": "Export compensation",
      "unique_id": "export_compensation",
      "source": "external_sensor",
      "sensor_entity_id": "sensor.export_price",
      "unit_of_measurement": "€/kWh"
    }
  ]
}
```

External consumption uses `€/kWh`; `periods` may optionally be provided for
period detection, but `prices` cannot be combined with an external sensor.
An external standing charge requires an explicit unit and cannot also have
`value`. Source sensor units must match exactly; no conversion is performed.
Unavailable, non-numeric or mismatched sources yield an unknown value.
Values, including tax percentages, are exposed without applying billing rules.
Per-period power prices and contracted power are exposed separately and their
hourly statistics can be rebuilt. The existing daily power sensor retains its
contracted-power calculation.

The history rebuild copies available hourly long-term statistics from the
external sensor for each applicable tariff range. The source must have recorded
hourly statistics with a mean and the matching unit. Missing or incompatible
hours are skipped and logged; existing target statistics for those hours are
not deleted. It cannot recover data that the source did not record.

## How to Use

1. **Prepare your JSON file**
   - Copy `TARIFFS_EXAMPLE.json` as a starting point
   - Modify periods and prices as needed
   - Ensure valid JSON syntax

2. **Import in Home Assistant**
   - Open Energy Periods integration options
   - Click "📋 Import tariffs"
   - Upload your JSON file
   - Accept and save

3. **Verification**
   - The integration will validate the configuration
   - Error messages will indicate what's wrong (if any)
   - Once saved, it takes effect immediately

## Validation Rules

The JSON is validated for:

- ✅ Valid JSON syntax
- ✅ Required fields: `consumption` and `power`; scheduled tariffs require `periods` and `prices`
- ✅ External consumption and standing charges require a valid sensor ID
- ✅ Tariff dates format (YYYY-MM-DD or null)
- ✅ Period time format (HH:MM)
- ✅ No overlapping periods within a day type
- ✅ Price values are positive numbers

## Date Range Logic

### How tariffs are selected

For any given date, the integration finds the **first tariff** where:
- `from_date` is `null` OR date >= `from_date`
- AND `to_date` is `null` OR date <= `to_date`

### Examples

```
from_date: "2024-01-01", to_date: "2024-12-31"
→ Active from Jan 1, 2024 through Dec 31, 2024

from_date: "2025-01-01", to_date: null
→ Active from Jan 1, 2025 onwards (no end date)

from_date: null, to_date: null
→ Always active (default)
```

### Overlapping dates (unusual case)

If tariffs overlap:
```
Tariff A: 2024-01-01 to 2024-12-31
Tariff B: 2024-06-01 to 2025-12-31
```

On June 15, 2024: **Tariff A is used** (first match in array order)

**Recommendation:** Avoid overlaps or use non-overlapping ranges.

## Troubleshooting

### "Invalid JSON format"
- Check JSON syntax (use a JSON validator)
- Ensure proper quotes and commas

### "Invalid configuration structure"
- Missing `consumption` or `power` keys
- Missing `periods` or `prices` keys
- Initial object is not an array or is an empty array

### "Periods cannot overlap"
- Check time ranges in each tariff's periods
- Example issue: `"08:00" → "10:00"` overlaps with `"09:00" → "12:00"` (should be `"08:00" → "10:00"` and `"10:00" → "12:00"`)

### Price not applied
- Verify period type name matches between periods and prices
- Check date ranges with `from_date` and `to_date`

## Period Types Guide

Period types are customizable (common examples):

- **valle** (valley): Low cost period
- **punta** (peak): High cost period
- **llano** (flat): Medium cost period
- Custom names allowed (must be defined in both periods and prices)

## Notes

- Tariff changes take effect immediately (no service restart needed)
- Backfill service respects the tariff valid at each historical date
- Configuration is validated before being saved
