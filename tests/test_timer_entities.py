"""Unit tests for native timer number and clear-timer button entities."""

import asyncio
from datetime import timedelta
from typing import Any
import unittest
from unittest.mock import AsyncMock, MagicMock

from gehomesdk import ErdApplianceType, ErdCode, ErdCodeClass, ErdCodeType, ErdOnOff

from custom_components.ge_home.devices.cooktop import CooktopApi
from custom_components.ge_home.devices.hood import HoodApi
from custom_components.ge_home.devices.microwave import MicrowaveApi
from custom_components.ge_home.devices.oven import OvenApi
from custom_components.ge_home.entities import GeErdClearTimerButton, GeErdTimerNumber


def _make_appliance(
    appliance_type: ErdApplianceType,
    erd_values: dict[ErdCodeType, Any],
) -> MagicMock:
    appliance = MagicMock()
    appliance.mac_addr = "AABBCCDDEEFF"
    appliance.initialized = True
    appliance.available = True
    appliance.appliance_type = appliance_type
    appliance.known_properties = set(erd_values.keys())
    appliance.client.loop = None

    def _get_erd(code: ErdCodeType) -> Any:
        if code not in erd_values:
            raise KeyError(code)
        return erd_values[code]

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    appliance.get_erd_value.side_effect = _get_erd
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_code_class.return_value = ErdCodeClass.TIMER
    return appliance


def _make_coordinator() -> MagicMock:
    coordinator = MagicMock()
    coordinator.use_legacy_naming = False
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.online = True
    return coordinator


class TestTimerEntities(unittest.TestCase):
    """Tests for GeErdClearTimerButton and timer entity wiring."""

    def test_clear_timer_button_press_writes_zero_timedelta(self) -> None:
        api = MagicMock()
        api.entity_identifier = "AABBCCDDEEFF"
        api.use_legacy_naming = False
        api.native_entity_name.side_effect = lambda name: name  # pyright: ignore[reportUnknownLambdaType]
        api.available = True
        api.appliance = _make_appliance(
            ErdApplianceType.OVEN,
            {ErdCode.UPPER_OVEN_KITCHEN_TIMER: timedelta(minutes=15)},
        )
        api.async_set_erd_value = AsyncMock()

        btn = GeErdClearTimerButton(
            api, ErdCode.UPPER_OVEN_KITCHEN_TIMER, erd_override="Kitchen Timer"
        )
        self.assertEqual(btn.unique_id, "ge_home_AABBCCDDEEFF_upper_oven_kitchen_timer_clear")
        self.assertEqual(btn.name, "Kitchen Timer Clear")
        self.assertEqual(btn.icon, "mdi:timer-off-outline")

        asyncio.run(btn.async_press())
        api.async_set_erd_value.assert_awaited_once_with(
            ErdCode.UPPER_OVEN_KITCHEN_TIMER, timedelta(seconds=0)
        )

    def test_microwave_has_number_and_clear_button_for_both_timers(self) -> None:
        appliance = _make_appliance(
            ErdApplianceType.MICROWAVE,
            {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "JVM7195",
                ErdCode.MICROWAVE_COOK_TIMER: timedelta(minutes=2),
                ErdCode.MICROWAVE_KITCHEN_TIMER: timedelta(minutes=5),
            },
        )
        api = MicrowaveApi(_make_coordinator(), appliance)
        api.pin_entity_identifier("AABBCCDDEEFF")
        api.build_entities_list()

        numbers = {
            e.erd_code for e in api.entities if isinstance(e, GeErdTimerNumber)
        }
        buttons = {
            e.erd_code for e in api.entities if isinstance(e, GeErdClearTimerButton)
        }
        self.assertEqual(
            numbers, {ErdCode.MICROWAVE_COOK_TIMER, ErdCode.MICROWAVE_KITCHEN_TIMER}
        )
        self.assertEqual(
            buttons, {ErdCode.MICROWAVE_COOK_TIMER, ErdCode.MICROWAVE_KITCHEN_TIMER}
        )

    def test_clear_button_omitted_when_timer_erd_not_in_known_properties(self) -> None:
        appliance = _make_appliance(
            ErdApplianceType.MICROWAVE,
            {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "PWB7030",
            },
        )
        api = MicrowaveApi(_make_coordinator(), appliance)
        api.pin_entity_identifier("AABBCCDDEEFF")
        api.build_entities_list()

        clear_buttons = [
            e for e in api.entities if isinstance(e, GeErdClearTimerButton)
        ]
        self.assertEqual(clear_buttons, [])

    def test_hood_has_timer_number_and_clear_button(self) -> None:
        appliance = _make_appliance(
            ErdApplianceType.HOOD,
            {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "UVC9300",
                ErdCode.HOOD_TIMER_AVAILABILITY: ErdOnOff.ON,
                ErdCode.HOOD_TIMER: timedelta(minutes=10),
            },
        )
        api = HoodApi(_make_coordinator(), appliance)
        api.pin_entity_identifier("AABBCCDDEEFF")
        api.build_entities_list()

        self.assertTrue(
            any(
                isinstance(e, GeErdTimerNumber) and e.erd_code == ErdCode.HOOD_TIMER
                for e in api.entities
            )
        )
        self.assertTrue(
            any(
                isinstance(e, GeErdClearTimerButton) and e.erd_code == ErdCode.HOOD_TIMER
                for e in api.entities
            )
        )

    def test_oven_and_cooktop_have_clear_timer_buttons(self) -> None:
        oven_appliance = _make_appliance(
            ErdApplianceType.OVEN,
            {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "JB735",
                ErdCode.UPPER_OVEN_KITCHEN_TIMER: timedelta(minutes=20),
            },
        )
        oven_api = OvenApi(_make_coordinator(), oven_appliance)
        oven_api.pin_entity_identifier("AABBCCDDEEFF")
        oven_api.build_entities_list()
        self.assertTrue(
            any(
                isinstance(e, GeErdClearTimerButton)
                and e.erd_code == ErdCode.UPPER_OVEN_KITCHEN_TIMER
                for e in oven_api.entities
            )
        )

        cooktop_appliance = _make_appliance(
            ErdApplianceType.COOKTOP,
            {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "CHP9530",
                ErdCode.UPPER_OVEN_KITCHEN_TIMER: timedelta(minutes=10),
            },
        )
        cooktop_api = CooktopApi(_make_coordinator(), cooktop_appliance)
        cooktop_api.pin_entity_identifier("AABBCCDDEEFF")
        cooktop_api.build_entities_list()
        self.assertTrue(
            any(
                isinstance(e, GeErdClearTimerButton)
                and e.erd_code == ErdCode.UPPER_OVEN_KITCHEN_TIMER
                for e in cooktop_api.entities
            )
        )


if __name__ == "__main__":
    unittest.main()
