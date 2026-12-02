"""Offline unit tests for GE Home entity services."""

import unittest
from unittest.mock import MagicMock

from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from custom_components.ge_home.const import (
    DOMAIN,
    SERVICE_CLEAR_TIMER,
    SERVICE_SET_INT_VALUE,
    SERVICE_SET_TIMER,
)
from custom_components.ge_home.services import (
    async_set_int_value,
    async_set_timer,
    async_setup_services,
)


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

    def test_async_setup_services_registers_entity_services(self) -> None:
        hass = MagicMock()
        async_setup_services(hass)

        registered = {
            call.args[1]: call.args[3]
            for call in hass.services.async_register.call_args_list
        }
        self.assertEqual(
            set(registered),
            {SERVICE_SET_TIMER, SERVICE_CLEAR_TIMER, SERVICE_SET_INT_VALUE},
        )
        for call in hass.services.async_register.call_args_list:
            self.assertEqual(call.args[0], DOMAIN)
            self.assertTrue(
                cv.is_entity_service_schema(call.args[3])  # pyright: ignore[reportUnknownMemberType]
            )

        self.assertEqual(
            registered[SERVICE_SET_TIMER](
                {"entity_id": "sensor.oven_timer", "duration": "30"}
            )["duration"],
            30,
        )
        self.assertEqual(
            registered[SERVICE_SET_INT_VALUE](
                {"entity_id": "sensor.oven_probe", "value": "165"}
            )["value"],
            165,
        )


if __name__ == "__main__":
    unittest.main()
