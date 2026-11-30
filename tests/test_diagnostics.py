"""Offline unit tests for Gold diagnostics and log/dump redaction."""

import json
import logging
from typing import cast
import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdApplianceType, ErdCode, GeAppliance
from homeassistant.const import CONF_PASSWORD, CONF_REGION, CONF_USERNAME

from custom_components.ge_home.const import CONF_REFRESH_TOKEN, DOMAIN
from custom_components.ge_home.diagnostics import (
    async_get_config_entry_diagnostics,
    async_get_device_diagnostics,
)
from custom_components.ge_home.update_coordinator import (
    GeHomeUpdateCoordinator,
    install_log_redaction_filters,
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
    api.serial_number = "AB123456"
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

    def test_dump_appliance_redacts_mac_and_serial(self) -> None:
        coordinator = GeHomeUpdateCoordinator.__new__(GeHomeUpdateCoordinator)
        client = MagicMock()
        client.client_priority = 1
        appliance = cast(GeAppliance, GeAppliance("010000FB02C6", client))
        appliance._property_cache[ErdCode.SERIAL_NUMBER] = "AB123456"  # pyright: ignore[reportPrivateUsage]

        logger_name = "custom_components.ge_home.update_coordinator"
        with self.assertLogs(logger_name, level=logging.DEBUG) as logs:
            coordinator._dump_appliance(  # pyright: ignore[reportPrivateUsage]
                appliance,
                {ErdCode.SERIAL_NUMBER: "AB123456"},
            )

        joined = "\n".join(logs.output)
        self.assertNotIn("010000FB02C6", joined)
        self.assertNotIn("AB123456", joined)
        self.assertIn("****02C6", joined)
        self.assertIn("****3456", joined)

    def test_log_redaction_filter_scrubs_websocket_query_token(self) -> None:
        install_log_redaction_filters()
        ws_logger = logging.getLogger("websockets.client")
        with self.assertLogs("websockets.client", level=logging.DEBUG) as logs:
            ws_logger.debug(
                "Connecting to %s",
                "wss://api.example.com/v1/ws?token=secret-jwt-value",
            )
        joined = "\n".join(logs.output)
        self.assertNotIn("secret-jwt-value", joined)


if __name__ == "__main__":
    unittest.main()
