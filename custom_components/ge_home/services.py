"""Service registration for the GE Home integration."""

from datetime import timedelta

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError

# HA's VolSchemaType annotation includes unparametrized probatio.All[Unknown]
from homeassistant.helpers.service import (
    async_register_platform_entity_service,  # pyright: ignore[reportUnknownVariableType]
)
import probatio as vol

from .const import (
    DOMAIN,
    SERVICE_CLEAR_TIMER,
    SERVICE_SET_INT_VALUE,
    SERVICE_SET_TIMER,
)
from .protocols import IntValueEntityProtocol, TimerEntityProtocol

ATTR_DURATION = "duration"
ATTR_VALUE = "value"


async def async_set_timer(entity: TimerEntityProtocol, service_call: ServiceCall) -> None:
    """Set a timer duration on a GE timer sensor entity."""
    if not hasattr(entity, "set_timer"):
        raise ServiceValidationError(f"Entity {entity} does not support setting a timer")
    ts = timedelta(minutes=int(service_call.data[ATTR_DURATION]))
    await entity.set_timer(ts)


async def async_set_int_value(entity: IntValueEntityProtocol, service_call: ServiceCall) -> None:
    """Set an integer value on a GE sensor entity."""
    if not hasattr(entity, "set_value"):
        raise ServiceValidationError(f"Entity {entity} does not support setting an integer value")
    await entity.set_value(int(service_call.data[ATTR_VALUE]))


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register GE Home entity services."""
    async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_SET_TIMER,
        entity_domain=Platform.SENSOR,
        schema=vol.Schema(
            {
                vol.Required(ATTR_DURATION): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=360)
                )
            }
        ),
        func=async_set_timer,
    )

    async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_CLEAR_TIMER,
        entity_domain=Platform.SENSOR,
        schema={},
        func="clear_timer",
    )

    async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_SET_INT_VALUE,
        entity_domain=Platform.SENSOR,
        schema=vol.Schema(
            {
                vol.Required(ATTR_VALUE): vol.All(
                    vol.Coerce(int), vol.Range(min=0)
                )
            }
        ),
        func=async_set_int_value,
    )
