"""Offline unit tests for coffee maker (CCM) brew-setting entities."""

import asyncio
import unittest
from unittest.mock import MagicMock, patch

from gehomesdk import ErdCcmBrewStrength, ErdCcmGrindBrewSettings, ErdCode, ErdCodeType

from custom_components.ge_home.devices.coffee_maker import CcmApi
from custom_components.ge_home.entities.ccm import (
    GeCcmBrewCupsNumber,
    GeCcmBrewStrengthSelect,
    GeCcmBrewTemperatureNumber,
    GeCcmGrindBrewCupsNumber,
    GeCcmGrindBrewStrengthSelect,
    GeCcmGrindBrewTemperatureNumber,
)
from custom_components.ge_home.entities.common import GeErdNumber, GeErdSelect


def _make_ccm_api(device_values: dict[ErdCodeType, object]) -> CcmApi:
    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_value(code: ErdCodeType) -> object:
        return device_values[code]

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_value.side_effect = _get_value

    coordinator = MagicMock()
    coordinator.online = True
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False
    return CcmApi(coordinator, appliance)


def _drip_api() -> CcmApi:
    return _make_ccm_api(
        {
            ErdCode.MODEL_NUMBER: "C7CDABSR",
            ErdCode.SERIAL_NUMBER: "SN12345",
            ErdCode.CCM_BREW_STRENGTH: ErdCcmBrewStrength.MEDIUM,
            ErdCode.CCM_BREW_CUPS: 6,
            ErdCode.CCM_BREW_TEMPERATURE: 195,
        }
    )


def _grind_and_brew_api() -> CcmApi:
    return _make_ccm_api(
        {
            ErdCode.MODEL_NUMBER: "C7CGAAS2T1SS",
            ErdCode.SERIAL_NUMBER: "SN12345",
            ErdCode.CCM_GRIND_BREW_SETTINGS: ErdCcmGrindBrewSettings(
                number_of_cups=6, brew_temperature=195
            ),
        }
    )


def _entity[E](api: CcmApi, entity_type: type[E]) -> E:
    [entity] = [e for e in api.get_all_entities() if isinstance(e, entity_type)]
    return entity


def _set_number(entity: GeErdNumber, value: float) -> None:
    with patch.object(entity, "schedule_update_ha_state"):
        asyncio.run(entity.async_set_native_value(value))


def _select_option(entity: GeErdSelect, option: str) -> None:
    with patch.object(entity, "schedule_update_ha_state"):
        asyncio.run(entity.async_select_option(option))


class TestCcmNumberEntitiesKeepUserValue(unittest.TestCase):
    """Setting a CCM number must cache the value, not raise.

    ``NumberEntity.set_value`` is final and raises ``NotImplementedError``, so
    the cached-value mixin must not be reached through that name.
    """

    def test_drip_brew_cups_and_temperature(self) -> None:
        api = _drip_api()
        cups = _entity(api, GeCcmBrewCupsNumber)
        temperature = _entity(api, GeCcmBrewTemperatureNumber)
        self.assertEqual(6, cups.native_value)
        self.assertEqual(195, temperature.native_value)

        _set_number(cups, 4)
        _set_number(temperature, 200)

        self.assertEqual(4, cups.native_value)
        self.assertEqual(200, temperature.native_value)

    def test_grind_and_brew_cups_and_temperature(self) -> None:
        api = _grind_and_brew_api()
        cups = _entity(api, GeCcmGrindBrewCupsNumber)
        temperature = _entity(api, GeCcmGrindBrewTemperatureNumber)
        self.assertEqual(6, cups.native_value)
        self.assertEqual(195, temperature.native_value)

        _set_number(cups, 8)
        _set_number(temperature, 200)

        self.assertEqual(8, cups.native_value)
        self.assertEqual(200, temperature.native_value)


class TestCcmSelectEntitiesKeepUserValue(unittest.TestCase):
    """Choosing a CCM brew strength must cache it until the device changes."""

    def test_drip_brew_strength(self) -> None:
        strength = _entity(_drip_api(), GeCcmBrewStrengthSelect)
        self.assertEqual("Medium", strength.current_option)

        _select_option(strength, "Bold")

        self.assertEqual("Bold", strength.current_option)

    def test_grind_and_brew_strength(self) -> None:
        strength = _entity(_grind_and_brew_api(), GeCcmGrindBrewStrengthSelect)
        initial = strength.current_option
        target = next(o for o in strength.options if o != initial)

        _select_option(strength, target)

        self.assertEqual(target, strength.current_option)

    def test_entities_do_not_share_cached_values(self) -> None:
        first = _entity(_drip_api(), GeCcmBrewStrengthSelect)
        second = _entity(_drip_api(), GeCcmBrewStrengthSelect)
        self.assertEqual("Medium", first.current_option)
        self.assertEqual("Medium", second.current_option)

        _select_option(first, "Bold")

        self.assertEqual("Medium", second.current_option)


if __name__ == "__main__":
    unittest.main()
