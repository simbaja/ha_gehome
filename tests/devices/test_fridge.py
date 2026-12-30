"""Characterize filtered FridgeApi entities using offline, decoded SDK values."""

import unittest
from unittest.mock import AsyncMock, MagicMock

from gehomesdk import (
    ErdApplianceType,
    ErdCode,
    ErdDoorStatus,
    ErdOnOff,
    FridgeDoorStatus,
    FridgeModelInfo,
    FridgeSetPointLimits,
    FridgeSetPoints,
)
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.light import LightEntity
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.switch import SwitchEntity
from homeassistant.components.water_heater import WaterHeaterEntity
from homeassistant.helpers.entity import Entity
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM

from custom_components.ge_home.devices import FridgeApi, get_appliance_api_type
from custom_components.ge_home.entities.common.ge_entity import GeEntity
from custom_components.ge_home.entities.fridge.ge_abstract_fridge import (
    GeAbstractFridge,
)

_MAC = "020000000603"
_SERIAL = "TEST0001"
_CLOSED = ErdDoorStatus.CLOSED
_NA = ErdDoorStatus.NA


def _wine_values() -> dict[ErdCode, object]:
    """Represent the CCR06DM2PBS5 probe with asymmetric targets for write tests."""
    return {
        ErdCode.MODEL_NUMBER: "CCR06DM2PBS5",
        # The physical door is single despite the reported count and four fields.
        ErdCode.FRIDGE_MODEL_INFO: FridgeModelInfo(True, True, False, 2, ""),
        ErdCode.DOOR_STATUS: FridgeDoorStatus(_CLOSED, _CLOSED, _CLOSED, _CLOSED, "Closed"),
        ErdCode.TEMPERATURE_SETTING: FridgeSetPoints(55, 56),
        ErdCode.SETPOINT_LIMITS: FridgeSetPointLimits(41, 61, 41, 61),
        ErdCode.INTERIOR_LIGHT: 100,
        ErdCode.DISPLAY_MODE: ErdOnOff.OFF,
        ErdCode.LOCKOUT_MODE: ErdOnOff.OFF,
        ErdCode.SABBATH_MODE: False,
    }


def _build(
    kind: ErdApplianceType,
    values: dict[ErdCode, object],
    *,
    legacy: bool = False,
    mode: str = "mac_or_serial",
) -> tuple[FridgeApi, AsyncMock]:
    """Build the generic API directly so model routing can evolve independently."""
    values = {**values, ErdCode.SERIAL_NUMBER: _SERIAL}
    send = AsyncMock()
    appliance = MagicMock(initialized=True, available=True, mac_addr=_MAC, appliance_type=kind)
    appliance.known_properties = set(values)
    appliance.get_erd_value.side_effect = values.__getitem__

    def _translate(code: ErdCode) -> ErdCode:
        return code

    appliance.translate_erd_code.side_effect = _translate
    appliance.async_set_erd_value = send
    coordinator = MagicMock(online=True, use_legacy_naming=legacy, device_identifier_mode=mode)
    coordinator.hass.config.units = US_CUSTOMARY_SYSTEM
    api = FridgeApi(coordinator, appliance)
    api.build_entities_list()
    return api, send


def _inventory(api: FridgeApi, identifier: str = _MAC) -> dict[str, GeEntity]:
    """Index filtered entities by suffix, checking the full prefix and uniqueness."""
    prefix = f"ge_home_{identifier}_"
    result: dict[str, GeEntity] = {}
    for entity in api.entities:
        assert isinstance(entity, GeEntity)
        uid = entity.unique_id
        if not uid or not uid.startswith(prefix):
            raise AssertionError(f"Expected prefix {prefix}, got {uid}")
        suffix = uid.removeprefix(prefix)
        if suffix in result:
            raise AssertionError(f"Duplicate entity {uid}")
        result[suffix] = entity
    return result


class TestFridgeInventory(unittest.TestCase):
    """Protect shared refrigerator construction and capability filtering."""

    def test_refrigerator(self) -> None:
        """Exercise synthetic legacy and V2 doors, measured temperatures and turbo."""
        self.assertIs(get_appliance_api_type(ErdApplianceType.FRIDGE), FridgeApi)
        api, _ = _build(
            ErdApplianceType.FRIDGE,
            {
                ErdCode.FRIDGE_MODEL_INFO: FridgeModelInfo(True, True, False, 3, ""),
                ErdCode.DOOR_STATUS: FridgeDoorStatus(_CLOSED, _CLOSED, _CLOSED, _NA, "Closed"),
                ErdCode.FRIDGE_FRESH_FOOD_DOOR_1_STATUS: False,
                ErdCode.TEMPERATURE_SETTING: FridgeSetPoints(38, 0),
                ErdCode.CURRENT_TEMPERATURE: FridgeSetPoints(39, 1),
                ErdCode.SETPOINT_LIMITS: FridgeSetPointLimits(34, 44, -5, 5),
                ErdCode.TURBO_COOL_STATUS: True,
                ErdCode.TURBO_FREEZE_STATUS: True,
            },
        )
        entities = _inventory(api)
        self.assertNotIn("door_status_drawer", entities)
        for suffix in (
            "door_status_fridge_left",
            "door_status_fridge_right",
            "door_status_freezer",
            "fridge_fresh_food_door_1_status",
        ):
            self.assertIsInstance(entities[suffix], BinarySensorEntity)
        for zone, target, actual, low, high in (("fridge", 38, 39, 34, 44), ("freezer", 0, 1, -5, 5)):
            control = entities[zone]
            assert isinstance(control, GeAbstractFridge)
            self.assertEqual(control.native_current_temperature, actual)
            self.assertEqual(control.native_target_temperature, target)
            self.assertEqual((control.min_temp, control.max_temp), (low, high))
            self.assertIsInstance(entities[f"current_temperature_{zone}"], SensorEntity)
        for suffix in ("turbo_cool_status", "turbo_freeze_status"):
            self.assertIsInstance(entities[suffix], SwitchEntity)

    def test_beverage_center(self) -> None:
        """Use a synthetic single compartment with no door, limits or measured data."""
        self.assertIs(get_appliance_api_type(ErdApplianceType.BEVERAGE_CENTER), FridgeApi)
        api, _ = _build(
            ErdApplianceType.BEVERAGE_CENTER,
            {
                ErdCode.FRIDGE_MODEL_INFO: FridgeModelInfo(True, False, False, 1, ""),
                ErdCode.TEMPERATURE_SETTING: FridgeSetPoints(40, 0),
                ErdCode.INTERIOR_LIGHT: 50,
                ErdCode.LOCKOUT_MODE: ErdOnOff.NA,
            },
        )
        self.assertEqual(
            set(_inventory(api)),
            {
                "fridge_model_info",
                "temperature_setting_fridge",
                "fridge",
                "interior_light",
            },
        )

    def test_generic_wine_inventory(self) -> None:
        """Keep the generic 19 entities and platform identities across rebuilds."""
        platforms: dict[type[Entity], set[str]] = {
            WaterHeaterEntity: {"fridge", "freezer"},
            SensorEntity: {
                "fridge_model_info",
                "door_status",
                "temperature_setting_fridge",
                "temperature_setting_freezer",
                "setpoint_limits_fridge_min",
                "setpoint_limits_fridge_max",
                "setpoint_limits_freezer_min",
                "setpoint_limits_freezer_max",
            },
            BinarySensorEntity: {
                "door_status_any_open",
                "door_status_fridge_left",
                "door_status_fridge_right",
                "door_status_freezer",
                "door_status_drawer",
            },
            LightEntity: {"interior_light"},
            SwitchEntity: {"display_mode", "lockout_mode", "sabbath_mode"},
        }
        for legacy in (False, True):
            for mode, identifier in (("serial_or_mac", _SERIAL), ("mac_or_serial", _MAC)):
                with self.subTest(legacy=legacy, mode=mode):
                    api, send = _build(
                        ErdApplianceType.WINE_CHILLER, _wine_values(), legacy=legacy, mode=mode
                    )
                    entities = _inventory(api, identifier)
                    self.assertEqual(set(entities), set().union(*platforms.values()))
                    for platform, suffixes in platforms.items():
                        for suffix in suffixes:
                            self.assertIsInstance(entities[suffix], platform)
                    prefix = f"{identifier} " if legacy else ""
                    self.assertEqual(entities["fridge"].name, prefix + "Fridge")
                    self.assertEqual(
                        entities["temperature_setting_freezer"].name, prefix + "Temperature Setting Freezer"
                    )
                    api.build_entities_list()
                    self.assertEqual(set(_inventory(api, identifier)), set(entities))
                    send.assert_not_awaited()


class TestFridgeControls(unittest.IsolatedAsyncioTestCase):
    """Exercise writes at the typed appliance boundary."""

    async def test_independent_setpoints(self) -> None:
        """Preserve the companion target and reject invalid writes in both zones."""
        api, send = _build(ErdApplianceType.WINE_CHILLER, _wine_values())
        entities = _inventory(api)
        for zone, target, expected in (
            ("fridge", 55, FridgeSetPoints(57, 56)),
            ("freezer", 56, FridgeSetPoints(55, 57)),
        ):
            with self.subTest(zone=zone):
                control = entities[zone]
                assert isinstance(control, GeAbstractFridge)
                self.assertEqual(control.native_target_temperature, target)
                self.assertIsNone(control.native_current_temperature)
                self.assertEqual(control.current_operation, "Normal")
                self.assertEqual((control.min_temp, control.max_temp), (41, 61))
                send.reset_mock()
                await control.async_set_temperature(temperature=57)
                send.assert_awaited_once_with(ErdCode.TEMPERATURE_SETTING, expected)
                send.reset_mock()
                for invalid in (40, 62):
                    with self.assertRaises(ValueError):
                        await control.async_set_temperature(temperature=invalid)
                send.assert_not_called()
