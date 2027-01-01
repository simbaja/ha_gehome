"""Protocol definitions for appliance API interfaces."""

from typing import Any, Protocol, runtime_checkable

from gehomesdk import ErdCodeType, GeAppliance
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.entity import Entity
from propcache.api import cached_property

from .coordinator import GeCoordinatorProtocol


class ApplianceApiProtocol(Protocol):
    """Protocol describing the device API interface consumed by HA entities."""

    coordinator: GeCoordinatorProtocol

    @property
    def hass(self) -> HomeAssistant:
        """Return the Home Assistant instance."""
        ...

    @property
    def appliance(self) -> GeAppliance:
        """Return the underlying SDK appliance."""
        ...

    @property
    def available(self) -> bool:
        """Return True if the appliance and coordinator are available."""
        ...

    @cached_property
    def serial_number(self) -> str:
        """Return the appliance serial number."""
        ...

    @cached_property
    def mac_addr(self) -> str:
        """Return the appliance MAC address."""
        ...

    @cached_property
    def serial_or_mac(self) -> str:
        """Return the serial number, falling back to MAC address."""
        ...

    @property
    def entity_identifier(self) -> str:
        """Return the configured identifier for entity unique_ids and names."""
        ...

    @property
    def use_legacy_naming(self) -> bool:
        """Return True if entity names should include the legacy device identifier prefix."""
        ...

    @property
    def is_fisher_paykel(self) -> bool:
        """Return True if this appliance is Fisher & Paykel branded."""
        ...

    @property
    def device_info(self) -> DeviceInfo:
        """Return Home Assistant DeviceInfo metadata."""
        ...

    def native_entity_name(self, name: str) -> str | None:
        """Return an entity's native name, or None to use the device's name alone."""
        ...

    def entity_device_info(self, entity: Entity) -> DeviceInfo | ChildDeviceInfo:
        """Return the device, or child device, an entity belongs to."""
        ...

    def try_get_erd_value(self, code: ErdCodeType) -> Any:
        """Return the decoded ERD value or None if unavailable."""
        ...

    def has_erd_code(self, code: ErdCodeType) -> bool:
        """Return True if the ERD code has a cached value."""
        ...

    async def async_set_erd_value(self, erd_code: ErdCodeType, value: Any) -> None:
        """Send a new ERD value to the appliance, raising HA exceptions on failure."""
        ...


@runtime_checkable
class CoffeeMakerApiProtocol(ApplianceApiProtocol, Protocol):
    """Protocol for coffee maker APIs supporting remote brew start."""

    async def start_brewing(self) -> None:
        """Start brewing on the coffee maker."""
        ...
