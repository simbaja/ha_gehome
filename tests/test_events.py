"""Unit tests for SmartHQ appliance events (event platform and HA event bus)."""

import asyncio
from collections.abc import Iterable
from typing import Any
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from gehomesdk import ErdApplianceType, ErdCode, ErdCodeType
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.restore_state import ExtraStoredData

from custom_components.ge_home.const import (
    EVENT_GE_HOME_COMMAND_RESPONSE,
    EVENT_GE_HOME_NOTIFICATION,
)
from custom_components.ge_home.devices.base import ApplianceApi
from custom_components.ge_home.entities.common.ge_appliance_event import (
    GeApplianceEvent,
    GeApplianceEventStoredData,
    normalize_alert_event_type,
)
from custom_components.ge_home.event import async_setup_entry
from custom_components.ge_home.update_coordinator import GeHomeUpdateCoordinator


def _make_api(
    *,
    mac: str = "AABBCCDDEEFF",
    serial: str = "SER123",
    use_legacy_naming: bool = False,
) -> MagicMock:
    api = MagicMock()
    api.mac_addr = mac
    api.serial_number = serial
    api.entity_identifier = mac
    api.use_legacy_naming = use_legacy_naming
    api.native_entity_name.side_effect = lambda name: name  # pyright: ignore[reportUnknownLambdaType]
    api.available = True
    api.device_info = {"identifiers": {("ge_home", mac)}}
    return api


class _FakeStoredExtraData(ExtraStoredData):
    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data

    def as_dict(self) -> dict[str, Any]:
        return self._data


class TestGeApplianceEvent(unittest.TestCase):
    """Tests for GeApplianceEvent entity behavior."""

    def test_normalize_alert_event_type(self) -> None:
        self.assertEqual(
            normalize_alert_event_type("cloud.smarthq.alert.endofcycle.minutesleft.5"),
            "endofcycle.minutesleft.5",
        )
        self.assertEqual(normalize_alert_event_type("door_open"), "door_open")
        self.assertEqual(normalize_alert_event_type("  custom.alert  "), "custom.alert")

    def test_unique_id_and_name(self) -> None:
        api = _make_api(use_legacy_naming=False)
        entity = GeApplianceEvent(api)
        self.assertEqual(entity.unique_id, "ge_home_AABBCCDDEEFF_event")
        self.assertEqual(entity.name, "Event")
        self.assertTrue(entity.has_entity_name)

        legacy_api = _make_api(use_legacy_naming=True)
        legacy_entity = GeApplianceEvent(legacy_api)
        self.assertEqual(legacy_entity.name, "AABBCCDDEEFF Event")
        self.assertFalse(legacy_entity.has_entity_name)

    def test_dynamic_event_type_learning_and_deduplication(self) -> None:
        api = _make_api()
        entity = GeApplianceEvent(api)
        entity.registry_entry = None

        with (
            patch.object(entity, "async_write_ha_state") as write_mock,
            patch.object(GeApplianceEvent, "added", True),
        ):
            fired = entity.handle_appliance_event(
                "endofcycle.minutesleft.5",
                {"alert_type": "cloud.smarthq.alert.endofcycle.minutesleft.5"},
                event_time="2026-12-25T15:00:00Z",
            )
            self.assertTrue(fired)
            self.assertIn("endofcycle.minutesleft.5", entity.event_types)
            self.assertEqual(
                entity.state_attributes["event_type"], "endofcycle.minutesleft.5"
            )
            write_mock.assert_called_once()

            # Re-delivering the exact same timestamp is deduplicated.
            write_mock.reset_mock()
            duplicate = entity.handle_appliance_event(
                "endofcycle.minutesleft.5",
                {"alert_type": "cloud.smarthq.alert.endofcycle.minutesleft.5"},
                event_time="2026-12-25T15:00:00Z",
            )
            self.assertFalse(duplicate)
            write_mock.assert_not_called()

            # A newer timestamp fires again.
            newer = entity.handle_appliance_event(
                "endofcycle.minutesleft.5",
                {"alert_type": "cloud.smarthq.alert.endofcycle.minutesleft.5"},
                event_time="2026-12-25T15:05:00Z",
            )
            self.assertTrue(newer)
            write_mock.assert_called_once()

    def test_inactive_clear_event_is_ignored(self) -> None:
        api = _make_api()
        entity = GeApplianceEvent(api)

        with (
            patch.object(entity, "async_write_ha_state") as write_mock,
            patch.object(GeApplianceEvent, "added", True),
        ):
            fired = entity.handle_appliance_event(
                "door.open",
                {"alert_type": "cloud.smarthq.alert.door.open"},
                event_time="2026-12-25T15:00:00Z",
                active=False,
            )
            self.assertFalse(fired)
            write_mock.assert_not_called()

    def test_restore_extra_data_persists_last_event_times(self) -> None:
        api = _make_api()
        entity = GeApplianceEvent(api)

        with (
            patch.object(entity, "async_get_last_state", AsyncMock(return_value=None)),
            patch.object(
                entity,
                "async_get_last_extra_data",
                AsyncMock(
                    return_value=_FakeStoredExtraData(
                        {"last_event_times": {"door.open": "2026-12-25T15:00:00+00:00"}}
                    )
                ),
            ),
            patch.object(entity, "async_write_ha_state"),
        ):
            asyncio.run(entity.async_added_to_hass())
            self.assertTrue(entity.added)

            # Restored timestamp suppresses replay of an older/equal alert.
            self.assertFalse(
                entity.handle_appliance_event(
                    "door.open",
                    {"alert_type": "cloud.smarthq.alert.door.open"},
                    event_time="2026-12-25T15:00:00Z",
                )
            )

            stored = entity.extra_restore_state_data
            self.assertIsInstance(stored, GeApplianceEventStoredData)
            self.assertIn("door.open", stored.last_event_times)


class TestEventPlatformAndCoordinator(unittest.TestCase):
    """Tests for event.py platform setup and coordinator event forwarding."""

    def _make_coordinator_with_api(
        self,
    ) -> tuple[GeHomeUpdateCoordinator, ApplianceApi, MagicMock, MagicMock]:
        hass = MagicMock()
        bus = MagicMock()
        hass.bus = bus
        entry = MagicMock()
        entry.entry_id = "entry-1"
        entry.data = {"username": "u", "password": "p", "region": "US"}
        entry.options = {}

        coordinator = GeHomeUpdateCoordinator.__new__(GeHomeUpdateCoordinator)
        coordinator.hass = hass
        coordinator._config_entry = entry  # pyright: ignore[reportPrivateUsage]
        coordinator._appliance_apis = {}  # pyright: ignore[reportPrivateUsage]
        coordinator._init_done = True  # pyright: ignore[reportPrivateUsage]
        coordinator._client = None  # pyright: ignore[reportPrivateUsage]
        coordinator._retry_count = 0  # pyright: ignore[reportPrivateUsage]

        appliance = MagicMock()
        appliance.mac_addr = "AABBCCDDEEFF"
        appliance.initialized = True
        appliance.available = True
        appliance.appliance_type = ErdApplianceType.OVEN
        appliance.known_properties = {ErdCode.SERIAL_NUMBER, ErdCode.MODEL_NUMBER}
        appliance.client.loop = None
        erd_values: dict[ErdCodeType, Any] = {
            ErdCode.SERIAL_NUMBER: "SER123",
            ErdCode.MODEL_NUMBER: "JB735",
        }

        def _get_erd(code: ErdCodeType) -> Any:
            return erd_values[code]

        def _translate_erd(code: ErdCodeType) -> ErdCodeType:
            return code

        appliance.get_erd_value.side_effect = _get_erd
        appliance.translate_erd_code.side_effect = _translate_erd
        appliance.get_erd_code_class.return_value = None

        api = ApplianceApi(coordinator, appliance)
        api.pin_entity_identifier("AABBCCDDEEFF")
        api.build_entities_list()
        coordinator._appliance_apis["AABBCCDDEEFF"] = api  # pyright: ignore[reportPrivateUsage]
        return coordinator, api, appliance, bus

    def test_event_platform_registers_appliance_event_entity(self) -> None:
        coordinator, _api, _appliance, _bus = self._make_coordinator_with_api()
        entry = MagicMock()
        entry.runtime_data = coordinator
        added: list[Entity] = []

        def _add_entities(
            new_entities: Iterable[Entity], update_before_add: bool = False
        ) -> None:
            del update_before_add
            added.extend(new_entities)

        registry = MagicMock()
        registry.async_is_registered.return_value = False
        with patch("custom_components.ge_home.event.er.async_get", return_value=registry):
            asyncio.run(async_setup_entry(coordinator.hass, entry, _add_entities))

        self.assertEqual(len(added), 1)
        self.assertIsInstance(added[0], GeApplianceEvent)

    def test_notification_push_fires_bus_and_triggers_entity(self) -> None:
        coordinator, api, appliance, bus = self._make_coordinator_with_api()
        event_entity = next(e for e in api.entities if isinstance(e, GeApplianceEvent))

        payload = {
            "kind": "publish#alert",
            "item": {
                "applianceId": "AABBCCDDEEFF",
                "alertType": "cloud.smarthq.alert.endofcycle",
                "lastAlertTime": "2026-12-25T16:00:00Z",
                "message": "Cycle complete",
            },
        }
        with (
            patch.object(coordinator, "_get_device_id", return_value="dev-123"),
            patch.object(event_entity, "async_write_ha_state") as write_mock,
            patch.object(GeApplianceEvent, "added", True),
        ):
            asyncio.run(
                coordinator._on_appliance_notification([appliance, payload])  # pyright: ignore[reportPrivateUsage]
            )

            bus.async_fire.assert_called_once()
            bus_event, bus_data = bus.async_fire.call_args.args
            self.assertEqual(bus_event, EVENT_GE_HOME_NOTIFICATION)
            self.assertEqual(bus_data["device_id"], "dev-123")
            self.assertEqual(bus_data["mac_addr"], "AABBCCDDEEFF")
            self.assertEqual(bus_data["appliance_type"], "OVEN")
            self.assertEqual(bus_data["event_type"], "endofcycle")
            self.assertTrue(bus_data["active"])
            self.assertEqual(bus_data["message"], "Cycle complete")

            self.assertEqual(event_entity.state_attributes["event_type"], "endofcycle")
            write_mock.assert_called_once()

    def test_notification_history_items_dispatch_each_entry(self) -> None:
        coordinator, api, appliance, bus = self._make_coordinator_with_api()
        event_entity = next(e for e in api.entities if isinstance(e, GeApplianceEvent))

        history_body = {
            "kind": "appliance#messageList",
            "applianceId": "AABBCCDDEEFF",
            "items": [
                {
                    "type": "cloud.smarthq.alert.door.open",
                    "timestamp": "2026-12-25T16:00:00Z",
                    "message": "Door left open",
                },
                {
                    "type": "cloud.smarthq.alert.door.open",
                    "timestamp": "2026-12-25T16:00:00Z",
                    "message": "Door left open",
                },
            ],
        }
        with (
            patch.object(coordinator, "_get_device_id", return_value="dev-123"),
            patch.object(event_entity, "async_write_ha_state") as write_mock,
            patch.object(GeApplianceEvent, "added", True),
        ):
            asyncio.run(
                coordinator._on_appliance_notification([appliance, history_body])  # pyright: ignore[reportPrivateUsage]
            )

            # Bus receives both raw items; EventEntity deduplicates the identical timestamp.
            self.assertEqual(bus.async_fire.call_count, 2)
            self.assertEqual(write_mock.call_count, 1)

    def test_command_response_fires_bus_and_triggers_entity(self) -> None:
        coordinator, api, appliance, bus = self._make_coordinator_with_api()
        event_entity = next(e for e in api.entities if isinstance(e, GeApplianceEvent))

        with (
            patch.object(coordinator, "_get_device_id", return_value="dev-123"),
            patch.object(event_entity, "async_write_ha_state"),
            patch.object(GeApplianceEvent, "added", True),
        ):
            asyncio.run(
                coordinator._on_command_response(  # pyright: ignore[reportPrivateUsage]
                    [appliance, "start", {"result": "ok"}]
                )
            )

            bus.async_fire.assert_called_once()
            bus_event, bus_data = bus.async_fire.call_args.args
            self.assertEqual(bus_event, EVENT_GE_HOME_COMMAND_RESPONSE)
            self.assertEqual(bus_data["command"], "start")
            self.assertEqual(bus_data["data"], {"result": "ok"})
            self.assertEqual(
                event_entity.state_attributes["event_type"], "command_response"
            )


if __name__ == "__main__":
    unittest.main()
