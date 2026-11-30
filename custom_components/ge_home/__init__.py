"""The ge_home integration."""

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_REGION, CONF_USERNAME, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.typing import ConfigType
import probatio as vol

from .const import (
    CONF_DEVICE_IDENTIFIER,
    CONF_USE_LEGACY_NAMING,
    DEFAULT_DEVICE_IDENTIFIER_EXISTING,
    DEFAULT_USE_LEGACY_NAMING_EXISTING,
    DOMAIN,
)
from .exceptions import HaAuthError, HaCannotConnect
from .services import async_setup_services
from .update_coordinator import (
    GeHomeConfigEntry as GeHomeConfigEntry,
    GeHomeUpdateCoordinator,
)

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = vol.Schema({DOMAIN: vol.Schema({})}, extra=vol.ALLOW_EXTRA)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the GE Home component and register integration services."""
    async_setup_services(hass)
    return True

async def async_migrate_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Migrate old config entry to the latest schema."""

    old_version: int = config_entry.version
    data: dict[str, Any] = dict(config_entry.data)

    # --- Migrate from version 1 to 2
    if old_version == 1:
        _LOGGER.debug(f"GE Home: Migrating entry {config_entry.entry_id} from v1 to v2")

        # Apply default US region if missing
        data[CONF_REGION] = "US"

        hass.config_entries.async_update_entry(
            config_entry,
            data=data,
            version=2,
        )

        _LOGGER.info(f"GE Home: Migration of entry {config_entry.entry_id} to v2 successful")
        old_version = 2

    # --- Migrate any version 2 to 3
    if old_version == 2:
        _LOGGER.debug(f"GE Home: Migrating entry {config_entry.entry_id} from v{old_version} to v3")

        # Normalize username
        username: str = data[CONF_USERNAME].strip().lower()
        data[CONF_USERNAME] = username

        # Normalize region
        region: str = data[CONF_REGION].strip().upper()
        data[CONF_REGION] = region

        # Determine unique_id
        unique_id: str = (config_entry.unique_id or username).strip().lower()

        # Update entry: data, version, and unique_id in one call
        hass.config_entries.async_update_entry(
            config_entry,
            data=data,
            version=3,
            unique_id=unique_id,
        )

        _LOGGER.info (
            f"GE Home: Migration of entry {config_entry.entry_id} to v3 successful "
            f"(unique_id='{unique_id}')"
        )
        old_version = 3

    # --- Migrate any version 3 to 4
    if old_version == 3:
        _LOGGER.debug(f"GE Home: Migrating entry {config_entry.entry_id} from v{old_version} to v4")

        # Preserve historical serial-first behavior for existing installs by
        # writing the device identifier option explicitly.
        options = dict(config_entry.options)
        options.setdefault(CONF_DEVICE_IDENTIFIER, DEFAULT_DEVICE_IDENTIFIER_EXISTING)

        hass.config_entries.async_update_entry(
            config_entry,
            options=options,
            version=4,
        )

        _LOGGER.info(f"GE Home: Migration of entry {config_entry.entry_id} to v4 successful")
        old_version = 4

    # --- Migrate any version 4 to 5
    if old_version == 4:
        _LOGGER.debug(f"GE Home: Migrating entry {config_entry.entry_id} from v{old_version} to v5")

        # Preserve historical entity-identifier prefix naming for existing
        # installs so upgrades do not alter un-renamed entity display names.
        options = dict(config_entry.options)
        options.setdefault(CONF_USE_LEGACY_NAMING, DEFAULT_USE_LEGACY_NAMING_EXISTING)

        hass.config_entries.async_update_entry(
            config_entry,
            options=options,
            version=5,
        )

        _LOGGER.info(f"GE Home: Migration of entry {config_entry.entry_id} to v5 successful")

    return True

async def async_setup_entry(hass: HomeAssistant, entry: GeHomeConfigEntry) -> bool:
    """Set up ge_home from a config entry."""

    coordinator = GeHomeUpdateCoordinator(hass, entry)
    entry.runtime_data = coordinator

    try:
        if not await coordinator.async_setup():
            return False
    except HaCannotConnect:
        raise ConfigEntryNotReady("Could not connect to SmartHQ")
    except HaAuthError:
        raise ConfigEntryAuthFailed("Could not authenticate to SmartHQ")
    except Exception as exc:
        _LOGGER.exception("Unexpected error during coordinator setup", exc_info=True)
        raise ConfigEntryNotReady from exc
            
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, coordinator.shutdown)

    # Reload the entry when options change (e.g. device identifier mode)
    entry.async_on_unload(entry.add_update_listener(async_update_options))

    _LOGGER.debug("Coordinator setup complete")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GeHomeConfigEntry) -> bool:
    """Unload a config entry."""
    return await entry.runtime_data.async_reset()


async def async_update_options(hass: HomeAssistant, entry: GeHomeConfigEntry) -> None:
    """Update options."""
    await hass.config_entries.async_reload(entry.entry_id)
