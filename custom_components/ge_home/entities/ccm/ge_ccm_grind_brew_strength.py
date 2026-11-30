import logging
from typing import Any, List, Optional

from homeassistant.const import EntityCategory
from gehomesdk import ErdCcmGrindBrewSettings, ErdCcmGrindBrewStrength, ErdCode

from ...protocols import ApplianceApiProtocol
from ..common import GeErdSelect, OptionsConverter
from .ge_ccm_cached_value import GeCcmCachedValue

_LOGGER = logging.getLogger(__name__)

DEFAULT_BREW_STRENGTH = ErdCcmGrindBrewStrength.MEDIUM


class GeCcmGrindBrewStrengthOptionsConverter(OptionsConverter):
    def __init__(self):
        self._default = DEFAULT_BREW_STRENGTH

    @property
    def options(self) -> List[str]:
        return [
            i.stringify()
            for i in [
                ErdCcmGrindBrewStrength.LIGHT,
                ErdCcmGrindBrewStrength.MEDIUM,
                ErdCcmGrindBrewStrength.BOLD,
                ErdCcmGrindBrewStrength.GOLD,
            ]
        ]

    def from_option_string(self, value: str) -> Any:
        try:
            return ErdCcmGrindBrewStrength[value.upper()]
        except KeyError:
            _LOGGER.warning("Could not set brew strength to %s", value.upper())
            return self._default

    def to_option_string(self, value: ErdCcmGrindBrewStrength) -> Optional[str]:
        if value == ErdCcmGrindBrewStrength.UNKNOWN:
            return None
        return value.stringify()


class GeCcmGrindBrewStrengthSelect(GeErdSelect, GeCcmCachedValue[str]):
    def __init__(self, api: ApplianceApiProtocol):
        GeErdSelect.__init__(
            self,
            api=api,
            erd_code=ErdCode.CCM_GRIND_BREW_SETTINGS,
            converter=GeCcmGrindBrewStrengthOptionsConverter(),
            erd_override="Brew Strength",
            entity_category=EntityCategory.CONFIG,
        )
        GeCcmCachedValue[str].__init__(self)

    @property
    def brew_strength(self) -> ErdCcmGrindBrewStrength:
        return self._converter.from_option_string(
            self.current_option or DEFAULT_BREW_STRENGTH.name
        )

    async def async_select_option(self, option: str) -> None:
        self.set_value(option)
        self.schedule_update_ha_state()

    @property
    def current_option(self) -> str | None:  # type: ignore
        settings: ErdCcmGrindBrewSettings | None = self.api.try_get_erd_value(self.erd_code)
        device_value = (
            self._converter.to_option_string(settings.brew_strength)
            if settings is not None
            else None
        )
        return self.get_value(device_value=device_value)

    @property
    def unique_id(self) -> str | None:  # type: ignore
        base = super().unique_id
        return f"{base}_strength" if base else None
