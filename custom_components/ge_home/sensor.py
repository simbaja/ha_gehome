"""GE Home Sensor Entities"""
import logging
import probatio as vol
from collections.abc import Collection
from datetime import timedelta

from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers import entity_platform
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    SERVICE_SET_TIMER,
    SERVICE_CLEAR_TIMER,
    SERVICE_SET_INT_VALUE,
)
from .entities import GeErdSensor, GeErdTimerSensor
from .devices import ApplianceApi
from .update_coordinator import GeHomeConfigEntry

ATTR_DURATION = "duration"
ATTR_VALUE = "value"

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: GeHomeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """GE Home Sensors."""
    _LOGGER.debug('Adding GE Home sensors')
    coordinator = config_entry.runtime_data
    registry = er.async_get(hass)

    # Get the platform
    platform = entity_platform.async_get_current_platform()

    @callback
    def async_devices_discovered(apis: Collection[ApplianceApi]):
        _LOGGER.debug(f'Found {len(apis):d} appliance APIs')
        entities = [
            entity
            for api in apis
            for entity in api.entities
            if isinstance(entity, GeErdSensor) and entity.erd_code in api.appliance.known_properties
            if not registry.async_is_registered(entity.entity_id)
        ]
        _LOGGER.debug(f'Found {len(entities):d} unregistered sensors to register')
        async_add_entities(entities)

    #if we're already initialized at this point, call device
    #discovery directly, otherwise add a callback based on the
    #ready signal
    if coordinator.initialized:
        async_devices_discovered(coordinator.appliance_apis.values())
    else:
        # add the ready signal and register the remove callback
        coordinator.add_signal_remove_callback(
            async_dispatcher_connect(hass, coordinator.signal_ready, async_devices_discovered))
    
    # register set_timer entity service
    # HA's VolSchemaType annotation includes unparametrized probatio.All[Unknown]
    platform.async_register_entity_service(  # pyright: ignore[reportUnknownMemberType]
        SERVICE_SET_TIMER,
        vol.Schema(
            {
                vol.Required(ATTR_DURATION): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=360)
                )
            }
        ),
        set_timer,
    )

    # register clear_timer entity service
    platform.async_register_entity_service(  # pyright: ignore[reportUnknownMemberType]
        SERVICE_CLEAR_TIMER, {}, "clear_timer"
    )

    # register set_value entity service
    platform.async_register_entity_service(  # pyright: ignore[reportUnknownMemberType]
        SERVICE_SET_INT_VALUE,
        vol.Schema(
            {
                vol.Required(ATTR_VALUE): vol.All(
                    vol.Coerce(int), vol.Range(min=0)
                )
            }
        ),
        set_int_value,
    )


async def set_timer(entity: GeErdTimerSensor, service_call: ServiceCall) -> None:
    ts = timedelta(minutes=int(service_call.data["duration"]))
    await entity.set_timer(ts)


async def set_int_value(entity: GeErdSensor, service_call: ServiceCall) -> None:
    await entity.set_value(int(service_call.data["value"]))