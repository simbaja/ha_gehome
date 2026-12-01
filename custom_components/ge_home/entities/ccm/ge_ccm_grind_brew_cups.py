from gehomesdk import ErdCcmGrindBrewSettings, ErdCode
from homeassistant.components.number import NumberMode
from homeassistant.const import EntityCategory
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from ..common import GeErdNumber
from .ge_ccm_cached_value import GeCcmCachedValue

MIN_CUPS = 4
MAX_CUPS = 10


class GeCcmGrindBrewCupsNumber(GeErdNumber, GeCcmCachedValue[float]):
    def __init__(self, api: ApplianceApiProtocol):
        GeErdNumber.__init__(
            self,
            api=api,
            erd_code=ErdCode.CCM_GRIND_BREW_SETTINGS,
            erd_override="Brew Cups",
            min_value=MIN_CUPS,
            max_value=MAX_CUPS,
            mode=NumberMode.BOX,
            entity_category=EntityCategory.CONFIG,
        )
        GeCcmCachedValue[float].__init__(self)

    async def async_set_native_value(self, value: float) -> None:
        self.set_value(value)
        self.schedule_update_ha_state()

    @property
    def native_value(self) -> int:
        settings: ErdCcmGrindBrewSettings | None = self.api.try_get_erd_value(self.erd_code)
        device_value = settings.number_of_cups if settings is not None else None
        return int(self.get_value(device_value=device_value) or 0.0)

    @cached_property
    def unique_id(self) -> str | None:
        base = super().unique_id
        return f"{base}_cups" if base else None
