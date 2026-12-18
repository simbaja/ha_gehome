"""Offline unit tests for GeErdPeriodicEnergySensor (per-period 0xd007, #335)."""

from datetime import UTC, datetime
from typing import Any
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from gehomesdk import ErdCode, ErdCodeType, ErdEncoder
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorExtraStoredData,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.helpers.restore_state import RestoredExtraData

from custom_components.ge_home.devices.base import ApplianceApi
from custom_components.ge_home.entities.common.ge_erd_periodic_energy_sensor import (
    GeErdPeriodicEnergySensor,
    PeriodicEnergyExtraStoredData,
)

_UTCNOW = (
    "custom_components.ge_home.entities.common."
    "ge_erd_periodic_energy_sensor.dt_util.utcnow"
)
_T1 = datetime(2026, 12, 17, 18, 55, 50, tzinfo=UTC)
_T2 = datetime(2026, 12, 17, 19, 56, 1, tzinfo=UTC)
_T3 = datetime(2026, 12, 17, 20, 55, 40, tzinfo=UTC)


def _raw_wh(value: int) -> str:
    return f"{value:08x}"


def _raw(value: int) -> dict[ErdCodeType, str]:
    return {ErdCode.RESOURCE_CUMULATIVE_ENERGY: _raw_wh(value)}


def _make_sensor(
    raw_values: dict[ErdCodeType, str],
    report_times: dict[ErdCodeType, str] | None = None,
) -> GeErdPeriodicEnergySensor:
    """Build the sensor on a real ERD encoder; mutate raw_values to simulate updates.

    With report_times (mutable too), the appliance has gehomesdk's
    get_erd_report_time; without it, it behaves like an older gehomesdk.
    """
    encoder = ErdEncoder()

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_value(code: ErdCodeType) -> object:
        return encoder.decode_value(code, raw_values[code])

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_code_class.side_effect = encoder.get_code_class
    appliance.get_erd_code_data_type.side_effect = encoder.get_data_type
    appliance.get_erd_value.side_effect = _get_value
    if report_times is None:
        del appliance.get_erd_report_time
    else:
        appliance.get_erd_report_time.side_effect = report_times.get

    coordinator = MagicMock()
    coordinator.online = True
    coordinator.hass.config.units.temperature_unit = UnitOfTemperature.FAHRENHEIT
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False
    api = ApplianceApi(coordinator, appliance)

    return GeErdPeriodicEnergySensor(
        api,
        ErdCode.RESOURCE_CUMULATIVE_ENERGY,
        uom_override="Wh",
        device_class_override=SensorDeviceClass.ENERGY,
        entity_category=EntityCategory.DIAGNOSTIC,
    )


class TestPeriodicEnergySensorMetadata(unittest.TestCase):
    """The sensor must be a valid Home Assistant 'total' energy sensor."""

    def test_state_class_is_total(self) -> None:
        sensor = _make_sensor(_raw(38))
        self.assertEqual(SensorStateClass.TOTAL, sensor.state_class)
        self.assertEqual(SensorDeviceClass.ENERGY, sensor.device_class)
        self.assertEqual("Wh", sensor.native_unit_of_measurement)
        self.assertEqual(38, sensor.native_value)

    def test_state_attributes_carry_last_reset(self) -> None:
        sensor = _make_sensor(_raw(38))
        with patch(_UTCNOW, return_value=_T1):
            # Home Assistant raises here if last_reset is paired with a
            # state class other than TOTAL.
            attributes = sensor.state_attributes
        self.assertEqual({"last_reset": _T1.isoformat()}, attributes)


class TestPeriodicEnergySensorLastReset(unittest.TestCase):
    """A new reported value starts a new period; repeats of it do not."""

    def test_first_value_starts_a_period(self) -> None:
        sensor = _make_sensor(_raw(38))
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)

    def test_same_value_keeps_the_period(self) -> None:
        sensor = _make_sensor(_raw(38))
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T1, sensor.last_reset)

    def test_changed_value_starts_a_new_period_even_when_lower(self) -> None:
        raw = _raw(47)
        sensor = _make_sensor(raw)
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)

        raw[ErdCode.RESOURCE_CUMULATIVE_ENERGY] = _raw_wh(38)
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(38, sensor.native_value)
            self.assertEqual(_T2, sensor.last_reset)

        raw[ErdCode.RESOURCE_CUMULATIVE_ENERGY] = _raw_wh(131)
        with patch(_UTCNOW, return_value=_T3):
            self.assertEqual(_T3, sensor.last_reset)

    def test_missing_value_keeps_the_period(self) -> None:
        raw = _raw(38)
        sensor = _make_sensor(raw)
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)

        del raw[ErdCode.RESOURCE_CUMULATIVE_ENERGY]
        with patch(_UTCNOW, return_value=_T2):
            self.assertIsNone(sensor.native_value)
            self.assertEqual(_T1, sensor.last_reset)


_R1 = "2026-12-18T12:56:20.112Z"
_R2 = "2026-12-18T13:56:32.629Z"


class TestPeriodicEnergySensorReportTime(unittest.TestCase):
    """With gehomesdk report times, a repeated hourly value still counts."""

    def _sensor(self, report_time: str) -> tuple[
        GeErdPeriodicEnergySensor, dict[ErdCodeType, str], dict[ErdCodeType, str]
    ]:
        raw = _raw(38)
        times: dict[ErdCodeType, str] = {
            ErdCode.RESOURCE_CUMULATIVE_ENERGY: report_time
        }
        return _make_sensor(raw, times), raw, times

    def test_same_value_with_new_report_time_starts_a_new_period(self) -> None:
        sensor, _, times = self._sensor(_R1)
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)

        times[ErdCode.RESOURCE_CUMULATIVE_ENERGY] = _R2
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T2, sensor.last_reset)

    def test_poll_with_same_report_time_keeps_the_period(self) -> None:
        # The coordinator's 30 s cache polls repeat the value and its time.
        sensor, _, _ = self._sensor(_R1)
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T1, sensor.last_reset)
            self.assertEqual(_T1, sensor.last_reset)

    def test_changed_value_starts_a_new_period(self) -> None:
        sensor, raw, times = self._sensor(_R1)
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)

        raw[ErdCode.RESOURCE_CUMULATIVE_ENERGY] = _raw_wh(47)
        times[ErdCode.RESOURCE_CUMULATIVE_ENERGY] = _R2
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T2, sensor.last_reset)

    def test_value_without_time_then_poll_with_time_is_one_period(self) -> None:
        # A push without a time starts the period; the next poll brings that
        # report's time, which must not start another.
        sensor, raw, times = self._sensor(_R1)
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)

        raw[ErdCode.RESOURCE_CUMULATIVE_ENERGY] = _raw_wh(47)
        del times[ErdCode.RESOURCE_CUMULATIVE_ENERGY]
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T2, sensor.last_reset)

        times[ErdCode.RESOURCE_CUMULATIVE_ENERGY] = _R2
        with patch(_UTCNOW, return_value=_T3):
            self.assertEqual(_T2, sensor.last_reset)

    def test_same_time_in_another_format_is_not_a_new_report(self) -> None:
        sensor, _, times = self._sensor("2026-12-18T12:56:20Z")
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)

        times[ErdCode.RESOURCE_CUMULATIVE_ENERGY] = "2026-12-18T12:56:20.000Z"
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T1, sensor.last_reset)

    def test_older_report_time_is_not_a_new_report(self) -> None:
        sensor, _, times = self._sensor(_R2)
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)

        times[ErdCode.RESOURCE_CUMULATIVE_ENERGY] = _R1
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T1, sensor.last_reset)
        # ...and it doesn't replace the newer time either.
        times[ErdCode.RESOURCE_CUMULATIVE_ENERGY] = _R2
        with patch(_UTCNOW, return_value=_T3):
            self.assertEqual(_T1, sensor.last_reset)

    def test_report_time_is_saved_for_restore(self) -> None:
        sensor, _, _ = self._sensor(_R1)
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)
        self.assertEqual(
            _R1, sensor.extra_restore_state_data.as_dict()["last_report_time"]
        )


class TestPeriodicEnergySensorRestore(unittest.IsolatedAsyncioTestCase):
    """A restart must not count the current period a second time."""

    async def _added_with_extra_data(
        self,
        value: int,
        extra_data: dict[str, Any] | None,
        report_time: str | None = None,
    ) -> GeErdPeriodicEnergySensor:
        times: dict[ErdCodeType, str] | None = (
            {ErdCode.RESOURCE_CUMULATIVE_ENERGY: report_time}
            if report_time is not None
            else None
        )
        sensor = _make_sensor(_raw(value), times)
        stored = RestoredExtraData(extra_data) if extra_data is not None else None
        with patch.object(
            GeErdPeriodicEnergySensor,
            "async_get_last_extra_data",
            AsyncMock(return_value=stored),
        ):
            await sensor.async_added_to_hass()
        return sensor

    def _stored(self, last_value: float, last_reset: datetime) -> dict[str, Any]:
        return PeriodicEnergyExtraStoredData(
            int(last_value), "Wh", last_value, last_reset
        ).as_dict()

    async def test_same_value_after_restart_keeps_restored_period(self) -> None:
        sensor = await self._added_with_extra_data(38, self._stored(38, _T1))
        self.assertTrue(sensor.added)
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T1, sensor.last_reset)

    async def test_new_value_after_restart_starts_a_new_period(self) -> None:
        sensor = await self._added_with_extra_data(47, self._stored(38, _T1))
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T2, sensor.last_reset)

    async def test_restore_does_not_depend_on_the_state_or_its_attributes(
        self,
    ) -> None:
        # The stored state may be "0.038" (kWh display) or "unavailable" with
        # no attributes; the period comes from the native-unit extra data.
        sensor = await self._added_with_extra_data(38, self._stored(38, _T1))
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T1, sensor.last_reset)

    async def test_saved_data_round_trips(self) -> None:
        sensor = _make_sensor(_raw(38))
        with patch(_UTCNOW, return_value=_T1):
            self.assertEqual(_T1, sensor.last_reset)
        saved = sensor.extra_restore_state_data.as_dict()
        self.assertEqual(38, saved["native_value"])
        self.assertEqual("Wh", saved["native_unit_of_measurement"])

        restarted = await self._added_with_extra_data(38, saved)
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T1, restarted.last_reset)

    async def test_same_report_time_after_restart_keeps_restored_period(
        self,
    ) -> None:
        stored = PeriodicEnergyExtraStoredData(38, "Wh", 38, _T1, _R1).as_dict()
        sensor = await self._added_with_extra_data(38, stored, _R1)
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T1, sensor.last_reset)

    async def test_repeated_hour_reported_while_down_is_counted(self) -> None:
        # The fridge reported the same Wh again while Home Assistant was down.
        stored = PeriodicEnergyExtraStoredData(38, "Wh", 38, _T1, _R1).as_dict()
        sensor = await self._added_with_extra_data(38, stored, _R2)
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T2, sensor.last_reset)

    async def test_data_saved_before_report_times_does_not_double_count(
        self,
    ) -> None:
        # Saved by the first version of this sensor, which had no report time.
        stored = self._stored(38, _T1)
        stored.pop("last_report_time")
        sensor = await self._added_with_extra_data(38, stored, _R1)
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T1, sensor.last_reset)

    async def test_plain_sensor_data_is_not_a_period(self) -> None:
        # e.g. data saved by another RestoreSensor, with no period fields
        plain = SensorExtraStoredData(38, "Wh").as_dict()
        sensor = await self._added_with_extra_data(38, plain)
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T2, sensor.last_reset)

    async def test_no_previous_data(self) -> None:
        # e.g. the first start after upgrading from the total_increasing sensor
        sensor = await self._added_with_extra_data(38, None)
        with patch(_UTCNOW, return_value=_T2):
            self.assertEqual(_T2, sensor.last_reset)


if __name__ == "__main__":
    unittest.main()
