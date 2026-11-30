"""Offline unit tests for GeOvenLightLevelSelect defaults."""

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

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_erd(code: ErdCode) -> object:
        return {
            ErdCode.SERIAL_NUMBER: "AB123456",
            ErdCode.MODEL_NUMBER: "JB645RKSS",
            ErdCode.BRAND: ErdBrand.GE,
        }.get(code)

    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_value.side_effect = _get_erd
    return ApplianceApi(coordinator, appliance)


class TestOvenLightLevelSelect(unittest.TestCase):
    """Ensure legacy oven light select defaults to disabled."""

    def test_oven_light_select_disabled_by_default(self) -> None:
        api = _make_api()
        select = GeOvenLightLevelSelect(api, ErdCode.UPPER_OVEN_LIGHT)
        self.assertFalse(select.entity_registry_enabled_default)


if __name__ == "__main__":
    unittest.main()
