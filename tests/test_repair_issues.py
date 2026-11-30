"""Offline unit tests for Gold repair-issues lifecycle."""

import unittest
from unittest.mock import MagicMock, patch

from custom_components.ge_home.const import DOMAIN
from custom_components.ge_home.update_coordinator import GeHomeUpdateCoordinator


class TestRepairIssues(unittest.TestCase):
    """Tests for creating and clearing repair issues on coordinator."""

    def test_create_and_clear_repair_issues(self) -> None:
        coordinator = GeHomeUpdateCoordinator.__new__(GeHomeUpdateCoordinator)
        coordinator.hass = MagicMock()
        coordinator._username = "user@example.com"  # pyright: ignore[reportPrivateUsage]
        coordinator._config_entry = MagicMock()  # pyright: ignore[reportPrivateUsage]
        coordinator._config_entry.entry_id = "entry_1"  # pyright: ignore[reportPrivateUsage]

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


if __name__ == "__main__":
    unittest.main()
