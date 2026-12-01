from gehomesdk import ErdCode
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol, CoffeeMakerApiProtocol
from ..common import GeErdButton


class GeCcmGrindBrewStartButton(GeErdButton):
    def __init__(self, api: ApplianceApiProtocol):
        super().__init__(api, erd_code=ErdCode.CCM_GRIND_BREW_SETTINGS, erd_override="Start Brewing")

    async def async_press(self) -> None:
        """Handle the button press."""
        if isinstance(self.api, CoffeeMakerApiProtocol):
            await self.api.start_brewing()

    @cached_property
    def unique_id(self) -> str | None:
        base = super().unique_id
        return f"{base}_start_brew" if base else None
