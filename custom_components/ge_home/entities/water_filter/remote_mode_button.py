import logging

from gehomesdk import ErdCode, ErdWaterFilterManualMode, ErdWaterFilterValveState
from homeassistant.const import EntityCategory
from propcache.api import cached_property

from ...const import DOMAIN
from ...protocols import ApplianceApiProtocol
from ..common import GeErdButton

_LOGGER = logging.getLogger(__name__)


class GeWaterFilterRemoteModeButton(GeErdButton):
    """
    Returns a POE whole-home water filter to remote mode after a manual override
    (the SmartHQ app's "Back to remote mode" action).
    """

    def __init__(self, api: ApplianceApiProtocol, icon: str = "mdi:remote"):
        super().__init__(
            api,
            ErdCode.WH_FILTER_MANUAL_MODE,
            erd_override="return_to_remote_mode",
            entity_category=EntityCategory.CONFIG,
        )
        self._icon_override = icon

    @cached_property
    def unique_id(self) -> str | None:
        return f"{DOMAIN}_{self.entity_identifier}_wh_filter_remote_mode_manual"

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        try:
            valve = self.appliance.get_erd_value(ErdCode.WH_FILTER_VALVE_STATE)
            manual = self.appliance.get_erd_value(ErdCode.WH_FILTER_MANUAL_MODE)
        except KeyError:
            return True
        # only offer the action while the unit is in manual override
        return (
            valve == ErdWaterFilterValveState.MANUAL_OVERRIDE
            or manual == ErdWaterFilterManualMode.MANUAL
        )

    async def async_press(self) -> None:
        _LOGGER.debug("Water filter remote mode: writing %s=%s", self.erd_code, ErdWaterFilterManualMode.NOT_MANUAL)
        await self._async_set_erd_value(self.erd_code, ErdWaterFilterManualMode.NOT_MANUAL)
