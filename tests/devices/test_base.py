"""Offline unit tests for ApplianceApi base class."""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from gehomesdk import (
    ErdApplianceType,
    ErdBrand,
    ErdCode,
    ErdCodeType,
    GeAuthFailedError,
    GeGeneralServerError,
)
from homeassistant.exceptions import ServiceValidationError

from custom_components.ge_home.devices.base import ApplianceApi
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

    def test_register_device_uses_device_info_and_keeps_id(self) -> None:
        api = _make_api(serial="AB123456")
        with patch("custom_components.ge_home.devices.base.dr.async_get") as get:
            get.return_value.async_get_or_create.return_value.id = "device_1"
            api.register_device("entry_1")

        get.return_value.async_get_or_create.assert_called_once_with(
            config_entry_id="entry_1", **api.device_info.as_dict()
        )
        self.assertEqual("device_1", api.device_id)

    def test_entities_are_on_the_appliance_by_default(self) -> None:
        api = _make_api()
        self.assertEqual(api.device_info, api.entity_device_info(MagicMock()))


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
