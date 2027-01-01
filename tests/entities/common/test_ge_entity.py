"""Offline unit tests for common GE Home entity base classes."""

from datetime import timedelta
import unittest
from unittest.mock import AsyncMock, MagicMock

from gehomesdk import ErdCode
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.ge_home.devices.base import ApplianceApi
from custom_components.ge_home.entities.common.ge_erd_entity import GeErdEntity
from custom_components.ge_home.entities.common.ge_erd_number import GeErdNumber
from custom_components.ge_home.entities.common.ge_erd_property_sensor import (
    GeErdPropertySensor,
)
from custom_components.ge_home.entities.common.ge_erd_select import GeErdSelect
from custom_components.ge_home.entities.common.ge_erd_sensor import GeErdSensor
from custom_components.ge_home.entities.common.ge_erd_timer_sensor import (
    GeErdTimerSensor,
)


def _make_mock_api(*, use_legacy_naming: bool, identifier: str = "SN12345") -> MagicMock:
    api = MagicMock()
    api.entity_identifier = identifier
    api.use_legacy_naming = use_legacy_naming
    api.native_entity_name.side_effect = lambda name: name  # pyright: ignore[reportUnknownLambdaType]
    api.appliance.translate_erd_code.return_value = "COOKTOP_STATUS"
    return api


def _make_real_api() -> ApplianceApi:
    coordinator = MagicMock()
    coordinator.online = True
    coordinator.device_identifier_mode = "mac_or_serial"

    appliance = MagicMock()
    appliance.available = True
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.get_erd_value.return_value = "SN123"
    appliance.async_set_erd_value = AsyncMock(side_effect=TimeoutError("timeout"))
    return ApplianceApi(coordinator, appliance)


class TestEntityNaming(unittest.TestCase):
    """Tests for GeEntity has_entity_name and name formatting."""

    def test_legacy_naming_true_uses_identifier_prefix(self) -> None:
        api = _make_mock_api(use_legacy_naming=True)
        entity = GeErdEntity(api, ErdCode.COOKTOP_STATUS)
        prop_sensor = GeErdPropertySensor(
            api, ErdCode.COOKTOP_STATUS, "burners"
        )

        self.assertFalse(entity.has_entity_name)
        self.assertEqual("SN12345 Cooktop Status", entity.name)
        self.assertEqual("SN12345 Cooktop Status Burners", prop_sensor.name)

    def test_legacy_naming_false_uses_has_entity_name(self) -> None:
        api = _make_mock_api(use_legacy_naming=False)
        entity = GeErdEntity(api, ErdCode.COOKTOP_STATUS)
        prop_sensor = GeErdPropertySensor(
            api, ErdCode.COOKTOP_STATUS, "burners"
        )

        self.assertTrue(entity.has_entity_name)
        self.assertEqual("Cooktop Status", entity.name)
        self.assertEqual("Cooktop Status Burners", prop_sensor.name)


class TestEntityActionExceptions(unittest.IsolatedAsyncioTestCase):
    """Tests that entities propagate HA exceptions instead of swallowing."""

    async def test_timer_sensor_propagates_ha_error(self) -> None:
        api = _make_real_api()
        sensor = GeErdTimerSensor(api, ErdCode.UPPER_OVEN_KITCHEN_TIMER)

        with self.assertRaises(HomeAssistantError):
            await sensor.set_timer(timedelta(minutes=5))
        with self.assertRaises(HomeAssistantError):
            await sensor.clear_timer()

    async def test_sensor_and_number_propagate_ha_error(self) -> None:
        api = _make_real_api()
        sensor = GeErdSensor(api, ErdCode.UPPER_OVEN_KITCHEN_TIMER)
        number = GeErdNumber(api, ErdCode.UPPER_OVEN_KITCHEN_TIMER)

        with self.assertRaises(HomeAssistantError):
            await sensor.set_value(10)
        with self.assertRaises(HomeAssistantError):
            await number.async_set_native_value(10.0)

    async def test_select_rejects_invalid_option(self) -> None:
        api = _make_real_api()
        converter = MagicMock()
        converter.options = ["Off", "On"]
        select = GeErdSelect(api, ErdCode.UPPER_OVEN_LIGHT, converter)

        with self.assertRaises(ServiceValidationError):
            await select.async_select_option("Bogus")


if __name__ == "__main__":
    unittest.main()
