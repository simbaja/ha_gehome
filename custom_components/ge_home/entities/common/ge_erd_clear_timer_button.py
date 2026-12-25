"""Button entity for clearing GE Home timer ERDs."""

from datetime import timedelta

from gehomesdk import ErdCodeType
from homeassistant.const import EntityCategory
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from .ge_erd_button import GeErdButton


class GeErdClearTimerButton(GeErdButton):
    """Button entity that clears a writable timer ERD by setting it to zero."""

    def __init__(
        self,
        api: ApplianceApiProtocol,
        erd_code: ErdCodeType,
        erd_override: str | None = None,
        entity_category: EntityCategory | None = None,
    ) -> None:
        super().__init__(
            api,
            erd_code,
            erd_override=erd_override,
            entity_category=entity_category,
        )
        self._icon_override = "mdi:timer-off-outline"

    @cached_property
    def unique_id(self) -> str | None:
        return f"{super().unique_id}_clear"

    @cached_property
    def name(self) -> str | None:
        return f"{super().name} Clear"

    async def async_press(self) -> None:
        """Clear the timer by writing a zero duration."""
        await self._async_set_erd_value(self.erd_code, timedelta(seconds=0))
