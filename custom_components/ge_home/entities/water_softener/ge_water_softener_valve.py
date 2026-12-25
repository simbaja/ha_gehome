"""Native Home Assistant valve entity for GE water softener shutoff valve."""

import logging

from gehomesdk import ErdCode, ErdWaterSoftenerShutoffValveState
from homeassistant.components.valve import (
    ValveDeviceClass,
    ValveEntity,
    ValveEntityFeature,
)
from homeassistant.exceptions import HomeAssistantError
from propcache.api import cached_property

from ...const import DOMAIN
from ...protocols import ApplianceApiProtocol
from ..common import GeErdEntity

_LOGGER = logging.getLogger(__name__)


class GeWaterSoftenerValve(GeErdEntity, ValveEntity):
    """Native valve entity for the water softener shutoff valve."""

    _attr_reports_position = False
    _attr_supported_features = ValveEntityFeature.OPEN | ValveEntityFeature.CLOSE

    def __init__(self, api: ApplianceApiProtocol) -> None:
        super().__init__(
            api,
            ErdCode.WH_SOFTENER_SHUTOFF_VALVE_CONTROL,
            icon_override="mdi:valve",
        )

    @property
    def icon(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().icon

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().available

    @cached_property
    def unique_id(self) -> str:
        return f"{DOMAIN}_{self.entity_identifier}_shutoff_valve"

    @cached_property
    def name(self) -> str | None:
        return self._format_name("Shutoff Valve")

    @property
    def device_class(self) -> ValveDeviceClass | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return ValveDeviceClass.WATER

    def _get_valve_state(self) -> ErdWaterSoftenerShutoffValveState | None:
        state = self.api.try_get_erd_value(ErdCode.WH_SOFTENER_SHUTOFF_VALVE_STATE)
        if isinstance(state, ErdWaterSoftenerShutoffValveState):
            return state
        return None

    @property
    def is_closed(self) -> bool | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        state = self._get_valve_state()
        if state == ErdWaterSoftenerShutoffValveState.CLOSED:
            return True
        if state == ErdWaterSoftenerShutoffValveState.OPEN:
            return False
        return None

    async def async_open_valve(self) -> None:
        """Open the water softener shutoff valve."""
        if self._get_valve_state() == ErdWaterSoftenerShutoffValveState.TRANSITION:
            raise HomeAssistantError("Cannot open valve while it is in transition")
        await self._async_set_erd_value(
            ErdCode.WH_SOFTENER_SHUTOFF_VALVE_CONTROL,
            ErdWaterSoftenerShutoffValveState.OPEN,
        )

    async def async_close_valve(self) -> None:
        """Close the water softener shutoff valve."""
        if self._get_valve_state() == ErdWaterSoftenerShutoffValveState.TRANSITION:
            raise HomeAssistantError("Cannot close valve while it is in transition")
        await self._async_set_erd_value(
            ErdCode.WH_SOFTENER_SHUTOFF_VALVE_CONTROL,
            ErdWaterSoftenerShutoffValveState.CLOSED,
        )
