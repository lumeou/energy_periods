"""Focused tests for external tariff sources, without requiring a running HA."""

import asyncio
import importlib.util
import sys
import types
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch


ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "energy_periods"
PACKAGE = "_energy_periods_test"


def load_module(name):
    spec = importlib.util.spec_from_file_location(f"{PACKAGE}.{name}", ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class ExternalSensorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = [
            "homeassistant", "homeassistant.components", "homeassistant.components.recorder",
            "homeassistant.components.sensor", "homeassistant.helpers.event",
            "homeassistant.components.recorder.models", "homeassistant.components.recorder.statistics",
            "homeassistant.helpers", "homeassistant.helpers.update_coordinator",
            "homeassistant.helpers.entity_registry", "homeassistant.util", "homeassistant.util.dt",
        ]
        modules = {name: types.ModuleType(name) for name in names}
        package = types.ModuleType(PACKAGE)
        package.__path__ = [str(ROOT)]
        modules[PACKAGE] = package
        class SensorEntity:
            async def async_added_to_hass(self):
                pass

            def async_on_remove(self, remove):
                self.remove = remove

            def async_write_ha_state(self):
                self.written = True

        modules["homeassistant.components.sensor"].SensorEntity = SensorEntity
        modules["homeassistant.components.sensor"].SensorStateClass = SimpleNamespace(MEASUREMENT="measurement")
        modules["homeassistant.helpers.event"].async_track_state_change_event = Mock(return_value=lambda: None)
        modules["homeassistant.helpers.update_coordinator"].DataUpdateCoordinator = object
        models = modules["homeassistant.components.recorder.models"]
        models.StatisticData = dict
        models.StatisticMetaData = dict
        models.StatisticMeanType = SimpleNamespace(ARITHMETIC="arithmetic")
        recorder = modules["homeassistant.components.recorder"]
        recorder.get_instance = Mock()
        statistics = modules["homeassistant.components.recorder.statistics"]
        statistics.async_import_statistics = Mock()
        statistics.get_metadata = Mock()
        statistics.statistics_during_period = Mock()
        dt = modules["homeassistant.util.dt"]
        dt.parse_date = date.fromisoformat
        dt.as_utc = lambda value: value.astimezone(timezone.utc)
        dt.as_local = lambda value: value.astimezone(timezone.utc)
        dt.start_of_local_day = lambda day: datetime.combine(day, datetime.min.time(), timezone.utc)
        dt.utcnow = lambda: datetime(2026, 1, 4, tzinfo=timezone.utc)
        cls.modules_patch = patch.dict(sys.modules, modules)
        cls.modules_patch.start()
        cls.engine = load_module("tariff_engine")
        cls.coordinator = load_module("coordinator")
        load_module("const")
        cls.history = load_module("history")
        cls.sensor = load_module("sensor")

    @classmethod
    def tearDownClass(cls):
        for name in list(sys.modules):
            if name.startswith(f"{PACKAGE}."):
                del sys.modules[name]
        cls.modules_patch.stop()

    def test_external_configuration_and_invalid_sources(self):
        entry = {
            "consumption": {"source": "external_sensor", "sensor_entity_id": "sensor.pvpc"},
            "power": {"periods": {}, "prices": {}},
            "standing_charges": [
                {"name": "Meter", "unique_id": "meter", "value": 0.1},
                {"name": "Export", "unique_id": "export", "source": "external_sensor",
                 "sensor_entity_id": "sensor.export", "unit_of_measurement": "€/kWh"},
            ],
        }
        self.engine.validate_tariff_entry(entry, 0)
        bad = [
            {"source": "external_sensor"},
            {"source": "external_sensor", "sensor_entity_id": "light.price"},
            {"source": "external_sensor", "sensor_entity_id": "sensor.price", "prices": {}},
            {"source": "external_sensor", "sensor_entity_id": "sensor.price", "unit_of_measurement": "€/MWh"},
        ]
        for consumption in bad:
            with self.subTest(consumption=consumption), self.assertRaises(ValueError):
                self.engine.validate_tariff_entry({**entry, "consumption": consumption}, 0)
        for charge in [
            {"name": "Export", "unique_id": "export", "source": "external_sensor",
             "sensor_entity_id": "sensor.export", "unit_of_measurement": "€/kWh", "value": 0.1},
            {"name": "Export", "unique_id": "export", "source": "external_sensor",
             "sensor_entity_id": "sensor.export"},
        ]:
            with self.subTest(charge=charge), self.assertRaises(ValueError):
                self.engine.validate_tariff_entry({**entry, "standing_charges": [charge]}, 0)

    def test_live_values_and_unavailable_source(self):
        coord = object.__new__(self.coordinator.EnergyPeriodsCoordinator)
        states = {}
        coord.hass = SimpleNamespace(states=SimpleNamespace(get=states.get))
        config = {"source": "external_sensor", "sensor_entity_id": "sensor.pvpc"}
        coord.get_active_consumption_tariff = lambda: config
        self.assertIsNone(coord.get_current_consumption_period())
        self.assertIsNone(coord.get_current_consumption_price())
        for state, unit, expected in [
            ("-0.015", "€/kWh", -0.015), ("unavailable", "€/kWh", None),
            ("bad", "€/kWh", None), ("nan", "€/kWh", None), ("0.1", "€/MWh", None),
        ]:
            with self.subTest(state=state, unit=unit):
                states["sensor.pvpc"] = SimpleNamespace(state=state, attributes={"unit_of_measurement": unit})
                self.assertEqual(coord.get_current_consumption_price(), expected)

    def test_historical_external_sources_leave_missing_hours_untouched(self):
        hour = datetime(2026, 1, 1, tzinfo=timezone.utc)
        export = {"name": "Export", "unique_id": "export", "source": "external_sensor",
                  "sensor_entity_id": "sensor.export", "unit_of_measurement": "€/kWh"}
        tariffs = [
            {"from_date": "2026-01-01", "to_date": "2026-01-01",
             "consumption": {"source": "external_sensor", "sensor_entity_id": "sensor.pvpc"},
             "standing_charges": [export]},
            {"from_date": "2026-01-02", "to_date": None,
             "consumption": {"periods": {"fallback": {"type": "flat"}}, "prices": {"flat": 0.2}},
             "standing_charges": [{**export, "source": "external_sensor", "sensor_entity_id": "sensor.export2"}]},
        ]
        entry = SimpleNamespace(entry_id="entry", title="Tariff", options={"tariffs": tariffs})
        def active(day=None):
            return tariffs[0] if day is None or day == date(2026, 1, 1) else tariffs[1]
        coordinator = SimpleNamespace(
            get_raw_holidays=lambda: {}, get_active_tariff=active,
            get_standing_charges=lambda: [export],
        )
        sources = {
            "sensor.pvpc": ("€/kWh", {hour: {"mean": 0.1, "min": 0.09, "max": 0.11}}),
            "sensor.export": ("€/kWh", {hour: {"mean": 0.05}}),
            "sensor.export2": ("€/kWh", {hour + timedelta(days=1): {"mean": 0.06}}),
        }
        with (
            patch.object(self.history, "_energy_consumption_price_entity_id", return_value="sensor.target"),
            patch.object(self.history, "_standing_charge_entity_id", return_value="sensor.target_export"),
            patch.object(self.history, "_async_external_statistics", new=AsyncMock(return_value=sources)),
            patch.object(self.history, "async_import_statistics") as write,
        ):
            count = asyncio.run(self.history.async_backfill_energy_consumption_price_history(
                None, entry, coordinator, date(2026, 1, 1), date(2026, 1, 2)
            ))
            self.assertEqual(count, 25)
            points = write.call_args.args[2]
            self.assertEqual(points[0]["mean"], 0.1)
            self.assertEqual(points[0]["min"], 0.09)
            self.assertEqual(points[1]["start"], hour + timedelta(days=1))
            count = asyncio.run(self.history.async_backfill_standing_charge_history(
                None, entry, coordinator, date(2026, 1, 1), date(2026, 1, 2)
            ))
            self.assertEqual(count, 2)
            points = write.call_args.args[2]
            self.assertEqual([point["mean"] for point in points], [0.05, 0.06])

    def test_external_statistics_rejects_wrong_unit(self):
        hour = datetime(2026, 1, 1, tzinfo=timezone.utc)
        sources = {"sensor.price": ("€/MWh", {hour: {"mean": 100}})}
        self.assertIsNone(self.history._external_point(sources, "sensor.price", "€/kWh", hour))
        self.assertIsNone(self.history._external_point(sources, "sensor.missing", "€/kWh", hour))
        sources["sensor.price"] = ("€/kWh", {hour: {"mean": float("nan")}})
        self.assertIsNone(self.history._external_point(sources, "sensor.price", "€/kWh", hour))

    def test_external_statistics_reads_recorded_hour_and_unit(self):
        hour = datetime(2026, 1, 1, tzinfo=timezone.utc)
        with (
            patch.object(self.history, "get_metadata", return_value={
                "sensor.price": (1, {"unit_of_measurement": "€/kWh"})
            }),
            patch.object(self.history, "statistics_during_period", return_value={
                "sensor.price": [{"start": hour.timestamp(), "mean": 0.12}]
            }) as query,
        ):
            result = self.history._read_external_statistics(
                None, {"sensor.price"}, hour, hour + timedelta(hours=1)
            )
        self.assertEqual(result["sensor.price"][0], "€/kWh")
        self.assertEqual(result["sensor.price"][1][hour]["mean"], 0.12)
        self.assertEqual(query.call_args.args[4], "hour")

    def test_registers_charges_from_other_tariff_dates_and_tracks_source_changes(self):
        charge = {"name": "Export", "unique_id": "export", "source": "external_sensor",
                  "sensor_entity_id": "sensor.export", "unit_of_measurement": "€/kWh"}
        entry = SimpleNamespace(entry_id="entry", title="Tariff", options={"tariffs": [
            {"consumption": {"source": "external_sensor", "sensor_entity_id": "sensor.pvpc"},
             "standing_charges": []},
            {"consumption": {"periods": {}, "prices": {}}, "standing_charges": [charge]},
        ]})
        coordinator = SimpleNamespace(
            get_current_standing_charge_by_id=lambda charge_id: charge,
            get_external_sensor_value=lambda config, unit: 0.05,
        )
        hass = SimpleNamespace(data={"energy_periods": {"entry": coordinator}})
        entities = []
        asyncio.run(self.sensor.async_setup_entry(hass, entry, entities.extend))
        self.assertEqual(len(entities), 5)
        export = entities[-1]
        self.assertEqual(export.native_value, 0.05)
        export.hass = hass
        tracker = self.sensor.async_track_state_change_event
        tracker.reset_mock()
        asyncio.run(export.async_added_to_hass())
        self.assertEqual(tracker.call_args.args[1], {"sensor.export"})
        asyncio.run(tracker.call_args.args[2](None))
        self.assertTrue(export.written)

    def test_power_components_expose_and_rebuild_configured_values(self):
        tariffs = [
            {"power": {"prices": {"peak": 0.1}, "contracted_power": {"peak": 4.0}}},
            {"power": {"prices": {"peak": 0.2}, "contracted_power": {"peak": 4.5}}},
        ]
        def active(day=None):
            return tariffs[0] if day is None or day == date(2026, 1, 1) else tariffs[1]
        coordinator = SimpleNamespace(
            get_active_tariff=active, get_active_power_tariff=lambda: active()["power"]
        )
        entry = SimpleNamespace(entry_id="entry", title="Tariff", options={"tariffs": tariffs})
        price = self.sensor.PowerTermDataSensor(coordinator, entry, "peak", "prices")
        power = self.sensor.PowerTermDataSensor(coordinator, entry, "peak", "contracted_power")
        self.assertEqual((price.native_value, price.native_unit_of_measurement), (0.1, "€/kW/day"))
        self.assertEqual((power.native_value, power.native_unit_of_measurement), (4.0, "kW"))
        registry = SimpleNamespace(async_get_entity_id=lambda domain, component, uid: f"sensor.{uid}")
        with (
            patch.object(self.history.er, "async_get", return_value=registry, create=True),
            patch.object(self.history, "async_import_statistics") as write,
        ):
            count = asyncio.run(self.history.async_backfill_power_component_history(
                None, entry, coordinator, date(2026, 1, 1), date(2026, 1, 2)
            ))
        self.assertEqual(count, 96)
        price_points = write.call_args_list[0].args[2]
        self.assertEqual((price_points[0]["mean"], price_points[24]["mean"]), (0.1, 0.2))
        power_points = write.call_args_list[1].args[2]
        self.assertEqual((power_points[0]["mean"], power_points[24]["mean"]), (4.0, 4.5))


if __name__ == "__main__":
    unittest.main()
