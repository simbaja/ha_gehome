"""Offline tests for the oven probe target temperature entities."""

import asyncio
from datetime import timedelta
from typing import cast
import unittest
from unittest.mock import AsyncMock, MagicMock

from gehomesdk import (
    OVEN_COOK_MODE_MAP,
    ErdCode,
    ErdOvenCookMode,
    GeAppliance,
    OvenCookSetting,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import ServiceValidationError

from custom_components.ge_home.devices.oven import OvenApi
from custom_components.ge_home.entities.oven import (
    GeOvenProbeTargetNumber,
    GeOvenProbeTargetSensor,
)


class TestOvenProbeTarget(unittest.TestCase):
    """Exercise probe entity discovery and updating an existing cook setting."""

    def setUp(self) -> None:
        client = MagicMock()
        client.client_priority = 1
        self.send_erd = AsyncMock()
        client.async_set_erd_value = self.send_erd
        self.appliance = cast(GeAppliance, GeAppliance("010000000001", client))
        self.appliance.initialized = True
        self.appliance.set_available()
        self.appliance.update_erd_values(
            {
                ErdCode.UPPER_OVEN_COOK_MODE: "130177000000A5000000000000",
                ErdCode.UPPER_OVEN_PROBE_DISPLAY_TEMP: "007A",
                ErdCode.UPPER_OVEN_PROBE_PRESENT: "01",
                ErdCode.UPPER_OVEN_REMOTE_ENABLED: "01",
            }
        )
        coordinator = MagicMock()
        coordinator.online = True
        coordinator.hass.config.units.temperature_unit = UnitOfTemperature.FAHRENHEIT
        coordinator.device_identifier_mode = "mac_or_serial"
        coordinator.use_legacy_naming = False
        self.api = OvenApi(coordinator, self.appliance)

    def _target_entities(
        self,
    ) -> tuple[GeOvenProbeTargetSensor, GeOvenProbeTargetNumber]:
        self.api.build_entities_list()
        sensor = next(
            e for e in self.api.entities if isinstance(e, GeOvenProbeTargetSensor)
        )
        number = next(
            e for e in self.api.entities if isinstance(e, GeOvenProbeTargetNumber)
        )
        return sensor, number

    def test_reports_target_from_live_cook_setting(self) -> None:
        sensor, number = self._target_entities()
        self.assertEqual(165, sensor.native_value)
        self.assertEqual(165, number.native_value)
        self.assertEqual("Probe Target Temperature", sensor.name)
        self.assertEqual(
            UnitOfTemperature.FAHRENHEIT, sensor.native_unit_of_measurement
        )
        self.assertEqual(
            UnitOfTemperature.FAHRENHEIT, number.native_unit_of_measurement
        )
        self.assertEqual(
            (100, 200, 1),
            (number.native_min_value, number.native_max_value, number.native_step),
        )
        self.assertNotEqual(sensor.unique_id, number.unique_id)

    def test_reports_external_target_change(self) -> None:
        sensor, number = self._target_entities()
        self.appliance.update_erd_value(
            ErdCode.UPPER_OVEN_COOK_MODE, "130177000000A4000000000000"
        )
        self.assertEqual(164, sensor.native_value)
        self.assertEqual(164, number.native_value)
        self.assertTrue(number.available)

    def test_writes_only_probe_target(self) -> None:
        _, number = self._target_entities()
        asyncio.run(number.async_set_native_value(170))
        self.send_erd.assert_awaited_once_with(
            self.appliance, ErdCode.UPPER_OVEN_COOK_MODE, "130177000000aa000000000000"
        )

    def test_preserves_other_cook_setting_fields(self) -> None:
        setting = OvenCookSetting(
            cook_mode=OVEN_COOK_MODE_MAP[ErdOvenCookMode.CONVBAKE_PROBE_DELAYSTART],
            temperature=375,
            probe_temperature=165,
            cook_time=timedelta(minutes=20),
            delay_time=timedelta(minutes=5),
            two_temp_cook_temperature=350,
            two_temp_cook_time=timedelta(minutes=10),
        )
        self.appliance.update_erd_value(
            ErdCode.UPPER_OVEN_COOK_MODE,
            self.appliance.encode_erd_value(ErdCode.UPPER_OVEN_COOK_MODE, setting),
        )
        _, number = self._target_entities()
        asyncio.run(number.async_set_native_value(170))
        self.send_erd.assert_awaited_once_with(
            self.appliance,
            ErdCode.UPPER_OVEN_COOK_MODE,
            self.appliance.encode_erd_value(
                ErdCode.UPPER_OVEN_COOK_MODE, setting._replace(probe_temperature=170)
            ),
        )

    def test_idle_and_remote_disabled(self) -> None:
        sensor, number = self._target_entities()
        self.appliance.update_erd_value(ErdCode.UPPER_OVEN_REMOTE_ENABLED, "00")
        self.assertFalse(number.available)
        self.assertEqual(165, sensor.native_value)
        with self.assertRaises(ServiceValidationError):
            asyncio.run(number.async_set_native_value(170))

        self.appliance.update_erd_value(ErdCode.UPPER_OVEN_REMOTE_ENABLED, "01")
        self.appliance.update_erd_value(ErdCode.UPPER_OVEN_COOK_MODE, "00" * 13)
        self.assertIsNone(sensor.native_value)
        self.assertIsNone(number.native_value)
        self.assertFalse(number.available)
        with self.assertRaises(ServiceValidationError):
            asyncio.run(number.async_set_native_value(170))
        self.send_erd.assert_not_awaited()

    def test_rejects_out_of_range_target(self) -> None:
        _, number = self._target_entities()
        for value in (99, 201):
            with self.assertRaises(ServiceValidationError):
                asyncio.run(number.async_set_native_value(value))
        self.send_erd.assert_not_awaited()

    def test_lower_oven_probe_discovery(self) -> None:
        self.appliance.update_erd_values(
            {
                ErdCode.OVEN_CONFIGURATION: "08D8",
                ErdCode.LOWER_OVEN_COOK_MODE: "130177000000A6000000000000",
                ErdCode.LOWER_OVEN_PROBE_PRESENT: "01",
                ErdCode.LOWER_OVEN_REMOTE_ENABLED: "01",
            }
        )
        self.api.build_entities_list()
        sensors = [
            entity
            for entity in self.api.entities
            if isinstance(entity, GeOvenProbeTargetSensor)
        ]
        numbers = [
            entity
            for entity in self.api.entities
            if isinstance(entity, GeOvenProbeTargetNumber)
        ]
        self.assertEqual(2, len(sensors))
        self.assertEqual(2, len(numbers))
        lower = next(n for n in numbers if n.erd_code == ErdCode.LOWER_OVEN_COOK_MODE)
        self.assertEqual(166, lower.native_value)
        self.assertEqual("Lower Oven Probe Target Temperature", lower.name)
        asyncio.run(lower.async_set_native_value(170))
        self.send_erd.assert_awaited_once_with(
            self.appliance, ErdCode.LOWER_OVEN_COOK_MODE, "130177000000aa000000000000"
        )

    def test_oven_without_probe_does_not_get_target_entities(self) -> None:
        self.appliance.update_erd_values(
            {
                ErdCode.OVEN_CONFIGURATION: "08D8",
                ErdCode.LOWER_OVEN_COOK_MODE: "00" * 13,
                ErdCode.LOWER_OVEN_REMOTE_ENABLED: "01",
            }
        )
        self.api.build_entities_list()
        for entity in self.api.entities:
            if isinstance(entity, (GeOvenProbeTargetSensor, GeOvenProbeTargetNumber)):
                self.assertEqual(ErdCode.UPPER_OVEN_COOK_MODE, entity.erd_code)
