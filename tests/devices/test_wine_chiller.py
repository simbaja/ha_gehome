"""Exercise confirmed wine chiller discovery through the integration factory."""

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, call, patch

from gehomesdk import (
    EVENT_DISCONNECTED,
    ErdApplianceType,
    ErdCode,
    ErdDataType,
    ErdDoorStatus,
    ErdOnOff,
    FridgeDoorStatus,
    FridgeModelInfo,
    FridgeSetPointLimits,
    FridgeSetPoints,
)
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.components.light import LightEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.components.switch import SwitchEntity
from homeassistant.components.water_heater import WaterHeaterEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity import Entity
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM

from custom_components.ge_home.devices import (
    FridgeApi,
    WineChillerApi,
    get_appliance_api_type,
)
from custom_components.ge_home.entities.common.ge_entity import GeEntity
from custom_components.ge_home.entities.fridge import GeWineChillerZone
from custom_components.ge_home.exceptions import HaCannotConnect
from tests.wine_chiller import ChillerEvents

_MAC = "020000000603"
_SERIAL = "TEST0001"
_CLOSED = ErdDoorStatus.CLOSED
_NAMES = {
    "fridge": "Upper Zone",
    "freezer": "Lower Zone",
    "temperature_setting_fridge": "Upper Zone Setpoint",
    "temperature_setting_freezer": "Lower Zone Setpoint",
    "setpoint_limits_fridge_min": "Upper Zone Minimum",
    "setpoint_limits_fridge_max": "Upper Zone Maximum",
    "setpoint_limits_freezer_min": "Lower Zone Minimum",
    "setpoint_limits_freezer_max": "Lower Zone Maximum",
    "door_status": "Door Status",
    "door_status_any_open": "Door",
    "fridge_model_info": "Model Info",
    "interior_light": "Interior Light",
    "display_mode": "Display Mode",
    "lockout_mode": "Lockout Mode",
    "sabbath_mode": "Sabbath Mode",
}


def _inventory(api: FridgeApi) -> dict[str, GeEntity]:
    """Index filtered entities while checking full IDs and duplicates."""
    prefix = f"ge_home_{api.entity_identifier}_"
    result: dict[str, GeEntity] = {}
    for entity in api.entities:
        assert isinstance(entity, GeEntity)
        uid = entity.unique_id
        assert uid and uid.startswith(prefix)
        key = uid.removeprefix(prefix)
        assert key not in result
        result[key] = entity
    return result


class TestWineChillerDiscovery(unittest.IsolatedAsyncioTestCase):
    """Exercise one physical door and independently adjustable temperature zones."""

    def setUp(self) -> None:
        """Use decoded CCR06DM2PBS5 observations with synthetic identity and asymmetric targets."""
        self.values: dict[ErdCode, object] = {
            ErdCode.MODEL_NUMBER: "CCR06DM2PBS5",
            ErdCode.SERIAL_NUMBER: _SERIAL,
            ErdCode.FRIDGE_MODEL_INFO: FridgeModelInfo(True, True, False, 2, ""),
            ErdCode.DOOR_STATUS: FridgeDoorStatus(_CLOSED, _CLOSED, _CLOSED, _CLOSED, "Closed"),
            ErdCode.TEMPERATURE_SETTING: FridgeSetPoints(55, 56),
            ErdCode.SETPOINT_LIMITS: FridgeSetPointLimits(41, 61, 41, 61),
            ErdCode.INTERIOR_LIGHT: 100,
            ErdCode.DISPLAY_MODE: ErdOnOff.OFF,
            ErdCode.LOCKOUT_MODE: ErdOnOff.OFF,
            ErdCode.SABBATH_MODE: False,
        }
        self.send = AsyncMock()
        self.appliance = MagicMock(
            initialized=True, available=True, mac_addr=_MAC, appliance_type=ErdApplianceType.WINE_CHILLER
        )
        self.appliance.known_properties = self.values.keys()
        self.appliance.get_erd_value.side_effect = self.values.__getitem__
        self.events = ChillerEvents(self.appliance, self.values)
        self.send.side_effect = self.events.publish
        self.appliance.async_set_erd_value = self.send
        self.appliance.get_erd_code_data_type.return_value = ErdDataType.INT

        def translate(code: ErdCode) -> ErdCode:
            return code

        self.appliance.translate_erd_code.side_effect = translate
        self.coordinator = MagicMock(
            online=True, use_legacy_naming=False, device_identifier_mode="mac_or_serial"
        )
        self.coordinator.hass.config.units = US_CUSTOMARY_SYSTEM

    def _discover(self) -> WineChillerApi:
        model = self.values[ErdCode.MODEL_NUMBER]
        assert isinstance(model, str)
        handler = get_appliance_api_type(
            self.appliance.appliance_type, model, self.appliance.known_properties
        )
        api = handler(self.coordinator, self.appliance)
        assert isinstance(api, WineChillerApi)
        api.build_entities_list()
        return api

    def test_inventory_and_identity(self) -> None:
        """Preserve every generic platform and ID except the four individual doors."""
        platforms: dict[str, type[Entity]] = {
            "fridge": WaterHeaterEntity,
            "freezer": WaterHeaterEntity,
            "door_status_any_open": BinarySensorEntity,
            "interior_light": LightEntity,
            "display_mode": SwitchEntity,
            "lockout_mode": SwitchEntity,
            "sabbath_mode": SwitchEntity,
        }
        for mode, identifier in (("mac_or_serial", _MAC), ("serial_or_mac", _SERIAL)):
            self.coordinator.device_identifier_mode = mode
            for legacy in (False, True):
                with self.subTest(mode=mode, legacy=legacy):
                    self.coordinator.use_legacy_naming = legacy
                    api = self._discover()
                    self.assertEqual(api.entity_identifier, identifier)
                    entities = _inventory(api)
                    self.assertEqual(set(entities), set(_NAMES))
                    generic = FridgeApi(self.coordinator, self.appliance)
                    generic.build_entities_list()
                    original = _inventory(generic)
                    self.assertEqual(
                        set(original) - set(entities),
                        {
                            "door_status_fridge_left",
                            "door_status_fridge_right",
                            "door_status_freezer",
                            "door_status_drawer",
                        },
                    )
                    api.build_entities_list()
                    rebuilt = _inventory(api)
                    self.assertEqual(set(rebuilt), set(entities))
                    for key, entity in entities.items():
                        self.assertIsInstance(entity, platforms.get(key, SensorEntity))
                        self.assertEqual(entity.unique_id, original[key].unique_id)
                        self.assertEqual(entity.name, (f"{identifier} " if legacy else "") + _NAMES[key])
                        self.assertIs(rebuilt[key], entity)
        self.send.assert_not_called()

    async def test_ccp06dp4pbw2(self) -> None:
        """Exercise the reported 5.0/12.8 °C targets and single door from #585."""
        self.coordinator.hass.config.units = METRIC_SYSTEM
        self.values[ErdCode.MODEL_NUMBER] = "CCP06DP4PBW2"
        self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(41, 55)
        entities = _inventory(self._discover())
        self.assertEqual(set(entities), set(_NAMES))
        generic = FridgeApi(self.coordinator, self.appliance)
        generic.build_entities_list()
        original = _inventory(generic)
        for key, entity in entities.items():
            self.assertEqual(entity.unique_id, original[key].unique_id)

        upper, lower = entities["fridge"], entities["freezer"]
        assert isinstance(upper, GeWineChillerZone) and isinstance(lower, GeWineChillerZone)
        self.assertEqual((upper.native_target_temperature, lower.native_target_temperature), (41, 55))
        await upper.async_set_temperature(temperature=42)
        self.send.assert_awaited_once_with(ErdCode.TEMPERATURE_SETTING, FridgeSetPoints(42, 55))
        self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(42, 55)
        self.send.reset_mock()
        await lower.async_set_temperature(temperature=56)
        self.send.assert_awaited_once_with(ErdCode.TEMPERATURE_SETTING, FridgeSetPoints(42, 56))

        door = entities["door_status_any_open"]
        assert isinstance(door, BinarySensorEntity)
        closed = self.values[ErdCode.DOOR_STATUS]
        assert isinstance(closed, FridgeDoorStatus)
        self.assertIs(door.is_on, False)
        self.values[ErdCode.DOOR_STATUS] = closed._replace(fridge_right=ErdDoorStatus.OPEN, status="Fridge Open")
        self.assertIs(door.is_on, True)
        self.values[ErdCode.DOOR_STATUS] = closed
        self.assertIs(door.is_on, False)

    def test_metadata(self) -> None:
        """Check diagnostic and primary entities after capability filtering."""
        entities = _inventory(self._discover())
        for key in ("fridge_model_info", "door_status", "setpoint_limits_freezer_min"):
            diagnostic = entities[key]
            assert isinstance(diagnostic, SensorEntity)
            self.assertEqual(diagnostic.entity_category, EntityCategory.DIAGNOSTIC)
        door = entities["door_status_any_open"]
        assert isinstance(door, BinarySensorEntity)
        self.assertIsNone(door.entity_category)
        self.assertEqual(door.device_class, BinarySensorDeviceClass.DOOR)
        self.assertEqual(door.icon, "mdi:door-closed")
        target = entities["temperature_setting_fridge"]
        assert isinstance(target, SensorEntity)
        self.assertEqual(target.device_class, SensorDeviceClass.TEMPERATURE)
        self.assertIsNone(target.entity_category)
        self.assertEqual(target.icon, "mdi:thermometer")
        self.assertEqual(entities["freezer"].icon, "mdi:glass-wine")

    def test_missing_and_late_capabilities(self) -> None:
        """Add newly reported features on rebuild without replacing existing controls."""
        for code, missing in (
            (ErdCode.INTERIOR_LIGHT, {"interior_light"}),
            (ErdCode.DISPLAY_MODE, {"display_mode"}),
            (ErdCode.LOCKOUT_MODE, {"lockout_mode"}),
            (ErdCode.SABBATH_MODE, {"sabbath_mode"}),
            (ErdCode.DOOR_STATUS, {"door_status", "door_status_any_open"}),
            (ErdCode.SETPOINT_LIMITS, {key for key in _NAMES if key.startswith("setpoint_limits_")}),
            (ErdCode.TEMPERATURE_SETTING, {"temperature_setting_fridge", "temperature_setting_freezer"}),
            (ErdCode.FRIDGE_MODEL_INFO, {"fridge_model_info"}),
        ):
            with self.subTest(code=code):
                value = self.values.pop(code)
                api = self._discover()
                initial = _inventory(api)
                self.assertEqual(set(initial), set(_NAMES) - missing)
                self.values[code] = value
                api.build_entities_list()
                updated = _inventory(api)
                self.assertEqual(set(updated), set(_NAMES))
                self.assertIs(initial["fridge"], updated["fridge"])

    def test_zone_capabilities(self) -> None:
        """Honor explicit compartment flags even when both setting fields exist."""
        self.values[ErdCode.FRIDGE_MODEL_INFO] = FridgeModelInfo(True, False, False, 2, "")
        entities = _inventory(self._discover())
        self.assertEqual(set(entities), {key for key in _NAMES if "freezer" not in key})

    async def test_controls(self) -> None:
        """Write independently and block commands after loss of the compound setting."""
        entities = _inventory(self._discover())
        for key, target, expected in (
            ("fridge", 55, FridgeSetPoints(57, 56)),
            ("freezer", 56, FridgeSetPoints(55, 57)),
        ):
            self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(55, 56)
            zone = entities[key]
            assert isinstance(zone, GeWineChillerZone)
            self.assertEqual(zone.native_target_temperature, target)
            self.assertIsNone(zone.native_current_temperature)
            self.send.reset_mock()
            await zone.async_set_temperature(temperature=57)
            self.send.assert_awaited_once_with(ErdCode.TEMPERATURE_SETTING, expected)
        del self.values[ErdCode.TEMPERATURE_SETTING]
        self.send.reset_mock()
        for key in ("fridge", "freezer"):
            zone = _inventory(self._discover())[key]
            assert isinstance(zone, GeWineChillerZone)
            self.assertIsNone(zone.native_target_temperature)
            with self.assertRaises(ServiceValidationError):
                await zone.async_set_temperature(temperature=56)
        self.send.assert_not_called()

    def _zones(self) -> tuple[GeWineChillerZone, GeWineChillerZone]:
        entities = _inventory(self._discover())
        upper, lower = entities["fridge"], entities["freezer"]
        assert isinstance(upper, GeWineChillerZone) and isinstance(lower, GeWineChillerZone)
        self.send.side_effect = None
        return upper, lower

    async def test_serialized_adjustments(self) -> None:
        """The second write must use the first readback, even after the send returns."""
        upper, lower = self._zones()
        setting = ErdCode.TEMPERATURE_SETTING
        await upper.async_set_temperature(temperature=55)
        self.send.assert_not_called()
        first = asyncio.create_task(upper.async_set_temperature(temperature=57))
        second = asyncio.create_task(lower.async_set_temperature(temperature=58))
        await asyncio.sleep(0)
        await self.events.publish(ErdCode.INTERIOR_LIGHT, 50)
        await self.events.publish(setting, FridgeSetPoints(55, 56))
        self.send.assert_awaited_once_with(setting, FridgeSetPoints(57, 56))
        self.send.side_effect = self.events.publish
        await self.events.publish(setting, FridgeSetPoints(57, 56))
        await asyncio.gather(first, second)
        self.assertEqual(self.send.await_args_list[-1], call(setting, FridgeSetPoints(57, 58)))
        self.assertFalse(self.events.handlers)

    async def test_cancelled_waiter(self) -> None:
        """Cancelling a queued service call leaves the active request alone."""
        upper, lower = self._zones()
        first = asyncio.create_task(upper.async_set_temperature(temperature=57))
        second = asyncio.create_task(lower.async_set_temperature(temperature=58))
        await asyncio.sleep(0)
        second.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await second
        await self.events.publish(ErdCode.TEMPERATURE_SETTING, FridgeSetPoints(57, 56))
        await first
        self.send.assert_awaited_once()
        self.assertFalse(self.events.handlers)

    async def test_failed_adjustment(self) -> None:
        """Discard queued commands and require fresh targets after an uncertain send."""
        setting = ErdCode.TEMPERATURE_SETTING
        for failure in ("conflict", "disconnect", "cancel", "timeout"):
            with self.subTest(failure=failure):
                self.values[setting] = FridgeSetPoints(55, 56)
                self.send.reset_mock()
                upper, lower = self._zones()
                with patch("custom_components.ge_home.devices.wine_chiller._SYNC_TIMEOUT",
                           0 if failure == "timeout" else 15):
                    first = asyncio.create_task(upper.async_set_temperature(temperature=57))
                    second = asyncio.create_task(lower.async_set_temperature(temperature=58))
                    await asyncio.sleep(0)
                    if failure == "conflict":
                        await self.events.publish(setting, FridgeSetPoints(54, 56))
                    elif failure == "disconnect":
                        await self.events.handlers[EVENT_DISCONNECTED](None)
                    elif failure == "cancel":
                        first.cancel()
                    with self.assertRaises(asyncio.CancelledError if failure == "cancel" else HaCannotConnect):
                        await first
                    with self.assertRaises(HaCannotConnect):
                        await second
                self.send.assert_awaited_once()
                self.assertFalse(self.events.handlers)

                self.appliance.async_request_update = AsyncMock()
                retry = asyncio.create_task(lower.async_set_temperature(temperature=59))
                await asyncio.sleep(0)
                self.appliance.async_request_update.assert_awaited_once()
                await self.events.publish(setting, FridgeSetPoints(57, 56))
                await asyncio.sleep(0)
                self.send.assert_awaited_once()
                self.send.side_effect = self.events.publish
                await self.events.publish(setting, FridgeSetPoints(54, 56), snapshot=True)
                await retry
                self.assertEqual(self.send.await_args_list[-1], call(setting, FridgeSetPoints(54, 59)))
                self.assertFalse(self.events.handlers)

    async def test_changed_recovery_snapshot(self) -> None:
        """A late update must not replace the snapshot used for a new command."""
        upper, lower = self._zones()
        setting = ErdCode.TEMPERATURE_SETTING
        self.send.side_effect = OSError()
        with self.assertRaises(HaCannotConnect):
            await upper.async_set_temperature(temperature=57)
        self.send.side_effect = None

        async def refresh() -> None:
            await self.events.publish(setting, FridgeSetPoints(54, 56), snapshot=True)
            await self.events.publish(setting, FridgeSetPoints(57, 56))

        self.appliance.async_request_update = refresh
        with self.assertRaises(HaCannotConnect):
            await lower.async_set_temperature(temperature=58)
        self.send.assert_awaited_once()
        self.assertFalse(self.events.handlers)

    def test_measurement_discovery(self) -> None:
        """Retain genuine measured temperatures if a later firmware publishes them."""
        api = self._discover()
        self.values[ErdCode.CURRENT_TEMPERATURE] = FridgeSetPoints(54, 58)
        api.build_entities_list()
        entities = _inventory(api)
        for key, actual in (("fridge", 54), ("freezer", 58)):
            sensor = entities[f"current_temperature_{key}"]
            zone = entities[key]
            assert isinstance(sensor, SensorEntity) and isinstance(zone, GeWineChillerZone)
            self.assertEqual(sensor.native_value, actual)
            self.assertEqual(zone.native_current_temperature, actual)

    def test_shared_features(self) -> None:
        """Keep the inherited dimming and appliance-wide switches live."""
        entities = _inventory(self._discover())
        light = entities["interior_light"]
        assert isinstance(light, LightEntity)
        self.assertEqual(light.brightness, 255)
        self.values[ErdCode.INTERIOR_LIGHT] = 50
        self.assertEqual(light.brightness, 127)
        for key, code, enabled in (
            ("display_mode", ErdCode.DISPLAY_MODE, ErdOnOff.ON),
            ("lockout_mode", ErdCode.LOCKOUT_MODE, ErdOnOff.ON),
            ("sabbath_mode", ErdCode.SABBATH_MODE, True),
        ):
            switch = entities[key]
            assert isinstance(switch, SwitchEntity)
            self.assertIs(switch.is_on, False)
            self.values[code] = enabled
            self.assertIs(switch.is_on, True)
        self.send.assert_not_called()

    def test_recovery(self) -> None:
        """Recover existing entities after undecoded SDK values and door transitions."""
        api = self._discover()
        entities = _inventory(api)
        door, status = entities["door_status_any_open"], entities["door_status"]
        target = entities["temperature_setting_fridge"]
        assert isinstance(door, BinarySensorEntity) and isinstance(status, SensorEntity)
        assert isinstance(target, SensorEntity)
        closed = self.values[ErdCode.DOOR_STATUS]
        assert isinstance(closed, FridgeDoorStatus)
        self.assertIs(door.is_on, False)
        for code in (ErdCode.FRIDGE_MODEL_INFO, ErdCode.TEMPERATURE_SETTING, ErdCode.DOOR_STATUS):
            self.values[code] = b"bad"
        api.build_entities_list()
        self.assertIsNone(door.is_on)
        self.assertIsNone(status.native_value)
        self.assertIsNone(target.native_value)
        self.values[ErdCode.TEMPERATURE_SETTING] = FridgeSetPoints(53, 55)
        self.values[ErdCode.DOOR_STATUS] = closed._replace(
            fridge_right=ErdDoorStatus.OPEN, status="Fridge Open"
        )
        self.assertEqual(target.native_value, 53)
        self.assertIs(door.is_on, True)
        self.assertEqual(status.native_value, "Open")
        self.values[ErdCode.DOOR_STATUS] = closed
        self.assertIs(door.is_on, False)
        self.assertEqual(status.native_value, "Closed")
