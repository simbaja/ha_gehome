from gehomesdk import ErdCodeType
from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from .ge_erd_entity import GeErdEntity


class GeErdButton(GeErdEntity, ButtonEntity):
    """GE Entity for buttons"""
        
    def __init__(self, api: ApplianceApiProtocol, erd_code: ErdCodeType, erd_override: str | None = None, entity_category: EntityCategory | None = None):
        super().__init__(api, erd_code, erd_override=erd_override, entity_category=entity_category)

    @property
    def icon(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().icon

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().available
        
    @cached_property
    def device_class(self) -> ButtonDeviceClass | None:
        # Use GeEntity’s logic, but adapt to HA’s ButtonDeviceClass expectations
        dc = super(GeErdEntity, self).device_class  # call GeEntity version

        if isinstance(dc, str):
            try:
                return ButtonDeviceClass(dc)
            except ValueError:
                return None

        return dc

    async def async_press(self) -> None:
        """Handle the button press."""
        await self._async_set_erd_value(self.erd_code, True)
