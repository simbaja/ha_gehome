"""Offline unit tests for Oven Control Lock switch inversion (#552)."""

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from gehomesdk import ErdCode, ErdCodeType, ErdEncoder
from homeassistant.const import UnitOfTemperature

from custom_components.ge_home.devices.oven import OvenApi
from custom_components.ge_home.entities.common.ge_erd_switch import GeErdSwitch


def _make_oven_api(
    erd_values: dict[ErdCodeType, object],
) -> tuple[OvenApi, MagicMock]:
    encoder = ErdEncoder()

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_value(code: ErdCodeType) -> object:
        return erd_values[code]

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.known_erd_codes = set(erd_values)
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_code_class.side_effect = encoder.get_code_class
    appliance.get_erd_code_data_type.side_effect = encoder.get_data_type
    appliance.get_erd_value.side_effect = _get_value
    appliance.async_set_erd_value = AsyncMock()

    coordinator = MagicMock()
    coordinator.online = True
    coordinator.hass.config.units.temperature_unit = UnitOfTemperature.FAHRENHEIT
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False

    return OvenApi(coordinator, appliance), appliance


class TestOvenControlLockSwitch(unittest.TestCase):
    """Tests for inverted USER_INTERFACE_LOCKED Control Lock switch."""

    def _get_control_lock_switch(self, api: OvenApi) -> GeErdSwitch:
        entities = api.get_all_entities()
        switches = [
            e
            for e in entities
            if isinstance(e, GeErdSwitch)
            and e.erd_code == ErdCode.USER_INTERFACE_LOCKED
        ]
        self.assertEqual(1, len(switches))
        return switches[0]

    def test_is_on_reflects_inverted_erd_value(self) -> None:
        erd_values: dict[ErdCodeType, object] = {
            ErdCode.USER_INTERFACE_LOCKED: False,
        }
        api, _ = _make_oven_api(erd_values)
        switch = self._get_control_lock_switch(api)

        self.assertTrue(switch.is_on)
        self.assertEqual("mdi:lock", switch.icon)

        erd_values[ErdCode.USER_INTERFACE_LOCKED] = True
        self.assertFalse(switch.is_on)
        self.assertEqual("mdi:lock-open-variant", switch.icon)

    def test_turn_on_and_off_write_inverted_values(self) -> None:
        erd_values: dict[ErdCodeType, object] = {
            ErdCode.USER_INTERFACE_LOCKED: True,
        }
        api, appliance = _make_oven_api(erd_values)
        switch = self._get_control_lock_switch(api)

        asyncio.run(switch.async_turn_on())
        appliance.async_set_erd_value.assert_awaited_with(
            ErdCode.USER_INTERFACE_LOCKED, False
        )

        asyncio.run(switch.async_turn_off())
        appliance.async_set_erd_value.assert_awaited_with(
            ErdCode.USER_INTERFACE_LOCKED, True
        )


if __name__ == "__main__":
    unittest.main()
