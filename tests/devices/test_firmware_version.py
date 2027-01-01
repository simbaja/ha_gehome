"""Offline unit tests for the firmware version of appliance devices."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdCode, ErdCodeType

from custom_components.ge_home.devices import AdvantiumApi, MicrowaveApi, OvenApi
from custom_components.ge_home.devices.base import ApplianceApi

UNREPORTED = "0.0.0.0"


def _make_api(
    api_class: type[ApplianceApi], versions: dict[ErdCodeType, str]
) -> ApplianceApi:
    appliance = MagicMock()
    appliance.mac_addr = "02000000AABB"
    appliance.get_erd_value.side_effect = versions.__getitem__
    return api_class(MagicMock(), appliance)


class TestFirmwareVersion(unittest.TestCase):
    """Only a version of the appliance itself is its firmware version."""

    def test_appliance_version(self) -> None:
        for api_class in (OvenApi, AdvantiumApi, MicrowaveApi):
            for version, expected in (("1.2.3.4", "1.2.3.4"), (UNREPORTED, None)):
                with self.subTest(api=api_class.__name__, version=version):
                    api = _make_api(
                        api_class,
                        {
                            ErdCode.APPLIANCE_SW_VERSION: version,
                            ErdCode.WIFI_MODULE_SW_VERSION: "9.9.9.9",
                        },
                    )
                    self.assertEqual(expected, api.sw_version)

    def test_no_version(self) -> None:
        self.assertIsNone(_make_api(OvenApi, {}).sw_version)

    def test_display_version_is_the_fallback(self) -> None:
        for api_class, expected in (
            (AdvantiumApi, "5.6.7.8"),
            (MicrowaveApi, "5.6.7.8"),
            (OvenApi, None),
        ):
            with self.subTest(api=api_class.__name__):
                api = _make_api(
                    api_class,
                    {
                        ErdCode.APPLIANCE_SW_VERSION: UNREPORTED,
                        ErdCode.LCD_SW_VERSION: "5.6.7.8",
                    },
                )
                self.assertEqual(expected, api.sw_version)
