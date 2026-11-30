"""GE Home Select Entities"""
from collections.abc import Collection
import logging

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .devices import ApplianceApi
from .entities import GeErdLight, GeOvenLight
from .update_coordinator import GeHomeConfigEntry

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: GeHomeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """GE Home lights."""
    _LOGGER.debug("Adding GE Home lights")
    coordinator = config_entry.runtime_data
    registry = er.async_get(hass)    

    @callback
    def async_devices_discovered(apis: Collection[ApplianceApi]):
        _LOGGER.debug(f"Found {len(apis):d} appliance APIs")
        entities = [
            entity
            for api in apis
            for entity in api.entities
            if isinstance(entity, (GeErdLight, GeOvenLight))
            and entity.erd_code in api.appliance.known_properties
            if not registry.async_is_registered(entity.entity_id)
        ]
        _LOGGER.debug(f"Found {len(entities):d} unregistered lights to register")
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
