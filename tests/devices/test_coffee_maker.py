"""Offline unit tests for CcmApi entity creation and drip vs. Grind & Brew quirks."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdCode, ErdCodeType
from homeassistant.helpers.entity import Entity

from custom_components.ge_home.devices.coffee_maker import CcmApi
from custom_components.ge_home.entities.ccm import (
    GeCcmBrewCupsNumber,
    GeCcmBrewStrengthSelect,
    GeCcmBrewTemperatureNumber,
    GeCcmGrindBrewCupsNumber,
    GeCcmGrindBrewStrengthSelect,
    GeCcmGrindBrewTemperatureNumber,
)
from custom_components.ge_home.entities.common import GeErdButton

# Write-only command ERDs: drip coffee makers never report a value for these.
_COMMAND_ERDS = frozenset(
    {
        ErdCode.CCM_CANCEL_BREWING,
        ErdCode.CCM_START_DESCALING,
        ErdCode.CCM_CANCEL_DESCALING,
    }
)


def _make_ccm_api(grind_and_brew: bool, unreported: frozenset[ErdCode] = frozenset()) -> CcmApi:
    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_value(code: ErdCodeType) -> object:
        # A plain drip coffee maker does not report the grind & brew ERD.
        if code == ErdCode.CCM_GRIND_BREW_SETTINGS and not grind_and_brew:
            raise KeyError(code)
        if code in unreported:
            raise KeyError(code)
        if code == ErdCode.MODEL_NUMBER:
            return "C7CDABSR"
        if code == ErdCode.SERIAL_NUMBER:
            return "SN12345"
        return MagicMock()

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


def _button_codes(entities: list[Entity]) -> set[ErdCodeType]:
    return {e.erd_code for e in entities if type(e) is GeErdButton}


class TestCcmApiCachedValueEntities(unittest.TestCase):
    """CcmApi must build its brew-setting entities (#591).

    Calling ``GeCcmCachedValue[T].__init__(self)`` on the subscripted generic
    alias raised ``TypeError`` and left the whole coffee maker unavailable.
    """

    def test_drip_coffee_maker_exposes_brew_setting_entities(self) -> None:
        entity_types = {type(e) for e in _make_ccm_api(grind_and_brew=False).get_all_entities()}

        self.assertIn(GeCcmBrewStrengthSelect, entity_types)
        self.assertIn(GeCcmBrewTemperatureNumber, entity_types)
        self.assertIn(GeCcmBrewCupsNumber, entity_types)

    def test_grind_and_brew_exposes_brew_setting_entities(self) -> None:
        entity_types = {type(e) for e in _make_ccm_api(grind_and_brew=True).get_all_entities()}

        self.assertIn(GeCcmGrindBrewStrengthSelect, entity_types)
        self.assertIn(GeCcmGrindBrewTemperatureNumber, entity_types)
        self.assertIn(GeCcmGrindBrewCupsNumber, entity_types)


class TestCcmApiCommandButtons(unittest.TestCase):
    """Command buttons must not depend on the appliance reporting a value."""

    def test_drip_coffee_maker_keeps_command_buttons_without_reported_values(self) -> None:
        api = _make_ccm_api(grind_and_brew=False, unreported=_COMMAND_ERDS)

        self.assertEqual(set(_COMMAND_ERDS), _button_codes(api.get_all_entities()))

    def test_grind_and_brew_still_gates_command_buttons(self) -> None:
        api = _make_ccm_api(grind_and_brew=True, unreported=_COMMAND_ERDS)

        self.assertEqual(set(), _button_codes(api.get_all_entities()))


if __name__ == "__main__":
    unittest.main()
