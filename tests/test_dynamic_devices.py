"""Offline unit tests for Gold dynamic-devices handling."""

import unittest
from unittest.mock import MagicMock, patch

from gehomesdk import ErdApplianceType

from custom_components.ge_home.update_coordinator import GeHomeUpdateCoordinator


def _make_coordinator() -> GeHomeUpdateCoordinator:
    coordinator = GeHomeUpdateCoordinator.__new__(GeHomeUpdateCoordinator)
    coordinator.hass = MagicMock()
    coordinator._config_entry = MagicMock()  # pyright: ignore[reportPrivateUsage]
    coordinator._appliance_apis = {}  # pyright: ignore[reportPrivateUsage]
    coordinator._init_done = True  # pyright: ignore[reportPrivateUsage]
    coordinator._got_roster = True  # pyright: ignore[reportPrivateUsage]
    coordinator._all_initial_updates_received = MagicMock()  # pyright: ignore[reportPrivateUsage]
    coordinator._updater_task = MagicMock()  # pyright: ignore[reportPrivateUsage]
    coordinator._updater_task.done.return_value = False  # pyright: ignore[reportPrivateUsage]
    coordinator.last_update_success = True
    return coordinator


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


if __name__ == "__main__":
    unittest.main()
