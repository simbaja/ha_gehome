"""Offline tests for standalone dual-zone wine chiller controls."""

from typing import Literal, cast
import unittest
from unittest.mock import AsyncMock, MagicMock

from gehomesdk import ErdCode, FridgeSetPointLimits, FridgeSetPoints
from homeassistant.components.water_heater import (
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util.unit_system import METRIC_SYSTEM

from custom_components.ge_home.devices import WineChillerApi
from custom_components.ge_home.entities.fridge.ge_wine_chiller_zone import (
    GeWineChillerZone,
)
from tests.wine_chiller import ChillerEvents


class TestWineChillerZone(unittest.IsolatedAsyncioTestCase):
    """Exercise both controls against one synthetic appliance cache."""

    def setUp(self) -> None:
        """Attach a real appliance API to a mocked SDK client in a metric HA system."""
        self.values: dict[ErdCode, object] = {
            ErdCode.SERIAL_NUMBER: "TEST0001",
            ErdCode.TEMPERATURE_SETTING: FridgeSetPoints(55, 56),
        }
        self.send = AsyncMock()
        appliance = MagicMock(initialized=True, available=True, mac_addr="020000000603")
        appliance.get_erd_value.side_effect = self.values.__getitem__
        appliance.translate_erd_code.side_effect = ErdCode
        events = ChillerEvents(appliance, self.values)
        self.send.side_effect = events.publish
        appliance.async_set_erd_value = self.send
        self.coordinator = MagicMock(
            online=True, use_legacy_naming=False, device_identifier_mode="mac_or_serial"
        )
        self.coordinator.hass.config.units = METRIC_SYSTEM
        self.api = WineChillerApi(self.coordinator, appliance)
        self.upper = GeWineChillerZone(self.api, "fridge")
        self.lower = GeWineChillerZone(self.api, "freezer")

    def test_identity(self) -> None:
        """Keep SDK keys and registry IDs independent of display names."""
        zones: tuple[tuple[Literal["fridge", "freezer"], str], ...] = (
            ("fridge", "Upper Zone"), ("freezer", "Lower Zone"),
        )
        for mode, identifier in (("mac_or_serial", "020000000603"), ("serial_or_mac", "TEST0001")):
            self.coordinator.device_identifier_mode = mode
            for legacy in (False, True):
                self.coordinator.use_legacy_naming = legacy
                for key, name in zones:
                    with self.subTest(mode=mode, legacy=legacy, key=key):
                        zone = GeWineChillerZone(self.api, key)
                        self.assertIsInstance(zone, WaterHeaterEntity)
                        self.assertEqual(zone.heater_type, key)
                        self.assertEqual(zone.unique_id, f"ge_home_{identifier}_{key}")
                        self.assertEqual(zone.name, f"{identifier} {name}" if legacy else name)
                        self.assertEqual(zone.has_entity_name, not legacy)
                        self.assertEqual(zone.icon, "mdi:glass-wine")

    def test_invalid_zone(self) -> None:
        """Reject unsupported keys even when a caller bypasses static typing."""
        with self.assertRaises(ValueError):
            GeWineChillerZone(self.api, cast(Literal["fridge", "freezer"], "drawer"))

    def test_readings(self) -> None:
        """Keep measured and requested temperatures distinct under metric display."""
        zones = (self.upper, self.lower)
        for zone in zones:
            self.assertEqual(zone.native_temperature_unit, UnitOfTemperature.FAHRENHEIT)
            self.assertIsNone(zone.native_current_temperature)
        self.assertEqual([z.native_target_temperature for z in zones], [55, 56])
        self.values[ErdCode.CURRENT_TEMPERATURE] = FridgeSetPoints(54, 58)
        del self.values[ErdCode.TEMPERATURE_SETTING]
        self.assertEqual([z.native_current_temperature for z in zones], [54, 58])
        self.assertEqual([z.native_target_temperature for z in zones], [None, None])

    async def test_independent_writes(self) -> None:
        """Preserve the current companion value as the cached pair changes."""
        for start, zone, request, expected in (
            ((55, 55), self.upper, 56, (56, 55)),
            ((55, 55), self.lower, 56, (55, 56)),
            ((55, 56), self.upper, 57, (57, 56)),
            ((56, 55), self.lower, 57, (56, 57)),
        ):
            with self.subTest(start=start, zone=zone.heater_type):
                self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(*start)
                self.send.reset_mock()
                await zone.async_set_temperature(temperature=request)
                self.send.assert_awaited_once_with(ErdCode.TEMPERATURE_SETTING, FridgeSetPoints(*expected))
                assert self.send.await_args is not None
                self.assertIsInstance(self.send.await_args.args[1], FridgeSetPoints)

    async def test_fallback_limits(self) -> None:
        """Accept both inclusive model bounds without reported limits."""
        for zone in (self.upper, self.lower):
            self.assertTrue(zone.available)
            self.assertEqual((zone.min_temp, zone.max_temp), (41, 61))
            self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(55, 56)
            for value in (41, 61):
                self.send.reset_mock()
                await zone.async_set_temperature(temperature=value)
                expected = FridgeSetPoints(value, 56) if zone is self.upper else FridgeSetPoints(55, value)
                self.send.assert_awaited_once_with(ErdCode.TEMPERATURE_SETTING, expected)

    async def test_reported_limits(self) -> None:
        """Respect independently narrower and wider ranges than the fallback."""
        self.values[ErdCode.SETPOINT_LIMITS] = FridgeSetPointLimits(45, 58, 40, 63)
        self.assertEqual((self.upper.min_temp, self.upper.max_temp), (45, 58))
        self.assertEqual((self.lower.min_temp, self.lower.max_temp), (40, 63))
        with self.assertRaises(ServiceValidationError):
            await self.upper.async_set_temperature(temperature=59)
        self.send.assert_not_called()
        await self.lower.async_set_temperature(temperature=62)
        self.send.assert_awaited_once_with(ErdCode.TEMPERATURE_SETTING, FridgeSetPoints(55, 62))

    async def test_malformed_limits(self) -> None:
        """Block shared writes if either reported range is unsafe."""
        for limits in (
            FridgeSetPointLimits(61, 41, 41, 61),
            FridgeSetPointLimits(41, 61, 55, 55),
            FridgeSetPointLimits(41, 61, 41, 256),
            FridgeSetPointLimits(True, 61, 41, 61),
            (41, 61),
        ):
            self.values[ErdCode.SETPOINT_LIMITS] = limits
            for zone in (self.upper, self.lower):
                self.assertFalse(zone.available)
                with self.assertRaises(ServiceValidationError):
                    await zone.async_set_temperature(temperature=55)
        self.send.assert_not_called()

    async def test_rounding(self) -> None:
        """Round native fractions including 13°C converted to 55.4°F."""
        for value, expected in ((55.4, 55), (55.5, 56), (55.9, 56)):
            self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(54, 56)
            self.send.reset_mock()
            await self.upper.async_set_temperature(temperature=value)
            self.send.assert_awaited_once_with(ErdCode.TEMPERATURE_SETTING, FridgeSetPoints(expected, 56))

    async def test_invalid_requests(self) -> None:
        """Validate before rounding and reject missing or nonfinite requests."""
        for zone in (self.upper, self.lower):
            with self.assertRaises(ServiceValidationError):
                await zone.async_set_temperature()
            for value in (
                None,
                "55",
                True,
                False,
                float("nan"),
                float("inf"),
                -float("inf"),
                40,
                40.9,
                61.1,
                62,
            ):
                with self.subTest(value=value), self.assertRaises(ServiceValidationError):
                    await zone.async_set_temperature(temperature=value)
        self.send.assert_not_called()

    async def test_malformed_target_readback(self) -> None:
        """A truncated setting can decode to bytes. Recover on the next valid pair."""
        for invalid in (bytes([55]), (55,), FridgeSetPoints(55, cast(int, None))):
            self.values[ErdCode.TEMPERATURE_SETTING] = invalid
            for zone in (self.upper, self.lower):
                with self.subTest(invalid=invalid, zone=zone.heater_type):
                    self.assertIsNone(zone.native_target_temperature)
                    with self.assertRaises(ServiceValidationError):
                        await zone.async_set_temperature(temperature=55)
        self.send.assert_not_called()
        self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(54, 57)
        self.assertEqual(self.upper.native_target_temperature, 54)
        self.assertEqual(self.lower.native_target_temperature, 57)

    async def test_incomplete_targets(self) -> None:
        """Never reconstruct an unavailable or invalid companion from defaults."""
        del self.values[ErdCode.TEMPERATURE_SETTING]
        with self.assertRaises(ServiceValidationError):
            await self.upper.async_set_temperature(temperature=55)
        for targets in (
            (55,),
            FridgeSetPoints(55, 62),
            FridgeSetPoints(40, 55),
            FridgeSetPoints(55, cast(int, None)),
            FridgeSetPoints(True, 55),
        ):
            self.values[ErdCode.TEMPERATURE_SETTING] = targets
            for zone in (self.upper, self.lower):
                with self.assertRaises(ServiceValidationError):
                    await zone.async_set_temperature(temperature=55)
        self.send.assert_not_called()

    async def test_read_only_modes(self) -> None:
        """Reflect appliance Sabbath status without offering zone mode changes."""
        for zone in (self.upper, self.lower):
            self.values.pop(ErdCode.SABBATH_MODE, None)
            self.assertEqual(zone.supported_features, WaterHeaterEntityFeature.TARGET_TEMPERATURE)
            self.assertEqual(zone.operation_list, [])
            self.assertEqual(zone.current_operation, "Normal")
            self.values[ErdCode.SABBATH_MODE] = False
            self.assertEqual(zone.current_operation, "Normal")
            self.values[ErdCode.SABBATH_MODE] = True
            self.assertEqual(zone.current_operation, "Sabbath Mode")
            for mode in ("Turbo Cool", "Turbo Freeze", "Normal", "Sabbath Mode"):
                with self.assertRaises(ServiceValidationError):
                    await zone.async_set_operation_mode(mode)
            with self.assertRaises(ServiceValidationError):
                await zone.async_set_sabbath_mode(False)
        self.send.assert_not_called()

    def test_no_refrigerator_attributes(self) -> None:
        """Exclude individual doors, ice makers and dispenser attributes."""
        for zone in (self.upper, self.lower):
            self.assertEqual(zone.extra_state_attributes, {})
