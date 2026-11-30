from datetime import timedelta
from propcache.api import cached_property
from typing import Optional, Any

from homeassistant.helpers.device_registry import DeviceInfo

from gehomesdk import GeAppliance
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
    def device_info(self) -> DeviceInfo | None:
        return self.api.device_info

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
    def name(self) -> Optional[str]:
        raise NotImplementedError

    @property
    def icon(self) ->str | None: # type: ignore
        return self._get_icon()

    @cached_property
    def device_class(self) -> Optional[str]:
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

    def _stringify(self, value: object, **kwargs: Any) -> Optional[str]:
        if isinstance(value, timedelta):
            return str(value)[:-3] if value else ""
        if value is None:
            return None
        return self.appliance.stringify_erd_value(value, **kwargs)

    def _boolify(self, value: Any) -> Optional[bool]:
        return self.appliance.boolify_erd_value(value)

    def _get_icon(self) -> Optional[str]:
        return None

    def _get_device_class(self) -> Optional[str]:
        return None
