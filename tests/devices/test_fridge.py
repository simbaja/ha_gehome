"""Offline unit tests for FridgeApi device quirks."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdApplianceType, ErdBrand, ErdCode, ErdCodeType
from homeassistant.components.sensor import SensorStateClass

from custom_components.ge_home.devices.fridge import FridgeApi
from custom_components.ge_home.entities import GeErdPeriodicEnergySensor, GeErdSensor


def _make_fridge_api(
    *,
    appliance_type: ErdApplianceType = ErdApplianceType.FRIDGE,
    model: str | None = "PJE23BYWFS",
) -> FridgeApi:
    coordinator = MagicMock()
    coordinator.online = True
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.appliance_type = appliance_type

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_erd(code: ErdCode) -> object:
        return {
            ErdCode.SERIAL_NUMBER: "AB123456",
            ErdCode.MODEL_NUMBER: model,
            ErdCode.BRAND: ErdBrand.GE,
        }.get(code)

    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_value.side_effect = _get_erd
    return FridgeApi(coordinator, appliance)


class TestFridgeResourceEnergySensorType(unittest.TestCase):
    """Confirmed fridge models report 0xd007 per hour; everything else keeps a running total."""

    def _energy_sensor(self, api: FridgeApi) -> GeErdSensor:
        sensor = next(
            e
            for e in api.get_base_entities()
            if getattr(e, "erd_code", None) == ErdCode.RESOURCE_CUMULATIVE_ENERGY
        )
        assert isinstance(sensor, GeErdSensor)
        return sensor

    def _assert_total_increasing(self, sensor: GeErdSensor) -> None:
        self.assertNotIsInstance(sensor, GeErdPeriodicEnergySensor)
        self.assertIsInstance(sensor, GeErdSensor)
        self.assertEqual(SensorStateClass.TOTAL_INCREASING, sensor.state_class)

    def test_confirmed_fridge_model_is_per_period(self) -> None:
        api = _make_fridge_api()
        self.assertTrue(api.resource_energy_is_per_period)
        sensor = self._energy_sensor(api)
        self.assertIsInstance(sensor, GeErdPeriodicEnergySensor)
        self.assertEqual(SensorStateClass.TOTAL, sensor.state_class)

    def test_model_match_ignores_case_and_padding(self) -> None:
        api = _make_fridge_api(model=" pje23bywfs ")
        self.assertTrue(api.resource_energy_is_per_period)
        sensor = self._energy_sensor(api)
        self.assertIsInstance(sensor, GeErdPeriodicEnergySensor)

    def test_unconfirmed_fridge_model_is_unchanged(self) -> None:
        # GE's ERD spec defines 0xd007 as a running total; other models may follow it.
        api = _make_fridge_api(model="GFE28GYNFS")
        self.assertFalse(api.resource_energy_is_per_period)
        self._assert_total_increasing(self._energy_sensor(api))

    def test_fridge_without_model_is_unchanged(self) -> None:
        api = _make_fridge_api(model=None)
        self.assertFalse(api.resource_energy_is_per_period)
        self._assert_total_increasing(self._energy_sensor(api))

    def test_beverage_center_is_unchanged(self) -> None:
        # Shares FridgeApi, but per-period reporting is only confirmed on fridges.
        api = _make_fridge_api(appliance_type=ErdApplianceType.BEVERAGE_CENTER)
        self.assertFalse(api.resource_energy_is_per_period)
        self._assert_total_increasing(self._energy_sensor(api))


if __name__ == "__main__":
    unittest.main()
