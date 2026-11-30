"""Protocol definitions for coordinator interfaces."""

from typing import Protocol

from homeassistant.core import HomeAssistant


class GeCoordinatorProtocol(Protocol):
    """Protocol describing the coordinator interface used by device APIs and entities."""

    @property
    def hass(self) -> HomeAssistant:
        """Return the Home Assistant instance."""
        ...

    @property
    def online(self) -> bool:
        """Return True if the SmartHQ client is online."""
        ...

    @property
    def device_identifier_mode(self) -> str:
        """Return the configured device identifier mode."""
        ...

    @property
    def preferred_oven_mode(self) -> str | None:
        """Return the configured preferred oven cooking mode, if any."""
        ...

    @property
    def use_legacy_naming(self) -> bool:
        """Return True if entity names should include the legacy device identifier prefix."""
        ...
