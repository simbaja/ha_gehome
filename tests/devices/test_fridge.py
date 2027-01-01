"""Offline unit tests for the refrigerator and its child devices."""

# Home Assistant's marker for unset registry fields has no type in Pyright, which
# makes everything declared with it partially unknown.
# pyright: reportUnknownArgumentType=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, cast
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from gehomesdk import (
    ErdApplianceType,
    ErdCode,
    ErdCodeType,
    ErdDoorStatus,
    ErdFilterStatus,
    ErdFullNotFull,
    ErdHotWaterStatus,
    ErdOnOff,
    ErdPresent,
    FridgeDoorStatus,
    IceMakerControlStatus,
)
from gehomesdk.erd import ErdEncoder
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
)

from custom_components.ge_home.const import DOMAIN
from custom_components.ge_home.devices.fridge import FridgeApi
from custom_components.ge_home.entities import GeErdBinarySensor, GeErdSensor
from custom_components.ge_home.entities.fridge import (
    GeFridgeIceBucketBinarySensor,
    GeKCupSwitch,
)

MAC = "02000000AABB"
SERIAL = "AB123456"
PARENT_ID = "parent_id"
ENTRY_ID = "entry_1"


def _default_values() -> dict[ErdCodeType, Any]:
    """Return ERD values of a refrigerator that does not report its model info."""
    return {
        ErdCode.SERIAL_NUMBER: SERIAL,
        ErdCode.MODEL_NUMBER: "CYE22TP2MES1",
        ErdCode.SABBATH_MODE: False,
        ErdCode.DOOR_STATUS: MagicMock(
            fridge_left=ErdDoorStatus.CLOSED,
            fridge_right=ErdDoorStatus.CLOSED,
            freezer=ErdDoorStatus.CLOSED,
            drawer=ErdDoorStatus.NA,
        ),
        ErdCode.TEMPERATURE_SETTING: MagicMock(fridge=37, freezer=0),
        ErdCode.SETPOINT_LIMITS: MagicMock(),
        ErdCode.TURBO_COOL_STATUS: False,
        ErdCode.TURBO_FREEZE_STATUS: False,
        ErdCode.FRIDGE_ICE_BOOST: False,
        ErdCode.ICE_MAKER_CONTROL: MagicMock(
            status_fridge=ErdOnOff.ON, status_freezer=ErdOnOff.NA
        ),
        ErdCode.ICE_MAKER_BUCKET_STATUS: MagicMock(
            is_present_fridge=True, is_present_freezer=False
        ),
        ErdCode.WATER_FILTER_STATUS: MagicMock(
            status=ErdFilterStatus.GOOD, percent_remaining=50, days_remaining=90
        ),
        ErdCode.HOT_WATER_IN_USE: False,
        ErdCode.HOT_WATER_SET_TEMP: 0,
        ErdCode.HOT_WATER_STATUS: MagicMock(
            status=ErdHotWaterStatus.NOT_HEATING, brew_module=ErdPresent.NOT_PRESENT
        ),
    }


def _make_api(
    *,
    appliance_type: ErdApplianceType = ErdApplianceType.FRIDGE,
    model_info: MagicMock | None = None,
    overrides: dict[ErdCodeType, Any] | None = None,
    hass: HomeAssistant | None = None,
    legacy_naming: bool = True,
    superseded_in_use: bool = False,
) -> FridgeApi:
    encoder = ErdEncoder()
    values = _default_values()
    if model_info is not None:
        values[ErdCode.FRIDGE_MODEL_INFO] = model_info
    values.update(overrides or {})

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _boolify(value: Any) -> bool | None:
        return value if isinstance(value, bool) else value.boolify()

    appliance = MagicMock()
    appliance.mac_addr = MAC
    appliance.appliance_type = appliance_type
    appliance.known_properties = set(values)
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_code_class.side_effect = encoder.get_code_class
    appliance.get_erd_code_data_type.side_effect = encoder.get_data_type
    appliance.boolify_erd_value.side_effect = _boolify
    appliance.get_erd_value.side_effect = values.__getitem__

    coordinator = MagicMock()
    coordinator.device_identifier_mode = "serial_or_mac"
    coordinator.use_legacy_naming = legacy_naming
    if hass is not None:
        coordinator.hass = hass
    else:
        coordinator.hass.config.units.temperature_unit = UnitOfTemperature.FAHRENHEIT

    api = FridgeApi(coordinator, appliance)
    if hass is not None:
        api.build_entities_list()
        return api

    # Without Home Assistant, every entity is registered and enabled, or none is
    registry = MagicMock()
    registry.async_get.return_value.disabled_by = None
    if not superseded_in_use:
        registry.async_get_entity_id.return_value = None
    with patch.object(er, "async_get", return_value=registry):
        api.build_entities_list()
    return api


def _entities_by_device(api: FridgeApi) -> dict[str, set[str]]:
    """Map each device identifier to the unique_id suffixes of its entities."""
    result: dict[str, set[str]] = {}
    for entity in api.entities:
        info = entity.device_info
        assert info is not None and entity.unique_id is not None
        ((_, identifier),) = info.identifiers
        suffix = entity.unique_id.removeprefix(f"{DOMAIN}_").removeprefix(f"{SERIAL}_")
        result.setdefault(identifier, set()).add(suffix)
    return result


def _ice_buckets(api: FridgeApi) -> dict[str, GeFridgeIceBucketBinarySensor]:
    """Map the property of each ice bucket binary sensor to the sensor."""
    return {
        entity.erd_property: entity
        for entity in api.entities
        if isinstance(entity, GeFridgeIceBucketBinarySensor)
    }


def _entity(api: FridgeApi, suffix: str) -> Any:
    """Return the entity with a unique_id suffix, or None."""
    return next(
        (
            entity
            for entity in api.entities
            if entity.unique_id == f"{DOMAIN}_{SERIAL}_{suffix}"
        ),
        None,
    )


FRIDGE_ENTITIES = {
    "door_status",
    "door_status_any_open",
    "door_status_fridge",
    "door_status_fridge_left",
    "door_status_fridge_right",
    "event",
    "fridge",
    "sabbath_mode",
    "setpoint_limits_fridge_max",
    "setpoint_limits_fridge_min",
    "temperature_setting_fridge",
    "turbo_cool_status",
}
FREEZER_ENTITIES = {
    "door_status_freezer",
    "freezer",
    "setpoint_limits_freezer_max",
    "setpoint_limits_freezer_min",
    "temperature_setting_freezer",
    "turbo_freeze_status",
}
ICE_MAKER_ENTITIES = {
    "fridge_ice_boost",
    "ice_maker_bucket_status_state_full_fridge",
    "ice_maker_control",
}
WATER_DISPENSER_ENTITIES = {
    "dispenser",
    "hot_water_in_use",
    "hot_water_status_faulted",
    "hot_water_status_time_until_ready",
    "kcup_hot_water",
    "water_filter_status",
    "water_filter_status_days_remaining",
    "water_filter_status_percent_remaining",
}


class TestFridgeChildDevices(unittest.TestCase):
    """Each entity belongs to the refrigerator or to the part it concerns."""

    def test_entities_are_grouped_by_part(self) -> None:
        api = _make_api()
        api.device_id = PARENT_ID
        self.maxDiff = None
        self.assertEqual(
            {
                MAC: FRIDGE_ENTITIES,
                f"{MAC}_freezer": FREEZER_ENTITIES,
                f"{MAC}_ice_maker": ICE_MAKER_ENTITIES,
                f"{MAC}_water_dispenser": WATER_DISPENSER_ENTITIES,
            },
            _entities_by_device(api),
        )

    def test_child_devices_refer_to_the_parent(self) -> None:
        api = _make_api()
        api.device_id = PARENT_ID
        children = {
            info.name: info.parent_device_id
            for entity in api.entities
            if isinstance(info := entity.device_info, dr.ChildDeviceInfo)
        }
        self.assertEqual(
            {
                "Freezer": PARENT_ID,
                "Ice Maker": PARENT_ID,
                "Water Dispenser": PARENT_ID,
            },
            children,
        )

    def test_no_child_devices_without_a_registered_parent(self) -> None:
        self.assertEqual([MAC], list(_entities_by_device(_make_api())))

    def test_reported_model_with_both_compartments_has_a_freezer_device(self) -> None:
        api = _make_api(model_info=MagicMock(has_fridge=True, has_freezer=True))
        api.device_id = PARENT_ID
        self.assertEqual(
            FREEZER_ENTITIES, _entities_by_device(api)[f"{MAC}_freezer"]
        )

    def test_single_compartment_has_no_freezer_device(self) -> None:
        for appliance_type, has_fridge, has_freezer in (
            (ErdApplianceType.FRIDGE, False, True),
            (ErdApplianceType.FRIDGE, True, False),
            (ErdApplianceType.BEVERAGE_CENTER, True, True),
        ):
            with self.subTest(
                type=appliance_type, fridge=has_fridge, freezer=has_freezer
            ):
                api = _make_api(
                    appliance_type=appliance_type,
                    model_info=MagicMock(
                        has_fridge=has_fridge, has_freezer=has_freezer
                    ),
                )
                api.device_id = PARENT_ID
                self.assertNotIn(f"{MAC}_freezer", _entities_by_device(api))


class TestIceMakerSwitches(unittest.IsolatedAsyncioTestCase):
    """Each ice maker has a switch, and two have one for both of them."""

    def _api(self, fridge: ErdOnOff, freezer: ErdOnOff) -> FridgeApi:
        status = IceMakerControlStatus(status_fridge=fridge, status_freezer=freezer)
        api = _make_api(overrides={ErdCode.ICE_MAKER_CONTROL: status})
        api.device_id = PARENT_ID
        return api

    def _states(self, api: FridgeApi) -> dict[str, bool]:
        """Map the unique_id suffix of each ice maker switch to its state."""
        return {
            suffix: entity.is_on
            for suffix in (
                "ice_maker_control",
                "ice_maker_control_freezer",
                "ice_maker_control_all",
            )
            if (entity := _entity(api, suffix)) is not None
        }

    def test_single_ice_maker_keeps_its_unique_id(self) -> None:
        for fridge, freezer in (
            (ErdOnOff.ON, ErdOnOff.NA),
            (ErdOnOff.NA, ErdOnOff.ON),
        ):
            with self.subTest(fridge=fridge, freezer=freezer):
                self.assertEqual(
                    {"ice_maker_control": True},
                    self._states(self._api(fridge, freezer)),
                )

    def test_two_ice_makers(self) -> None:
        on, off = ErdOnOff.ON, ErdOnOff.OFF
        for fridge, freezer, expected in (
            (on, on, (True, True, True)),
            (on, off, (True, False, True)),
            (off, on, (False, True, True)),
            (off, off, (False, False, False)),
        ):
            with self.subTest(fridge=fridge, freezer=freezer):
                states = self._states(self._api(fridge, freezer))
                self.assertEqual(expected, tuple(states.values()))

    def test_switches_share_the_ice_maker_device(self) -> None:
        devices = _entities_by_device(self._api(ErdOnOff.ON, ErdOnOff.ON))
        self.assertLessEqual(
            {
                "ice_maker_control",
                "ice_maker_control_freezer",
                "ice_maker_control_all",
            },
            devices[f"{MAC}_ice_maker"],
        )

    def test_device_name(self) -> None:
        on, na = ErdOnOff.ON, ErdOnOff.NA
        for fridge, freezer, name in (
            (on, na, "Ice Maker"),
            (na, on, "Ice Maker"),
            (on, on, "Ice Makers"),
        ):
            with self.subTest(fridge=fridge, freezer=freezer):
                entity = _entity(self._api(fridge, freezer), "ice_maker_control")
                self.assertEqual(name, entity.device_info.name)

    async def test_commands(self) -> None:
        on, off = ErdOnOff.ON, ErdOnOff.OFF
        for suffix, turn_on, fridge, freezer in (
            ("ice_maker_control", True, on, off),
            ("ice_maker_control_freezer", True, off, on),
            ("ice_maker_control_all", True, on, on),
            ("ice_maker_control", False, off, on),
            ("ice_maker_control_freezer", False, on, off),
            ("ice_maker_control_all", False, off, off),
        ):
            with self.subTest(suffix=suffix, turn_on=turn_on):
                before = off if turn_on else on
                api = self._api(before, before)
                send = AsyncMock()
                api.async_set_erd_value = send
                entity = _entity(api, suffix)
                await (entity.async_turn_on() if turn_on else entity.async_turn_off())
                send.assert_awaited_once_with(
                    ErdCode.ICE_MAKER_CONTROL,
                    IceMakerControlStatus(
                        status_fridge=fridge, status_freezer=freezer
                    ),
                )


def _doors(
    *,
    fridge_left: ErdDoorStatus = ErdDoorStatus.NA,
    fridge_right: ErdDoorStatus = ErdDoorStatus.NA,
    freezer: ErdDoorStatus = ErdDoorStatus.NA,
    drawer: ErdDoorStatus = ErdDoorStatus.NA,
) -> dict[ErdCodeType, Any]:
    """Return a door status; doors that are not given do not exist."""
    return {
        ErdCode.DOOR_STATUS: FridgeDoorStatus(
            fridge_left=fridge_left,
            fridge_right=fridge_right,
            freezer=freezer,
            drawer=drawer,
            status="",
        )
    }


class TestFridgeDoors(unittest.TestCase):
    """The combined door sensor covers the fresh food compartment only."""

    def test_open_doors(self) -> None:
        closed = ErdDoorStatus.CLOSED
        for door, expected in (
            ("fridge_left", True),
            ("fridge_right", True),
            ("drawer", True),
            ("freezer", False),
            (None, False),
        ):
            with self.subTest(door=door):
                doors: dict[str, ErdDoorStatus] = dict.fromkeys(
                    ("fridge_left", "fridge_right", "freezer", "drawer"), closed
                )
                if door is not None:
                    doors[door] = ErdDoorStatus.OPEN
                api = _make_api(overrides=_doors(**doors))
                self.assertIs(expected, _entity(api, "door_status_fridge").is_on)

    def test_not_added_when_another_sensor_says_the_same(self) -> None:
        closed = ErdDoorStatus.CLOSED
        for name, doors in (
            ("single door", _doors(fridge_right=closed, freezer=closed)),
            ("no freezer door", _doors(fridge_left=closed, fridge_right=closed)),
        ):
            with self.subTest(name):
                api = _make_api(overrides=doors)
                self.assertIsNone(_entity(api, "door_status_fridge"))

    def test_door_sensors_are_not_diagnostic(self) -> None:
        api = _make_api(overrides={ErdCode.FRIDGE_FREEZER_DOOR_1_STATUS: False})
        for suffix in (
            "door_status_any_open",
            "door_status_fridge",
            "door_status_fridge_left",
            "door_status_fridge_right",
            "door_status_freezer",
            "fridge_freezer_door_1_status",
        ):
            with self.subTest(suffix=suffix):
                self.assertIsNone(_entity(api, suffix).entity_category)


class TestFridgeEnabledDefaults(unittest.TestCase):
    """Only entities that repeat another one are disabled by default."""

    def _disabled(self, api: FridgeApi) -> set[str]:
        return {
            entity.unique_id.removeprefix(f"{DOMAIN}_{SERIAL}_")
            for entity in api.entities
            if entity.unique_id and not entity.entity_registry_enabled_default
        }

    def test_redundant_entities_are_disabled(self) -> None:
        self.assertEqual(
            {
                "door_status",
                "setpoint_limits_freezer_max",
                "setpoint_limits_freezer_min",
                "setpoint_limits_fridge_max",
                "setpoint_limits_fridge_min",
                "temperature_setting_freezer",
                "temperature_setting_fridge",
            },
            self._disabled(_make_api()),
        )

    def test_overall_door_entities(self) -> None:
        closed = ErdDoorStatus.CLOSED
        overall = {"door_status", "door_status_any_open"}
        for name, doors, expected in (
            ("no doors reported", _doors(), set[str]()),
            ("single door", _doors(freezer=closed), overall),
            ("two doors", _doors(fridge_right=closed, freezer=closed), {"door_status"}),
        ):
            with self.subTest(name):
                disabled = self._disabled(_make_api(overrides=doors))
                self.assertEqual(expected, overall & disabled)


class TestSupersededEntities(unittest.IsolatedAsyncioTestCase):
    """Duplicates only remain for installs that have them enabled."""

    SUPERSEDED = (
        ("binary_sensor", "ice_maker_control_status_fridge"),
        ("sensor", "ice_maker_bucket_status"),
        ("sensor", "ice_maker_bucket_status_state_full_fridge"),
        ("sensor", "hot_water_set_temp"),
        ("sensor", "hot_water_status_current_temp"),
        ("sensor", "hot_water_status_status"),
    )

    async def asyncSetUp(self) -> None:
        config_dir = TemporaryDirectory()
        self.addCleanup(config_dir.cleanup)
        self.hass = HomeAssistant(config_dir.name)
        self.addAsyncCleanup(self.hass.async_stop, force=True)
        self.hass.config_entries = MagicMock()
        self.hass.config_entries.async_wait_initialized = AsyncMock()
        dr.async_setup(self.hass)
        for registry in (ar, dr, er):
            await registry.async_load(self.hass, load_empty=True)
        self.registry = er.async_get(self.hass)

    def _build(self) -> set[tuple[str, str]]:
        """Return the superseded entities that the appliance still has."""
        text_sensors = {
            entity.unique_id
            for entity in _make_api(hass=self.hass).entities
            if isinstance(entity, GeErdSensor)
        }
        binary_sensors = {
            entity.unique_id
            for entity in _make_api(hass=self.hass).entities
            if isinstance(entity, GeErdBinarySensor)
        }
        return {
            (platform, suffix)
            for platform, suffix in self.SUPERSEDED
            if f"{DOMAIN}_{SERIAL}_{suffix}"
            in (text_sensors if platform == "sensor" else binary_sensors)
        }

    def _register(self, disabled_by: er.RegistryEntryDisabler | None) -> None:
        for platform, suffix in self.SUPERSEDED:
            self.registry.async_get_or_create(
                platform,
                DOMAIN,
                f"{DOMAIN}_{SERIAL}_{suffix}",
                disabled_by=disabled_by,
            )

    async def test_new_install_does_not_get_them(self) -> None:
        self.assertEqual(set(), self._build())

    async def test_enabled_ones_are_kept(self) -> None:
        self._register(None)
        self.assertEqual(set(self.SUPERSEDED), self._build())
        self.assertEqual(len(self.SUPERSEDED), len(self.registry.entities))

    async def test_disabled_ones_are_removed(self) -> None:
        for disabled_by in (
            er.RegistryEntryDisabler.INTEGRATION,
            er.RegistryEntryDisabler.USER,
        ):
            with self.subTest(disabled_by=disabled_by):
                self._register(disabled_by)
                self.assertEqual(set(), self._build())
                self.assertEqual(0, len(self.registry.entities))

    async def test_those_of_a_disabled_device_are_kept(self) -> None:
        self._register(er.RegistryEntryDisabler.DEVICE)
        self._build()
        self.assertEqual(len(self.SUPERSEDED), len(self.registry.entities))


class TestKCupSwitch(unittest.TestCase):
    """Only dispensers that support K-Cups get the switch."""

    def _has_switch(self, brew_module: ErdPresent, *, in_use: bool = False) -> bool:
        status = MagicMock(
            status=ErdHotWaterStatus.NOT_HEATING, brew_module=brew_module
        )
        api = _make_api(
            overrides={ErdCode.HOT_WATER_STATUS: status}, superseded_in_use=in_use
        )
        return any(isinstance(entity, GeKCupSwitch) for entity in api.entities)

    def test_switch_needs_k_cup_support(self) -> None:
        for brew_module, expected in (
            (ErdPresent.PRESENT, True),
            (ErdPresent.NOT_PRESENT, True),
            (ErdPresent.NA, False),
        ):
            with self.subTest(brew_module=brew_module):
                self.assertEqual(expected, self._has_switch(brew_module))

    def test_existing_switch_is_kept(self) -> None:
        self.assertTrue(self._has_switch(ErdPresent.NA, in_use=True))


class TestHotWaterLocalUse(unittest.IsolatedAsyncioTestCase):
    """Hot water does not change while someone uses it at the refrigerator."""

    def _make(self, in_use: bool) -> tuple[FridgeApi, AsyncMock]:
        api = _make_api(overrides={ErdCode.HOT_WATER_IN_USE: in_use})
        send = AsyncMock()
        cast(MagicMock, api.appliance).async_set_erd_value = send
        return api, send

    async def test_changes_are_refused_during_local_use(self) -> None:
        api, send = self._make(True)
        dispenser = _entity(api, "dispenser")
        switch = _entity(api, "kcup_hot_water") or GeKCupSwitch(api)
        for name, change in (
            ("mode", lambda: dispenser.async_set_operation_mode("tea")),
            ("temperature", lambda: dispenser.async_set_temperature(temperature=120)),
            ("switch", switch.async_turn_on),
        ):
            with self.subTest(name), self.assertRaises(ServiceValidationError):
                await change()
        send.assert_not_awaited()

    async def test_other_changes_are_sent(self) -> None:
        for in_use, code, value in (
            (False, ErdCode.HOT_WATER_SET_TEMP, 170),
            (True, ErdCode.TURBO_COOL_STATUS, True),
        ):
            with self.subTest(code=code):
                api, send = self._make(in_use)
                await api.async_set_erd_value(code, value)
                send.assert_awaited_once_with(code, value)


class TestFridgeEntityCategories(unittest.TestCase):
    """Only problems and details are diagnostic."""

    def test_diagnostic_entities(self) -> None:
        self.assertEqual(
            {
                "door_status",
                "hot_water_status_faulted",
                "setpoint_limits_freezer_max",
                "setpoint_limits_freezer_min",
                "setpoint_limits_fridge_max",
                "setpoint_limits_fridge_min",
            },
            {
                entity.unique_id.removeprefix(f"{DOMAIN}_{SERIAL}_")
                for entity in _make_api().entities
                if entity.unique_id
                and entity.entity_category is EntityCategory.DIAGNOSTIC
            },
        )

    def test_ice_maker_is_a_regular_control(self) -> None:
        api = _make_api(
            overrides={
                ErdCode.ICE_MAKER_CONTROL: IceMakerControlStatus(
                    status_fridge=ErdOnOff.ON, status_freezer=ErdOnOff.ON
                )
            }
        )
        for suffix in ("", "_freezer", "_all"):
            with self.subTest(suffix=suffix):
                switch = _entity(api, f"ice_maker_control{suffix}")
                self.assertIsNone(switch.entity_category)


class TestFridgeNames(unittest.TestCase):
    """Native names are short; legacy names never change."""

    def _names(self, api: FridgeApi) -> dict[str, str | None]:
        """Map the unique_id suffix of each entity to its name."""
        names: dict[str, str | None] = {}
        for entity in api.entities:
            assert entity.unique_id is not None
            suffix = entity.unique_id.removeprefix(f"{DOMAIN}_")
            names[suffix.removeprefix(f"{SERIAL}_")] = cast(str | None, entity.name)
        return names

    def test_native_names_do_not_repeat_the_device(self) -> None:
        expected = {
            "fridge": None,
            "door_status_fridge_left": "Left Door",
            "door_status_fridge_right": "Right Door",
            "door_status_any_open": "All Doors",
            "door_status_fridge": "Doors",
            "temperature_setting_fridge": "Temperature Setting",
            "setpoint_limits_fridge_min": "Minimum Temperature",
            "setpoint_limits_fridge_max": "Maximum Temperature",
            "turbo_cool_status": "Turbo Cool",
            "sabbath_mode": "Sabbath Mode",
            "freezer": None,
            "door_status_freezer": "Door",
            "temperature_setting_freezer": "Temperature Setting",
            "setpoint_limits_freezer_min": "Minimum Temperature",
            "setpoint_limits_freezer_max": "Maximum Temperature",
            "turbo_freeze_status": "Turbo Freeze",
            "ice_maker_control": None,
            "ice_maker_control_status_fridge": "Refrigerator Status",
            "ice_maker_bucket_status": "Ice Bucket Status",
            "fridge_ice_boost": "Quick Ice",
            "dispenser": "Hot Water",
            "water_filter_status": "Filter",
            "water_filter_status_percent_remaining": "Filter Remaining",
            "water_filter_status_days_remaining": "Filter Days Remaining",
            "hot_water_in_use": "Hot Water Local Use",
            "hot_water_set_temp": "Hot Water Set Temperature",
            "hot_water_status_current_temp": "Hot Water Temperature",
            "hot_water_status_status": "Hot Water Status",
            "hot_water_status_faulted": "Hot Water Fault",
            "hot_water_status_time_until_ready": "Hot Water Ready In",
            "kcup_hot_water": "K-Cup Hot Water",
        }
        names = self._names(_make_api(legacy_naming=False, superseded_in_use=True))
        self.assertEqual(expected, {key: names[key] for key in expected})

    def test_native_names_of_ice_makers(self) -> None:
        on, na = ErdOnOff.ON, ErdOnOff.NA
        control = "ice_maker_control"
        bucket = "ice_maker_bucket_status"
        for fridge, freezer, expected, expected_buckets in (
            (
                on,
                na,
                {
                    control: None,
                    bucket: "Ice Bucket Status",
                    f"{bucket}_state_full_fridge": "Refrigerator Bucket Status",
                },
                {"state_full_fridge": "Ice Bucket"},
            ),
            (
                na,
                on,
                {
                    control: None,
                    bucket: "Ice Bucket Status",
                    f"{bucket}_state_full_freezer": "Freezer Bucket Status",
                },
                {"state_full_freezer": "Ice Bucket"},
            ),
            (
                on,
                on,
                {
                    f"{control}_all": None,
                    control: "Refrigerator",
                    f"{control}_freezer": "Freezer",
                    bucket: "All Buckets",
                    f"{bucket}_state_full_fridge": "Refrigerator Bucket Status",
                    f"{bucket}_state_full_freezer": "Freezer Bucket Status",
                    "fridge_ice_boost": "Quick Ice",
                },
                {
                    "state_full_fridge": "Refrigerator Bucket",
                    "state_full_freezer": "Freezer Bucket",
                },
            ),
        ):
            with self.subTest(fridge=fridge, freezer=freezer):
                api = _make_api(
                    legacy_naming=False,
                    superseded_in_use=True,
                    overrides={
                        ErdCode.ICE_MAKER_CONTROL: IceMakerControlStatus(
                            status_fridge=fridge, status_freezer=freezer
                        ),
                        ErdCode.ICE_MAKER_BUCKET_STATUS: MagicMock(
                            is_present_fridge=fridge is on,
                            is_present_freezer=freezer is on,
                        ),
                    },
                )
                # The binary and text sensor of a bucket share their unique ID, which
                # is only unique within a platform, and the text sensor comes last
                names = self._names(api)
                self.assertEqual(expected, {key: names[key] for key in expected})
                self.assertEqual(
                    expected_buckets,
                    {key: entity.name for key, entity in _ice_buckets(api).items()},
                )

    def test_native_names_are_unique_on_each_device(self) -> None:
        for appliance_type in (
            ErdApplianceType.FRIDGE,
            ErdApplianceType.BEVERAGE_CENTER,
        ):
            with self.subTest(type=appliance_type):
                api = _make_api(
                    appliance_type=appliance_type,
                    legacy_naming=False,
                    superseded_in_use=True,
                )
                api.device_id = PARENT_ID
                names = [
                    (info.name, entity.name)
                    for entity in api.entities
                    if (info := entity.device_info) is not None
                ]
                self.assertEqual(len(names), len(set(names)))

    def test_legacy_names_are_unchanged(self) -> None:
        names = self._names(_make_api())
        for suffix, name in (
            ("fridge", "Fridge"),
            ("door_status_freezer", "Door Status Freezer"),
            ("ice_maker_control", "Ice Maker Control"),
            ("fridge_ice_boost", "Fridge Ice Boost"),
            (
                "water_filter_status_percent_remaining",
                "Water Filter Status Percent Remaining",
            ),
            ("kcup_hot_water", "K-Cup Hot Water"),
        ):
            with self.subTest(suffix=suffix):
                self.assertEqual(f"{SERIAL} {name}", names[suffix])


class TestIceBucketBinarySensors(unittest.TestCase):
    """The sensors are on or off, and have labels for full and not full."""

    def _sensor(
        self, state: ErdFullNotFull, *, legacy_naming: bool = False
    ) -> GeFridgeIceBucketBinarySensor:
        api = _make_api(
            legacy_naming=legacy_naming,
            overrides={
                ErdCode.ICE_MAKER_BUCKET_STATUS: MagicMock(
                    is_present_fridge=True,
                    is_present_freezer=False,
                    state_full_fridge=state,
                )
            },
        )
        cast(MagicMock, api.appliance).boolify_erd_value.side_effect = (
            ErdFullNotFull.boolify
        )
        return _ice_buckets(api)["state_full_fridge"]

    def test_state(self) -> None:
        for state, expected in (
            (ErdFullNotFull.FULL, True),
            (ErdFullNotFull.NOT_FULL, False),
            (ErdFullNotFull.NA, None),
        ):
            with self.subTest(state=state):
                self.assertIs(expected, self._sensor(state).is_on)

    def test_state_labels(self) -> None:
        path = (
            Path(__file__).parents[2]
            / "custom_components"
            / "ge_home"
            / "translations"
            / "en.json"
        )
        translations = json.loads(path.read_text(encoding="utf-8"))
        key = self._sensor(ErdFullNotFull.FULL).translation_key
        self.assertEqual(
            {"on": "Full", "off": "Not full"},
            translations["entity"]["binary_sensor"][key]["state"],
        )

    def test_legacy_name_is_unchanged(self) -> None:
        sensor = self._sensor(ErdFullNotFull.FULL, legacy_naming=True)
        self.assertEqual(
            f"{SERIAL} Ice Maker Bucket Status State Full Fridge", sensor.name
        )


class TestFridgeIcons(unittest.TestCase):
    """Icons show the state of the entity."""

    def _icon(self, suffix: str, code: ErdCodeType, value: Any) -> str | None:
        return _entity(_make_api(overrides={code: value}), suffix).icon

    def test_doors(self) -> None:
        for state, icon in (
            (ErdDoorStatus.OPEN, "mdi:door-open"),
            (ErdDoorStatus.CLOSED, "mdi:door-closed"),
        ):
            doors = _doors(
                fridge_left=state, fridge_right=state, freezer=state, drawer=state
            )
            api = _make_api(overrides=doors)
            for door in ("fridge", "fridge_left", "fridge_right", "freezer", "drawer"):
                with self.subTest(door=door, state=state):
                    self.assertEqual(icon, _entity(api, f"door_status_{door}").icon)

    def test_switches(self) -> None:
        for suffix, code in (
            ("turbo_cool_status", ErdCode.TURBO_COOL_STATUS),
            ("turbo_freeze_status", ErdCode.TURBO_FREEZE_STATUS),
            ("fridge_ice_boost", ErdCode.FRIDGE_ICE_BOOST),
        ):
            with self.subTest(suffix=suffix):
                self.assertEqual("mdi:snowflake", self._icon(suffix, code, True))
                self.assertEqual("mdi:snowflake-off", self._icon(suffix, code, False))

    def test_ice_maker(self) -> None:
        for state, icon in (
            (ErdOnOff.ON, "mdi:cube"),
            (ErdOnOff.OFF, "mdi:cube-off-outline"),
        ):
            with self.subTest(state=state):
                status = IceMakerControlStatus(
                    status_fridge=state, status_freezer=ErdOnOff.NA
                )
                self.assertEqual(
                    icon,
                    self._icon("ice_maker_control", ErdCode.ICE_MAKER_CONTROL, status),
                )

    def test_ice_buckets(self) -> None:
        for state, icon in (
            (ErdFullNotFull.FULL, "mdi:bucket"),
            (ErdFullNotFull.NOT_FULL, "mdi:bucket-outline"),
        ):
            status = MagicMock(
                is_present_fridge=True,
                is_present_freezer=True,
                state_full_fridge=state,
                state_full_freezer=state,
            )
            api = _make_api(overrides={ErdCode.ICE_MAKER_BUCKET_STATUS: status})
            for bucket, sensor in _ice_buckets(api).items():
                with self.subTest(bucket=bucket, state=state):
                    self.assertEqual(icon, sensor.icon)

    def test_water_filter(self) -> None:
        for state, icon in (
            (ErdFilterStatus.GOOD, "mdi:water-check"),
            (ErdFilterStatus.REPLACE, "mdi:water-alert"),
            (ErdFilterStatus.EXPIRED, "mdi:water-alert"),
        ):
            with self.subTest(state=state):
                self.assertEqual(
                    icon,
                    self._icon(
                        "water_filter_status",
                        ErdCode.WATER_FILTER_STATUS,
                        MagicMock(status=state),
                    ),
                )


class TestFridgeDeviceRegistry(unittest.IsolatedAsyncioTestCase):
    """Check the devices against Home Assistant's own registries."""

    async def asyncSetUp(self) -> None:
        config_dir = TemporaryDirectory()
        self.addCleanup(config_dir.cleanup)
        self.hass = HomeAssistant(config_dir.name)
        self.addAsyncCleanup(self.hass.async_stop, force=True)
        self.entry = MagicMock(
            entry_id=ENTRY_ID, domain=DOMAIN, subentries={}, disabled_by=None
        )
        self.hass.config_entries = MagicMock()
        self.hass.config_entries.async_get_entry.return_value = self.entry
        self.hass.config_entries.async_wait_initialized = AsyncMock()
        dr.async_setup(self.hass)
        for registry in (ar, dr, er):
            await registry.async_load(self.hass, load_empty=True)

    def _add_entities(self, api: FridgeApi) -> None:
        """Register the entities and their devices like an entity platform does."""
        devices = dr.async_get(self.hass)
        entities = er.async_get(self.hass)
        for entity in api.entities:
            info = entity.device_info
            assert info is not None and entity.unique_id is not None
            device: dr.AnyDeviceEntry
            if isinstance(info, dr.ChildDeviceInfo):
                device = devices.async_get_or_create_child_from_info(
                    config_entry_id=ENTRY_ID, device_info=info
                )
            else:
                device = devices.async_get_or_create_from_info(
                    config_entry_id=ENTRY_ID, device_info=info
                )
            entities.async_get_or_create(
                "sensor",
                DOMAIN,
                entity.unique_id,
                config_entry=self.entry,
                device_id=device.id,
            )

    async def test_upgrade_moves_entities_and_keeps_customizations(self) -> None:
        devices = dr.async_get(self.hass)
        entities = er.async_get(self.hass)

        # Before the upgrade, everything is on the refrigerator
        api = _make_api(hass=self.hass)
        self._add_entities(api)
        ((parent),) = dr.async_entries_for_config_entry(devices, ENTRY_ID)
        entity_id = entities.async_get_entity_id(
            "sensor", DOMAIN, f"{DOMAIN}_{SERIAL}_door_status_freezer"
        )
        assert entity_id is not None
        entities.async_update_entity(
            entity_id,
            new_entity_id="sensor.freezer_door",
            name="Freezer Door",
            disabled_by=er.RegistryEntryDisabler.USER,
        )
        before = {entry.id for entry in entities.entities.values()}

        api = _make_api(hass=self.hass)
        api.register_device(ENTRY_ID)
        self.assertEqual(parent.id, api.device_id)
        self._add_entities(api)

        children = {
            child.name: child
            for child in dr.async_entries_for_parent_device(devices, parent.id)
        }
        self.assertEqual({"Freezer", "Ice Maker", "Water Dispenser"}, set(children))
        self.assertEqual(before, {entry.id for entry in entities.entities.values()})
        moved = entities.async_get("sensor.freezer_door")
        assert moved is not None
        self.assertEqual(children["Freezer"].id, moved.device_id)
        self.assertEqual("Freezer Door", moved.name)
        self.assertEqual(er.RegistryEntryDisabler.USER, moved.disabled_by)

    async def test_removing_the_refrigerator_removes_its_parts(self) -> None:
        devices = dr.async_get(self.hass)
        api = _make_api(hass=self.hass)
        api.register_device(ENTRY_ID)
        self._add_entities(api)
        assert api.device_id is not None

        devices.async_remove_device(api.device_id)
        await self.hass.async_block_till_done()

        self.assertEqual([], dr.async_child_entries_for_config_entry(devices, ENTRY_ID))
        self.assertEqual({}, dict(er.async_get(self.hass).entities))


if __name__ == "__main__":
    unittest.main()
