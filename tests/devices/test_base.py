"""Offline unit tests for ApplianceApi base class."""

import unittest
from unittest.mock import AsyncMock, MagicMock

import aiohttp
from gehomesdk import (
    ErdApplianceType,
    ErdBrand,
    ErdCode,
    ErdCodeType,
    GeAuthFailedError,
    GeGeneralServerError,
)
from homeassistant.components.sensor import SensorStateClass
from homeassistant.exceptions import ServiceValidationError

from custom_components.ge_home.devices.base import ApplianceApi
from custom_components.ge_home.entities import GeErdPeriodicEnergySensor, GeErdSensor
from custom_components.ge_home.exceptions import HaAuthError, HaCannotConnect


def _make_api(
    *,
    serial: str = "AB123456",
    mac: str = "AA:BB:CC:DD:EE:FF",
    online: bool = True,
    available: bool = True,
) -> ApplianceApi:
    coordinator = MagicMock()
    coordinator.online = online
    coordinator.device_identifier_mode = "mac_or_serial"

    appliance = MagicMock()
    appliance.available = available
    appliance.mac_addr = mac
    appliance.appliance_type = ErdApplianceType.OVEN
    appliance.async_set_erd_value = AsyncMock()

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_erd(code: ErdCode) -> object:
        return {
            ErdCode.SERIAL_NUMBER: serial,
            ErdCode.MODEL_NUMBER: "JB645RKSS",
            ErdCode.BRAND: ErdBrand.GE,
        }.get(code)

    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_value.side_effect = _get_erd
    return ApplianceApi(coordinator, appliance)


class TestDeviceInfo(unittest.TestCase):
    """Ensure DeviceInfo omits invalid/non-printable serial numbers."""

    def test_valid_serial_included(self) -> None:
        api = _make_api(serial="AB123456")
        info = api.device_info
        self.assertEqual("AB123456", info.serial_number)
        self.assertEqual("GE", info.manufacturer)
        self.assertEqual("JB645RKSS", info.model)

    def test_invalid_serial_omitted(self) -> None:
        api = _make_api(serial="00000000")
        self.assertIsNone(api.device_info.serial_number)

        api_cert = _make_api(serial="\x01\x02\x03")
        self.assertIsNone(api_cert.device_info.serial_number)


class TestBaseEntitiesDisabledByDefault(unittest.TestCase):
    """Ensure noisy base entities default to disabled in entity registry."""

    def test_base_entities_disable_clock_and_demand_response(self) -> None:
        api = _make_api()
        base_entities = {
            getattr(e, "erd_code", None): e for e in api.get_base_entities()
        }

        self.assertFalse(
            base_entities[ErdCode.CLOCK_TIME].entity_registry_enabled_default
        )
        self.assertFalse(
            base_entities[
                ErdCode.RESOURCE_DEMAND_RESPONSE_STATE
            ].entity_registry_enabled_default
        )
        self.assertTrue(
            base_entities[ErdCode.SABBATH_MODE].entity_registry_enabled_default
        )


class _PerPeriodApi(ApplianceApi):
    @property
    def resource_energy_is_per_period(self) -> bool:
        return True


class TestResourceEnergySensorType(unittest.TestCase):
    """ApplianceApi chooses the 0xd007 sensor class from resource_energy_is_per_period."""

    def _energy_sensor(self, api: ApplianceApi) -> GeErdSensor:
        sensor = next(
            e
            for e in api.get_base_entities()
            if getattr(e, "erd_code", None) == ErdCode.RESOURCE_CUMULATIVE_ENERGY
        )
        assert isinstance(sensor, GeErdSensor)
        return sensor

    def test_default_is_total_increasing(self) -> None:
        api = _make_api()
        self.assertFalse(api.resource_energy_is_per_period)
        sensor = self._energy_sensor(api)
        self.assertNotIsInstance(sensor, GeErdPeriodicEnergySensor)
        self.assertIsInstance(sensor, GeErdSensor)
        self.assertEqual(SensorStateClass.TOTAL_INCREASING, sensor.state_class)

    def test_per_period_override_uses_periodic_sensor(self) -> None:
        base_api = _make_api()
        per_period_api = _PerPeriodApi(base_api.coordinator, base_api.appliance)
        sensor = self._energy_sensor(per_period_api)
        self.assertIsInstance(sensor, GeErdPeriodicEnergySensor)
        self.assertEqual(SensorStateClass.TOTAL, sensor.state_class)

    def test_unique_id_is_unchanged(self) -> None:
        # Existing entities must keep their registry entry and history.
        base_api = _make_api()
        per_period_api = _PerPeriodApi(base_api.coordinator, base_api.appliance)
        self.assertEqual(
            self._energy_sensor(base_api).unique_id,
            self._energy_sensor(per_period_api).unique_id,
        )


class TestApplianceApiActionExceptions(unittest.IsolatedAsyncioTestCase):
    """Tests for ApplianceApi.async_set_erd_value exception translation."""

    async def test_raises_cannot_connect_when_unavailable(self) -> None:
        api = _make_api(online=False)
        with self.assertRaises(HaCannotConnect):
            await api.async_set_erd_value(ErdCode.UPPER_OVEN_COOK_MODE, 1)

    async def test_translates_auth_error(self) -> None:
        api = _make_api()
        api.appliance.async_set_erd_value = AsyncMock(
            side_effect=GeAuthFailedError("expired")
        )
        with self.assertRaises(HaAuthError):
            await api.async_set_erd_value(ErdCode.UPPER_OVEN_COOK_MODE, 1)

    async def test_translates_network_error(self) -> None:
        api = _make_api()
        api.appliance.async_set_erd_value = AsyncMock(
            side_effect=aiohttp.ClientError("disconnected")
        )
        with self.assertRaises(HaCannotConnect):
            await api.async_set_erd_value(ErdCode.UPPER_OVEN_COOK_MODE, 1)

    async def test_translates_server_error(self) -> None:
        api = _make_api()
        api.appliance.async_set_erd_value = AsyncMock(
            side_effect=GeGeneralServerError("500")
        )
        with self.assertRaises(HaCannotConnect):
            await api.async_set_erd_value(ErdCode.UPPER_OVEN_COOK_MODE, 1)

    async def test_translates_value_error_to_validation_error(self) -> None:
        api = _make_api()
        api.appliance.async_set_erd_value = AsyncMock(
            side_effect=ValueError("bad value")
        )
        with self.assertRaises(ServiceValidationError):
            await api.async_set_erd_value(ErdCode.UPPER_OVEN_COOK_MODE, "bad")


if __name__ == "__main__":
    unittest.main()
