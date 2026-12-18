"""Offline unit tests for ApplianceApi base class."""

from typing import cast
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
from custom_components.ge_home.devices.fridge import FridgeApi
from custom_components.ge_home.entities import GeErdPeriodicEnergySensor, GeErdSensor
from custom_components.ge_home.exceptions import HaAuthError, HaCannotConnect


def _make_api(
    *,
    serial: str = "AB123456",
    mac: str = "AA:BB:CC:DD:EE:FF",
    online: bool = True,
    available: bool = True,
    appliance_type: ErdApplianceType = ErdApplianceType.OVEN,
    model: str | None = "JB645RKSS",
) -> ApplianceApi:
    coordinator = MagicMock()
    coordinator.online = online
    coordinator.device_identifier_mode = "mac_or_serial"

    appliance = MagicMock()
    appliance.available = available
    appliance.mac_addr = mac
    appliance.appliance_type = appliance_type
    appliance.async_set_erd_value = AsyncMock()

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_erd(code: ErdCode) -> object:
        return {
            ErdCode.SERIAL_NUMBER: serial,
            ErdCode.MODEL_NUMBER: model,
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


class TestResourceEnergySensorType(unittest.TestCase):
    """Confirmed fridge models report 0xd007 per hour; everything else keeps a running total."""

    def _energy_sensor(self, api: ApplianceApi) -> object:
        return next(
            e
            for e in api.get_base_entities()
            if getattr(e, "erd_code", None) == ErdCode.RESOURCE_CUMULATIVE_ENERGY
        )

    def _assert_total_increasing(self, sensor: object) -> None:
        self.assertNotIsInstance(sensor, GeErdPeriodicEnergySensor)
        self.assertIsInstance(sensor, GeErdSensor)
        self.assertEqual(
            SensorStateClass.TOTAL_INCREASING,
            cast(GeErdSensor, sensor).state_class,
        )

    def test_default_is_total_increasing(self) -> None:
        self._assert_total_increasing(self._energy_sensor(_make_api()))

    def _fridge_api(
        self, appliance_type: ErdApplianceType, model: str | None = "PJE23BYWFS"
    ) -> FridgeApi:
        api = _make_api(appliance_type=appliance_type, model=model)
        return FridgeApi(api.coordinator, api.appliance)

    def test_confirmed_fridge_model_is_per_period(self) -> None:
        sensor = self._energy_sensor(self._fridge_api(ErdApplianceType.FRIDGE))
        self.assertIsInstance(sensor, GeErdPeriodicEnergySensor)
        self.assertEqual(
            SensorStateClass.TOTAL,
            cast(GeErdPeriodicEnergySensor, sensor).state_class,
        )

    def test_model_match_ignores_case_and_padding(self) -> None:
        sensor = self._energy_sensor(
            self._fridge_api(ErdApplianceType.FRIDGE, model=" pje23bywfs ")
        )
        self.assertIsInstance(sensor, GeErdPeriodicEnergySensor)

    def test_unconfirmed_fridge_model_is_unchanged(self) -> None:
        # GE's ERD spec defines 0xd007 as a running total; other models may follow it.
        sensor = self._energy_sensor(
            self._fridge_api(ErdApplianceType.FRIDGE, model="GFE28GYNFS")
        )
        self._assert_total_increasing(sensor)

    def test_fridge_without_model_is_unchanged(self) -> None:
        sensor = self._energy_sensor(
            self._fridge_api(ErdApplianceType.FRIDGE, model=None)
        )
        self._assert_total_increasing(sensor)

    def test_beverage_center_is_unchanged(self) -> None:
        # Shares FridgeApi, but per-period reporting is only confirmed on fridges.
        sensor = self._energy_sensor(
            self._fridge_api(ErdApplianceType.BEVERAGE_CENTER)
        )
        self._assert_total_increasing(sensor)

    def test_unique_id_is_unchanged(self) -> None:
        # Existing entities must keep their registry entry and history.
        api = _make_api()
        fridge_api = self._fridge_api(ErdApplianceType.FRIDGE)
        self.assertEqual(
            cast(GeErdSensor, self._energy_sensor(api)).unique_id,
            cast(GeErdSensor, self._energy_sensor(fridge_api)).unique_id,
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
