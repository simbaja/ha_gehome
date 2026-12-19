"""Diagnostics support for the GE Home integration."""

from typing import Any

from gehomesdk import ErdCode, redact_identifier
from homeassistant.components.diagnostics import (
    async_redact_data,  # pyright: ignore[reportUnknownVariableType]
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from .const import CONF_ENTITY_IDENTIFIERS, CONF_REFRESH_TOKEN, DOMAIN
from .devices import ApplianceApi
from .update_coordinator import GeHomeConfigEntry

TO_REDACT = {
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    CONF_ENTITY_IDENTIFIERS,
    "access_token",
    "token",
    "title",
    "unique_id",
}


def _build_appliance_diagnostics(api: ApplianceApi) -> dict[str, Any]:
    """Build a redacted diagnostic payload for a single appliance API."""
    serial = api.try_get_erd_value(ErdCode.SERIAL_NUMBER)
    return {
        "brand": api.brand,
        "model": api.model_number,
        "sw_version": api.sw_version,
        "available": api.available,
        "mac_addr": redact_identifier(api.mac_addr),
        "serial_number": redact_identifier(serial),
        "device_identifier_mode": api.device_identifier_mode,
        "appliance": api.appliance.to_diagnostic_dict(),
        "entities": [
            {
                "entity_id": getattr(entity, "entity_id", None),
                "platform": getattr(entity, "platform", None) and entity.platform.platform_name,
                "disabled_by": getattr(entity, "disabled_by", None),
            }
            for entity in api.entities
        ],
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: GeHomeConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    return {
        "entry": {
            "entry_id": entry.entry_id,
            "version": entry.version,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "coordinator": {
            "connected": coordinator.connected,
            "online": coordinator.online,
            "initialized": coordinator.initialized,
            "retry_count": coordinator.retry_count,
        },
        "appliances": [
            _build_appliance_diagnostics(api)
            for api in coordinator.appliance_apis.values()
        ],
    }


async def async_get_device_diagnostics(
    hass: HomeAssistant, entry: GeHomeConfigEntry, device: DeviceEntry
) -> dict[str, Any]:
    """Return diagnostics for a specific appliance device."""
    coordinator = entry.runtime_data
    mac_addr = next(
        (ident for domain, ident in device.identifiers if domain == DOMAIN),
        None,
    )
    api = coordinator.appliance_apis.get(mac_addr) if mac_addr is not None else None
    if api is None:
        return {
            "device": {
                "name": device.name,
                "manufacturer": device.manufacturer,
                "model": device.model,
                "sw_version": device.sw_version,
                "serial_number": redact_identifier(device.serial_number),
            },
            "appliance": None,
        }

    return _build_appliance_diagnostics(api)
