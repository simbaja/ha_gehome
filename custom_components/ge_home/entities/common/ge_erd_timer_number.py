from datetime import timedelta
import logging

from gehomesdk import ErdCodeType
from homeassistant.components.number import NumberDeviceClass, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime

from ...protocols import ApplianceApiProtocol
from .ge_erd_number import GeErdNumber

_LOGGER = logging.getLogger(__name__)


class GeErdTimerNumber(GeErdNumber):
    """GeErdNumber subclass for timer/timedelta ERDs. Values are displayed and set in minutes."""

    def __init__(
        self,
        api: ApplianceApiProtocol,
        erd_code: ErdCodeType,
        erd_override: str | None = None,
        min_value: float = 0,
        max_value: float = 1440,
        step_value: float = 1,
        entity_category: EntityCategory | None = None,
        control_erd_code: ErdCodeType | None = None,
    ):
        super().__init__(
            api,
            erd_code,
            erd_override=erd_override,
            device_class_override=NumberDeviceClass.DURATION,
            uom_override=UnitOfTime.MINUTES,
            min_value=min_value,
            max_value=max_value,
            step_value=step_value,
            mode=NumberMode.BOX,
            entity_category=entity_category,
            control_erd_code=control_erd_code,
        )

    def _convert_value_from_device(self, value: object) -> float | None:
        if value is None:
            return None
        try:
            if isinstance(value, timedelta):
                return float(round(value.total_seconds() / 60))
            if isinstance(value, (int, float)):
                return float(round(value))
            return None
        except Exception:
            return None

    async def async_set_native_value(self, value: float) -> None:
        td = timedelta(minutes=round(value))
        await self._async_set_erd_value(self.control_erd_code, td)
