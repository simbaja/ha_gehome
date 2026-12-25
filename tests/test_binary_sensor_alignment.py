"""Unit tests for boolean-like enum binary sensors and device class alignment."""

from typing import Any
import unittest
from unittest.mock import MagicMock

from gehomesdk import (
    ErdApplianceType,
    ErdCode,
    ErdCodeClass,
    ErdCodeType,
    ErdHotWaterStatus,
)
from gehomesdk.erd.values.dishwasher.erd_reminders import ErdReminders
from gehomesdk.erd.values.dishwasher.erd_user_setting import ErdUserSetting, UserSetting
from gehomesdk.erd.values.fridge.erd_autofill_pitcher_state import (
    ErdAutofillPitcherState,
)
from gehomesdk.erd.values.fridge.erd_full_not_full import ErdFullNotFull
from gehomesdk.erd.values.laundry.ecodry_option_selection import (
    ErdEcoDryOptionSelection,
    ErdEcoDryOptionStatus,
)
from gehomesdk.erd.values.laundry.laundry_enums import ErdTumbleStatus
from homeassistant.components.binary_sensor import BinarySensorDeviceClass

from custom_components.ge_home.devices.dishwasher import DishwasherApi
from custom_components.ge_home.devices.dryer import DryerApi
from custom_components.ge_home.devices.fridge import FridgeApi
from custom_components.ge_home.entities import (
    GeErdBinarySensor,
    GeErdPropertyBinarySensor,
    GeErdPropertySensor,
    GeErdSensor,
)


def _make_appliance(
    appliance_type: ErdApplianceType,
    erd_values: dict[ErdCodeType, Any],
) -> MagicMock:
    appliance = MagicMock()
    appliance.mac_addr = "AABBCCDDEEFF"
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

    def _boolify(value: Any) -> bool | None:
        if isinstance(value, bool):
            return value
        boolify_fn = getattr(value, "boolify", None)
        if callable(boolify_fn):
            res = boolify_fn()
            return res if isinstance(res, bool) else None
        return None

    appliance.get_erd_value.side_effect = _get_erd
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_code_class.return_value = ErdCodeClass.GENERAL
    appliance.boolify_erd_value.side_effect = _boolify
    return appliance


def _make_coordinator() -> MagicMock:
    coordinator = MagicMock()
    coordinator.use_legacy_naming = False
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.online = True
    return coordinator


class TestBinarySensorAlignment(unittest.TestCase):
    """Tests for Phase 4 boolean-like enum binary sensors and device classes."""

    def test_enum_boolify_fallback(self) -> None:
        erd_values: dict[ErdCodeType, Any] = {
            ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE: ErdAutofillPitcherState.ENABLED,
        }
        api = MagicMock()
        api.entity_identifier = "AABBCCDDEEFF"
        api.use_legacy_naming = False
        api.appliance = _make_appliance(ErdApplianceType.FRIDGE, erd_values)

        sensor = GeErdBinarySensor(api, ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE)
        self.assertIs(sensor.is_on, True)

        erd_values[ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE] = ErdAutofillPitcherState.DISABLED
        self.assertIs(sensor.is_on, False)

        erd_values[ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE] = ErdAutofillPitcherState.NA
        self.assertIsNone(sensor.is_on)

    def test_dishwasher_reminders_and_user_settings_binary_sensors(self) -> None:
        reminders = ErdReminders(
            clean_filter=True, add_rinse_aid=False, sanitized=True, raw_value="05"
        )
        user_setting = ErdUserSetting(
            mute=UserSetting.ENABLE,
            demo_mode=UserSetting.DISABLE,
            lock_control=UserSetting.DISABLE,
            sabbath=UserSetting.INVALID,
            cycle_mode=MagicMock(),
            presoak=UserSetting.ENABLE,
            bottle_jet=UserSetting.DISABLE,
            wash_temp=MagicMock(),
            rinse_aid=UserSetting.ENABLE,
            dry_option=MagicMock(),
            wash_zone=MagicMock(),
            delay_hours=2,
            wifi_enabled=UserSetting.ENABLE,
            raw_value="00",
        )
        appliance = _make_appliance(
            ErdApplianceType.DISH_WASHER,
            {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "GDT665",
                ErdCode.DISHWASHER_REMINDERS: reminders,
                ErdCode.DISHWASHER_USER_SETTING: user_setting,
            },
        )
        api = DishwasherApi(_make_coordinator(), appliance)
        api.pin_entity_identifier("AABBCCDDEEFF")
        api.build_entities_list()

        bin_by_prop = {
            e.erd_property: e
            for e in api.entities
            if isinstance(e, GeErdPropertyBinarySensor)
        }
        legacy_by_prop = {
            e.erd_property: e
            for e in api.entities
            if isinstance(e, GeErdPropertySensor)
            and e.erd_code in (ErdCode.DISHWASHER_REMINDERS, ErdCode.DISHWASHER_USER_SETTING)
        }

        self.assertIs(bin_by_prop["clean_filter"].is_on, True)
        self.assertEqual(
            bin_by_prop["clean_filter"].device_class, BinarySensorDeviceClass.PROBLEM
        )
        self.assertEqual(
            bin_by_prop["add_rinse_aid"].device_class, BinarySensorDeviceClass.PROBLEM
        )
        self.assertIs(bin_by_prop["mute"].is_on, True)
        self.assertIs(bin_by_prop["lock_control"].is_on, False)
        self.assertIsNone(bin_by_prop["sabbath"].is_on)

        # Legacy sensors remain present but disabled by default.
        for prop in ("clean_filter", "add_rinse_aid", "sanitized", "mute", "lock_control"):
            self.assertFalse(legacy_by_prop[prop].entity_registry_enabled_default)

    def test_fridge_boolean_enums_and_device_classes(self) -> None:
        bucket = MagicMock(
            state_full_fridge=ErdFullNotFull.FULL,
            state_full_freezer=ErdFullNotFull.NOT_FULL,
            is_present_fridge=True,
            is_present_freezer=True,
        )
        hot_water = MagicMock(
            status=ErdHotWaterStatus.READY,
            time_until_ready=None,
            current_temp=180,
            faulted=False,
        )
        appliance = _make_appliance(
            ErdApplianceType.FRIDGE,
            {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "PYE22K",
                ErdCode.DOOR_STATUS: MagicMock(any_open=False),
                ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE: ErdAutofillPitcherState.ENABLED,
                ErdCode.ICE_MAKER_BUCKET_STATUS: bucket,
                ErdCode.HOT_WATER_STATUS: hot_water,
                ErdCode.HOT_WATER_IN_USE: True,
            },
        )
        api = FridgeApi(_make_coordinator(), appliance)
        api.pin_entity_identifier("AABBCCDDEEFF")
        api.build_entities_list()

        pitcher_bin = next(
            e
            for e in api.entities
            if isinstance(e, GeErdBinarySensor)
            and e.erd_code == ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE
        )
        pitcher_legacy = next(
            e
            for e in api.entities
            if isinstance(e, GeErdSensor)
            and e.erd_code == ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE
        )
        self.assertIs(pitcher_bin.is_on, True)
        self.assertFalse(pitcher_legacy.entity_registry_enabled_default)

        any_open = next(
            e
            for e in api.entities
            if isinstance(e, GeErdPropertyBinarySensor) and e.erd_property == "any_open"
        )
        self.assertEqual(any_open.device_class, BinarySensorDeviceClass.DOOR)

        hot_water_in_use = next(
            e
            for e in api.entities
            if isinstance(e, GeErdBinarySensor) and e.erd_code == ErdCode.HOT_WATER_IN_USE
        )
        self.assertEqual(hot_water_in_use.device_class, BinarySensorDeviceClass.RUNNING)

    def test_dryer_boolean_enums_and_blocked_vent_problem_class(self) -> None:
        appliance = _make_appliance(
            ErdApplianceType.DRYER,
            {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "GFD85E",
                ErdCode.LAUNDRY_DRYER_BLOCKED_VENT_FAULT: True,
                ErdCode.LAUNDRY_DRYER_TUMBLE_STATUS: ErdTumbleStatus.ENABLE,
                ErdCode.LAUNDRY_DRYER_EXTENDED_TUMBLE_OPTION_SELECTION: ErdTumbleStatus.DISABLE,
                ErdCode.LAUNDRY_DRYER_ECODRY_OPTION_SELECTION: ErdEcoDryOptionSelection(
                    option_status=ErdEcoDryOptionStatus.ENABLED, raw_value="01"
                ),
            },
        )
        api = DryerApi(_make_coordinator(), appliance)
        api.pin_entity_identifier("AABBCCDDEEFF")
        api.build_entities_list()

        blocked_vent = next(
            e
            for e in api.entities
            if isinstance(e, GeErdBinarySensor)
            and e.erd_code == ErdCode.LAUNDRY_DRYER_BLOCKED_VENT_FAULT
        )
        self.assertEqual(blocked_vent.device_class, BinarySensorDeviceClass.PROBLEM)

        ecodry_bin = next(
            e
            for e in api.entities
            if isinstance(e, GeErdPropertyBinarySensor)
            and e.erd_code == ErdCode.LAUNDRY_DRYER_ECODRY_OPTION_SELECTION
        )
        self.assertIs(ecodry_bin.is_on, True)

        tumble_bin = next(
            e
            for e in api.entities
            if isinstance(e, GeErdBinarySensor)
            and e.erd_code == ErdCode.LAUNDRY_DRYER_TUMBLE_STATUS
        )
        self.assertIs(tumble_bin.is_on, True)


if __name__ == "__main__":
    unittest.main()
