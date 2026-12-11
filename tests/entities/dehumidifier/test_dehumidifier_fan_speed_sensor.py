"""Offline unit tests for GeDehumidifierFanSpeedSensor enum options (#584)."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdAcFanSetting, ErdCode, ErdCodeType, ErdEncoder
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import UnitOfTemperature

from custom_components.ge_home.devices.dehumidifier import DehumidifierApi
from custom_components.ge_home.entities.dehumidifier.const import SMART_DRY
from custom_components.ge_home.entities.dehumidifier.dehumidifier_fan_speed_sensor import (
    GeDehumidifierFanSpeedSensor,
)


def _make_dehumidifier_api(
    fan_setting: ErdAcFanSetting | None = None,
) -> DehumidifierApi:
    encoder = ErdEncoder()
    values: dict[ErdCodeType, object] = {}
    if fan_setting is not None:
        values[ErdCode.AC_FAN_SETTING] = fan_setting

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_value(code: ErdCodeType) -> object:
        return values[code]

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "02:00:00:25:95:5B"
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_code_class.side_effect = encoder.get_code_class
    appliance.get_erd_code_data_type.side_effect = encoder.get_data_type
    appliance.get_erd_code_options.side_effect = encoder.get_erd_code_options
    appliance.get_erd_value.side_effect = _get_value
    appliance.stringify_erd_value.side_effect = encoder.stringify_value

    coordinator = MagicMock()
    coordinator.online = True
    coordinator.hass.config.units.temperature_unit = UnitOfTemperature.FAHRENHEIT
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False
    return DehumidifierApi(coordinator, appliance)


class TestGeDehumidifierFanSpeedSensor(unittest.TestCase):
    """Tests for GeDehumidifierFanSpeedSensor enum device class and options."""

    def test_smart_dry_state_is_valid_enum_option(self) -> None:
        api = _make_dehumidifier_api(ErdAcFanSetting.DEFAULT)
        sensor = GeDehumidifierFanSpeedSensor(api, ErdCode.AC_FAN_SETTING)

        self.assertEqual(SensorDeviceClass.ENUM, sensor.device_class)
        self.assertIsNotNone(sensor.options)
        assert sensor.options is not None
        self.assertIn(SMART_DRY, sensor.options)
        self.assertNotIn("Default", sensor.options)
        self.assertEqual(SMART_DRY, sensor.native_value)
        # Exercises Home Assistant's SensorEntity.state enum validation
        self.assertEqual(SMART_DRY, sensor.state)

    def test_all_fan_settings_are_valid_enum_options(self) -> None:
        for setting in ErdAcFanSetting:
            with self.subTest(setting=setting):
                api = _make_dehumidifier_api(setting)
                sensor = GeDehumidifierFanSpeedSensor(api, ErdCode.AC_FAN_SETTING)

                self.assertEqual(SensorDeviceClass.ENUM, sensor.device_class)
                assert sensor.options is not None
                self.assertIn(sensor.native_value, sensor.options)
                self.assertEqual(sensor.native_value, sensor.state)

    def test_missing_erd_value_returns_none(self) -> None:
        api = _make_dehumidifier_api(None)
        sensor = GeDehumidifierFanSpeedSensor(api, ErdCode.AC_FAN_SETTING)

        self.assertIsNone(sensor.native_value)
        self.assertIsNone(sensor.state)

    def test_non_enum_override_disables_enum_options(self) -> None:
        api = _make_dehumidifier_api(ErdAcFanSetting.DEFAULT)
        sensor = GeDehumidifierFanSpeedSensor(
            api, ErdCode.AC_FAN_SETTING, uom_override="mode"
        )

        self.assertIsNone(sensor.options)
        self.assertIsNone(sensor.device_class)


if __name__ == "__main__":
    unittest.main()
