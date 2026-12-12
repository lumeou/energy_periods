# ⚡️ Energy Periods Tariff Engine (Home Assistant)

A custom integration that provides tariff data based on schedules, holidays and optional external Home Assistant sensors.

## ✨ Core Capabilities

The integration can model several components of an electricity tariff:

*   **Multi-Tariff Support**: Supports defining and tracking different rate components within a single structure (e.g., **Consumption Rate**, **Peak/Power Rate**, and **Standing Charges**).
*   **Time-Based Periodization**: Determines the current energy period (e.g., Peak, Off-Peak) based on highly configurable schedules for both **Working Days** and **Non-Working Days**.
*   **Tariff data**: Exposes:
    *   Current Energy Consumption Price (€/kWh).
    *   Daily Power Cost estimate (based on contracted power levels and rates).
    *   Standing charge values, including values from external sensors.
*   **History**: Rebuilds hourly long-term statistics from configured tariffs and available external sensor statistics.
*   **Flexible Data Ingestion**: Connects to multiple external holiday sources via the **iCalendar (ICS)** standard, ensuring reliable holiday awareness regardless of the provider's method.
*   **Robust Validation Layer**: Includes a rigorous configuration validation process that ensures all loaded tariff data adheres to strict schemas, preventing runtime errors due to malformed setup.

## 🛰️ Sensors & Entities Provided

The integration exposes comprehensive sensor data for easy monitoring:

* **Energy Consumption**
    * `sensor.energy_consumption_period`: The currently active energy consumption period (e.g., 'Peak', 'Off-Peak').
    * `sensor.energy_consumption_price`: Real-time cost of consumption (€/kWh).
* **Power Term**
    * `sensor.power_term_period`: The currently active power term period.
    * `sensor.power_term_daily_price`: Estimated daily operational power cost.
    * Per-period power prices and contracted power values.
* **Standing Charges** (Static or Dynamic)
    * `sensor.standing_charge_[name]`: Sensors for each configured standing charge.
    * **Static**: Fixed values (e.g., meter rental)
    * **Dynamic**: Values from external sensors (e.g., excess compensation)
* **Calendar & Holidays**
    * `binary_sensor.is_weekend`: True if today is a weekend.
    * `binary_sensor.is_holiday`: Active status flag for public holidays.
    * `binary_sensor.non_working_day`: True if the day is a non-working day (weekend or holiday).

## 🛠️ Technical Details & Architecture

### 🧠 Decision Logic
The `tariff_engine` operates on a hierarchical evaluation process:
* **Day Type Determination**: It first identifies if the current day is a `Working Day` or a `Non-Working Day` (Weekend or Public Holiday fetched via ICS).
* **Temporal Matching**: It scans the corresponding schedule for the identified day type to find the active time block.
* **Fallback Safety**: If no specific block matches, it gracefully reverts to a pre-configured `fallback` period to ensure continuous monitoring.

### 🔄 Data Orchestration
To maintain high performance and stability within Home Assistant:
* **Asynchronous Ingestion**: Holiday data is fetched asynchronously from external iCalendar (ICS) sources.
* **State Management**: Uses the `DataUpdateCoordinator` pattern to centralize data updates, ensuring all sensors stay synchronized and reducing redundant network requests.

### 📋 Configuration Schema
The integration uses a highly flexible, JSON-based schema that supports **date-range-based evolution**. This allows you to plan future tariff changes in advance within a single configuration.

The schema is structured into three main layers:
* **Consumption Layer**: Defines time-based periods and prices (€/kWh), or uses an external price sensor.
* **Power Layer**: Manages power term periods, prices, and contracted power levels.
* **Standing Charges**: Allows for both **static** and **dynamic** values:
  - **Static**: Fixed values (e.g., meter rental fee)
  - **Dynamic**: Real-time values from external Home Assistant sensors (e.g., excess compensation pricing, dynamic tariffs)

For a complete guide, including full JSON structure and practical examples, please refer to [README_TARIFFS.md](./README_TARIFFS.md).

## Development

Set up the pinned development environment and run the available checks using
[`DEVELOPMENT.md`](./DEVELOPMENT.md).

---

### 🚀 Roadmap
* Manage multiple holiday sources through the configuration flow.
* Support additional rate models.