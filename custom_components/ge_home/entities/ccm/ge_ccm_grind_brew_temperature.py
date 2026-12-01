from gehomesdk import ErdCcmGrindBrewSettings, ErdCode
from homeassistant.components.number import NumberMode
from homeassistant.const import EntityCategory, UnitOfTemperature
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from ..common import GeErdNumber
from .ge_ccm_cached_value import GeCcmCachedValue

MIN_TEMP = 185
MAX_TEMP = 205


class GeCcmGrindBrewTemperatureNumber(GeErdNumber, GeCcmCachedValue[float]):
    def __init__(self, api: ApplianceApiProtocol):
        GeErdNumber.__init__(
            self,
            api=api,
            erd_code=ErdCode.CCM_GRIND_BREW_SETTINGS,
            erd_override="Brew Temperature",
            min_value=MIN_TEMP,
            max_value=MAX_TEMP,
            step_value=5,
            mode=NumberMode.SLIDER,
            uom_override=UnitOfTemperature.FAHRENHEIT,
            entity_category=EntityCategory.CONFIG,
        )
        GeCcmCachedValue[float].__init__(self)

    async def async_set_native_value(self, value: float) -> None:
        self.set_value(value)
        self.schedule_update_ha_state()

    @property
    def native_value(self) -> int:
        settings: ErdCcmGrindBrewSettings | None = self.api.try_get_erd_value(self.erd_code)
        device_value = settings.brew_temperature if settings is not None else None
        return int(self.get_value(device_value=device_value) or self.min_value)

    @cached_property
    def unique_id(self) -> str | None:
        base = super().unique_id
        return f"{base}_temperature" if base else None
