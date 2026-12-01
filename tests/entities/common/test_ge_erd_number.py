"""Offline unit tests for GeErdNumber and GeErdTimerNumber control_erd_code (#334)."""

from datetime import timedelta
import unittest
from unittest.mock import AsyncMock, MagicMock

from gehomesdk import ErdCode, ErdCodeType, ErdDataType
from homeassistant.const import UnitOfTime

from custom_components.ge_home.devices.base import ApplianceApi
from custom_components.ge_home.devices.dryer import DryerApi
from custom_components.ge_home.devices.washer import WasherApi
from custom_components.ge_home.devices.washer_dryer import WasherDryerApi
from custom_components.ge_home.entities.common.ge_erd_number import GeErdNumber
from custom_components.ge_home.entities.common.ge_erd_timer_number import (
    GeErdTimerNumber,
)


def _make_laundry_api(
    api_cls: type[ApplianceApi],
    *,
    has_delay_control: bool,
    delay_value: timedelta | None = None,
) -> tuple[ApplianceApi, MagicMock]:
    known: set[ErdCodeType] = {
        ErdCode.LAUNDRY_DELAY_TIME_REMAINING,
        ErdCode.LAUNDRY_REMOTE_STATUS,
    }
    if has_delay_control:
        known.add(ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL)

    erd_values: dict[ErdCodeType, object] = {
        ErdCode.SERIAL_NUMBER: "SN12345",
        ErdCode.LAUNDRY_DELAY_TIME_REMAINING: delay_value,
    }
    if has_delay_control:
        erd_values[ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL] = None

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_value(code: ErdCodeType) -> object:
        return erd_values[code]

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.known_properties = known
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_value.side_effect = _get_value
    appliance.get_erd_code_data_type.return_value = ErdDataType.INT
    appliance.async_set_erd_value = AsyncMock()

    coordinator = MagicMock()
    coordinator.online = True
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False
    return api_cls(coordinator, appliance), appliance


class TestGeErdNumberControlCode(unittest.IsolatedAsyncioTestCase):
    """Tests for split read/write ERDs on GeErdNumber and GeErdTimerNumber."""

    async def test_number_writes_to_control_erd_code_when_provided(self) -> None:
        api, appliance = _make_laundry_api(WasherApi, has_delay_control=True)
        num = GeErdNumber(
            api,
            ErdCode.LAUNDRY_DELAY_TIME_REMAINING,
            control_erd_code=ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL,
        )

        await num.async_set_native_value(42.0)

        appliance.async_set_erd_value.assert_awaited_once_with(
            ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL, 42
        )

    async def test_timer_number_reads_remaining_and_writes_control_erd(self) -> None:
        api, appliance = _make_laundry_api(
            WasherApi,
            has_delay_control=True,
            delay_value=timedelta(minutes=90),
        )
        timer_num = GeErdTimerNumber(
            api,
            ErdCode.LAUNDRY_DELAY_TIME_REMAINING,
            erd_override="laundry_delay_start_minutes",
            control_erd_code=ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL,
            min_value=0,
            max_value=1440,
        )

        self.assertEqual(90.0, timer_num.native_value)
        self.assertEqual(UnitOfTime.MINUTES, timer_num.native_unit_of_measurement)

        await timer_num.async_set_native_value(120.0)

        appliance.async_set_erd_value.assert_awaited_once_with(
            ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL, timedelta(minutes=120)
        )

    def test_laundry_devices_expose_delay_number_only_when_supported(self) -> None:
        for api_cls in (WasherApi, DryerApi, WasherDryerApi):
            api_with, _ = _make_laundry_api(api_cls, has_delay_control=True)
            numbers_with = [
                e for e in api_with.get_all_entities() if isinstance(e, GeErdTimerNumber)
            ]
            self.assertEqual(1, len(numbers_with))
            self.assertEqual(
                ErdCode.LAUNDRY_DELAY_TIME_REMAINING, numbers_with[0].erd_code
            )
            self.assertEqual(
                ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL, numbers_with[0].control_erd_code
            )

            api_without, _ = _make_laundry_api(api_cls, has_delay_control=False)
            numbers_without = [
                e
                for e in api_without.get_all_entities()
                if isinstance(e, GeErdTimerNumber)
            ]
            self.assertEqual(0, len(numbers_without))


if __name__ == "__main__":
    unittest.main()
