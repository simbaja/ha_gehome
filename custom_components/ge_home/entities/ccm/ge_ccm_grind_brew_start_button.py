from gehomesdk import ErdCode

from ...devices import ApplianceApi
from ..common import GeErdButton


class GeCcmGrindBrewStartButton(GeErdButton):
    def __init__(self, api: ApplianceApi):
        super().__init__(api, erd_code=ErdCode.CCM_GRIND_BREW_SETTINGS, erd_override="Start Brewing")

    async def async_press(self) -> None:
        """Handle the button press."""
        from ...devices import CcmApi

        if isinstance(self.api, CcmApi):
            await self.api.start_brewing()

    @property
    def unique_id(self) -> str | None:  # type: ignore
        base = super().unique_id
        return f"{base}_start_brew" if base else None
