"""GE Home Opal / Under-Counter Ice Maker light entity."""

from typing import Any

from gehomesdk import ErdCodeType, ErdOimLightLevel
from homeassistant.components.light import ATTR_BRIGHTNESS
from homeassistant.components.light.const import ColorMode
from propcache.api import cached_property

from ...const import DOMAIN
from ...protocols import ApplianceApiProtocol
from ..common import GeErdLight


class GeOimLight(GeErdLight):
    """Dimmable light entity for Opal and Under-Counter Ice Makers."""

    def __init__(self, api: ApplianceApiProtocol, erd_code: ErdCodeType) -> None:
        super().__init__(api, erd_code, color_mode=ColorMode.BRIGHTNESS)

    @cached_property
    def name(self) -> str | None:
        return self._format_name("Light")

    @cached_property
    def unique_id(self) -> str:
        return f"{DOMAIN}_{self.entity_identifier}_oim_light"

    @property
    def brightness(self) -> int:
        value = self.appliance.get_erd_value(self.erd_code)
        if value == ErdOimLightLevel.ON:
            return 255
        if value == ErdOimLightLevel.DIM:
            return 128
        return 0

    @property
    def is_on(self) -> bool:
        value = self.appliance.get_erd_value(self.erd_code)
        return value in (ErdOimLightLevel.ON, ErdOimLightLevel.DIM)

    async def async_turn_on(self, **kwargs: Any) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        if brightness is not None:
            level_int = int(brightness)
            if level_int <= 0:
                await self._async_set_erd_value(self.erd_code, ErdOimLightLevel.OFF)
                return
            level = (
                ErdOimLightLevel.DIM if level_int <= 128 else ErdOimLightLevel.ON
            )
            await self._async_set_erd_value(self.erd_code, level)
            return
        await self._async_set_erd_value(self.erd_code, ErdOimLightLevel.ON)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set_erd_value(self.erd_code, ErdOimLightLevel.OFF)
