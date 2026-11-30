"""Offline unit tests for GeHomeUpdateCoordinator."""

import logging
from typing import cast
import unittest
from unittest.mock import MagicMock, patch

from gehomesdk import ErdApplianceType, ErdCode, GeAppliance

from custom_components.ge_home.const import DOMAIN, RETRY_OFFLINE_COUNT
from custom_components.ge_home.update_coordinator import (
    GeHomeUpdateCoordinator,
    install_log_redaction_filters,
)


def _make_coordinator() -> GeHomeUpdateCoordinator:
    coordinator = GeHomeUpdateCoordinator.__new__(GeHomeUpdateCoordinator)
    coordinator.hass = MagicMock()
    coordinator._username = "user@example.com"  # pyright: ignore[reportPrivateUsage]
    coordinator._config_entry = MagicMock()  # pyright: ignore[reportPrivateUsage]
    coordinator._config_entry.entry_id = "entry_1"  # pyright: ignore[reportPrivateUsage]
    coordinator._appliance_apis = {}  # pyright: ignore[reportPrivateUsage]
    coordinator._init_done = True  # pyright: ignore[reportPrivateUsage]
    coordinator._got_roster = True  # pyright: ignore[reportPrivateUsage]
    coordinator._all_initial_updates_received = MagicMock()  # pyright: ignore[reportPrivateUsage]
    coordinator._updater_task = MagicMock()  # pyright: ignore[reportPrivateUsage]
    coordinator._updater_task.done.return_value = False  # pyright: ignore[reportPrivateUsage]
    coordinator._was_unavailable = False  # pyright: ignore[reportPrivateUsage]
    coordinator.last_update_success = True
    return coordinator


class TestLogWhenUnavailable(unittest.TestCase):
    """Ensure availability transitions log once on offline and once on restore."""

    def test_logs_once_on_unavailable_and_once_on_restore(self) -> None:
        coordinator = _make_coordinator()
        client = MagicMock()
        client.connected = False
        coordinator._client = client  # pyright: ignore[reportPrivateUsage]
        coordinator._retry_count = RETRY_OFFLINE_COUNT + 1  # pyright: ignore[reportPrivateUsage]

        logger_name = "custom_components.ge_home.update_coordinator"
        with self.assertLogs(logger_name, level=logging.INFO) as logs:
            coordinator._update_availability_logging()  # pyright: ignore[reportPrivateUsage]
            coordinator._update_availability_logging()  # pyright: ignore[reportPrivateUsage]
            client.connected = True
            coordinator._update_availability_logging()  # pyright: ignore[reportPrivateUsage]
            coordinator._update_availability_logging()  # pyright: ignore[reportPrivateUsage]

        self.assertEqual(2, len(logs.records))
        self.assertEqual(logging.WARNING, logs.records[0].levelno)
        self.assertIn("unavailable", logs.records[0].getMessage().lower())
        self.assertEqual(logging.INFO, logs.records[1].levelno)
        self.assertIn("restored", logs.records[1].getMessage().lower())


class TestDynamicDevices(unittest.IsolatedAsyncioTestCase):
    """Tests for runtime appliance addition and stale removal."""

    async def test_runtime_appliance_add_dispatches_ready(self) -> None:
        coordinator = _make_coordinator()
        appliance = MagicMock()
        appliance.mac_addr = "AA:BB:CC:DD:EE:01"
        appliance.appliance_type = ErdApplianceType.OVEN
        appliance.available = True
        appliance.known_properties = set()

        mock_api = MagicMock()
        mock_api.entities = []

        with (
            patch.object(coordinator, "_get_appliance_api", return_value=mock_api),
            patch(
                "custom_components.ge_home.update_coordinator.async_dispatcher_send"
            ) as mock_dispatch,
        ):
            await coordinator._on_device_initial_update(appliance)  # pyright: ignore[reportPrivateUsage]

        self.assertIn("AA:BB:CC:DD:EE:01", coordinator.appliance_apis)
        mock_dispatch.assert_called_once()
        self.assertEqual([mock_api], mock_dispatch.call_args.args[2])

    async def test_stale_device_removed_from_coordinator(self) -> None:
        coordinator = _make_coordinator()
        coordinator._appliance_apis = {  # pyright: ignore[reportPrivateUsage]
            "AA:BB:CC:DD:EE:01": MagicMock(),
            "AA:BB:CC:DD:EE:02": MagicMock(),
        }
        client = MagicMock()
        client.appliances = {"AA:BB:CC:DD:EE:01": MagicMock()}
        coordinator._client = client  # pyright: ignore[reportPrivateUsage]

        mock_dev_reg = MagicMock()
        mock_dev_reg.devices = MagicMock()
        mock_dev_reg.devices.get_devices_for_config_entry_id = MagicMock(
            return_value=[]
        )
        mock_ent_reg = MagicMock()

        with (
            patch(
                "custom_components.ge_home.update_coordinator.dr.async_get",
                return_value=mock_dev_reg,
            ),
            patch(
                "custom_components.ge_home.update_coordinator.er.async_get",
                return_value=mock_ent_reg,
            ),
            patch(
                "custom_components.ge_home.update_coordinator.dr.async_entries_for_config_entry",
                return_value=[],
            ),
            patch(
                "custom_components.ge_home.update_coordinator.er.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            await coordinator._async_remove_stale_devices()  # pyright: ignore[reportPrivateUsage]

        self.assertEqual(["AA:BB:CC:DD:EE:01"], list(coordinator.appliance_apis.keys()))


class TestRepairIssuesAndLogRedaction(unittest.TestCase):
    """Tests for repair issue lifecycle, appliance dumps, and log redaction."""

    def test_create_and_clear_repair_issues(self) -> None:
        coordinator = _make_coordinator()

        with (
            patch(
                "custom_components.ge_home.update_coordinator.ir.async_create_issue"
            ) as mock_create,
            patch(
                "custom_components.ge_home.update_coordinator.ir.async_delete_issue"
            ) as mock_delete,
        ):
            coordinator._create_repair_issue("terms_required")  # pyright: ignore[reportPrivateUsage]
            mock_create.assert_called_once()
            self.assertEqual(
                (coordinator.hass, DOMAIN, "terms_required_entry_1"),
                mock_create.call_args.args,
            )

            coordinator._clear_repair_issues()  # pyright: ignore[reportPrivateUsage]
            self.assertEqual(2, mock_delete.call_count)
            mock_delete.assert_any_call(
                coordinator.hass, DOMAIN, "auth_failed_entry_1"
            )
            mock_delete.assert_any_call(
                coordinator.hass, DOMAIN, "terms_required_entry_1"
            )

    def test_dump_appliance_redacts_mac_and_serial(self) -> None:
        coordinator = _make_coordinator()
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
