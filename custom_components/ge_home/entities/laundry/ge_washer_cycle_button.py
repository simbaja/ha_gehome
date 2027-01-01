from datetime import timedelta
import logging

from gehomesdk import ErdCode
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from ..common import GeErdButton

_LOGGER = logging.getLogger(__name__)


class GeWasherCycleButton(GeErdButton):
    """A button to start a washer cycle."""

    def __init__(self, api: ApplianceApiProtocol) -> None:
        super().__init__(api, ErdCode.LAUNDRY_MACHINE_STATE)

    @cached_property
    def unique_id(self) -> str:
        """Return a unique ID for the button."""
        return f"{self.entity_identifier}_start_cycle_button"

    @cached_property
    def name(self) -> str | None:
        """Return the name of the button."""
        return self._format_name("Start Cycle")

    @property
    def icon(self):
        """Return the icon."""
        return "mdi:play-circle"

    @property
    def available(self) -> bool:
        """The button is only available if remote start is enabled on the appliance."""
        try:
            return self.appliance.get_erd_value(ErdCode.LAUNDRY_REMOTE_STATUS)
        except Exception:
            return False

    async def async_press(self) -> None:
        """Send the start command by setting the delay time to zero."""
        _LOGGER.debug(f"Sending START command to {self.unique_id}")
        await self._async_set_erd_value(
            ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL, 
            timedelta(seconds=0)
        )