"""GE Home Valve Entities."""

from collections.abc import Collection
import logging

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .devices import ApplianceApi
from .entities import GeWaterSoftenerValve
from .update_coordinator import GeHomeConfigEntry

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: GeHomeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up GE Home valve entities."""
    _LOGGER.debug("Adding GE Valve Entities")
    coordinator = config_entry.runtime_data
    registry = er.async_get(hass)

    @callback
    def async_devices_discovered(apis: Collection[ApplianceApi]) -> None:
        _LOGGER.debug("Found %d appliance APIs", len(apis))
        entities = [
            entity
            for api in apis
            for entity in api.entities
            if isinstance(entity, GeWaterSoftenerValve)
            and entity.erd_code in api.appliance.known_properties
            if not registry.async_is_registered(entity.entity_id)
        ]
        _LOGGER.debug("Found %d unregistered valves to register", len(entities))
        async_add_entities(entities)

    if coordinator.initialized:
        async_devices_discovered(coordinator.appliance_apis.values())
    else:
        coordinator.add_signal_remove_callback(
            async_dispatcher_connect(
                hass, coordinator.signal_ready, async_devices_discovered
            )
        )
