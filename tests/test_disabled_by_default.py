"""Offline unit tests for Gold entity-disabled-by-default defaults."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdApplianceType, ErdBrand, ErdCode, ErdCodeType

from custom_components.ge_home.devices.base import ApplianceApi
from custom_components.ge_home.entities.oven.ge_oven_light_level_select import (
    GeOvenLightLevelSelect,
)


def _make_api() -> ApplianceApi:
    coordinator = MagicMock()
    coordinator.device_identifier_mode = "mac_or_serial"

    appliance = MagicMock()
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.appliance_type = ErdApplianceType.OVEN

    def _get_erd(code: ErdCode) -> object:
        return {
            ErdCode.SERIAL_NUMBER: "AB123456",
            ErdCode.MODEL_NUMBER: "JB645RKSS",
            ErdCode.BRAND: ErdBrand.GE,
        }.get(code)

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_value.side_effect = _get_erd
    return ApplianceApi(coordinator, appliance)


class TestDisabledByDefault(unittest.TestCase):
    """Ensure noisy/compatibility entities default to disabled in entity registry."""

    def test_base_entities_disable_clock_and_demand_response(self) -> None:
        api = _make_api()
        base_entities = {
            getattr(e, "erd_code", None): e for e in api.get_base_entities()
        }

        self.assertFalse(
            base_entities[ErdCode.CLOCK_TIME].entity_registry_enabled_default
        )
        self.assertFalse(
            base_entities[
                ErdCode.RESOURCE_DEMAND_RESPONSE_STATE
            ].entity_registry_enabled_default
        )
        self.assertTrue(
            base_entities[ErdCode.SABBATH_MODE].entity_registry_enabled_default
        )

    def test_oven_light_select_disabled_by_default(self) -> None:
        api = _make_api()
        select = GeOvenLightLevelSelect(api, ErdCode.UPPER_OVEN_LIGHT)
        self.assertFalse(select.entity_registry_enabled_default)


if __name__ == "__main__":
    unittest.main()
