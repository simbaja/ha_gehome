"""Offline unit tests for legacy vs. native entity naming and v4->v5 migration."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdCode

from custom_components.ge_home import async_migrate_entry
from custom_components.ge_home.const import CONF_USE_LEGACY_NAMING
from custom_components.ge_home.entities.common.ge_erd_entity import GeErdEntity
from custom_components.ge_home.entities.common.ge_erd_property_sensor import (
    GeErdPropertySensor,
)


def _make_mock_api(*, use_legacy_naming: bool, identifier: str = "SN12345") -> MagicMock:
    """Create a minimal mocked ApplianceApiProtocol for entity naming tests."""
    api = MagicMock()
    api.entity_identifier = identifier
    api.use_legacy_naming = use_legacy_naming
    api.appliance.translate_erd_code.return_value = "COOKTOP_STATUS"
    return api


class TestEntityNaming(unittest.TestCase):
    """Tests for GeEntity has_entity_name and name formatting."""

    def test_legacy_naming_true_uses_identifier_prefix(self) -> None:
        api = _make_mock_api(use_legacy_naming=True)
        entity = GeErdEntity(api, ErdCode.COOKTOP_STATUS)
        prop_sensor = GeErdPropertySensor(
            api, ErdCode.COOKTOP_STATUS, "burners"
        )

        self.assertFalse(entity.has_entity_name)
        self.assertEqual("SN12345 Cooktop Status", entity.name)
        self.assertEqual("SN12345 Cooktop Status Burners", prop_sensor.name)

    def test_legacy_naming_false_uses_has_entity_name(self) -> None:
        api = _make_mock_api(use_legacy_naming=False)
        entity = GeErdEntity(api, ErdCode.COOKTOP_STATUS)
        prop_sensor = GeErdPropertySensor(
            api, ErdCode.COOKTOP_STATUS, "burners"
        )

        self.assertTrue(entity.has_entity_name)
        self.assertEqual("Cooktop Status", entity.name)
        self.assertEqual("Cooktop Status Burners", prop_sensor.name)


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
