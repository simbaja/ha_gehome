import logging

from gehomesdk import ErdCodeType
from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import ServiceValidationError
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from .ge_erd_entity import GeErdEntity
from .options_converter import OptionsConverter

_LOGGER = logging.getLogger(__name__)
  
class GeErdSelect(GeErdEntity, SelectEntity):
    """ERD-based selector entity"""

    def __init__(
            self, 
            api: ApplianceApiProtocol, 
            erd_code: ErdCodeType, 
            converter: OptionsConverter, 
            erd_override: str | None = None, 
            icon_override: str | None = None,
            control_erd_code: ErdCodeType | None = None,
            entity_category: EntityCategory | None = None,
            entity_registry_enabled_default: bool = True,
        ):
        super().__init__(
            api,
            erd_code,
            erd_override=erd_override,
            icon_override=icon_override,
            entity_category=entity_category,
            entity_registry_enabled_default=entity_registry_enabled_default,
        )
        self._converter = converter
        self._control_erd_code = control_erd_code

    @property
    def icon(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().icon

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().available

    @property
    def current_option(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return self._converter.to_option_string(self.appliance.get_erd_value(self.erd_code))

    @cached_property
    def options(self) -> list[str]:
        "Return a list of options"
        return self._converter.options
    
    async def async_select_option(self, option: str) -> None:
        """Change the selected option."""
        _LOGGER.debug(f"Setting select from {self.current_option} to {option}")
        if option not in self.options:
            raise ServiceValidationError(f"Invalid option {option!r} for {self.name}")
        if option != self.current_option:
            await self._async_set_erd_value(self._writeable_erd_code, self._converter.from_option_string(option))

    @property
    def _writeable_erd_code(self) -> ErdCodeType:
        if self._control_erd_code:
            return self._control_erd_code
        
        return self.erd_code