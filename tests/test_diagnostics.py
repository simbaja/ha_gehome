"""Offline unit tests for Gold diagnostics redaction."""

import json
from typing import cast
import unittest
from unittest.mock import MagicMock, patch

from gehomesdk import ErdApplianceType, ErdCode, GeAppliance
from homeassistant.const import CONF_PASSWORD, CONF_REGION, CONF_USERNAME
from homeassistant.helpers import device_registry as dr

from custom_components.ge_home.const import (
    CONF_ENTITY_IDENTIFIERS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from custom_components.ge_home.diagnostics import (
    async_get_config_entry_diagnostics,
    async_get_device_diagnostics,
)


def _make_mock_entry() -> MagicMock:
    client = MagicMock()
    client.client_priority = 1
    appliance = cast(GeAppliance, GeAppliance("010000FB02C6", client))
    appliance._property_cache[ErdCode.APPLIANCE_TYPE] = ErdApplianceType.OVEN  # pyright: ignore[reportPrivateUsage]
    appliance._property_cache[ErdCode.MODEL_NUMBER] = "JB645RKSS"  # pyright: ignore[reportPrivateUsage]
    appliance._property_cache[ErdCode.SERIAL_NUMBER] = "AB123456"  # pyright: ignore[reportPrivateUsage]
    appliance.initialized = True
    appliance.set_available()

    api = MagicMock()
    api.brand = "GE"
    api.model_number = "JB645RKSS"
    api.sw_version = "Appliance=1.0/Wifi=2.0"
    api.available = True
    api.mac_addr = "010000FB02C6"
    api.try_get_erd_value.return_value = "AB123456"
    api.device_identifier_mode = "mac_or_serial"
    api.appliance = appliance
    api.entities = []

    coordinator = MagicMock()
    coordinator.connected = True
    coordinator.online = True
    coordinator.initialized = True
    coordinator.retry_count = 0
    coordinator.appliance_apis = {"010000FB02C6": api}

    entry = MagicMock()
    entry.entry_id = "entry_1"
    entry.version = 5
    entry.data = {
        CONF_USERNAME: "user@example.com",
        CONF_PASSWORD: "super-secret-password",
        CONF_REGION: "US",
        CONF_REFRESH_TOKEN: "refresh-token-xyz",
        CONF_ENTITY_IDENTIFIERS: {
            "010000FB02C6": {"mode": "serial_or_mac", "identifier": "AB123456"}
        },
    }
    entry.options = {"use_legacy_naming": False}
    entry.runtime_data = coordinator
    return entry


class TestDiagnostics(unittest.IsolatedAsyncioTestCase):
    """Tests for config entry and device diagnostics redaction."""

    async def test_config_entry_diagnostics_redacts_secrets_and_identifiers(
        self,
    ) -> None:
        hass = MagicMock()
        entry = _make_mock_entry()

        result = await async_get_config_entry_diagnostics(hass, entry)
        serialized = json.dumps(result)

        self.assertNotIn("super-secret-password", serialized)
        self.assertNotIn("refresh-token-xyz", serialized)
        self.assertNotIn("user@example.com", serialized)
        self.assertNotIn("010000FB02C6", serialized)
        self.assertNotIn("AB123456", serialized)
        self.assertEqual("**REDACTED**", result["entry"]["data"][CONF_PASSWORD])
        self.assertEqual("****02C6", result["appliances"][0]["mac_addr"])
        self.assertEqual("****3456", result["appliances"][0]["serial_number"])

    async def test_device_diagnostics_matches_device_and_redacts(self) -> None:
        hass = MagicMock()
        entry = _make_mock_entry()
        device = MagicMock()
        device.identifiers = {(DOMAIN, "010000FB02C6")}

        result = await async_get_device_diagnostics(hass, entry, device)
        self.assertEqual("****02C6", result["mac_addr"])
        self.assertEqual("****3456", result["serial_number"])
        self.assertEqual("JB645RKSS", result["model"])

    async def test_child_device_diagnostics_describe_the_appliance(self) -> None:
        parent = MagicMock(identifiers={(DOMAIN, "010000FB02C6")})
        child = MagicMock(spec=dr.ChildDeviceEntry)
        child.parent_device_id = "parent_id"
        with patch("custom_components.ge_home.diagnostics.dr.async_get") as get:
            get.return_value.async_get.return_value = parent
            result = await async_get_device_diagnostics(
                MagicMock(), _make_mock_entry(), child
            )

        self.assertEqual("parent_id", get.return_value.async_get.call_args.args[0])
        self.assertEqual("****02C6", result["mac_addr"])


if __name__ == "__main__":
    unittest.main()
