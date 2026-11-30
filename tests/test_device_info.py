"""Offline unit tests for Gold DeviceInfo metadata."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdApplianceType, ErdBrand, ErdCode

from custom_components.ge_home.devices.base import ApplianceApi


def _make_api(*, serial: str, mac: str = "AA:BB:CC:DD:EE:FF") -> ApplianceApi:
    coordinator = MagicMock()
    coordinator.device_identifier_mode = "mac_or_serial"

    appliance = MagicMock()
    appliance.mac_addr = mac
    appliance.appliance_type = ErdApplianceType.OVEN

    def _get_erd(code: ErdCode) -> object:
        return {
            ErdCode.SERIAL_NUMBER: serial,
            ErdCode.MODEL_NUMBER: "JB645RKSS",
            ErdCode.BRAND: ErdBrand.GE,
        }[code]

    appliance.get_erd_value.side_effect = _get_erd
    return ApplianceApi(coordinator, appliance)


class TestDeviceInfo(unittest.TestCase):
    """Ensure DeviceInfo omits invalid/non-printable serial numbers."""

    def test_valid_serial_included(self) -> None:
        api = _make_api(serial="AB123456")
        info = api.device_info
        self.assertEqual("AB123456", info.get("serial_number"))
        self.assertEqual("GE", info.get("manufacturer"))
        self.assertEqual("JB645RKSS", info.get("model"))

    def test_invalid_serial_omitted(self) -> None:
        api = _make_api(serial="00000000")
        self.assertIsNone(api.device_info.get("serial_number"))

        api_cert = _make_api(serial="\x01\x02\x03")
        self.assertIsNone(api_cert.device_info.get("serial_number"))


if __name__ == "__main__":
    unittest.main()
