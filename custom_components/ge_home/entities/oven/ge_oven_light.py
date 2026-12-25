"""GE Home oven light entity."""

from typing import Any

from gehomesdk import (
    ErdCode,
    ErdCodeType,
    ErdOvenLightLevel,
    ErdOvenLightLevelAvailability,
)
from homeassistant.components.light import ATTR_BRIGHTNESS
from homeassistant.components.light.const import ColorMode
from propcache.api import cached_property

from ...const import DOMAIN
from ...protocols import ApplianceApiProtocol
from ..common import GeErdLight


class GeOvenLight(GeErdLight):
    """Light entity for a GE oven cavity (on/off or dimmable)."""

    def __init__(
        self,
        api: ApplianceApiProtocol,
        erd_code: ErdCodeType,
        erd_override: str | None = None,
    ) -> None:
        erd_name = erd_code.name if isinstance(erd_code, ErdCode) else erd_code
        availability: ErdOvenLightLevelAvailability | None = None
        try:
            availability_code = ErdCode[f"{erd_name}_AVAILABILITY"]
            availability = api.try_get_erd_value(availability_code)
        except KeyError:
            availability = None

        self._dim_available = bool(availability and availability.dim_available)
        color_mode = (
            ColorMode.BRIGHTNESS if self._dim_available else ColorMode.ONOFF
        )
        super().__init__(
            api,
            erd_code,
            erd_override=erd_override,
            color_mode=color_mode,
        )

    @cached_property
    def unique_id(self) -> str:
        return f"{DOMAIN}_{self.entity_identifier}_{self.erd_string.lower()}"

    @property
    def brightness(self) -> int | None:
        if not self._dim_available:
            return None
        value = self.appliance.get_erd_value(self.erd_code)
        if value == ErdOvenLightLevel.HIGH:
            return 255
        if value == ErdOvenLightLevel.DIM:
            return 128
        return 0

    @property
    def is_on(self) -> bool:
        value = self.appliance.get_erd_value(self.erd_code)
        return value not in (ErdOvenLightLevel.OFF, ErdOvenLightLevel.NOT_AVAILABLE)

    async def async_turn_on(self, **kwargs: Any) -> None:
        if self._dim_available and ATTR_BRIGHTNESS in kwargs:
            brightness = int(kwargs[ATTR_BRIGHTNESS])
            if brightness <= 0:
                await self._async_set_erd_value(self.erd_code, ErdOvenLightLevel.OFF)
                return
            level = (
                ErdOvenLightLevel.DIM
                if brightness <= 128
                else ErdOvenLightLevel.HIGH
            )
            await self._async_set_erd_value(self.erd_code, level)
            return
        await self._async_set_erd_value(self.erd_code, ErdOvenLightLevel.HIGH)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set_erd_value(self.erd_code, ErdOvenLightLevel.OFF)
