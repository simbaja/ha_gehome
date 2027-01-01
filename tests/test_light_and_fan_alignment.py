"""Unit tests for native light and fan entity alignment."""

import asyncio
from typing import Any
import unittest
from unittest.mock import AsyncMock, MagicMock

from gehomesdk import (
    ErdApplianceType,
    ErdCode,
    ErdCodeClass,
    ErdCodeType,
    ErdHoodFanSpeed,
    ErdHoodFanSpeedAvailability,
    ErdHoodLightLevel,
    ErdHoodLightLevelAvailability,
    ErdOimLightLevel,
    ErdOvenLightLevel,
)
from homeassistant.components.light import ATTR_BRIGHTNESS
from homeassistant.components.light.const import ColorMode

from custom_components.ge_home.devices.microwave import MicrowaveApi
from custom_components.ge_home.devices.oim import OimApi
from custom_components.ge_home.devices.ucim import UcimApi
from custom_components.ge_home.entities import (
    GeErdLight,
    GeErdSelect,
    GeHoodFan,
    GeHoodFanSpeedSelect,
    GeHoodLight,
    GeHoodLightLevelSelect,
    GeOimLight,
    GeOvenLight,
)


def _make_appliance(
    appliance_type: ErdApplianceType,
    erd_values: dict[ErdCodeType, Any],
    *,
    mac: str = "AABBCCDDEEFF",
) -> MagicMock:
    appliance = MagicMock()
    appliance.mac_addr = mac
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
    appliance.get_erd_code_class.return_value = ErdCodeClass.LIGHT
    return appliance


def _make_api(erd_values: dict[ErdCodeType, Any]) -> MagicMock:
    api = MagicMock()
    api.mac_addr = "AABBCCDDEEFF"
    api.serial_number = "SER123"
    api.entity_identifier = "AABBCCDDEEFF"
    api.use_legacy_naming = False
    api.native_entity_name.side_effect = lambda name: name  # pyright: ignore[reportUnknownLambdaType]
    api.available = True
    api.appliance = _make_appliance(ErdApplianceType.OVEN, erd_values)

    def _try_get(code: ErdCodeType) -> Any:
        return erd_values.get(code)

    api.try_get_erd_value.side_effect = _try_get
    api.async_set_erd_value = AsyncMock()
    return api


class TestLightAndFanAlignment(unittest.TestCase):
    """Tests for Phase 2 light and fan entity alignment."""

    def test_ge_erd_light_supported_color_modes_respects_color_mode(self) -> None:
        api = _make_api({ErdCode.INTERIOR_LIGHT: 50})
        onoff_light = GeErdLight(api, ErdCode.INTERIOR_LIGHT, color_mode=ColorMode.ONOFF)
        self.assertEqual(onoff_light.supported_color_modes, {ColorMode.ONOFF})

        dim_light = GeErdLight(api, ErdCode.INTERIOR_LIGHT, color_mode=ColorMode.BRIGHTNESS)
        self.assertEqual(dim_light.supported_color_modes, {ColorMode.BRIGHTNESS})

    def test_oven_light_onoff_and_dimmable_and_naming(self) -> None:
        # Non-dimmable single oven
        api_onoff = _make_api(
            {
                ErdCode.UPPER_OVEN_LIGHT: ErdOvenLightLevel.OFF,
                ErdCode.UPPER_OVEN_LIGHT_AVAILABILITY: MagicMock(
                    is_available=True, dim_available=False
                ),
            }
        )
        light = GeOvenLight(api_onoff, ErdCode.UPPER_OVEN_LIGHT, erd_override="Oven Light")
        self.assertEqual(light.name, "Oven Light")
        self.assertEqual(light.supported_color_modes, {ColorMode.ONOFF})
        self.assertIsNone(light.brightness)
        self.assertFalse(light.is_on)

        # Dimmable double oven cavities get distinct names and brightness support
        api_dim = _make_api(
            {
                ErdCode.UPPER_OVEN_LIGHT: ErdOvenLightLevel.DIM,
                ErdCode.UPPER_OVEN_LIGHT_AVAILABILITY: MagicMock(
                    is_available=True, dim_available=True
                ),
                ErdCode.LOWER_OVEN_LIGHT: ErdOvenLightLevel.HIGH,
                ErdCode.LOWER_OVEN_LIGHT_AVAILABILITY: MagicMock(
                    is_available=True, dim_available=True
                ),
            }
        )
        upper = GeOvenLight(api_dim, ErdCode.UPPER_OVEN_LIGHT, erd_override="Upper Oven Light")
        lower = GeOvenLight(api_dim, ErdCode.LOWER_OVEN_LIGHT)
        self.assertEqual(upper.name, "Upper Oven Light")
        self.assertEqual(lower.name, "Lower Oven Light")
        self.assertEqual(upper.supported_color_modes, {ColorMode.BRIGHTNESS})
        self.assertEqual(upper.brightness, 128)
        self.assertEqual(lower.brightness, 255)
        self.assertTrue(upper.is_on)

        asyncio.run(upper.async_turn_on(**{ATTR_BRIGHTNESS: 64}))
        api_dim.async_set_erd_value.assert_awaited_with(
            ErdCode.UPPER_OVEN_LIGHT, ErdOvenLightLevel.DIM
        )
        asyncio.run(upper.async_turn_on(**{ATTR_BRIGHTNESS: 200}))
        api_dim.async_set_erd_value.assert_awaited_with(
            ErdCode.UPPER_OVEN_LIGHT, ErdOvenLightLevel.HIGH
        )
        asyncio.run(upper.async_turn_off())
        api_dim.async_set_erd_value.assert_awaited_with(
            ErdCode.UPPER_OVEN_LIGHT, ErdOvenLightLevel.OFF
        )

    def test_oim_and_ucim_expose_native_light_and_disable_legacy_select(self) -> None:
        coordinator = MagicMock()
        coordinator.use_legacy_naming = False
        coordinator.device_identifier_mode = "mac_or_serial"
        coordinator.online = True

        for api_cls, app_type in (
            (OimApi, ErdApplianceType.OPAL_ICE_MAKER),
            (UcimApi, ErdApplianceType.UNDER_COUNTER_ICE_MAKER),
        ):
            erd_values: dict[ErdCodeType, Any] = {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "XPIO13BCBT",
                ErdCode.OIM_LIGHT_LEVEL: ErdOimLightLevel.DIM,
            }
            appliance = _make_appliance(app_type, erd_values)
            api = api_cls(coordinator, appliance)
            api.pin_entity_identifier("AABBCCDDEEFF")
            entities = api.get_all_entities()

            lights = [e for e in entities if isinstance(e, GeOimLight)]
            selects = [
                e
                for e in entities
                if isinstance(e, GeErdSelect) and e.erd_code == ErdCode.OIM_LIGHT_LEVEL
            ]
            self.assertEqual(len(lights), 1)
            self.assertEqual(len(selects), 1)
            self.assertTrue(lights[0].entity_registry_enabled_default)
            self.assertFalse(selects[0].entity_registry_enabled_default)
            self.assertEqual(lights[0].brightness, 128)
            self.assertTrue(lights[0].is_on)

    def test_microwave_exposes_native_hood_fan_and_light(self) -> None:
        coordinator = MagicMock()
        coordinator.use_legacy_naming = False
        coordinator.device_identifier_mode = "mac_or_serial"
        coordinator.online = True

        erd_values: dict[ErdCodeType, Any] = {
            ErdCode.SERIAL_NUMBER: "SER123",
            ErdCode.MODEL_NUMBER: "JVM7195",
            ErdCode.HOOD_FAN_SPEED_AVAILABILITY: ErdHoodFanSpeedAvailability(
                off_available=True,
                low_available=True,
                med_available=True,
                high_available=True,
                boost_available=False,
                raw_value="0F",
            ),
            ErdCode.HOOD_FAN_SPEED: ErdHoodFanSpeed.LOW,
            ErdCode.HOOD_LIGHT_LEVEL_AVAILABILITY: ErdHoodLightLevelAvailability(
                off_available=True,
                dim_available=True,
                high_available=True,
                raw_value="07",
            ),
            ErdCode.HOOD_LIGHT_LEVEL: ErdHoodLightLevel.DIM,
        }
        appliance = _make_appliance(ErdApplianceType.MICROWAVE, erd_values)
        api = MicrowaveApi(coordinator, appliance)
        api.pin_entity_identifier("AABBCCDDEEFF")
        entities = api.get_all_entities()

        fans = [e for e in entities if isinstance(e, GeHoodFan)]
        lights = [e for e in entities if isinstance(e, GeHoodLight)]
        fan_selects = [e for e in entities if isinstance(e, GeHoodFanSpeedSelect)]
        light_selects = [e for e in entities if isinstance(e, GeHoodLightLevelSelect)]

        self.assertEqual(len(fans), 1)
        self.assertEqual(len(lights), 1)
        self.assertTrue(fans[0].entity_registry_enabled_default)
        self.assertTrue(lights[0].entity_registry_enabled_default)
        self.assertEqual(len(fan_selects), 1)
        self.assertEqual(len(light_selects), 1)
        self.assertFalse(fan_selects[0].entity_registry_enabled_default)
        self.assertFalse(light_selects[0].entity_registry_enabled_default)


if __name__ == "__main__":
    unittest.main()
