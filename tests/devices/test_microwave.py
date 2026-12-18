"""Offline unit tests for MicrowaveApi entities on Advantium-ERD microwaves."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdCode, ErdCodeType, ErdEncoder
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import EntityCategory, UnitOfPower, UnitOfTemperature

from custom_components.ge_home.devices import MicrowaveApi
from custom_components.ge_home.entities import GeErdSensor


def _make_microwave_api(erd_raw_values: dict[ErdCodeType, str]) -> MicrowaveApi:
    encoder = ErdEncoder()
    decoded: dict[ErdCodeType, object] = {
        code: encoder.decode_value(code, raw) for code, raw in erd_raw_values.items()
    }

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_code_class(code: ErdCodeType) -> object:
        return encoder.get_code_class(code)

    def _get_data_type(code: ErdCodeType) -> object:
        return encoder.get_data_type(code)

    def _get_value(code: ErdCodeType) -> object:
        return decoded[code]

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.known_properties = set(decoded)
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_code_class.side_effect = _get_code_class
    appliance.get_erd_code_data_type.side_effect = _get_data_type
    appliance.get_erd_code_options.return_value = None
    appliance.get_erd_value.side_effect = _get_value

    coordinator = MagicMock()
    coordinator.online = True
    coordinator.hass.config.units.temperature_unit = UnitOfTemperature.FAHRENHEIT
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False
    return MicrowaveApi(coordinator, appliance)


def _find_sensor(api: MicrowaveApi, erd_code: ErdCode) -> GeErdSensor | None:
    for entity in api.get_all_entities():
        if isinstance(entity, GeErdSensor) and entity.erd_code == erd_code:
            return entity
    return None


class TestMicrowaveRatedPower(unittest.TestCase):
    """Tests for the rated power sensor (ERD 0x5C12)."""

    def test_rated_power_sensor_reports_watts(self) -> None:
        # 0x03E8 = 1000 W, as reported by a PWB7030SV1SS
        api = _make_microwave_api({ErdCode.MICROWAVE_POWER_WATTS: "03E8"})
        sensor = _find_sensor(api, ErdCode.MICROWAVE_POWER_WATTS)

        assert sensor is not None
        self.assertEqual(1000, sensor.native_value)
        self.assertEqual(UnitOfPower.WATT, sensor.native_unit_of_measurement)
        self.assertEqual(SensorDeviceClass.POWER, sensor.device_class)
        self.assertIsNone(sensor.state_class)
        self.assertEqual(EntityCategory.DIAGNOSTIC, sensor.entity_category)
        self.assertEqual("Microwave Rated Power", sensor.name)

    def test_rated_power_sensor_dropped_when_not_reported(self) -> None:
        api = _make_microwave_api({ErdCode.MICROWAVE_COOK_TIMER: "0000"})
        api.build_entities_list()

        self.assertFalse(
            any(
                getattr(entity, "erd_code", None) == ErdCode.MICROWAVE_POWER_WATTS
                for entity in api.entities
            )
        )


if __name__ == "__main__":
    unittest.main()
