"""Offline unit tests for GeHomeUpdateCoordinator."""

import logging
from types import MappingProxyType
from typing import Any, cast
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from gehomesdk import (
    EVENT_TOKEN_REFRESHED,
    ErdApplianceType,
    ErdCode,
    GeAppliance,
    GeAuthFailedError,
    GeAuthMfaRequiredError,
    GeAuthTermsRequiredError,
)

from custom_components.ge_home.const import (
    CONF_DEVICE_IDENTIFIER,
    CONF_ENTITY_IDENTIFIERS,
    DEVICE_IDENTIFIER_MAC_OR_SERIAL,
    DEVICE_IDENTIFIER_SERIAL_OR_MAC,
    DOMAIN,
    RETRY_OFFLINE_COUNT,
)
from custom_components.ge_home.devices.base import ApplianceApi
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
        # Child devices need their parent's ID when their entities are added
        mock_api.register_device.assert_called_once_with("entry_1")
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


class TestTokenRefreshAndDisconnectHandling(unittest.IsolatedAsyncioTestCase):
    """Tests for immediate token persistence and fatal auth disconnect handling."""

    async def test_create_ge_client_subscribes_and_persists_token(self) -> None:
        coordinator = _make_coordinator()
        mock_hass = MagicMock()
        mock_entry = MagicMock()
        mock_entry.data = MappingProxyType({"refresh_token": "old-token"})
        coordinator.hass = mock_hass
        coordinator._config_entry = mock_entry  # pyright: ignore[reportPrivateUsage]
        coordinator._password = "pw"  # pyright: ignore[reportPrivateUsage]
        coordinator._region = "US"  # pyright: ignore[reportPrivateUsage]
        coordinator._refresh_token = "old-token"  # pyright: ignore[reportPrivateUsage]

        with patch(
            "custom_components.ge_home.update_coordinator.get_default_context",
            return_value=MagicMock(),
        ):
            client = coordinator._create_ge_client(event_loop=None)  # pyright: ignore[reportPrivateUsage]

        handlers = cast(dict[str, list[object]], cast(Any, client).event_handlers)
        self.assertIn(EVENT_TOKEN_REFRESHED, handlers)
        self.assertIn(
            coordinator._on_token_refreshed,  # pyright: ignore[reportPrivateUsage]
            handlers[EVENT_TOKEN_REFRESHED],
        )

        await coordinator._on_token_refreshed("new-rotated-token")  # pyright: ignore[reportPrivateUsage]
        self.assertEqual("new-rotated-token", coordinator._refresh_token)  # pyright: ignore[reportPrivateUsage]
        mock_hass.config_entries.async_update_entry.assert_called_once()
        updated_data = cast(
            dict[str, Any],
            mock_hass.config_entries.async_update_entry.call_args.kwargs["data"],
        )
        self.assertEqual("new-rotated-token", updated_data["refresh_token"])

    async def test_on_disconnect_auth_failed_skips_reconnect_and_starts_reauth(self) -> None:
        for err in (GeAuthFailedError("revoked"), GeAuthMfaRequiredError("mfa")):
            with self.subTest(err=type(err).__name__):
                coordinator = _make_coordinator()
                mock_entry = MagicMock()
                coordinator._config_entry = mock_entry  # pyright: ignore[reportPrivateUsage]
                coordinator._retry_count = 0  # pyright: ignore[reportPrivateUsage]
                client = MagicMock()
                client.connected = False
                client.last_error = err
                coordinator._client = client  # pyright: ignore[reportPrivateUsage]

                with (
                    patch.object(
                        coordinator, "_start_reconnect_worker", new_callable=AsyncMock
                    ) as mock_reconnect,
                    patch.object(coordinator, "_create_repair_issue") as mock_issue,
                    patch.object(
                        coordinator, "_show_persistent_notification"
                    ) as mock_notify,
                ):
                    await coordinator._on_disconnect(None)  # pyright: ignore[reportPrivateUsage]

                mock_reconnect.assert_not_awaited()
                mock_issue.assert_called_once_with("auth_failed")
                mock_notify.assert_called_once()
                mock_entry.async_start_reauth.assert_called_once_with(coordinator.hass)

    async def test_on_disconnect_terms_required_skips_reconnect_without_reauth(self) -> None:
        coordinator = _make_coordinator()
        mock_entry = MagicMock()
        coordinator._config_entry = mock_entry  # pyright: ignore[reportPrivateUsage]
        coordinator._retry_count = 0  # pyright: ignore[reportPrivateUsage]
        client = MagicMock()
        client.connected = False
        client.last_error = GeAuthTermsRequiredError("accept terms")
        coordinator._client = client  # pyright: ignore[reportPrivateUsage]

        with (
            patch.object(
                coordinator, "_start_reconnect_worker", new_callable=AsyncMock
            ) as mock_reconnect,
            patch.object(coordinator, "_create_repair_issue") as mock_issue,
            patch.object(
                coordinator, "_show_persistent_notification"
            ) as mock_notify,
        ):
            await coordinator._on_disconnect(None)  # pyright: ignore[reportPrivateUsage]

        mock_reconnect.assert_not_awaited()
        mock_issue.assert_called_once_with("terms_required")
        mock_notify.assert_called_once()
        mock_entry.async_start_reauth.assert_not_called()

    async def test_on_disconnect_transient_error_starts_reconnect_worker(self) -> None:
        for last_error in (None, RuntimeError("transient")):
            with self.subTest(last_error=last_error):
                coordinator = _make_coordinator()
                mock_entry = MagicMock()
                coordinator._config_entry = mock_entry  # pyright: ignore[reportPrivateUsage]
                coordinator._retry_count = 0  # pyright: ignore[reportPrivateUsage]
                client = MagicMock()
                client.connected = False
                client.last_error = last_error
                coordinator._client = client  # pyright: ignore[reportPrivateUsage]

                with (
                    patch.object(
                        coordinator, "_start_reconnect_worker", new_callable=AsyncMock
                    ) as mock_reconnect,
                    patch.object(coordinator, "_create_repair_issue") as mock_issue,
                ):
                    await coordinator._on_disconnect(None)  # pyright: ignore[reportPrivateUsage]

                mock_reconnect.assert_awaited_once()
                mock_issue.assert_not_called()
                mock_entry.async_start_reauth.assert_not_called()


class TestStableEntityIdentifier(unittest.TestCase):
    """Entity identifiers must not follow a serial that comes and goes (#593)."""

    MAC = "AABBCCDDEE01"
    SERIAL = "AB123456"

    def _start(
        self,
        data: dict[str, Any],
        *,
        serial: str | None,
        serial_reported: bool = True,
        unique_ids: tuple[str, ...] = (),
        foreign_ids: tuple[str, ...] = (),
        child_ids: tuple[str, ...] = (),
        device_serial: str | None = None,
        mode: str = DEVICE_IDENTIFIER_SERIAL_OR_MAC,
    ) -> tuple[str, dict[str, Any]]:
        """Run one startup; return the identifier used and the entry data after it."""
        coordinator = _make_coordinator()
        entry = MagicMock()
        entry.data = data
        entry.options = {CONF_DEVICE_IDENTIFIER: mode}
        coordinator._config_entry = entry  # pyright: ignore[reportPrivateUsage]

        def _update_entry(target: MagicMock, *, data: dict[str, Any]) -> None:
            target.data = data

        hass = cast(MagicMock, coordinator.hass)
        hass.config_entries.async_update_entry.side_effect = _update_entry

        appliance = MagicMock()
        appliance.mac_addr = self.MAC
        appliance.appliance_type = ErdApplianceType.COOKTOP
        appliance.known_properties = set()
        values: dict[ErdCode, str | None] = {ErdCode.MODEL_NUMBER: "ZHU36"}
        if serial_reported:
            values[ErdCode.SERIAL_NUMBER] = serial
        # Like the SDK, raise KeyError for an ERD that was never reported.
        appliance.get_erd_value.side_effect = values.__getitem__

        device = MagicMock(
            serial_number=device_serial, identifiers={(DOMAIN, self.MAC)}
        )
        other_device = MagicMock(
            serial_number="OTHER", identifiers={(DOMAIN, "AABBCCDDEE99")}
        )
        entries = [MagicMock(unique_id=uid, platform=DOMAIN) for uid in unique_ids]
        entries += [MagicMock(unique_id=uid, platform="x") for uid in foreign_ids]
        by_device = {
            device.id: entries,
            "child_1": [MagicMock(unique_id=uid, platform=DOMAIN) for uid in child_ids],
        }

        def _entries_for_device(
            _registry: object, device_id: str, **_kwargs: object
        ) -> list[MagicMock]:
            return by_device[device_id]

        built_with: list[str] = []
        module = "custom_components.ge_home.update_coordinator"
        with (
            patch(f"{module}.dr.async_get"),
            patch(
                f"{module}.dr.async_entries_for_config_entry",
                return_value=[other_device, *([device] if unique_ids else [])],
            ),
            patch(f"{module}.er.async_get"),
            patch(
                f"{module}.dr.async_entries_for_parent_device",
                return_value=[MagicMock(id="child_1")] if child_ids else [],
            ),
            patch(
                f"{module}.er.async_entries_for_device",
                side_effect=_entries_for_device,
            ) as entries_for_device,
            patch.object(
                coordinator,
                "_get_appliance_api",
                side_effect=lambda a: ApplianceApi(coordinator, a),  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
            ),
            patch.object(
                ApplianceApi,
                "build_entities_list",
                autospec=True,
                side_effect=lambda a: built_with.append(a.entity_identifier),  # pyright: ignore[reportUnknownLambdaType, reportUnknownMemberType, reportUnknownArgumentType]
            ),
        ):
            api = coordinator._maybe_add_appliance_api(appliance)  # pyright: ignore[reportPrivateUsage]
        for call in entries_for_device.call_args_list:
            self.assertTrue(call.kwargs["include_disabled_entities"])
        # HA reads this when adding each entity, so it must never raise.
        _ = api.device_info
        # Entities cache their unique_id, so the pin must come first.
        self.assertEqual([api.entity_identifier], built_with)
        return api.entity_identifier, entry.data

    def test_serial_kept_when_missing_on_next_start(self) -> None:
        first, data = self._start({}, serial=self.SERIAL)
        second, _ = self._start(data, serial=None)
        self.assertEqual((self.SERIAL, self.SERIAL), (first, second))

    def test_serial_kept_when_not_reported_at_all_on_next_start(self) -> None:
        _, data = self._start({}, serial=self.SERIAL)
        identifier, _ = self._start(data, serial=None, serial_reported=False)
        self.assertEqual(self.SERIAL, identifier)

    def test_new_appliance_waits_for_serial_to_be_reported(self) -> None:
        with self.assertRaises(KeyError):
            self._start({}, serial=None, serial_reported=False)

    def test_mac_kept_when_serial_appears_on_next_start(self) -> None:
        first, data = self._start({}, serial=None)
        second, _ = self._start(data, serial=self.SERIAL)
        self.assertEqual((self.MAC, self.MAC), (first, second))

    def test_upgrade_keeps_serial_entities_when_serial_is_missing(self) -> None:
        for unique_id in (
            f"ge_home_{self.SERIAL}_door_status",
            f"ge_home_{self.SERIAL}",
            f"{self.SERIAL}_start_cycle_button",
        ):
            with self.subTest(unique_id=unique_id):
                identifier, _ = self._start(
                    {},
                    serial=None,
                    unique_ids=(unique_id,),
                    device_serial=self.SERIAL,
                )
                self.assertEqual(self.SERIAL, identifier)

    def test_upgrade_keeps_mac_entities_when_serial_is_reported(self) -> None:
        identifier, _ = self._start(
            {}, serial=self.SERIAL, unique_ids=(f"ge_home_{self.MAC}_door_status",)
        )
        self.assertEqual(self.MAC, identifier)

    def test_entities_on_child_devices_count(self) -> None:
        identifier, _ = self._start(
            {},
            serial=self.SERIAL,
            unique_ids=(f"ge_home_{self.SERIAL}_clock_time",),
            child_ids=tuple(f"ge_home_{self.MAC}_{i}" for i in range(5)),
        )
        self.assertEqual(self.MAC, identifier)

    def test_upgrade_with_both_sets_follows_mode(self) -> None:
        both = (f"ge_home_{self.MAC}_a", f"ge_home_{self.SERIAL}_a")
        for mode, expected in (
            (DEVICE_IDENTIFIER_SERIAL_OR_MAC, self.SERIAL),
            (DEVICE_IDENTIFIER_MAC_OR_SERIAL, self.MAC),
        ):
            with self.subTest(mode=mode):
                identifier, _ = self._start(
                    {}, serial=self.SERIAL, unique_ids=both, mode=mode
                )
                self.assertEqual(expected, identifier)

    def test_upgrade_while_duplicated_recovers_serial_from_entities(self) -> None:
        identifier, _ = self._start(
            {},
            serial=None,
            unique_ids=(
                f"ge_home_{self.MAC}_door_status",
                f"ge_home_{self.MAC}_new_sensor",
                f"ge_home_{self.SERIAL}_door_status",
            ),
        )
        self.assertEqual(self.SERIAL, identifier)

    def test_upgrade_ignores_unrelated_unique_ids(self) -> None:
        mac_id = f"ge_home_{self.MAC}_door_status"
        for ids, foreign in (
            ((mac_id, "ge_home_OTHER_something_else"), ()),
            ((mac_id,), ("OTHER_door_status",)),
        ):
            with self.subTest(ids=ids, foreign=foreign):
                identifier, _ = self._start(
                    {}, serial=None, unique_ids=ids, foreign_ids=foreign
                )
                self.assertEqual(self.MAC, identifier)

    def test_upgrade_after_cleanup_ignores_leftover_serial_entity(self) -> None:
        mac_ids = tuple(f"ge_home_{self.MAC}_{i}" for i in range(5))
        identifier, _ = self._start(
            {},
            serial=self.SERIAL,
            unique_ids=(*mac_ids, f"ge_home_{self.SERIAL}_clock_time"),
        )
        self.assertEqual(self.MAC, identifier)

    def test_mac_mode_applies_without_a_stored_identifier(self) -> None:
        identifier, _ = self._start(
            {},
            serial=self.SERIAL,
            unique_ids=(f"ge_home_{self.SERIAL}_a",),
            mode=DEVICE_IDENTIFIER_MAC_OR_SERIAL,
        )
        self.assertEqual(self.MAC, identifier)

    def test_changing_to_serial_uses_the_registered_serial(self) -> None:
        _, data = self._start(
            {}, serial=self.SERIAL, mode=DEVICE_IDENTIFIER_MAC_OR_SERIAL
        )
        identifier, _ = self._start(
            data,
            serial=None,
            unique_ids=(f"ge_home_{self.MAC}_a",),
            device_serial=self.SERIAL,
        )
        self.assertEqual(self.SERIAL, identifier)

    def test_changing_mode_changes_identifier(self) -> None:
        _, data = self._start(
            {}, serial=self.SERIAL, mode=DEVICE_IDENTIFIER_MAC_OR_SERIAL
        )
        identifier, data = self._start(
            data, serial=self.SERIAL, unique_ids=(f"ge_home_{self.MAC}_a",)
        )
        self.assertEqual(self.SERIAL, identifier)
        identifier, _ = self._start(
            data, serial=self.SERIAL, mode=DEVICE_IDENTIFIER_MAC_OR_SERIAL
        )
        self.assertEqual(self.MAC, identifier)

    def test_other_entry_data_is_preserved(self) -> None:
        other = {"mode": DEVICE_IDENTIFIER_SERIAL_OR_MAC, "identifier": "X"}
        _, data = self._start(
            {"refresh_token": "t", CONF_ENTITY_IDENTIFIERS: {"OTHER": other}},
            serial=self.SERIAL,
        )
        self.assertEqual("t", data["refresh_token"])
        self.assertEqual(other, data[CONF_ENTITY_IDENTIFIERS]["OTHER"])
        self.assertIn(self.MAC, data[CONF_ENTITY_IDENTIFIERS])


if __name__ == "__main__":
    unittest.main()
