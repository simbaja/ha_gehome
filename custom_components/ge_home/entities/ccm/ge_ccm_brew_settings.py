from gehomesdk import ErdCode

from ...protocols import ApplianceApiProtocol, CoffeeMakerApiProtocol
from ..common import GeErdButton


class GeCcmBrewSettingsButton(GeErdButton):
    def __init__(self, api: ApplianceApiProtocol):
        super().__init__(api, erd_code=ErdCode.CCM_BREW_SETTINGS)

    async def async_press(self) -> None:
        """Handle the button press."""
        # Forward the call up to the Coffee Maker device to handle
        if isinstance(self.api, CoffeeMakerApiProtocol):
            await self.api.start_brewing()