"""Offline unit tests for GE Home integration setup and config entry migrations."""

import unittest
from unittest.mock import MagicMock

from custom_components.ge_home import async_migrate_entry
from custom_components.ge_home.const import CONF_USE_LEGACY_NAMING


class TestMigrationV4ToV5(unittest.IsolatedAsyncioTestCase):
    """Tests for v4 -> v5 config entry migration."""

    async def test_migrate_v4_to_v5_defaults_legacy_naming_true(self) -> None:
        hass = MagicMock()
        hass.config_entries = MagicMock()
        hass.config_entries.async_update_entry = MagicMock()

        entry = MagicMock()
        entry.entry_id = "entry_1"
        entry.version = 4
        entry.data = {"username": "user@example.com", "region": "US"}
        entry.options = {}

        result = await async_migrate_entry(hass, entry)

        self.assertTrue(result)
        hass.config_entries.async_update_entry.assert_called_once_with(
            entry,
            options={CONF_USE_LEGACY_NAMING: True},
            version=5,
        )


if __name__ == "__main__":
    unittest.main()
