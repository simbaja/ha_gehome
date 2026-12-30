"""Offline characterization of the eight standalone wine chiller sensors."""

from typing import Literal, cast
import unittest
from unittest.mock import AsyncMock, MagicMock

from gehomesdk import (
    ErdCode,
    ErdCodeClass,
    ErdDoorStatus,
    FridgeDoorStatus,
    FridgeSetPointLimits,
    FridgeSetPoints,
)
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM

from custom_components.ge_home.devices import FridgeApi
from custom_components.ge_home.entities.fridge.ge_wine_chiller_sensor import (
    GeWineChillerDoorBinarySensor,
    GeWineChillerDoorStatusSensor,
    GeWineChillerZoneSensor,
)

_Zone = Literal["fridge", "freezer"]
_Kind = Literal["setpoint", "min", "max"]
_CASES: tuple[tuple[_Zone, _Kind, str, str, str], ...] = (
    ("fridge", "setpoint", "Upper Zone Setpoint", "temperature_setting_fridge", "mdi:thermometer"),
    ("freezer", "setpoint", "Lower Zone Setpoint", "temperature_setting_freezer", "mdi:thermometer"),
    ("fridge", "min", "Upper Zone Minimum", "setpoint_limits_fridge_min", "mdi:thermometer-low"),
    ("fridge", "max", "Upper Zone Maximum", "setpoint_limits_fridge_max", "mdi:thermometer-high"),
    ("freezer", "min", "Lower Zone Minimum", "setpoint_limits_freezer_min", "mdi:thermometer-low"),
    ("freezer", "max", "Lower Zone Maximum", "setpoint_limits_freezer_max", "mdi:thermometer-high"),
)
_C = ErdDoorStatus.CLOSED
_O = ErdDoorStatus.OPEN
_NA = ErdDoorStatus.NA
_CLOSED = FridgeDoorStatus(_C, _C, _C, _C, "Closed")
_OPEN = FridgeDoorStatus(_O, _C, _C, _C, "Fridge Open")


class TestWineChillerSensors(unittest.TestCase):
    """Read changing typed SDK values through the appliance API without routing."""

    def setUp(self) -> None:
        """Provide a synthetic appliance with no initial temperature or door data."""
        self.values: dict[ErdCode, object] = {ErdCode.SERIAL_NUMBER: "TEST0001"}
        self.appliance = MagicMock(initialized=True, available=True, mac_addr="020000000603")
        self.appliance.get_erd_value.side_effect = self.values.__getitem__

        def translate(code: ErdCode) -> ErdCode:
            return code

        self.appliance.translate_erd_code.side_effect = translate
        self.appliance.get_erd_code_class.return_value = ErdCodeClass.GENERAL
        self.appliance.async_set_erd_value = AsyncMock()
        self.coordinator = MagicMock(
            online=True, use_legacy_naming=False, device_identifier_mode="mac_or_serial"
        )
        self.api = FridgeApi(self.coordinator, self.appliance)
        self.temperatures = [GeWineChillerZoneSensor(self.api, zone, kind) for zone, kind, *_ in _CASES]
        self.door = GeWineChillerDoorBinarySensor(self.api)
        self.status = GeWineChillerDoorStatusSensor(self.api)

    def tearDown(self) -> None:
        """Guard all construction, state transitions and metadata reads against writes."""
        self.appliance.async_set_erd_value.assert_not_called()

    def test_identity(self) -> None:
        """Preserve all platform IDs and both naming conventions."""
        for mode, identifier in (("mac_or_serial", "020000000603"), ("serial_or_mac", "TEST0001")):
            self.coordinator.device_identifier_mode = mode
            for legacy in (False, True):
                self.coordinator.use_legacy_naming = legacy
                prefix = f"{identifier} " if legacy else ""
                for zone, kind, name, suffix, icon in _CASES:
                    with self.subTest(mode=mode, legacy=legacy, name=name):
                        sensor = GeWineChillerZoneSensor(self.api, zone, kind)
                        self.assertIsInstance(sensor, SensorEntity)
                        self.assertEqual(sensor.unique_id, f"ge_home_{identifier}_{suffix}")
                        self.assertEqual(sensor.name, prefix + name)
                        self.assertEqual(sensor.icon, icon)
                        self.assertEqual(sensor.device_class, SensorDeviceClass.TEMPERATURE)
                        self.assertIsNone(sensor.state_class)
                        category = None if kind == "setpoint" else EntityCategory.DIAGNOSTIC
                        self.assertEqual(sensor.entity_category, category)
                door = GeWineChillerDoorBinarySensor(self.api)
                status = GeWineChillerDoorStatusSensor(self.api)
                self.assertIsInstance(door, BinarySensorEntity)
                self.assertEqual(door.name, prefix + "Door")
                self.assertEqual(door.unique_id, f"ge_home_{identifier}_door_status_any_open")
                self.assertEqual(door.device_class, BinarySensorDeviceClass.DOOR)
                self.assertIsNone(door.entity_category)
                self.assertIsInstance(status, SensorEntity)
                self.assertEqual(status.name, prefix + "Door Status")
                self.assertEqual(status.unique_id, f"ge_home_{identifier}_door_status")
                self.assertEqual(status.entity_category, EntityCategory.DIAGNOSTIC)
                self.assertIsNone(status.device_class)
                self.assertEqual(status.icon, "mdi:door")

    def test_invalid_construction(self) -> None:
        """Reject unsupported combinations from dynamically typed callers."""
        with self.assertRaises(ValueError):
            GeWineChillerZoneSensor(self.api, cast(_Zone, "drawer"), "min")
        with self.assertRaises(ValueError):
            GeWineChillerZoneSensor(self.api, "fridge", cast(_Kind, "freezer_max"))

    def test_native_temperatures(self) -> None:
        """Leave conversion of asymmetric Fahrenheit readings to Home Assistant."""
        self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(50, 56)
        self.values[ErdCode.SETPOINT_LIMITS] = FridgeSetPointLimits(42, 54, 48, 60)
        for units in (US_CUSTOMARY_SYSTEM, METRIC_SYSTEM):
            self.coordinator.hass.config.units = units
            for (zone, kind, *_), expected in zip(_CASES, (50, 56, 42, 54, 48, 60), strict=True):
                sensor = GeWineChillerZoneSensor(self.api, zone, kind)
                self.assertEqual(sensor.native_value, expected)
                self.assertEqual(sensor.native_unit_of_measurement, UnitOfTemperature.FAHRENHEIT)
                self.assertIsNone(sensor.extra_state_attributes)

    def test_missing_temperatures(self) -> None:
        """Never expose controller defaults as reported limits."""
        for sensor in self.temperatures:
            self.assertIsNone(sensor.native_value)
        self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(55, 56)
        self.assertEqual([s.native_value for s in self.temperatures], [55, 56, None, None, None, None])

    def test_invalid_setpoints(self) -> None:
        """Reject incomplete, mistyped and undecoded target pairs until recovery."""
        for bad in (
            b"bad",
            (55,),
            FridgeSetPoints(True, 56),
            FridgeSetPoints(55, cast(int, "56")),
            FridgeSetPoints(55, 256),
            FridgeSetPointLimits(41, 61, 41, 61),
        ):
            self.values[ErdCode.TEMPERATURE_SETTING] = bad
            self.assertEqual([s.native_value for s in self.temperatures[:2]], [None, None])
        self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(51, 53)
        self.assertEqual([s.native_value for s in self.temperatures[:2]], [51, 53])

    def test_invalid_limits(self) -> None:
        """Reject the entire limits reading when either compartment is invalid."""
        for bad in (
            b"bad",
            (41, 61),
            FridgeSetPoints(55, 56),
            FridgeSetPointLimits(True, 61, 41, 61),
            FridgeSetPointLimits(41, 61, 50, 50),
            FridgeSetPointLimits(61, 41, 41, 61),
            FridgeSetPointLimits(41, 61, 41, 128),
            FridgeSetPointLimits(41, 61, cast(int, None), 61),
        ):
            self.values[ErdCode.SETPOINT_LIMITS] = bad
            self.assertEqual([s.native_value for s in self.temperatures[2:]], [None] * 4)
        self.values[ErdCode.SETPOINT_LIMITS] = FridgeSetPointLimits(40, 58, 42, 62)
        self.assertEqual([s.native_value for s in self.temperatures[2:]], [40, 58, 42, 62])

    def test_aggregate_door(self) -> None:
        """Follow the physical door and other SDK aggregate indications without leaking labels."""
        for value in (
            _CLOSED,
            _OPEN,
            _CLOSED,
            FridgeDoorStatus(_C, _O, _C, _C, "Fridge Open"),
            FridgeDoorStatus(_C, _C, _O, _C, "Freezer Open"),
            FridgeDoorStatus(_C, _C, _C, _O, "Drawer Open"),
            FridgeDoorStatus(_O, _C, _C, _O, "Multiple Open"),
        ):
            self.values[ErdCode.DOOR_STATUS] = value
            opened = value != _CLOSED
            self.assertIs(self.door.is_on, opened)
            self.assertEqual(self.status.native_value, "Open" if opened else "Closed")
            self.assertEqual(self.door.icon, "mdi:door-open" if opened else "mdi:door-closed")
            self.assertIsNone(self.status.extra_state_attributes)

    def test_indeterminate_door(self) -> None:
        """Avoid interpreting undecoded or contradictory readings as closed."""
        self.assertIsNone(self.door.is_on)
        self.assertIsNone(self.status.native_value)
        for bad in (
            b"bad",
            (_C,),
            FridgeDoorStatus(_NA, _NA, _NA, _NA, "Closed"),
            _CLOSED._replace(status="Unknown"),
            _OPEN._replace(status="Not Open"),
            _OPEN._replace(status="Closed"),
            _CLOSED._replace(status="Fridge Open"),
            _CLOSED._replace(status=cast(str, None)),
            _CLOSED._replace(drawer=cast(ErdDoorStatus, False)),
        ):
            self.values[ErdCode.DOOR_STATUS] = bad
            self.assertIsNone(self.door.is_on)
            self.assertIsNone(self.status.native_value)
            self.assertEqual(self.door.icon, "mdi:door")
        self.values[ErdCode.DOOR_STATUS] = _OPEN
        self.assertIs(self.door.is_on, True)
        self.assertEqual(self.status.native_value, "Open")

    def test_availability(self) -> None:
        """Track both appliance and coordinator availability independently of missing readings."""
        for appliance, online in ((True, True), (False, True), (True, False), (True, True)):
            self.appliance.available = appliance
            self.coordinator.online = online
            for sensor in (*self.temperatures, self.door, self.status):
                self.assertIs(sensor.available, appliance and online)
