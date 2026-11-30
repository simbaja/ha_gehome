"""Offline unit tests for GeClimate fan mode behavior."""

import unittest
from unittest.mock import AsyncMock, MagicMock, call

from gehomesdk import (
    ErdAcFanSetting,
    ErdAcOperationMode,
    ErdCode,
    ErdCodeType,
    ErdOnOff,
)
from homeassistant.components.climate.const import HVACMode

from custom_components.ge_home.entities.ac.fan_mode_options import (
    AcFanModeOptionsConverter,
    AcFanOnlyFanModeOptionsConverter,
)
from custom_components.ge_home.entities.ac.ge_wac_climate import (
    WacHvacModeOptionsConverter,
)
from custom_components.ge_home.entities.common.ge_climate import GeClimate


def _make_climate(erd_values: dict[ErdCodeType, object]) -> tuple[GeClimate, MagicMock]:
    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get(code: ErdCodeType) -> object:
        return erd_values[code]

    def _try_get(code: ErdCodeType) -> object | None:
        return erd_values.get(code)

    api = MagicMock()
    api.available = True
    api.entity_identifier = "AC123"
    api.use_legacy_naming = False
    api.appliance.translate_erd_code.side_effect = _translate
    api.appliance.get_erd_value.side_effect = _get
    api.try_get_erd_value.side_effect = _try_get
    api.async_set_erd_value = AsyncMock()

    climate = GeClimate(
        api,
        WacHvacModeOptionsConverter(),
        AcFanModeOptionsConverter(),
        AcFanOnlyFanModeOptionsConverter(),
    )
    return climate, api


class TestGeClimateFanModes(unittest.IsolatedAsyncioTestCase):
    """Tests for dynamic fan_modes and FAN_ONLY mode transitions (#384)."""

    def test_fan_modes_updates_dynamically_with_hvac_mode(self) -> None:
        erd_values: dict[ErdCodeType, object] = {
            ErdCode.AC_POWER_STATUS: ErdOnOff.ON,
            ErdCode.AC_OPERATION_MODE: ErdAcOperationMode.COOL,
            ErdCode.AC_FAN_SETTING: ErdAcFanSetting.AUTO,
        }
        climate, _ = _make_climate(erd_values)

        self.assertEqual(["Auto", "Low", "Med", "High"], climate.fan_modes)
        self.assertEqual("Auto", climate.fan_mode)

        erd_values[ErdCode.AC_OPERATION_MODE] = ErdAcOperationMode.FAN_ONLY
        self.assertEqual(["Low", "Med", "High"], climate.fan_modes)
        # Even if the appliance still reports AUTO, fan_mode coerces to a valid option.
        self.assertEqual("Low", climate.fan_mode)
        self.assertIn(climate.fan_mode, climate.fan_modes)

        erd_values[ErdCode.AC_OPERATION_MODE] = ErdAcOperationMode.AUTO
        self.assertEqual(["Auto", "Low", "Med", "High"], climate.fan_modes)

    async def test_set_fan_only_coerces_auto_fan_to_low(self) -> None:
        erd_values: dict[ErdCodeType, object] = {
            ErdCode.AC_POWER_STATUS: ErdOnOff.ON,
            ErdCode.AC_OPERATION_MODE: ErdAcOperationMode.AUTO,
            ErdCode.AC_FAN_SETTING: ErdAcFanSetting.AUTO,
        }
        climate, api = _make_climate(erd_values)

        await climate.async_set_hvac_mode(HVACMode.FAN_ONLY)

        self.assertEqual(
            [
                call(ErdCode.AC_OPERATION_MODE, ErdAcOperationMode.FAN_ONLY),
                call(ErdCode.AC_FAN_SETTING, ErdAcFanSetting.LOW),
            ],
            api.async_set_erd_value.await_args_list,
        )

    async def test_set_fan_only_preserves_valid_fan_speed(self) -> None:
        erd_values: dict[ErdCodeType, object] = {
            ErdCode.AC_POWER_STATUS: ErdOnOff.ON,
            ErdCode.AC_OPERATION_MODE: ErdAcOperationMode.COOL,
            ErdCode.AC_FAN_SETTING: ErdAcFanSetting.HIGH,
        }
        climate, api = _make_climate(erd_values)

        await climate.async_set_hvac_mode(HVACMode.FAN_ONLY)

        api.async_set_erd_value.assert_awaited_once_with(
            ErdCode.AC_OPERATION_MODE, ErdAcOperationMode.FAN_ONLY
        )


if __name__ == "__main__":
    unittest.main()
