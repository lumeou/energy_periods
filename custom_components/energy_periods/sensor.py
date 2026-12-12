import logging

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.helpers.event import async_track_state_change_event

from .tariff_engine import get_period
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]

    # sensores fijos que siempre existen
    entities = [
        EnergyConsumptionPeriodSensor(coordinator, entry),
        EnergyConsumptionPriceSensor(coordinator, entry),
        PowerTermPeriodSensor(coordinator, entry),
        PowerTermDailyPriceSensor(coordinator, entry)
    ]

    # Register charges from all tariff ranges, including past and future ones.
    charges = {}
    for tariff in entry.options.get("tariffs", []):
        for charge in tariff.get("standing_charges", []):
            charges[charge["unique_id"]] = charge
    for unique_id, charge in charges.items():
        entities.append(StandingChargeSensor(coordinator, entry, unique_id, charge))

    power_components = {
        (key, period)
        for tariff in entry.options.get("tariffs", [])
        for key in ("prices", "contracted_power")
        for period in tariff.get("power", {}).get(key, {})
    }
    for key, period in sorted(power_components):
        entities.append(PowerTermDataSensor(coordinator, entry, period, key))

    async_add_entities(entities)


class EnergyConsumptionPeriodSensor(SensorEntity):

    def __init__(self, coordinator, entry):
        self.coordinator = coordinator

        self._entry = entry

        self._attr_unique_id = f"{entry.entry_id}_energy_consumption_period"
        self._attr_name = f"{entry.title} Energy Consumption Period"

    @property
    def name(self):
        return self._attr_name

    @property
    def icon(self):
        return "mdi:clock-time-four"
    
    @property
    def native_value(self):
        return self.coordinator.get_current_consumption_period()


class EnergyConsumptionPriceSensor(SensorEntity):

    def __init__(self, coordinator, entry):
        self.coordinator = coordinator

        self._entry = entry

        self._attr_unique_id = f"{entry.entry_id}_energy_consumption_price"
        self._attr_name = f"{entry.title} Energy Consumption Price"

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        sources = {
            tariff["consumption"]["sensor_entity_id"]
            for tariff in self._entry.options.get("tariffs", [])
            if tariff.get("consumption", {}).get("source") == "external_sensor"
        }
        if sources:
            self.async_on_remove(async_track_state_change_event(
                self.hass, sources, self._external_sensor_changed
            ))

    async def _external_sensor_changed(self, event):
        self.async_write_ha_state()

    @property
    def name(self):
        return self._attr_name

    @property
    def icon(self):
        return "mdi:hand-coin"
    
    @property
    def native_value(self):
        return self.coordinator.get_current_consumption_price()

    @property
    def native_unit_of_measurement(self):
        return "€/kWh"
    
    @property
    def state_class(self):
        return SensorStateClass.MEASUREMENT

    @property
    def device_class(self):
        return None


class PowerTermPeriodSensor(SensorEntity):

    def __init__(self, coordinator, entry):
        self.coordinator = coordinator

        self._entry = entry

        self._attr_unique_id = f"{entry.entry_id}_power_term_period"
        self._attr_name = f"{entry.title} Power Term Period"

    @property
    def name(self):
        return self._attr_name

    @property
    def icon(self):
        return "mdi:clock-time-four"
    
    @property
    def native_value(self):
        return self.coordinator.get_current_power_period()


class PowerTermDailyPriceSensor(SensorEntity):

    def __init__(self, coordinator, entry):
        self.coordinator = coordinator

        self._entry = entry

        self._attr_unique_id = f"{entry.entry_id}_power_term_daily_price"
        self._attr_name = f"{entry.title} Power Term Daily Price"

    @property
    def name(self):
        return self._attr_name

    @property
    def icon(self):
        return "mdi:hand-coin"
    
    @property
    def native_value(self):
        return self.coordinator.get_daily_power_price()

    @property
    def native_unit_of_measurement(self):
        return "€/day"
    
    @property
    def state_class(self):
        return SensorStateClass.MEASUREMENT

    @property
    def device_class(self):
        return None


class PowerTermDataSensor(SensorEntity):
    """Expose the configured per-period power price or contracted power."""

    def __init__(self, coordinator, entry, period: str, key: str):
        self.coordinator = coordinator
        self._period = period
        self._key = key
        component = "power_price" if key == "prices" else "contracted_power"
        self._attr_unique_id = f"{entry.entry_id}_{component}_{period}"
        label = "Power Price" if key == "prices" else "Contracted Power"
        self._attr_name = f"{entry.title} {label} {period}"

    @property
    def native_value(self):
        return self.coordinator.get_active_power_tariff().get(self._key, {}).get(self._period)

    @property
    def native_unit_of_measurement(self):
        return "€/kW/day" if self._key == "prices" else "kW"

    @property
    def state_class(self):
        return SensorStateClass.MEASUREMENT


class StandingChargeSensor(SensorEntity):

    def __init__(self, coordinator, entry, charge_id: str, fallback_config: dict):
        self.coordinator = coordinator
        self._entry = entry
        self._charge_id = charge_id
        self._fallback_config = fallback_config

        # El unique_id de HA debe ser único globalmente. Usamos el id de la entrada + el del cargo
        self._attr_unique_id = f"{entry.entry_id}_standing_charge_{charge_id}"

    @property
    def _charge_config(self):
        """Atajo interno para obtener la configuración actual de la tarifa activa."""
        return self.coordinator.get_current_standing_charge_by_id(self._charge_id) or {}

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        sources = {
            charge["sensor_entity_id"]
            for tariff in self._entry.options.get("tariffs", [])
            for charge in tariff.get("standing_charges", [])
            if charge["unique_id"] == self._charge_id
            and charge.get("source") == "external_sensor"
        }
        if sources:
            self.async_on_remove(async_track_state_change_event(
                self.hass, sources, self._external_sensor_changed
            ))

    async def _external_sensor_changed(self, event):
        self.async_write_ha_state()

    @property
    def name(self):
        name_prefix = self._entry.title
        charge_name = (self._charge_config or self._fallback_config).get("name", self._charge_id.replace("_", " ").title())
        return f"{name_prefix} {charge_name}"

    @property
    def icon(self):
        return (self._charge_config or self._fallback_config).get("icon", "mdi:cash")

    @property
    def native_value(self):
        config = self._charge_config
        if config.get("source") == "external_sensor":
            return self.coordinator.get_external_sensor_value(
                config, config.get("unit_of_measurement", "€/day")
            )
        return config.get("value")

    @property
    def native_unit_of_measurement(self):
        return (self._charge_config or self._fallback_config).get("unit_of_measurement", "€/day")

    @property
    def state_class(self):
        return (self._charge_config or self._fallback_config).get("state_class", "measurement")