"""Offline unit tests for Silver action-exceptions handling."""

import unittest
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import aiohttp
from gehomesdk import (
    ErdCode,
    GeAuthFailedError,
    GeGeneralServerError,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.ge_home.devices.base import ApplianceApi
from custom_components.ge_home.entities.common.ge_erd_number import GeErdNumber
from custom_components.ge_home.entities.common.ge_erd_select import GeErdSelect
from custom_components.ge_home.entities.common.ge_erd_sensor import GeErdSensor
from custom_components.ge_home.entities.common.ge_erd_timer_sensor import (
    GeErdTimerSensor,
)
from custom_components.ge_home.exceptions import HaAuthError, HaCannotConnect
from custom_components.ge_home.services import async_set_int_value, async_set_timer


def _make_api(*, online: bool = True, available: bool = True) -> ApplianceApi:
    """Create an ApplianceApi instance with mocked coordinator and appliance."""
    coordinator = MagicMock()
    coordinator.online = online
    coordinator.device_identifier_mode = "mac_or_serial"

    appliance = MagicMock()
    appliance.available = available
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.get_erd_value.return_value = "SN123"
    appliance.async_set_erd_value = AsyncMock()

    return ApplianceApi(coordinator, appliance)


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


class TestEntityAndServiceActionExceptions(unittest.IsolatedAsyncioTestCase):
    """Tests that entities and services propagate HA exceptions instead of swallowing."""

    async def test_timer_sensor_propagates_ha_error(self) -> None:
        api = _make_api()
        api.appliance.async_set_erd_value = AsyncMock(side_effect=TimeoutError("timeout"))
        sensor = GeErdTimerSensor(api, ErdCode.UPPER_OVEN_KITCHEN_TIMER)

        with self.assertRaises(HomeAssistantError):
            await sensor.set_timer(timedelta(minutes=5))
        with self.assertRaises(HomeAssistantError):
            await sensor.clear_timer()

    async def test_sensor_and_number_propagate_ha_error(self) -> None:
        api = _make_api()
        api.appliance.async_set_erd_value = AsyncMock(side_effect=TimeoutError("timeout"))
        sensor = GeErdSensor(api, ErdCode.UPPER_OVEN_KITCHEN_TIMER)
        number = GeErdNumber(api, ErdCode.UPPER_OVEN_KITCHEN_TIMER)

        with self.assertRaises(HomeAssistantError):
            await sensor.set_value(10)
        with self.assertRaises(HomeAssistantError):
            await number.async_set_native_value(10.0)

    async def test_select_rejects_invalid_option(self) -> None:
        api = _make_api()
        converter = MagicMock()
        converter.options = ["Off", "On"]
        select = GeErdSelect(api, ErdCode.UPPER_OVEN_LIGHT, converter)

        with self.assertRaises(ServiceValidationError):
            await select.async_select_option("Bogus")

    async def test_services_reject_unsupported_entities(self) -> None:
        bad_entity = MagicMock(spec=[])
        call = MagicMock()
        call.data = {"duration": 5, "value": 10}

        with self.assertRaises(ServiceValidationError):
            await async_set_timer(bad_entity, call)
        with self.assertRaises(ServiceValidationError):
            await async_set_int_value(bad_entity, call)


if __name__ == "__main__":
    unittest.main()
