"""Offline unit tests for GeErdSensor enum options and device class (#541)."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdCode, ErdCodeType, ErdEncoder
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import UnitOfTemperature
from homeassistant.helpers.json import json_dumps

from custom_components.ge_home.devices.base import ApplianceApi
from custom_components.ge_home.entities.common.ge_erd_property_sensor import (
    GeErdPropertySensor,
)
from custom_components.ge_home.entities.common.ge_erd_sensor import GeErdSensor


def _make_real_appliance_api(
    erd_raw_values: dict[ErdCodeType, str] | None = None,
) -> ApplianceApi:
    encoder = ErdEncoder()
    decoded: dict[ErdCodeType, object] = {
        code: encoder.decode_value(code, raw)
        for code, raw in (erd_raw_values or {}).items()
    }

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_code_class(code: ErdCodeType) -> object:
        return encoder.get_code_class(code)

    def _get_data_type(code: ErdCodeType) -> object:
        return encoder.get_data_type(code)

    def _get_options(
        code: ErdCodeType, erd_property: str | None = None, **kwargs: object
    ) -> list[str] | None:
        return encoder.get_erd_code_options(
            code, erd_property=erd_property, **kwargs
        )

    def _get_value(code: ErdCodeType) -> object:
        return decoded[code]

    def _stringify(value: object, **kwargs: object) -> str | None:
        return encoder.stringify_value(value, **kwargs)

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_code_class.side_effect = _get_code_class
    appliance.get_erd_code_data_type.side_effect = _get_data_type
    appliance.get_erd_code_options.side_effect = _get_options
    appliance.get_erd_value.side_effect = _get_value
    appliance.stringify_erd_value.side_effect = _stringify

    coordinator = MagicMock()
    coordinator.online = True
    coordinator.hass.config.units.temperature_unit = UnitOfTemperature.FAHRENHEIT
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False
    return ApplianceApi(coordinator, appliance)


class TestGeErdSensorEnum(unittest.TestCase):
    """Tests for SensorDeviceClass.ENUM and options on enum-backed ERD sensors."""

    def test_washer_enum_sensors_expose_enum_device_class_and_options(self) -> None:
        api = _make_real_appliance_api(
            {
                ErdCode.LAUNDRY_MACHINE_STATE: "02",
                ErdCode.LAUNDRY_CYCLE: "00",
                ErdCode.LAUNDRY_SUB_CYCLE: "00",
                ErdCode.LAUNDRY_WASHER_SOIL_LEVEL: "03",
            }
        )
        washer_erds = [
            ErdCode.LAUNDRY_MACHINE_STATE,
            ErdCode.LAUNDRY_CYCLE,
            ErdCode.LAUNDRY_SUB_CYCLE,
            ErdCode.LAUNDRY_WASHER_SOIL_LEVEL,
        ]
        for erd_code in washer_erds:
            sensor = GeErdSensor(api, erd_code)
            self.assertEqual(SensorDeviceClass.ENUM, sensor.device_class)
            self.assertIsNotNone(sensor.options)
            assert sensor.options is not None
            self.assertGreater(len(sensor.options), 1)
            self.assertIn(sensor.native_value, sensor.options)

    def test_other_appliance_enum_sensors_expose_options(self) -> None:
        api = _make_real_appliance_api(
            {
                ErdCode.UPPER_OVEN_CURRENT_STATE: "00",
                ErdCode.DISHWASHER_CYCLE_STATE: "00",
            }
        )
        for erd_code in (
            ErdCode.UPPER_OVEN_CURRENT_STATE,
            ErdCode.DISHWASHER_CYCLE_STATE,
        ):
            sensor = GeErdSensor(api, erd_code)
            self.assertEqual(SensorDeviceClass.ENUM, sensor.device_class)
            assert sensor.options is not None
            self.assertIn(sensor.native_value, sensor.options)

    def test_non_enum_and_property_sensors_do_not_expose_enum(self) -> None:
        api = _make_real_appliance_api()

        timer_sensor = GeErdSensor(api, ErdCode.UPPER_OVEN_KITCHEN_TIMER)
        self.assertEqual(SensorDeviceClass.DURATION, timer_sensor.device_class)
        self.assertIsNone(timer_sensor.options)

        override_sensor = GeErdSensor(
            api, ErdCode.LAUNDRY_MACHINE_STATE, uom_override="state"
        )
        self.assertIsNone(override_sensor.options)
        self.assertIsNone(override_sensor.device_class)

        prop_sensor = GeErdPropertySensor(
            api, ErdCode.COOKTOP_STATUS, "burners"
        )
        self.assertIsNone(prop_sensor.options)
        self.assertIsNone(prop_sensor.device_class)

    def test_enum_property_sensors_expose_enum_device_class_and_options(self) -> None:
        api = _make_real_appliance_api(
            {
                ErdCode.DISHWASHER_USER_SETTING: "300084",
                ErdCode.MICROWAVE_STATE: "0000000000000000",
            }
        )

        cycle_sensor = GeErdPropertySensor(
            api, ErdCode.DISHWASHER_USER_SETTING, "cycle_mode"
        )
        self.assertEqual(SensorDeviceClass.ENUM, cycle_sensor.device_class)
        assert cycle_sensor.options is not None
        self.assertIn(cycle_sensor.native_value, cycle_sensor.options)

        delay_sensor = GeErdPropertySensor(
            api, ErdCode.DISHWASHER_USER_SETTING, "delay_hours"
        )
        self.assertIsNone(delay_sensor.options)
        self.assertIsNone(delay_sensor.device_class)

        mw_status = GeErdPropertySensor(api, ErdCode.MICROWAVE_STATE, "status")
        self.assertEqual(SensorDeviceClass.ENUM, mw_status.device_class)
        assert mw_status.options is not None
        self.assertIn(mw_status.native_value, mw_status.options)

    def test_timespan_sensors_without_timer_class_have_duration_and_seconds_uom(
        self,
    ) -> None:
        api = _make_real_appliance_api(
            {
                ErdCode.WH_HEATER_ELECTRIC_MODE_MAX_TIME: "0048",
                ErdCode.WH_HEATER_VACATION_MODE_MAX_TIME: "0168",
            }
        )

        for erd_code in (
            ErdCode.WH_HEATER_ELECTRIC_MODE_MAX_TIME,
            ErdCode.WH_HEATER_VACATION_MODE_MAX_TIME,
        ):
            sensor = GeErdSensor(api, erd_code, suggested_uom="h")
            self.assertEqual(SensorDeviceClass.DURATION, sensor.device_class)
            self.assertEqual("s", sensor.native_unit_of_measurement)
            self.assertEqual("h", sensor.suggested_unit_of_measurement)
            self.assertIsInstance(sensor.native_value, float)


class TestGeErdSensorSetAttributes(unittest.TestCase):
    """Set-valued compound fields must serialize as attributes."""

    def test_supported_brew_types_attributes_are_json_serializable(self) -> None:
        api = _make_real_appliance_api(
            {ErdCode.ESPRESSO_SUPPORTED_BREW_TYPES: "FF030000"}
        )
        sensor = GeErdSensor(api, ErdCode.ESPRESSO_SUPPORTED_BREW_TYPES)

        attributes = sensor.extra_state_attributes

        self.assertIsNotNone(attributes)
        assert attributes is not None
        brew_types = attributes["brew_types"]
        self.assertIsInstance(brew_types, list)
        self.assertIn("Espresso", brew_types)
        self.assertIn("MyCup", brew_types)
        # Must not raise: frozenset is not serializable by Home Assistant.
        json_dumps(attributes)


if __name__ == "__main__":
    unittest.main()
