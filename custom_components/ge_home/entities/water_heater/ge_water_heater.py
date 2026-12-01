"""GE Home Sensor Entities - Oven"""
import logging
from typing import Any

from gehomesdk import ErdCode, ErdWaterHeaterMode
from homeassistant.components.water_heater import WaterHeaterEntityFeature
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.exceptions import ServiceValidationError
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from ..common import GeAbstractWaterHeater
from .heater_modes import WhHeaterModeConverter

_LOGGER = logging.getLogger(__name__)

class GeWaterHeater(GeAbstractWaterHeater):
    """GE Whole Home Water Heater"""

    def __init__(self, api: ApplianceApiProtocol):
        super().__init__(api)
        self._modes_converter = WhHeaterModeConverter(api)

    @property
    def heater_type(self) -> str:
        return "heater"
    
    @property
    def icon(self) -> str | None:
        return "mdi:water-boiler"

    @property
    def supported_features(self):
        return (WaterHeaterEntityFeature.OPERATION_MODE | WaterHeaterEntityFeature.TARGET_TEMPERATURE)

    @cached_property
    def native_temperature_unit(self):
        return UnitOfTemperature.FAHRENHEIT

    @property
    def native_current_temperature(self) -> int | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return self.appliance.get_erd_value(ErdCode.WH_HEATER_TEMPERATURE)

    @property
    def current_operation(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        erd_mode = self.appliance.get_erd_value(ErdCode.WH_HEATER_MODE)
        return self._modes_converter.to_option_string(erd_mode)

    @cached_property
    def operation_list(self) -> list[str]:
        return self._modes_converter.options

    @property
    def native_target_temperature(self) -> int | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the temperature we try to reach."""
        return self.appliance.get_erd_value(ErdCode.WH_HEATER_TARGET_TEMPERATURE)

    @property
    def min_temp(self) -> int:
        """Return the minimum temperature."""
        min_temp, _ = self.appliance.get_erd_value(ErdCode.WH_HEATER_MIN_MAX_TEMPERATURE)
        return min_temp

    @property
    def max_temp(self) -> int:
        """Return the maximum temperature."""
        _, max_temp = self.appliance.get_erd_value(ErdCode.WH_HEATER_MIN_MAX_TEMPERATURE)
        return max_temp

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        """Set the operation mode."""

        erd_mode = self._modes_converter.from_option_string(operation_mode)
        if erd_mode == ErdWaterHeaterMode.UNKNOWN:
            raise ServiceValidationError(f"Invalid water heater operation mode {operation_mode!r}")

        await self._async_set_erd_value(ErdCode.WH_HEATER_MODE, erd_mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the water temperature."""

        target_temp = kwargs.get(ATTR_TEMPERATURE)
        if target_temp is None:
            raise ServiceValidationError("Target temperature is required")

        await self._async_set_erd_value(ErdCode.WH_HEATER_TARGET_TEMPERATURE, target_temp)
