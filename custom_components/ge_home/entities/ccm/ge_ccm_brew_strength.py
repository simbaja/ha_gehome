import logging
from typing import Any

from gehomesdk import ErdCcmBrewStrength, ErdCode
from homeassistant.const import EntityCategory

from ...protocols import ApplianceApiProtocol
from ..common import GeErdSelect, OptionsConverter
from .ge_ccm_cached_value import GeCcmCachedValue

_LOGGER = logging.getLogger(__name__)

DEFAULT_BREW_STRENGTH = ErdCcmBrewStrength.MEDIUM

class GeCcmBrewStrengthOptionsConverter(OptionsConverter):
    def __init__(self):
        self._default = DEFAULT_BREW_STRENGTH

    @property
    def options(self) -> list[str]:
        return [i.stringify() for i in [ErdCcmBrewStrength.LIGHT, ErdCcmBrewStrength.MEDIUM, ErdCcmBrewStrength.BOLD, ErdCcmBrewStrength.GOLD]]

    def from_option_string(self, value: str) -> Any:
        try:
            return ErdCcmBrewStrength[value.upper()]
        except Exception:
            _LOGGER.warning(f"Could not set brew strength to {value.upper()}")
            return self._default

    def to_option_string(self, value: ErdCcmBrewStrength) -> str | None:
        try:
            return value.stringify()
        except Exception:
            return self._default.stringify()

class GeCcmBrewStrengthSelect(GeErdSelect, GeCcmCachedValue[str]):
    def __init__(self, api: ApplianceApiProtocol):
        GeErdSelect.__init__(self, api = api, erd_code = ErdCode.CCM_BREW_STRENGTH, converter = GeCcmBrewStrengthOptionsConverter(), entity_category=EntityCategory.CONFIG)
        GeCcmCachedValue[str].__init__(self)

    @property
    def brew_strength(self) -> ErdCcmBrewStrength:
        return self._converter.from_option_string(self.current_option or DEFAULT_BREW_STRENGTH.name)

    async def async_select_option(self, option: str) -> None:
        self.set_value(option)
        self.schedule_update_ha_state()

    @property
    def current_option(self) -> str | None: # type: ignore
        return self.get_value(device_value = super().current_option)