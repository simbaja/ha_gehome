from datetime import timedelta
from typing import Any, cast

from gehomesdk import ErdCodeType, GeAppliance
from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.entity import Entity
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol


class GeEntity:
    """Base class for all GE Entities"""
    should_poll = False

    def __init__(self, api: ApplianceApiProtocol):
        self._api = api
        self._added = False

    @cached_property
    def unique_id(self) -> str | None:
        raise NotImplementedError

    @property
    def api(self) -> ApplianceApiProtocol:
        return self._api

    @cached_property
    def device_info(self) -> DeviceInfo | ChildDeviceInfo | None:
        # Every GE entity is combined with a Home Assistant entity class
        return self.api.entity_device_info(cast(Entity, self))

    @property
    def serial_number(self):
        return self.api.serial_number

    @property
    def available(self) -> bool:
        return self.api.available

    @property
    def appliance(self) -> GeAppliance:
        return self.api.appliance

    @property
    def mac_addr(self) -> str:
        return self.api.mac_addr

    @property
    def serial_or_mac(self) -> str:
        return self.api.serial_or_mac

    @property
    def entity_identifier(self) -> str:
        return self.api.entity_identifier

    @cached_property
    def has_entity_name(self) -> bool:
        """Return True when using HA native device-relative entity naming."""
        return not self.api.use_legacy_naming

    @cached_property
    def name(self) -> str | None:
        raise NotImplementedError

    def _format_name(self, short_name: str) -> str | None:
        """Format an entity name according to the configured naming mode."""
        if self.api.use_legacy_naming:
            return f"{self.entity_identifier} {short_name}"
        return self.api.native_entity_name(short_name)

    @property
    def icon(self) -> str | None:
        return self._get_icon()

    @cached_property
    def device_class(self) -> str | None:
        return self._get_device_class()    

    @property
    def added(self) -> bool:
        return self._added

    async def async_added_to_hass(self) -> None:
        """Run when entity about to be added to hass."""
        self._added = True

    async def async_will_remove_from_hass(self) -> None:
        """Run when entity will be removed from hass."""
        self._added = False

    async def _async_set_erd_value(self, erd_code: ErdCodeType, value: Any) -> None:
        """Send an ERD update through the appliance API with HA exception translation."""
        await self.api.async_set_erd_value(erd_code, value)

    def _stringify(self, value: object, **kwargs: Any) -> str | None:
        if isinstance(value, timedelta):
            return str(value)[:-3] if value else ""
        if value is None:
            return None
        return self.appliance.stringify_erd_value(value, **kwargs)

    def _boolify(self, value: Any) -> bool | None:
        return self.appliance.boolify_erd_value(value)

    def _get_icon(self) -> str | None:
        return None

    def _get_device_class(self) -> str | None:
        return None
