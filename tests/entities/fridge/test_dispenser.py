"""Offline unit tests for the hot water of refrigerator dispensers."""

import asyncio
from datetime import timedelta
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from gehomesdk import (
    ErdCode,
    ErdCodeType,
    ErdFullNotFull,
    ErdHotWaterStatus,
    ErdPodStatus,
    ErdPresent,
    HotWaterStatus,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.restore_state import RestoredExtraData

from custom_components.ge_home.entities.fridge import GeDispenser

INTEGRATION = Path(__file__).parents[3] / "custom_components" / "ge_home"


class TestDispenser(unittest.TestCase):
    """The water heater has the presets of the SmartHQ app as its modes."""

    def setUp(self) -> None:
        self.values: dict[ErdCodeType, object] = {ErdCode.HOT_WATER_SET_TEMP: 0}
        self._set_status()
        self.api = MagicMock()
        self.api.appliance.get_erd_value.side_effect = self.values.__getitem__
        self.api.async_set_erd_value = AsyncMock(side_effect=self.values.__setitem__)
        self.entity = GeDispenser(self.api)
        self.hass = MagicMock()
        self.entity.hass = self.hass
        self._set_unit(UnitOfTemperature.FAHRENHEIT)

    def _set_unit(self, unit: UnitOfTemperature) -> None:
        self.hass.config.units.temperature_unit = unit

    def _set_status(
        self,
        brew_module: ErdPresent = ErdPresent.NA,
        pod_status: ErdPodStatus = ErdPodStatus.NA,
    ) -> None:
        self.values[ErdCode.HOT_WATER_STATUS] = HotWaterStatus(
            status=ErdHotWaterStatus.HEATING,
            time_until_ready=timedelta(seconds=117),
            current_temp=42,
            tank_full=ErdFullNotFull.NA,
            brew_module=brew_module,
            pod_status=pod_status,
        )

    def _set_mode(self, mode: str) -> object:
        """Set a mode and return the temperature that the appliance gets."""
        asyncio.run(self.entity.async_set_operation_mode(mode))
        return self.values[ErdCode.HOT_WATER_SET_TEMP]

    def test_modes_set_their_temperature(self) -> None:
        for mode, temperature in (
            ("warm", 90),
            ("hot_cocoa", 150),
            ("tea", 170),
            ("soup", 185),
            ("custom", 120),
            ("off", 0),
        ):
            with self.subTest(mode=mode):
                self.assertIn(mode, self.entity.operation_list)
                self.assertEqual(temperature, self._set_mode(mode))
                self.assertEqual(mode, self.entity.current_operation)
                self.assertEqual(
                    temperature or None, self.entity.native_target_temperature
                )

    def test_current_mode_is_not_sent_again(self) -> None:
        self._set_mode("off")
        self.api.async_set_erd_value.assert_not_awaited()

    def test_temperature_selects_mode(self) -> None:
        for temperature, mode in ((170.0, "tea"), (135.0, "custom")):
            with self.subTest(temperature=temperature):
                asyncio.run(self.entity.async_set_temperature(temperature=temperature))
                self.assertEqual(mode, self.entity.current_operation)
                self.assertIs(int, type(self.values[ErdCode.HOT_WATER_SET_TEMP]))

    def test_custom_returns_to_last_custom_temperature(self) -> None:
        # Set on the refrigerator
        self.values[ErdCode.HOT_WATER_SET_TEMP] = 135
        self.assertEqual("custom", self.entity.current_operation)
        self._set_mode("off")
        self.assertEqual(135, self._set_mode("custom"))

    def test_custom_temperature_is_restored(self) -> None:
        for stored, expected in ((140, 140), (20, 120), ("140", 120), (None, 120)):
            with self.subTest(stored=stored):
                entity = GeDispenser(self.api)
                data = RestoredExtraData({"custom_temperature": stored})
                with patch.object(
                    entity, "async_get_last_extra_data", AsyncMock(return_value=data)
                ):
                    asyncio.run(entity.async_added_to_hass())
                self.assertEqual(
                    {"custom_temperature": expected},
                    entity.extra_restore_state_data.as_dict(),
                )

    def test_limits(self) -> None:
        self.assertEqual((90, 185), (self.entity.min_temp, self.entity.max_temp))
        for temperature in (0, 89, 186):
            with (
                self.subTest(temperature=temperature),
                self.assertRaises(ServiceValidationError),
            ):
                asyncio.run(self.entity.async_set_temperature(temperature=temperature))
        self._set_status(ErdPresent.PRESENT, ErdPodStatus.REPLACE)
        self.assertEqual(190, self.entity.max_temp)

    def test_step_depends_on_unit(self) -> None:
        self.assertEqual(5, self.entity.target_temperature_step)
        self._set_unit(UnitOfTemperature.CELSIUS)
        self.assertIsNone(self.entity.target_temperature_step)

    def test_attributes_do_not_repeat_other_entities(self) -> None:
        self.assertEqual({"status"}, set(self.entity.extra_state_attributes))
        self.assertEqual(42, self.entity.native_current_temperature)

    def test_every_mode_has_a_name_and_an_icon(self) -> None:
        modes = set(self.entity.operation_list)
        for file in ("translations/en.json", "icons.json"):
            with self.subTest(file=file):
                content = json.loads((INTEGRATION / file).read_text("utf-8"))
                entity = content["entity"]["water_heater"]["hot_water"]
                mode = entity["state_attributes"]["operation_mode"]
                self.assertEqual(modes, set(mode["state"]))
