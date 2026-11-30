"""GE Home Switch Entities"""
from collections.abc import Collection
import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .devices import ApplianceApi
from .entities import GeErdSwitch
from .update_coordinator import GeHomeConfigEntry

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: GeHomeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """GE Home Switches."""
    _LOGGER.debug('Adding GE Home switches')
    coordinator = config_entry.runtime_data
    registry = er.async_get(hass)

    @callback
    def async_devices_discovered(apis: Collection[ApplianceApi]):
        """Add new switch entities from the device API."""
        _LOGGER.debug(f'Found {len(apis):d} appliance APIs')
        
        new_entities: list[SwitchEntity] = []
        for api in apis:
            for entity in api.entities:
                # Skip if the entity is already registered
                if registry.async_is_registered(entity.entity_id):
                    continue

                # Check if it's a switch entity we should add
                if isinstance(entity, SwitchEntity):
                    # Special handling for GeErdSwitch: it requires the erd_code to be in the property cache
                    if isinstance(entity, GeErdSwitch):
                        if entity.erd_code in api.appliance.known_properties:
                            new_entities.append(entity)
                    else:
                        # For other switche types add them directly
                        new_entities.append(entity)

        _LOGGER.debug(f'Found {len(new_entities):d} unregistered switches to register')
        async_add_entities(new_entities)

    # If we're already initialized at this point, call device
    # discovery directly, otherwise add a callback based on the
    # ready signal
    if coordinator.initialized:
        async_devices_discovered(coordinator.appliance_apis.values())
    else:
        # Add the ready signal and register the remove callback
        coordinator.add_signal_remove_callback(
            async_dispatcher_connect(hass, coordinator.signal_ready, async_devices_discovered))