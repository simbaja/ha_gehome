"""Offline unit tests for GE Home entity services."""

import unittest
from unittest.mock import MagicMock

from homeassistant.exceptions import ServiceValidationError

from custom_components.ge_home.services import async_set_int_value, async_set_timer


class TestServices(unittest.IsolatedAsyncioTestCase):
    """Tests for GE Home service call validation."""

    async def test_services_reject_unsupported_entities(self) -> None:
        bad_entity = MagicMock(spec=[])
        call = MagicMock()
        call.data = {"duration": 5, "value": 10}

        with self.assertRaises(ServiceValidationError):
            await async_set_timer(bad_entity, call)
        with self.assertRaises(ServiceValidationError):
            await async_set_int_value(bad_entity, call)


if __name__ == "__main__":
    unittest.main()
